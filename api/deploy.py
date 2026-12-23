#!/usr/bin/env python3
"""Deploy the Agentic SOC lab's vector-store connector: API Gateway (REST, regional, API key required) -> Lambda -> Bedrock
KB (retrieval only). Idempotent by name; state (no key values) in api/.api-state.json (git-ignored).

  python3 api/deploy.py --kb-id <kb-id>                 # create or update; key "trial"
  python3 api/deploy.py --kb-id <kb-id> --add-key participant-01 --add-key participant-02
  python3 api/deploy.py --remove

Each API key's value goes to Secrets Manager (<secret prefix>/<key name>: {"key", "base_url", "search_url"}), never to
the terminal. Disable or delete a key in API Gateway to revoke it. Usage plan: 5 requests/s (burst 10), 5,000
requests/day per key.

Route: POST /search, for a SOAR HTTP asset with auth token name x-api-key. Routes left over from earlier versions are
deleted."""
import argparse, io, json, pathlib, re, secrets, time, zipfile
import boto3
from botocore.exceptions import ClientError

HERE = pathlib.Path(__file__).resolve().parent
REPO = HERE.parents[1]
STATE = HERE / ".api-state.json"
NAME, STAGE = "soclab-api", "lab"
p = argparse.ArgumentParser()
p.add_argument("--region", default="us-east-1"); p.add_argument("--kb-id")
p.add_argument("--add-key", action="append", default=[], help="API key name to create (repeatable); 'trial' is always made")
p.add_argument("--secret-region", default="ap-southeast-1", help="where the hosts read the key secrets")
p.add_argument("--secret-prefix", default="splunk-ai/cloud/soclab-api")
p.add_argument("--remove", action="store_true")
a = p.parse_args()
R = a.region
TAGS = {"lab": "agentic-soc-trial"}
iam, lam, agw = boto3.client("iam"), boto3.client("lambda", region_name=R), boto3.client("apigateway", region_name=R)
sm = boto3.client("secretsmanager", region_name=a.secret_region)
acct = boto3.client("sts").get_caller_identity()["Account"]
state = json.loads(STATE.read_text()) if STATE.exists() else {}
save = lambda: STATE.write_text(json.dumps(state, indent=1))
# State from another account (e.g. before a migration) holds ids that mean nothing here. Older state has no
# "account" key, so check that its API still exists in this account instead.
if state and state.get("account", acct) != acct:
    print("ignoring %s: written for account %s, not %s" % (STATE.name, state["account"], acct)); state = {}
elif state.get("api_id") and "account" not in state:
    try: agw.get_rest_api(restApiId=state["api_id"])
    except ClientError as e:
        if e.response["Error"]["Code"] != "NotFoundException": raise
        print("ignoring %s: its API %s is not in account %s" % (STATE.name, state["api_id"], acct)); state = {}
state["account"] = acct


def remove():
    for k in state.get("keys", {}).values():
        try: agw.delete_api_key(apiKey=k["id"])
        except ClientError as e: print("key:", e.response["Error"]["Code"])
    if state.get("usage_plan_id"):
        try:
            agw.update_usage_plan(usagePlanId=state["usage_plan_id"], patchOperations=[
                {"op": "remove", "path": "/apiStages", "value": "%s:%s" % (state["api_id"], STAGE)}])
            agw.delete_usage_plan(usagePlanId=state["usage_plan_id"])
        except ClientError as e: print("usage plan:", e.response["Error"]["Code"])
    if state.get("api_id"):
        try: agw.delete_rest_api(restApiId=state["api_id"])
        except ClientError as e: print("api:", e.response["Error"]["Code"])
    try: lam.delete_function(FunctionName=NAME)
    except ClientError as e: print("lambda:", e.response["Error"]["Code"])
    r = NAME + "-lambda"
    try:
        for pn in iam.list_role_policies(RoleName=r)["PolicyNames"]: iam.delete_role_policy(RoleName=r, PolicyName=pn)
        iam.delete_role(RoleName=r)
    except ClientError as e: print("role:", e.response["Error"]["Code"])
    for name in state.get("keys", {}):
        try: sm.delete_secret(SecretId="%s/%s" % (a.secret_prefix, name), ForceDeleteWithoutRecovery=True)
        except ClientError as e: print("secret:", e.response["Error"]["Code"])
    STATE.unlink(missing_ok=True); print("removed"); raise SystemExit


if a.remove:
    remove()
kb_id = a.kb_id or state.get("kb_id")
assert kb_id, "--kb-id is required the first time"
state.update(kb_id=kb_id); state.pop("model_id", None); save()

# 1. Lambda role: Retrieve on the one KB, and logs
policy = {"Version": "2012-10-17", "Statement": [
    {"Effect": "Allow", "Action": "bedrock:Retrieve", "Resource": "arn:aws:bedrock:%s:%s:knowledge-base/%s" % (R, acct, kb_id)},
    {"Effect": "Allow", "Action": ["logs:CreateLogGroup", "logs:CreateLogStream", "logs:PutLogEvents"], "Resource": "*"}]}
try:
    role_arn = iam.create_role(RoleName=NAME + "-lambda", Tags=[{"Key": k, "Value": v} for k, v in TAGS.items()],
                               AssumeRolePolicyDocument=json.dumps({"Version": "2012-10-17", "Statement": [
                                   {"Effect": "Allow", "Principal": {"Service": "lambda.amazonaws.com"}, "Action": "sts:AssumeRole"}]}))["Role"]["Arn"]
    time.sleep(10)
except ClientError as e:
    if e.response["Error"]["Code"] != "EntityAlreadyExists": raise
    role_arn = iam.get_role(RoleName=NAME + "-lambda")["Role"]["Arn"]
iam.put_role_policy(RoleName=NAME + "-lambda", PolicyName="kb-and-model", PolicyDocument=json.dumps(policy))

# 2. Lambda package: the handler and the shared /search response format
buf = io.BytesIO()
with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
    z.write(HERE / "lambda_function.py", "lambda_function.py")
    z.write(HERE / "search_format.py", "search_format.py")
env = {"Variables": {"BEDROCK_KB_ID": kb_id, "KB_REGION": R}}
for attempt in range(8):
    try:
        try:
            fn_arn = lam.create_function(FunctionName=NAME, Runtime="python3.12", Role=role_arn, Handler="lambda_function.lambda_handler",
                                         Code={"ZipFile": buf.getvalue()}, Timeout=60, MemorySize=512, Environment=env, Tags=TAGS)["FunctionArn"]
        except ClientError as e:
            if e.response["Error"]["Code"] != "ResourceConflictException": raise
            lam.update_function_code(FunctionName=NAME, ZipFile=buf.getvalue())
            lam.get_waiter("function_updated").wait(FunctionName=NAME)
            fn_arn = lam.update_function_configuration(FunctionName=NAME, Environment=env, Timeout=60, MemorySize=512)["FunctionArn"]
        break
    except ClientError as e:
        if "cannot be assumed" in str(e) and attempt < 7: time.sleep(5); continue
        raise
lam.get_waiter("function_active_v2").wait(FunctionName=NAME)
lam.get_waiter("function_updated").wait(FunctionName=NAME)
print("lambda:", fn_arn)

# 3. REST API: /search (POST), API key required, Lambda proxy; older routes are deleted
if not state.get("api_id"):
    state["api_id"] = agw.create_rest_api(name=NAME, description="Agentic SOC lab: AI governance KB (MCP for agents, triage for SOAR)",
                                          endpointConfiguration={"types": ["REGIONAL"]}, apiKeySource="HEADER", tags=TAGS)["id"]; save()
api = state["api_id"]
res = {r["path"]: r["id"] for r in agw.get_resources(restApiId=api, limit=500)["items"]}
uri = "arn:aws:apigateway:%s:lambda:path/2015-03-31/functions/%s/invocations" % (R, fn_arn)
for old in ("/mcp", "/triage"):
    if old in res:
        agw.delete_resource(restApiId=api, resourceId=res.pop(old))
for path, method in (("/search", "POST"),):
    if path not in res:
        res[path] = agw.create_resource(restApiId=api, parentId=res["/"], pathPart=path.strip("/"))["id"]
    try:
        agw.put_method(restApiId=api, resourceId=res[path], httpMethod=method, authorizationType="NONE", apiKeyRequired=True)
    except ClientError as e:
        if e.response["Error"]["Code"] != "ConflictException": raise
    agw.put_integration(restApiId=api, resourceId=res[path], httpMethod=method, type="AWS_PROXY", integrationHttpMethod="POST", uri=uri)
try:
    lam.add_permission(FunctionName=NAME, StatementId="apigw-invoke", Action="lambda:InvokeFunction", Principal="apigateway.amazonaws.com",
                       SourceArn="arn:aws:execute-api:%s:%s:%s/*/*/*" % (R, acct, api))
except ClientError as e:
    if e.response["Error"]["Code"] != "ResourceConflictException": raise
agw.create_deployment(restApiId=api, stageName=STAGE, description="deploy.py")
base_url = "https://%s.execute-api.%s.amazonaws.com/%s" % (api, R, STAGE)
state["base_url"] = base_url; save(); print("api:", base_url)

# 4. Usage plan (throttling + quota per key) and the keys
if not state.get("usage_plan_id"):
    state["usage_plan_id"] = agw.create_usage_plan(name=NAME + "-plan", description="Agentic SOC lab, per participant key",
                                                   apiStages=[{"apiId": api, "stage": STAGE}], throttle={"rateLimit": 5.0, "burstLimit": 10},
                                                   quota={"limit": 5000, "period": "DAY"}, tags=TAGS)["id"]; save()
state.setdefault("keys", {})
for name in ["trial"] + a.add_key:
    if name in state["keys"]:
        continue
    value = secrets.token_urlsafe(30)
    k = agw.create_api_key(name="%s-%s" % (NAME, name), enabled=True, value=value, tags=TAGS)
    agw.create_usage_plan_key(usagePlanId=state["usage_plan_id"], keyId=k["id"], keyType="API_KEY")
    payload = json.dumps({"key": value, "base_url": base_url, "search_url": base_url + "/search"})
    sid = "%s/%s" % (a.secret_prefix, name)
    try:
        sm.create_secret(Name=sid, SecretString=payload, Tags=[{"Key": k2, "Value": v} for k2, v in TAGS.items()],
                         Description="Agentic SOC lab API key '%s'" % name)
    except ClientError as e:
        if e.response["Error"]["Code"] != "ResourceExistsException": raise
        sm.put_secret_value(SecretId=sid, SecretString=payload)
    state["keys"][name] = {"id": k["id"], "secret": sid}; save()
    print("key %s: created, value in Secrets Manager %s (%s)" % (name, sid, a.secret_region))
# Existing keys' secrets: point them at the current routes
for name, k in state["keys"].items():
    cur = json.loads(sm.get_secret_value(SecretId=k["secret"])["SecretString"])
    want = {"key": cur["key"], "base_url": base_url, "search_url": base_url + "/search"}
    if cur != want:
        sm.put_secret_value(SecretId=k["secret"], SecretString=json.dumps(want))
print("search URL:", base_url + "/search")

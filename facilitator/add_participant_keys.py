#!/usr/bin/env python3
"""Issue one API key per participant on the shared lab vector store (a deployment of ../kb-stack, the same
CloudFormation stack participants can deploy themselves as option 2). Each key is attached to the stack's usage plan
(5 requests/s, 5,000/day per key). Writes participant,api_base_url,api_key rows to a local CSV for the facilitator to
hand out; the CSV holds secrets, keep it out of git. Revoke a key by disabling it in API Gateway (--revoke).

  python3 add_participant_keys.py --stack soclab-shared --region us-east-1 --count 30 --csv participant-keys.csv
  python3 add_participant_keys.py --stack soclab-shared --region us-east-1 --names alice,bob --csv keys.csv
  python3 add_participant_keys.py --stack soclab-shared --region us-east-1 --revoke participant-07

Needs boto3 and AWS credentials for the stack's account."""
import argparse, csv, sys
import boto3

p = argparse.ArgumentParser()
p.add_argument("--stack", required=True); p.add_argument("--region", default="us-east-1")
p.add_argument("--count", type=int); p.add_argument("--names"); p.add_argument("--csv", default="participant-keys.csv")
p.add_argument("--revoke")
a = p.parse_args()
cfn, agw = boto3.client("cloudformation", region_name=a.region), boto3.client("apigateway", region_name=a.region)
res = {r["LogicalResourceId"]: r["PhysicalResourceId"] for r in cfn.describe_stack_resources(StackName=a.stack)["StackResources"]}
outs = {o["OutputKey"]: o["OutputValue"] for o in cfn.describe_stacks(StackName=a.stack)["Stacks"][0]["Outputs"]}
plan, base = res["UsagePlan"], outs["ApiBaseUrl"]
prefix = "%s-participant-" % a.stack

if a.revoke:
    for k in agw.get_api_keys(nameQuery=prefix + a.revoke.replace("participant-", ""), limit=500)["items"]:
        agw.update_api_key(apiKey=k["id"], patchOperations=[{"op": "replace", "path": "/enabled", "value": "false"}])
        print("disabled", k["name"])
    sys.exit(0)

names = [n.strip() for n in a.names.split(",")] if a.names else ["%02d" % i for i in range(1, (a.count or 0) + 1)]
if not names:
    sys.exit("give --count or --names")
existing = {k["name"] for k in agw.get_api_keys(nameQuery=prefix, limit=500)["items"]}
with open(a.csv, "a", newline="") as f:
    w = csv.writer(f)
    if f.tell() == 0:
        w.writerow(["participant", "api_base_url", "api_key"])
    for n in names:
        if prefix + n in existing:
            print("exists, skipped:", prefix + n)
            continue
        k = agw.create_api_key(name=prefix + n, enabled=True)
        agw.create_usage_plan_key(usagePlanId=plan, keyId=k["id"], keyType="API_KEY")
        w.writerow(["participant-" + n, base, k["value"]])
        print("created", prefix + n)
print("keys written to", a.csv, "(new keys can take a minute to start working)")

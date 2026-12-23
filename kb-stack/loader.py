import json, time, urllib.request, boto3
s3 = boto3.client("s3")
ba = boto3.client("bedrock-agent")


def send(event, context, ok, data, reason=""):
    body = json.dumps({"Status": "SUCCESS" if ok else "FAILED", "Reason": (reason or "see log " + context.log_stream_name)[:500],
                       "PhysicalResourceId": "docs", "StackId": event["StackId"], "RequestId": event["RequestId"],
                       "LogicalResourceId": event["LogicalResourceId"], "Data": data}).encode()
    urllib.request.urlopen(urllib.request.Request(event["ResponseURL"], data=body, method="PUT",
                                                  headers={"Content-Type": "", "Content-Length": str(len(body))}), timeout=30)


def fetch(base, name):
    if base.startswith("s3://"):
        b, _, p = base[5:].partition("/")
        return s3.get_object(Bucket=b, Key=p + name)["Body"].read()
    with urllib.request.urlopen(base + name, timeout=30) as r:
        return r.read()


def handler(event, context):
    p = event["ResourceProperties"]
    bucket = p["Bucket"]
    try:
        if event["RequestType"] == "Delete":
            for page in s3.get_paginator("list_objects_v2").paginate(Bucket=bucket):
                objs = [{"Key": o["Key"]} for o in page.get("Contents", [])]
                if objs:
                    s3.delete_objects(Bucket=bucket, Delete={"Objects": objs})
            return send(event, context, True, {})
        base = p["DocsBaseUrl"] if p["DocsBaseUrl"].endswith("/") else p["DocsBaseUrl"] + "/"
        for f in p["DocFiles"]:
            for n in (f.strip(), f.strip() + ".metadata.json"):
                s3.put_object(Bucket=bucket, Key="docs/" + n, Body=fetch(base, n))
        ids = {"knowledgeBaseId": p["KnowledgeBaseId"], "dataSourceId": p["DataSourceId"]}
        job = ba.start_ingestion_job(**ids)["ingestionJob"]
        while job["status"] not in ("COMPLETE", "FAILED", "STOPPED") and context.get_remaining_time_in_millis() > 30000:
            time.sleep(10)
            job = ba.get_ingestion_job(ingestionJobId=job["ingestionJobId"], **ids)["ingestionJob"]
        st = job.get("statistics", {})
        ok = job["status"] == "COMPLETE" and not st.get("numberOfDocumentsFailed")
        send(event, context, ok, {"Indexed": str(st.get("numberOfNewDocumentsIndexed", 0) + st.get("numberOfModifiedDocumentsIndexed", 0))},
             "ingestion %s %s" % (job["status"], st))
    except Exception as e:
        send(event, context, event["RequestType"] == "Delete", {}, str(e)[:300])

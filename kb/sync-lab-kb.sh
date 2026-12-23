#!/usr/bin/env bash
# Push kb/docs/ to the lab KB's S3 prefix (adds, updates and deletes) and re-ingest. Use after editing the documents;
# provision-lab-kb.sh only creates the KB the first time.
#
#   bash kb/sync-lab-kb.sh
set -euo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REGION="${LAB_KB_REGION:-us-east-1}"
KB_NAME="${KB_NAME:-agentic-soc-lab-kb}"
ACCOUNT_ID="$(aws sts get-caller-identity --query Account --output text)"
BUCKET="${BUCKET:-agentic-soc-lab-kb-${ACCOUNT_ID}-${REGION}}"
KB_ID="$(aws bedrock-agent list-knowledge-bases --region "${REGION}" \
  --query "knowledgeBaseSummaries[?name=='${KB_NAME}'].knowledgeBaseId | [0]" --output text)"
[[ -n "${KB_ID}" && "${KB_ID}" != "None" ]] || { echo "ERROR: no KB named ${KB_NAME}; run provision-lab-kb.sh --apply first" >&2; exit 1; }
DS_ID="$(aws bedrock-agent list-data-sources --region "${REGION}" --knowledge-base-id "${KB_ID}" \
  --query "dataSourceSummaries[?name=='approved-context-s3'].dataSourceId | [0]" --output text)"
aws s3 sync "${HERE}/docs" "s3://${BUCKET}/approved-context/" --region "${REGION}" --delete --only-show-errors
JOB="$(aws bedrock-agent start-ingestion-job --region "${REGION}" --knowledge-base-id "${KB_ID}" --data-source-id "${DS_ID}" \
  --query 'ingestionJob.ingestionJobId' --output text)"
for _ in $(seq 1 60); do
  read -r STATUS STATS < <(aws bedrock-agent get-ingestion-job --region "${REGION}" --knowledge-base-id "${KB_ID}" \
    --data-source-id "${DS_ID}" --ingestion-job-id "${JOB}" --output json \
    | python3 -c 'import json,sys; j=json.load(sys.stdin)["ingestionJob"]; s=j.get("statistics",{}); print(j["status"], "scanned=%s new=%s modified=%s deleted=%s failed=%s" % (s.get("numberOfDocumentsScanned"), s.get("numberOfNewDocumentsIndexed"), s.get("numberOfModifiedDocumentsIndexed"), s.get("numberOfDocumentsDeleted"), s.get("numberOfDocumentsFailed")))')
  [[ "${STATUS}" == "COMPLETE" || "${STATUS}" == "FAILED" ]] && break
  sleep 5
done
echo "KB ${KB_ID}: ingestion ${STATUS} (${STATS})"
[[ "${STATUS}" == "COMPLETE" ]]

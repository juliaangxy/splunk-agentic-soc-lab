#!/usr/bin/env bash
# Create a Bedrock knowledge base from a folder of documents (each with its .metadata.json): an S3 bucket for the
# documents, an S3 Vectors bucket and index, a service role, a self-managed VECTOR knowledge base (Titan Text
# Embeddings V2, 1024 dimensions), an S3 data source, and a first ingestion. Used by kb/provision-lab-kb.sh.
#
# Safe by default: a dry run unless --apply, and it never touches an existing knowledge base of the same name (it
# prints its id and exits). Self-managed rather than MANAGED because the AI Toolkit's Bedrock knowledge base
# connection only supports the self-managed Retrieve shape (vectorSearchConfiguration).
#
#   KB_NAME=... ROLE_NAME=... BUCKET=... DATA_DIR=... PREFIX=... DS_NAME=... bash utils/bedrock-kb.sh [--apply]
# Optional: AWS_REGION (us-east-1), KB_DESCRIPTION, KB_TAGS ("key=value,key2=value2").
set -euo pipefail
: "${KB_NAME:?}" "${ROLE_NAME:?}" "${BUCKET:?}" "${DATA_DIR:?}" "${PREFIX:?}" "${DS_NAME:?}"
REGION="${AWS_REGION:-us-east-1}"
KB_DESCRIPTION="${KB_DESCRIPTION:-${KB_NAME}}" KB_TAGS="${KB_TAGS:-}"
ACCOUNT_ID="$(aws sts get-caller-identity --query Account --output text --region "${REGION}")"
VECTOR_BUCKET="${KB_NAME}-vectors" VECTOR_INDEX="${KB_NAME}-index"
EMBED_MODEL_ARN="arn:aws:bedrock:${REGION}::foundation-model/amazon.titan-embed-text-v2:0"
MODE="dry-run"
case "${1:-}" in --apply) MODE="apply" ;; ""|--dry-run) ;; *) echo "usage: $0 [--apply]" >&2; exit 2 ;; esac
run() { echo "+ $*"; [[ "${MODE}" != "apply" ]] || "$@"; }
echo "[kb] region=${REGION} name=${KB_NAME} bucket=${BUCKET} mode=${MODE}"

EXISTING="$(aws bedrock-agent list-knowledge-bases --region "${REGION}" \
  --query "knowledgeBaseSummaries[?name=='${KB_NAME}'].knowledgeBaseId | [0]" --output text 2>/dev/null || true)"
if [[ -n "${EXISTING}" && "${EXISTING}" != "None" ]]; then
  echo "[kb] '${KB_NAME}' already exists: ${EXISTING}. Not touching it."; echo "BEDROCK_KB_ID=${EXISTING}"; exit 0
fi

# 1. The documents
if ! aws s3api head-bucket --bucket "${BUCKET}" --region "${REGION}" 2>/dev/null; then
  if [[ "${REGION}" == "us-east-1" ]]; then run aws s3api create-bucket --bucket "${BUCKET}" --region "${REGION}"
  else run aws s3api create-bucket --bucket "${BUCKET}" --region "${REGION}" --create-bucket-configuration "LocationConstraint=${REGION}"; fi
fi
run aws s3 sync "${DATA_DIR}" "s3://${BUCKET}/${PREFIX}" --region "${REGION}" --delete

# 2. The vector store: float32, 1024 dimensions, cosine; AMAZON_BEDROCK_TEXT must not be filterable
aws s3vectors get-vector-bucket --vector-bucket-name "${VECTOR_BUCKET}" --region "${REGION}" >/dev/null 2>&1 \
  || run aws s3vectors create-vector-bucket --vector-bucket-name "${VECTOR_BUCKET}" --region "${REGION}"
aws s3vectors get-index --vector-bucket-name "${VECTOR_BUCKET}" --index-name "${VECTOR_INDEX}" --region "${REGION}" >/dev/null 2>&1 \
  || run aws s3vectors create-index --vector-bucket-name "${VECTOR_BUCKET}" --index-name "${VECTOR_INDEX}" \
       --data-type float32 --dimension 1024 --distance-metric cosine --region "${REGION}" \
       --metadata-configuration '{"nonFilterableMetadataKeys":["AMAZON_BEDROCK_TEXT"]}'
VECTOR_BUCKET_ARN="arn:aws:s3vectors:${REGION}:${ACCOUNT_ID}:bucket/${VECTOR_BUCKET}"
VECTOR_INDEX_ARN="${VECTOR_BUCKET_ARN}/index/${VECTOR_INDEX}"

# 3. The role the knowledge base assumes: embed, read the documents, use the index
TRUST='{"Version":"2012-10-17","Statement":[{"Effect":"Allow","Principal":{"Service":"bedrock.amazonaws.com"},"Action":"sts:AssumeRole","Condition":{"StringEquals":{"aws:SourceAccount":"'"${ACCOUNT_ID}"'"},"ArnLike":{"aws:SourceArn":"arn:aws:bedrock:*:'"${ACCOUNT_ID}"':knowledge-base/*"}}}]}'
POLICY='{"Version":"2012-10-17","Statement":[
  {"Sid":"Embed","Effect":"Allow","Action":["bedrock:InvokeModel"],"Resource":["'"${EMBED_MODEL_ARN}"'"]},
  {"Sid":"ReadDocs","Effect":"Allow","Action":["s3:GetObject","s3:ListBucket"],"Resource":["arn:aws:s3:::'"${BUCKET}"'","arn:aws:s3:::'"${BUCKET}"'/*"]},
  {"Sid":"Vectors","Effect":"Allow","Action":["s3vectors:GetIndex","s3vectors:QueryVectors","s3vectors:PutVectors","s3vectors:GetVectors","s3vectors:ListVectors","s3vectors:DeleteVectors"],"Resource":["'"${VECTOR_BUCKET_ARN}"'","'"${VECTOR_BUCKET_ARN}"'/*"]}]}'
ROLE_ARN="$(aws iam get-role --role-name "${ROLE_NAME}" --query 'Role.Arn' --output text 2>/dev/null || true)"
if [[ -z "${ROLE_ARN}" || "${ROLE_ARN}" == "None" ]]; then
  run aws iam create-role --role-name "${ROLE_NAME}" --assume-role-policy-document "${TRUST}"
  ROLE_ARN="arn:aws:iam::${ACCOUNT_ID}:role/${ROLE_NAME}"
  NEW_ROLE=1
fi
run aws iam put-role-policy --role-name "${ROLE_NAME}" --policy-name kb-access --policy-document "${POLICY}"
[[ "${MODE}" != "apply" || -z "${NEW_ROLE:-}" ]] || { echo "[kb] waiting 10 s for IAM"; sleep 10; }

# 4. The knowledge base and its data source
KB_CONFIG='{"type":"VECTOR","vectorKnowledgeBaseConfiguration":{"embeddingModelArn":"'"${EMBED_MODEL_ARN}"'","embeddingModelConfiguration":{"bedrockEmbeddingModelConfiguration":{"dimensions":1024,"embeddingDataType":"FLOAT32"}}}}'
STORAGE='{"type":"S3_VECTORS","s3VectorsConfiguration":{"vectorBucketArn":"'"${VECTOR_BUCKET_ARN}"'","indexArn":"'"${VECTOR_INDEX_ARN}"'"}}'
DS_CONFIG='{"type":"S3","s3Configuration":{"bucketArn":"arn:aws:s3:::'"${BUCKET}"'","inclusionPrefixes":["'"${PREFIX}"'"]}}'
TAGS=(); [[ -z "${KB_TAGS}" ]] || TAGS=(--tags "${KB_TAGS}")
if [[ "${MODE}" != "apply" ]]; then
  echo "+ aws bedrock-agent create-knowledge-base --name ${KB_NAME} --role-arn ${ROLE_ARN} ..."
  echo "+ aws bedrock-agent create-data-source --name ${DS_NAME} ..."; echo "+ aws bedrock-agent start-ingestion-job ..."
  exit 0
fi
KB_ID="$(aws bedrock-agent create-knowledge-base --region "${REGION}" --name "${KB_NAME}" --description "${KB_DESCRIPTION}" \
  --role-arn "${ROLE_ARN}" --knowledge-base-configuration "${KB_CONFIG}" --storage-configuration "${STORAGE}" \
  "${TAGS[@]+"${TAGS[@]}"}" --query knowledgeBase.knowledgeBaseId --output text)"
DS_ID="$(aws bedrock-agent create-data-source --region "${REGION}" --knowledge-base-id "${KB_ID}" --name "${DS_NAME}" \
  --data-source-configuration "${DS_CONFIG}" --query dataSource.dataSourceId --output text)"

# 5. First ingestion
JOB="$(aws bedrock-agent start-ingestion-job --region "${REGION}" --knowledge-base-id "${KB_ID}" --data-source-id "${DS_ID}" \
  --query ingestionJob.ingestionJobId --output text)"
for _ in $(seq 1 40); do
  STATUS="$(aws bedrock-agent get-ingestion-job --region "${REGION}" --knowledge-base-id "${KB_ID}" --data-source-id "${DS_ID}" \
    --ingestion-job-id "${JOB}" --query ingestionJob.status --output text)"
  echo "  ingestion ${STATUS}"; [[ "${STATUS}" == "COMPLETE" || "${STATUS}" == "FAILED" ]] && break; sleep 5
done
echo "BEDROCK_KB_ID=${KB_ID}"; echo "DATA_SOURCE_ID=${DS_ID}"
[[ "${STATUS}" == "COMPLETE" ]]

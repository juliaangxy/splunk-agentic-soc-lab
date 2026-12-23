#!/usr/bin/env bash
# Create the lab's Bedrock knowledge base (the governance documents for our own stack's validation API) from kb/docs/,
# with utils/bedrock-kb.sh and the lab's names. Safe by default: dry run unless --apply, and it never touches an
# existing KB of the same name (it prints its id and exits).
#
#   bash kb/provision-lab-kb.sh            # dry run
#   bash kb/provision-lab-kb.sh --apply
#
# Region: us-east-1 (Titan Embed v2 and the other KBs are there). Everything is tagged lab=agentic-soc-trial.
set -euo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO="$(cd "${HERE}/.." && pwd)"
export AWS_REGION="${LAB_KB_REGION:-us-east-1}"
ACCOUNT_ID="$(aws sts get-caller-identity --query Account --output text)"
export KB_NAME="${KB_NAME:-agentic-soc-lab-kb}"
export ROLE_NAME="${ROLE_NAME:-agentic-soc-lab-kb-role}"
export BUCKET="${BUCKET:-agentic-soc-lab-kb-${ACCOUNT_ID}-${AWS_REGION}}"
export DATA_DIR="${HERE}/docs"
export PREFIX="approved-context/"
export DS_NAME="approved-context-s3"
export KB_DESCRIPTION="Agentic SOC lab: AI governance documents (false-positive reduction)"
export KB_TAGS="lab=agentic-soc-trial"
exec bash "${REPO}/utils/bedrock-kb.sh" "$@"

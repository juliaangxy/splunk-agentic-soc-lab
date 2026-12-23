#!/usr/bin/env bash
# Sourced, not run: find our own stack's SOAR and search-head instances and run a shell command on one via SSM.
# Used by validation/measure.sh.
#
#   source utils/ssm.sh; resolve_hosts <region> [environment]; ssm_run_on "${INSTANCE_ID}" "<command>"
# Sets REGION, ENVIRONMENT_NAME, INSTANCE_ID (SOAR) and SEARCH_HEAD_INSTANCE_ID.

resolve_hosts() {
  REGION="$1"; ENVIRONMENT_NAME="${2:-cloud}"
  INSTANCE_ID="$(aws cloudformation describe-stacks --region "${REGION}" --stack-name "splunk-soar-${ENVIRONMENT_NAME}" \
    --query "Stacks[0].Outputs[?OutputKey=='InstanceId'].OutputValue" --output text 2>/dev/null || true)"
  if [[ -z "${INSTANCE_ID}" || "${INSTANCE_ID}" == "None" ]]; then
    INSTANCE_ID="$(aws ec2 describe-instances --region "${REGION}" \
      --filters "Name=tag:SplunkAiRole,Values=soar" "Name=instance-state-name,Values=running" \
      --query 'Reservations[0].Instances[0].InstanceId' --output text 2>/dev/null || true)"
  fi
  [[ -n "${INSTANCE_ID}" && "${INSTANCE_ID}" != "None" ]] || { echo "ERROR: no running SOAR instance in ${REGION}" >&2; return 1; }
  SEARCH_HEAD_INSTANCE_ID="$(aws ec2 describe-instances --region "${REGION}" \
    --filters "Name=tag:Name,Values=${ENVIRONMENT_NAME}-splunk-ai-searchhead" "Name=instance-state-name,Values=running" \
    --query 'Reservations[0].Instances[0].InstanceId' --output text 2>/dev/null || true)"
  [[ -n "${SEARCH_HEAD_INSTANCE_ID}" && "${SEARCH_HEAD_INSTANCE_ID}" != "None" ]] \
    || { echo "ERROR: no running search head ${ENVIRONMENT_NAME}-splunk-ai-searchhead in ${REGION}" >&2; return 1; }
}

# ssm_run_on <instance-id> "<shell command>": prints the command's stdout (and a stderr tail); non-zero on failure.
ssm_run_on() {
  local inst="$1" cid s
  cid="$(aws ssm send-command --region "${REGION}" --instance-ids "${inst}" --document-name AWS-RunShellScript \
    --parameters "$(python3 -c 'import json,sys; print(json.dumps({"commands":[sys.argv[1]]}))' "$2")" \
    --query Command.CommandId --output text)"
  for _ in $(seq 1 90); do
    s="$(aws ssm get-command-invocation --region "${REGION}" --command-id "${cid}" --instance-id "${inst}" \
      --query Status --output text 2>/dev/null || true)"
    [[ "${s}" != "InProgress" && "${s}" != "Pending" && -n "${s}" ]] && break
    sleep 4
  done
  aws ssm get-command-invocation --region "${REGION}" --command-id "${cid}" --instance-id "${inst}" \
    --query "{o:StandardOutputContent,e:StandardErrorContent}" --output json \
    | python3 -c "import json,sys; d=json.load(sys.stdin); print(d['o'], end=''); e=d['e'].strip(); print(('\nSTDERR: '+e[-600:]) if e else '')"
  [[ "${s}" == "Success" ]]
}

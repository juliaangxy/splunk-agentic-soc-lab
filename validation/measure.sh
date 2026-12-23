#!/usr/bin/env bash
# Measure the lab's real outcome on our own stack: for every Shadow AI finding ES created since --since (UTC, HH:MM),
# what the real playbook runs did (the automation rule runs shadow_ai_policy_analysis_part3b and _part2 on each
# finding) and what state the finding ended in. Nothing is triggered here; it only reads:
#   - SOAR (REST, on the SOAR host): per finding container, the part3b run (documents retrieved, the agent's verdict and
#     reason, close/escalate action status) and the part2 run (the Part II baseline: the no-retrieval verdict);
#   - ES (search, on the search head): per finding, sse_event_id (which scenario it is), status, disposition, urgency.
# Writes validation/results/<timestamp>.json and .md, and prints the .md.
#
#   export AWS_REGION=ap-southeast-1 ENVIRONMENT_NAME=cloud      # our stack (these are the defaults)
#   bash validation/measure.sh --since 11:29 [--until 11:49] [--test-run run-k7m2qp]
# --test-run scores only the findings of one test batch (the lab app's "Send a test batch").
set -euo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO="$(cd "${HERE}/.." && pwd)"
SINCE="" UNTIL="23:59" TEST_RUN=""
while (( $# )); do
  case "$1" in
    --since) SINCE="$2"; shift 2 ;;
    --until) UNTIL="$2"; shift 2 ;;
    --test-run) TEST_RUN="$2"; shift 2 ;;
    *) echo "usage: $0 --since HH:MM [--until HH:MM] [--test-run run-xxxxxx] (UTC)" >&2; exit 2 ;;
  esac
done
[[ -n "${SINCE}" ]] || { echo "usage: $0 --since HH:MM [--until HH:MM] [--test-run run-xxxxxx] (UTC)" >&2; exit 2; }
[[ -z "${TEST_RUN}" || "${TEST_RUN}" =~ ^run-[a-z0-9]+$ ]] || { echo "--test-run must look like run-xxxxxx" >&2; exit 2; }
SINCE_EPOCH="$(date -j -u -f "%Y-%m-%d %H:%M" "$(date -u +%Y-%m-%d) ${SINCE}" +%s)"
UNTIL_EPOCH="$(date -j -u -f "%Y-%m-%d %H:%M" "$(date -u +%Y-%m-%d) ${UNTIL}" +%s)"
source "${REPO}/utils/ssm.sh"
resolve_hosts "${AWS_REGION:-ap-southeast-1}" "${ENVIRONMENT_NAME:-cloud}"
TMP="$(mktemp -d)"; trap 'rm -rf "${TMP}"' EXIT
fetch() {   # fetch <instance> <base64 file on host> <local file>: SSM replies are capped, so read it in chunks
  local size off=0
  size="$(ssm_run_on "$1" "stat -c %s $2" | head -1 | tr -d '[:space:]')"
  : > "$3.b64"
  while (( off < size )); do
    ssm_run_on "$1" "tail -c +$((off + 1)) $2 | head -c 18000" | head -1 | tr -d '\r\n' >> "$3.b64"
    off=$((off + 18000))
  done
  base64 -d < "$3.b64" | gunzip > "$3"
}

# 1. SOAR: the real playbook runs, per container (gzipped + base64 into a file on the host, fetched in chunks)
ssm_run_on "${INSTANCE_ID}" "export PW=\$(aws secretsmanager get-secret-value --region ${REGION} --secret-id splunk-ai/${ENVIRONMENT_NAME} --query SecretString --output text | python3 -c 'import json,sys; print(json.load(sys.stdin)[\"soar_admin_password\"])'); SINCE=${SINCE_EPOCH} UNTIL=${UNTIL_EPOCH} python3 - <<'PY'
import base64, datetime, gzip, json, os, ssl, urllib.request
ctx = ssl._create_unverified_context(); auth = 'Basic ' + base64.b64encode(('soar_local_admin:' + os.environ['PW']).encode()).decode()
g = lambda p: json.load(urllib.request.urlopen(urllib.request.Request('https://localhost:8443' + p, headers={'Authorization': auth}), context=ctx))
pb = {p['name']: p['id'] for p in g('/rest/playbook?page_size=0')['data'] if p['name'] in ('shadow_ai_policy_analysis_part3b', 'shadow_ai_policy_analysis_part2')}
since, until = int(os.environ['SINCE']), int(os.environ['UNTIL'])
def ts(s): return datetime.datetime.fromisoformat(s.replace('Z', '+00:00')).timestamp()
def results(action_run_id):
    out = []
    for a in g('/rest/app_run?_filter_action_run=%d&page_size=0' % action_run_id)['data']:
        for rd in g('/rest/app_run/%d' % a['id']).get('result_data') or []:
            out.extend(rd.get('data') or [])
    return out
rows = {}
for name, pid in pb.items():
    for r in g('/rest/playbook_run?_filter_playbook=%d&page_size=0' % pid)['data']:
        if not since <= ts(r['start_time']) < until:
            continue
        c = g('/rest/container/%d' % r['container'])
        row = rows.setdefault(r['container'], {'container': r['container'], 'external_id': c.get('external_id'), 'container_name': c.get('name')})
        acts = {a['name']: a for a in g('/rest/action_run?_filter_playbook_run=%d&page_size=0' % r['id'])['data']}
        if name == 'shadow_ai_policy_analysis_part3b':
            row['triage_run'] = r['status']
            row['actions'] = {k: v['status'] for k, v in acts.items()}
            if 'retrieve' in acts:
                d = results(acts['retrieve']['id']); pr = (d[0].get('parsed_response_body') if d else None) or {}
                row['documents'] = pr.get('document_ids')
            if 'run_agent' in acts:
                d = results(acts['run_agent']['id']); pr = (d[0].get('parsed_response_body') if d else None) or {}
                res = (pr.get('results') or [{}])[0] if isinstance(pr, dict) else {}
                row['verdict'], row['reason'] = res.get('verdict'), (res.get('reason') or res.get('error') or '')[:400]
                row['cited'] = res.get('cited_documents{}')
        else:
            row['baseline_run'] = r['status']
            if 'run_agent' in acts:
                d = results(acts['run_agent']['id']); pr = (d[0].get('parsed_response_body') if d else None) or {}
                res = (pr.get('results') or [{}])[0] if isinstance(pr, dict) else {}
                row['baseline_verdict'], row['baseline_reason'] = res.get('verdict'), (res.get('reason') or res.get('error') or '')[:300]
open('/root/measure_soar.b64', 'w').write(base64.b64encode(gzip.compress(json.dumps(list(rows.values())).encode())).decode())
print('SOAR rows', len(rows))
PY" | grep '^SOAR '
fetch "${INSTANCE_ID}" /root/measure_soar.b64 "${TMP}/soar.json"

# 2. ES: the findings, with their scenario id and final state
ssm_run_on "${SEARCH_HEAD_INSTANCE_ID}" "W=\$(mktemp -d); aws secretsmanager get-secret-value --region ${REGION} --secret-id splunk-ai/${ENVIRONMENT_NAME} --query SecretString --output text | W=\$W python3 -c 'import json,os,sys; s=json.load(sys.stdin); p=os.path.join(os.environ[\"W\"],\"a.cfg\"); open(p,\"w\").write(\"insecure\nsilent\nuser = \\\"admin:%s\\\"\n\" % s[\"SPLUNK_ADMIN_PASSWORD\"]); os.chmod(p,0o600)'; W=\$W SINCE=${SINCE_EPOCH} TEST_RUN=${TEST_RUN} python3 - <<'PY'
import base64, gzip, json, os, subprocess
# The ES notable macro (it adds the findings' current status, disposition and urgency) must start the search
spl = ('search \x60notable\x60 | search search_name=\"Shadow AI - Generative AI Use With Sensitive Data, Unsanctioned App or Personal Account - Rule\" '
       + ('test_run=\"%s\" ' % os.environ['TEST_RUN'] if os.environ.get('TEST_RUN') else '')
       + '| table _time event_id sse_event_id test_run user app status status_label disposition disposition_label urgency')
out = subprocess.run(['curl', '-K', os.path.join(os.environ['W'], 'a.cfg'), '-s',
                      'https://localhost:8089/servicesNS/admin/SplunkEnterpriseSecuritySuite/search/jobs/export',
                      '-d', 'output_mode=json', '-d', 'earliest_time=%s' % os.environ['SINCE'], '-d', 'count=0',
                      '--data-urlencode', 'search=' + spl], capture_output=True, text=True).stdout
rows = [json.loads(l)['result'] for l in out.splitlines() if l.strip().startswith('{') and '\"result\"' in l]
open('/tmp/measure_es.b64', 'w').write(base64.b64encode(gzip.compress(json.dumps(rows).encode())).decode())
print('ES rows', len(rows))
PY
rm -rf \$W" | grep '^ES '
fetch "${SEARCH_HEAD_INSTANCE_ID}" /tmp/measure_es.b64 "${TMP}/es.json"

# 3. Join and score
TS="$(date -u +%Y%m%d-%H%M%S)"; mkdir -p "${HERE}/results"; OUT="${HERE}/results/${TS}.json"
python3 "${HERE}/score.py" "${TMP}/soar.json" "${TMP}/es.json" "${REPO}/data-app/soc_lab_genai/bin/scenarios.json" "${OUT}" "${SINCE}-${UNTIL}${TEST_RUN:+ (test run ${TEST_RUN})}"
cat "${OUT%.json}.md"

#!/usr/bin/env python3
"""Builds the lab's reference SOAR playbooks (ES playbook type) as files SOAR imports, in soar/playbook/.
They are the playbooks LAB-MANUAL.md has participants click together, written the way the visual editor generates them:

shadow_ai_policy_analysis_part2 (Part II, 4 blocks): comment on every finding
  start -> format_agent_query  Format: the search that runs the Launchpad agent shadowaipolicyanalyst on the finding
        -> run_agent           the search (our SOAR: HTTP asset to the search head; Splunk Show: the Splunk app's run query)
        -> format_comment      Format: the comment
        -> add_comment         ES: add finding or investigation note

shadow_ai_policy_analysis_part3b (Part III-B): the Part II playbook plus retrieval and a false-positive pathway
  start -> format_search_body  Format: {{"query": "{0}", "department": "{1}"}}
        -> retrieve            HTTP "post data" on soclab_api: POST /search (any of the three vector-store options)
        -> format_agent_query  Format: the agent search, now with the governance documents
        -> run_agent
        -> decision_1          run_agent:...verdict == CLOSE_FALSE_POSITIVE
             true:  format_fp_note -> add_fp_note -> close_finding (status Closed, disposition Benign Positive)
             false: format_esc_note -> add_esc_note -> escalate_finding (urgency high)

Both can run from one Mission Control automation rule on the Shadow AI detection (part2 then works as the no-retrieval
comparison). The canvas comes from the Python block for block (utils/soar_canvas.py).

  python3 soar/build_shadow_ai_playbook.py"""
import hashlib, json, os, sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "utils"))
from soar_canvas import node, build_canvas_from_legacy  # noqa: E402

OUT = os.path.join(HERE, "playbook")
HTTP_APP_ID = "290b7499-0374-4930-9cdc-5e9b05d65827"
ES_CONNECTOR_ID = "7e971d03-6ae7-4429-b4e1-cf461003e75b"
API_ASSET, ES_ASSET = "soclab_api", "builtin_mc_connector"
SEARCH_ASSET = "splunk_rest"   # HTTP asset to the search head's REST API (our SOAR has no Splunk app); its account can run the agents
CLOSED_STATUS, BENIGN_DISPOSITION, ESCALATE_URGENCY = "5", "disposition:2", "high"   # ES reviewstatuses / dispositions
SIG = ("action=None, success=None, container=None, results=None, handle=None, filtered_artifacts=None, "
       "filtered_results=None, custom_function=None, loop_state_json=None, **kwargs")
FORM_HEADERS = '"{\\"Content-Type\\": \\"application/x-www-form-urlencoded\\"}"'
JSON_HEADERS = '"{\\"Content-Type\\": \\"application/json\\"}"'
HEAD = '''"""
%s
"""

import phantom.rules as phantom
import json
from datetime import datetime, timedelta

'''


def fmt_block(name, template, params, nxt):
    return '''
@phantom.playbook_block()
def %(name)s(%(sig)s):
    phantom.debug("%(name)s() called")

    template = """%(template)s"""

    # parameter list for template variable replacement
    parameters = [
%(params)s
    ]

    phantom.format(container=container, template=template, parameters=parameters, name="%(name)s")

    %(nxt)s(container=container)

    return
''' % {"name": name, "sig": SIG, "template": template, "params": ",\n".join('        "%s"' % p for p in params), "nxt": nxt}


def post_block(name, fmt, asset, location, headers, callback, verify=False):
    verify_line = '            "verify_certificate": True,\n' if verify else ""
    return '''
@phantom.playbook_block()
def %(name)s(%(sig)s):
    phantom.debug("%(name)s() called")

    %(fmt)s = phantom.get_format_data(name="%(fmt)s")

    parameters = []

    if %(fmt)s is not None:
        parameters.append({
%(verify)s            "body": %(fmt)s,
            "headers": %(headers)s,
            "location": "%(location)s",
        })

    phantom.act("post data", parameters=parameters, name="%(name)s", assets=["%(asset)s"], callback=%(callback)s)

    return
''' % {"name": name, "sig": SIG, "fmt": fmt, "asset": asset, "location": location, "headers": headers, "callback": callback, "verify": verify_line}


def note_block(name, fmt, title, callback=None):
    cb = ", callback=%s" % callback if callback else ""
    return '''
@phantom.playbook_block()
def %(name)s(%(sig)s):
    phantom.debug("%(name)s() called")

    finding_data = phantom.collect2(container=container, datapath=["finding:finding_id"])
    %(fmt)s = phantom.get_format_data(name="%(fmt)s")

    parameters = []

    for finding_data_item in finding_data:
        if finding_data_item[0] is not None and %(fmt)s is not None:
            parameters.append({
                "id": finding_data_item[0],
                "title": "%(title)s",
                "content": %(fmt)s,
            })

    phantom.act("add finding or investigation note", parameters=parameters, name="%(name)s", assets=["%(es)s"]%(cb)s)

    return
''' % {"name": name, "sig": SIG, "fmt": fmt, "title": title, "es": ES_ASSET, "cb": cb}


def update_block(name, fields):
    return '''
@phantom.playbook_block()
def %(name)s(%(sig)s):
    phantom.debug("%(name)s() called")

    finding_data = phantom.collect2(container=container, datapath=["finding:finding_id"])

    parameters = []

    for finding_data_item in finding_data:
        if finding_data_item[0] is not None:
            parameters.append({
                "id": finding_data_item[0],
%(fields)s
            })

    phantom.act("update finding or investigation", parameters=parameters, name="%(name)s", assets=["%(es)s"])

    return
''' % {"name": name, "sig": SIG, "es": ES_ASSET, "fields": "\n".join('                "%s": %s,' % (k, v if v.isdigit() else '"%s"' % v) for k, v in fields.items())}


START = '''
@phantom.playbook_block()
def on_start(container):
    phantom.debug("on_start() called")

    %s(container=container)

    return
'''
FINISH = '''
@phantom.playbook_block()
def on_finish(container, summary):
    phantom.debug("on_finish() called")

    return
'''
DESC = "finding:description"
DEPT = "finding:consolidated_findings.department"
DOC_IDS = "retrieve:action_result.data.*.parsed_response_body.document_ids"
SPLUNK_APP_ID, SPLUNK_ASSET = "91883aa8-9c81-470b-97a1-5d8f7995f560", "splunk"   # the Splunk app, asset name on Splunk Show
FORM = json.dumps({"Content-Type": "application/x-www-form-urlencoded"})
NOTE = lambda fmt, title: ("add finding or investigation note", {"id": "finding:finding_id", "title": title, "content": fmt + ":formatted_data"})


DECISION_T = '''
@phantom.playbook_block()
def decision_1(%(sig)s):
    phantom.debug("decision_1() called")

    # check for 'if' condition 1
    found_match_1 = phantom.decision(
        container=container,
        conditions=[
            ["%(verdict)s", "==", "CLOSE_FALSE_POSITIVE"]
        ],
        delimiter=None)

    # call connected blocks if condition 1 matched
    if found_match_1:
        format_fp_note(action=action, success=success, container=container, results=results, handle=handle)
        return

    # check for 'else' condition 2
    format_esc_note(action=action, success=success, container=container, results=results, handle=handle)

    return
'''


def run_query_block(name, fmt, callback):
    """The Splunk app's "run query": the app puts the command in front of the query and URL-encodes the request."""
    return """
@phantom.playbook_block()
def %(name)s(%(sig)s):
    phantom.debug("%(name)s() called")

    %(fmt)s = phantom.get_format_data(name="%(fmt)s")

    parameters = []

    if %(fmt)s is not None:
        parameters.append({
            "query": %(fmt)s,
            "command": "| makeresults",
            "search_mode": "smart",
            "add_raw_field": True,
        })

    phantom.act("run query", parameters=parameters, name="%(name)s", assets=["%(asset)s"], callback=%(callback)s)

    return
""" % {"name": name, "sig": SIG, "fmt": fmt, "asset": SPLUNK_ASSET, "callback": callback}


def variant(v):
    """v = "splunk_app" (Splunk Show: the Splunk app's run query) or "http" (an HTTP asset to the search head's REST API)."""
    if v == "splunk_app":
        res = "run_agent:action_result.data.*."
        q2 = '| aiagent agent_name="shadowaipolicyanalyst" prompt="Finding: {0} Department: {1}" | spath input=result_1'
        q3 = ('| aiagent agent_name="shadowaipolicyanalyst" prompt="Finding: {0} Department: {1} Governance documents: {2}" '
              '| spath input=result_1')
        run = lambda nxt: run_query_block("run_agent", "format_agent_query", nxt)
        node_run = ("splunk", "Run the Launchpad agent through the Splunk app (structured output: verdict, reason, cited_documents).",
                    {"query": "format_agent_query:formatted_data", "command": "| makeresults"})
        needs = "the Splunk app asset splunk"
    else:
        res = "run_agent:action_result.data.*.parsed_response_body.results.*."
        q2 = ('search=| makeresults | aiagent agent_name="shadowaipolicyanalyst" prompt="Finding: {0} Department: {1}" '
              '| spath input=result_1&exec_mode=oneshot&output_mode=json')
        q3 = ('search=| makeresults | aiagent agent_name="shadowaipolicyanalyst" prompt="Finding: {0} Department: {1} '
              'Governance documents: {2}" | spath input=result_1&exec_mode=oneshot&output_mode=json')
        run = lambda nxt: post_block("run_agent", "format_agent_query", SEARCH_ASSET, "/services/search/jobs", FORM_HEADERS, nxt)
        node_run = ("http", "Run the Launchpad agent through the search REST API (structured output: verdict, reason, cited_documents).",
                    (SEARCH_ASSET, {"location": "/services/search/jobs", "body": "format_agent_query:formatted_data", "headers": FORM}))
        needs = "the HTTP asset splunk_rest (search head REST API)"
    verdict, reason = res + "verdict", res + "reason"
    decision = DECISION_T % {"sig": SIG, "verdict": verdict}
    part2 = (HEAD % "Shadow AI policy analysis, Part II (Agentic SOC lab): the Launchpad agent shadowaipolicyanalyst comments on every Shadow AI finding."
             + START % "format_agent_query"
             + fmt_block("format_agent_query", q2, [DESC, DEPT], "run_agent")
             + run("format_comment")
             + fmt_block("format_comment", "AI policy analysis (agent shadowaipolicyanalyst, no governance documents): {0}. {1}", [verdict, reason], "add_comment")
             + note_block("add_comment", "format_comment", "AI policy analysis")
             + FINISH)
    part3b = (HEAD % ("Shadow AI policy analysis, Part III-B (Agentic SOC lab): retrieve the AI governance documents for the user's department "
                      "from the vector store, ask the Launchpad agent shadowaipolicyanalyst for a verdict on the finding and those documents, "
                      "then close the finding as a benign positive or escalate it, with a note.")
              + START % "format_search_body"
              + fmt_block("format_search_body", '{{"query": "{0}", "department": "{1}"}}', [DESC, DEPT], "retrieve")
              + post_block("retrieve", "format_search_body", API_ASSET, "/search", JSON_HEADERS, "format_agent_query", verify=True)
              + fmt_block("format_agent_query", q3, [DESC, DEPT, "retrieve:action_result.data.*.parsed_response_body.prompt_text"], "run_agent")
              + run("decision_1")
              + decision
              + fmt_block("format_fp_note", "Verdict (agent shadowaipolicyanalyst): close as false positive. {0} Governance documents retrieved: {1}.",
                          [reason, DOC_IDS], "add_fp_note")
              + note_block("add_fp_note", "format_fp_note", "AI policy analysis: false positive", "close_finding")
              + update_block("close_finding", {"status": CLOSED_STATUS, "disposition": BENIGN_DISPOSITION})
              + fmt_block("format_esc_note", "Verdict (agent shadowaipolicyanalyst): escalate. {0} Governance documents retrieved: {1}. "
                          "An analyst must review this finding.", [reason, DOC_IDS], "add_esc_note")
              + note_block("add_esc_note", "format_esc_note", "AI policy analysis: escalate", "escalate_finding")
              + update_block("escalate_finding", {"urgency": ESCALATE_URGENCY})
              + FINISH)
    run_node = ("run_agent",) + node_run[:1] + node_run[1:2] + node_run[2:]
    return {
        "shadow_ai_policy_analysis_part2": (part2, "Agentic SOC lab Part II (baseline): the Launchpad agent comments on every Shadow AI finding.",
                                   "Run by the Mission Control automation rule for the Shadow AI detection. Needs %s, the Enterprise "
                                   "Security asset and the agent shadowaipolicyanalyst." % needs, [
            ("format_agent_query", "code", "Format block: the search that runs agent shadowaipolicyanalyst on the finding.", None),
            run_node,
            ("format_comment", "code", "Format block: the comment.", None),
            ("add_comment", "es", "Comment on the finding.", NOTE("format_comment", "AI policy analysis")),
        ]),
        "shadow_ai_policy_analysis_part3b": (part3b, "Agentic SOC lab Part III-B (false-positive detection): retrieve the governance documents, "
                                            "the agent decides, close or escalate.",
                                    "Run by the Mission Control automation rule for the Shadow AI detection. Needs the HTTP asset soclab_api "
                                    "(x-api-key; any vector-store option), %s, the Enterprise Security asset and the agent shadowaipolicyanalyst." % needs, [
            ("format_search_body", "code", "Format block: the /search request body (finding description, department).", None),
            ("retrieve", "http", "Retrieve the governance documents for the department from the vector store.",
             (API_ASSET, {"location": "/search", "body": "format_search_body:formatted_data", "headers": '{"Content-Type": "application/json"}'})),
            ("format_agent_query", "code", "Format block: the agent search with the finding and the documents.", None),
            run_node,
            ("decision_1", "code", "Decision: the agent's verdict == CLOSE_FALSE_POSITIVE.", None),
            ("format_fp_note", "code", "Format block: the false-positive note.", None),
            ("add_fp_note", "es", "Note on the finding.", NOTE("format_fp_note", "AI policy analysis: false positive")),
            ("close_finding", "es", "Close as Benign Positive - Suspicious But Expected.",
             ("update finding or investigation", {"id": "finding:finding_id", "status": CLOSED_STATUS, "disposition": BENIGN_DISPOSITION})),
            ("format_esc_note", "code", "Format block: the escalation note.", None),
            ("add_esc_note", "es", "Note on the finding.", NOTE("format_esc_note", "AI policy analysis: escalate")),
            ("escalate_finding", "es", "Raise urgency to high.", ("update finding or investigation", {"id": "finding:finding_id", "urgency": ESCALATE_URGENCY})),
        ]),
    }


def build_json(name, py, desc, notes, blocks):
    adv = lambda n, d: {"customName": n, "customNameId": 0, "description": d, "join": [], "note": d}
    loop = {"enabled": False, "exitAfterUnit": "m", "exitAfterValue": 10, "exitConditionEnabled": False,
            "exitLoopAfter": 2, "pauseUnit": "m", "pauseValue": 2}
    nodes, y = {"0": node("0", "start", {"advanced": {"join": []}, "functionName": "on_start"}, 200, 0)}, 0
    for i, (fn, kind, d, extra) in enumerate(blocks, start=1):
        y += 140
        if kind == "code":
            nodes[str(i)] = node(str(i), "code", {"advanced": adv(fn.replace("_", " "), d), "functionId": i, "functionName": fn}, 200, y)
        elif kind == "http":
            asset, params = extra
            nodes[str(i)] = node(str(i), "action", {
                "action": "post data", "actionType": "generic", "advanced": adv(fn.replace("_", " "), d), "connector": "HTTP",
                "connectorConfigs": [asset], "connectorId": HTTP_APP_ID, "connectorVersion": "v1", "functionId": i, "functionName": fn,
                "loop": loop, "parameters": params, "requiredParameters": [{"data_type": "string", "field": "location"}]}, 200, y)
        elif kind == "splunk":
            nodes[str(i)] = node(str(i), "action", {
                "action": "run query", "actionType": "investigate", "advanced": adv(fn.replace("_", " "), d), "connector": "Splunk",
                "connectorConfigs": [SPLUNK_ASSET], "connectorId": SPLUNK_APP_ID, "connectorVersion": "v1", "functionId": i,
                "functionName": fn, "loop": loop, "parameters": extra, "requiredParameters": [{"data_type": "string", "field": "query"}]}, 200, y)
        else:
            action, params = extra
            nodes[str(i)] = node(str(i), "enterpriseSecurity", {
                "action": action, "actionType": "post", "advanced": adv(fn.replace("_", " "), d), "connector": "Enterprise Security",
                "connectorConfigs": [ES_ASSET], "connectorId": ES_CONNECTOR_ID, "connectorVersion": "v1", "functionId": i,
                "functionName": fn, "loop": loop, "parameters": params, "requiredParameters": [{"data_type": "string", "field": "id"}]}, 200, y)
    nodes[str(len(blocks) + 1)] = node(str(len(blocks) + 1), "end", {"advanced": {"join": []}, "functionName": "on_finish"}, 200, y + 140)
    nodes, edges, gcc = build_canvas_from_legacy(py, nodes, default_asset=API_ASSET)
    digest = hashlib.sha1(json.dumps([nodes, edges], sort_keys=True).encode()).hexdigest()
    return {
        "blockly": False, "blockly_xml": "<xml></xml>", "category": "Uncategorized",
        "coa": {"data": {"description": desc, "edges": edges, "globalCustomCode": gcc, "hash": digest, "nodes": nodes, "notes": notes,
                         "origin": {"playbook_name": name}},
                "input_spec": None, "output_spec": None, "playbook_trigger": "artifact_created",
                "playbook_type": "es", "python_version": "3.13", "schema": "5.0.20", "version": "6.4.1.361"},
        "create_time": "2026-12-15T00:00:00.000000+00:00", "draft_mode": False,
        "labels": ["es_soar_integration"], "tags": ["agentic-soc-lab", "shadow-ai"],
    }


if __name__ == "__main__":
    for v in ("splunk_app", "http"):
        out = os.path.join(OUT, v)
        os.makedirs(out, exist_ok=True)
        for name, (py, desc, notes, blocks) in variant(v).items():
            open(os.path.join(out, name + ".py"), "w").write(py)
            with open(os.path.join(out, name + ".json"), "w") as f:
                json.dump(build_json(name, py, desc, notes, blocks), f, indent=2)
                f.write("\n")
            print("wrote", os.path.join(out, name + ".py"), "and .json")

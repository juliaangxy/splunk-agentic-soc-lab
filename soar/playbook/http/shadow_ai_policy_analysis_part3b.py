"""
Shadow AI policy analysis, Part III-B (Agentic SOC lab): retrieve the AI governance documents for the user's department from the vector store, ask the Launchpad agent shadowaipolicyanalyst for a verdict on the finding and those documents, then close the finding as a benign positive or escalate it, with a note.
"""

import phantom.rules as phantom
import json
from datetime import datetime, timedelta


@phantom.playbook_block()
def on_start(container):
    phantom.debug("on_start() called")

    format_search_body(container=container)

    return

@phantom.playbook_block()
def format_search_body(action=None, success=None, container=None, results=None, handle=None, filtered_artifacts=None, filtered_results=None, custom_function=None, loop_state_json=None, **kwargs):
    phantom.debug("format_search_body() called")

    template = """{{"query": "{0}", "department": "{1}"}}"""

    # parameter list for template variable replacement
    parameters = [
        "finding:description",
        "finding:consolidated_findings.department"
    ]

    phantom.format(container=container, template=template, parameters=parameters, name="format_search_body")

    retrieve(container=container)

    return

@phantom.playbook_block()
def retrieve(action=None, success=None, container=None, results=None, handle=None, filtered_artifacts=None, filtered_results=None, custom_function=None, loop_state_json=None, **kwargs):
    phantom.debug("retrieve() called")

    format_search_body = phantom.get_format_data(name="format_search_body")

    parameters = []

    if format_search_body is not None:
        parameters.append({
            "verify_certificate": True,
            "body": format_search_body,
            "headers": "{\"Content-Type\": \"application/json\"}",
            "location": "/search",
        })

    phantom.act("post data", parameters=parameters, name="retrieve", assets=["soclab_api"], callback=format_agent_query)

    return

@phantom.playbook_block()
def format_agent_query(action=None, success=None, container=None, results=None, handle=None, filtered_artifacts=None, filtered_results=None, custom_function=None, loop_state_json=None, **kwargs):
    phantom.debug("format_agent_query() called")

    template = """search=| makeresults | aiagent agent_name="shadowaipolicyanalyst" prompt="Finding: {0} Department: {1} Governance documents: {2}" | spath input=result_1&exec_mode=oneshot&output_mode=json"""

    # parameter list for template variable replacement
    parameters = [
        "finding:description",
        "finding:consolidated_findings.department",
        "retrieve:action_result.data.*.parsed_response_body.prompt_text"
    ]

    phantom.format(container=container, template=template, parameters=parameters, name="format_agent_query")

    run_agent(container=container)

    return

@phantom.playbook_block()
def run_agent(action=None, success=None, container=None, results=None, handle=None, filtered_artifacts=None, filtered_results=None, custom_function=None, loop_state_json=None, **kwargs):
    phantom.debug("run_agent() called")

    format_agent_query = phantom.get_format_data(name="format_agent_query")

    parameters = []

    if format_agent_query is not None:
        parameters.append({
            "body": format_agent_query,
            "headers": "{\"Content-Type\": \"application/x-www-form-urlencoded\"}",
            "location": "/services/search/jobs",
        })

    phantom.act("post data", parameters=parameters, name="run_agent", assets=["splunk_rest"], callback=decision_1)

    return

@phantom.playbook_block()
def decision_1(action=None, success=None, container=None, results=None, handle=None, filtered_artifacts=None, filtered_results=None, custom_function=None, loop_state_json=None, **kwargs):
    phantom.debug("decision_1() called")

    # check for 'if' condition 1
    found_match_1 = phantom.decision(
        container=container,
        conditions=[
            ["run_agent:action_result.data.*.parsed_response_body.results.*.verdict", "==", "CLOSE_FALSE_POSITIVE"]
        ],
        delimiter=None)

    # call connected blocks if condition 1 matched
    if found_match_1:
        format_fp_note(action=action, success=success, container=container, results=results, handle=handle)
        return

    # check for 'else' condition 2
    format_esc_note(action=action, success=success, container=container, results=results, handle=handle)

    return

@phantom.playbook_block()
def format_fp_note(action=None, success=None, container=None, results=None, handle=None, filtered_artifacts=None, filtered_results=None, custom_function=None, loop_state_json=None, **kwargs):
    phantom.debug("format_fp_note() called")

    template = """Verdict (agent shadowaipolicyanalyst): close as false positive. {0} Governance documents retrieved: {1}."""

    # parameter list for template variable replacement
    parameters = [
        "run_agent:action_result.data.*.parsed_response_body.results.*.reason",
        "retrieve:action_result.data.*.parsed_response_body.document_ids"
    ]

    phantom.format(container=container, template=template, parameters=parameters, name="format_fp_note")

    add_fp_note(container=container)

    return

@phantom.playbook_block()
def add_fp_note(action=None, success=None, container=None, results=None, handle=None, filtered_artifacts=None, filtered_results=None, custom_function=None, loop_state_json=None, **kwargs):
    phantom.debug("add_fp_note() called")

    finding_data = phantom.collect2(container=container, datapath=["finding:finding_id"])
    format_fp_note = phantom.get_format_data(name="format_fp_note")

    parameters = []

    for finding_data_item in finding_data:
        if finding_data_item[0] is not None and format_fp_note is not None:
            parameters.append({
                "id": finding_data_item[0],
                "title": "AI policy analysis: false positive",
                "content": format_fp_note,
            })

    phantom.act("add finding or investigation note", parameters=parameters, name="add_fp_note", assets=["builtin_mc_connector"], callback=close_finding)

    return

@phantom.playbook_block()
def close_finding(action=None, success=None, container=None, results=None, handle=None, filtered_artifacts=None, filtered_results=None, custom_function=None, loop_state_json=None, **kwargs):
    phantom.debug("close_finding() called")

    finding_data = phantom.collect2(container=container, datapath=["finding:finding_id"])

    parameters = []

    for finding_data_item in finding_data:
        if finding_data_item[0] is not None:
            parameters.append({
                "id": finding_data_item[0],
                "status": 5,
                "disposition": "disposition:2",
            })

    phantom.act("update finding or investigation", parameters=parameters, name="close_finding", assets=["builtin_mc_connector"])

    return

@phantom.playbook_block()
def format_esc_note(action=None, success=None, container=None, results=None, handle=None, filtered_artifacts=None, filtered_results=None, custom_function=None, loop_state_json=None, **kwargs):
    phantom.debug("format_esc_note() called")

    template = """Verdict (agent shadowaipolicyanalyst): escalate. {0} Governance documents retrieved: {1}. An analyst must review this finding."""

    # parameter list for template variable replacement
    parameters = [
        "run_agent:action_result.data.*.parsed_response_body.results.*.reason",
        "retrieve:action_result.data.*.parsed_response_body.document_ids"
    ]

    phantom.format(container=container, template=template, parameters=parameters, name="format_esc_note")

    add_esc_note(container=container)

    return

@phantom.playbook_block()
def add_esc_note(action=None, success=None, container=None, results=None, handle=None, filtered_artifacts=None, filtered_results=None, custom_function=None, loop_state_json=None, **kwargs):
    phantom.debug("add_esc_note() called")

    finding_data = phantom.collect2(container=container, datapath=["finding:finding_id"])
    format_esc_note = phantom.get_format_data(name="format_esc_note")

    parameters = []

    for finding_data_item in finding_data:
        if finding_data_item[0] is not None and format_esc_note is not None:
            parameters.append({
                "id": finding_data_item[0],
                "title": "AI policy analysis: escalate",
                "content": format_esc_note,
            })

    phantom.act("add finding or investigation note", parameters=parameters, name="add_esc_note", assets=["builtin_mc_connector"], callback=escalate_finding)

    return

@phantom.playbook_block()
def escalate_finding(action=None, success=None, container=None, results=None, handle=None, filtered_artifacts=None, filtered_results=None, custom_function=None, loop_state_json=None, **kwargs):
    phantom.debug("escalate_finding() called")

    finding_data = phantom.collect2(container=container, datapath=["finding:finding_id"])

    parameters = []

    for finding_data_item in finding_data:
        if finding_data_item[0] is not None:
            parameters.append({
                "id": finding_data_item[0],
                "urgency": "high",
            })

    phantom.act("update finding or investigation", parameters=parameters, name="escalate_finding", assets=["builtin_mc_connector"])

    return

@phantom.playbook_block()
def on_finish(container, summary):
    phantom.debug("on_finish() called")

    return

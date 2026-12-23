"""
Shadow AI policy analysis, Part II (Agentic SOC lab): the Launchpad agent shadowaipolicyanalyst comments on every Shadow AI finding.
"""

import phantom.rules as phantom
import json
from datetime import datetime, timedelta


@phantom.playbook_block()
def on_start(container):
    phantom.debug("on_start() called")

    format_agent_query(container=container)

    return

@phantom.playbook_block()
def format_agent_query(action=None, success=None, container=None, results=None, handle=None, filtered_artifacts=None, filtered_results=None, custom_function=None, loop_state_json=None, **kwargs):
    phantom.debug("format_agent_query() called")

    template = """search=| makeresults | aiagent agent_name="shadowaipolicyanalyst" prompt="Finding: {0} Department: {1}" | spath input=result_1&exec_mode=oneshot&output_mode=json"""

    # parameter list for template variable replacement
    parameters = [
        "finding:consolidated_findings.rule_description",
        "finding:consolidated_findings.department"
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

    phantom.act("post data", parameters=parameters, name="run_agent", assets=["splunk_rest"], callback=format_comment)

    return

@phantom.playbook_block()
def format_comment(action=None, success=None, container=None, results=None, handle=None, filtered_artifacts=None, filtered_results=None, custom_function=None, loop_state_json=None, **kwargs):
    phantom.debug("format_comment() called")

    template = """AI policy analysis (agent shadowaipolicyanalyst, no governance documents): {0}. {1}"""

    # parameter list for template variable replacement
    parameters = [
        "run_agent:action_result.data.*.parsed_response_body.results.*.verdict",
        "run_agent:action_result.data.*.parsed_response_body.results.*.reason"
    ]

    phantom.format(container=container, template=template, parameters=parameters, name="format_comment")

    add_comment(container=container)

    return

@phantom.playbook_block()
def add_comment(action=None, success=None, container=None, results=None, handle=None, filtered_artifacts=None, filtered_results=None, custom_function=None, loop_state_json=None, **kwargs):
    phantom.debug("add_comment() called")

    finding_data = phantom.collect2(container=container, datapath=["finding:id"])
    format_comment = phantom.get_format_data(name="format_comment")

    parameters = []

    for finding_data_item in finding_data:
        if finding_data_item[0] is not None and format_comment is not None:
            parameters.append({
                "id": finding_data_item[0],
                "title": "AI policy analysis",
                "content": format_comment,
            })

    phantom.act("add finding or investigation note", parameters=parameters, name="add_comment", assets=["builtin_mc_connector"])

    return

@phantom.playbook_block()
def on_finish(container, summary):
    phantom.debug("on_finish() called")

    return

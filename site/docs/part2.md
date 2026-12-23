# Part II: Automation at scale

Asking the agent one finding at a time does not scale. In this part a SOAR playbook asks it about **every new finding**
and writes its comment on the finding in Mission Control.

```mermaid
flowchart TB
  S((start)) --> F1[Format<br/>agent_query] --> A1[Splunk: run query<br/>run_agent] --> F2[Format<br/>comment] --> A2[ES: add note<br/>add_comment] --> E((end))
```

## 1. Create the playbook

1. In SOAR, go to **Playbooks** and select **+ Playbook**.
2. Choose the playbook type **ES** (it runs on ES findings) and name it:

    ```text
    shadow_ai_policy_analysis
    ```

In an ES playbook the finding is available as data paths: `finding:id`, and `finding:consolidated_findings.<field>` for
each of its fields.

## 2. Add the four blocks

Connect them in this order from the start block.

### Block 1: Format `agent_query`

Drag a **Format** block, rename it `agent_query`, and paste the template (one line):

```text
| aiagent agent_name="shadowaipolicyanalyst" prompt="Finding: {0} Department: {1}" | spath input=result_1
```

Add the two parameters in this order:

| Placeholder | Data path |
|---|---|
| `{0}` | `finding:consolidated_findings.rule_description` |
| `{1}` | `finding:consolidated_findings.department` |

```text
finding:consolidated_findings.rule_description
```

```text
finding:consolidated_findings.department
```

### Block 2: Action `run_agent`

Drag an **Action** block, choose app **Splunk**, action **run query**, asset `splunk`, and rename the block
`run_agent`. Set:

| Parameter | Value |
|---|---|
| query | `agent_query:formatted_data` (pick it from the data path list) |
| command | `| makeresults` |

```text
| makeresults
```

The Splunk app puts the command in front of the query, so Splunk runs
`| makeresults | aiagent ... | spath input=result_1`: one agent call per finding.

!!! note "Who runs the agent, by design"
    The search runs as the Splunk account of the `splunk` asset, not as you. On your lab stack that is `soar_admin`,
    an administrator, which is why **Read** for `admin` on the agent (Part I step 3.8) is enough. In production, give
    the asset a service account of its own instead: a role held only by that account, with the capabilities
    `run_agents`, `list_ai_commander_config` and `apply_ai_commander_command` and at least 10 concurrent searches,
    and the agent shared with that role for **Read** only. That account can run the agent and nothing else: it can't
    read other indexes, edit users or change the agent. The lab skips this because each stack's asset already signs in
    as `soar_admin`.

### Block 3: Format `comment`

Drag a **Format** block, rename it `comment`, and paste:

```text
AI policy analysis (agent shadowaipolicyanalyst): {0}. {1}
```

| Placeholder | Data path |
|---|---|
| `{0}` | `run_agent:action_result.data.*.verdict` |
| `{1}` | `run_agent:action_result.data.*.reason` |

```text
run_agent:action_result.data.*.verdict
```

```text
run_agent:action_result.data.*.reason
```

### Block 4: Action `add_comment`

Drag an **Action** block, choose app **Enterprise Security**, action **add finding or investigation note**, asset
`builtin_mc_connector`, and rename it `add_comment`. Set:

| Parameter | Value |
|---|---|
| id | `finding:id` |
| title | `AI policy analysis` |
| content | `comment:formatted_data` |

Connect `add_comment` to the end block and **Save** the playbook.

!!! note "Format blocks and curly braces"
    SOAR fills a Format block with Python's `str.format`: `{0}`, `{1}` are its placeholders, and any other curly brace
    must be doubled. The templates above have none; Part III-B has one that does.

## 3. Run it on every new Shadow AI finding

1. In ES, go to **Configure > All configurations > Splunk SOAR > Automation rules** and create a rule:

    | Field | Value |
    |---|---|
    | Name | `Shadow AI policy analysis` |
    | Trigger | Finding created |
    | Detection | `Shadow AI - Generative AI Use With Sensitive Data, Unsanctioned App or Personal Account - Rule` |
    | Playbook | `shadow_ai_policy_analysis` |

2. Turn the rule on.

## 4. Watch it work

[Send a test batch](setup.md#send-a-test-batch).

**Expected:** as the findings arrive (all within about 10 minutes), all 12 findings of your batch (*Test run: &lt;TEST_RUN&gt;*) have a note
**AI policy analysis** with the agent's verdict and reason, and none is closed. New findings from the background stream
get one too. In SOAR, open the finding's container and its playbook run to see each block's
input and output (about 30 seconds per run, most of it the agent).

The comments are useful, but every finding still lands in the analyst queue, and without the company's governance
documents the agent escalates almost all of them. Part III reduces that.

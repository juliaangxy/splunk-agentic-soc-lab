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

In an ES playbook the finding is available as data paths: `finding:finding_id` and `finding:description` for the
standard fields, and `finding:consolidated_findings.<field>` for the fields our detection adds, such as `department`.

!!! tip "Data paths can differ between ES versions"
    The paths above were tested on ES 8.7. On another version, a path may be missing from the data-path list or
    resolve to `None` in a run (for example `Department: None` in the agent's query). If that happens, search the list
    for the field (try `descr` or `dep`), use the path it offers, and check the **Action result** of the `run_agent`
    block after a run to see what the playbook really sent.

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
| `{0}` | `finding:description` |
| `{1}` | `finding:consolidated_findings.department` |

```text
finding:description
```

```text
finding:consolidated_findings.department
```

!!! warning "Check the template after you add a parameter"
    When you add a parameter row in a Format block (the **+** next to a parameter), the editor inserts its placeholder, such as `{1}`, into the template at the cursor, even if the template already has it.

### Block 2: Action `run_agent`

1. Drag an **Action** block onto the canvas. Choose app **Splunk** and action **run query**.
2. Rename the block `run_agent`.
3. **Asset:** `splunk`.
4. **query** (labelled `query*`): click inside it. A list of data paths opens. At the top of the list,
   **untick** **Filter on "splunk query"** (while it is ticked, the list hides `agent_query:formatted_data`). Select
   `agent_query` on the left, then `agent_query:formatted_data` on the right. Pick the entry **without** `.*` at the end.
5. **command:** click inside it and **type** this (don't pick anything from the list):

    ```text
    | makeresults
    ```

6. Leave every other field as it is (display, start_time and the rest), then select **Apply**.

When you are done, the two fields hold exactly this. The most common mistake is to put the data path in **command**
and leave **query** empty:

| Field | Value |
|---|---|
| query | `agent_query:formatted_data` |
| command | `| makeresults` |

The Splunk app puts the command in front of the query, so Splunk runs
`| makeresults | aiagent ... | spath input=result_1`: one agent call per finding.

!!! note "Who runs the agent, by design"
    The search runs as the Splunk account of the `splunk` asset, not as you. On your lab stack that is `soar_admin`,
    an administrator, which is why **Read** for `admin` on the agent (Part I section 3, step 4) is enough. In production, give
    the asset a service account of its own instead: a role held only by that account, with the capabilities
    `run_agents`, `list_ai_commander_config` and `apply_ai_commander_command` and at least 10 concurrent searches,
    and the agent shared with that role for **Read** only. That account can run the agent and nothing else: it can't
    read other indexes, edit users or change the agent. The lab skips this because each stack's asset already signs in
    as `soar_admin`.

### Block 3: Format `comment`

1. Drag a **Format** block and rename it `comment`.
2. Paste this into the template box:

    ```text
    AI policy analysis (agent shadowaipolicyanalyst): {0}. {1}
    ```

3. Add the two parameters. **Type** each path into its field. Don't look for it in the list: the list only shows
   sample fields, and the agent's `verdict` and `reason` appear only after a real run. `{0}` first:

    ```text
    run_agent:action_result.data.*.verdict
    ```

    then `{1}`:

    ```text
    run_agent:action_result.data.*.reason
    ```

    !!! warning "Check the template after you add a parameter"
        When you add a parameter row in a Format block (the **+** next to a parameter), the editor inserts its placeholder, such as `{1}`, into the template at the cursor, even if the template already has it.

4. Select **Apply**.

| Placeholder | Data path |
|---|---|
| `{0}` | `run_agent:action_result.data.*.verdict` |
| `{1}` | `run_agent:action_result.data.*.reason` |

### Block 4: Action `add_comment`

1. In the left toolbar, select the green **ES** icon (Enterprise Security) and drag **add finding or investigation
   note** onto the canvas. It is not in the Action block's list of apps. This action has no asset to choose.
2. Rename the block `add_comment`.
3. Fill in these three fields. For **id**, select the data-path button next to the field and choose `finding_id`
   under **finding** (the editor fills in `finding:finding_id`). Type the title; click inside **content** and pick
   `comment:formatted_data` from the list (untick **Filter on ...** at the top of the list if it is ticked, and pick the
   entry without `.*`):

    | Field | Value |
    |---|---|
    | id | `finding:finding_id` |
    | title | `AI policy analysis` |
    | content | `comment:formatted_data` |

4. Leave **files**, **ai_generated** and **notable_time** as they are, then select **Apply**.

Connect `add_comment` to the end block and **Save** the playbook.

!!! note "Format blocks and curly braces"
    SOAR fills a Format block with Python's `str.format`: `{0}`, `{1}` are its placeholders, and any other curly brace
    must be doubled. The templates above have none; Part III-B has one that does.

## 3. Run it on every new Shadow AI finding

1. In ES, go to **Configure > Splunk SOAR > Automation rules** and select the button to add a rule. The **Add automation
   rule** window opens. Fill it in from the top down.
2. **Name** (it can't be changed after you save, so check it):

    ```text
    Shadow AI policy analysis
    ```

3. **Trigger:** select **Finding created** ("Runs automation when a detection creates a finding"). Not **Post agent
   triage**.
4. **Playbook:** select the **+** next to it and choose `shadow_ai_policy_analysis`.
5. **Detection:** select the **+** next to it and choose this rule:

    ```text
    Shadow AI - Generative AI Use With Sensitive Data, Unsanctioned App or Personal Account - Rule
    ```

6. Leave **Ingestion** empty.
7. At the top right, switch the rule from **Off** to **On**, then select **Save**.

## 4. Watch it work

1. [Send a test batch](setup.md#send-a-test-batch). Note its ID, like `run-k7m2qp`: that is your `<TEST_RUN>`.
2. In ES, open **Mission Control** and wait up to 10 minutes. Your batch's findings have `Test run: <TEST_RUN>` at the
   end of their description.
3. Open one of them and look under **Notes**.
4. In SOAR, open the finding's container and its playbook run to see each block's input and output. A run takes about
   30 seconds, most of it the agent.

**Expected:** all 12 findings of your batch have a note **AI policy analysis** with the agent's verdict and reason, and
none is closed automatically. New findings from the background stream get one too.

The comments are useful, but every finding still lands in the analyst queue, and without the company's governance
documents the agent escalates almost all of them. Part III reduces that.

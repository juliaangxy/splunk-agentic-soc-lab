# Before you start

## Your lab stack

Each participant has one Splunk Enterprise Security (ES) 8.x instance paired with one Splunk SOAR instance (for example
from Splunk Show), and the admin logins for both.

ES is already paired with SOAR. You update **Python for Scientific Computing (PSC) to 4.3+** and **AI Toolkit to 6.3+**
yourself (step 1), because a stack often starts with older versions that lack the agent features. You also pair Cloud
Connect yourself (the one-time code goes to your own email), and build everything else in the lab.

## 1. Update PSC and AI Toolkit

The agent needs AI Toolkit 6.3 or later, which needs Python for Scientific Computing (PSC) 4.3 or later. Do this even
if both are already installed: the stack may have older versions.

1. In ES, go to **Apps > Find more apps** (it asks for your splunk.com sign-in). Install or update **Python for
   Scientific Computing (for Linux 64-bit)** first.
2. Then install or update **AI Toolkit**. Restart when asked.
3. Go to **Apps > Manage Apps** and check: **AI Toolkit** is 6.3 or later and **Python for Scientific Computing** is 4.3
   or later.

The **Check your stack** table (step 3) confirms both. If AI Toolkit is missing agent features later, this step is
the cause.

## 2. Load the lab data

Do this first. The lab data app simulates the CASB events and contains the ES detection. It also gives the stack the
token-signing certificate Cloud Connect needs, if the stack has none, and a page that checks the rest of your stack.

1. Download the data app package: [soc_lab_genai.tgz](downloads/soc_lab_genai.tgz). It is built from the lab repo's
   `data-app/` folder each time the guide is published. To build it yourself instead:

    ```bash
    git clone https://github.com/juliaangxy/splunk-agentic-soc-lab.git
    cd splunk-agentic-soc-lab
    bash data-app/build.sh
    ```

2. In ES, go to **Apps > Manage Apps > Install app from file**, choose the `.tgz` and select **Upload**. Restart if
   asked.
3. Check the events. Open **Search** and run:

    ```spl
    index=soc_lab sourcetype=soclab:sse:genai
    | table _time user department app app_sanctioned login instance_id instance_type activity object dlp_label dlp_matches policy_action
    ```

    **Expected:** a new event every minute, with `test_run` = `stream`. This background stream cycles through 14 kinds
    of event, so after 14 minutes you have seen them all.

4. Check the detection: **Security content > Content management**, search for `Shadow AI`.

    **Why this step matters:** the events from step 3 are only raw logs. This detection is the rule that reads them
    and raises a finding in Mission Control for each one that needs a look. Those findings are what the triage
    playbook and agents work from in the later parts, so if the rule is missing or disabled they get nothing to
    triage, and nothing else in the lab will look broken until you wonder where the findings are.

    **Expected:** **Shadow AI - Generative AI Use With Sensitive Data, Unsanctioned App or Personal Account - Rule** is
    enabled. It runs every 2 minutes and fires on sensitive data (DLP label Confidential or Restricted), an app the CASB
    catalog does not sanction, a personal app instance, or a detected secret. Open its row to see invocations and
    successes: both should be above zero a few minutes after install. (ES lists it with the type "Event-based
    detection"; that is how it labels a scheduled correlation search.)

    Suppression: for each test run, user, device, app, app instance and object, it produces at most one finding an
    hour. In the background stream (`test_run` = `stream`) that stops repeats flooding Mission Control, and each test
    batch you send has its own run ID, so it always gets its own findings. 12 of the 14 kinds of event produce a
    finding; the two everyday ones (approved tenant, Internal data) deliberately do not.

## 3. Check your stack

In ES, open **Apps > Agentic SOC Lab - Generative AI activity**. The **Check your stack** table at the top checks
everything the lab needs, every minute. For each row it shows a status (**OK**, **FIX**, **NEXT** or **CHECK**, explained
above the table) and, in the **fix** column, exactly what to do about anything that isn't ready. Do what the fix column
says; it is the instruction to follow, so this guide doesn't repeat it.

Straight after installing the app, **NEXT** on the LLM connection and agent rows and **CHECK** on the SOAR row are normal:
you create the connection and the agent in Part I, and your facilitator checks the SOAR row.

When every row is **OK** or **NEXT**, you're ready. The same check runs from **Search**: `| soclabcheck`.

## Values you need

Collect these before you start. Every `<PLACEHOLDER>` in the guide is one of them. Enter them in the form below and
the guide fills them in for you, in every code block and in what the copy buttons copy. They are kept only in this
browser (local storage); **Clear** removes them.

<div id="lab-values"></div>

| Placeholder | What it is | Where to get it | Used in |
|---|---|---|---|
| `<ES_URL>` | Your ES web address | Splunk Show stack details | All parts |
| `<SOAR_URL>` | Your SOAR web address | Splunk Show stack details | Parts II, III |
| `<API_BASE_URL>` | The vector store's API address, ending in `/lab` (options 1 and 2) or `:5003` (option 3) | Option 1: your facilitator. Option 2: your stack's output. Option 3: your container host | Part III-B |
| `<API_KEY>` | Your key for that API | Option 1: your facilitator. Option 2: your stack's `GetApiKeyCommand`. Option 3: the key you choose | Part III-B |
| `<CONTAINER_HOST>` | Option 3 only: the address of the host running the container, as SOAR sees it (a hosted SOAR cannot reach a laptop or a private address) | Your container host | Part III-B option 3 |
| `<TEST_RUN>` | The ID of your latest test batch, like `run-k7m2qp` | [Send a test batch](#send-a-test-batch) | All tests |

## Send a test batch

Each part ends with a test. Instead of waiting for the background stream, you send a **test batch**: all 14 kinds of
event, tagged with a new `test_run` ID, so you know exactly which findings to look at and how many to expect. The batch
arrives over about 5 minutes, a few events at a time like real traffic.

1. In ES, open **Apps > Agentic SOC Lab - Generative AI activity**. The app opens on **Send a test batch**.
2. Select **Send a test batch**. A search opens and lists the 14 events it queued, each with the same `test_run`, like
   `run-k7m2qp`, and when each arrives. That ID is your `<TEST_RUN>`: enter it in the form above to have the guide's searches use it.
3. **Expected:** the findings appear over the next few minutes; within about 8 minutes there are **12 findings** with
   *Test run: &lt;TEST_RUN&gt;* at the end of their description. The other 2 kinds are everyday approved use and never fire. The dashboard's **Findings from each test
   batch** table counts them for you.

You can also send a batch from **Search**:

```spl
| `soclab_send_batch`
```

Send a new batch whenever you want to test a change. Findings from the background stream keep arriving too (their
description ends in *Test run: stream*).

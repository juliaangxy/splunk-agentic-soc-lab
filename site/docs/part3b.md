# Part III-B: Governance-aware triage

Suppression handled the obvious cases. The other false positives need your company's own rules: which ChatGPT
workspace is the company's, which department has an exception for which tool, which API project is registered. Those
are in your **AI governance documents**, already ingested into a **vector store**.

In this part you change the Part II playbook so that, before it asks the agent, it **retrieves** the documents that
apply to the finding's department, and passes them to the agent. Then a **false-positive pathway** closes what the
documents approve and escalates the rest.

```mermaid
flowchart TB
  S((start)) --> F0[Format<br/>search_body] --> R[HTTP: post data<br/>retrieve] --> F1[Format<br/>agent_query] --> A1[Splunk: run query<br/>run_agent] --> D{verdict ==<br/>CLOSE_FALSE_POSITIVE}
  D -->|yes| N1[note] --> C1[close finding]
  D -->|no| N2[note] --> C2[urgency high]
  R -.->|POST /search, x-api-key| VS[(vector store)]
```

What the documents say: [The governance documents](reference/governance-documents.md).

## 1. Choose your vector store

All three options expose the same API, so the playbook is identical: `POST /search` with the header `x-api-key`, body
`{"query": "...", "department": "..."}`, returning the documents for that department (`documents`, `document_ids`, and
`prompt_text`, the documents as one line each, ready for the agent's prompt). Only the address and the key differ.

=== "Option 1: the shared lab vector store"

    Your facilitator runs one vector store (an Amazon Bedrock knowledge base behind API Gateway and Lambda) for the
    whole class and gives you:

    - `<API_BASE_URL>`, like `https://abc123defg.execute-api.us-east-1.amazonaws.com/lab`
    - `<API_KEY>`, your personal key. **Use your own, not another participant's.**

    Nothing to deploy. Go to [Test it](#test-it).

=== "Option 2: your own, with CloudFormation"

    Deploy your own copy in your AWS account: a stack that downloads the governance documents from the lab repo, builds
    an Amazon Bedrock knowledge base on S3 Vectors, and puts it behind API Gateway with an API key. It takes about 5
    minutes.

    **You need:** an AWS account with access to Amazon Bedrock's Titan Text Embeddings V2 model in the region (tested in
    `us-east-1`), and AWS CloudShell or a terminal with the AWS CLI.

    Choose your region and a name for the stack. Every command below picks them up; leave the boxes empty to use
    `us-east-1` and `soclab-kb`.

    <div id="opt2-values"></div>

    1. Get the template: download [soclab-kb-stack.yaml](downloads/soclab-kb-stack.yaml) and upload it to CloudShell
       (**Actions > Upload file**), or build it from the repo (it inlines two small Lambda functions):

        ```bash
        git clone https://github.com/juliaangxy/splunk-agentic-soc-lab.git
        cd splunk-agentic-soc-lab
        python3 kb-stack/build.py
        cp kb-stack/dist/soclab-kb-stack.yaml ~/
        cd ~
        ```

    2. Deploy it, from the folder that holds `soclab-kb-stack.yaml`:

        ```bash
        aws cloudformation deploy --region <AWS_REGION> --stack-name <STACK_NAME> \
          --template-file soclab-kb-stack.yaml --capabilities CAPABILITY_IAM \
          --parameter-overrides DocsBaseUrl=https://raw.githubusercontent.com/juliaangxy/splunk-agentic-soc-lab/main/kb/docs/
        ```

    3. Read the outputs:

        ```bash
        aws cloudformation describe-stacks --region <AWS_REGION> --stack-name <STACK_NAME> \
          --query "Stacks[0].Outputs" --output table
        ```

        **Expected:** `DocumentsIndexed` = `6`; `ApiBaseUrl` is your `<API_BASE_URL>`.

    4. Print your key (this is the `GetApiKeyCommand` output; it is your `<API_KEY>`):

        ```bash
        aws apigateway get-api-key --region <AWS_REGION> --include-value --query value --output text \
          --api-key $(aws cloudformation describe-stack-resource --region <AWS_REGION> --stack-name <STACK_NAME> \
            --logical-resource-id ApiKey --query StackResourceDetail.PhysicalResourceId --output text)
        ```

        A new key can take a minute or two to start working.

    **Cost** (approximate, `us-east-1`; check current AWS pricing): there is no hourly charge for the knowledge base on
    S3 Vectors, API Gateway, or Lambda; you pay per use.

    | Item | What drives it | A lab day (about 1,000 searches) |
    |---|---|---|
    | Titan Text Embeddings V2 | Ingesting 6 short documents once, and one short query per search | Well under $0.01 |
    | S3 Vectors | A few kilobytes stored, 1,000 queries | Well under $0.01 |
    | API Gateway (REST) | About $3.50 per million requests | Under $0.01 |
    | Lambda | 1,000 short invocations (within the free tier for most accounts) | Under $0.01 |
    | S3 (documents) | A few kilobytes | Under $0.01 |
    | **Total** | | **Cents per day; close to nothing while idle** |

    A vector store on OpenSearch Serverless would instead cost hundreds of dollars a month even when idle, which is
    why the stack uses S3 Vectors. When you are done:

    ```bash
    aws cloudformation delete-stack --region <AWS_REGION> --stack-name <STACK_NAME>
    ```

=== "Option 3: open source, in Docker"

    Run an open-source vector store yourself: a container with [Chroma](https://www.trychroma.com/) and a small API in
    front of it. It indexes the governance documents at start-up with Chroma's built-in embedding model (CPU only, no
    API keys, no cloud account).

    **You need:** a host with Docker and about 2 GB of disk that **your SOAR can reach** on TCP port 5003, for example
    a VM in the same network as SOAR, with its firewall or security group allowing SOAR's address. A laptop behind NAT
    will not work for SOAR, but is fine for trying the API.

    !!! warning "Your SOAR must be able to reach the container"
        The `retrieve` block runs on SOAR, not on your laptop, so SOAR opens the connection to the container. Wherever you
        run it, check that SOAR can get to it on TCP port 5003:

        - **SOAR in the cloud** (Splunk Show, Splunk Cloud, any hosted SOAR): it cannot reach `localhost`, a laptop behind
          NAT, or a private address such as `10.x.x.x` or `192.168.x.x`. Run the container on a host with an address SOAR
          can reach, for example a VM with a public IP, and let only SOAR's address through the firewall or security group.
        - **SOAR you host yourself:** a host on the same network works.
        - **Never `localhost` or `127.0.0.1`** as `<CONTAINER_HOST>`: that would mean SOAR's own machine.

        Step 2 (**Test connectivity** on `/health`) is the check: if it fails, nothing after it will work.

    Choose your own key (any long random string; **Generate a key** makes one) and enter the host's address. The commands
    below fill in as you type, and your key also becomes the `<API_KEY>` in the rest of the guide.

    <div id="opt3-values"></div>

    1. Build and start the container on that host:

        ```bash
        git clone https://github.com/juliaangxy/splunk-agentic-soc-lab.git
        cd splunk-agentic-soc-lab
        docker build -f vector-store-docker/Dockerfile -t soclab-vector-store .
        docker run -d --name soclab-vector-store --restart unless-stopped -p 5003:8080 \
          -e API_KEY='<DOCKER_API_KEY>' soclab-vector-store
        ```

    2. Check it:

        ```bash
        curl -s http://localhost:5003/health
        ```

        **Expected:** `{"status":"ok","documents":6}`

    Your `<API_BASE_URL>` is `http://<CONTAINER_HOST>:5003`, `<CONTAINER_HOST>` being the host's address as SOAR sees
    it. Because it is plain HTTP, the SOAR asset must not verify a server certificate (step 2).

    To load the documents straight from the lab repo instead of the copy built into the image, add
    `-e DOCS_BASE_URL='https://raw.githubusercontent.com/juliaangxy/splunk-agentic-soc-lab/main/kb/docs/'` to `docker run`.

### Test it

From any terminal that can reach the API:

```bash
curl -s -X POST "<API_BASE_URL>/search" \
  -H "x-api-key: <API_KEY>" -H "Content-Type: application/json" \
  -d '{"query": "upload to an AI service", "department": "marketing"}'
```

**Expected:** JSON whose `document_ids` include the general documents (`AI-POL-001`, `AI-REG-002`, `AI-DATA-003`,
`AI-ESC-006`) and Marketing's exception `AI-EXC-004`. With `"department": "hr"` there is no exception; with `"legal"`
there is `AI-EXC-005`. Without the header you get `403`.

## 2. Connect SOAR to it

1. In SOAR, go to **Apps**, find **HTTP**, and select **Configure New Asset**. **Asset name:**

    ```text
    soclab_api
    ```

2. Open the **Asset Settings** tab and fill in these fields. Scroll down: the form is long, and you only touch five
   of its fields. Leave every other field empty, as it is.

    | Field on the form | What to enter |
    |---|---|
    | **Base URL for making queries** (marked with a red star) | Your `<API_BASE_URL>`, for example `https://abc123defg.execute-api.us-east-1.amazonaws.com/lab`. No slash at the end. |
    | **Endpoint for test connectivity** | `/health` |
    | **Type of authentication token** | It is pre-filled with `ph-auth-token`. **Replace it** with `x-api-key` (the HTTP app sends the token as a request header with this name). |
    | **Value of authentication token** | Your `<API_KEY>`. |
    | **Verify the HTTP server certificate by default** (checkbox, further down) | Ticked for options 1 and 2 (HTTPS). **Untick** it for option 3 (plain HTTP). |

    Leave these empty: **Username** and **Password (for HTTP basic auth)**, **URL to fetch oauth token from**,
    **Client ID** and **Client Secret (for OAuth)**, and **Timeout for HTTP calls**. Leave **HTTP Method for Test Connectivity** on `GET`, **Enable mock app mode** unticked, and **Advanced** closed.

3. Select **Save** at the bottom of the form.

4. Select **Test connectivity**.

    **Expected:** *Test Connectivity Passed*. On options 1 and 2 this also proves the key, because `/health` needs it:
    a wrong key gives `403 Forbidden`.

## 3. Change the playbook

Open `shadow_ai_policy_analysis` from Part II.

### Add retrieval before the agent

Insert two blocks between the start block and `agent_query`.

**Format `search_body`.** The JSON body for the vector store. The outer braces are doubled because SOAR's Format block
uses `str.format`:

```text
{{"query": "{0}", "department": "{1}"}}
```

| Placeholder | Data path |
|---|---|
| `{0}` | `finding:description` |
| `{1}` | `finding:consolidated_findings.department` |

**Action `retrieve`.** App **HTTP**, action **post data**, asset `soclab_api`:

| Parameter | Value |
|---|---|
| location | `/search` |
| body | `search_body:formatted_data` |
| headers | `{"Content-Type": "application/json"}` |

### Give the agent the documents

Change the template of `agent_query` to:

```text
| aiagent agent_name="shadowaipolicyanalyst" prompt="Finding: {0} Department: {1} Governance documents: {2}" | spath input=result_1
```

and add a third parameter:

| Placeholder | Data path |
|---|---|
| `{2}` | `retrieve:action_result.data.*.parsed_response_body.prompt_text` |

### Add the false-positive pathway

Delete the `comment` and `add_comment` blocks, and after `run_agent` add:

**Decision.** The block has an **If** (shown on the canvas as **Condition 1**) and an **Else** (**Condition 2**). The **Else** needs nothing: it catches every other verdict. Fill in the **If** condition:

| Left | Operator | Right |
|---|---|---|
| `run_agent:action_result.data.*.verdict` | `==` | `CLOSE_FALSE_POSITIVE` |

**If** / Condition 1 (the verdict is `CLOSE_FALSE_POSITIVE`, so the agent says to close): connect three blocks in a row to this branch.

1. **Format `fp_note`.**

    Template:

    ```text
    Verdict (agent shadowaipolicyanalyst): close as false positive. {0} Governance documents retrieved: {1}.
    ```

    | Placeholder | Data path |
    |---|---|
    | `{0}` | `run_agent:action_result.data.*.reason` |
    | `{1}` | `retrieve:action_result.data.*.parsed_response_body.document_ids` |

2. **Action `add_fp_note`.**

    App Enterprise Security (green **ES** icon), action **add finding or investigation note**:

    | Field | Value |
    |---|---|
    | id | `finding:finding_id` |
    | title | `AI policy analysis: false positive` |
    | content | `fp_note:formatted_data` |

3. **Action `close_finding`.**

    App Enterprise Security, action **update finding or investigation**:

    | Field | Value |
    |---|---|
    | id | `finding:finding_id` |
    | status | `5` (Closed) |
    | disposition | `disposition:2` (Benign Positive - Suspicious But Expected) |

**Else** / Condition 2 (every other verdict, which means escalate): connect three blocks in a row to this branch.

1. **Format `esc_note`.**

    Template:

    ```text
    Verdict (agent shadowaipolicyanalyst): escalate. {0} Governance documents retrieved: {1}. An analyst must review this finding.
    ```

    | Placeholder | Data path |
    |---|---|
    | `{0}` | `run_agent:action_result.data.*.reason` |
    | `{1}` | `retrieve:action_result.data.*.parsed_response_body.document_ids` |

2. **Action `add_esc_note`.**

    App Enterprise Security, action **add finding or investigation note**:

    | Field | Value |
    |---|---|
    | id | `finding:finding_id` |
    | title | `AI policy analysis: escalate` |
    | content | `esc_note:formatted_data` |

3. **Action `escalate_finding`.**

    App Enterprise Security, action **update finding or investigation**:

    | Field | Value |
    |---|---|
    | id | `finding:finding_id` |
    | urgency | `high` |

**Save.** The automation rule from Part II already runs the playbook.

## 4. Watch it work

[Send a test batch](setup.md#send-a-test-batch).

**Expected** as the findings arrive (all within about 10 minutes), on your batch's 12 findings: **5 closed and 7 escalated**. The test batch
dashboard's **Findings from each test batch** table shows `closed` = 5 and `urgency_high` = 7 for your `<TEST_RUN>`.

- **Closed** as *Benign Positive - Suspicious But Expected*, with a note citing the documents: the upload to the company
  ChatGPT Enterprise workspace, Marketing's Claude pilot with a public press release, Zoom AI Companion, the registered
  OpenAI API project, and Legal's contract in DeepL Pro.
- **Escalated** (urgency high), with the reason: the same deck through a personal Gmail account, cardholder data in
  Copilot, unreleased earnings in the Claude pilot, an unknown meeting-notes AI with a customer call, a personal OpenAI
  key with an AWS secret, HR's salary file in DeepL Pro (Legal's exception is never even retrieved for HR), and the file
  whose name tries to pre-approve itself.

The pairs are the point: the same website, the same service, sometimes the same user, approved one minute and a breach
the next. An allowlist cannot separate them; the governance documents can. Full list:
[Expected results](reference/expected-results.md).

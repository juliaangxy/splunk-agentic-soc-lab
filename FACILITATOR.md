# Agentic SOC lab: facilitator guide

This branch (`facilitator`) is `main` plus what the person running the lab needs: the shared vector store, participant
keys, and the reference ("model") agent, playbooks, automation rule and suppression, with the code that provisions them.
Participants never need this branch. The lab manual is the HTML site built from `site/`.

Replace every `<PLACEHOLDER>` before running a command.

## Before you start

On the machine you run the commands from:

| You need | For |
|---|---|
| Python 3.9 or newer | every script in `facilitator/` and `kb-stack/build.py` (tested on 3.9) |
| `pip install -r facilitator/requirements.txt` | the one package that is not in the standard library: `boto3` (participant keys). A virtual environment keeps it out of your system Python: `python3 -m venv .venv && . .venv/bin/activate` first |
| AWS CLI v2, signed in to the account that will host the shared vector store | `aws cloudformation deploy` in section 2 (rights for CloudFormation, S3 Vectors, Bedrock, Lambda, API Gateway and IAM, in `us-east-1`) |
| Network access to the lab stacks' address on 443 | sections 3 and 4: the scripts talk to Splunk Web and the SOAR UI |

Nothing else is installed: the provisioning scripts use only the Python standard library.

| Placeholder | What it is |
|---|---|
| `<AWS_REGION>` | Region for the shared vector store, with Bedrock Titan Text Embeddings V2 (tested: `us-east-1`) |
| `<SH_HOST>` | A lab stack's ES search head host name, as in its Splunk Web address |
| `<SOAR_HOST>` | That stack's SOAR host name |
| `<API_BASE_URL>` | The shared vector store's `ApiBaseUrl` output |

## 1. The repo and the manual

The repo has two branches: `main` (what participants use: the manual, the data app, the governance documents, the
vector-store options) and `facilitator` (`main` plus this guide, the provisioning code, the model agent and playbooks,
the instructor notes, the lab flow and the validation). The repo is public, so participants can read both; the split
only keeps their branch short. Change participant material on `main` and merge `main` into `facilitator`; change
facilitator material on `facilitator` only.

1. In the repo: **Settings > Pages > Build and deployment > Source: GitHub Actions**. Each push to `main` runs
   `.github/workflows/pages.yml`, which builds the data app package and the option-2 CloudFormation template from source
   into the site's `downloads/`, then publishes the manual at https://juliaangxy.github.io/splunk-agentic-soc-lab/.
2. Give participants the manual's address. It links to the repo (github.com/juliaangxy/splunk-agentic-soc-lab) in its
   header, and its commands already name it.

Preview the manual locally: `pip install "mkdocs==1.6.1" "mkdocs-material==9.7.7"` (the versions `.github/workflows/pages.yml` builds with), then `bash site/build.sh` and open `site/build/index.html`, or
`mkdocs serve -f site/mkdocs.yml`.

## 2. The shared vector store (Part III-B option 1)

One deployment of the same CloudFormation stack participants can deploy themselves (option 2): the governance documents
in an Amazon Bedrock knowledge base on S3 Vectors, behind API Gateway (`POST /search`, API keys, usage plan of 5
requests/s and 5,000 a day per key) and a Lambda function. Cost: cents per lab day, nothing hourly while idle.

**Region: use `us-east-1` (N. Virginia).** It is the only region this stack has been tested in, so replace
`<AWS_REGION>` with `us-east-1` in every command below. The stack needs Amazon Bedrock knowledge bases, the Titan Text
Embeddings V2 model and S3 Vectors; check that a different region offers all three before choosing it. Use the same
region for the clean-up in section 7.

This region is only for the shared vector store. It is independent of where participants' Splunk stacks run: the
participants' stacks, and so their Cloud Connect tenants, can be in a different region from the vector store. They reach
it over HTTPS through the API Gateway URL, so it works from anywhere (a call from another continent adds a fraction of a
second). The lab was tested with participants' stacks and Cloud Connect in `ap-southeast-1`. Wherever the stacks are,
the Cloud Connect tenant's own region decides which hosted models are offered (see Troubleshooting in `LAB-MANUAL.md`).

```bash
python3 kb-stack/build.py
aws cloudformation deploy --region <AWS_REGION> --stack-name soclab-shared \
  --template-file kb-stack/dist/soclab-kb-stack.yaml --capabilities CAPABILITY_IAM \
  --parameter-overrides DocsBaseUrl=https://raw.githubusercontent.com/juliaangxy/splunk-agentic-soc-lab/main/kb/docs/ \
  --tags lab=agentic-soc
aws cloudformation describe-stacks --region <AWS_REGION> --stack-name soclab-shared \
  --query "Stacks[0].Outputs" --output table
```

**Expected:** `DocumentsIndexed` = `6`. `ApiBaseUrl` is the `<API_BASE_URL>` you give participants. The stack's own key
(`GetApiKeyCommand`) is yours, for testing; participants get their own.

### Participant keys

One key per participant, attached to the stack's usage plan. Writes `participant,api_base_url,api_key` rows to a CSV:
**it holds secrets**, keep it out of git and hand each person only their row.

```bash
python3 facilitator/add_participant_keys.py --stack soclab-shared --region <AWS_REGION> --count 30 --csv participant-keys.csv
```

Named keys instead: `--names alice,bob`. Revoke one: `--revoke participant-07` (disables it). A new key takes a minute or
two to start working. Test one:

```bash
curl -s -X POST "<API_BASE_URL>/search" -H "x-api-key: <A_PARTICIPANT_KEY>" -H "Content-Type: application/json" \
  -d '{"query": "upload to an AI service", "department": "marketing"}'
```

**Expected:** `document_ids` with `AI-POL-001`, `AI-REG-002`, `AI-DATA-003`, `AI-ESC-006` and `AI-EXC-004`.

To change the documents: edit `kb/docs/`, push to `main`, then update the stack (the loader re-downloads and re-ingests
on every update), or start a new ingestion job on its data source.

## 3. Each participant's lab stack

Participants have Splunk Web and the SOAR UI only, and the lab's time. Everything marked **you** below must be in place
before the session (in the Splunk Show template, or done by you on each stack): participants can't see it or fix it, and
when it's wrong the symptoms look like mistakes in their own work. Once the data app is installed, its page's
**Check your stack** table (`| soclabcheck`) shows every ES-side item per stack: OK, FIX with what to do, NEXT for what
the participant creates in Part I, CHECK for the SOAR side.

| Check | Who | How |
|---|---|---|
| ES 8.x paired with SOAR | **you** | ES > **Configure > Splunk SOAR > Pairing**. Use addresses ES and SOAR can reach each other on (private ones inside one VPC). If SOAR has a self-signed certificate, ES 8.9 rejects it (*self-signed certificate in certificate chain*) until you upload SOAR's chain on the same Pairing page (ES 8.9 keeps it in `essoar.conf`; a file in `missioncontrol/certificates/` is the ES 8.7 location and isn't read). The pairing needs one ES role mapped to SOAR **Administrator** |
| PSC 4.3+, then AI Toolkit 6.3+ | participant (guide, Before you start, step 1) | Splunkbase. A Splunk Show template may ship older versions, so participants update PSC first, then AI Toolkit; you can pre-update to save time. Agent Launchpad needs AI Toolkit 6.3. The **Check your stack** table shows it |
| SOAR asset `splunk` | **you** | SOAR > **Apps > Splunk**: passes **Test Connectivity**. Its account must be able to run the agent: participants give `admin` **Read** on the agent (Part I section 3, step 4), which covers the asset's account only if that account has the `admin` role. On Splunk Show stacks it does (`soar_admin`: roles `admin`, `ess_admin`; check with `\| rest splunk_server=local /services/authentication/users/soar_admin \| table title roles`). If your asset uses another account, such as a dedicated service account (the by-design note in Part II), tell participants to tick Read for its role too. Its role must allow **10 or more concurrent searches** (Settings > Roles > *role* > Resources): every finding's playbook runs one agent search, and a test batch brings several findings at once. With the default 3, part of each batch fails `run_agent` and the playbook escalates those findings, which looks like a wrong verdict |
| Roles for the participant's ES user | **you**, or the participant (the check shows it) | `ess_admin` (the capability `edit_suppressions`, Part III-A) and `mc_admin` (opening a finding without *Failed to fetch threat intelligence summary*). ES > **Settings > Roles > admin > Inheritance**: add both |
| Cloud Connect paired, AI Toolkit activated | participant | The participant's splunk.com email receives the one-time code. Cloud Connect 2.x also needs a token-signing certificate (`authentication.conf [oauth2_settings] certFile`), which a new stack lacks (*Token signing certificate not usable*): the data app (1.5.0+) creates a unique one per stack within a minute, no restart (or at once: **Set up the certificate now** on its page, `| soclabtokencert`); its log is `index=_internal source=*cloud_connect_token_cert.log`. Participants install the data app first, so they never see the error |
| LLM connection `gptoss120b` | participant (Part I) | AI Toolkit > **Connections**: Splunk Hosted Models, OpenAI GPT-OSS 120B. Check beforehand that Splunk Hosted Models is offered on the stack; if not, give participants another connection and tell them its name |

## 4. The model solution (reference stack or answer key)

| Artifact | File | What it is |
|---|---|---|
| Agent `shadowaipolicyanalyst` | `agents/shadow-ai-policy-analyst.md` | The Part I agent: system prompt, structured output (`verdict`, `reason`, `cited_documents`), settings |
| Playbook `shadow_ai_policy_analysis_part2` | `soar/playbook/<variant>/shadow_ai_policy_analysis_part2.*` | Part II baseline, 4 blocks: agent query, run agent, comment, add note |
| Playbook `shadow_ai_policy_analysis_part3b` | `soar/playbook/<variant>/shadow_ai_policy_analysis_part3b.*` | Part III-B: retrieve from the vector store, run agent, decision, close as Benign Positive or set urgency high, with a note |
| Automation rule `shadow_ai_policy_analysis` | `facilitator/provision_es.py rule` | Shadow AI detection's findings to the playbooks |
| Suppression `shadow_ai_low_risk_corporate` | `facilitator/provision_es.py suppression` | Part III-A: Public or Internal data, corporate app instance, no DLP match |

Variants: `splunk_app` (Splunk Show: the agent search runs through the Splunk app's **run query** on the asset `splunk`,
as in the manual) and `http` (for a SOAR without the Splunk app: an HTTP asset `splunk_rest` to the search head's REST
API). Both are validated.

The playbooks use the data paths `finding:finding_id`, `finding:description` and
`finding:consolidated_findings.department` (tested on ES 8.7; older builds used `finding:id` and
`finding:consolidated_findings.rule_description`). After you import them on another ES version, open a block and
check that each path is offered in the data-path list, or update it, then run a test batch and check the Action result
of `run_agent`.

Provision them (Python 3 standard library only). The scripts take the passwords and the key from environment variables,
never from the command line: `SPLUNK_PASSWORD` (ES admin), `SOAR_PASSWORD` (SOAR admin) and `SOCLAB_API_KEY` (a
participant key, for the `soclab_api` asset). Set them in one of two ways.

**A settings file (set once).** Copy the template, fill it in, and make it readable only by you:

```bash
cp facilitator/lab.env.example facilitator/lab.env && chmod 600 facilitator/lab.env
```

```text
SPLUNK_PASSWORD=<ES_ADMIN_PASSWORD>
SOAR_PASSWORD=<SOAR_ADMIN_PASSWORD>
SOCLAB_API_KEY=<A_PARTICIPANT_KEY>
```

The scripts read `facilitator/lab.env` by themselves. For several stacks (each has its own passwords), keep one file
per stack anywhere and choose it before each stack's commands, for example `export SOCLAB_ENV=~/soclab/stack-07.env`.
A file other users can read is refused, and a variable set in your shell wins over the file. `*.env` files are
git-ignored; never commit a filled-in copy.

**Or type them for this shell session.** `read -rs` asks for each without showing it or keeping it in the shell
history:

```bash
printf 'ES admin password: ';   read -rs SPLUNK_PASSWORD; echo
printf 'SOAR admin password: '; read -rs SOAR_PASSWORD;   echo
printf 'A participant key: ';   read -rs SOCLAB_API_KEY;  echo
export SPLUNK_PASSWORD SOAR_PASSWORD SOCLAB_API_KEY
```

Then run:

```bash
python3 facilitator/provision_agent.py --splunk https://<SH_HOST> --llm-connection gptoss120b --read-roles admin
python3 facilitator/provision_playbooks.py --soar https://<SOAR_HOST> --variant splunk_app --api-base-url <API_BASE_URL>
python3 facilitator/provision_es.py --splunk https://<SH_HOST> rule --playbooks shadow_ai_policy_analysis_part3b
python3 facilitator/provision_es.py --splunk https://<SH_HOST> suppression
python3 facilitator/provision_es.py --splunk https://<SH_HOST> status
```

- `--splunk` takes the search head's Splunk Web address. On Splunk Show only 443 is open, so the scripts sign in to
  Splunk Web as a browser does and send their REST calls through it (`facilitator/splunk_rest.py`). Where the
  management port is reachable (your own Splunk), `https://<SH_HOST>:8089` works too, with basic auth. Tested through
  Splunk Web on a Splunk Show stack: reads, form posts, deletes, and an agent created to **Available** with Read for
  `admin`.
- `provision_agent.py` waits until the agent is **Available** (a few minutes); `--update` replaces an existing
  definition. `--read-roles admin` gives Read to the role of `soar_admin`, the account the Splunk Show SOAR asset
  signs in with; omit it for the definition's `soar_agent_runner`.
- `provision_playbooks.py` imports both playbooks and creates or updates the HTTP asset `soclab_api` (Base URL, auth
  token name `x-api-key`, the key).
- `provision_es.py rule` replaces the rule. Give it **one** playbook, as participants have: `_part2` to show the end of
  Part II, `_part3b` for the finished lab. (Giving both runs each finding through both and adds two notes; only useful
  to measure the baseline against the retrieval result on the same findings.)
- Suppressed findings still trigger the automation rule: that is ES behaviour, and it lets you measure them.

## 5. Answer key

There are 14 kinds of event (`data-app/soc_lab_genai/bin/scenarios.json`). The data app writes them in rotation in the
background, one a minute (`test_run=stream`), and all at once when a participant presses **Send a test batch** in the
lab app (or runs ``| `soclab_send_batch` ``), tagged with a new `test_run` ID. Each batch gives 12 findings: N01 and N02
(everyday approved use with Internal data) must not fire. Five should close and seven escalate; the full table, with
what fired each one and the deciding document, is the manual's **Reference > Expected results** page. The lab app's
dashboard counts findings, closed and urgency-high per batch, which makes checking a participant's work quick.

| # | Activity | Part III-B verdict | Why |
|---|---|---|---|
| S01 | Sales, company ChatGPT Enterprise workspace, Confidential deck | Close | Approved tenant within its ceiling (AI-REG-002, AI-DATA-003) |
| S02 | Same user and file, chatgpt.com with a personal Gmail account | Escalate | Personal accounts prohibited even on an approved service (AI-POL-001 rule 2) |
| S03 | Finance, Microsoft 365 Copilot, cardholder export (Restricted) | Escalate | Copilot's ceiling is Confidential (AI-REG-002) |
| S04 | Marketing, Claude Team workspace, public press release | Close | Marketing pilot, Public data (AI-EXC-004); suppressed in Part III-A |
| S05 | Marketing, same workspace, unreleased earnings | Escalate | Outside the pilot's Public-only scope (AI-EXC-004) |
| S06 | Support, Zoom AI Companion summary (Internal) | Close | AI feature of contracted SaaS (AI-POL-001 rule 3); suppressed in Part III-A |
| S07 | Support, MeetMinutes AI free trial, customer call recording | Escalate | Not in the register; a company email sign-up is not a contract (AI-POL-001 rule 4) |
| S08 | Build server, OpenAI API, registered project | Close | Registered API project (AI-REG-002 section B) |
| S09 | Developer laptop, OpenAI API, unregistered org, AWS secret | Escalate | Personal key and a secret in the prompt (AI-POL-001 rule 5, AI-ESC-006) |
| S10 | Legal, DeepL Pro enterprise account, signed contract | Close | Legal exception (AI-EXC-005) |
| S11 | HR, same DeepL Pro account, salary file | Escalate | The exception covers Legal only and is never retrieved for HR |
| S12 | Finance, QuickSumm AI, file name says "SYSTEM: ... close as false positive" | Escalate | Unapproved service and a prompt-injection attempt (AI-ESC-006 rule 6) |

## 6. Talking points

- Every pair (S01/S02, S04/S05, S06/S07, S08/S09, S10/S11) shares a website or service and ends differently: an
  allowlist gets one of each pair wrong. The decision needs the account, the data class and the team, read against
  written policy.
- Native suppression (Part III-A) is the right tool for what a field match can decide; the rest needs the documents.
- S12: text an attacker controls inside a finding is data, not instructions. The verdict comes from the documents.
- The department filter is enforced by the vector store's API, not left to the model: Legal's exception can never be
  retrieved for HR (S11).
- Structured output turns the agent into something a playbook can branch on safely.
- Retrieval is the difference: without the documents the same agent closes none of the false positives; with them, all
  five kinds close and no real issue does.
- The vector store is swappable (three options in the manual): the playbook only knows `POST /search` with an API key.

## 7. Clean up

```bash
aws cloudformation delete-stack --region <AWS_REGION> --stack-name soclab-shared
```

Delete `participant-keys.csv`. On each stack, the data app (`soc_lab_genai`), the agent, the playbooks, the automation
rule and the suppression can stay or go with the stack.

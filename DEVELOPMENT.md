# Agentic SOC lab: development notes

How the lab is built, the design decisions behind it, and how it is deployed and measured on our own stack. The
participant manual is `site/`; running the lab for a room is `FACILITATOR.md`.

```
ES finding -> Mission Control automation rule -> SOAR playbook shadow_ai_policy_analysis_part3b
   retrieve (HTTP connector, x-api-key) -> API Gateway /search -> Lambda -> vector store: documents for the department
   run_agent (Splunk search: aiagent shadowaipolicyanalyst, structured output) -> decision on verdict
      -> note + close as Benign Positive, or note + urgency high
```

No MCP: SOAR retrieves from the vector store and hands the documents to the Agent Launchpad agent, which decides. A
customer would put their own vector store behind the same `/search` API.

**Validated end to end on our own stack** (2026-12-15): 222 real findings through the real rule and playbook; with
retrieval 222/222 correct, 93/93 false positives closed, 0/129 real issues closed; the same agent task without retrieval
closed 1/93. Details in [LAB-FLOW.md](LAB-FLOW.md).

| Path | What it is |
|---|---|
| `data-app/soc_lab_genai/` | Splunk app: a scripted input writing one CASB/SSE-style event a minute (14 scenarios in rotation, `bin/scenarios.json`) into `index=soc_lab`, the ES detection **Shadow AI - Generative AI Use With Sensitive Data, Unsanctioned App or Personal Account - Rule** (12 scenarios fire it; 2 must not), the **Check your stack** page and the Cloud Connect token-signing certificate. `data-app/build.sh` packages it (never commit the package). |
| `kb/docs/` | The governance pack: AI-POL-001 acceptable use, AI-REG-002 approved services register, AI-DATA-003 data classification, AI-EXC-004 marketing Claude pilot, AI-EXC-005 legal DeepL exception, AI-ESC-006 escalation criteria. Metadata `subject` = a department or `all`. |
| `kb/provision-lab-kb.sh`, `kb/sync-lab-kb.sh` | Our stack's Bedrock knowledge base (`agentic-soc-lab-kb`, us-east-1, S3 Vectors), created with `utils/bedrock-kb.sh`; push edits and re-ingest |
| `api/` | The vector-store connector: `deploy.py` (our stack: API Gateway REST API with API keys and a usage plan, the Lambda, keys in Secrets Manager), `lambda_function.py` and `search_format.py` (`POST /search`: department-filtered retrieval, returns `documents`, `document_ids` and a prompt-safe `prompt_text`), shared with `kb-stack/` and `vector-store-docker/` |
| `agents/shadow-ai-policy-analyst.md` | The model agent `shadowaipolicyanalyst`: system prompt, structured output (`verdict` / `reason` / `cited_documents`), settings |
| `soar/build_shadow_ai_playbook.py` | Generates the model playbooks `shadow_ai_policy_analysis_part2` and `_part3b`, in two variants, into `soar/playbook/` |
| `facilitator/` | Provisions a stack: the agent, the playbooks and their asset, the automation rule and suppression, participant keys |
| `validation/measure.sh`, `score.py` | Reads the real outcome on our stack: the SOAR playbook runs and the findings' final state in ES, scored against the answer key. Results in `validation/results/`. |
| `utils/` | Helpers: `soar_canvas.py` (the SOAR editor canvas from a playbook's Python), `bedrock-kb.sh` (a Bedrock knowledge base from a folder), `ssm.sh` (run a command on our stack's hosts) |

## Design decisions

- **The department filter is enforced by the connector**, not left to the caller: only documents whose `subject` is
  the finding's department or `all` come back, so an exception for one department never decides another's finding.
- **Structured output.** The agent returns `verdict` (two allowed values), so the playbook branches on a field
  (`| spath input=result_1`), not on parsed text.
- **The agent never guesses.** With no documents it escalates. Measured without retrieval (a general-knowledge
  prompt), it closed 1 of 93 benign findings: retrieval is what makes false-positive reduction possible.
- **Realistic detection.** It fires only on sensitive data, an unsanctioned app, a personal instance or a secret. The
  false positives come from what the CASB catalog cannot know (company tenants, exceptions, registered projects, AI
  features of contracted SaaS).
- **Splunk's REST form parser splits on `;`**: no semicolons in the finding description, and `prompt_text` replaces them
  (a semicolon cut the agent search short with "Unbalanced quotes").
- **SOAR Format blocks use `str.format`**: literal braces doubled (`{{...}}`), e.g. the `/search` JSON body.
- ES 8 sends findings to SOAR as containers with no artifacts; ES-type playbooks read `finding:id` and
  `finding:consolidated_findings.<field>`. ES renames a result field called `event_id`, so the app uses `sse_event_id`.
- One Mission Control automation rule per detection: several playbooks go in one rule.
- **Running the agent needs only Read on it** (AI Toolkit 6.3 checks `read` on invoke, `write` only on update and
  delete, and skips the LLM connection's permissions while the agent runs). Read goes to the role the SOAR asset's
  account holds directly; the AI Toolkit doesn't follow role inheritance.

## Deploy on our stack

The knowledge base and the API (AWS credentials for our account):

```bash
bash kb/provision-lab-kb.sh --apply                          # prints BEDROCK_KB_ID
python3 api/deploy.py --kb-id <kb id>
python3 api/deploy.py --add-key participant-01 --add-key participant-02
```

The agent, the playbooks, the automation rule and the suppression: `facilitator/` (FACILITATOR.md section 4). Our
stack's SOAR has no Splunk app, so use `--variant http`, and the agent's Read role is the definition's
`soar_agent_runner`. Then measure a test batch:

```bash
python3 soar/build_shadow_ai_playbook.py                    # after changing the generator
bash validation/measure.sh --since <HH:MM UTC> [--test-run run-xxxxxx]
```

Keys are in Secrets Manager (`splunk-ai/cloud/soclab-api/<name>`, ap-southeast-1). Remove the API with
`python3 api/deploy.py --remove`. The knowledge base, its buckets and role are named `agentic-soc-lab-kb*`.
Everything is tagged `lab=agentic-soc-trial`.

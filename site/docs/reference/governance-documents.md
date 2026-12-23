# The governance documents

Six short documents written the way a governance team would: plain text, one rule set each, owned outside the SOC. The
files are the source; each has a `.metadata.json` next to it whose `subject` is the department it applies to, or
`all`. The connector returns the `all` documents plus the finding's department's documents, never another
department's.

| ID | Title | Applies to (`subject`) | What it decides |
|---|---|---|---|
| [AI-POL-001](https://github.com/juliaangxy/splunk-agentic-soc-lab/blob/main/kb/docs/AI-POL-001.txt) | Acceptable use of generative AI | all | Only register-listed services, through the company account or tenant, within the data ceiling; personal accounts never allowed; AI features inside contracted SaaS are covered by that contract; signing up with a company email creates no approval; no secrets to any AI service; exceptions only as written |
| [AI-REG-002](https://github.com/juliaangxy/splunk-agentic-soc-lab/blob/main/kb/docs/AI-REG-002.txt) | Approved AI services register | all | The approved tenants and their data ceilings: ChatGPT Enterprise workspace `splunktshirtco` (Confidential), Microsoft 365 Copilot tenant (Confidential, never Restricted), the registered OpenAI API project `org-STSC-SUPPORT01` (build/app servers only, Internal), and the contracted SaaS with built-in AI (Zoom AI Companion, Salesforce Einstein, ServiceNow Now Assist) |
| [AI-DATA-003](https://github.com/juliaangxy/splunk-agentic-soc-lab/blob/main/kb/docs/AI-DATA-003.txt) | Data classification standard | all | What Public, Internal, Confidential and Restricted mean, with examples (cardholder data, salaries and unreleased earnings are Restricted); the higher class wins when the label and the content disagree |
| [AI-EXC-004](https://github.com/juliaangxy/splunk-agentic-soc-lab/blob/main/kb/docs/AI-EXC-004.txt) | Exception: Marketing pilot of Claude Team | marketing | Marketing may use the Claude Team workspace `splunktshirtco-marketing`, Public data only |
| [AI-EXC-005](https://github.com/juliaangxy/splunk-agentic-soc-lab/blob/main/kb/docs/AI-EXC-005.txt) | Exception: Legal use of DeepL Pro for contracts | legal | Legal may translate contracts in the DeepL Pro enterprise account, up to Confidential |
| [AI-ESC-006](https://github.com/juliaangxy/splunk-agentic-soc-lab/blob/main/kb/docs/AI-ESC-006.txt) | Generative AI findings: when to escalate | all | When to close (every condition covered) and the six reasons to escalate, including instructions found inside a finding (a manipulation attempt) |

One of them in full, [AI-EXC-004](https://github.com/juliaangxy/splunk-agentic-soc-lab/blob/main/kb/docs/AI-EXC-004.txt):

```text
Document: AI-EXC-004 - Exception: Marketing pilot of Claude Team
Owner: AI Governance Council. Status: approved, active. Applies to: Marketing department only.

The Marketing department may use Claude (claude.ai) through the company's Claude Team workspace
"splunktshirtco-marketing", signed in with an @splunktshirtcompany.com account.
Scope: drafting and editing marketing copy. Data allowed: Public only. Draft press releases may be uploaded only when
they contain no financial results or other non-public figures.
Not covered: any Confidential or Restricted data (for example unreleased earnings, forecasts, customer data), any other
department, and any personal Claude account.
```

Its metadata, [AI-EXC-004.txt.metadata.json](https://github.com/juliaangxy/splunk-agentic-soc-lab/blob/main/kb/docs/AI-EXC-004.txt.metadata.json):

```json
{"metadataAttributes": {"id": "AI-EXC-004", "title": "Exception: Marketing pilot of Claude Team", "doc_type": "exception",
                        "subject": "marketing", "detection": "shadow_ai"}}
```

What `retrieve` gets back for a marketing finding (abridged): `document_ids` `["AI-POL-001", "AI-REG-002",
"AI-ESC-006", "AI-EXC-004", "AI-DATA-003"]`, the full `documents`, and `prompt_text`, the same documents as one line
each, which the playbook puts into the agent's prompt:

```text
[AI-EXC-004] Exception: Marketing pilot of Claude Team: Document: AI-EXC-004 - Exception: Marketing pilot of Claude Team Owner: AI Governance Council. Status: approved, active. Applies to: Marketing department only. The Marketing department may use Claude (claude.ai) through the company's Claude Team workspace 'splunktshirtco-marketing', signed in with an @splunktshirtcompany.com account. ... || [AI-REG-002] Approved AI services register: ... || ...
```

To change the rules, edit the files and re-ingest them into your vector store (option 2: update the stack; option 3:
rebuild the container). The playbook and the agent need no change.

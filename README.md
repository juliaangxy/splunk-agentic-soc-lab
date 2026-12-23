# Agentic SOC lab: AI triage of Shadow AI findings

A hands-on lab on Splunk Enterprise Security and Splunk SOAR. Staff use generative AI every day, and ES raises a finding
when that use involves sensitive data, an unsanctioned app, a personal account or a secret. Many of those findings are
fine, but only your company's own AI governance documents can tell which. In this lab you build an agent in the AI
Toolkit's Agent Launchpad, automate it with a SOAR playbook, suppress the obvious cases natively, and then let the
playbook retrieve the governance documents from a vector store so the agent can close false positives and escalate the
rest.

**Start with the lab manual:** https://juliaangxy.github.io/splunk-agentic-soc-lab/

| Part | What you build |
|---|---|
| I | The Shadow AI Policy Analyst agent in Agent Launchpad; ask it about findings with SPL and chat |
| II | A four-block SOAR playbook that comments on every new finding, run by a Mission Control automation rule |
| III-A | A native ES suppression for low-risk findings |
| III-B | Retrieval from a vector store of governance documents and a false-positive pathway (close or escalate) |

## What is in this repo

| Path | What it is |
|---|---|
| `site/` | The lab manual (MkDocs Material), published to GitHub Pages by `.github/workflows/pages.yml` |
| `data-app/` | The Splunk app that writes one simulated CASB event a minute and contains the ES detection. `bash data-app/build.sh` packages it |
| `kb/docs/` | The six AI governance documents, with their metadata (`subject`: a department or `all`) |
| `api/` | The `POST /search` handler shared by the vector-store options (department-filtered retrieval) |
| `kb-stack/` | Part III-B option 2: a CloudFormation stack (Bedrock knowledge base on S3 Vectors, API Gateway, Lambda). `python3 kb-stack/build.py` builds the template |
| `vector-store-docker/` | Part III-B option 3: an open-source vector store (Chroma) in Docker behind the same API |

The `facilitator` branch adds what the person running the lab needs: the shared vector store and participant keys, and
the reference agent, playbooks, automation rule and suppression with the code that provisions them (`FACILITATOR.md`).

The company, people and documents in this lab are fictitious.

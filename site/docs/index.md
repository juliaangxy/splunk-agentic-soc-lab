# Agentic SOC lab: AI triage of Shadow AI findings

Staff use generative AI every day. Your company's secure web gateway and cloud access security broker (CASB) log every
AI upload, prompt and API call: the app's status in the CASB catalog, which app instance the user signed in to, and what
data loss prevention (DLP) found. Splunk Enterprise Security (ES) raises a finding when an AI interaction involves
sensitive data, an app the catalog does not sanction, a personal account, or a secret.

Many of those findings are fine. The CASB catalog does not know your company's own tenants, exceptions and registered
projects: those live in your AI governance documents. The same website, the same service, even the same user can be
approved one minute and a policy breach the next, depending on the account, the data and the team. No allowlist can
apply rules like that. In this lab you build an AI triage that can.

## What you build

| Part | You build | Est. time |
|---|---|---|
| [Before you start](setup.md) | Check your stack and load the lab data | 15 min |
| [I. Your own policy analyst agent](part1.md) | Watch findings arrive in Mission Control, create an agent in Agent Launchpad, and ask it about findings with SPL and chat | 40 min |
| [II. Automation at scale](part2.md) | A four-block SOAR playbook that comments on every new finding, triggered automatically | 40 min |
| [III-A. Suppress the obvious](part3a.md) | A native ES suppression rule for low-risk findings, and the search that shows them | 20 min |
| [III-B. Governance-aware triage](part3b.md) | A retrieval step from a vector store of governance documents, and a false-positive pathway that closes or escalates | 60 min |

```mermaid
flowchart TB
  CASB[CASB events] --> DET[ES detection]
  DET --> MC[Finding in Mission Control]
  MC -->|automation rule| PB[SOAR playbook]
  PB --> AG[Agent in Agent Launchpad]
  AG --> PB
  PB -->|Part II: comment| MC
  PB -->|"<span style='color:#7B2FF2'>Part III-B: retrieve</span>"| VS[(Vector store:<br/>governance documents)]
  VS --> PB
  PB -->|"<span style='color:#7B2FF2'>Part III-B: close or escalate</span>"| MC
  classDef p3b fill:#EFE5FF,stroke:#7B2FF2,color:#3B1580
  class VS p3b
  linkStyle 6,7,8 stroke:#7B2FF2,stroke-width:2px,color:#7B2FF2
```

## How to read the code blocks

Every block has a **copy** button (top right). Two kinds of brackets appear in them:

- `<LIKE_THIS>`: **a value you replace** with your own before running or saving. Each one is listed in
  [Before you start](setup.md#values-you-need) with where to get it.
- `{0}`, `{1}`, `{2}`: **leave these exactly as they are.** They are placeholders that SOAR's Format block fills in from
  the data paths listed under the block.

!!! tip "Results at every step"
    Each step says what you should see. The full list, with the expected verdict for every kind of finding, is in
    [Expected results](reference/expected-results.md).

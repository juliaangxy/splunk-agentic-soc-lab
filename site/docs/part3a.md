# Part III-A: Suppress the obvious

Some findings are low risk by any company's standards: public or internal data, through the company's own app instance,
with nothing caught by DLP. ES can take those out of the analyst queue natively, with a **suppression**: no SOAR, no AI.

## 1. Create the suppression

1. In ES, go to **Configure > Findings and investigations > Suppressions** and create a new
   suppression (field names can differ slightly between ES versions).
2. **Name:**

    ```text
    shadow_ai_low_risk_corporate
    ```

3. **Description:**

    ```text
    Shadow AI: Public or Internal data through a corporate app instance with no DLP match. Generic low-risk rule.
    ```

4. **Search** (the findings to suppress):

    ```spl
    source="Shadow AI - Generative AI Use With Sensitive Data, Unsanctioned App or Personal Account - Rule" (dlp_label="Public" OR dlp_label="Internal") instance_type="corporate" dlp_matches="none"
    ```

5. Leave the start and end time empty, and **enable** it. Save.

The rule uses no company-specific knowledge: only the data class, whether the app instance is the company's, and
whether DLP matched anything.

## 2. See what it suppresses

[Send a test batch](setup.md#send-a-test-batch).

**Expected in Mission Control:** 10 of your batch's 12 findings appear. The 2 suppressed ones are Marketing uploading a
public press release to the company's Claude workspace, and Support using Zoom AI Companion (Internal data).

To see the suppressed findings, run in **Search**:

```spl
index=notable eventtype=notable_suppression-shadow_ai_low_risk_corporate test_run="<TEST_RUN>"
| table _time rule_title user app dlp_label instance_type
```

Everything the rule has suppressed in the last hour (any test batch, and the background stream):

```spl
index=notable eventtype=notable_suppression-shadow_ai_low_risk_corporate earliest=-60m
| table _time rule_title user app dlp_label instance_type test_run
```

**Expected:** rows only for the 2 kinds of finding described above, from each batch you sent, and none with another
`dlp_label` than `Public` or `Internal`.

!!! info "Suppression hides; it does not stop automation"
    A suppressed finding still exists, and the automation rule still runs your playbook on it: it still gets an
    **AI policy analysis**. Suppression only keeps it out of the analyst queue.

## Why not suppress more?

A tempting second rule, "the app is sanctioned in the CASB catalog, the instance is corporate and the data is at most
Confidential", would also hide some benign findings. But it treats the CASB catalog as if it were the company's
decision, and it would hide, for example, an HR upload of Confidential data to a tool approved only for Legal. The
remaining false positives need the company's own rules: that is Part III-B.

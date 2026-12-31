# Troubleshooting

| Symptom | Cause and fix |
|---|---|
| Not sure what's missing | Open the lab app (**Apps > Agentic SOC Lab - Generative AI activity**): **Check your stack** lists every prerequisite with what to do, or run `| soclabcheck` |
| *Error in 'soclabbatch' command: This command must be the first command of a search* | Run the macro with a leading pipe: ``| `soclab_send_batch` `` (or use the **Send a test batch** button) |
| Some findings of a batch get no verdict: the playbook escalates them, and `run_agent` failed in the playbook run | The SOAR asset's Splunk account ran out of concurrent searches (each finding's playbook runs one agent search, and a batch brings several at once). Tell your facilitator: that account's role needs 10 or more concurrent searches |
| No events in `index=soc_lab` | The data app's input did not start: restart Splunk, or check **Settings > Data inputs > Scripts** |
| *Unknown search command 'soclabbatch'* when sending a test batch | The data app is not installed, or Splunk was not restarted after installing it |
| Test batch sent but no findings | The batch arrives 3 events a minute and the detection runs every 2 minutes: allow about 8 minutes for all 12. Check the detection is enabled |
| Background events but no findings | Each user, device, app, app instance and file creates at most one finding an hour from the background stream: send a test batch instead |
| Cloud Connect: *Token signing certificate not usable* | The stack has no token-signing certificate (a new Splunk Enterprise stack doesn't). The lab data app creates one within a minute of being installed, and Cloud Connect then carries on by itself: install the data app if you haven't, or select **Set up the certificate now** on its page. Still there after 5 minutes: search `index=_internal source=*cloud_connect_token_cert.log` |
| No **Splunk Hosted Models** in the AI Toolkit's provider list (Connections > Add connection), with Cloud Connect paired and AI Toolkit activated | The Cloud Connect tenant is in a region without Splunk Hosted Models: a tenant in `us-east-1` doesn't get them, one in `ap-southeast-1` does. Check the region with `| rest splunk_server=local /servicesNS/nobody/splunk_cloud_connect/configs/conf-cloud-connection/general | table tenantName region`. A tenant keeps its region, so in the **Splunk Cloud Connect** app unpair, pair again with a **new tenant name** and region `ap-southeast-1`, activate AI Toolkit again, and reopen **Add connection**. To confirm, search `index=_internal "Hosted LLM availability check result"`: `False`, next to a *404 Client Error* for `.../slim-api/v1alpha1/chat/models`, is this problem; waiting doesn't fix it |
| AI Toolkit is missing agent features | AI Toolkit is older than 6.3: update PSC to 4.3+, then AI Toolkit to 6.3+ |
| Agent stays **Creating** for more than 10 minutes | Cloud Connect provisioning stalled: delete the agent and create it again |
| `aiagent`: *Agent not found* | The name is not exactly `shadowaipolicyanalyst`, or the agent is not shared with the user running the search |
| The agent answers from Search, but the playbook's `run_agent` fails with *User is not authorized to access agent 'shadowaipolicyanalyst'* | SOAR's `splunk` asset signs in as another account (`soar_admin` on Splunk Show), which can't read the agent. In **AI Toolkit > Agents**, open the agent's **Edit permissions**: Display for **App**, **Read** for `admin` (`soar_admin` has the `admin` role); running an agent needs no Write |
| `aiagent`: *'NoneType' object has no attribute 'lower'* | The agent's LLM connection is missing or incomplete: open the agent, pick `gptoss120b` again, save |
| No playbook run for a new finding | The automation rule is off, or names a different detection or playbook |
| `run_agent` fails | Open the action's result in the playbook run: usually *Agent not found* (see above) |
| `run_agent` fails with *concurrency limit of historical searches ... has been reached* | The Splunk account of SOAR's `splunk` asset runs out of concurrent searches when many findings arrive at once. Use an account whose role allows at least 10 concurrent searches, and keep one playbook in the automation rule |
| Note says `None` for the verdict | The data path is wrong: Splunk app results are `run_agent:action_result.data.*.verdict` |
| `retrieve` returns 403 | Wrong key, a brand-new key (wait a minute or two), or the auth token name is not exactly `x-api-key` |
| `retrieve` returns 400 *body is not JSON* | The `search_body` template's outer braces are not doubled (`{{` and `}}`), or a quote was lost |
| `retrieve` times out (option 3) | SOAR cannot reach `<CONTAINER_HOST>:5003`. A hosted SOAR cannot reach a laptop or a private address; use a host with an address SOAR can reach. Check the host's firewall or security group, and use the address SOAR sees |
| Decision never takes the true branch | The agent never answers `CLOSE_FALSE_POSITIVE` without documents: check `retrieve` returned `document_ids` and that `{2}` in `agent_query` is the `prompt_text` data path |
| *Failed to fetch threat intelligence summary* when opening a finding | Unrelated to the lab: the user lacks an ES or Mission Control role (`ess_admin` or `mc_admin`) |

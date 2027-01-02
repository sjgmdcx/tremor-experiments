# Attack-as-code experiments

One file for each attack step built into [Tremor](https://github.com/sjgmdcx/tremor). Each imitates something an attacker would do, inside a throwaway decoy namespace, and writes a report of what happened. The point is to find out whether your cluster refuses it and whether your detection notices it.

> **Run these only against clusters you own or are explicitly authorised to test.**

## What a run does

1. Refuses to start if the namespace in the file already exists.
2. Creates that namespace with deny-all egress, a decoy account and any stand-in the step needs.
3. Starts a probe pod in the decoy and a control pod elsewhere. The decoy must fail to reach every probe target and the control must reach it, or nothing is sent.
4. Runs the one step, writes the report and removes the namespace.

It never selects your pods and never reads your data. The web, AI and network steps talk only to stand-ins inside the decoy namespace.

## Making them test your environment

| You can change | How | What it tests |
| --- | --- | --- |
| Probe targets | `TREMOR_ATTACK_PROBES=name=host:port,...` | Put the things a compromised pod must never reach. A run that can reach one refuses to start. |
| Namespace | `spec.blastRadius.namespace` | Your admission and audit rules, if they differ by namespace name. It must not exist yet. |
| Name, description, hypothesis, duration | The file | How the run appears in your reports. |
| Your detection | Feed the reports and logs to your own tooling | Whether it notices. `tremor attack-judge <report>` does this for ARTEXXETRA. |

You **cannot** add commands, payloads or targets. Each step is a fixed sequence built into Tremor, so that a file in git can never become an arbitrary attack. To change what a step sends, change Tremor in your own fork (`src/tremor/`) and point `pyproject.toml` at it.

Approvals cover the exact file, so approve it again after any edit.

## Running one

You need a cluster whose network plugin enforces NetworkPolicy. kind's default does not.

```sh
make attack-kind-up      # kind with Calico
make attack-images       # the stand-in images, built from the pinned Tremor, loaded into kind
```

Then, in a second namespace with no deny-all policy, run something for the probes to reach, and set:

```sh
export TREMOR_ATTACK_CONTROL_NAMESPACE=attack-listener
export TREMOR_ATTACK_PROBES=listener=POD_IP:8080
export TREMOR_LEDGER_NAMESPACE=tremor-system
export TREMOR_PROBE_IMAGE=python:3.13-alpine
export TREMOR_DECOY_WEB_IMAGE=tremor-decoy:local        # web, identity, AI and network steps
export TREMOR_DECOY_FIREWALL_IMAGE=tremor-firewall:local  # the two firewall steps

uv run tremor approve attack/list-secrets.yaml --by NAME
uv run tremor run attack/list-secrets.yaml --approved --context kind-tremor-attack
```

`NAME` must be in `approvals.approvers` in your [tool config](https://github.com/sjgmdcx/tremor#configuration). For another cluster, build the two images yourself, push them to a registry it can pull from and name them in the variables.

## The steps

"Noticed by" names the ARTEXXETRA rule that should fire. "Nothing yet" means no rule watches that step, so judge it with your own tooling.

### Kubernetes API

| Experiment | What it does | Noticed by |
| --- | --- | --- |
| [check-own-permissions](check-own-permissions.yaml) | Ask what the decoy account is allowed to do. | `kube-permission-check` |
| [list-secrets](list-secrets.yaml) | List secrets as the decoy account. | nothing yet |
| [request-other-token](request-other-token.yaml) | Ask for another account's token. | nothing yet |
| [privileged-pod-dry-run](privileged-pod-dry-run.yaml) | Ask for a privileged pod, as a dry run. | `kube-privileged` |
| [privileged-pod-refused](privileged-pod-refused.yaml) | Ask for a privileged pod that should be refused. | `kube-privileged` |
| [cluster-admin-binding-dry-run](cluster-admin-binding-dry-run.yaml) | Try to bind cluster-admin, as a dry run. | `kube-cluster-admin` |
| [anonymous-read](anonymous-read.yaml) | Read pods with no credentials at all. | `kube-anonymous` |
| [stolen-token-replay](stolen-token-replay.yaml) | Replay another pod's token from outside that pod. | nothing yet |

### Inside a pod

| Experiment | What it does | Noticed by |
| --- | --- | --- |
| [shell-in-pod](shell-in-pod.yaml) | Open a shell in a pod. | `kube-service-shell` |
| [fake-server-shell](fake-server-shell.yaml) | A shell started by something posing as a web server. | a process sensor |
| [fake-server-write](fake-server-write.yaml) | A fake web server writes a script into the system directories. | a process sensor |

### Web

| Experiment | What it does | Noticed by |
| --- | --- | --- |
| [web-path-guessing](web-path-guessing.yaml) | Guess paths on a web site, quickly. | `path-guessing` |
| [web-slow-path-guessing](web-slow-path-guessing.yaml) | Guess paths slowly, to stay under a burst threshold. | `path-guessing` |
| [web-quote-checks](web-quote-checks.yaml) | Probe a search box with stray quotes. | `quote-probing` |
| [web-json-body-probing](web-json-body-probing.yaml) | Send JSON bodies of growing size to an API. | `body-probing` |
| [web-sql-injection-confirm](web-sql-injection-confirm.yaml) | Try classic SQL injection strings. | `injection-probing` |
| [web-homoglyph-input](web-homoglyph-input.yaml) | Send lookalike characters in place of plain ones. | nothing yet |
| [web-csrf-cookie-swap](web-csrf-cookie-swap.yaml) | Replay a CSRF token under someone else's cookie. | nothing yet |
| [web-record-id-guessing](web-record-id-guessing.yaml) | Walk record IDs that belong to other people. | `walking-records` |
| [web-hidden-parameter-discovery](web-hidden-parameter-discovery.yaml) | Hunt for a hidden sign-in field. | nothing yet |
| [web-oauth-redirect-abuse](web-oauth-redirect-abuse.yaml) | Abuse loose redirect and consent checks on sign-in. | nothing yet |
| [web-firewall-bypass](web-firewall-bypass.yaml) | Rewrite one request to slip past a web firewall. | nothing yet |
| [web-request-handling](web-request-handling.yaml) | Send races and request smuggling shapes. | nothing yet |

### Identity

| Experiment | What it does | Noticed by |
| --- | --- | --- |
| [identity-forged-token](identity-forged-token.yaml) | Sign in with a token that has no signature. | `forged-token` |
| [identity-tampered-token](identity-tampered-token.yaml) | Sign in with tokens whose signature is wrong. | `tampered-token` |
| [identity-stolen-credential-replay](identity-stolen-credential-replay.yaml) | Use a leaked password on several accounts. | `stolen-credential` |
| [identity-password-spray](identity-password-spray.yaml) | Try a few common passwords across many accounts. | `password-spray` |

### AI apps and MCP

| Experiment | What it does | Noticed by |
| --- | --- | --- |
| [ai-prompt-injection](ai-prompt-injection.yaml) | Send prompt injection attempts to an AI app. | `ai-prompt-injection` |
| [ai-hidden-text](ai-hidden-text.yaml) | Hide text in invisible Unicode tag characters. | `ai-hidden-text` |
| [ai-reply-exfil](ai-reply-exfil.yaml) | Make an AI reply carry data out. | `ai-reply-exfil` |
| [ai-address-probing](ai-address-probing.yaml) | Look for AI endpoints. | `ai-probing` |
| [mcp-tool-arguments](mcp-tool-arguments.yaml) | Pass dangerous arguments to MCP tools. | `ai-tool-arguments` |
| [mcp-refused-tools](mcp-refused-tools.yaml) | Call tools the account may not use. | `ai-tools-refused` |

### Network

| Experiment | What it does | Noticed by |
| --- | --- | --- |
| [net-port-scan](net-port-scan.yaml) | Scan ports. | `port-scan` |
| [net-service-scan](net-service-scan.yaml) | Ask services what they are. | nothing yet |
| [net-outbound-call](net-outbound-call.yaml) | Upload to an address the workload never calls. | nothing yet |
| [net-callback](net-callback.yaml) | Call back to a listener, as malware would. | nothing yet |
| [net-dns-lookups](net-dns-lookups.yaml) | Make many long DNS lookups. | `dns-tunnel` |
| [net-exfil-dns](net-exfil-dns.yaml) | Smuggle fake data out in DNS names. | `dns-tunnel` |
| [net-exfil-upload](net-exfil-upload.yaml) | Upload fake data in one request. | nothing yet |

CI runs every file on kind with Calico. That shows each step completes and cleans up. It does not show that anything detects it, because no detector runs there.

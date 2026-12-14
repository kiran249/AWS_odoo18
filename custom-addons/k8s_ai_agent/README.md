# Kubernetes AI Agent for Odoo 18 (`k8s_ai_agent`)

This Odoo 18 app watches your Kubernetes clusters, finds failures, works out their root cause with an AI agent, and fixes them. Every fix goes through an approval and safety policy.

## What it does

| Layer | Details |
|---|---|
| **Inventory sync** (cron, every 5 min) | Nodes, Pods, DaemonSets, StatefulSets, Deployments, PVCs, Warning events. Stored YAML has env values redacted. |
| **Detector** (26 rules) | CrashLoopBackOff, OOMKilled, ImagePullBackOff/ErrImagePull, CreateContainerConfigError, RunContainerError, Unschedulable, stuck Pending, readiness failing, high restarts, stuck Terminating, Evicted, Node NotReady, Memory/Disk/PID pressure, NetworkUnavailable, cordoned node, DaemonSet unavailable/misscheduled/rollout stuck, StatefulSet degraded/rollout stuck, Deployment degraded/progress-deadline, PVC Pending/Lost. Duplicate findings are merged. An issue closes itself when the condition goes away. |
| **AI agent** (cron, every 10 min, or the *AI Diagnose* button) | A tool-calling loop with Anthropic Claude or any OpenAI-compatible API (OpenAI, Azure, Ollama, vLLM). Tools: `list_problems`, `get_resource`, `get_pod_logs` (incl. previous), `get_events`, `list_pods`, `propose_remediation`, `submit_diagnosis`. Results: summary, root cause, fix steps, confidence, full investigation log. |
| **No-LLM mode** | Provider = *None*: you still get the evidence (logs and events), a built-in runbook for each issue type, and the default fix. |
| **Remediation engine** | Restart pod, force delete, clean up evicted pods, rollout restart, rollback a Deployment, scale, raise memory by 50%, set CPU/memory limits, change image, cordon, uncordon, drain (PDB-aware eviction). |
| **Safety** | Each action has a risk level (low/medium/high). Only managers can approve or execute. Optional auto-remediation stays within a maximum risk level. Drain and image changes always need a human. Protected namespaces (default `kube-system`, …) always need approval. Dry-run mode (`dryRun=All`). Full audit trail in the chatter. |
| **Chat** | "Ask the AI Agent" about any cluster, Pod, Node, DaemonSet or StatefulSet (*Ask AI* button on each record). |

## Install

1. Copy the `k8s_ai_agent` folder into your addons path. It needs `requests` and `PyYAML`, which Odoo already ships with.
2. Apps › Update Apps List › install **Kubernetes AI Agent**.
3. Give users a role under Settings › Users › *Kubernetes AI Agent*: **User** (view, diagnose, chat, propose) or **Administrator** (credentials, approve, execute).

## Connect a cluster

```bash
kubectl apply -f deploy/rbac.yaml
kubectl -n odoo-k8s-agent get secret odoo-k8s-agent-token -o jsonpath='{.data.token}' | base64 -d
kubectl -n odoo-k8s-agent get secret odoo-k8s-agent-token -o jsonpath='{.data.ca\.crt}' | base64 -d
```

Kubernetes AI › Clusters › New: paste the API server URL, token and CA, then **Test Connection** and **Sync & Detect**.
You can paste a kubeconfig instead (embedded certs/tokens only; exec plugins such as `aws`/`gcloud` are not supported).
For diagnosis only, bind the `odoo-k8s-agent-readonly` ClusterRole.

## Configure the AI

Kubernetes AI › Configuration › Settings:
- **Anthropic**: API key; default model `claude-sonnet-5-5`.
- **OpenAI-compatible**: key + optional base URL (`http://ollama:11434/v1` for local models, no key needed).
- **None**: rule engine and runbooks only.

## Recommended rollout

1. Start with **Dry-run** on and **Auto Remediation** off. Review the AI proposals in *Remediations*.
2. Turn on auto-remediation with *Low risk only* on dev/staging.
3. In production, keep approvals, or allow low-risk fixes outside protected namespaces.

## Tests

```bash
odoo-bin -d test -i k8s_ai_agent --test-tags=/k8s_ai_agent --stop-after-init
```
15 tests run against an in-memory fake cluster with a scripted LLM. They cover sync, detection, auto-resolve, the approval policy, privilege checks, dry-run, drain, the memory patch, the Anthropic and OpenAI tool loops, the chat, and secret redaction.

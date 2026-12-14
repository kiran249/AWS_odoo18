"""Tool-calling AI agent (Anthropic Claude or any OpenAI-compatible API).

The agent investigates the cluster with read-only tools, may propose
remediations (which go through the approval / policy engine of
k8s.remediation.action) and finishes with a structured diagnosis.
"""
import json
import logging

import requests

from odoo import _, api, models

from . import k8s_rules as R
from .k8s_action import ACTION_RISK
from .k8s_client import K8sError

_logger = logging.getLogger(__name__)

MAX_TOOL_OUTPUT = 8000
PARAM = "k8s_ai_agent.%s"

SYSTEM_PROMPT = """You are KubeDoctor, a senior Site Reliability Engineer embedded in Odoo.
You troubleshoot Kubernetes clusters: Pods, Nodes, DaemonSets, StatefulSets,
Deployments and storage.

Method:
1. Gather evidence with the tools before concluding: object status/spec, events,
   current AND previous container logs, node conditions, owning controller.
2. Reason from evidence to a single most-likely root cause. Quote the decisive
   log line / event. Distinguish symptom from cause (e.g. CrashLoopBackOff is a
   symptom; a missing env var is the cause).
3. Prefer the smallest safe fix. Use propose_remediation ONLY for fixes the
   platform can apply (restart, rollout restart/undo, scale, resource limits,
   image change, cordon/uncordon/drain, cleanup). Never restart blindly when logs
   show a configuration or code error - recommend the config fix instead.
   For StatefulSets be careful: force-deleting a pod whose node is still alive
   can cause split-brain.
4. Always finish by calling submit_diagnosis exactly once.
Secrets are redacted on purpose; never ask for them. Be concise and precise."""

TOOLS = [
    {"name": "list_problems",
     "description": "List currently open issues and unhealthy pods known to the platform (cached from the last sync).",
     "parameters": {"type": "object", "properties": {
         "namespace": {"type": "string", "description": "Optional namespace filter"}}}},
    {"name": "get_resource",
     "description": "Fetch the live object (status and spec, secrets redacted) of a Pod, Node, Deployment, StatefulSet, DaemonSet, ReplicaSet, PersistentVolumeClaim, Service or Job.",
     "parameters": {"type": "object", "properties": {
         "kind": {"type": "string", "enum": ["Pod", "Node", "Deployment", "StatefulSet", "DaemonSet",
                                             "ReplicaSet", "PersistentVolumeClaim", "Service", "Job"]},
         "namespace": {"type": "string"}, "name": {"type": "string"}},
         "required": ["kind", "name"]}},
    {"name": "get_pod_logs",
     "description": "Read container logs. Use previous=true to read the crashed instance of a restarting container.",
     "parameters": {"type": "object", "properties": {
         "namespace": {"type": "string"}, "name": {"type": "string"},
         "container": {"type": "string"}, "previous": {"type": "boolean"},
         "tail_lines": {"type": "integer", "description": "default 150, max 500"}},
         "required": ["namespace", "name"]}},
    {"name": "get_events",
     "description": "Recent events, optionally for one object (by name) and/or namespace.",
     "parameters": {"type": "object", "properties": {
         "namespace": {"type": "string"}, "name": {"type": "string"},
         "warnings_only": {"type": "boolean"}}}},
    {"name": "list_pods",
     "description": "List pods with status, restarts and node. Filter by namespace, node or label selector.",
     "parameters": {"type": "object", "properties": {
         "namespace": {"type": "string"}, "node": {"type": "string"},
         "label_selector": {"type": "string"}}}},
    {"name": "propose_remediation",
     "description": "Propose a fix. It is executed automatically only if cluster policy allows; otherwise it waits for human approval.",
     "parameters": {"type": "object", "properties": {
         "action_type": {"type": "string", "enum": sorted(ACTION_RISK)},
         "target_kind": {"type": "string", "description": "Pod, Node, Deployment, StatefulSet, DaemonSet or Namespace"},
         "namespace": {"type": "string"}, "target_name": {"type": "string"},
         "container": {"type": "string"}, "replicas": {"type": "integer"},
         "memory_limit": {"type": "string"}, "cpu_limit": {"type": "string"},
         "image": {"type": "string"},
         "reason": {"type": "string", "description": "Evidence-based justification"}},
         "required": ["action_type", "target_kind", "target_name", "reason"]}},
    {"name": "submit_diagnosis",
     "description": "Final structured answer. Call once at the end.",
     "parameters": {"type": "object", "properties": {
         "summary": {"type": "string", "description": "1-2 sentence plain-language summary"},
         "root_cause": {"type": "string"},
         "recommendation": {"type": "string", "description": "Concrete steps, incl. kubectl/YAML if useful"},
         "severity": {"type": "string", "enum": ["low", "medium", "high", "critical"]},
         "confidence": {"type": "integer", "description": "0-100"}},
         "required": ["summary", "root_cause", "recommendation", "severity", "confidence"]}},
]


def _trim(obj):
    obj = json.loads(json.dumps(obj))
    md = obj.get("metadata") or {}
    md.pop("managedFields", None)
    (md.get("annotations") or {}).pop("kubectl.kubernetes.io/last-applied-configuration", None)
    spec = obj.get("spec") or {}
    for s in (spec, (spec.get("template") or {}).get("spec") or {}):
        for key in ("containers", "initContainers"):
            for c in s.get(key) or []:
                for env in c.get("env") or []:
                    if "value" in env:
                        env["value"] = "***"
    if obj.get("kind") == "Node":
        (obj.get("status") or {}).pop("images", None)
    return obj


def _clip(text, n=MAX_TOOL_OUTPUT):
    text = text if isinstance(text, str) else json.dumps(text, default=str)
    return text if len(text) <= n else text[:n // 3] + "\n...[truncated]...\n" + text[-(2 * n // 3):]


class K8sAIAgent(models.AbstractModel):
    _name = "k8s.ai.agent"
    _description = "Kubernetes AI Agent"

    # ------------------------------------------------------------ config
    @api.model
    def _cfg(self):
        icp = self.env["ir.config_parameter"].sudo()
        provider = icp.get_param(PARAM % "provider", "anthropic")
        return {
            "provider": provider,
            "api_key": icp.get_param(PARAM % "api_key", ""),
            "model": icp.get_param(PARAM % "model") or (
                "claude-sonnet-5-5" if provider == "anthropic" else "gpt-4o"),
            "base_url": (icp.get_param(PARAM % "base_url") or (
                "https://api.anthropic.com" if provider == "anthropic" else "https://api.openai.com/v1")).rstrip("/"),
            "max_steps": int(icp.get_param(PARAM % "max_steps", 10) or 10),
            "timeout": int(icp.get_param(PARAM % "timeout", 120) or 120),
        }

    @api.model
    def _llm_enabled(self, cfg):
        if cfg["provider"] == "none":
            return False
        # local OpenAI-compatible servers (Ollama, vLLM) may not need a key
        return bool(cfg["api_key"]) or cfg["provider"] == "openai"

    # ------------------------------------------------------------ public
    @api.model
    def _diagnose_issue(self, issue, auto=False):
        cfg = self._cfg()
        if not self._llm_enabled(cfg):
            return self._rule_based_diagnosis(issue)
        c = issue.cluster_id
        prompt = (
            "Investigate and diagnose this Kubernetes issue.\n\n"
            "Cluster: {cl} (env: {env}, k8s {ver})\nIssue type: {t}\nSeverity (detector): {sev}\n"
            "Resource: {kind} {ns}/{name}\nContainer: {cont}\nNode: {node}\nOwner: {okind} {oname}\n"
            "Symptom: {msg}\nEvidence: {ev}\n\nRunbook hint: {pb}\n\n"
            "Policy: protected namespaces = {prot}; auto-remediation = {auto} (max risk {risk}). "
            "Propose at most 2 remediations, then call submit_diagnosis."
        ).format(cl=c.name, env=c.environment, ver=c.k8s_version or "?", t=issue.issue_type,
                 sev=issue.severity, kind=issue.resource_kind, ns=issue.namespace or "-",
                 name=issue.resource_name, cont=issue.container or "-", node=issue.node_name or "-",
                 okind=issue.owner_kind or "-", oname=issue.owner_name or "-", msg=issue.message,
                 ev=issue.evidence or "-", pb=issue.playbook, prot=c.protected_namespaces or "none",
                 auto="ON" if c.auto_remediate else "OFF", risk=c.auto_remediate_max_risk)
        return self._run(c, prompt, issue=issue, cfg=cfg)

    @api.model
    def _chat(self, cluster, history, question):
        """history: list of (role, content) with role in user/assistant."""
        cfg = self._cfg()
        if not self._llm_enabled(cfg):
            return {"text": _("No AI provider configured. Go to Settings › Kubernetes AI and set an "
                              "API key. Meanwhile, use the issue runbooks."), "transcript": ""}
        return self._run(cluster, question, history=history, cfg=cfg, require_diagnosis=False)

    # ------------------------------------------------------------ fallback
    @api.model
    def _rule_based_diagnosis(self, issue):
        lines = []
        try:
            with issue.cluster_id._get_client() as client:
                if issue.resource_kind == "Pod" and issue.namespace:
                    try:
                        logs = client.get_pod_logs(issue.namespace, issue.resource_name,
                                                   container=issue.container or None,
                                                   previous=issue.issue_type in ("crashloop", "oom", "high_restarts"),
                                                   tail_lines=40)
                        lines.append("Last logs:\n" + _clip(logs, 3000))
                    except K8sError as e:
                        lines.append("Logs unavailable: %s" % e)
                evs = self._tool_get_events(client, issue.cluster_id,
                                            {"namespace": issue.namespace, "name": issue.resource_name})
                lines.append("Events:\n" + evs)
        except Exception as e:  # noqa: BLE001
            lines.append("Cluster not reachable: %s" % e)
        if issue.suggested_action:
            try:
                self.env["k8s.remediation.action"]._propose_for_issue(
                    issue, issue.suggested_action, reason="Runbook default (no AI provider configured)",
                    proposed_by="rule")
            except Exception as e:  # noqa: BLE001
                lines.append("Could not propose default fix: %s" % e)
        return {
            "text": issue.message,
            "diagnosis": {"summary": issue.message, "root_cause": "(rule engine) " + (issue.playbook or ""),
                          "recommendation": issue.playbook, "severity": issue.severity, "confidence": 40},
            "transcript": "\n\n".join(lines),
        }

    # ------------------------------------------------------------ loop
    @api.model
    def _run(self, cluster, prompt, issue=None, history=None, cfg=None, require_diagnosis=True):
        cfg = cfg or self._cfg()
        state = {"cluster": cluster, "issue": issue, "diagnosis": None, "transcript": []}
        provider = cfg["provider"]
        msgs = []
        for role, content in history or []:
            msgs.append({"role": role, "content": content})
        msgs.append({"role": "user", "content": prompt})
        if provider != "anthropic":
            msgs.insert(0, {"role": "system", "content": SYSTEM_PROMPT})
        final_text = ""
        with cluster._get_client(dry_run=False) as client:
            state["client"] = client
            for step in range(cfg["max_steps"]):
                text, calls, assistant_msg = self._llm_call(cfg, msgs)
                if text:
                    final_text = text
                msgs.append(assistant_msg)
                if not calls:
                    if require_diagnosis and not state["diagnosis"] and step < cfg["max_steps"] - 1:
                        msgs.append({"role": "user", "content": "Please call submit_diagnosis now."})
                        continue
                    break
                results = []
                for call in calls:
                    out = self._exec_tool(state, call["name"], call["args"])
                    state["transcript"].append("▶ %s(%s)\n%s" % (
                        call["name"], json.dumps(call["args"], ensure_ascii=False)[:300], _clip(out, 600)))
                    results.append((call["id"], out))
                if provider == "anthropic":
                    msgs.append({"role": "user", "content": [
                        {"type": "tool_result", "tool_use_id": i, "content": _clip(o)} for i, o in results]})
                else:
                    for i, o in results:
                        msgs.append({"role": "tool", "tool_call_id": i, "content": _clip(o)})
                if state["diagnosis"] and require_diagnosis:
                    break
        diag = state["diagnosis"]
        if diag and not final_text:
            final_text = diag.get("summary", "")
        return {"text": final_text, "diagnosis": diag, "transcript": "\n\n".join(state["transcript"])}

    # ------------------------------------------------------------ providers
    @api.model
    def _llm_call(self, cfg, msgs):
        """Return (text, [ {id,name,args} ], assistant_message_to_append)."""
        if cfg["provider"] == "anthropic":
            body = {"model": cfg["model"], "max_tokens": 4096, "system": SYSTEM_PROMPT,
                    "tools": [{"name": t["name"], "description": t["description"],
                               "input_schema": t["parameters"]} for t in TOOLS],
                    "messages": msgs}
            headers = {"x-api-key": cfg["api_key"], "anthropic-version": "2023-06-01",
                       "content-type": "application/json"}
            url = cfg["base_url"] + "/v1/messages"
            data = self._post(url, headers, body, cfg["timeout"])
            content = data.get("content") or []
            text = "\n".join(b.get("text", "") for b in content if b.get("type") == "text").strip()
            calls = [{"id": b["id"], "name": b["name"], "args": b.get("input") or {}}
                     for b in content if b.get("type") == "tool_use"]
            return text, calls, {"role": "assistant", "content": content}
        # OpenAI-compatible
        body = {"model": cfg["model"], "messages": msgs,
                "tools": [{"type": "function", "function": t} for t in TOOLS]}
        headers = {"content-type": "application/json"}
        if cfg["api_key"]:
            headers["Authorization"] = "Bearer %s" % cfg["api_key"]
        data = self._post(cfg["base_url"] + "/chat/completions", headers, body, cfg["timeout"])
        msg = (data.get("choices") or [{}])[0].get("message") or {}
        calls = []
        for tc in msg.get("tool_calls") or []:
            fn = tc.get("function") or {}
            try:
                args = json.loads(fn.get("arguments") or "{}")
            except ValueError:
                args = {}
            calls.append({"id": tc.get("id"), "name": fn.get("name"), "args": args})
        assistant = {"role": "assistant", "content": msg.get("content") or ""}
        if msg.get("tool_calls"):
            assistant["tool_calls"] = msg["tool_calls"]
        return (msg.get("content") or "").strip(), calls, assistant

    @api.model
    def _post(self, url, headers, body, timeout):
        try:
            resp = requests.post(url, headers=headers, json=body, timeout=timeout)
        except requests.RequestException as e:
            raise K8sError("AI provider unreachable: %s" % e)
        if resp.status_code >= 400:
            raise K8sError("AI provider error HTTP %s: %s" % (resp.status_code, resp.text[:500]))
        return resp.json()

    # ------------------------------------------------------------ tools
    @api.model
    def _exec_tool(self, state, name, args):
        method = getattr(self, "_tool_%s" % name, None)
        if not method:
            return "Unknown tool %s" % name
        try:
            if name in ("propose_remediation", "submit_diagnosis", "list_problems"):
                return method(state, args)
            return method(state["client"], state["cluster"], args)
        except K8sError as e:
            return "ERROR: %s" % e
        except Exception as e:  # noqa: BLE001
            _logger.exception("Tool %s failed", name)
            return "ERROR (%s): %s" % (type(e).__name__, e)

    def _tool_list_problems(self, state, args):
        cluster = state["cluster"]
        dom = [("cluster_id", "=", cluster.id), ("state", "in", ("new", "diagnosing", "diagnosed", "remediating"))]
        pdom = [("cluster_id", "=", cluster.id), ("is_problem", "=", True)]
        if args.get("namespace"):
            dom.append(("namespace", "=", args["namespace"]))
            pdom.append(("namespace", "=", args["namespace"]))
        issues = self.env["k8s.issue"].search(dom, limit=50)
        pods = self.env["k8s.pod"].search(pdom, limit=50)
        nodes = self.env["k8s.node"].search([("cluster_id", "=", cluster.id)])
        return json.dumps({
            "nodes": [{"name": n.name, "status": n.status, "cordoned": n.unschedulable,
                       "pressure": [p for p, v in (("memory", n.memory_pressure), ("disk", n.disk_pressure),
                                                   ("pid", n.pid_pressure)) if v]} for n in nodes],
            "open_issues": [{"type": i.issue_type, "severity": i.severity, "kind": i.resource_kind,
                             "namespace": i.namespace, "name": i.resource_name, "message": i.message}
                            for i in issues],
            "problem_pods": [{"namespace": p.namespace, "name": p.name, "status": p.status,
                              "ready": p.ready, "restarts": p.restart_count, "node": p.node_name}
                             for p in pods],
            "last_sync": str(cluster.last_sync),
        })

    def _tool_get_resource(self, client, cluster, args):
        return json.dumps(_trim(client.get_object(args["kind"], args.get("namespace"), args["name"])))

    def _tool_get_pod_logs(self, client, cluster, args):
        tail = max(10, min(int(args.get("tail_lines") or 150), 500))
        logs = client.get_pod_logs(args["namespace"], args["name"], container=args.get("container"),
                                   previous=bool(args.get("previous")), tail_lines=tail)
        return logs or "(no log output)"

    def _tool_get_events(self, client, cluster, args):
        sel = []
        if args.get("name"):
            sel.append("involvedObject.name=%s" % args["name"])
        if args.get("warnings_only"):
            sel.append("type=Warning")
        evs = client.list_events(args.get("namespace") or None,
                                 field_selector=",".join(sel) or None, max_items=200)
        evs.sort(key=lambda e: e.get("lastTimestamp") or e.get("eventTime") or "", reverse=True)
        out = ["%s %s %s/%s x%s: %s" % (e.get("lastTimestamp") or e.get("eventTime"), e.get("type"),
                                        (e.get("involvedObject") or {}).get("kind"),
                                        (e.get("involvedObject") or {}).get("name"), e.get("count") or 1,
                                        (e.get("reason") or "") + " - " + (e.get("message") or "")[:300])
               for e in evs[:40]]
        return "\n".join(out) or "(no events)"

    def _tool_list_pods(self, client, cluster, args):
        sel = "spec.nodeName=%s" % args["node"] if args.get("node") else None
        path_ns = args.get("namespace") or None
        if args.get("label_selector"):
            pods = client.list_all(client._ns_path("/api/v1", path_ns, "pods"),
                                   {"labelSelector": args["label_selector"],
                                    **({"fieldSelector": sel} if sel else {})}, max_items=300)
        else:
            pods = client.list_pods(path_ns, field_selector=sel)
        rows = []
        for p in pods[:150]:
            css = (p.get("status") or {}).get("containerStatuses") or []
            rows.append("%s/%s  %s  ready=%d/%d  restarts=%d  node=%s" % (
                p["metadata"]["namespace"], p["metadata"]["name"], R.pod_display_status(p),
                sum(1 for c in css if c.get("ready")), len(css),
                sum(c.get("restartCount") or 0 for c in css), (p.get("spec") or {}).get("nodeName")))
        return "\n".join(rows) or "(no pods)"

    def _tool_propose_remediation(self, state, args):
        cluster, issue = state["cluster"], state["issue"]
        Action = self.env["k8s.remediation.action"].sudo()
        params = {k: args.get(k) for k in ("target_kind", "namespace", "target_name", "container",
                                           "replicas", "memory_limit", "cpu_limit", "image")}
        if args.get("action_type") not in ACTION_RISK:
            return "ERROR: unknown action_type"
        if issue:
            act = Action._propose_for_issue(issue, args["action_type"], reason=args.get("reason"),
                                            proposed_by="ai", **params)
        else:
            vals = {k: v for k, v in params.items() if v}
            vals.update({"cluster_id": cluster.id, "action_type": args["action_type"],
                         "reason": args.get("reason"), "proposed_by": "ai"})
            act = Action.create(vals)
            act.action_submit()
        suffix = ""
        if act.result:
            suffix = " result=%s" % act.result
        elif act.state == "to_approve":
            suffix = " (waiting for human approval)"
        return "Remediation #%s '%s' risk=%s state=%s%s" % (act.id, act.name, act.risk, act.state, suffix)

    def _tool_submit_diagnosis(self, state, args):
        state["diagnosis"] = args
        return "Diagnosis recorded."

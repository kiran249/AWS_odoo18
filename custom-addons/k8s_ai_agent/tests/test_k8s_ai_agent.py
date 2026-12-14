import copy
import json
import re
from unittest.mock import patch

from odoo.exceptions import AccessError
from odoo.tests import TransactionCase, new_test_user, tagged

from ..models.k8s_client import K8sClient, K8sError
from . import fixtures as F


class FakeK8s(K8sClient):
    """K8sClient whose transport is an in-memory cluster. All higher level
    client logic (drain, rollout restart, resources patch...) is the real code."""

    def __init__(self, data, dry_run=False):
        self.data, self.calls, self.dry_run, self._tmp = data, [], dry_run, []
        self.server = "https://fake"

    def close(self):
        pass

    def _items(self, res, ns=None):
        key = {"nodes": "nodes", "pods": "pods", "daemonsets": "daemonsets", "statefulsets": "statefulsets",
               "deployments": "deployments", "persistentvolumeclaims": "pvcs", "events": "events",
               "replicasets": "replicasets"}[res]
        items = self.data.get(key, [])
        return [i for i in items if not ns or i["metadata"].get("namespace") == ns]

    def _transport(self, method, path, params, body, content_type, raw):
        params = params or {}
        if method != "GET":
            self.calls.append((method, path, body, dict(params)))
            return {}
        if path == "/version":
            return {"gitVersion": "v1.31.2"}
        m = re.match(r"^/(?:api|apis/apps)/v1(?:/namespaces/([^/]+))?/([a-z]+)(?:/([^/]+))?(?:/(log))?$", path)
        if not m:
            raise K8sError("404 %s" % path, status=404)
        ns, res, name, log = m.groups()
        if log:
            return "2026-12-14T10:00:00Z java.lang.OutOfMemoryError: Java heap space"
        items = self._items(res, ns)
        if name:
            for i in items:
                if i["metadata"]["name"] == name:
                    return copy.deepcopy(i)
            raise K8sError("%s %s not found" % (res, name), status=404)
        sel = params.get("fieldSelector") or ""
        if sel.startswith("spec.nodeName="):
            items = [i for i in items if (i.get("spec") or {}).get("nodeName") == sel.split("=", 1)[1]]
        elif sel.startswith("status.phase="):
            items = [i for i in items if (i.get("status") or {}).get("phase") == sel.split("=", 1)[1]]
        return {"items": copy.deepcopy(items), "metadata": {}}


@tagged("post_install", "-at_install", "k8s")
class TestK8sAgent(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.cluster = cls.env["k8s.cluster"].create({
            "name": "test-cluster", "api_server": "https://fake", "token": "t",
        })
        cls.data = F.unhealthy_cluster()
        cls.data["deployments"].append(F.deployment("api"))
        cls.fake = None

    def _patch_client(self, data=None):
        test = self
        data = data if data is not None else self.data

        def _get_client(rec, dry_run=None):
            test.fake = FakeK8s(data, dry_run=bool(rec.dry_run if dry_run is None else dry_run))
            test.fakes.append(test.fake)
            return test.fake
        self.fakes = []
        p = patch.object(type(self.env["k8s.cluster"]), "_get_client", _get_client)
        p.start()
        self.addCleanup(p.stop)

    def _mutations(self):
        return [c for f in self.fakes for c in f.calls]

    # ------------------------------------------------------------------
    def test_01_sync_inventory_and_detect(self):
        self._patch_client()
        self.cluster.action_test_connection()
        self.assertEqual(self.cluster.state, "connected")
        self.assertEqual(self.cluster.k8s_version, "v1.31.2")
        self.cluster.action_sync()
        self.assertEqual(self.cluster.node_count, 3)
        self.assertEqual(self.cluster.node_ready_count, 2)
        self.assertEqual(self.cluster.pod_count, 8)
        self.assertEqual(self.cluster.daemonset_count, 2)
        self.assertEqual(self.cluster.statefulset_count, 2)
        pod = self.env["k8s.pod"].search([("name", "=", "web-7d9f8c6b5-abcde")])
        self.assertEqual(pod.status, "CrashLoopBackOff")
        self.assertTrue(pod.is_problem)
        self.assertEqual(pod.node_id.name, "worker-1")
        self.assertEqual((pod.owner_kind, pod.owner_name), ("Deployment", "web"))
        self.assertNotIn("s3cr3t", pod.manifest, "secrets must be redacted in stored YAML")
        healthy = self.env["k8s.pod"].search([("name", "=", "healthy-1")])
        self.assertFalse(healthy.is_problem)
        ds = self.env["k8s.daemonset"].search([("name", "=", "fluent-bit")])
        self.assertEqual(ds.health, "degraded")
        node = self.env["k8s.node"].search([("name", "=", "worker-1")])
        self.assertAlmostEqual(node.cpu_allocatable, 3.92)
        issues = self.cluster.issue_ids
        self.assertGreaterEqual(len(issues), 13)
        self.assertIn("critical", issues.mapped("severity"))
        self.assertLess(self.cluster.health_score, 50)

        # second sync must not duplicate issues
        n = len(issues)
        self.cluster.action_sync()
        self.assertEqual(len(self.cluster.issue_ids), n)
        self.assertEqual(issues.filtered(lambda i: i.issue_type == "crashloop").occurrences, 2)

    def test_02_auto_resolve_when_cluster_recovers(self):
        self._patch_client()
        self.cluster.action_sync()
        open_before = self.cluster.issue_ids.filtered(lambda i: i.state == "new")
        self.assertTrue(open_before)
        self._patch_client(F.healthy_cluster())
        self.cluster.action_sync()
        self.assertEqual(set(open_before.mapped("state")), {"resolved"})
        self.assertEqual(self.cluster.node_count, 2)
        self.assertEqual(self.cluster.open_issue_count, 0)
        self.assertEqual(self.cluster.health_score, 100)

    def test_03_runbook_fix_waits_for_approval_then_executes(self):
        self._patch_client()
        self.cluster.action_sync()
        crash = self.cluster.issue_ids.filtered(lambda i: i.issue_type == "crashloop")
        crash.action_propose_default_fix()
        action = crash.action_ids
        self.assertEqual(action.action_type, "rollout_restart")
        self.assertEqual((action.target_kind, action.target_name), ("Deployment", "web"))
        self.assertEqual(action.state, "to_approve")
        self.assertEqual(crash.state, "remediating")
        self.assertFalse(self._mutations())
        # regular user cannot execute
        user = new_test_user(self.env, login="k8s_viewer", groups="k8s_ai_agent.group_k8s_user")
        with self.assertRaises(AccessError):
            action.with_user(user).action_execute()
        action.action_execute()  # admin = manager
        self.assertEqual(action.state, "done")
        method, path, body, _ = self._mutations()[0]
        self.assertEqual((method, path), ("PATCH", "/apis/apps/v1/namespaces/shop/deployments/web"))
        self.assertIn("kubectl.kubernetes.io/restartedAt",
                      body["spec"]["template"]["metadata"]["annotations"])

    def test_04_auto_remediation_policy(self):
        self._patch_client()
        self.cluster.write({"auto_remediate": True, "auto_remediate_max_risk": "low"})
        self.cluster.action_sync()
        Action = self.env["k8s.remediation.action"]
        crash = self.cluster.issue_ids.filtered(lambda i: i.issue_type == "crashloop")
        a1 = Action._propose_for_issue(crash, "rollout_restart", "test", proposed_by="ai")
        self.assertEqual(a1.state, "done")
        self.assertTrue(a1.auto_executed)
        # medium risk -> needs approval
        oom = self.cluster.issue_ids.filtered(lambda i: i.issue_type == "oom")
        a2 = Action._propose_for_issue(oom, "increase_memory", "test", proposed_by="ai")
        self.assertEqual(a2.state, "to_approve")
        # protected namespace -> needs approval even if low risk
        ds = self.cluster.issue_ids.filtered(lambda i: i.issue_type == "node_not_ready")
        a3 = Action.create({"cluster_id": self.cluster.id, "action_type": "restart_pod", "target_kind": "Pod",
                            "namespace": "kube-system", "target_name": "coredns-1", "proposed_by": "ai"})
        a3.action_submit()
        self.assertEqual(a3.state, "to_approve")
        self.assertTrue(ds)
        # user proposals are never auto-executed
        a4 = Action.create({"cluster_id": self.cluster.id, "action_type": "restart_pod", "target_kind": "Pod",
                            "namespace": "shop", "target_name": "healthy-1", "proposed_by": "user"})
        a4.action_submit()
        self.assertEqual(a4.state, "to_approve")
        # duplicate proposal is deduplicated
        self.assertEqual(Action._propose_for_issue(oom, "increase_memory", "again"), a2)
        # non-manager cannot spoof the AI to obtain auto-execution
        user = new_test_user(self.env, login="k8s_viewer2", groups="k8s_ai_agent.group_k8s_user")
        a5 = Action.with_user(user).create({"cluster_id": self.cluster.id, "action_type": "restart_pod",
                                            "target_kind": "Pod", "namespace": "shop",
                                            "target_name": "healthy-1", "proposed_by": "ai"})
        self.assertEqual(a5.proposed_by, "user")

    def test_05_increase_memory_and_drain(self):
        self._patch_client()
        self.cluster.action_sync()
        oom = self.cluster.issue_ids.filtered(lambda i: i.issue_type == "oom")
        act = self.env["k8s.remediation.action"]._propose_for_issue(oom, "increase_memory", "OOM")
        self.assertEqual((act.target_kind, act.target_name), ("Deployment", "api"))
        act.action_execute()
        self.assertEqual(act.state, "done", act.result)
        patch_call = [c for c in self._mutations() if c[0] == "PATCH"][-1]
        cont = patch_call[2]["spec"]["template"]["spec"]["containers"][0]
        self.assertEqual(cont["resources"]["limits"]["memory"], "768Mi")

        node = self.env["k8s.node"].search([("name", "=", "worker-1")])
        res = node.action_drain()
        drain = self.env["k8s.remediation.action"].browse(res["res_id"])
        self.assertEqual(drain.risk, "high")
        drain.action_execute()
        self.assertEqual(drain.state, "done", drain.result)
        calls = self._mutations()
        self.assertIn(("PATCH", "/api/v1/nodes/worker-1"), [(c[0], c[1]) for c in calls])
        evictions = [c[1] for c in calls if c[1].endswith("/eviction")]
        self.assertTrue(evictions)
        self.assertFalse(any("redis-0" in e for e in evictions), "terminating pods are skipped")

    def test_06_dry_run(self):
        self._patch_client()
        self.cluster.dry_run = True
        self.cluster.action_sync()
        crash = self.cluster.issue_ids.filtered(lambda i: i.issue_type == "crashloop")
        crash.action_propose_default_fix()
        crash.action_ids.action_execute()
        self.assertTrue(crash.action_ids.result.startswith("[DRY-RUN]"))
        self.assertEqual(self._mutations()[0][3].get("dryRun"), "All")

    def test_07_ai_agent_tool_loop(self):
        self._patch_client()
        self.cluster.action_sync()
        icp = self.env["ir.config_parameter"].sudo()
        icp.set_param("k8s_ai_agent.provider", "anthropic")
        icp.set_param("k8s_ai_agent.api_key", "sk-test")
        oom = self.cluster.issue_ids.filtered(lambda i: i.issue_type == "oom")

        script = [
            [{"type": "text", "text": "Let me inspect the pod."},
             {"type": "tool_use", "id": "t1", "name": "get_resource",
              "input": {"kind": "Pod", "namespace": "shop", "name": "api-5c6d7e8f9-xyz12"}}],
            [{"type": "tool_use", "id": "t2", "name": "get_pod_logs",
              "input": {"namespace": "shop", "name": "api-5c6d7e8f9-xyz12", "previous": True}},
             {"type": "tool_use", "id": "t3", "name": "get_events",
              "input": {"namespace": "shop", "name": "api-5c6d7e8f9-xyz12"}}],
            [{"type": "tool_use", "id": "t4", "name": "propose_remediation",
              "input": {"action_type": "increase_memory", "target_kind": "Deployment", "namespace": "shop",
                        "target_name": "api", "memory_limit": "1Gi",
                        "reason": "Java heap OOM at 512Mi limit"}}],
            [{"type": "tool_use", "id": "t5", "name": "submit_diagnosis",
              "input": {"summary": "api is OOMKilled", "root_cause": "Java heap exceeds 512Mi limit",
                        "recommendation": "Raise limit to 1Gi and set -Xmx768m", "severity": "high",
                        "confidence": 90}}],
        ]
        sent = []

        def fake_post(rec, url, headers, body, timeout):
            sent.append(json.loads(json.dumps(body)))
            self.assertEqual(headers["x-api-key"], "sk-test")
            return {"content": script[len(sent) - 1], "stop_reason": "tool_use"}

        with patch.object(type(self.env["k8s.ai.agent"]), "_post", fake_post):
            oom.action_diagnose()

        self.assertEqual(len(sent), 4)
        self.assertEqual(oom.ai_root_cause, "Java heap exceeds 512Mi limit")
        self.assertEqual(oom.ai_confidence, 90)
        self.assertIn("OutOfMemoryError", oom.ai_transcript)
        self.assertEqual(oom.state, "remediating")
        act = oom.action_ids
        self.assertEqual((act.action_type, act.memory_limit, act.proposed_by, act.state),
                         ("increase_memory", "1Gi", "ai", "to_approve"))
        # tool results were returned to the model, and secrets never left Odoo
        last = sent[-1]["messages"]
        self.assertTrue(any(isinstance(m["content"], list) and m["content"][0].get("type") == "tool_result"
                            for m in last))
        self.assertNotIn("s3cr3t", json.dumps(sent))
        self.assertEqual(sent[0]["tools"][0]["name"], "list_problems")

    def test_08_openai_provider_and_chat(self):
        self._patch_client()
        self.cluster.action_sync()
        icp = self.env["ir.config_parameter"].sudo()
        icp.set_param("k8s_ai_agent.provider", "openai")
        icp.set_param("k8s_ai_agent.api_key", "sk-x")
        replies = [
            {"choices": [{"message": {"content": None, "tool_calls": [
                {"id": "c1", "type": "function",
                 "function": {"name": "list_problems", "arguments": "{\"namespace\": \"data\"}"}}]}}]},
            {"choices": [{"message": {"content": "redis-0 is stuck Terminating on a NotReady node."}}]},
        ]
        sent = []

        def fake_post(rec, url, headers, body, timeout):
            sent.append(body)
            self.assertTrue(url.endswith("/chat/completions"))
            return replies[len(sent) - 1]

        chat = self.env["k8s.agent.chat"].create({"cluster_id": self.cluster.id,
                                                  "pending_message": "What is wrong in namespace data?"})
        with patch.object(type(self.env["k8s.ai.agent"]), "_post", fake_post):
            chat.action_send()
        self.assertEqual(len(chat.message_ids), 2)
        self.assertIn("stuck Terminating", chat.message_ids[-1].content)
        self.assertIn("redis", sent[1]["messages"][-1]["content"])
        self.assertIn("KubeDoctor", chat.conversation_html)
        self.assertFalse(chat.pending_message)

    def test_09_rule_engine_fallback_without_llm(self):
        self._patch_client()
        self.cluster.action_sync()
        self.env["ir.config_parameter"].sudo().set_param("k8s_ai_agent.provider", "none")
        crash = self.cluster.issue_ids.filtered(lambda i: i.issue_type == "crashloop")
        crash.action_diagnose()
        self.assertIn("rule engine", crash.ai_root_cause)
        self.assertIn("OutOfMemoryError", crash.ai_transcript)
        self.assertEqual(crash.action_ids.proposed_by, "rule")

    def test_10_cron_resilient_to_errors(self):
        def boom(rec, dry_run=None):
            raise K8sError("connection refused")
        with patch.object(type(self.env["k8s.cluster"]), "_get_client", boom):
            self.env["k8s.cluster"].cron_sync_all()
        self.assertEqual(self.cluster.state, "error")
        self.assertIn("connection refused", self.cluster.last_error)

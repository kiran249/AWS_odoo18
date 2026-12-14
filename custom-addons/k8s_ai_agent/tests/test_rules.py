from odoo.tests import BaseCase, tagged

from ..models import k8s_rules as R
from . import fixtures as F


@tagged("post_install", "-at_install", "k8s")
class TestRules(BaseCase):

    def test_quantities(self):
        self.assertEqual(R.parse_quantity("3500m"), 3.5)
        self.assertEqual(R.parse_quantity("16Gi"), 16 * 2**30)
        self.assertEqual(R.bytes_to_gib("16374048Ki"), 15.62)
        self.assertEqual(R.parse_quantity("1e3"), 1000)
        self.assertEqual(R.parse_quantity(None), 0)

    def test_pod_status(self):
        self.assertEqual(R.pod_display_status(F.pod("a", waiting="CrashLoopBackOff")), "CrashLoopBackOff")
        self.assertEqual(R.pod_display_status(F.pod("a", deletion_minutes=1)), "Terminating")
        self.assertEqual(R.pod_display_status(F.pod("a", evicted=True)), "Evicted")
        self.assertEqual(R.pod_display_status(F.pod("a")), "Running")

    def test_detect_all(self):
        found = R.detect_all(F.unhealthy_cluster(), {"restart_threshold": 5})
        types = {(f["issue_type"], f["resource_name"]) for f in found}
        expected = {
            ("crashloop", "web-7d9f8c6b5-abcde"),
            ("oom", "api-5c6d7e8f9-xyz12"),          # CrashLoop caused by OOM -> classified as OOM
            ("image_pull", "img-6b7c8d9e0-qqqqq"),
            ("unschedulable", "big-1"),
            ("evicted", "shop"),                       # grouped per namespace
            ("stuck_terminating", "redis-0"),
            ("disk_pressure", "worker-2"),
            ("node_not_ready", "worker-3"),
            ("ds_unavailable", "fluent-bit"),
            ("sts_degraded", "redis"),
            ("sts_rollout_stuck", "redis"),
            ("deploy_degraded", "web"),
            ("pvc_pending", "data-kafka-0"),
        }
        self.assertTrue(expected <= types, expected - types)
        self.assertNotIn(("ds_unavailable", "kube-proxy"), types)
        self.assertNotIn("healthy-1", {f["resource_name"] for f in found})
        crash = next(f for f in found if f["issue_type"] == "crashloop")
        self.assertEqual((crash["owner_kind"], crash["owner_name"]), ("Deployment", "web"))
        oom = next(f for f in found if f["issue_type"] == "oom")
        self.assertEqual(oom["suggested_action"], "increase_memory")

    def test_healthy_cluster_has_no_findings(self):
        self.assertEqual(R.detect_all(F.healthy_cluster()), [])

    def test_playbooks_cover_all_rule_types(self):
        found = R.detect_all(F.unhealthy_cluster())
        for f in found:
            self.assertIn(f["issue_type"], R.PLAYBOOKS)

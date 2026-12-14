from odoo import api, fields, models

from . import k8s_rules as R
from .k8s_issue import ISSUE_TYPES

OPEN = ("new", "diagnosing", "diagnosed", "remediating")


class K8sIssueDetector(models.AbstractModel):
    _name = "k8s.issue.detector"
    _description = "Kubernetes Issue Detector"

    @api.model
    def _run(self, cluster, data):
        """Run all rules, upsert open issues, auto-resolve vanished ones.
        Returns the recordset of newly created issues."""
        findings = R.detect_all(data, cluster._detector_options())
        Issue = self.env["k8s.issue"]
        open_issues = Issue.search([("cluster_id", "=", cluster.id), ("source", "=", "detector"),
                                    ("state", "in", OPEN + ("ignored",))])
        by_fp = {i.fingerprint: i for i in open_issues}
        now = fields.Datetime.now()
        new_vals, seen = [], set()
        for f in findings:
            fp = f["fingerprint"]
            if fp in seen:
                continue
            seen.add(fp)
            vals = {
                "name": self._title(f),
                "issue_type": f["issue_type"] if f["issue_type"] in dict(Issue._fields["issue_type"].selection) else "other",
                "category": f["category"],
                "resource_kind": f["resource_kind"],
                "namespace": f["namespace"],
                "resource_name": f["resource_name"],
                "container": f["container"],
                "node_name": f["node_name"],
                "owner_kind": f["owner_kind"],
                "owner_name": f["owner_name"],
                "suggested_action": f["suggested_action"],
                "message": f["message"],
                "evidence": f["evidence"],
                "last_seen": now,
            }
            issue = by_fp.get(fp)
            if issue:
                vals["occurrences"] = issue.occurrences + 1
                # never downgrade an AI-adjusted severity; never override ignore
                issue.write(vals)
            else:
                vals.update({"cluster_id": cluster.id, "fingerprint": fp, "source": "detector",
                             "severity": f["severity"], "first_seen": now})
                new_vals.append(vals)
        new = Issue.create(new_vals) if new_vals else Issue
        gone = open_issues.filtered(lambda i: i.fingerprint not in seen and i.state != "ignored")
        if gone:
            gone.write({"state": "resolved", "resolved_at": now})
            for i in gone:
                i.message_post(body="Auto-resolved: the condition is no longer observed in the cluster.")
        return new

    @staticmethod
    def _title(f):
        label = dict(ISSUE_TYPES).get(f["issue_type"]) or f["issue_type"].replace("_", " ").title()
        target = "%s/%s" % (f["namespace"], f["resource_name"]) if f["namespace"] else f["resource_name"]
        if f.get("container"):
            target += " [%s]" % f["container"]
        return "%s: %s %s" % (label, f["resource_kind"], target)

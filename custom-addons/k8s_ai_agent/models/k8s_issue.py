from odoo import _, api, fields, models
from odoo.exceptions import UserError

from .k8s_client import K8sError
from .k8s_rules import PLAYBOOKS

ISSUE_TYPES = [
    ("crashloop", "CrashLoopBackOff"),
    ("oom", "OOMKilled"),
    ("image_pull", "ImagePullBackOff / ErrImagePull"),
    ("config_error", "CreateContainerConfigError"),
    ("run_error", "RunContainerError"),
    ("unschedulable", "Unschedulable"),
    ("pending", "Stuck Pending"),
    ("not_ready", "Readiness Failing"),
    ("high_restarts", "High Restart Count"),
    ("stuck_terminating", "Stuck Terminating"),
    ("evicted", "Evicted Pods"),
    ("node_not_ready", "Node NotReady"),
    ("memory_pressure", "Node MemoryPressure"),
    ("disk_pressure", "Node DiskPressure"),
    ("pid_pressure", "Node PIDPressure"),
    ("network_unavailable", "Node NetworkUnavailable"),
    ("node_cordoned", "Node Cordoned"),
    ("ds_unavailable", "DaemonSet Unavailable"),
    ("ds_misscheduled", "DaemonSet Misscheduled"),
    ("ds_rollout_stuck", "DaemonSet Rollout Stuck"),
    ("sts_degraded", "StatefulSet Degraded"),
    ("sts_rollout_stuck", "StatefulSet Rollout Stuck"),
    ("deploy_rollout_failed", "Deployment Rollout Failed"),
    ("deploy_degraded", "Deployment Degraded"),
    ("pvc_pending", "PVC Pending"),
    ("pvc_lost", "PVC Lost"),
    ("other", "Other"),
]
SEVERITY = [("low", "Low"), ("medium", "Medium"), ("high", "High"), ("critical", "Critical")]
SEVERITY_RANK = {"low": 1, "medium": 2, "high": 3, "critical": 4}


class K8sIssue(models.Model):
    _name = "k8s.issue"
    _description = "Kubernetes Issue"
    _inherit = ["mail.thread", "mail.activity.mixin"]
    _order = "state_rank, severity_rank desc, last_seen desc"

    name = fields.Char(required=True, tracking=True)
    cluster_id = fields.Many2one("k8s.cluster", required=True, ondelete="cascade", index=True)
    fingerprint = fields.Char(index=True, readonly=True)
    issue_type = fields.Selection(ISSUE_TYPES, required=True, default="other", tracking=True)
    category = fields.Selection(
        [("pod", "Pod"), ("node", "Node"), ("daemonset", "DaemonSet"),
         ("statefulset", "StatefulSet"), ("deployment", "Deployment"), ("storage", "Storage")],
        required=True, default="pod")
    severity = fields.Selection(SEVERITY, default="medium", required=True, tracking=True)
    severity_rank = fields.Integer(compute="_compute_ranks", store=True)
    state = fields.Selection(
        [("new", "New"), ("diagnosing", "Diagnosing"), ("diagnosed", "Diagnosed"),
         ("remediating", "Remediating"), ("resolved", "Resolved"), ("ignored", "Ignored")],
        default="new", required=True, tracking=True, index=True)
    state_rank = fields.Integer(compute="_compute_ranks", store=True)
    source = fields.Selection([("detector", "Detector"), ("manual", "Manual")], default="manual")

    resource_kind = fields.Char()
    namespace = fields.Char(index=True)
    resource_name = fields.Char(index=True)
    container = fields.Char()
    node_name = fields.Char(index=True)
    owner_kind = fields.Char()
    owner_name = fields.Char()
    suggested_action = fields.Char(help="Default remediation suggested by the rule engine")

    message = fields.Text("Detected Symptom")
    evidence = fields.Text()
    playbook = fields.Text(compute="_compute_playbook")
    first_seen = fields.Datetime(default=fields.Datetime.now)
    last_seen = fields.Datetime(default=fields.Datetime.now)
    resolved_at = fields.Datetime()
    occurrences = fields.Integer(default=1)

    ai_summary = fields.Text("AI Summary", tracking=True)
    ai_root_cause = fields.Text("Root Cause")
    ai_recommendation = fields.Text("Recommended Fix")
    ai_confidence = fields.Integer("Confidence %")
    ai_transcript = fields.Text("Agent Investigation Log")
    diagnosed_at = fields.Datetime()

    action_ids = fields.One2many("k8s.remediation.action", "issue_id")
    action_count = fields.Integer(compute="_compute_action_count")

    @api.depends("severity", "state")
    def _compute_ranks(self):
        order = {"new": 1, "diagnosing": 1, "diagnosed": 2, "remediating": 2,
                 "resolved": 5, "ignored": 6}
        for rec in self:
            rec.severity_rank = SEVERITY_RANK.get(rec.severity, 0)
            rec.state_rank = order.get(rec.state, 9)

    @api.depends("issue_type")
    def _compute_playbook(self):
        for rec in self:
            rec.playbook = PLAYBOOKS.get(rec.issue_type, "")

    def _compute_action_count(self):
        for rec in self:
            rec.action_count = len(rec.action_ids)

    # ------------------------------------------------------------ buttons
    def action_diagnose(self):
        for rec in self:
            rec._diagnose(auto=False)
        return True

    def _diagnose(self, auto=False):
        self.ensure_one()
        self.state = "diagnosing"
        try:
            result = self.env["k8s.ai.agent"]._diagnose_issue(self, auto=auto)
        except K8sError as e:
            raise UserError(_("AI diagnosis failed: %s", e)) from e
        vals = {
            "state": "diagnosed" if self.state == "diagnosing" else self.state,
            "diagnosed_at": fields.Datetime.now(),
            "ai_transcript": result.get("transcript"),
        }
        diag = result.get("diagnosis") or {}
        if diag:
            vals.update({
                "ai_summary": diag.get("summary"),
                "ai_root_cause": diag.get("root_cause"),
                "ai_recommendation": diag.get("recommendation"),
                "ai_confidence": int(diag.get("confidence") or 0),
            })
            if diag.get("severity") in SEVERITY_RANK:
                vals["severity"] = diag["severity"]
        elif result.get("text"):
            vals["ai_summary"] = result["text"]
        self.write(vals)
        if self.action_ids.filtered(lambda a: a.state in ("to_approve", "approved", "running")):
            self.state = "remediating"
        self.message_post(body=_("Diagnosis: %s", vals.get("ai_summary") or "-"))
        return result

    def action_resolve(self):
        self.write({"state": "resolved", "resolved_at": fields.Datetime.now()})

    def action_ignore(self):
        self.write({"state": "ignored"})

    def action_reopen(self):
        self.write({"state": "new", "resolved_at": False})

    def action_propose_default_fix(self):
        """Create the rule-engine's default remediation (no AI needed)."""
        for rec in self:
            if not rec.suggested_action:
                continue
            self.env["k8s.remediation.action"]._propose_for_issue(
                rec, rec.suggested_action, reason="Runbook default for %s" % rec.issue_type,
                proposed_by="rule")
        return True

    def action_open_actions(self):
        self.ensure_one()
        return {"type": "ir.actions.act_window", "name": _("Remediations"),
                "res_model": "k8s.remediation.action", "view_mode": "list,form",
                "domain": [("issue_id", "=", self.id)], "context": {"default_issue_id": self.id,
                                                                    "default_cluster_id": self.cluster_id.id}}

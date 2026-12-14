import logging
import math

from odoo import _, api, fields, models
from odoo.exceptions import AccessError, UserError

from . import k8s_rules as R
from .k8s_client import K8sError

_logger = logging.getLogger(__name__)

ACTION_TYPES = [
    ("restart_pod", "Restart Pod (delete, controller recreates)"),
    ("force_delete_pod", "Force Delete Pod (grace 0)"),
    ("delete_evicted_pods", "Clean Up Evicted Pods"),
    ("rollout_restart", "Rollout Restart Workload"),
    ("rollout_undo", "Rollback Deployment"),
    ("scale", "Scale Workload"),
    ("increase_memory", "Increase Memory Limit (+50%)"),
    ("set_resources", "Set CPU/Memory Limits"),
    ("set_image", "Change Container Image"),
    ("cordon_node", "Cordon Node"),
    ("uncordon_node", "Uncordon Node"),
    ("drain_node", "Drain Node"),
]
ACTION_RISK = {
    "restart_pod": "low", "delete_evicted_pods": "low", "rollout_restart": "low",
    "uncordon_node": "low",
    "force_delete_pod": "medium", "cordon_node": "medium", "scale": "medium",
    "increase_memory": "medium", "set_resources": "medium", "rollout_undo": "medium",
    "drain_node": "high", "set_image": "high",
}
RISK_RANK = {"low": 1, "medium": 2, "high": 3}
POD_ACTIONS = ("restart_pod", "force_delete_pod")
NODE_ACTIONS = ("cordon_node", "uncordon_node", "drain_node")
WORKLOAD_ACTIONS = ("rollout_restart", "scale", "increase_memory", "set_resources", "set_image",
                    "rollout_undo")


class K8sRemediationAction(models.Model):
    _name = "k8s.remediation.action"
    _description = "Kubernetes Remediation Action"
    _inherit = ["mail.thread"]
    _order = "create_date desc"

    name = fields.Char(compute="_compute_name", store=True)
    cluster_id = fields.Many2one("k8s.cluster", required=True, ondelete="cascade", index=True)
    issue_id = fields.Many2one("k8s.issue", ondelete="set null", index=True)
    action_type = fields.Selection(ACTION_TYPES, required=True, tracking=True)
    risk = fields.Selection([("low", "Low"), ("medium", "Medium"), ("high", "High")],
                            compute="_compute_risk", store=True)
    target_kind = fields.Char(required=True)
    namespace = fields.Char()
    target_name = fields.Char(required=True)
    container = fields.Char()
    replicas = fields.Integer()
    memory_limit = fields.Char(help="e.g. 512Mi, 2Gi")
    cpu_limit = fields.Char(help="e.g. 500m, 2")
    image = fields.Char()
    reason = fields.Text()
    proposed_by = fields.Selection([("ai", "AI Agent"), ("rule", "Runbook"), ("user", "User")],
                                   default="user", required=True)
    state = fields.Selection(
        [("draft", "Draft"), ("to_approve", "Waiting Approval"), ("approved", "Approved"),
         ("running", "Running"), ("done", "Done"), ("failed", "Failed"), ("rejected", "Rejected")],
        default="draft", required=True, tracking=True, index=True)
    dry_run = fields.Boolean(help="Validate on the API server without persisting.")
    auto_executed = fields.Boolean(readonly=True)
    approved_by = fields.Many2one("res.users", readonly=True)
    executed_by = fields.Many2one("res.users", readonly=True)
    executed_at = fields.Datetime(readonly=True)
    result = fields.Text(readonly=True)

    @api.depends("action_type", "target_kind", "namespace", "target_name")
    def _compute_name(self):
        labels = dict(ACTION_TYPES)
        for a in self:
            tgt = "%s/%s" % (a.namespace, a.target_name) if a.namespace else (a.target_name or "")
            a.name = "%s → %s %s" % (labels.get(a.action_type, a.action_type or ""), a.target_kind or "", tgt)

    @api.depends("action_type")
    def _compute_risk(self):
        for a in self:
            a.risk = ACTION_RISK.get(a.action_type, "high")

    @api.model_create_multi
    def create(self, vals_list):
        is_manager = self.env.su or self.env.user.has_group("k8s_ai_agent.group_k8s_manager")
        for vals in vals_list:
            if not is_manager:
                # regular users can only propose; they cannot impersonate the AI
                # agent to benefit from auto-remediation, nor pre-approve.
                vals["proposed_by"] = "user"
                vals.pop("state", None)
                vals.pop("approved_by", None)
            if "dry_run" not in vals and vals.get("cluster_id"):
                vals["dry_run"] = self.env["k8s.cluster"].browse(vals["cluster_id"]).dry_run
        return super().create(vals_list)

    # ---------------------------------------------------------- proposals
    @api.model
    def _propose_for_issue(self, issue, action_type, reason="", proposed_by="ai", **params):
        """Build an action targeted correctly from an issue, dedupe, submit."""
        if action_type not in ACTION_RISK:
            raise UserError(_("Unknown action type %s", action_type))
        kind, ns, name = issue.resource_kind, issue.namespace, issue.resource_name
        if action_type in NODE_ACTIONS:
            kind, ns, name = "Node", False, issue.node_name or issue.resource_name
        elif action_type == "delete_evicted_pods":
            kind, name = "Namespace", issue.namespace
        elif action_type in WORKLOAD_ACTIONS and kind == "Pod":
            if issue.owner_kind in ("Deployment", "StatefulSet", "DaemonSet"):
                kind, name = issue.owner_kind, issue.owner_name
            elif action_type == "rollout_restart":
                action_type = "restart_pod"
            else:
                raise UserError(_("Pod %s has no controller; cannot apply %s", name, action_type))
        if action_type == "rollout_undo":
            kind = "Deployment"
        vals = {
            "cluster_id": issue.cluster_id.id, "issue_id": issue.id, "action_type": action_type,
            "target_kind": params.get("target_kind") or kind,
            "namespace": params.get("namespace") or ns or False,
            "target_name": params.get("target_name") or name,
            "container": params.get("container") or issue.container or False,
            "replicas": params.get("replicas") or 0,
            "memory_limit": params.get("memory_limit") or False,
            "cpu_limit": params.get("cpu_limit") or False,
            "image": params.get("image") or False,
            "reason": reason, "proposed_by": proposed_by,
        }
        dup = self.search([("cluster_id", "=", vals["cluster_id"]), ("action_type", "=", action_type),
                           ("target_name", "=", vals["target_name"]),
                           ("namespace", "=", vals["namespace"]),
                           ("state", "in", ("draft", "to_approve", "approved", "running"))], limit=1)
        if dup:
            return dup
        action = self.create(vals)
        action.action_submit()
        return action

    def _auto_allowed(self):
        self.ensure_one()
        c = self.cluster_id
        if not c.auto_remediate or self.proposed_by == "user":
            return False
        if self.action_type in ("set_image", "drain_node"):
            return False
        if c._is_protected_namespace(self.namespace):
            return False
        return RISK_RANK[self.risk] <= RISK_RANK[c.auto_remediate_max_risk]

    def action_submit(self):
        for a in self:
            if a.state != "draft":
                continue
            a.state = "to_approve"
            if a.issue_id and a.issue_id.state in ("new", "diagnosed"):
                a.issue_id.state = "remediating"
            if a._auto_allowed():
                a.sudo().write({"state": "approved", "auto_executed": True})
                a.sudo()._execute()
            else:
                a._notify_managers()
        return True

    def _notify_managers(self):
        group = self.env.ref("k8s_ai_agent.group_k8s_manager", raise_if_not_found=False)
        if not group:
            return
        for a in self:
            a.message_post(
                body=_("Remediation waiting for approval (%s risk): %s<br/>Reason: %s",
                       a.risk, a.name, a.reason or "-"),
                partner_ids=group.sudo().users.partner_id.ids[:20],
                subtype_xmlid="mail.mt_note")

    def _check_manager(self):
        if not self.env.su and not self.env.user.has_group("k8s_ai_agent.group_k8s_manager"):
            raise AccessError(_("Only Kubernetes managers can approve or execute remediations."))

    def action_approve(self):
        self._check_manager()
        self.filtered(lambda a: a.state == "to_approve").write(
            {"state": "approved", "approved_by": self.env.uid})
        return True

    def action_reject(self):
        self._check_manager()
        self.filtered(lambda a: a.state in ("draft", "to_approve", "approved")).write({"state": "rejected"})
        return True

    def action_execute(self):
        self._check_manager()
        for a in self:
            if a.state not in ("to_approve", "approved", "failed"):
                raise UserError(_("Action %s cannot be executed in state %s", a.name, a.state))
            if not a.approved_by:
                a.approved_by = self.env.uid
            a.sudo()._execute()
        return True

    def action_reset(self):
        self.filtered(lambda a: a.state in ("failed", "rejected")).write({"state": "draft", "result": False})

    # ---------------------------------------------------------- execution
    def _execute(self):
        self.ensure_one()
        self.write({"state": "running"})
        try:
            with self.cluster_id._get_client(dry_run=self.dry_run) as client:
                result = self._dispatch(client)
            prefix = "[DRY-RUN] " if self.dry_run else ""
            self.write({"state": "done", "result": prefix + (result or "OK"),
                        "executed_by": self.env.uid,
                        "executed_at": fields.Datetime.now()})
            msg = _("✅ Remediation executed: %s → %s", self.name, self.result)
        except (K8sError, UserError, ValueError, KeyError) as e:
            self.write({"state": "failed", "result": str(e), "executed_at": fields.Datetime.now()})
            msg = _("❌ Remediation failed: %s → %s", self.name, e)
            _logger.warning(msg)
        self.message_post(body=msg)
        if self.issue_id:
            self.issue_id.message_post(body=msg)
        return self.state == "done"

    def _dispatch(self, c):
        t, ns, name = self.action_type, self.namespace, self.target_name
        if t == "restart_pod":
            c.delete_pod(ns, name)
            return "Pod %s/%s deleted; its controller will recreate it." % (ns, name)
        if t == "force_delete_pod":
            c.delete_pod(ns, name, grace_period=0)
            return "Pod %s/%s force-deleted." % (ns, name)
        if t == "delete_evicted_pods":
            pods = c.list_pods(ns, field_selector="status.phase=Failed")
            done = []
            for p in pods:
                if (p.get("status") or {}).get("reason") == "Evicted":
                    c.delete_pod(p["metadata"]["namespace"], p["metadata"]["name"])
                    done.append(p["metadata"]["name"])
            return "Deleted %d evicted pod(s): %s" % (len(done), ", ".join(done[:30]))
        if t == "rollout_restart":
            c.rollout_restart(self.target_kind, ns, name)
            return "Rollout restart triggered for %s %s/%s" % (self.target_kind, ns, name)
        if t == "rollout_undo":
            return c.rollout_undo(ns, name)
        if t == "scale":
            if self.replicas < 0:
                raise UserError(_("Replicas must be >= 0"))
            c.scale(self.target_kind, ns, name, self.replicas)
            return "Scaled %s %s/%s to %d" % (self.target_kind, ns, name, self.replicas)
        if t in ("increase_memory", "set_resources"):
            obj = c.get_object(self.target_kind, ns, name)
            containers = obj["spec"]["template"]["spec"]["containers"]
            cont = next((x for x in containers if x["name"] == self.container), containers[0])
            limits = {}
            if t == "increase_memory" and not self.memory_limit:
                res = cont.get("resources") or {}
                cur = R.parse_quantity((res.get("limits") or {}).get("memory")) or \
                    R.parse_quantity((res.get("requests") or {}).get("memory")) or 256 * 2**20
                limits["memory"] = "%dMi" % math.ceil(cur * 1.5 / 2**20)
            if self.memory_limit:
                limits["memory"] = self.memory_limit
            if self.cpu_limit:
                limits["cpu"] = self.cpu_limit
            if not limits:
                raise UserError(_("Set a memory and/or CPU limit."))
            # keep requests <= limits
            req = dict((cont.get("resources") or {}).get("requests") or {})
            for k, v in limits.items():
                if k in req and R.parse_quantity(req[k]) > R.parse_quantity(v):
                    req[k] = v
            c.set_container_resources(self.target_kind, ns, name, cont["name"], limits=limits,
                                      requests_=req or None)
            self.container = cont["name"]
            return "Container %s limits set to %s" % (cont["name"], limits)
        if t == "set_image":
            if not (self.image and self.container):
                raise UserError(_("Container and image are required."))
            c.set_container_image(self.target_kind, ns, name, self.container, self.image)
            return "Image of %s set to %s" % (self.container, self.image)
        if t == "cordon_node":
            c.set_unschedulable(name, True)
            return "Node %s cordoned" % name
        if t == "uncordon_node":
            c.set_unschedulable(name, False)
            return "Node %s uncordoned" % name
        if t == "drain_node":
            res = c.drain_node(name)
            return "Node %s drained:\n%s" % (name, "\n".join(res) or "no evictable pods")
        raise UserError(_("Unsupported action %s", t))

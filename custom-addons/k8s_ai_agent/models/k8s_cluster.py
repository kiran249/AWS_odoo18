import logging
import traceback

from odoo import _, api, fields, models
from odoo.exceptions import UserError

from .k8s_client import K8sClient, K8sError

_logger = logging.getLogger(__name__)

DEFAULT_PROTECTED = "kube-system,kube-public,kube-node-lease"


class K8sCluster(models.Model):
    _name = "k8s.cluster"
    _description = "Kubernetes Cluster"
    _inherit = ["mail.thread"]
    _order = "name"

    name = fields.Char(required=True, tracking=True)
    active = fields.Boolean(default=True)
    color = fields.Integer()
    environment = fields.Selection(
        [("dev", "Development"), ("staging", "Staging"), ("prod", "Production")],
        default="dev", required=True, tracking=True)
    state = fields.Selection(
        [("draft", "Not Connected"), ("connected", "Connected"), ("error", "Error")],
        default="draft", readonly=True, tracking=True)

    # --- connection --------------------------------------------------------
    auth_method = fields.Selection(
        [("token", "API Server + Bearer Token"), ("kubeconfig", "Kubeconfig")],
        default="token", required=True)
    api_server = fields.Char("API Server URL", help="e.g. https://10.0.0.1:6443")
    token = fields.Char("Bearer Token", groups="k8s_ai_agent.group_k8s_manager",
                        help="ServiceAccount token (see deploy/rbac.yaml in the module).")
    ca_cert = fields.Text("CA Certificate (PEM)", groups="k8s_ai_agent.group_k8s_manager")
    verify_ssl = fields.Boolean("Verify TLS", default=True)
    kubeconfig = fields.Text(groups="k8s_ai_agent.group_k8s_manager")
    kube_context = fields.Char("Context", help="Leave empty to use current-context")
    timeout = fields.Integer(default=20)

    # --- scope & policy ----------------------------------------------------
    namespaces_filter = fields.Char(
        "Watched Namespaces", help="Comma separated. Empty = all namespaces.")
    protected_namespaces = fields.Char(
        default=DEFAULT_PROTECTED,
        help="Actions in these namespaces always need manual approval.")
    auto_diagnose = fields.Boolean(
        "Auto AI Diagnosis", default=True,
        help="Let the AI agent investigate new issues automatically.")
    auto_remediate = fields.Boolean(
        "Auto Remediation", default=False, tracking=True,
        help="Execute AI/rule proposed actions without approval when their risk "
             "is within the allowed level and the namespace is not protected.")
    auto_remediate_max_risk = fields.Selection(
        [("low", "Low risk only"), ("medium", "Low + Medium risk")],
        default="low", required=True, tracking=True)
    dry_run = fields.Boolean(
        "Dry-run Mode", default=False, tracking=True,
        help="Mutating calls are sent with dryRun=All: validated by the API "
             "server but never persisted.")
    restart_threshold = fields.Integer(default=5)
    pending_threshold_minutes = fields.Integer(default=10)
    terminating_threshold_minutes = fields.Integer(default=10)
    max_ai_diagnoses_per_run = fields.Integer(default=5)

    # --- status -------------------------------------------------------------
    k8s_version = fields.Char(readonly=True)
    last_sync = fields.Datetime(readonly=True)
    last_error = fields.Text(readonly=True)

    node_ids = fields.One2many("k8s.node", "cluster_id")
    pod_ids = fields.One2many("k8s.pod", "cluster_id")
    daemonset_ids = fields.One2many("k8s.daemonset", "cluster_id")
    statefulset_ids = fields.One2many("k8s.statefulset", "cluster_id")
    deployment_ids = fields.One2many("k8s.deployment", "cluster_id")
    issue_ids = fields.One2many("k8s.issue", "cluster_id")
    action_ids = fields.One2many("k8s.remediation.action", "cluster_id")

    node_count = fields.Integer(compute="_compute_counts")
    node_ready_count = fields.Integer(compute="_compute_counts")
    pod_count = fields.Integer(compute="_compute_counts")
    pod_problem_count = fields.Integer(compute="_compute_counts")
    daemonset_count = fields.Integer(compute="_compute_counts")
    statefulset_count = fields.Integer(compute="_compute_counts")
    deployment_count = fields.Integer(compute="_compute_counts")
    open_issue_count = fields.Integer(compute="_compute_counts")
    critical_issue_count = fields.Integer(compute="_compute_counts")
    pending_action_count = fields.Integer(compute="_compute_counts")
    health_score = fields.Integer(compute="_compute_counts")

    OPEN_STATES = ("new", "diagnosing", "diagnosed", "remediating")

    def _compute_counts(self):
        sev_weight = {"critical": 25, "high": 10, "medium": 4, "low": 1}
        for c in self:
            cid = c.id
            if not cid:
                c.update({k: 0 for k in (
                    "node_count", "node_ready_count", "pod_count", "pod_problem_count",
                    "daemonset_count", "statefulset_count", "deployment_count",
                    "open_issue_count", "critical_issue_count", "pending_action_count")})
                c.health_score = 100
                continue
            Node, Pod = self.env["k8s.node"], self.env["k8s.pod"]
            Issue = self.env["k8s.issue"]
            c.node_count = Node.search_count([("cluster_id", "=", cid)])
            c.node_ready_count = Node.search_count([("cluster_id", "=", cid), ("status", "=", "Ready")])
            c.pod_count = Pod.search_count([("cluster_id", "=", cid)])
            c.pod_problem_count = Pod.search_count([("cluster_id", "=", cid), ("is_problem", "=", True)])
            c.daemonset_count = self.env["k8s.daemonset"].search_count([("cluster_id", "=", cid)])
            c.statefulset_count = self.env["k8s.statefulset"].search_count([("cluster_id", "=", cid)])
            c.deployment_count = self.env["k8s.deployment"].search_count([("cluster_id", "=", cid)])
            open_issues = Issue.search([("cluster_id", "=", cid), ("state", "in", self.OPEN_STATES)])
            c.open_issue_count = len(open_issues)
            c.critical_issue_count = len(open_issues.filtered(lambda i: i.severity == "critical"))
            c.pending_action_count = self.env["k8s.remediation.action"].search_count(
                [("cluster_id", "=", cid), ("state", "=", "to_approve")])
            penalty = sum(sev_weight.get(i.severity, 1) for i in open_issues)
            c.health_score = max(0, 100 - penalty) if c.state == "connected" else 0

    # ------------------------------------------------------------- helpers
    def _split(self, value):
        return [x.strip() for x in (value or "").split(",") if x.strip()]

    def _watched_namespaces(self):
        return self._split(self.namespaces_filter)

    def _is_protected_namespace(self, ns):
        return bool(ns) and ns in self._split(self.protected_namespaces)

    def _detector_options(self):
        return {
            "restart_threshold": self.restart_threshold or 5,
            "pending_minutes": self.pending_threshold_minutes or 10,
            "terminating_minutes": self.terminating_threshold_minutes or 10,
        }

    def _get_client(self, dry_run=None):
        """Return a K8sClient. Credentials are read with sudo so that regular
        users can trigger read-only diagnostics without seeing secrets."""
        self.ensure_one()
        rec = self.sudo()
        dry = rec.dry_run if dry_run is None else dry_run
        try:
            if rec.auth_method == "kubeconfig":
                if not rec.kubeconfig:
                    raise UserError(_("Please paste a kubeconfig."))
                return K8sClient.from_kubeconfig(rec.kubeconfig, rec.kube_context or None,
                                                 timeout=rec.timeout or 20, dry_run=dry)
            return K8sClient(rec.api_server, token=rec.token, ca_pem=rec.ca_cert,
                             verify=rec.verify_ssl, timeout=rec.timeout or 20, dry_run=dry)
        except K8sError as e:
            raise UserError(str(e)) from e

    # ------------------------------------------------------------- actions
    def action_test_connection(self):
        self.ensure_one()
        try:
            with self._get_client() as client:
                ver = client.version()
                client.get("/api/v1/nodes", {"limit": 1})
        except (K8sError, UserError) as e:
            self.write({"state": "error", "last_error": str(e)})
            raise UserError(_("Connection failed: %s", e)) from e
        self.write({"state": "connected", "last_error": False,
                    "k8s_version": ver.get("gitVersion")})
        return {"type": "ir.actions.client", "tag": "display_notification",
                "params": {"type": "success", "title": _("Connected"),
                           "message": _("Kubernetes %s reachable.", ver.get("gitVersion"))}}

    def action_sync(self):
        for c in self:
            c._sync_and_detect(raise_on_error=True)
        return True

    def action_diagnose_open_issues(self):
        self.ensure_one()
        issues = self.issue_ids.filtered(lambda i: i.state == "new")
        for issue in issues:
            issue.action_diagnose()
        return True

    def _sync_and_detect(self, raise_on_error=False):
        self.ensure_one()
        try:
            with self._get_client() as client:
                data = self._fetch_inventory(client)
            # DB work in a savepoint: a failure rolls back cleanly and the
            # error state below can still be written.
            with self.env.cr.savepoint():
                self._store_inventory(data)
                new_issues = self.env["k8s.issue.detector"]._run(self, data)
            self.write({"state": "connected", "last_sync": fields.Datetime.now(),
                        "last_error": False})
            return new_issues
        except Exception as e:  # noqa: BLE001
            _logger.warning("K8s sync failed for %s: %s", self.name, e)
            self.write({"state": "error", "last_error": "%s\n%s" % (e, traceback.format_exc()[-2000:])})
            if raise_on_error:
                raise UserError(_("Sync failed: %s", e)) from e
            return self.env["k8s.issue"]

    def _store_inventory(self, data):
        self.env["k8s.node"]._k8s_sync(self, data["nodes"])
        self.env["k8s.pod"]._k8s_sync(self, data["pods"])
        self.env["k8s.daemonset"]._k8s_sync(self, data["daemonsets"])
        self.env["k8s.statefulset"]._k8s_sync(self, data["statefulsets"])
        self.env["k8s.deployment"]._k8s_sync(self, data["deployments"])
        self.env["k8s.event"]._k8s_sync(self, data["events"])

    def _fetch_inventory(self, client):
        namespaces = self._watched_namespaces() or [None]
        data = {"nodes": client.list_nodes(), "pods": [], "daemonsets": [],
                "statefulsets": [], "deployments": [], "pvcs": [], "events": []}
        for ns in namespaces:
            data["pods"] += client.list_pods(ns)
            data["daemonsets"] += client.list_daemonsets(ns)
            data["statefulsets"] += client.list_statefulsets(ns)
            data["deployments"] += client.list_deployments(ns)
            data["pvcs"] += client.list_pvcs(ns)
            data["events"] += client.list_events(ns, field_selector="type=Warning", max_items=500)
        return data

    # ------------------------------------------------------------- crons
    @api.model
    def cron_sync_all(self):
        for cluster in self.search([]):
            try:
                with self.env.cr.savepoint():
                    cluster._sync_and_detect()
            except Exception:  # noqa: BLE001
                _logger.exception("Cron sync failed for cluster %s", cluster.name)

    @api.model
    def cron_ai_diagnose(self):
        for cluster in self.search([("auto_diagnose", "=", True), ("state", "=", "connected")]):
            issues = self.env["k8s.issue"].search(
                [("cluster_id", "=", cluster.id), ("state", "=", "new")],
                order="severity_rank desc, first_seen asc",
                limit=cluster.max_ai_diagnoses_per_run or 5)
            for issue in issues:
                try:
                    with self.env.cr.savepoint():
                        issue._diagnose(auto=True)
                except Exception as e:  # noqa: BLE001
                    _logger.exception("AI diagnosis failed for issue %s", issue.id)
                    issue.message_post(body=_("AI diagnosis failed: %s", e))

    # ------------------------------------------------------------- smart buttons
    def _open(self, model, name, extra_domain=None, view_mode="list,form"):
        self.ensure_one()
        return {"type": "ir.actions.act_window", "name": name, "res_model": model,
                "view_mode": view_mode,
                "domain": [("cluster_id", "=", self.id)] + (extra_domain or []),
                "context": {"default_cluster_id": self.id}}

    def action_open_nodes(self):
        return self._open("k8s.node", _("Nodes"))

    def action_open_pods(self):
        return self._open("k8s.pod", _("Pods"))

    def action_open_problem_pods(self):
        return self._open("k8s.pod", _("Problem Pods"), [("is_problem", "=", True)])

    def action_open_daemonsets(self):
        return self._open("k8s.daemonset", _("DaemonSets"))

    def action_open_statefulsets(self):
        return self._open("k8s.statefulset", _("StatefulSets"))

    def action_open_deployments(self):
        return self._open("k8s.deployment", _("Deployments"))

    def action_open_issues(self):
        return self._open("k8s.issue", _("Open Issues"),
                          [("state", "in", list(self.OPEN_STATES))], "list,kanban,form")

    def action_open_actions(self):
        return self._open("k8s.remediation.action", _("Pending Approvals"),
                          [("state", "=", "to_approve")])

    def action_open_chat(self):
        self.ensure_one()
        chat = self.env["k8s.agent.chat"].create({"cluster_id": self.id})
        return {"type": "ir.actions.act_window", "res_model": "k8s.agent.chat",
                "res_id": chat.id, "view_mode": "form", "target": "current"}

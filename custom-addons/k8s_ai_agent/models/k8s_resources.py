import json

import yaml

from odoo import api, fields, models

from . import k8s_rules as R

PROBLEM_POD_STATUSES = {
    "CrashLoopBackOff", "ImagePullBackOff", "ErrImagePull", "InvalidImageName",
    "CreateContainerConfigError", "CreateContainerError", "RunContainerError",
    "ContainerCannotRun", "OOMKilled", "Error", "Evicted", "Unknown", "Failed",
    "Terminating",
}


def _clean_manifest(obj):
    obj = json.loads(json.dumps(obj))
    (obj.get("metadata") or {}).pop("managedFields", None)
    ann = (obj.get("metadata") or {}).get("annotations") or {}
    ann.pop("kubectl.kubernetes.io/last-applied-configuration", None)
    # never keep literal env values (may hold secrets)
    spec = obj.get("spec") or {}
    tmpl = (spec.get("template") or {}).get("spec") or spec
    for key in ("containers", "initContainers"):
        for c in tmpl.get(key) or []:
            for env in c.get("env") or []:
                if "value" in env:
                    env["value"] = "***redacted***"
    return yaml.safe_dump(obj, sort_keys=False, default_flow_style=False)


class K8sResourceMixin(models.AbstractModel):
    _name = "k8s.resource.mixin"
    _description = "Kubernetes Resource Mixin"
    _k8s_kind = None

    cluster_id = fields.Many2one("k8s.cluster", required=True, ondelete="cascade", index=True)
    name = fields.Char(required=True, index=True)
    namespace = fields.Char(index=True)
    uid = fields.Char("UID", required=True, index=True)
    k8s_created = fields.Datetime("Created")
    labels = fields.Text()
    manifest = fields.Text(help="Last observed object (YAML, env values redacted)")
    last_seen = fields.Datetime()
    issue_count = fields.Integer(compute="_compute_issue_count")

    _sql_constraints = [
        ("uid_cluster_uniq", "unique(cluster_id, uid)", "Resource UID must be unique per cluster."),
    ]

    def _compute_issue_count(self):
        Issue = self.env["k8s.issue"]
        for rec in self:
            rec.issue_count = Issue.search_count(rec._issue_domain()) if rec.id else 0

    def _issue_domain(self):
        return [("cluster_id", "=", self.cluster_id.id), ("resource_kind", "=", self._k8s_kind),
                ("resource_name", "=", self.name), ("namespace", "=", self.namespace or False)]

    def action_open_issues(self):
        self.ensure_one()
        return {"type": "ir.actions.act_window", "name": "Issues", "res_model": "k8s.issue",
                "view_mode": "list,form", "domain": self._issue_domain()}

    def action_ask_agent(self):
        self.ensure_one()
        chat = self.env["k8s.agent.chat"].create({
            "cluster_id": self.cluster_id.id,
            "pending_message": "Analyse the health of %s %s%s and tell me if anything needs fixing." % (
                self._k8s_kind, (self.namespace + "/") if self.namespace else "", self.name),
        })
        chat.action_send()
        return {"type": "ir.actions.act_window", "res_model": "k8s.agent.chat",
                "res_id": chat.id, "view_mode": "form"}

    def _base_vals(self, cluster, obj):
        md = obj.get("metadata") or {}
        return {
            "cluster_id": cluster.id,
            "name": md.get("name"),
            "namespace": md.get("namespace") or False,
            "uid": md.get("uid"),
            "k8s_created": R.parse_ts(md.get("creationTimestamp")),
            "labels": "\n".join("%s=%s" % kv for kv in (md.get("labels") or {}).items()),
            "manifest": _clean_manifest(obj),
            "last_seen": fields.Datetime.now(),
        }

    def _k8s_vals(self, cluster, obj):
        raise NotImplementedError

    @api.model
    def _k8s_sync(self, cluster, objects):
        existing = {r.uid: r for r in self.with_context(active_test=False).search(
            [("cluster_id", "=", cluster.id)])}
        to_create, seen = [], set()
        for obj in objects:
            uid = (obj.get("metadata") or {}).get("uid")
            if not uid or uid in seen:
                continue
            seen.add(uid)
            vals = self._base_vals(cluster, obj)
            vals.update(self._k8s_vals(cluster, obj))
            rec = existing.get(uid)
            if rec:
                rec.write(vals)
            else:
                to_create.append(vals)
        if to_create:
            self.create(to_create)
        stale = [r.id for u, r in existing.items() if u not in seen]
        if stale:
            self.browse(stale).unlink()


class K8sNode(models.Model):
    _name = "k8s.node"
    _description = "Kubernetes Node"
    _inherit = ["k8s.resource.mixin"]
    _k8s_kind = "Node"
    _order = "name"

    status = fields.Selection([("Ready", "Ready"), ("NotReady", "NotReady"), ("Unknown", "Unknown")])
    roles = fields.Char()
    unschedulable = fields.Boolean("Cordoned")
    kubelet_version = fields.Char()
    os_image = fields.Char("OS Image")
    container_runtime = fields.Char()
    internal_ip = fields.Char("Internal IP")
    cpu_capacity = fields.Float("CPU Capacity (cores)")
    cpu_allocatable = fields.Float("CPU Allocatable (cores)")
    memory_capacity_gib = fields.Float("Memory Capacity (GiB)")
    memory_allocatable_gib = fields.Float("Memory Allocatable (GiB)")
    pods_capacity = fields.Integer()
    memory_pressure = fields.Boolean()
    disk_pressure = fields.Boolean()
    pid_pressure = fields.Boolean()
    conditions = fields.Text()
    taints = fields.Text()
    pod_ids = fields.One2many("k8s.pod", "node_id")
    pod_count = fields.Integer(compute="_compute_pod_count")

    def _compute_pod_count(self):
        for n in self:
            n.pod_count = len(n.pod_ids)

    def _k8s_vals(self, cluster, obj):
        st, spec = obj.get("status") or {}, obj.get("spec") or {}
        info = st.get("nodeInfo") or {}
        conds = {c["type"]: c for c in st.get("conditions") or []}
        cap, alloc = st.get("capacity") or {}, st.get("allocatable") or {}
        ip = next((a["address"] for a in st.get("addresses") or [] if a.get("type") == "InternalIP"), False)
        return {
            "status": R.node_ready_status(obj),
            "roles": R.node_roles(obj),
            "unschedulable": bool(spec.get("unschedulable")),
            "kubelet_version": info.get("kubeletVersion"),
            "os_image": info.get("osImage"),
            "container_runtime": info.get("containerRuntimeVersion"),
            "internal_ip": ip,
            "cpu_capacity": R.parse_quantity(cap.get("cpu")),
            "cpu_allocatable": R.parse_quantity(alloc.get("cpu")),
            "memory_capacity_gib": R.bytes_to_gib(cap.get("memory")),
            "memory_allocatable_gib": R.bytes_to_gib(alloc.get("memory")),
            "pods_capacity": int(R.parse_quantity(cap.get("pods"))),
            "memory_pressure": conds.get("MemoryPressure", {}).get("status") == "True",
            "disk_pressure": conds.get("DiskPressure", {}).get("status") == "True",
            "pid_pressure": conds.get("PIDPressure", {}).get("status") == "True",
            "conditions": "\n".join("%s=%s (%s) %s" % (c["type"], c.get("status"), c.get("reason", ""),
                                                      c.get("message", "")) for c in conds.values()),
            "taints": "\n".join("%s=%s:%s" % (t.get("key"), t.get("value", ""), t.get("effect"))
                                for t in spec.get("taints") or []),
        }

    def _issue_domain(self):
        return [("cluster_id", "=", self.cluster_id.id), ("node_name", "=", self.name)]

    def _propose(self, action_type):
        self.ensure_one()
        act = self.env["k8s.remediation.action"].create({
            "cluster_id": self.cluster_id.id, "action_type": action_type,
            "target_kind": "Node", "target_name": self.name,
            "reason": "Requested manually by %s" % self.env.user.name, "proposed_by": "user",
        })
        act.action_submit()
        return {"type": "ir.actions.act_window", "res_model": "k8s.remediation.action",
                "res_id": act.id, "view_mode": "form"}

    def action_cordon(self):
        return self._propose("cordon_node")

    def action_uncordon(self):
        return self._propose("uncordon_node")

    def action_drain(self):
        return self._propose("drain_node")


class K8sPod(models.Model):
    _name = "k8s.pod"
    _description = "Kubernetes Pod"
    _inherit = ["k8s.resource.mixin"]
    _k8s_kind = "Pod"
    _order = "is_problem desc, namespace, name"

    phase = fields.Char()
    status = fields.Char(index=True, help="Same as STATUS column of kubectl get pods")
    ready = fields.Char()
    restart_count = fields.Integer("Restarts")
    node_name = fields.Char()
    node_id = fields.Many2one("k8s.node", ondelete="set null")
    pod_ip = fields.Char("Pod IP")
    owner_kind = fields.Char()
    owner_name = fields.Char()
    images = fields.Text()
    qos_class = fields.Char("QoS")
    is_problem = fields.Boolean(index=True)

    @api.model
    def _k8s_sync(self, cluster, objects):
        nodes = {n.name: n.id for n in self.env["k8s.node"].search([("cluster_id", "=", cluster.id)])}
        return super(K8sPod, self.with_context(k8s_node_map=nodes))._k8s_sync(cluster, objects)

    def _k8s_vals(self, cluster, obj):
        st, spec = obj.get("status") or {}, obj.get("spec") or {}
        css = st.get("containerStatuses") or []
        status = R.pod_display_status(obj)
        ready_n = sum(1 for c in css if c.get("ready"))
        node_name = spec.get("nodeName") or False
        node_id = (self.env.context.get("k8s_node_map") or {}).get(node_name, False)
        okind, oname = R.guess_top_owner(*R.owner_of(obj))
        restarts = sum(c.get("restartCount") or 0 for c in css)
        problem = status in PROBLEM_POD_STATUSES or status.startswith("Init:") or (
            st.get("phase") == "Running" and css and ready_n < len(css)) or st.get("phase") == "Pending"
        if status == "Completed":
            problem = False
        return {
            "phase": st.get("phase"),
            "status": status,
            "ready": "%d/%d" % (ready_n, len(spec.get("containers") or [])),
            "restart_count": restarts,
            "node_name": node_name,
            "node_id": node_id,
            "pod_ip": st.get("podIP"),
            "owner_kind": okind or False,
            "owner_name": oname or False,
            "images": "\n".join(c.get("image", "") for c in spec.get("containers") or []),
            "qos_class": st.get("qosClass"),
            "is_problem": bool(problem),
        }

    def action_restart(self):
        self.ensure_one()
        act = self.env["k8s.remediation.action"].create({
            "cluster_id": self.cluster_id.id, "action_type": "restart_pod",
            "target_kind": "Pod", "namespace": self.namespace, "target_name": self.name,
            "reason": "Requested manually by %s" % self.env.user.name, "proposed_by": "user",
        })
        act.action_submit()
        return {"type": "ir.actions.act_window", "res_model": "k8s.remediation.action",
                "res_id": act.id, "view_mode": "form"}

    def action_view_logs(self):
        self.ensure_one()
        try:
            with self.cluster_id._get_client() as client:
                logs = client.get_pod_logs(self.namespace, self.name, tail_lines=300)
        except Exception as e:  # noqa: BLE001
            logs = "Cannot fetch logs: %s" % e
        wiz = self.env["k8s.log.viewer"].create({"pod_id": self.id, "logs": logs or "(empty)"})
        return {"type": "ir.actions.act_window", "res_model": "k8s.log.viewer", "res_id": wiz.id,
                "view_mode": "form", "target": "new", "name": "Logs: %s" % self.name}


class K8sLogViewer(models.TransientModel):
    _name = "k8s.log.viewer"
    _description = "Pod Log Viewer"

    pod_id = fields.Many2one("k8s.pod")
    logs = fields.Text(readonly=True)


class K8sWorkloadMixin(models.AbstractModel):
    _name = "k8s.workload.mixin"
    _description = "Kubernetes Workload Mixin"
    _inherit = ["k8s.resource.mixin"]

    health = fields.Selection([("healthy", "Healthy"), ("degraded", "Degraded"), ("down", "Down")],
                              index=True)
    images = fields.Text()
    pod_count = fields.Integer(compute="_compute_pods")

    def _compute_pods(self):
        Pod = self.env["k8s.pod"]
        for w in self:
            w.pod_count = Pod.search_count([("cluster_id", "=", w.cluster_id.id),
                                            ("namespace", "=", w.namespace),
                                            ("owner_kind", "=", self._k8s_kind),
                                            ("owner_name", "=", w.name)]) if w.id else 0

    def action_open_pods(self):
        self.ensure_one()
        return {"type": "ir.actions.act_window", "name": "Pods", "res_model": "k8s.pod",
                "view_mode": "list,form",
                "domain": [("cluster_id", "=", self.cluster_id.id), ("namespace", "=", self.namespace),
                           ("owner_kind", "=", self._k8s_kind), ("owner_name", "=", self.name)]}

    @staticmethod
    def _health(ready, want):
        if not want:
            return "healthy"
        if ready <= 0:
            return "down"
        return "healthy" if ready >= want else "degraded"

    def _images(self, obj):
        tmpl = ((obj.get("spec") or {}).get("template") or {}).get("spec") or {}
        return "\n".join(c.get("image", "") for c in tmpl.get("containers") or [])

    def _propose(self, action_type, **extra):
        self.ensure_one()
        vals = {"cluster_id": self.cluster_id.id, "action_type": action_type,
                "target_kind": self._k8s_kind, "namespace": self.namespace,
                "target_name": self.name, "proposed_by": "user",
                "reason": "Requested manually by %s" % self.env.user.name}
        vals.update(extra)
        act = self.env["k8s.remediation.action"].create(vals)
        act.action_submit()
        return {"type": "ir.actions.act_window", "res_model": "k8s.remediation.action",
                "res_id": act.id, "view_mode": "form"}

    def action_rollout_restart(self):
        return self._propose("rollout_restart")


class K8sDaemonSet(models.Model):
    _name = "k8s.daemonset"
    _description = "Kubernetes DaemonSet"
    _inherit = ["k8s.workload.mixin"]
    _k8s_kind = "DaemonSet"
    _order = "health desc, namespace, name"

    desired = fields.Integer()
    current = fields.Integer()
    ready = fields.Integer()
    updated = fields.Integer("Up-to-date")
    available = fields.Integer()
    unavailable = fields.Integer()
    misscheduled = fields.Integer()
    node_selector = fields.Char()
    update_strategy = fields.Char()

    def _k8s_vals(self, cluster, obj):
        st, spec = obj.get("status") or {}, obj.get("spec") or {}
        desired, ready = st.get("desiredNumberScheduled", 0), st.get("numberReady", 0)
        tmpl = (spec.get("template") or {}).get("spec") or {}
        return {
            "desired": desired, "current": st.get("currentNumberScheduled", 0), "ready": ready,
            "updated": st.get("updatedNumberScheduled", 0),
            "available": st.get("numberAvailable", 0),
            "unavailable": st.get("numberUnavailable", 0),
            "misscheduled": st.get("numberMisscheduled", 0),
            "node_selector": ",".join("%s=%s" % kv for kv in (tmpl.get("nodeSelector") or {}).items()),
            "update_strategy": (spec.get("updateStrategy") or {}).get("type"),
            "health": self._health(ready, desired),
            "images": self._images(obj),
        }


class K8sStatefulSet(models.Model):
    _name = "k8s.statefulset"
    _description = "Kubernetes StatefulSet"
    _inherit = ["k8s.workload.mixin"]
    _k8s_kind = "StatefulSet"
    _order = "health desc, namespace, name"

    replicas = fields.Integer()
    ready_replicas = fields.Integer()
    current_replicas = fields.Integer()
    updated_replicas = fields.Integer()
    current_revision = fields.Char()
    update_revision = fields.Char()
    service_name = fields.Char()
    pod_management_policy = fields.Char()
    volume_claim_templates = fields.Char()

    def _k8s_vals(self, cluster, obj):
        st, spec = obj.get("status") or {}, obj.get("spec") or {}
        want, ready = spec.get("replicas", 1), st.get("readyReplicas", 0)
        return {
            "replicas": want, "ready_replicas": ready,
            "current_replicas": st.get("currentReplicas", 0),
            "updated_replicas": st.get("updatedReplicas", 0),
            "current_revision": st.get("currentRevision"),
            "update_revision": st.get("updateRevision"),
            "service_name": spec.get("serviceName"),
            "pod_management_policy": spec.get("podManagementPolicy"),
            "volume_claim_templates": ",".join(
                (v.get("metadata") or {}).get("name", "") for v in spec.get("volumeClaimTemplates") or []),
            "health": self._health(ready, want),
            "images": self._images(obj),
        }

    def action_scale_wizard(self):
        return self._propose("scale", replicas=self.replicas)


class K8sDeployment(models.Model):
    _name = "k8s.deployment"
    _description = "Kubernetes Deployment"
    _inherit = ["k8s.workload.mixin"]
    _k8s_kind = "Deployment"
    _order = "health desc, namespace, name"

    replicas = fields.Integer()
    ready_replicas = fields.Integer()
    available_replicas = fields.Integer()
    updated_replicas = fields.Integer()
    strategy = fields.Char()

    def _k8s_vals(self, cluster, obj):
        st, spec = obj.get("status") or {}, obj.get("spec") or {}
        want, avail = spec.get("replicas", 1), st.get("availableReplicas", 0)
        return {
            "replicas": want, "ready_replicas": st.get("readyReplicas", 0),
            "available_replicas": avail, "updated_replicas": st.get("updatedReplicas", 0),
            "strategy": (spec.get("strategy") or {}).get("type"),
            "health": self._health(avail, want), "images": self._images(obj),
        }

    def action_rollout_undo(self):
        return self._propose("rollout_undo")


class K8sEvent(models.Model):
    _name = "k8s.event"
    _description = "Kubernetes Warning Event"
    _inherit = ["k8s.resource.mixin"]
    _k8s_kind = "Event"
    _order = "last_timestamp desc"

    event_type = fields.Char("Type")
    reason = fields.Char(index=True)
    message = fields.Text()
    involved_kind = fields.Char()
    involved_name = fields.Char(index=True)
    count = fields.Integer()
    last_timestamp = fields.Datetime()

    def _base_vals(self, cluster, obj):
        vals = super()._base_vals(cluster, obj)
        vals["manifest"] = False  # events are noisy; no need to keep YAML
        vals["labels"] = False
        return vals

    def _k8s_vals(self, cluster, obj):
        inv = obj.get("involvedObject") or {}
        last = obj.get("lastTimestamp") or obj.get("eventTime") or \
            (obj.get("metadata") or {}).get("creationTimestamp")
        return {
            "event_type": obj.get("type"), "reason": obj.get("reason"),
            "message": obj.get("message"), "involved_kind": inv.get("kind"),
            "involved_name": inv.get("name"), "count": obj.get("count") or 1,
            "last_timestamp": R.parse_ts(last),
        }

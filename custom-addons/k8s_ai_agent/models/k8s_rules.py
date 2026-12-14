"""Deterministic Kubernetes issue detection rules + built-in runbooks.
Pure Python (no Odoo imports) so it can be unit-tested in isolation.

A *finding* is a dict:
    fingerprint, issue_type, category, severity, resource_kind, namespace,
    resource_name, node_name, container, message, evidence, owner_kind,
    owner_name, suggested_action
"""
import re
from datetime import datetime, timezone

# --------------------------------------------------------------------- helpers
_BIN = {"Ki": 2**10, "Mi": 2**20, "Gi": 2**30, "Ti": 2**40, "Pi": 2**50, "Ei": 2**60}
_DEC = {"n": 1e-9, "u": 1e-6, "m": 1e-3, "": 1, "k": 1e3, "K": 1e3, "M": 1e6,
        "G": 1e9, "T": 1e12, "P": 1e15, "E": 1e18}


def parse_quantity(q):
    """'3500m' -> 3.5, '16Gi' -> 17179869184.0, '1e3' -> 1000."""
    if q in (None, ""):
        return 0.0
    q = str(q).strip()
    m = re.match(r"^([+-]?[0-9.]+(?:[eE][+-]?[0-9]+)?)([a-zA-Z]*)$", q)
    if not m:
        return 0.0
    num, suf = float(m.group(1)), m.group(2)
    if suf in _BIN:
        return num * _BIN[suf]
    return num * _DEC.get(suf, 1)


def bytes_to_gib(q):
    return round(parse_quantity(q) / 2**30, 2)


def parse_ts(value):
    """RFC3339 -> naive UTC datetime (Odoo convention)."""
    if not value:
        return None
    try:
        v = value.replace("Z", "+00:00")
        if "." in v:  # trim fractional secs to 6 digits
            head, tail = v.split(".", 1)
            frac = re.match(r"(\d+)(.*)", tail)
            v = "%s.%s%s" % (head, frac.group(1)[:6], frac.group(2))
        dt = datetime.fromisoformat(v)
        if dt.tzinfo:
            dt = dt.astimezone(timezone.utc).replace(tzinfo=None)
        return dt
    except (ValueError, AttributeError):
        return None


def utcnow():
    return datetime.now(timezone.utc).replace(tzinfo=None)


def minutes_since(ts, now=None):
    dt = parse_ts(ts) if isinstance(ts, str) else ts
    if not dt:
        return 0
    return ((now or utcnow()) - dt).total_seconds() / 60.0


def owner_of(obj):
    refs = (obj.get("metadata") or {}).get("ownerReferences") or []
    ctrl = next((r for r in refs if r.get("controller")), refs[0] if refs else None)
    return (ctrl.get("kind"), ctrl.get("name")) if ctrl else (None, None)


def guess_top_owner(kind, name):
    """ReplicaSet 'web-7d9f8c6b5' -> ('Deployment', 'web') without an API call."""
    if kind == "ReplicaSet" and name and "-" in name:
        return "Deployment", name.rsplit("-", 1)[0]
    return kind, name


def pod_display_status(pod):
    """Replicates the STATUS column of `kubectl get pods`."""
    md, st = pod.get("metadata") or {}, pod.get("status") or {}
    reason = st.get("reason") or st.get("phase") or "Unknown"
    for cs in st.get("initContainerStatuses") or []:
        s = cs.get("state") or {}
        if s.get("terminated") and s["terminated"].get("exitCode", 0) != 0:
            reason = "Init:" + (s["terminated"].get("reason") or "Error")
            break
        if s.get("waiting") and s["waiting"].get("reason") not in (None, "PodInitializing"):
            reason = "Init:" + s["waiting"]["reason"]
            break
    else:
        for cs in st.get("containerStatuses") or []:
            s = cs.get("state") or {}
            if s.get("waiting") and s["waiting"].get("reason"):
                reason = s["waiting"]["reason"]
            elif s.get("terminated") and s["terminated"].get("reason"):
                reason = s["terminated"]["reason"]
    if md.get("deletionTimestamp"):
        reason = "Terminating"
    return reason


def node_ready_status(node):
    for c in (node.get("status") or {}).get("conditions") or []:
        if c.get("type") == "Ready":
            return {"True": "Ready", "False": "NotReady"}.get(c.get("status"), "Unknown")
    return "Unknown"


def node_roles(node):
    labels = (node.get("metadata") or {}).get("labels") or {}
    roles = [k.split("/", 1)[1] for k in labels if k.startswith("node-role.kubernetes.io/")]
    return ",".join(sorted(r for r in roles if r)) or "worker"


# ------------------------------------------------------------------ findings
def _f(issue_type, category, severity, kind, ns, name, message, evidence="",
       node=None, container=None, owner=(None, None), action=None):
    fp = ":".join(str(x or "") for x in (issue_type, kind, ns, name, container))
    return {
        "fingerprint": fp, "issue_type": issue_type, "category": category,
        "severity": severity, "resource_kind": kind, "namespace": ns or False,
        "resource_name": name, "node_name": node or False,
        "container": container or False, "message": message,
        "evidence": evidence, "owner_kind": owner[0] or False,
        "owner_name": owner[1] or False, "suggested_action": action or False,
    }


WAITING_MAP = {
    "CrashLoopBackOff": ("crashloop", "high", "rollout_restart"),
    "ImagePullBackOff": ("image_pull", "high", None),
    "ErrImagePull": ("image_pull", "high", None),
    "InvalidImageName": ("image_pull", "high", None),
    "CreateContainerConfigError": ("config_error", "high", None),
    "CreateContainerError": ("config_error", "high", None),
    "RunContainerError": ("run_error", "high", None),
    "ContainerCannotRun": ("run_error", "high", None),
}


def detect_pod(pod, opts, now=None):
    now = now or utcnow()
    out = []
    md, st, spec = pod.get("metadata") or {}, pod.get("status") or {}, pod.get("spec") or {}
    ns, name = md.get("namespace"), md.get("name")
    node = spec.get("nodeName")
    owner = guess_top_owner(*owner_of(pod))
    phase = st.get("phase")

    if md.get("deletionTimestamp"):
        mins = minutes_since(md["deletionTimestamp"], now)
        if mins >= opts.get("terminating_minutes", 10):
            out.append(_f("stuck_terminating", "pod", "medium", "Pod", ns, name,
                          "Pod stuck in Terminating for %d min (finalizers: %s)" % (
                              mins, ", ".join(md.get("finalizers") or []) or "none"),
                          node=node, owner=owner, action="force_delete_pod"))
        return out

    if phase == "Failed" and st.get("reason") == "Evicted":
        out.append(_f("evicted", "pod", "low", "Pod", ns, name,
                      "Pod evicted: %s" % (st.get("message") or ""), node=node,
                      owner=owner, action="delete_evicted_pods"))
        return out

    if phase == "Pending":
        sched = next((c for c in st.get("conditions") or [] if c.get("type") == "PodScheduled"), None)
        age = minutes_since(md.get("creationTimestamp"), now)
        if sched and sched.get("status") == "False" and sched.get("reason") == "Unschedulable":
            out.append(_f("unschedulable", "pod", "high", "Pod", ns, name,
                          "Pod cannot be scheduled: %s" % (sched.get("message") or ""),
                          owner=owner))
        elif age >= opts.get("pending_minutes", 10) and not (st.get("containerStatuses") or st.get("initContainerStatuses")):
            out.append(_f("pending", "pod", "medium", "Pod", ns, name,
                          "Pod Pending for %d min" % age, node=node, owner=owner))

    all_cs = [(c, True) for c in st.get("initContainerStatuses") or []] + \
             [(c, False) for c in st.get("containerStatuses") or []]
    for cs, is_init in all_cs:
        cname = cs.get("name")
        state, last = cs.get("state") or {}, cs.get("lastState") or {}
        waiting = state.get("waiting") or {}
        wr = waiting.get("reason")
        if wr in WAITING_MAP:
            itype, sev, act = WAITING_MAP[wr]
            if itype == "crashloop" and (last.get("terminated") or {}).get("reason") == "OOMKilled":
                itype, act = "oom", "increase_memory"
                wr = "CrashLoopBackOff caused by OOMKilled (exit %s)" % (last["terminated"].get("exitCode"))
            out.append(_f(itype, "pod", sev, "Pod", ns, name,
                          "%sContainer '%s' %s: %s" % ("Init " if is_init else "", cname, wr,
                                                       (waiting.get("message") or "")[:400]),
                          evidence="restarts=%s image=%s" % (cs.get("restartCount"), cs.get("image")),
                          node=node, container=cname, owner=owner, action=act))
            continue
        lt = last.get("terminated") or {}
        if lt.get("reason") == "OOMKilled" and minutes_since(lt.get("finishedAt"), now) <= 60:
            out.append(_f("oom", "pod", "high", "Pod", ns, name,
                          "Container '%s' was OOMKilled (exit %s) %d min ago" % (
                              cname, lt.get("exitCode"), minutes_since(lt.get("finishedAt"), now)),
                          node=node, container=cname, owner=owner, action="increase_memory"))
            continue
        rc = cs.get("restartCount") or 0
        if rc >= opts.get("restart_threshold", 5) and lt and minutes_since(lt.get("finishedAt"), now) <= 60:
            out.append(_f("high_restarts", "pod", "medium", "Pod", ns, name,
                          "Container '%s' restarted %d times (last exit: %s, code %s)" % (
                              cname, rc, lt.get("reason"), lt.get("exitCode")),
                          node=node, container=cname, owner=owner, action="rollout_restart"))
            continue
        if not is_init and state.get("running") and not cs.get("ready"):
            mins = minutes_since(state["running"].get("startedAt"), now)
            if mins >= opts.get("pending_minutes", 10):
                out.append(_f("not_ready", "pod", "medium", "Pod", ns, name,
                              "Container '%s' running %d min but not Ready (readiness probe failing)" % (cname, mins),
                              node=node, container=cname, owner=owner))
    return out


def detect_node(node, opts, now=None):
    out = []
    name = (node.get("metadata") or {}).get("name")
    conds = {c.get("type"): c for c in (node.get("status") or {}).get("conditions") or []}
    ready = conds.get("Ready")
    if not ready or ready.get("status") != "True":
        out.append(_f("node_not_ready", "node", "critical", "Node", None, name,
                      "Node %s is %s: %s" % (name, node_ready_status(node),
                                             (ready or {}).get("message", "no Ready condition")),
                      node=name))
    for ctype, itype in (("MemoryPressure", "memory_pressure"), ("DiskPressure", "disk_pressure"),
                         ("PIDPressure", "pid_pressure"), ("NetworkUnavailable", "network_unavailable")):
        c = conds.get(ctype)
        if c and c.get("status") == "True":
            out.append(_f(itype, "node", "high", "Node", None, name,
                          "Node %s has %s: %s" % (name, ctype, c.get("message", "")), node=name,
                          action="cordon_node"))
    spec = node.get("spec") or {}
    if spec.get("unschedulable"):
        out.append(_f("node_cordoned", "node", "low", "Node", None, name,
                      "Node %s is cordoned (SchedulingDisabled)" % name, node=name,
                      action="uncordon_node"))
    return out


def detect_daemonset(ds, opts, now=None):
    out = []
    md, st = ds.get("metadata") or {}, ds.get("status") or {}
    ns, name = md.get("namespace"), md.get("name")
    desired = st.get("desiredNumberScheduled", 0)
    ready = st.get("numberReady", 0)
    unavailable = st.get("numberUnavailable", 0)
    if desired and (ready < desired or unavailable):
        sev = "critical" if ready == 0 else "high"
        out.append(_f("ds_unavailable", "daemonset", sev, "DaemonSet", ns, name,
                      "DaemonSet %d/%d ready, %d unavailable" % (ready, desired, unavailable),
                      action="rollout_restart"))
    if st.get("numberMisscheduled"):
        out.append(_f("ds_misscheduled", "daemonset", "low", "DaemonSet", ns, name,
                      "DaemonSet has %d mis-scheduled pods" % st["numberMisscheduled"]))
    if st.get("observedGeneration", 0) >= md.get("generation", 0) and \
            st.get("updatedNumberScheduled", desired) < desired and ready == desired:
        out.append(_f("ds_rollout_stuck", "daemonset", "medium", "DaemonSet", ns, name,
                      "DaemonSet rollout incomplete: %d/%d updated" % (
                          st.get("updatedNumberScheduled", 0), desired)))
    return out


def detect_statefulset(sts, opts, now=None):
    out = []
    md, st, spec = sts.get("metadata") or {}, sts.get("status") or {}, sts.get("spec") or {}
    ns, name = md.get("namespace"), md.get("name")
    want = spec.get("replicas", 1)
    ready = st.get("readyReplicas", 0)
    if want and ready < want:
        sev = "critical" if ready == 0 else "high"
        out.append(_f("sts_degraded", "statefulset", sev, "StatefulSet", ns, name,
                      "StatefulSet %d/%d replicas ready" % (ready, want)))
    if st.get("updateRevision") and st.get("currentRevision") and \
            st["updateRevision"] != st["currentRevision"] and \
            st.get("updatedReplicas", 0) < want and ready < want:
        out.append(_f("sts_rollout_stuck", "statefulset", "high", "StatefulSet", ns, name,
                      "StatefulSet rollout stuck: %d/%d updated (%s -> %s). With "
                      "OrderedReady policy a broken pod blocks the rollout." % (
                          st.get("updatedReplicas", 0), want, st["currentRevision"],
                          st["updateRevision"])))
    return out


def detect_deployment(dep, opts, now=None):
    out = []
    md, st, spec = dep.get("metadata") or {}, dep.get("status") or {}, dep.get("spec") or {}
    ns, name = md.get("namespace"), md.get("name")
    want = spec.get("replicas", 1)
    avail = st.get("availableReplicas", 0)
    for c in st.get("conditions") or []:
        if c.get("type") == "Progressing" and c.get("reason") == "ProgressDeadlineExceeded":
            out.append(_f("deploy_rollout_failed", "deployment", "high", "Deployment", ns, name,
                          "Deployment rollout exceeded its progress deadline: %s" % c.get("message", ""),
                          action="rollout_undo"))
    if want and avail < want:
        out.append(_f("deploy_degraded", "deployment", "critical" if avail == 0 else "medium",
                      "Deployment", ns, name, "Deployment %d/%d replicas available" % (avail, want)))
    return out


def detect_pvc(pvc, opts, now=None):
    md, st = pvc.get("metadata") or {}, pvc.get("status") or {}
    if st.get("phase") == "Pending" and minutes_since(md.get("creationTimestamp"), now) >= 5:
        return [_f("pvc_pending", "storage", "high", "PersistentVolumeClaim", md.get("namespace"),
                   md.get("name"), "PVC Pending (storageClass=%s)" % (
                       (pvc.get("spec") or {}).get("storageClassName") or "default"))]
    if st.get("phase") == "Lost":
        return [_f("pvc_lost", "storage", "critical", "PersistentVolumeClaim", md.get("namespace"),
                   md.get("name"), "PVC lost its bound PersistentVolume")]
    return []


def detect_all(data, opts=None, now=None):
    """data: dict with lists under nodes/pods/daemonsets/statefulsets/deployments/pvcs"""
    opts = opts or {}
    now = now or utcnow()
    out = []
    for fn, key in ((detect_node, "nodes"), (detect_pod, "pods"),
                    (detect_daemonset, "daemonsets"), (detect_statefulset, "statefulsets"),
                    (detect_deployment, "deployments"), (detect_pvc, "pvcs")):
        for obj in data.get(key) or []:
            out.extend(fn(obj, opts, now))
    # Evicted pods: group per namespace so one cleanup action handles them all
    seen = {}
    for f in out:
        if f["issue_type"] == "evicted":
            seen.setdefault(f["namespace"], []).append(f)
    out = [f for f in out if f["issue_type"] != "evicted"]
    for ns, items in seen.items():
        g = _f("evicted", "pod", "low", "Namespace", ns, ns,
               "%d evicted pod(s) in namespace %s" % (len(items), ns),
               evidence="\n".join("%s: %s" % (i["resource_name"], i["message"]) for i in items[:50]),
               action="delete_evicted_pods")
        out.append(g)
    return out


# ------------------------------------------------------------------ runbooks
PLAYBOOKS = {
    "crashloop": "Container keeps crashing. 1) Read previous logs (kubectl logs --previous). "
                 "2) Check exit code: 1=app error, 137=SIGKILL/OOM, 139=segfault, 143=SIGTERM. "
                 "3) Verify env vars, ConfigMaps/Secrets, command/args and liveness probe timing. "
                 "4) Fix config or roll back image; restart only if failure was transient.",
    "oom": "Container exceeded its memory limit. Compare usage with limits, look for leaks, "
           "then raise memory limit (and request) on the owning workload by ~50% or tune the "
           "runtime heap (e.g. -Xmx, NODE_OPTIONS).",
    "image_pull": "Image cannot be pulled. Check image name/tag spelling, registry reachability "
                  "from nodes, imagePullSecrets and registry rate limits. Fix the image reference "
                  "or the pull secret.",
    "config_error": "Container cannot be created. Usually a missing ConfigMap/Secret or key "
                    "referenced by env/volume. Create the missing object or fix the reference.",
    "run_error": "Runtime could not start the container: invalid command/entrypoint, bad volume "
                 "mount or security context. Inspect events and spec.",
    "unschedulable": "Scheduler cannot place the pod: insufficient CPU/memory, taints without "
                     "tolerations, nodeSelector/affinity mismatch, or unbound PVC. Read the "
                     "scheduler message; add capacity, relax constraints or fix requests.",
    "pending": "Pod Pending without scheduling error: check image pulls, init containers, "
               "volume attach events and CNI on the node.",
    "not_ready": "Readiness probe failing. Check the probe path/port, app startup time and "
                 "dependencies (DB, cache). Increase initialDelaySeconds or fix the dependency.",
    "high_restarts": "Frequent restarts. Inspect previous logs and liveness probe; a liveness "
                     "probe that is too aggressive causes restart loops.",
    "stuck_terminating": "Pod stuck Terminating: node may be down or a finalizer blocks deletion. "
                         "If the node is gone, force delete (grace 0). For StatefulSets confirm "
                         "the old pod is really dead first to avoid split-brain.",
    "evicted": "Pods evicted due to node resource pressure. Clean up evicted pods and address "
               "the pressure (disk/memory) on the node; set proper requests/limits.",
    "node_not_ready": "Node NotReady: kubelet stopped posting status. Check kubelet/containerd "
                      "service, disk space, network to control plane, and cloud instance health. "
                      "Cordon & drain if it will not recover; replace the node.",
    "memory_pressure": "Node memory pressure: identify top consumers, set limits, cordon the node "
                       "to stop new pods, consider adding nodes.",
    "disk_pressure": "Node disk pressure: prune images (crictl rmi --prune), clean logs/emptyDir, "
                     "enlarge disk. Cordon until resolved.",
    "pid_pressure": "Node PID pressure: find processes leaking threads/forks; set pod pid limits.",
    "network_unavailable": "Node network not configured: check the CNI plugin DaemonSet on that node.",
    "node_cordoned": "Node is cordoned. Uncordon once maintenance is complete.",
    "ds_unavailable": "DaemonSet pods missing/unready on some nodes. Check those pods for "
                      "crash/pull errors, node taints vs tolerations and resource limits.",
    "ds_misscheduled": "DaemonSet pods running on nodes they should not (selector/taint changed).",
    "ds_rollout_stuck": "DaemonSet update not progressing; check maxUnavailable and failing new pods.",
    "sts_degraded": "StatefulSet replicas not ready. Pods start in order, so one broken ordinal "
                    "blocks the rest. Inspect the lowest unready ordinal, its PVC and logs.",
    "sts_rollout_stuck": "StatefulSet rollout stuck. With OrderedReady a crashing new pod blocks "
                         "progress: fix the template (or roll back), then delete the broken pod "
                         "so it is recreated with the corrected spec.",
    "deploy_rollout_failed": "Deployment exceeded progress deadline. Roll back to the previous "
                             "ReplicaSet or fix the new pods' errors.",
    "deploy_degraded": "Deployment has fewer available replicas than desired. Inspect its pods.",
    "pvc_pending": "PVC Pending: StorageClass missing, provisioner down, no matching PV, or "
                   "WaitForFirstConsumer waiting for a pod. Check events on the PVC.",
    "pvc_lost": "PVC Lost: its PV was deleted. Restore from backup; data may be lost.",
}

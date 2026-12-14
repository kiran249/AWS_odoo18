"""Realistic Kubernetes API payloads used by the tests."""
from datetime import datetime, timedelta, timezone


def ts(minutes_ago=0):
    return (datetime.now(timezone.utc) - timedelta(minutes=minutes_ago)).strftime("%Y-%m-%dT%H:%M:%SZ")


def node(name, ready=True, disk_pressure=False, cordoned=False):
    return {
        "kind": "Node",
        "metadata": {"name": name, "uid": "node-" + name, "creationTimestamp": ts(5000),
                     "labels": {"node-role.kubernetes.io/worker": ""}},
        "spec": {"unschedulable": cordoned},
        "status": {
            "conditions": [
                {"type": "Ready", "status": "True" if ready else "Unknown",
                 "reason": "KubeletReady" if ready else "NodeStatusUnknown",
                 "message": "kubelet is posting ready status" if ready else "Kubelet stopped posting node status."},
                {"type": "DiskPressure", "status": "True" if disk_pressure else "False",
                 "message": "kubelet has disk pressure" if disk_pressure else ""},
                {"type": "MemoryPressure", "status": "False"},
            ],
            "capacity": {"cpu": "4", "memory": "16374048Ki", "pods": "110"},
            "allocatable": {"cpu": "3920m", "memory": "15223072Ki", "pods": "110"},
            "addresses": [{"type": "InternalIP", "address": "10.0.0.%d" % (len(name))}],
            "nodeInfo": {"kubeletVersion": "v1.31.2", "osImage": "Ubuntu 24.04",
                         "containerRuntimeVersion": "containerd://1.7.22"},
        },
    }


def pod(name, ns="shop", owner=("ReplicaSet", "web-7d9f8c6b5"), node_name="worker-1",
        waiting=None, last_terminated=None, restarts=0, phase="Running", ready=True,
        deletion_minutes=None, sched_unschedulable=False, evicted=False, env_secret=True):
    cs = {"name": "app", "ready": ready, "restartCount": restarts, "image": "shop/web:1.4.2",
          "state": {"running": {"startedAt": ts(60)}}, "lastState": {}}
    if waiting:
        cs["state"] = {"waiting": {"reason": waiting, "message": "back-off restarting failed container"}}
    if last_terminated:
        cs["lastState"] = {"terminated": {"reason": last_terminated, "exitCode": 137 if last_terminated == "OOMKilled" else 1,
                                          "finishedAt": ts(3)}}
    md = {"name": name, "namespace": ns, "uid": "pod-%s-%s" % (ns, name), "creationTimestamp": ts(120),
          "ownerReferences": [{"kind": owner[0], "name": owner[1], "controller": True, "uid": "x"}] if owner else []}
    if deletion_minutes is not None:
        md["deletionTimestamp"] = ts(deletion_minutes)
        md["finalizers"] = ["kubernetes.io/pvc-protection"]
    status = {"phase": phase, "containerStatuses": [cs], "podIP": "10.244.1.5", "qosClass": "Burstable"}
    if sched_unschedulable:
        status = {"phase": "Pending", "conditions": [{"type": "PodScheduled", "status": "False",
                                                      "reason": "Unschedulable",
                                                      "message": "0/3 nodes are available: 3 Insufficient memory."}]}
    if evicted:
        status = {"phase": "Failed", "reason": "Evicted",
                  "message": "The node was low on resource: ephemeral-storage."}
    return {
        "kind": "Pod", "metadata": md,
        "spec": {"nodeName": node_name, "containers": [{
            "name": "app", "image": "shop/web:1.4.2",
            "env": [{"name": "DB_PASSWORD", "value": "s3cr3t"}] if env_secret else [],
            "resources": {"limits": {"memory": "512Mi"}, "requests": {"memory": "256Mi"}}}]},
        "status": status,
    }


def daemonset(name, ns="kube-system", desired=3, ready=3):
    return {"kind": "DaemonSet",
            "metadata": {"name": name, "namespace": ns, "uid": "ds-" + name, "generation": 2,
                         "creationTimestamp": ts(9000)},
            "spec": {"template": {"spec": {"containers": [{"name": name, "image": "%s:v1" % name}]}},
                     "updateStrategy": {"type": "RollingUpdate"}},
            "status": {"desiredNumberScheduled": desired, "currentNumberScheduled": desired,
                       "numberReady": ready, "updatedNumberScheduled": desired,
                       "numberAvailable": ready, "numberUnavailable": desired - ready,
                       "numberMisscheduled": 0, "observedGeneration": 2}}


def statefulset(name, ns="data", replicas=3, ready=3, stuck=False):
    return {"kind": "StatefulSet",
            "metadata": {"name": name, "namespace": ns, "uid": "sts-" + name, "creationTimestamp": ts(9000)},
            "spec": {"replicas": replicas, "serviceName": name, "podManagementPolicy": "OrderedReady",
                     "volumeClaimTemplates": [{"metadata": {"name": "data"}}],
                     "template": {"spec": {"containers": [{"name": name, "image": "%s:7" % name}]}}},
            "status": {"replicas": replicas, "readyReplicas": ready, "currentReplicas": replicas,
                       "updatedReplicas": 1 if stuck else replicas,
                       "currentRevision": "%s-aaa" % name,
                       "updateRevision": "%s-bbb" % name if stuck else "%s-aaa" % name}}


def deployment(name, ns="shop", replicas=2, available=2):
    return {"kind": "Deployment",
            "metadata": {"name": name, "namespace": ns, "uid": "dep-" + name, "creationTimestamp": ts(9000)},
            "spec": {"replicas": replicas, "strategy": {"type": "RollingUpdate"},
                     "template": {"spec": {"containers": [{"name": "app", "image": "shop/web:1.4.2",
                                                           "resources": {"limits": {"memory": "512Mi"}}}]}}},
            "status": {"replicas": replicas, "readyReplicas": available, "availableReplicas": available,
                       "updatedReplicas": replicas}}


def pvc(name, ns="data", phase="Bound"):
    return {"kind": "PersistentVolumeClaim",
            "metadata": {"name": name, "namespace": ns, "uid": "pvc-" + name, "creationTimestamp": ts(30)},
            "spec": {"storageClassName": "gp3"}, "status": {"phase": phase}}


def event(name, reason, msg, kind="Pod", ns="shop"):
    return {"kind": "Event", "type": "Warning", "reason": reason, "message": msg, "count": 7,
            "lastTimestamp": ts(1),
            "metadata": {"name": name + ".abc", "namespace": ns, "uid": "ev-%s-%s" % (name, reason),
                         "creationTimestamp": ts(10)},
            "involvedObject": {"kind": kind, "name": name, "namespace": ns}}


def unhealthy_cluster():
    return {
        "nodes": [node("worker-1"), node("worker-2", disk_pressure=True), node("worker-3", ready=False)],
        "pods": [
            pod("web-7d9f8c6b5-abcde", waiting="CrashLoopBackOff", restarts=12, ready=False,
                last_terminated="Error"),
            pod("api-5c6d7e8f9-xyz12", owner=("ReplicaSet", "api-5c6d7e8f9"), waiting="CrashLoopBackOff",
                restarts=4, ready=False, last_terminated="OOMKilled"),
            pod("img-6b7c8d9e0-qqqqq", owner=("ReplicaSet", "img-6b7c8d9e0"), waiting="ImagePullBackOff", ready=False),
            pod("big-1", owner=("ReplicaSet", "big-111"), sched_unschedulable=True),
            pod("old-1", owner=("ReplicaSet", "old-222"), evicted=True),
            pod("old-2", owner=("ReplicaSet", "old-222"), evicted=True),
            pod("redis-0", ns="data", owner=("StatefulSet", "redis"), deletion_minutes=30),
            pod("healthy-1", owner=("ReplicaSet", "ok-333")),
        ],
        "daemonsets": [daemonset("kube-proxy"), daemonset("fluent-bit", ns="logging", desired=3, ready=1)],
        "statefulsets": [statefulset("redis", ready=2, stuck=True), statefulset("pg")],
        "deployments": [deployment("web", available=0), deployment("ok")],
        "pvcs": [pvc("data-redis-0"), pvc("data-kafka-0", phase="Pending")],
        "events": [event("web-7d9f8c6b5-abcde", "BackOff", "Back-off restarting failed container")],
    }


def healthy_cluster():
    return {
        "nodes": [node("worker-1"), node("worker-2")],
        "pods": [pod("healthy-1", owner=("ReplicaSet", "ok-333"))],
        "daemonsets": [daemonset("kube-proxy", desired=2, ready=2)],
        "statefulsets": [statefulset("pg")],
        "deployments": [deployment("ok")],
        "pvcs": [pvc("data-pg-0")],
        "events": [],
    }

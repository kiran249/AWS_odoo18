"""Lightweight Kubernetes REST client (no dependency on the `kubernetes` pip
package). Supports bearer-token auth and kubeconfig files with embedded
certificates/tokens. Everything here is plain Python so it can be unit-tested
without Odoo.
"""
import base64
import json
import logging
import os
import tempfile
from datetime import datetime, timezone

import requests
import yaml

_logger = logging.getLogger(__name__)


class K8sError(Exception):
    def __init__(self, message, status=None, body=None):
        super().__init__(message)
        self.status = status
        self.body = body


WORKLOAD_PATHS = {
    "Deployment": "/apis/apps/v1/namespaces/{ns}/deployments/{name}",
    "StatefulSet": "/apis/apps/v1/namespaces/{ns}/statefulsets/{name}",
    "DaemonSet": "/apis/apps/v1/namespaces/{ns}/daemonsets/{name}",
    "ReplicaSet": "/apis/apps/v1/namespaces/{ns}/replicasets/{name}",
    "Pod": "/api/v1/namespaces/{ns}/pods/{name}",
    "PersistentVolumeClaim": "/api/v1/namespaces/{ns}/persistentvolumeclaims/{name}",
    "Service": "/api/v1/namespaces/{ns}/services/{name}",
    "Job": "/apis/batch/v1/namespaces/{ns}/jobs/{name}",
}

SCALABLE_KINDS = ("Deployment", "StatefulSet", "ReplicaSet")
RESTARTABLE_KINDS = ("Deployment", "StatefulSet", "DaemonSet")


def _b64_to_file(data, suffix):
    fd, path = tempfile.mkstemp(suffix=suffix, prefix="k8sai_")
    with os.fdopen(fd, "wb") as fh:
        fh.write(base64.b64decode(data))
    os.chmod(path, 0o600)
    return path


def _text_to_file(text, suffix):
    fd, path = tempfile.mkstemp(suffix=suffix, prefix="k8sai_")
    with os.fdopen(fd, "w") as fh:
        fh.write(text)
    os.chmod(path, 0o600)
    return path


class K8sClient:
    """Minimal synchronous Kubernetes API client. Use as a context manager so
    temporary certificate files are always removed."""

    def __init__(self, server, token=None, ca_pem=None, ca_b64=None,
                 verify=True, client_cert_b64=None, client_key_b64=None,
                 timeout=20, dry_run=False):
        if not server:
            raise K8sError("API server URL is required")
        self.server = server.rstrip("/")
        self.timeout = timeout
        self.dry_run = dry_run
        self._tmp = []
        self.session = requests.Session()
        self.session.headers["Accept"] = "application/json"
        if token:
            self.session.headers["Authorization"] = "Bearer %s" % token.strip()
        if not verify:
            self.session.verify = False
        elif ca_b64:
            self.session.verify = self._track(_b64_to_file(ca_b64, ".crt"))
        elif ca_pem and ca_pem.strip():
            self.session.verify = self._track(_text_to_file(ca_pem, ".crt"))
        if client_cert_b64 and client_key_b64:
            self.session.cert = (
                self._track(_b64_to_file(client_cert_b64, ".crt")),
                self._track(_b64_to_file(client_key_b64, ".key")),
            )

    # ------------------------------------------------------------------ setup
    @classmethod
    def from_kubeconfig(cls, kubeconfig_text, context=None, **kw):
        try:
            cfg = yaml.safe_load(kubeconfig_text) or {}
        except yaml.YAMLError as e:
            raise K8sError("Invalid kubeconfig YAML: %s" % e)
        ctx_name = context or cfg.get("current-context")
        contexts = {c["name"]: c.get("context", {}) for c in cfg.get("contexts") or []}
        if not contexts:
            raise K8sError("kubeconfig has no contexts")
        ctx = contexts.get(ctx_name) or next(iter(contexts.values()))
        clusters = {c["name"]: c.get("cluster", {}) for c in cfg.get("clusters") or []}
        users = {u["name"]: u.get("user", {}) for u in cfg.get("users") or []}
        cl = clusters.get(ctx.get("cluster"), {})
        us = users.get(ctx.get("user"), {})
        if us.get("exec") or us.get("auth-provider"):
            raise K8sError(
                "kubeconfig user uses an exec/auth-provider plugin (e.g. aws, gcloud). "
                "Create a ServiceAccount token instead (see deploy/rbac.yaml).")
        token = us.get("token")
        if not token and us.get("tokenFile") and os.path.exists(us["tokenFile"]):
            with open(us["tokenFile"]) as fh:
                token = fh.read().strip()
        return cls(
            server=cl.get("server"),
            token=token,
            ca_b64=cl.get("certificate-authority-data"),
            verify=not cl.get("insecure-skip-tls-verify", False),
            client_cert_b64=us.get("client-certificate-data"),
            client_key_b64=us.get("client-key-data"),
            **kw,
        )

    def _track(self, path):
        self._tmp.append(path)
        return path

    def close(self):
        for p in self._tmp:
            try:
                os.unlink(p)
            except OSError:
                pass
        self._tmp = []
        self.session.close()

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()

    # ------------------------------------------------------------- transport
    def request(self, method, path, params=None, body=None,
                content_type="application/json", raw=False, mutating=False):
        params = dict(params or {})
        if mutating and self.dry_run:
            params["dryRun"] = "All"
        return self._transport(method, path, params, body, content_type, raw)

    def _transport(self, method, path, params, body, content_type, raw):
        headers = {}
        data = None
        if body is not None:
            headers["Content-Type"] = content_type
            data = json.dumps(body)
        try:
            resp = self.session.request(method, self.server + path, params=params,
                                        data=data, headers=headers,
                                        timeout=self.timeout)
        except requests.RequestException as e:
            raise K8sError("Cannot reach API server: %s" % e)
        if resp.status_code >= 400:
            msg = resp.text
            try:
                msg = resp.json().get("message", msg)
            except ValueError:
                pass
            raise K8sError("%s %s -> HTTP %s: %s" % (method, path, resp.status_code, msg[:500]),
                           status=resp.status_code, body=resp.text)
        if raw:
            return resp.text
        return resp.json() if resp.content else {}

    def get(self, path, params=None):
        return self.request("GET", path, params=params)

    def list_all(self, path, params=None, limit=500, max_items=20000):
        """GET a list endpoint following `continue` tokens."""
        params = dict(params or {}, limit=limit)
        items = []
        while True:
            data = self.get(path, params)
            items.extend(data.get("items") or [])
            cont = (data.get("metadata") or {}).get("continue")
            if not cont or len(items) >= max_items:
                break
            params["continue"] = cont
        return items

    # --------------------------------------------------------------- reading
    def version(self):
        return self.get("/version")

    @staticmethod
    def _ns_path(base, ns, res):
        return "%s/namespaces/%s/%s" % (base, ns, res) if ns else "%s/%s" % (base, res)

    def list_nodes(self):
        return self.list_all("/api/v1/nodes")

    def list_pods(self, ns=None, field_selector=None):
        params = {"fieldSelector": field_selector} if field_selector else None
        return self.list_all(self._ns_path("/api/v1", ns, "pods"), params)

    def list_daemonsets(self, ns=None):
        return self.list_all(self._ns_path("/apis/apps/v1", ns, "daemonsets"))

    def list_statefulsets(self, ns=None):
        return self.list_all(self._ns_path("/apis/apps/v1", ns, "statefulsets"))

    def list_deployments(self, ns=None):
        return self.list_all(self._ns_path("/apis/apps/v1", ns, "deployments"))

    def list_pvcs(self, ns=None):
        return self.list_all(self._ns_path("/api/v1", ns, "persistentvolumeclaims"))

    def list_events(self, ns=None, field_selector=None, max_items=2000):
        params = {"fieldSelector": field_selector} if field_selector else None
        return self.list_all(self._ns_path("/api/v1", ns, "events"), params,
                             max_items=max_items)

    def get_object(self, kind, ns, name):
        if kind == "Node":
            return self.get("/api/v1/nodes/%s" % name)
        if kind not in WORKLOAD_PATHS:
            raise K8sError("Unsupported kind %s" % kind)
        return self.get(WORKLOAD_PATHS[kind].format(ns=ns, name=name))

    def get_pod_logs(self, ns, name, container=None, previous=False, tail_lines=200):
        params = {"tailLines": tail_lines, "timestamps": "true"}
        if container:
            params["container"] = container
        if previous:
            params["previous"] = "true"
        return self.request("GET", "/api/v1/namespaces/%s/pods/%s/log" % (ns, name),
                            params=params, raw=True)

    def resolve_owner(self, pod):
        """Return (kind, name) of the top-level controller owning a pod."""
        refs = (pod.get("metadata") or {}).get("ownerReferences") or []
        ctrl = next((r for r in refs if r.get("controller")), refs[0] if refs else None)
        if not ctrl:
            return None, None
        kind, name = ctrl.get("kind"), ctrl.get("name")
        if kind == "ReplicaSet":
            ns = pod["metadata"]["namespace"]
            try:
                rs = self.get_object("ReplicaSet", ns, name)
                rrefs = rs.get("metadata", {}).get("ownerReferences") or []
                if rrefs:
                    return rrefs[0].get("kind"), rrefs[0].get("name")
            except K8sError:
                pass
        return kind, name

    # -------------------------------------------------------------- mutating
    def patch(self, kind, ns, name, body, strategic=True):
        if kind == "Node":
            path = "/api/v1/nodes/%s" % name
        else:
            path = WORKLOAD_PATHS[kind].format(ns=ns, name=name)
        ctype = ("application/strategic-merge-patch+json" if strategic
                 else "application/merge-patch+json")
        return self.request("PATCH", path, body=body, content_type=ctype, mutating=True)

    def delete_pod(self, ns, name, grace_period=None):
        params = {}
        if grace_period is not None:
            params["gracePeriodSeconds"] = grace_period
        return self.request("DELETE", "/api/v1/namespaces/%s/pods/%s" % (ns, name),
                            params=params, mutating=True)

    def evict_pod(self, ns, name):
        body = {"apiVersion": "policy/v1", "kind": "Eviction",
                "metadata": {"name": name, "namespace": ns}}
        return self.request("POST", "/api/v1/namespaces/%s/pods/%s/eviction" % (ns, name),
                            body=body, mutating=True)

    def rollout_restart(self, kind, ns, name):
        if kind not in RESTARTABLE_KINDS:
            raise K8sError("Rollout restart not supported for %s" % kind)
        ts = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        body = {"spec": {"template": {"metadata": {"annotations": {
            "kubectl.kubernetes.io/restartedAt": ts}}}}}
        return self.patch(kind, ns, name, body)

    def scale(self, kind, ns, name, replicas):
        if kind not in SCALABLE_KINDS:
            raise K8sError("Scaling not supported for %s" % kind)
        return self.patch(kind, ns, name, {"spec": {"replicas": int(replicas)}})

    def set_unschedulable(self, node, value=True):
        return self.patch("Node", None, node, {"spec": {"unschedulable": bool(value)}})

    def set_container_resources(self, kind, ns, name, container, limits=None, requests_=None):
        res = {}
        if limits:
            res["limits"] = limits
        if requests_:
            res["requests"] = requests_
        body = {"spec": {"template": {"spec": {"containers": [
            {"name": container, "resources": res}]}}}}
        return self.patch(kind, ns, name, body)

    def set_container_image(self, kind, ns, name, container, image):
        body = {"spec": {"template": {"spec": {"containers": [
            {"name": container, "image": image}]}}}}
        return self.patch(kind, ns, name, body)

    def rollout_undo(self, ns, name):
        """Deployment rollback to the previous revision (like
        `kubectl rollout undo`)."""
        dep = self.get_object("Deployment", ns, name)
        dep_uid = dep["metadata"]["uid"]
        rss = self.list_all("/apis/apps/v1/namespaces/%s/replicasets" % ns)
        owned = []
        for rs in rss:
            refs = rs["metadata"].get("ownerReferences") or []
            if any(r.get("uid") == dep_uid for r in refs):
                rev = int((rs["metadata"].get("annotations") or {}).get(
                    "deployment.kubernetes.io/revision", 0))
                owned.append((rev, rs))
        owned.sort(key=lambda x: x[0], reverse=True)
        if len(owned) < 2:
            raise K8sError("No previous revision to roll back to")
        rev, prev = owned[1]
        template = prev["spec"]["template"]
        labels = dict(template.get("metadata", {}).get("labels") or {})
        labels.pop("pod-template-hash", None)
        template.setdefault("metadata", {})["labels"] = labels
        body = {"spec": {"template": template}}
        self.patch("Deployment", ns, name, body, strategic=False)
        return "rolled back to revision %s" % rev

    def drain_node(self, node):
        """Cordon + evict every evictable pod (skips DaemonSet & mirror pods).
        Returns a list of per-pod results."""
        self.set_unschedulable(node, True)
        results = []
        pods = self.list_pods(field_selector="spec.nodeName=%s" % node)
        for p in pods:
            md = p.get("metadata", {})
            refs = md.get("ownerReferences") or []
            if any(r.get("kind") == "DaemonSet" for r in refs):
                continue
            if "kubernetes.io/config.mirror" in (md.get("annotations") or {}):
                continue
            if md.get("deletionTimestamp"):
                continue
            if (p.get("status") or {}).get("phase") in ("Succeeded", "Failed"):
                continue
            try:
                self.evict_pod(md["namespace"], md["name"])
                results.append("evicted %s/%s" % (md["namespace"], md["name"]))
            except K8sError as e:
                hint = " (blocked by PodDisruptionBudget)" if e.status == 429 else ""
                results.append("FAILED %s/%s: %s%s" % (md["namespace"], md["name"], e, hint))
        return results

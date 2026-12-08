#!/usr/bin/env bash
# First-time creation (or re-apply) of the Odoo + PostgreSQL objects in k8s/.
#
# Usage:
#   POSTGRES_PASSWORD='...' ODOO_ADMIN_PASSWD='...' ./scripts/deploy-k8s.sh
# Without POSTGRES_PASSWORD / ODOO_ADMIN_PASSWD the placeholder values in
# k8s/secret.yaml and k8s/odoo-config.yaml are used (fine for a test box only).
# Metabase is deployed too (set DEPLOY_METABASE=0 to skip); its Secret gets
# random values unless METABASE_DB_PASSWORD is given.
# A read-only streaming replica of PostgreSQL is deployed too (set
# DEPLOY_REPLICA=0 to skip); its replication password is random.
# Monitoring (Prometheus, Grafana, exporters) is deployed too (set
# DEPLOY_MONITORING=0 to skip); Grafana's admin password is random.
# An existing Secret is never overwritten, because PostgreSQL only reads the
# password when it first initialises its data folder.
set -Eeuo pipefail

cd "$(dirname "$0")/.."
NS="odoo18"

log() { printf '==> %s\n' "$*"; }

if [[ -z "${KUBECONFIG:-}" && -r /etc/rancher/k3s/k3s.yaml ]]; then
    export KUBECONFIG=/etc/rancher/k3s/k3s.yaml
fi
kubectl cluster-info >/dev/null

log "Namespace"
kubectl apply -f k8s/namespace.yaml

log "Database Secret"
if kubectl get secret odoo-db-secret -n "${NS}" >/dev/null 2>&1; then
    echo "Secret odoo-db-secret already exists; leaving it unchanged."
elif [[ -n "${POSTGRES_PASSWORD:-}" ]]; then
    kubectl create secret generic odoo-db-secret -n "${NS}" \
        --from-literal=POSTGRES_USER="${POSTGRES_USER:-odoo}" \
        --from-literal=POSTGRES_PASSWORD="${POSTGRES_PASSWORD}" \
        --from-literal=POSTGRES_DB=postgres
else
    echo "WARNING: POSTGRES_PASSWORD not set; using the placeholder in k8s/secret.yaml."
    kubectl apply -f k8s/secret.yaml
fi

log "Odoo ConfigMap"
if [[ -n "${ODOO_ADMIN_PASSWD:-}" ]]; then
    # Escape characters that are special in a sed replacement.
    escaped="$(printf '%s' "${ODOO_ADMIN_PASSWD}" | sed -e 's/[\/&|]/\\&/g')"
    sed -e "s|admin_passwd = .*|admin_passwd = ${escaped}|" k8s/odoo-config.yaml | kubectl apply -f -
else
    echo "WARNING: ODOO_ADMIN_PASSWD not set; using the placeholder in k8s/odoo-config.yaml."
    kubectl apply -f k8s/odoo-config.yaml
fi

log "PostgreSQL client authentication (pg_hba.conf)"
kubectl apply -f k8s/postgres-config.yaml

log "Persistent volumes"
kubectl apply -f k8s/postgres-pv.yaml
kubectl apply -f k8s/odoo-pv.yaml

log "PostgreSQL"
kubectl apply -f k8s/postgres.yaml
kubectl rollout status deployment/postgres -n "${NS}" --timeout=300s

if [[ "${DEPLOY_REPLICA:-1}" == "1" ]]; then
    log "PostgreSQL read replica"
    if ! kubectl get secret postgres-replication-secret -n "${NS}" >/dev/null 2>&1; then
        kubectl create secret generic postgres-replication-secret -n "${NS}" \
            --from-literal=REPL_PASSWORD="$(openssl rand -hex 24)"
    fi
    kubectl apply -f k8s/postgres-replica-pv.yaml
    kubectl apply -f k8s/postgres-replica.yaml
    # The first start copies the whole primary; allow time for that.
    kubectl rollout status deployment/postgres-replica -n "${NS}" --timeout=1800s
fi

if [[ "${DEPLOY_METABASE:-1}" == "1" ]]; then
    log "Metabase Secret"
    if kubectl get secret metabase-secret -n "${NS}" >/dev/null 2>&1; then
        echo "Secret metabase-secret already exists; leaving it unchanged."
    else
        kubectl create secret generic metabase-secret -n "${NS}" \
            --from-literal=MB_DB_PASS="${METABASE_DB_PASSWORD:-$(openssl rand -hex 24)}" \
            --from-literal=MB_ENCRYPTION_SECRET_KEY="$(openssl rand -base64 32)"
    fi
fi

log "Odoo"
kubectl apply -f k8s/odoo.yaml
kubectl apply -f k8s/odoo-service.yaml
kubectl rollout status deployment/odoo -n "${NS}" --timeout=600s

if [[ "${DEPLOY_METABASE:-1}" == "1" ]]; then
    log "Metabase (the first start runs migrations and can take several minutes)"
    kubectl apply -f k8s/metabase.yaml
    kubectl rollout status deployment/metabase -n "${NS}" --timeout=900s
fi

if [[ "${DEPLOY_MONITORING:-1}" == "1" ]]; then
    MON="monitoring"
    log "Monitoring: namespace and secrets"
    kubectl apply -f k8s/monitoring/namespace.yaml
    if ! kubectl get secret monitoring-secret -n "${NS}" >/dev/null 2>&1; then
        kubectl create secret generic monitoring-secret -n "${NS}" \
            --from-literal=PG_MONITOR_PASSWORD="$(openssl rand -hex 24)"
    fi
    if ! kubectl get secret grafana-secret -n "${MON}" >/dev/null 2>&1; then
        kubectl create secret generic grafana-secret -n "${MON}" \
            --from-literal=GF_SECURITY_ADMIN_PASSWORD="$(openssl rand -hex 12)"
    fi

    log "Monitoring: PostgreSQL exporters"
    kubectl apply -f k8s/postgres-exporter.yaml

    log "Monitoring: Prometheus, node-exporter, kube-state-metrics, blackbox"
    kubectl apply -f k8s/monitoring/storage.yaml
    kubectl apply -f k8s/monitoring/prometheus-rbac.yaml
    kubectl apply -f k8s/monitoring/prometheus-config.yaml
    kubectl apply -f k8s/monitoring/node-exporter.yaml
    kubectl apply -f k8s/monitoring/kube-state-metrics.yaml
    kubectl apply -f k8s/monitoring/blackbox-exporter.yaml
    # The hash in the pod template restarts Prometheus only when its config changed.
    config_hash="$(sha256sum k8s/monitoring/prometheus-config.yaml | cut -c1-16)"
    sed "s/config-hash: \"initial\"/config-hash: \"${config_hash}\"/" k8s/monitoring/prometheus.yaml | kubectl apply -f -

    log "Monitoring: Grafana"
    kubectl create configmap grafana-dashboards -n "${MON}" \
        --from-file=k8s/monitoring/dashboards --dry-run=client -o yaml | kubectl apply -f -
    dashboards_hash="$(cat k8s/monitoring/dashboards/* k8s/monitoring/grafana.yaml | sha256sum | cut -c1-16)"
    sed "s/dashboards-hash: \"initial\"/dashboards-hash: \"${dashboards_hash}\"/" k8s/monitoring/grafana.yaml | kubectl apply -f -

    for d in prometheus kube-state-metrics blackbox-exporter grafana; do
        kubectl rollout status "deployment/${d}" -n "${MON}" --timeout=600s
    done
    kubectl rollout status daemonset/node-exporter -n "${MON}" --timeout=300s
    kubectl rollout status deployment/postgres-exporter -n "${NS}" --timeout=300s
    kubectl get pods -n "${MON}"
fi

kubectl get pods,svc,pvc -n "${NS}"
log "Odoo is available at http://<server-ip>:30080"
[[ "${DEPLOY_METABASE:-1}" == "1" ]] && log "Metabase is available at http://<server-ip>:30300"
if [[ "${DEPLOY_MONITORING:-1}" == "1" ]]; then
    log "Grafana is available at http://<server-ip>:30030 (user admin; password:"
    log "  kubectl -n monitoring get secret grafana-secret -o jsonpath='{.data.GF_SECURITY_ADMIN_PASSWORD}' | base64 -d)"
fi
exit 0

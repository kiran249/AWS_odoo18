#!/usr/bin/env bash
# First-time creation (or re-apply) of the Odoo + PostgreSQL objects in k8s/.
#
# Usage:
#   POSTGRES_PASSWORD='...' ODOO_ADMIN_PASSWD='...' ./scripts/deploy-k8s.sh
# Without POSTGRES_PASSWORD / ODOO_ADMIN_PASSWD the placeholder values in
# k8s/secret.yaml and k8s/odoo-config.yaml are used (fine for a test box only).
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

log "Persistent volumes"
kubectl apply -f k8s/postgres-pv.yaml
kubectl apply -f k8s/odoo-pv.yaml

log "PostgreSQL"
kubectl apply -f k8s/postgres.yaml
kubectl rollout status deployment/postgres -n "${NS}" --timeout=300s

log "Odoo"
kubectl apply -f k8s/odoo.yaml
kubectl apply -f k8s/odoo-service.yaml
kubectl rollout status deployment/odoo -n "${NS}" --timeout=600s

kubectl get pods,svc,pvc -n "${NS}"
log "Odoo is available at http://<server-ip>:30080"

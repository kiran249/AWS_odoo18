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
# Keycloak (single sign-on for Odoo, Grafana and WSO2) is deployed too (set
# DEPLOY_KEYCLOAK=0 to skip), and WSO2 API Manager (set DEPLOY_WSO2=0 to skip;
# it needs about 2 GB of RAM). Their passwords and client secrets are random.
# PUBLIC_HOST is the address browsers use to reach this server (default: its
# first IP address); it goes into the SSO redirect URLs and WSO2's config.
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

DEPLOY_KEYCLOAK="${DEPLOY_KEYCLOAK:-1}"
DEPLOY_WSO2="${DEPLOY_WSO2:-1}"
DEPLOY_MONITORING="${DEPLOY_MONITORING:-1}"
PUBLIC_HOST="${PUBLIC_HOST:-$(hostname -I | awk '{print $1}')}"
if [[ -z "${PUBLIC_HOST}" ]]; then
    echo "Could not work out this server's address; set PUBLIC_HOST." >&2
    exit 1
fi
KEYCLOAK_URL="http://${PUBLIC_HOST}:30180"
# Server-to-server calls (Odoo, Grafana) go to the Service, not the NodePort.
KEYCLOAK_INTERNAL_URL="http://keycloak.${NS}.svc.cluster.local:8080"
KEYCLOAK_REALM="odoo"
ODOO_PUBLIC_URL="http://${PUBLIC_HOST}:30080"
GRAFANA_PUBLIC_URL="http://${PUBLIC_HOST}:30030"
WSO2_PUBLIC_URL="https://${PUBLIC_HOST}:30943"

# Print a Secret value (empty if it does not exist).
secret_value() {
    kubectl get secret "$2" -n "$1" -o "jsonpath={.data.$3}" 2>/dev/null | base64 -d
}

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

log "Public URLs (ConfigMap sso-config, read by Odoo, Keycloak and the module jobs)"
sso_args=(
    --from-literal=PUBLIC_HOST="${PUBLIC_HOST}"
    --from-literal=ODOO_PUBLIC_URL="${ODOO_PUBLIC_URL}"
    --from-literal=GRAFANA_PUBLIC_URL="${GRAFANA_PUBLIC_URL}"
    --from-literal=WSO2_PUBLIC_URL="${WSO2_PUBLIC_URL}"
)
if [[ "${DEPLOY_KEYCLOAK}" == "1" ]]; then
    # Only with Keycloak: these make tbip_keycloak_sso enable its login button.
    sso_args+=(
        --from-literal=KEYCLOAK_URL="${KEYCLOAK_URL}"
        --from-literal=KEYCLOAK_INTERNAL_URL="${KEYCLOAK_INTERNAL_URL}"
        --from-literal=KEYCLOAK_REALM="${KEYCLOAK_REALM}"
        --from-literal=KEYCLOAK_ODOO_CLIENT_ID=odoo
    )
fi
kubectl create configmap sso-config -n "${NS}" "${sso_args[@]}" \
    --dry-run=client -o yaml | kubectl apply -f -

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

if [[ "${DEPLOY_KEYCLOAK}" == "1" ]]; then
    log "Keycloak (the first start creates its tables and imports the realm)"
    if ! kubectl get secret keycloak-secret -n "${NS}" >/dev/null 2>&1; then
        kubectl create secret generic keycloak-secret -n "${NS}" \
            --from-literal=KC_DB_PASSWORD="$(openssl rand -hex 24)" \
            --from-literal=KC_BOOTSTRAP_ADMIN_PASSWORD="${KEYCLOAK_ADMIN_PASSWORD:-$(openssl rand -hex 12)}" \
            --from-literal=GRAFANA_CLIENT_SECRET="$(openssl rand -hex 24)" \
            --from-literal=WSO2_CLIENT_SECRET="$(openssl rand -hex 24)"
    fi
    kubectl apply -f k8s/keycloak-realm.yaml
    kubectl apply -f k8s/keycloak.yaml
    kubectl rollout status deployment/keycloak -n "${NS}" --timeout=900s
fi

if [[ "${DEPLOY_WSO2}" == "1" ]]; then
    log "WSO2 API Manager (the first start loads its schema; allow several minutes)"
    if ! kubectl get secret wso2-secret -n "${NS}" >/dev/null 2>&1; then
        kubectl create secret generic wso2-secret -n "${NS}" \
            --from-literal=WSO2_DB_PASSWORD="$(openssl rand -hex 24)" \
            --from-literal=WSO2_ADMIN_PASSWORD="${WSO2_ADMIN_PASSWORD:-$(openssl rand -hex 12)}"
    fi
    wso2_manifest="$(sed "s/__PUBLIC_HOST__/${PUBLIC_HOST}/g" k8s/wso2-apim.yaml)"
    wso2_hash="$(printf '%s' "${wso2_manifest}" | sha256sum | cut -c1-16)"
    printf '%s\n' "${wso2_manifest}" \
        | sed "s/config-hash: \"initial\"/config-hash: \"${wso2_hash}\"/" \
        | kubectl apply -f -
    kubectl rollout status deployment/wso2-apim -n "${NS}" --timeout=1800s
fi

if [[ "${DEPLOY_MONITORING}" == "1" ]]; then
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
    if [[ "${DEPLOY_KEYCLOAK}" == "1" ]]; then
        # Grafana's Keycloak login. The client secret is copied from keycloak-secret.
        kc_realm_url="${KEYCLOAK_URL}/realms/${KEYCLOAK_REALM}/protocol/openid-connect"
        kc_internal_url="${KEYCLOAK_INTERNAL_URL}/realms/${KEYCLOAK_REALM}/protocol/openid-connect"
        logout_return="$(printf '%s/login' "${GRAFANA_PUBLIC_URL}" | sed -e 's/:/%3A/g' -e 's|/|%2F|g')"
        kubectl create configmap grafana-sso -n "${MON}" \
            --from-literal=GF_SERVER_ROOT_URL="${GRAFANA_PUBLIC_URL}/" \
            --from-literal=GF_AUTH_GENERIC_OAUTH_ENABLED=true \
            --from-literal=GF_AUTH_GENERIC_OAUTH_NAME=Keycloak \
            --from-literal=GF_AUTH_GENERIC_OAUTH_ALLOW_SIGN_UP=true \
            --from-literal=GF_AUTH_GENERIC_OAUTH_CLIENT_ID=grafana \
            --from-literal=GF_AUTH_GENERIC_OAUTH_SCOPES="openid email profile" \
            --from-literal=GF_AUTH_GENERIC_OAUTH_USE_PKCE=true \
            --from-literal=GF_AUTH_GENERIC_OAUTH_AUTH_URL="${kc_realm_url}/auth" \
            --from-literal=GF_AUTH_GENERIC_OAUTH_TOKEN_URL="${kc_internal_url}/token" \
            --from-literal=GF_AUTH_GENERIC_OAUTH_API_URL="${kc_internal_url}/userinfo" \
            --from-literal=GF_AUTH_GENERIC_OAUTH_LOGIN_ATTRIBUTE_PATH=preferred_username \
            --from-literal=GF_AUTH_GENERIC_OAUTH_ROLE_ATTRIBUTE_PATH="contains(grafana_roles[*], 'admin') && 'Admin' || contains(grafana_roles[*], 'editor') && 'Editor' || 'Viewer'" \
            --from-literal=GF_AUTH_SIGNOUT_REDIRECT_URL="${kc_realm_url}/logout?client_id=grafana&post_logout_redirect_uri=${logout_return}" \
            --dry-run=client -o yaml | kubectl apply -f -
        kubectl create secret generic grafana-oauth-secret -n "${MON}" \
            --from-literal=GF_AUTH_GENERIC_OAUTH_CLIENT_SECRET="$(secret_value "${NS}" keycloak-secret GRAFANA_CLIENT_SECRET)" \
            --dry-run=client -o yaml | kubectl apply -f -
    else
        kubectl delete configmap grafana-sso -n "${MON}" --ignore-not-found
        kubectl delete secret grafana-oauth-secret -n "${MON}" --ignore-not-found
    fi
    kubectl create configmap grafana-dashboards -n "${MON}" \
        --from-file=k8s/monitoring/dashboards --dry-run=client -o yaml | kubectl apply -f -
    # Also restart Grafana when its Keycloak settings change.
    dashboards_hash="$( { cat k8s/monitoring/dashboards/* k8s/monitoring/grafana.yaml
        kubectl get configmap grafana-sso -n "${MON}" -o jsonpath='{.data}' 2>/dev/null || true
        secret_value "${MON}" grafana-oauth-secret GF_AUTH_GENERIC_OAUTH_CLIENT_SECRET || true
    } | sha256sum | cut -c1-16)"
    sed "s/dashboards-hash: \"initial\"/dashboards-hash: \"${dashboards_hash}\"/" k8s/monitoring/grafana.yaml | kubectl apply -f -

    for d in prometheus kube-state-metrics blackbox-exporter grafana; do
        kubectl rollout status "deployment/${d}" -n "${MON}" --timeout=600s
    done
    kubectl rollout status daemonset/node-exporter -n "${MON}" --timeout=300s
    kubectl rollout status deployment/postgres-exporter -n "${NS}" --timeout=300s
    kubectl get pods -n "${MON}"
fi

kubectl get pods,svc,pvc -n "${NS}"
log "Odoo is available at ${ODOO_PUBLIC_URL}"
[[ "${DEPLOY_METABASE:-1}" == "1" ]] && log "Metabase is available at http://${PUBLIC_HOST}:30300"
if [[ "${DEPLOY_MONITORING}" == "1" ]]; then
    log "Grafana is available at ${GRAFANA_PUBLIC_URL} (user admin; password:"
    log "  kubectl -n monitoring get secret grafana-secret -o jsonpath='{.data.GF_SECURITY_ADMIN_PASSWORD}' | base64 -d)"
fi
if [[ "${DEPLOY_KEYCLOAK}" == "1" ]]; then
    log "Keycloak is available at ${KEYCLOAK_URL}/admin (user admin; password:"
    log "  kubectl -n ${NS} get secret keycloak-secret -o jsonpath='{.data.KC_BOOTSTRAP_ADMIN_PASSWORD}' | base64 -d)"
    log "Install the Odoo module tbip_keycloak_sso to get the Keycloak login button in Odoo."
fi
if [[ "${DEPLOY_WSO2}" == "1" ]]; then
    log "WSO2 API Manager is available at ${WSO2_PUBLIC_URL}/publisher and /devportal (user admin; password:"
    log "  kubectl -n ${NS} get secret wso2-secret -o jsonpath='{.data.WSO2_ADMIN_PASSWORD}' | base64 -d)"
fi
exit 0

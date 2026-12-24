#!/usr/bin/env bash
# Install or update everything that runs on the Kubernetes cluster:
# Longhorn storage, NGINX ingress, and all applications in k8s/.
#
#   ./scripts/deploy.sh            deploy (safe to repeat: keeps passwords,
#                                  data and the Odoo release Jenkins deployed)
#   ./scripts/deploy.sh --render   only print the manifests, change nothing
#
# Runs on UAT-JENKINS-01 (kubectl and Helm are there) with KUBECONFIG set.
# Settings come from uat.env. The first run also needs Harbor's robot account:
#   HARBOR_USERNAME='robot$odoo+jenkins' HARBOR_PASSWORD=... ./scripts/deploy.sh
set -Eeuo pipefail
cd "$(dirname "$0")/.."

log() { printf '\n==> %s\n' "$*"; }
die() { printf 'ERROR: %s\n' "$*" >&2; exit 1; }

env_file="${UAT_ENV:-uat.env}"
[[ -r "${env_file}" ]] || die "${env_file} not found: cp uat.env.example uat.env and fill it in."
# shellcheck source=uat.env.example
source "${env_file}"
HOST_SUFFIX="${HOST_SUFFIX:-}"
# Another variant of the environment, e.g. aws-test: a folder with render.sed,
# longhorn-values.yaml and a kustomize overlay on k8s/. Empty = UAT.
OVERLAY="${OVERLAY:-}"
harbor_host="harbor${HOST_SUFFIX}.${DOMAIN}"
odoo_url="https://odoo${HOST_SUFFIX}.${DOMAIN}"
if [[ -n "${OVERLAY}" ]]; then
    harbor_host="${HARBOR_IP}"
    odoo_url="https://${LB_PUBLIC_IP}"
fi

work="$(mktemp -d)"
trap 'rm -rf "${work}"' EXIT

# Copy k8s/ and replace every __NAME__ by the value of NAME.
manifests="${work}/k8s"
render() {   # render <Odoo image>
    local name script="" CONFIG_HASH
    export ODOO_IMAGE="$1"
    # shellcheck disable=SC2034  # read below as ${!name}
    CONFIG_HASH="$(printf '%s' "${HOST_SUFFIX}.${DOMAIN}" | sha256sum | cut -c1-16)"
    for name in DOMAIN ODOO_IMAGE CONFIG_HASH BACKUP_SCHEDULE BACKUP_KEEP_DAYS \
                LB_IP VPN_IP RANCHER_IP JENKINS_IP HARBOR_IP BACKUP_IP; do
        [[ -n "${!name:-}" ]] || die "${name} is empty in ${env_file}."
        script+="s|__${name}__|${!name}|g;"
    done
    script+="s|__HOST_SUFFIX__|${HOST_SUFFIX}|g;"   # may be empty
    cp -R k8s "${work}/k8s"
    if [[ -n "${OVERLAY}" ]]; then
        cp -R "${OVERLAY}/k8s" "${work}/overlay"
        sed "s|__LB_PUBLIC_IP__|${LB_PUBLIC_IP}|g" "${OVERLAY}/render.sed" > "${work}/render.sed"
        find "${work}/k8s" -type f ! -path '*/jobs/*' -exec sed -i -f "${work}/render.sed" {} +
        script+="s|__LB_PUBLIC_IP__|${LB_PUBLIC_IP}|g;"
        find "${work}/overlay" -type f -exec sed -i "${script}" {} +
        manifests="${work}/overlay"
    fi
    find "${work}/k8s" -type f ! -path '*/jobs/*' -exec sed -i "${script}" {} +
    if grep -rnE '__[A-Z0-9_]+__' "${work}/k8s" --exclude-dir=jobs --exclude=kustomization.yaml; then
        die "The placeholders above have no value."
    fi
}

if [[ "${1:-}" == "--render" ]]; then
    render "${ODOO_IMAGE:-odoo:18.0}"
    kubectl kustomize "${manifests}"
    exit 0
fi
[[ $# -eq 0 ]] || die "Unknown option $1"

for tool in kubectl helm openssl; do
    command -v "${tool}" >/dev/null || die "${tool} is not installed."
done
kubectl version >/dev/null || die "kubectl cannot reach the cluster; is KUBECONFIG set?"

# Keep the release Jenkins deployed. Before the first pipeline run there is
# none, and Odoo starts from the plain image without the custom modules.
current="$(kubectl get deployment odoo -n odoo18 --ignore-not-found \
    -o 'jsonpath={.spec.template.spec.containers[?(@.name=="odoo")].image}')"
render "${current:-odoo:18.0}"
log "Odoo image: ${current:-odoo:18.0}"

log "Longhorn ${LONGHORN_VERSION} (shared storage)"
helm upgrade --install longhorn longhorn --repo https://charts.longhorn.io \
    --version "${LONGHORN_VERSION}" --namespace longhorn-system --create-namespace \
    --values "${work}/k8s/helm/longhorn-values.yaml" ${OVERLAY:+--values "${OVERLAY}/longhorn-values.yaml"} --wait --timeout 15m

# Without a domain there are no host names to sort by: the load balancer then
# sends each port straight to its application.
if [[ -z "${OVERLAY}" ]]; then
log "NGINX Ingress Controller (chart ${NGINX_INGRESS_CHART_VERSION})"
helm upgrade --install nginx-ingress oci://ghcr.io/nginx/charts/nginx-ingress \
    --version "${NGINX_INGRESS_CHART_VERSION}" --namespace nginx-ingress --create-namespace \
    --values "${work}/k8s/helm/nginx-ingress-values.yaml" --skip-crds --wait --timeout 10m
fi

log "Namespaces and Secrets"
kubectl apply -f k8s/namespaces.yaml
random() { openssl rand -hex 24; }
# Create a Secret once; an existing one is never changed, because the
# databases already use its password.
secret() {   # secret <namespace> <name> KEY=VALUE...
    local ns="$1" name="$2" item args=()
    shift 2
    if kubectl get secret "${name}" -n "${ns}" >/dev/null 2>&1; then
        echo "secret/${name} exists; unchanged"
        return
    fi
    for item in "$@"; do args+=("--from-literal=${item}"); done
    kubectl create secret generic "${name}" -n "${ns}" "${args[@]}"
}
secret odoo18 odoo-db-secret POSTGRES_USER=odoo POSTGRES_PASSWORD="$(random)" POSTGRES_DB=postgres
secret odoo18 odoo-admin-secret ODOO_ADMIN_PASSWD="$(random)"
secret odoo18 postgres-replication-secret REPL_PASSWORD="$(random)"
secret odoo18 metabase-secret MB_DB_PASS="$(random)" MB_ENCRYPTION_SECRET_KEY="$(random)"
secret odoo18 keycloak-secret KC_DB_PASSWORD="$(random)" KC_BOOTSTRAP_ADMIN_PASSWORD="$(random)" \
    GRAFANA_CLIENT_SECRET="$(random)" WSO2_CLIENT_SECRET="$(random)"
secret odoo18 wso2-secret WSO2_DB_PASSWORD="$(random)" WSO2_ADMIN_PASSWORD="$(random)"
secret odoo18 monitoring-secret PG_MONITOR_PASSWORD="$(random)"
secret monitoring grafana-secret GF_SECURITY_ADMIN_PASSWORD="$(random)"
# The same client secret as in Keycloak.
secret monitoring grafana-oauth-secret GF_AUTH_GENERIC_OAUTH_CLIENT_SECRET="$(
    kubectl get secret keycloak-secret -n odoo18 -o 'jsonpath={.data.GRAFANA_CLIENT_SECRET}' | base64 -d)"

if [[ -n "${HARBOR_USERNAME:-}" && -n "${HARBOR_PASSWORD:-}" ]]; then
    kubectl create secret docker-registry harbor-pull -n odoo18 \
        --docker-server="${harbor_host}" --docker-username="${HARBOR_USERNAME}" \
        --docker-password="${HARBOR_PASSWORD}" --dry-run=client -o yaml | kubectl apply -f -
elif ! kubectl get secret harbor-pull -n odoo18 >/dev/null 2>&1; then
    echo "WARNING: no Secret harbor-pull: the workers cannot pull images from Harbor."
    echo "  Run again with HARBOR_USERNAME and HARBOR_PASSWORD before the first pipeline run."
fi

log "Applications"
kubectl apply -k "${manifests}"

log "Waiting until everything runs (the first time: 10 to 20 minutes)"
for item in odoo18/postgres odoo18/postgres-replica odoo18/odoo odoo18/keycloak \
            odoo18/metabase odoo18/wso2-apim odoo18/postgres-exporter odoo18/postgres-exporter-replica \
            monitoring/prometheus monitoring/kube-state-metrics monitoring/blackbox-exporter monitoring/grafana; do
    kubectl rollout status "deployment/${item#*/}" -n "${item%/*}" --timeout=1800s
done
kubectl rollout status daemonset/node-exporter -n monitoring --timeout=300s

kubectl get pods -A -o wide
log "Done. Odoo: ${odoo_url}"

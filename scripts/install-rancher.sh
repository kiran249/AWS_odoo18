#!/usr/bin/env bash
# Install (or upgrade) Rancher, a web GUI for the k3s cluster, behind the
# NGINX Ingress Controller (install that first: scripts/install-nginx-ingress.sh).
#
#   - Installs Helm if it is missing.
#   - Rancher is served on https://rancher.DOMAIN (RANCHER_HOST overrides the
#     name; HOST_SUFFIX=-uat gives rancher-uat.DOMAIN, as in deploy-k8s.sh).
#     Without DOMAIN it uses https://rancher.<PUBLIC_HOST>.sslip.io, a public
#     wildcard DNS name that points at PUBLIC_HOST (default: the server's
#     first IP address), so no DNS record is needed.
#     Run the script again with DOMAIN later to move Rancher to that name.
#   - Like the other services, Rancher is also reachable on a NodePort:
#     https://<PUBLIC_HOST>:30443 (RANCHER_NODEPORT; Rancher's own
#     self-signed certificate). Without DOMAIN that is Rancher's server URL.
#   - Certificate (RANCHER_TLS):
#       auto       (default) the site certificate (Secret site-tls in namespace
#                  odoo18, created by deploy-k8s.sh with TLS_CERT) when it
#                  covers the Rancher host name, otherwise self-signed;
#       site       the site certificate, and fail if it does not fit;
#       self-signed  Rancher's own CA through cert-manager (browsers warn once).
#     The site certificate is copied into namespace cattle-system as
#     tls-rancher-ingress; run this script again after renewing it.
#   - cert-manager is installed only for a self-signed certificate.
#   - Rancher runs with one replica (single-node k3s) in namespace
#     cattle-system and manages this cluster as "local".
#
# Rancher needs about 1-2 GB of RAM and refuses Kubernetes versions newer
# than the ones it supports; pin versions with RANCHER_CHART_VERSION and
# CERT_MANAGER_CHART_VERSION (default: the latest stable charts).
#
# Usage:  sudo DOMAIN=<your-domain> ./scripts/install-rancher.sh
# Remove: helm uninstall rancher -n cattle-system   (see README, "Rancher")
set -Eeuo pipefail

cd "$(dirname "$0")/.."

RANCHER_REPO="https://releases.rancher.com/server-charts/stable"
RANCHER_CHART_VERSION="${RANCHER_CHART_VERSION:-}"
CERT_MANAGER_CHART="oci://quay.io/jetstack/charts/cert-manager"
CERT_MANAGER_CHART_VERSION="${CERT_MANAGER_CHART_VERSION:-}"
HELM_VERSION="${HELM_VERSION:-v3.22.2}"
RANCHER_NS="cattle-system"
RANCHER_TLS="${RANCHER_TLS:-auto}"
APP_NS="odoo18"
TLS_SECRET="${TLS_SECRET:-site-tls}"
RANCHER_TLS_SECRET="tls-rancher-ingress"
RANCHER_NODEPORT="${RANCHER_NODEPORT:-30443}"

log() { printf '\n==> %s\n' "$*"; }
die() { printf 'ERROR: %s\n' "$*" >&2; exit 1; }

[[ ${EUID} -eq 0 ]] || die "Run as root (sudo)."
case "${RANCHER_TLS}" in
    auto|site|self-signed) ;;
    *) die "RANCHER_TLS must be auto, site or self-signed (got ${RANCHER_TLS})." ;;
esac

if [[ -z "${KUBECONFIG:-}" && -r /etc/rancher/k3s/k3s.yaml ]]; then
    export KUBECONFIG=/etc/rancher/k3s/k3s.yaml
fi
kubectl cluster-info >/dev/null || die "kubectl cannot reach the cluster."
kubectl get ingressclass nginx >/dev/null 2>&1 \
    || die "There is no IngressClass 'nginx'; run scripts/install-nginx-ingress.sh first."

DOMAIN="${DOMAIN:-}"
PUBLIC_HOST="${PUBLIC_HOST:-$(hostname -I | awk '{print $1}')}"
[[ -n "${PUBLIC_HOST}" ]] || die "Could not work out this server's address; set PUBLIC_HOST."
NODEPORT_URL="https://${PUBLIC_HOST}:${RANCHER_NODEPORT}"
if [[ -n "${DOMAIN}" ]]; then
    RANCHER_HOST="${RANCHER_HOST:-rancher${HOST_SUFFIX:-}.${DOMAIN}}"
    RANCHER_URL="https://${RANCHER_HOST}"
else
    RANCHER_HOST="${RANCHER_HOST:-rancher.${PUBLIC_HOST}.sslip.io}"
    RANCHER_URL="${NODEPORT_URL}"
fi

if ! command -v helm >/dev/null 2>&1; then
    log "Installing Helm ${HELM_VERSION}"
    arch="$(dpkg --print-architecture 2>/dev/null || uname -m)"
    case "${arch}" in
        amd64|x86_64) arch=amd64 ;;
        arm64|aarch64) arch=arm64 ;;
        *) die "Unsupported architecture ${arch}; install Helm by hand." ;;
    esac
    tmp="$(mktemp -d)"
    trap 'rm -rf "${tmp}"' EXIT
    tarball="helm-${HELM_VERSION}-linux-${arch}.tar.gz"
    curl -fsSL -o "${tmp}/${tarball}" "https://get.helm.sh/${tarball}"
    curl -fsSL -o "${tmp}/${tarball}.sha256sum" "https://get.helm.sh/${tarball}.sha256sum"
    (cd "${tmp}" && sha256sum -c "${tarball}.sha256sum")
    tar -xzf "${tmp}/${tarball}" -C "${tmp}"
    install -m 0755 "${tmp}/linux-${arch}/helm" /usr/local/bin/helm
fi

# Decide where the certificate comes from.
site_cert_fits() {
    kubectl get secret "${TLS_SECRET}" -n "${APP_NS}" -o 'jsonpath={.data.tls\.crt}' 2>/dev/null \
        | base64 -d 2>/dev/null \
        | openssl x509 -noout -checkhost "${RANCHER_HOST}" 2>/dev/null | grep -q 'does match'
}
if [[ "${RANCHER_TLS}" == "self-signed" ]]; then
    TLS_SOURCE=rancher
elif site_cert_fits; then
    TLS_SOURCE=secret
elif [[ "${RANCHER_TLS}" == "site" ]]; then
    die "Secret ${TLS_SECRET} in namespace ${APP_NS} is missing or does not cover ${RANCHER_HOST}
  (run deploy-k8s.sh with TLS_CERT first, or use RANCHER_TLS=self-signed)."
else
    TLS_SOURCE=rancher
fi

log "Namespace ${RANCHER_NS}"
kubectl create namespace "${RANCHER_NS}" --dry-run=client -o yaml | kubectl apply -f -

if [[ "${TLS_SOURCE}" == "secret" ]]; then
    log "Certificate: copying Secret ${TLS_SECRET} to ${RANCHER_NS}/${RANCHER_TLS_SECRET}"
    kubectl get secret "${TLS_SECRET}" -n "${APP_NS}" -o json \
        | jq --arg ns "${RANCHER_NS}" --arg name "${RANCHER_TLS_SECRET}" \
            '{apiVersion, kind, type, data, metadata: {name: $name, namespace: $ns}}' \
        | kubectl apply -f -
else
    log "Certificate: self-signed by Rancher's CA (installing cert-manager)"
    cm_version_args=()
    [[ -n "${CERT_MANAGER_CHART_VERSION}" ]] && cm_version_args=(--version "${CERT_MANAGER_CHART_VERSION}")
    helm upgrade --install cert-manager "${CERT_MANAGER_CHART}" "${cm_version_args[@]}" \
        --namespace cert-manager --create-namespace \
        --set crds.enabled=true \
        --wait --timeout 10m
fi

log "Rancher (${RANCHER_HOST}; the first start can take several minutes)"
helm repo add rancher-stable "${RANCHER_REPO}" --force-update >/dev/null
helm repo update rancher-stable >/dev/null
rancher_args=(
    --namespace "${RANCHER_NS}"
    --set hostname="${RANCHER_HOST}"
    --set replicas=1
    --set ingress.ingressClassName=nginx
    --set ingress.tls.source="${TLS_SOURCE}"
    # The NGINX team's controller reads nginx.org/* annotations: the Rancher
    # UI and kubectl shell use long-lived WebSocket connections.
    --set-string 'ingress.extraAnnotations.nginx\.org/websocket-services=rancher'
    --set-string 'ingress.extraAnnotations.nginx\.org/proxy-read-timeout=1800s'
    --set-string 'ingress.extraAnnotations.nginx\.org/proxy-send-timeout=1800s'
    --set-string 'ingress.extraAnnotations.nginx\.org/client-max-body-size=200m'
)
# A certificate from a public CA: agents trust the system CA store.
[[ "${TLS_SOURCE}" == "secret" ]] && rancher_args+=(--set agentTLSMode=system-store)
[[ -n "${RANCHER_CHART_VERSION}" ]] && rancher_args+=(--version "${RANCHER_CHART_VERSION}")
# Only the first install takes a bootstrap password; Rancher asks for a new one at first login.
if ! helm status rancher -n "${RANCHER_NS}" >/dev/null 2>&1; then
    rancher_args+=(--set-string bootstrapPassword="${RANCHER_BOOTSTRAP_PASSWORD:-$(openssl rand -hex 12)}")
fi
# Switching an existing Rancher between its own CA and the site certificate:
# Rancher stores its CA in the setting cacerts, which the webhook makes read
# only, so the new pod would crash with "failed to setup TLS listener ...
# setting is read only". Stop Rancher and delete that setting first; Rancher
# recreates it for the new certificate when it starts.
if helm status rancher -n "${RANCHER_NS}" >/dev/null 2>&1; then
    old_source="$(helm get values rancher -n "${RANCHER_NS}" -o json | jq -r '.ingress.tls.source // "rancher"')"
    if [[ "${old_source}" != "${TLS_SOURCE}" ]]; then
        log "Certificate source changes (${old_source} -> ${TLS_SOURCE}): resetting Rancher's cacerts setting"
        kubectl -n "${RANCHER_NS}" scale deploy/rancher --replicas=0
        kubectl -n "${RANCHER_NS}" wait --for=delete pod -l app=rancher --timeout=300s || true
        kubectl delete settings.management.cattle.io cacerts --ignore-not-found
    fi
fi
if ! helm upgrade --install rancher rancher-stable/rancher "${rancher_args[@]}" \
        --wait --timeout 15m; then
    k8s_version="$(kubectl version -o json 2>/dev/null | jq -r '.serverVersion.gitVersion' || true)"
    die "Rancher did not install. If Helm says the chart needs another kubeVersion, this
  Rancher release does not support Kubernetes ${k8s_version:-of this cluster}; pick a Rancher
  release that does (RANCHER_CHART_VERSION=...) from the Rancher support matrix.
  Pod status: kubectl -n ${RANCHER_NS} get pods"
fi
kubectl -n "${RANCHER_NS}" rollout status deploy/rancher --timeout=900s

# NodePort, like the other services: Rancher's HTTPS port (444 in the pod,
# Rancher's own self-signed certificate), for access by IP address.
log "NodePort ${RANCHER_NODEPORT} (${NODEPORT_URL})"
kubectl apply -f - <<YAML
apiVersion: v1
kind: Service
metadata:
  name: rancher-nodeport
  namespace: ${RANCHER_NS}
spec:
  type: NodePort
  selector:
    app: rancher
  ports:
    - name: https
      port: 443
      targetPort: 444
      nodePort: ${RANCHER_NODEPORT}
YAML
if command -v ufw >/dev/null 2>&1 && ufw status | grep -q 'Status: active'; then
    ufw allow "${RANCHER_NODEPORT}/tcp"
fi

# Rancher keeps the URL from its first login (setting server-url); point it at
# the current address when that changes, e.g. from the IP to DOMAIN.
server_url="$(kubectl get settings.management.cattle.io server-url -o 'jsonpath={.value}' 2>/dev/null || true)"
if [[ -n "${server_url}" && "${server_url}" != "${RANCHER_URL}" ]]; then
    log "Changing Rancher's server URL from ${server_url} to ${RANCHER_URL}"
    kubectl patch settings.management.cattle.io server-url --type=merge \
        -p "{\"value\":\"${RANCHER_URL}\"}"
fi

kubectl -n "${RANCHER_NS}" get pods,svc,ingress

log "Done"
cat <<MSG

Rancher: ${RANCHER_URL}
  Also: ${NODEPORT_URL} and https://${RANCHER_HOST}
  (with a self-signed certificate the browser warns; accept it once)
$( [[ -n "${DOMAIN}" ]] && echo "  Needs a DNS A record ${RANCHER_HOST} -> this server's public IP." )
First login: user admin, bootstrap password:
  kubectl -n ${RANCHER_NS} get secret bootstrap-secret -o go-template='{{.data.bootstrapPassword|base64decode}}{{"\\n"}}'
Rancher then asks for a new admin password and its server URL: use ${RANCHER_URL}.
The cluster appears as "local".
MSG

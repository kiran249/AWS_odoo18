#!/usr/bin/env bash
# Install (or upgrade) the NGINX Ingress Controller on the k3s server, so that
# Odoo, Metabase, Grafana and Keycloak can be reached by name on port 80,
# e.g. http://odoo.example.com, once DNS records point at this server.
#
#   - Disables k3s's built-in Traefik, which would otherwise hold ports 80/443.
#   - Installs Helm if it is missing.
#   - Installs the chart oci://ghcr.io/nginx/charts/nginx-ingress (the NGINX
#     team's controller, nginx/kubernetes-ingress) into namespace nginx-ingress
#     with k8s/ingress/nginx-ingress-values.yaml.
#   - Opens ports 80 and 443 in ufw if it is active.
#
# The Ingress objects themselves are created by scripts/deploy-k8s.sh when
# DOMAIN is set.
#
# Usage:  sudo ./scripts/install-nginx-ingress.sh
set -Eeuo pipefail

cd "$(dirname "$0")/.."

CHART="oci://ghcr.io/nginx/charts/nginx-ingress"
CHART_VERSION="${NGINX_INGRESS_CHART_VERSION:-2.9.1}"   # controller 5.8.1
HELM_VERSION="${HELM_VERSION:-v3.22.2}"
INGRESS_NS="nginx-ingress"
RELEASE="nginx-ingress"
K3S_CONFIG_DIR="/etc/rancher/k3s/config.yaml.d"

log() { printf '\n==> %s\n' "$*"; }
die() { printf 'ERROR: %s\n' "$*" >&2; exit 1; }

[[ ${EUID} -eq 0 ]] || die "Run as root (sudo)."

if [[ -z "${KUBECONFIG:-}" && -r /etc/rancher/k3s/k3s.yaml ]]; then
    export KUBECONFIG=/etc/rancher/k3s/k3s.yaml
fi
kubectl cluster-info >/dev/null || die "kubectl cannot reach the cluster."

if command -v k3s >/dev/null 2>&1; then
    log "Disabling k3s's built-in Traefik (it would hold ports 80 and 443)"
    install -d -m 0755 "${K3S_CONFIG_DIR}"
    conf="${K3S_CONFIG_DIR}/10-disable-traefik.yaml"
    # Skip when k3s was installed with --disable traefik (scripts/setup-ubuntu-server.sh).
    if ! grep -qs traefik "${conf}" && ! systemctl cat k3s 2>/dev/null | grep -q -- 'disable.*traefik'; then
        printf 'disable:\n  - traefik\n' > "${conf}"
        systemctl restart k3s
        for _ in $(seq 1 60); do
            kubectl get nodes >/dev/null 2>&1 && break
            sleep 5
        done
        kubectl wait --for=condition=Ready node --all --timeout=300s
    fi
    # k3s stops managing Traefik once disabled; remove what it had installed.
    kubectl -n kube-system delete helmchart traefik traefik-crd --ignore-not-found --wait=true
    for _ in $(seq 1 30); do
        kubectl -n kube-system get svc traefik >/dev/null 2>&1 || break
        sleep 5
    done
    kubectl -n kube-system delete svc traefik --ignore-not-found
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

log "NGINX Ingress Controller (chart ${CHART_VERSION})"
helm upgrade --install "${RELEASE}" "${CHART}" \
    --version "${CHART_VERSION}" \
    --namespace "${INGRESS_NS}" --create-namespace \
    --values k8s/ingress/nginx-ingress-values.yaml \
    --skip-crds \
    --wait --timeout 10m

kubectl -n "${INGRESS_NS}" get pods,svc

if command -v ufw >/dev/null 2>&1 && ufw status | grep -q 'Status: active'; then
    log "Opening firewall ports 80 and 443"
    ufw allow 80/tcp
    ufw allow 443/tcp
fi

log "Done"
cat <<MSG

The controller answers on port 80 of this server. Next:
  1. In DreamHost (Websites -> Manage Websites -> DNS, or Domains -> DNS),
     add A records pointing at this server's public IP, e.g.
       odoo.<your-domain>, metabase.<your-domain>, grafana.<your-domain>,
       auth.<your-domain> (Keycloak), apim.<your-domain> and gateway.<your-domain> (WSO2).
  2. Create the Ingress rules and switch the apps to those names:
       sudo DOMAIN=<your-domain> ./scripts/deploy-k8s.sh
     With your own certificate (HTTPS, HTTP redirects to it):
       sudo DOMAIN=<your-domain> TLS_CERT=<cert.pem> TLS_KEY=<key.pem> [TLS_CHAIN=<ca-bundle.pem>] ./scripts/deploy-k8s.sh
MSG

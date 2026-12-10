#!/usr/bin/env bash
# Prepare a fresh Ubuntu 22.04 / 24.04 server to run this project:
#   Docker Engine, single-node Kubernetes (k3s, includes kubectl),
#   Jenkins LTS (Java 21), the NGINX Ingress Controller (ports 80/443, for
#   serving the apps by domain name), and the hostPath folders the k8s volumes use.
#
# Usage:  sudo ./scripts/setup-ubuntu-server.sh
# Skip a part with e.g.  sudo INSTALL_JENKINS=0 ./scripts/setup-ubuntu-server.sh
set -Eeuo pipefail

INSTALL_DOCKER="${INSTALL_DOCKER:-1}"
INSTALL_K3S="${INSTALL_K3S:-1}"
INSTALL_JENKINS="${INSTALL_JENKINS:-1}"
INSTALL_INGRESS="${INSTALL_INGRESS:-1}"
DATA_ROOT="${DATA_ROOT:-/var/lib/odoo18}"
KUBECONFIG_EXPORT="${KUBECONFIG_EXPORT:-/root/kubeconfig-odoo.yaml}"

log() { printf '\n==> %s\n' "$*"; }
die() { printf 'ERROR: %s\n' "$*" >&2; exit 1; }

[[ ${EUID} -eq 0 ]] || die "Run as root (sudo)."
. /etc/os-release
[[ "${ID}" == "ubuntu" ]] || die "This script supports Ubuntu only (found ${ID})."

export DEBIAN_FRONTEND=noninteractive

log "Installing base packages"
apt-get update -y
apt-get install -y ca-certificates curl gnupg git python3 jq openssl
install -m 0755 -d /etc/apt/keyrings

if [[ "${INSTALL_DOCKER}" == "1" ]]; then
    log "Installing Docker Engine"
    curl -fsSL https://download.docker.com/linux/ubuntu/gpg -o /etc/apt/keyrings/docker.asc
    chmod a+r /etc/apt/keyrings/docker.asc
    echo "deb [arch=$(dpkg --print-architecture) signed-by=/etc/apt/keyrings/docker.asc] https://download.docker.com/linux/ubuntu ${VERSION_CODENAME} stable" \
        > /etc/apt/sources.list.d/docker.list
    apt-get update -y
    apt-get install -y docker-ce docker-ce-cli containerd.io docker-buildx-plugin
    systemctl enable --now docker
fi

if [[ "${INSTALL_K3S}" == "1" ]]; then
    log "Installing k3s (single-node Kubernetes)"
    if ! command -v k3s >/dev/null 2>&1; then
        k3s_exec="--write-kubeconfig-mode 600"
        # Traefik (k3s's default ingress) would hold ports 80/443, which the
        # NGINX Ingress Controller needs.
        [[ "${INSTALL_INGRESS}" == "1" ]] && k3s_exec+=" --disable traefik"
        curl -sfL https://get.k3s.io | INSTALL_K3S_EXEC="${k3s_exec}" sh -
    fi
    systemctl enable --now k3s
    # k3s installs kubectl as /usr/local/bin/kubectl.
    for _ in $(seq 1 60); do
        kubectl get nodes >/dev/null 2>&1 && break
        sleep 5
    done
    kubectl wait --for=condition=Ready node --all --timeout=300s
    install -m 600 /etc/rancher/k3s/k3s.yaml "${KUBECONFIG_EXPORT}"
fi

if [[ "${INSTALL_INGRESS}" == "1" ]]; then
    log "Installing the NGINX Ingress Controller"
    "$(dirname "$0")/install-nginx-ingress.sh"
fi

if [[ "${INSTALL_JENKINS}" == "1" ]]; then
    log "Installing Jenkins LTS"
    apt-get install -y fontconfig openjdk-21-jre-headless
    curl -fsSL https://pkg.jenkins.io/debian-stable/jenkins.io-2023.key -o /etc/apt/keyrings/jenkins-keyring.asc
    echo "deb [signed-by=/etc/apt/keyrings/jenkins-keyring.asc] https://pkg.jenkins.io/debian-stable binary/" \
        > /etc/apt/sources.list.d/jenkins.list
    apt-get update -y
    apt-get install -y jenkins
    if getent group docker >/dev/null; then
        usermod -aG docker jenkins
    fi
    systemctl enable jenkins
    systemctl restart jenkins
fi

log "Creating hostPath folders under ${DATA_ROOT}"
install -d -m 0755 "${DATA_ROOT}"
install -d -m 0700 "${DATA_ROOT}/postgres"
install -d -m 0700 "${DATA_ROOT}/postgres-replica"
install -d -m 0755 "${DATA_ROOT}/prometheus" "${DATA_ROOT}/grafana"   # owners set by init containers
install -d -m 0755 "${DATA_ROOT}/filestore"   # ownership is set by the Odoo pod's init container

if command -v ufw >/dev/null 2>&1 && ufw status | grep -q 'Status: active'; then
    log "Opening firewall ports 80 and 443 (NGINX Ingress), 8080 (Jenkins), 30080 (Odoo), 30300 (Metabase), 30030 (Grafana),"
    log "  30180 (Keycloak), 30943 (WSO2 portals), 30243 and 30280 (WSO2 API gateway)"
    ufw allow 8080/tcp
    ufw allow 80/tcp
    ufw allow 443/tcp
    ufw allow 30080/tcp
    ufw allow 30300/tcp
    ufw allow 30030/tcp
    ufw allow 30180/tcp
    ufw allow 30943/tcp
    ufw allow 30243/tcp
    ufw allow 30280/tcp
fi

log "Done"
cat <<MSG

Next steps
  1. Create the Kubernetes objects (once):
       sudo POSTGRES_PASSWORD='<strong password>' ODOO_ADMIN_PASSWD='<master password>' ./scripts/deploy-k8s.sh
  2. Open Jenkins at http://<server-ip>:8080
     Initial admin password: $( [[ -f /var/lib/jenkins/secrets/initialAdminPassword ]] && echo "sudo cat /var/lib/jenkins/secrets/initialAdminPassword" || echo "(Jenkins not installed)")
     Install plugins: Pipeline, Git, Credentials Binding, Timestamper.
  3. Add Jenkins credentials:
       github-credentials         Username + GitHub token
       dockerhub-credentials-new  Docker Hub username + access token
       kubeconfig-odoo            Secret file: ${KUBECONFIG_EXPORT}
  4. Create a Pipeline job from SCM pointing at this repository (script path: Jenkinsfile).
  5. Odoo is served at http://<server-ip>:30080, Metabase at http://<server-ip>:30300,
     Grafana at http://<server-ip>:30030, Keycloak at http://<server-ip>:30180,
     WSO2 API Manager at https://<server-ip>:30943/publisher
  6. To use your own domain: add DNS A records (odoo., metabase., grafana., auth.,
     apim., gateway.<your-domain>) pointing at this server's public IP, then run
       sudo DOMAIN=<your-domain> ./scripts/deploy-k8s.sh
  7. Optional web GUI for Kubernetes (Rancher, on https://rancher.<your-domain>):
       sudo DOMAIN=<your-domain> ./scripts/install-rancher.sh
MSG

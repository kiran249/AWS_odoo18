#!/usr/bin/env bash
# UAT-JENKINS-01: Jenkins (port 8080, private network only) with Docker, kubectl
# and Helm. scripts/deploy.sh is also run from this server.
source "$(dirname "$0")/lib.sh"
require_server JENKINS_IP

base_packages git python3 fontconfig openjdk-21-jre-headless
docker_engine

log "kubectl"
k8s="${K3S_VERSION%%+*}"
curl -fsSL -o /tmp/kubectl "https://dl.k8s.io/release/${k8s}/bin/linux/amd64/kubectl"
echo "$(curl -fsSL "https://dl.k8s.io/release/${k8s}/bin/linux/amd64/kubectl.sha256")  /tmp/kubectl" | sha256sum -c -
install -m 0755 /tmp/kubectl /usr/local/bin/kubectl
rm -f /tmp/kubectl
helm_cli

log "Jenkins LTS"
install -d -m 0755 /etc/apt/keyrings
curl -fsSL "https://pkg.jenkins.io/debian-stable/jenkins.io-2026.key" -o /etc/apt/keyrings/jenkins-keyring.asc
echo "deb [signed-by=/etc/apt/keyrings/jenkins-keyring.asc] https://pkg.jenkins.io/debian-stable binary/" \
    > /etc/apt/sources.list.d/jenkins.list
apt-get update -y
apt-get install -y jenkins
usermod -aG docker jenkins
systemctl enable jenkins
systemctl restart jenkins
node_exporter "${JENKINS_IP}"
log "Done. http://jenkins${HOST_SUFFIX}.${DOMAIN}:8080"
echo "First login: sudo cat /var/lib/jenkins/secrets/initialAdminPassword"

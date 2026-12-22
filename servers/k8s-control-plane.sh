#!/usr/bin/env bash
# UAT-K8S-CP01, CP02 and CP03: K3s server with API server, scheduler,
# controller manager and etcd. No application pods run here.
#   on CP01:           sudo ./servers/k8s-control-plane.sh CP01
#   on CP02 and CP03:  sudo K3S_TOKEN=<token from CP01> ./servers/k8s-control-plane.sh CP02
source "$(dirname "$0")/lib.sh"
node="${1:-}"
case "${node}" in CP01|CP02|CP03) ;; *) die "Usage: $0 CP01|CP02|CP03" ;; esac
require_server "${node}_IP"
ip_var="${node}_IP"; node_ip="${!ip_var}"

if [[ "${node}" == "CP01" ]]; then
    token="${K3S_TOKEN:-$(cat /var/lib/rancher/k3s/server/token 2>/dev/null || openssl rand -hex 32)}"
    join="cluster-init: true"
else
    token="${K3S_TOKEN:?Set K3S_TOKEN to the token printed by CP01}"
    join="server: https://${CP01_IP}:6443"
fi

base_packages
log "K3s settings"
install -d -m 0755 /etc/rancher/k3s
(umask 077; cat > /etc/rancher/k3s/config.yaml <<YAML
${join}
token: "${token}"
node-name: uat-k8s-${node,,}
node-ip: ${node_ip}
advertise-address: ${node_ip}
flannel-iface: $(interface_of "${node_ip}")
tls-san:
  - ${LB_IP}
  - ${CP01_IP}
  - ${CP02_IP}
  - ${CP03_IP}
# Application pods run on the workers only.
node-taint:
  - node-role.kubernetes.io/control-plane:NoSchedule
# Replaced by the NGINX ingress, UAT-LB-01 and Longhorn.
disable:
  - traefik
  - servicelb
  - local-storage
kubelet-arg:
  - system-reserved=cpu=250m,memory=512Mi
YAML
)
k3s_install server
for _ in $(seq 1 60); do
    kubectl get node "uat-k8s-${node,,}" >/dev/null 2>&1 && break
    sleep 5
done
kubectl wait --for=condition=Ready "node/uat-k8s-${node,,}" --timeout=300s
kubectl get nodes -o wide

if [[ "${node}" == "CP01" ]]; then
    # For Jenkins and administrators: through the load balancer.
    (umask 077; sed "s|https://127.0.0.1:6443|https://${LB_IP}:6443|" /etc/rancher/k3s/k3s.yaml > /root/uat-kubeconfig.yaml)
    log "Done"
    echo "Token for CP02, CP03 and the workers (keep it secret):"
    echo "  $(cat /var/lib/rancher/k3s/server/token)"
    echo "Kubeconfig for Jenkins and administrators: /root/uat-kubeconfig.yaml"
fi

#!/usr/bin/env bash
# UAT-K8S-WK01, WK02 and WK03: K3s agent, plus the 250 GiB block storage volume
# for Longhorn.
#   sudo K3S_TOKEN=<token from CP01> ./servers/k8s-worker.sh WK01
source "$(dirname "$0")/lib.sh"
node="${1:-}"
case "${node}" in WK01|WK02|WK03) ;; *) die "Usage: $0 WK01|WK02|WK03" ;; esac
require_server "${node}_IP"
ip_var="${node}_IP"; node_ip="${!ip_var}"
: "${K3S_TOKEN:?Set K3S_TOKEN to the token printed by CP01}"

# open-iscsi: Longhorn volumes. nfs-common: shared filestore and backup server.
base_packages open-iscsi nfs-common
systemctl enable --now iscsid
# multipathd would claim Longhorn's devices.
systemctl disable --now multipathd.socket multipathd 2>/dev/null || true
mount_volume /var/lib/longhorn

log "K3s settings"
install -d -m 0755 /etc/rancher/k3s
(umask 077; cat > /etc/rancher/k3s/config.yaml <<YAML
server: https://${LB_IP}:6443
token: "${K3S_TOKEN}"
node-name: uat-k8s-${node,,}
node-ip: ${node_ip}
flannel-iface: $(interface_of "${node_ip}")
kubelet-arg:
  # Kept free for the operating system and Kubernetes itself.
  - system-reserved=cpu=500m,memory=1Gi
YAML
)
k3s_install agent
log "Done. Check on CP01: kubectl get nodes"

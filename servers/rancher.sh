#!/usr/bin/env bash
# UAT-RANCHER-01: Rancher, the cluster web console, https://rancher-uat.<domain>.
# Rancher needs a Kubernetes of its own: a single-node K3s on this server,
# separate from the UAT cluster it manages.
source "$(dirname "$0")/lib.sh"
require_server RANCHER_IP
require_certificate

base_packages
install -d -m 0755 /etc/rancher/k3s
cat > /etc/rancher/k3s/config.yaml <<YAML
node-name: uat-rancher-01
node-ip: ${RANCHER_IP}
YAML
k3s_install server
helm_cli
export KUBECONFIG=/etc/rancher/k3s/k3s.yaml
for _ in $(seq 1 60); do
    kubectl get node uat-rancher-01 >/dev/null 2>&1 && break
    sleep 5
done
kubectl wait --for=condition=Ready node/uat-rancher-01 --timeout=300s

log "Rancher ${RANCHER_VERSION} (the first start takes several minutes)"
kubectl create namespace cattle-system --dry-run=client -o yaml | kubectl apply -f -
kubectl -n cattle-system create secret tls tls-rancher-ingress \
    --cert="${TLS_CERT}" --key="${TLS_KEY}" --dry-run=client -o yaml | kubectl apply -f -
helm repo add rancher-stable https://releases.rancher.com/server-charts/stable --force-update
helm upgrade --install rancher rancher-stable/rancher --version "${RANCHER_VERSION}" \
    --namespace cattle-system \
    --set hostname="rancher${HOST_SUFFIX}.${DOMAIN}" \
    --set replicas=1 \
    --set ingress.tls.source=secret \
    --set agentTLSMode=system-store \
    --wait --timeout 15m
node_exporter "${RANCHER_IP}"
log "Done. https://rancher${HOST_SUFFIX}.${DOMAIN}"
echo "First login: user admin, password:"
echo "  sudo k3s kubectl -n cattle-system get secret bootstrap-secret -o jsonpath='{.data.bootstrapPassword}' | base64 -d"

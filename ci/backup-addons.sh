#!/usr/bin/env bash
# Back up what is deployed right now, before this build changes anything:
#   - the image the Odoo Deployment runs     -> backups/odoo-<build>-<ts>-image.txt
#   - the custom addons inside that image     -> backups/odoo-<build>-<ts>-addons.tar.gz
# (The workspace's custom-addons/ is the NEW code, so it is not what we save.)
# shellcheck source=ci/lib.sh
source "$(dirname "$0")/lib.sh"
require_env KUBECONFIG

ns="${K8S_NAMESPACE:-odoo18}"
deployment="${K8S_DEPLOYMENT:-odoo}"
container="${K8S_CONTAINER:-odoo}"
build="${BUILD_NUMBER:-manual}"
timestamp="${BACKUP_TIMESTAMP:-$(date '+%Y%m%d-%H%M%S')}"
prefix="backups/odoo-${build}-${timestamp}"

mkdir -p backups

image="$(kubectl get deployment "${deployment}" -n "${ns}" \
    -o "jsonpath={.spec.template.spec.containers[?(@.name==\"${container}\")].image}" 2>/dev/null || true)"
if [[ -z "${image}" ]]; then
    log "Odoo Deployment not found; nothing deployed to back up."
    exit 0
fi
printf '%s\n' "${image}" > "${prefix}-image.txt"
log "Deployed image: ${image}"

pod="$(kubectl get pods -n "${ns}" -l "app=${deployment}" \
    --field-selector=status.phase=Running -o 'jsonpath={.items[*].metadata.name}')"
pod="${pod%% *}"
if [[ -z "${pod}" ]]; then
    log "No running Odoo pod; skipping the addons archive (the image above still has them)."
    exit 0
fi

kubectl exec -n "${ns}" "${pod}" -c "${container}" -- \
    tar -czf - --exclude='__pycache__' --exclude='*.pyc' -C /mnt/extra-addons . \
    > "${prefix}-addons.tar.gz" || { rm -f "${prefix}-addons.tar.gz"; die "Addons backup failed."; }
tar -tzf "${prefix}-addons.tar.gz" >/dev/null || die "Addons backup archive is corrupt."

log "Addons backup: ${prefix}-addons.tar.gz ($(stat -c %s "${prefix}-addons.tar.gz") bytes)"

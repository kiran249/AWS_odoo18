#!/usr/bin/env bash
# Archive the Odoo filestore of DB_NAME from the running Odoo pod into ./backups/.
# shellcheck source=ci/lib.sh
source "$(dirname "$0")/lib.sh"
require_env KUBECONFIG

ns="${K8S_NAMESPACE:-odoo18}"
app="${K8S_DEPLOYMENT:-odoo}"
db="${DB_NAME:-ifmis-demo-test}"
build="${BUILD_NUMBER:-manual}"
timestamp="${BACKUP_TIMESTAMP:-$(date '+%Y%m%d-%H%M%S')}"
backup="backups/odoo-${build}-${timestamp}-filestore.tar.gz"

mkdir -p backups

pod="$(kubectl get pods -n "${ns}" -l "app=${app}" \
    --field-selector=status.phase=Running -o 'jsonpath={.items[*].metadata.name}')"
pod="${pod%% *}"
[[ -n "${pod}" ]] || die "No running Odoo pod found."
log "Odoo pod: ${pod}, database: ${db}"

# On a first INSTALL the database, and so its filestore, may not exist yet.
if ! kubectl exec -n "${ns}" "${pod}" -- test -d "/var/lib/odoo/filestore/${db}"; then
    log "No filestore for ${db} yet; skipping filestore backup."
    exit 0
fi

kubectl exec -n "${ns}" "${pod}" -- tar -czf - -C /var/lib/odoo/filestore "${db}" \
    > "${backup}" || { rm -f "${backup}"; die "Filestore backup failed."; }

[[ -s "${backup}" ]] || { rm -f "${backup}"; die "Filestore backup is empty."; }
tar -tzf "${backup}" >/dev/null || die "Filestore backup archive is corrupt."

log "Filestore backup: ${backup} ($(stat -c %s "${backup}") bytes)"

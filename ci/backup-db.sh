#!/usr/bin/env bash
# shellcheck disable=SC2016  # $VARS in single quotes expand inside the pod, by design.
# Check the cluster and take a pg_dump (custom format) into ./backups/.
# shellcheck source=ci/lib.sh
source "$(dirname "$0")/lib.sh"
require_env KUBECONFIG K8S_NAMESPACE DB_SERVICE DB_NAME DB_SECRET BUILD_NUMBER

ns="${K8S_NAMESPACE}"

kubectl cluster-info >/dev/null                    || die "Cannot connect to Kubernetes."
kubectl get namespace "${ns}" >/dev/null           || die "Namespace ${ns} not found."
kubectl get service "${DB_SERVICE}" -n "${ns}" >/dev/null || die "PostgreSQL Service not found."
kubectl get secret "${DB_SECRET}" -n "${ns}" >/dev/null   || die "Database Secret not found."

for key in POSTGRES_USER POSTGRES_PASSWORD; do
    value="$(kubectl get secret "${DB_SECRET}" -n "${ns}" -o "jsonpath={.data.${key}}")"
    [[ -n "${value}" ]] || die "${key} is missing from Secret ${DB_SECRET}."
done

endpoints="$(kubectl get endpointslices -n "${ns}" \
    -l "kubernetes.io/service-name=${DB_SERVICE}" \
    -o 'jsonpath={.items[*].endpoints[*].addresses[*]}')"
[[ -n "${endpoints}" ]] || die "PostgreSQL Service has no ready endpoints."
log "PostgreSQL endpoints verified."

pod="$(kubectl get pods -n "${ns}" -l app=postgres \
    --field-selector=status.phase=Running -o 'jsonpath={.items[*].metadata.name}')"
pod="${pod%% *}"
[[ -n "${pod}" ]] || die "No running PostgreSQL pod found."
kubectl wait --for=condition=Ready "pod/${pod}" -n "${ns}" --timeout=180s \
    || die "PostgreSQL pod is not ready."
log "Selected PostgreSQL pod: ${pod}"

mkdir -p backups
backup="backups/odoo-${BUILD_NUMBER}-${BACKUP_TIMESTAMP:-$(date '+%Y%m%d-%H%M%S')}-db.dump"

# Skip the backup on a first INSTALL into a database that does not exist yet.
exists="$(kubectl exec "${pod}" -n "${ns}" -- sh -c \
    'PGPASSWORD="$POSTGRES_PASSWORD" psql -U "$POSTGRES_USER" -d postgres -tAc "SELECT 1 FROM pg_database WHERE datname = '\''$1'\''"' \
    sh "${DB_NAME}")"
if [[ "${exists}" != "1" ]]; then
    log "Database ${DB_NAME} does not exist yet; skipping backup."
    exit 0
fi

log "Starting PostgreSQL backup of ${DB_NAME}..."
# pg_dump writes to stdout, streamed straight into the workspace.
kubectl exec "${pod}" -n "${ns}" -- sh -c \
    'PGPASSWORD="$POSTGRES_PASSWORD" exec pg_dump -U "$POSTGRES_USER" -d "$1" -Fc' sh "${DB_NAME}" \
    > "${backup}" || { rm -f "${backup}"; die "PostgreSQL backup failed."; }

[[ -s "${backup}" ]] || { rm -f "${backup}"; die "Backup file is empty."; }

log "Backup location: ${backup}"
log "Backup size: $(stat -c %s "${backup}") bytes"

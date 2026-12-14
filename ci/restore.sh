#!/usr/bin/env bash
# shellcheck disable=SC2016  # $VARS in single quotes expand inside the pod, by design.
# Put Odoo back to the state saved by one build's backup stage:
# database, filestore, and the image (= the custom addons) that was running.
#
#   RESTORE_DIR   folder holding that build's backup files:
#                   odoo-<build>-<ts>-db.dump           (required)
#                   odoo-<build>-<ts>-filestore.tar.gz  (optional)
#                   odoo-<build>-<ts>-image.txt         (image that was running)
#                   odoo-<build>-<ts>-addons.tar.gz     (addons from that image)
#                   odoo-<build>-<ts>-database.txt      (database it was taken from)
#   RESTORE_IMAGE optional: use this image instead of the one in image.txt
#
# Order: everything that can fail without harm (finding the image, checking
# the dump) happens before Odoo is stopped and the database is replaced.
# shellcheck source=ci/lib.sh
source "$(dirname "$0")/lib.sh"
require_env KUBECONFIG RESTORE_DIR DOCKER_IMAGE

ns="${K8S_NAMESPACE:-odoo18}"
deployment="${K8S_DEPLOYMENT:-odoo}"
container="${K8S_CONTAINER:-odoo}"
db="${DB_NAME:-ifmis-demo-test}"
job="${K8S_JOB:-odoo-module-install}"
build="${BUILD_NUMBER:-manual}"
helper="odoo-restore-helper"

[[ -d "${RESTORE_DIR}" ]] || die "Backup folder ${RESTORE_DIR} not found."

# First file matching a pattern in RESTORE_DIR, or empty.
find_backup() {
    find "${RESTORE_DIR}" -maxdepth 1 -type f -name "$1" | sort | head -n 1
}

dump="$(find_backup '*.dump')"
filestore="$(find_backup '*-filestore.tar.gz')"
image_file="$(find_backup '*-image.txt')"
addons="$(find_backup '*-addons.tar.gz')"
db_file="$(find_backup '*-database.txt')"
# Builds made before the image was recorded archived the workspace (that
# build's NEW code) as their addons backup: not the previous addons, so unusable.
if [[ -n "${addons}" && -z "${image_file}" ]]; then
    log "Ignoring ${addons}: it predates image recording and holds that build's new code, not the previous addons."
    addons=""
fi

[[ -n "${dump}" && -s "${dump}" ]] || die "No database dump (*.dump) in ${RESTORE_DIR}."
log "Database dump:  ${dump}"
log "Filestore:      ${filestore:-none}"
log "Image record:   ${image_file:-none}"
log "Addons archive: ${addons:-none}"

# The dump and the filestore archive belong to one database: restoring them
# into another would overwrite it and put the files in the wrong folder.
if [[ -n "${db_file}" ]]; then
    backup_db="$(head -n 1 "${db_file}" | tr -d '[:space:]')"
    [[ "${backup_db}" == "${db}" ]] \
        || die "These backups are of database '${backup_db}', but '${db}' was selected. Run the restore with DATABASE = ${backup_db}."
    log "Backup database: ${backup_db}"
else
    log "Backup database: not recorded (older build); restoring into ${db}."
fi

# ---------------------------------------------------------------- image ---
image="${RESTORE_IMAGE:-}"
if [[ -z "${image}" && -n "${image_file}" ]]; then
    image="$(head -n 1 "${image_file}" | tr -d '[:space:]')"
fi

if [[ -n "${DOCKER_USER:-}" && -n "${DOCKER_TOKEN:-}" ]]; then
    printf '%s' "${DOCKER_TOKEN}" | docker login --username "${DOCKER_USER}" --password-stdin >/dev/null \
        || die "Docker Hub authentication failed."
fi

if [[ -n "${image}" ]] && docker pull "${image}" >/dev/null; then
    log "Image to restore: ${image} (available in the registry)"
elif [[ -n "${addons}" ]]; then
    # Image gone or never recorded: rebuild it from the saved addons.
    log "Image ${image:-<not recorded>} is not available; rebuilding from ${addons}."
    context="$(mktemp -d)"
    mkdir -p "${context}/custom-addons" "${context}/docker"
    tar -xzf "${addons}" -C "${context}/custom-addons"
    cp docker/Dockerfile "${context}/docker/Dockerfile"
    image="${DOCKER_IMAGE}:restore-${build}"
    docker build --pull -t "${image}" -f "${context}/docker/Dockerfile" "${context}"
    docker push "${image}" || die "Could not push the rebuilt image ${image}."
    log "Image to restore: ${image} (rebuilt)"
else
    die "No usable image recorded for this backup. Set RESTORE_IMAGE to the image that was running before it, e.g. ${DOCKER_IMAGE}:<previous build>."
fi

# ------------------------------------------------------- pre-flight checks ---
pg_pod="$(kubectl get pods -n "${ns}" -l app=postgres \
    --field-selector=status.phase=Running -o 'jsonpath={.items[*].metadata.name}')"
pg_pod="${pg_pod%% *}"
[[ -n "${pg_pod}" ]] || die "No running PostgreSQL pod found."

# Copy files into pods with `cat > file`, which reads stdin to the end.
# Streaming straight into pg_restore or tar can hang `kubectl exec -i` when
# the program exits before it has read all of its input.
copy_into_pod() {   # copy_into_pod <pod> <local file> <path in pod>
    kubectl exec -i -n "${ns}" "$1" -- sh -c 'cat > "$1"' sh "$3" < "$2"
    local remote local_size
    remote="$(kubectl exec -n "${ns}" "$1" -- sh -c 'wc -c < "$1"' sh "$3" | tr -d '[:space:]')"
    local_size="$(stat -c %s "$2")"
    [[ "${remote}" == "${local_size}" ]] || die "Copy of $2 into $1 is incomplete (${remote} of ${local_size} bytes)."
}

pod_dump="/tmp/odoo-restore.dump"
log "Copying the database dump into ${pg_pod}"
copy_into_pod "${pg_pod}" "${dump}" "${pod_dump}"
kubectl exec -n "${ns}" "${pg_pod}" -- pg_restore --list "${pod_dump}" >/dev/null \
    || die "The database dump is not readable by pg_restore."
if [[ -n "${filestore}" ]]; then
    tar -tzf "${filestore}" >/dev/null || die "The filestore archive is corrupt."
fi

replicas="$(kubectl get deployment "${deployment}" -n "${ns}" -o 'jsonpath={.spec.replicas}')"
[[ -n "${replicas}" && "${replicas}" != "0" ]] || replicas=1

# --------------------------------------------------------- stop Odoo ---
stage="stopping"
on_exit() {
    local rc=$?
    kubectl exec -n "${ns}" "${pg_pod}" -- rm -f "${pod_dump}" >/dev/null 2>&1 || true
    kubectl delete pod "${helper}" -n "${ns}" --ignore-not-found=true --wait=false >/dev/null 2>&1 || true
    [[ ${rc} -eq 0 ]] && return
    if [[ "${stage}" == "stopping" ]]; then
        log "Restore failed before the database was touched; starting Odoo again."
        kubectl scale deployment "${deployment}" -n "${ns}" --replicas="${replicas}" || true
    else
        log "Restore FAILED during '${stage}'. Odoo is left stopped so it does not run on half-restored data."
        log "Fix the cause and run the restore again, or restore this build's own safety backup."
    fi
}
trap 'on_exit; rm -rf "${context:-/nonexistent}"' EXIT

log "Stopping Odoo and any module Job"
kubectl delete job "${job}" -n "${ns}" --ignore-not-found=true --wait=true
kubectl scale deployment "${deployment}" -n "${ns}" --replicas=0
kubectl wait --for=delete pod -l "app=${deployment}" -n "${ns}" --timeout=300s || true

# ------------------------------------------------------------ database ---
stage="database"
log "Replacing database ${db}"
kubectl exec -n "${ns}" "${pg_pod}" -- sh -c '
    set -e
    export PGPASSWORD="$POSTGRES_PASSWORD"
    dropdb   -U "$POSTGRES_USER" --if-exists --force "$1"
    createdb -U "$POSTGRES_USER" -O "$POSTGRES_USER" "$1"' sh "${db}"

kubectl exec -n "${ns}" "${pg_pod}" -- sh -c '
    PGPASSWORD="$POSTGRES_PASSWORD" exec pg_restore -U "$POSTGRES_USER" -d "$1" \
        --no-owner --no-privileges --single-transaction --exit-on-error "$2"' sh "${db}" "${pod_dump}"
log "Database restored."

# ----------------------------------------------------------- filestore ---
stage="filestore"
if [[ -n "${filestore}" ]]; then
    log "Restoring filestore of ${db}"
    kubectl delete pod "${helper}" -n "${ns}" --ignore-not-found=true --wait=true
    kubectl apply -f - <<EOF
apiVersion: v1
kind: Pod
metadata:
  name: ${helper}
  namespace: ${ns}
spec:
  restartPolicy: Never
  containers:
    - name: helper
      image: ${image}
      imagePullPolicy: IfNotPresent
      securityContext:
        runAsUser: 0
      command: ["sleep", "3600"]
      volumeMounts:
        - name: odoo-storage
          mountPath: /var/lib/odoo
  volumes:
    - name: odoo-storage
      persistentVolumeClaim:
        claimName: odoo-pvc
EOF
    kubectl wait --for=condition=Ready "pod/${helper}" -n "${ns}" --timeout=300s
    kubectl exec -n "${ns}" "${helper}" -- sh -c \
        'rm -rf "/var/lib/odoo/filestore/$1" && mkdir -p /var/lib/odoo/filestore' sh "${db}"
    copy_into_pod "${helper}" "${filestore}" /tmp/filestore.tar.gz
    kubectl exec -n "${ns}" "${helper}" -- tar -xzf /tmp/filestore.tar.gz -C /var/lib/odoo/filestore
    kubectl exec -n "${ns}" "${helper}" -- chown -R odoo:odoo /var/lib/odoo
    kubectl delete pod "${helper}" -n "${ns}" --wait=true
    log "Filestore restored."
else
    log "WARNING: no filestore backup in ${RESTORE_DIR} (none existed when it was taken); leaving the filestore as it is."
fi

# ------------------------------------------------------- start Odoo ---
stage="starting Odoo"
log "Starting Odoo with ${image}"
kubectl set image "deployment/${deployment}" "${container}=${image}" -n "${ns}"
kubectl scale deployment "${deployment}" -n "${ns}" --replicas="${replicas}"
kubectl rollout status "deployment/${deployment}" -n "${ns}" --timeout=600s

stage="done"
kubectl get pods -n "${ns}" -o wide
log "Restore complete: database, filestore and image (${image})."

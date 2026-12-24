#!/usr/bin/env bash
# Install or upgrade the modules with the new image (k8s/jobs/odoo-module-job.yaml).
# shellcheck source=ci/lib.sh
source "$(dirname "$0")/lib.sh"
require_env KUBECONFIG IMAGE DB_NAME ACTION MODULES

job="odoo-module-job"
timeout_seconds="${JOB_TIMEOUT_SECONDS:-1800}"
modules="$(normalised_modules)"
case "${ACTION}" in
    INSTALL) flag="-i" ;;
    UPGRADE) flag="-u" ;;
    *) die "Invalid ACTION '${ACTION}'." ;;
esac

log "${ACTION} ${modules} in database ${DB_NAME} with ${IMAGE}"
kubectl delete job "${job}" -n "${NS}" --ignore-not-found=true --wait=true
sed -e "s|__IMAGE__|${IMAGE}|g" -e "s|__DB_NAME__|${DB_NAME}|g" \
    -e "s|__MODULE_FLAG__|${flag}|g" -e "s|__MODULES__|${modules}|g" \
    -e "s|__CPU_REQUEST__|${JOB_CPU_REQUEST:-1}|g" \
    -e "s|__TIMEOUT__|${timeout_seconds}|g" \
    k8s/jobs/odoo-module-job.yaml | kubectl apply -f -
wait_for_job "${job}" $(( timeout_seconds + 60 )) || die "Module ${ACTION} failed. See the logs above."
log "Module ${ACTION} finished."

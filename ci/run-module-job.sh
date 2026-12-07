#!/usr/bin/env bash
# Render k8s/odoo-module-job.yaml, run it, wait for success or failure, print logs.
# shellcheck source=ci/lib.sh
source "$(dirname "$0")/lib.sh"
require_env KUBECONFIG K8S_NAMESPACE K8S_JOB DB_SERVICE DB_NAME DB_SECRET ACTION MODULES

ns="${K8S_NAMESPACE}"
tag="$(image_tag)"
modules="$(normalised_modules)"
timeout_seconds="${JOB_TIMEOUT_SECONDS:-1800}"

case "${ACTION}" in
    INSTALL) flag="-i" ;;
    UPGRADE) flag="-u" ;;
    *) die "Invalid ACTION '${ACTION}'." ;;
esac

kubectl delete job "${K8S_JOB}" -n "${ns}" --ignore-not-found=true --wait=true \
    || die "Could not delete previous module Job."

rendered="odoo-module-job-generated.yaml"
sed -e "s|__JOB_NAME__|${K8S_JOB}|g" \
    -e "s|__NAMESPACE__|${ns}|g" \
    -e "s|__IMAGE__|${tag}|g" \
    -e "s|__DB_SERVICE__|${DB_SERVICE}|g" \
    -e "s|__DB_NAME__|${DB_NAME}|g" \
    -e "s|__DB_SECRET__|${DB_SECRET}|g" \
    -e "s|__MODULE_FLAG__|${flag}|g" \
    -e "s|__MODULES__|${modules}|g" \
    -e "s|__TIMEOUT__|${timeout_seconds}|g" \
    k8s/odoo-module-job.yaml > "${rendered}"

log "Database: ${DB_NAME} on ${DB_SERVICE}"
log "Modules:  ${modules} (${ACTION})"
log "Image:    ${tag}"

kubectl apply -f "${rendered}" || die "Failed to create module Job."

# Wait for either success or failure, instead of waiting out the timeout on failure.
log "Waiting for Odoo module ${ACTION,,}..."
deadline=$(( SECONDS + timeout_seconds + 60 ))
result=""
while (( SECONDS < deadline )); do
    # The Failed condition also covers activeDeadlineSeconds being exceeded.
    # "|| true": a transient API error should not end the wait early.
    complete="$(kubectl get job "${K8S_JOB}" -n "${ns}" \
        -o 'jsonpath={.status.conditions[?(@.type=="Complete")].status}' 2>/dev/null || true)"
    failed="$(kubectl get job "${K8S_JOB}" -n "${ns}" \
        -o 'jsonpath={.status.conditions[?(@.type=="Failed")].status}' 2>/dev/null || true)"
    if [[ "${complete}" == "True" ]]; then result="success"; break; fi
    if [[ "${failed}"   == "True" ]]; then result="failed";  break; fi
    sleep 10
done

log "Odoo module Job logs:"
kubectl logs "job/${K8S_JOB}" -n "${ns}" --all-containers=true || true

case "${result}" in
    success) log "Odoo module ${ACTION,,} completed successfully." ;;
    failed)  die "Odoo module ${ACTION,,} failed. See the Job logs above." ;;
    *)       die "Timed out waiting for the module Job." ;;
esac

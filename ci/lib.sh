#!/usr/bin/env bash
# Shared helpers for the CI scripts. Source it; do not run it.

set -Eeuo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/.."

# The Kubernetes namespace of Odoo and its databases.
export NS="odoo18"

log()  { printf '[%s] %s\n' "$(date '+%H:%M:%S')" "$*"; }
die()  { printf '[%s] ERROR: %s\n' "$(date '+%H:%M:%S')" "$*" >&2; exit 1; }

# Fail if any of the named environment variables is empty or unset.
require_env() {
    local name
    for name in "$@"; do
        [[ -n "${!name:-}" ]] || die "Required environment variable ${name} is not set."
    done
}

# Normalise MODULES ("a, b ,c") into "a,b,c".
normalised_modules() {
    tr -d '[:space:]' <<<"${MODULES:-}" | sed -e 's/,,*/,/g' -e 's/^,//' -e 's/,$//'
}

# Wait until a Job succeeds or fails, print its logs, and return its result.
wait_for_job() {   # wait_for_job <job name> <timeout in seconds>
    local job="$1" deadline=$(( SECONDS + $2 )) complete="" failed=""
    while (( SECONDS < deadline )); do
        # "|| true": a transient API error should not end the wait early.
        complete="$(kubectl get job "${job}" -n "${NS}" \
            -o 'jsonpath={.status.conditions[?(@.type=="Complete")].status}' 2>/dev/null || true)"
        failed="$(kubectl get job "${job}" -n "${NS}" \
            -o 'jsonpath={.status.conditions[?(@.type=="Failed")].status}' 2>/dev/null || true)"
        [[ "${complete}" == "True" || "${failed}" == "True" ]] && break
        sleep 5
    done
    log "Logs of Job ${job}:"
    kubectl logs "job/${job}" -n "${NS}" --all-containers=true --tail=-1 || true
    [[ "${complete}" == "True" ]]
}

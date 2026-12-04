#!/usr/bin/env bash
# Shared helpers for the CI scripts. Source it; do not run it.

set -Eeuo pipefail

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

image_tag() {
    require_env DOCKER_IMAGE BUILD_NUMBER
    printf '%s:%s' "${DOCKER_IMAGE}" "${BUILD_NUMBER}"
}

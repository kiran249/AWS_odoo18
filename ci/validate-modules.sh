#!/usr/bin/env bash
# Validate the MODULES and ACTION build parameters against custom-addons/.
# shellcheck source=ci/lib.sh
source "$(dirname "$0")/lib.sh"
require_env MODULES ACTION

[[ -d custom-addons ]]     || die "custom-addons directory not found."
[[ -f docker/Dockerfile ]] || die "docker/Dockerfile not found."

case "${ACTION}" in
    INSTALL|UPGRADE) ;;
    *) die "Invalid ACTION '${ACTION}'. Use INSTALL or UPGRADE." ;;
esac

modules="$(normalised_modules)"
[[ -n "${modules}" ]] || die "No modules selected."

log "Available custom modules:"
find custom-addons -mindepth 1 -maxdepth 1 -type d ! -name '__pycache__' -printf '  %f\n' | sort

IFS=',' read -r -a list <<<"${modules}"
for module in "${list[@]}"; do
    [[ "${module}" =~ ^[A-Za-z0-9_]+$ ]] || die "Invalid module name: ${module}"
    [[ -d "custom-addons/${module}" ]]   || die "Module directory not found: custom-addons/${module}"
    [[ -f "custom-addons/${module}/__manifest__.py" ]] || die "Manifest missing for module: ${module}"
    python3 -c 'import ast,sys; ast.literal_eval(open(sys.argv[1]).read())' \
        "custom-addons/${module}/__manifest__.py" \
        || die "Manifest of ${module} is not a valid Python dict."
    log "Validated module: ${module}"
done

log "Module validation successful (${ACTION}: ${modules})."

#!/usr/bin/env bash
# Install or upgrade custom modules in the test environment.
#   sudo ./aws-test/modules.sh install module_a,module_b
#   sudo ./aws-test/modules.sh upgrade module_a
# Builds the image from the current files first. Odoo is offline meanwhile.
set -Eeuo pipefail
cd "$(dirname "$0")"

die() { printf 'ERROR: %s\n' "$*" >&2; exit 1; }
case "${1:-}" in
    install) flag=-i ;;
    upgrade) flag=-u ;;
    *) die "Use: modules.sh install|upgrade module_a,module_b" ;;
esac
modules="${2:-}"
[[ "${modules}" =~ ^[A-Za-z0-9_]+(,[A-Za-z0-9_]+)*$ ]] || die "Give module names separated by commas, without spaces."
# Odoo itself only warns about an unknown name.
IFS=',' read -r -a list <<<"${modules}"
for module in "${list[@]}"; do
    [[ -f "../custom-addons/${module}/__manifest__.py" ]] || die "No such module: custom-addons/${module}"
done

docker compose build odoo
docker compose stop odoo
# Start Odoo again even if the installation fails.
trap 'docker compose up -d' EXIT
docker compose run --rm -T odoo odoo "${flag}" "${modules}" --stop-after-init --no-http
printf '\nDone: %s %s\n' "$1" "${modules}"

#!/usr/bin/env bash
# Install the small test environment on one Ubuntu 24.04 server.
#   sudo ./aws-test/setup.sh
# Safe to repeat: keeps the passwords and the data, and rebuilds the image.
set -Eeuo pipefail
cd "$(dirname "$0")"

log() { printf '\n==> %s\n' "$*"; }
die() { printf 'ERROR: %s\n' "$*" >&2; exit 1; }
[[ ${EUID} -eq 0 ]] || die "Run it with sudo."

if ! docker compose version >/dev/null 2>&1; then
    log "Docker"
    apt-get update
    DEBIAN_FRONTEND=noninteractive apt-get install -y docker.io docker-compose-v2 docker-buildx
    systemctl enable --now docker
fi

if [[ -z "$(swapon --show --noheadings)" ]]; then
    log "Swap (4 GiB), a reserve for module installations"
    fallocate -l 4G /swapfile
    chmod 600 /swapfile
    mkswap /swapfile
    swapon /swapfile
    grep -q '^/swapfile ' /etc/fstab || echo '/swapfile none swap sw 0 0' >> /etc/fstab
fi

if [[ ! -f .env ]]; then
    log "Passwords (aws-test/.env)"
    ( umask 077
      printf 'DB_PASSWORD=%s\nADMIN_PASSWORD=%s\n' \
          "$(openssl rand -hex 24)" "$(openssl rand -hex 8)" > .env )
fi
# shellcheck disable=SC1091
source .env

log "Odoo image with the custom modules"
docker compose build --pull odoo
docker compose up -d --wait db

sql() { docker compose exec -T db psql -U odoo -d "$1" -tAc "$2"; }

# Installed = the last step below left its mark, so an interrupted first run
# starts again instead of leaving the default password admin/admin behind.
ready=""
if [[ "$(sql postgres "SELECT 1 FROM pg_database WHERE datname='odoo_test'")" == 1 ]]; then
    ready="$(sql odoo_test "SELECT 1 FROM ir_config_parameter WHERE key='aws_test.ready'" 2>/dev/null || true)"
fi
if [[ "${ready}" != 1 ]]; then
    log "Database odoo_test (a few minutes)"
    docker compose run --rm -T odoo odoo -i base --without-demo=all --stop-after-init --no-http
    log "Administrator password"
    docker compose run --rm -T -e ADMIN_PASSWORD="${ADMIN_PASSWORD}" odoo \
        odoo shell --no-http <<'PY'
import os
env.ref('base.user_admin').password = os.environ['ADMIN_PASSWORD']
env['ir.config_parameter'].set_param('aws_test.ready', '1')
env.cr.commit()
PY
    [[ "$(sql odoo_test "SELECT 1 FROM ir_config_parameter WHERE key='aws_test.ready'")" == 1 ]] \
        || die "The administrator password was not set. Odoo is not started; run this script again."
fi

log "Start Odoo"
docker compose up -d
for _ in $(seq 60); do
    if curl -fsS -o /dev/null http://localhost/web/login 2>/dev/null; then
        printf '\nOdoo is running.\n  Address:  http://<public IP address of this server>\n'
        printf '  Login:    admin\n  Password: %s   (first password, also in aws-test/.env)\n' "${ADMIN_PASSWORD}"
        exit 0
    fi
    sleep 3
done
docker compose logs --tail=50 odoo
die "Odoo does not answer. See the log above."

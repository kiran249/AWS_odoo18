#!/usr/bin/env bash
# On the Jenkins server, once, called by install.sh: build the image with the
# custom modules, create the database odoo_test and set the administrator's
# password. No custom module is installed.
# shellcheck source=ci/lib.sh
source "$(dirname "$0")/../ci/lib.sh"
source uat.env
require_env KUBECONFIG HARBOR_USER HARBOR_TOKEN ODOO_PASSWORD HARBOR_IP
db=odoo_test
sql() { kubectl exec -n "${NS}" deploy/postgres -c postgres -- psql -U odoo -d "$1" -tAc "$2"; }

current="$(kubectl get deployment odoo -n "${NS}" -o 'jsonpath={.spec.template.spec.containers[0].image}')"
if [[ "${current}" != "${HARBOR_IP}/odoo/odoo-uat:"* ]]; then
    export IMAGE_VERSION=18.0.0
    export IMAGE="${HARBOR_IP}/odoo/odoo-uat:${IMAGE_VERSION}"
    docker build --pull --build-arg "APP_VERSION=${IMAGE_VERSION}" -t "${IMAGE}" -f docker/Dockerfile .
    ./ci/push-image.sh
else
    export IMAGE="${current}"
fi

# The mark is set together with the password, so an interrupted run does not
# leave the default password admin/admin behind.
ready=""
if [[ "$(sql postgres "SELECT 1 FROM pg_database WHERE datname='${db}'")" == 1 ]]; then
    ready="$(sql "${db}" "SELECT 1 FROM ir_config_parameter WHERE key='aws_test.ready'" 2>/dev/null || true)"
fi
if [[ "${ready}" != 1 ]]; then
    # Nobody can log in while the default password is still valid.
    kubectl scale deployment odoo -n "${NS}" --replicas=0
    # With the plain image: some custom modules (auto_install) would otherwise
    # install themselves together with "base".
    kubectl exec -n "${NS}" deploy/postgres -c postgres -- dropdb -U odoo --if-exists --force "${db}"
    IMAGE=odoo:18.0 ACTION=INSTALL MODULES=base DB_NAME="${db}" JOB_CPU_REQUEST=250m ./ci/run-module-job.sh
    sql "${db}" "UPDATE res_users SET active=false WHERE login='admin'" >/dev/null
fi
./ci/rollout.sh
kubectl scale deployment odoo -n "${NS}" --replicas=2
kubectl rollout status deployment/odoo -n "${NS}" --timeout=900s
if [[ "${ready}" != 1 ]]; then
    log "Administrator password, and the list of custom modules for the Apps menu"
    kubectl exec -i -n "${NS}" deploy/odoo -c odoo -- env ODOO_PASSWORD="${ODOO_PASSWORD}" bash -c \
        'odoo shell -d odoo_test --no-http --workers=0 --db_host "$HOST" --db_user "$USER" --db_password "$PASSWORD"' <<'PY'
import os
admin = env.ref('base.user_admin')
admin.write({'active': True, 'password': os.environ['ODOO_PASSWORD']})
env['ir.module.module'].update_list()
env['ir.config_parameter'].set_param('aws_test.ready', '1')
env.cr.commit()
PY
    [[ "$(sql "${db}" "SELECT 1 FROM ir_config_parameter WHERE key='aws_test.ready'")" == 1 ]] || die "The administrator password was not set."
fi
log "Odoo is ready."

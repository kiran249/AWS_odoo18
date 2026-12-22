# Odoo 18 with the custom modules. Built by Jenkins (ci/build-image.sh).
FROM odoo:18.0

USER root

# Python libraries needed by custom addons (external_dependencies):
#   tbip_metabase_api, tbip_auth_jwt, ... -> jwt (PyJWT)
#   tbip_server_action_mass_edit          -> openupgradelib (not packaged by Ubuntu: pip)
#   tbip_budget_control, tbip_employee_enhancement -> pandas
#   xlsxwriter, cryptography and requests already ship with the Odoo image.
RUN apt-get update \
    && apt-get install -y --no-install-recommends python3-jwt python3-pandas python3-pip \
    && pip3 install --no-cache-dir --break-system-packages openupgradelib \
    && rm -rf /var/lib/apt/lists/*

COPY --chown=odoo:odoo custom-addons/ /mnt/extra-addons/

# The image version, saved with every backup (k8s/backup/backup-cronjob.yaml).
ARG APP_VERSION=unknown
ENV APP_VERSION=${APP_VERSION}

USER odoo

FROM odoo:18.0

USER root

# Python libraries needed by custom addons (external_dependencies):
#   tbip_metabase_api, tbip_auth_jwt, ... -> jwt (PyJWT)
#   tbip_server_action_mass_edit          -> openupgradelib (not packaged by Ubuntu: pip)
#   xlsxwriter, cryptography and requests already ship with the Odoo image.
#
# postgresql-client: upgraded to the newest one from the PostgreSQL apt repo the
# base image already uses. Database > Restore runs psql on the dump.sql in the
# backup zip; dumps from recent PostgreSQL servers (16.10+, 17.6+) contain
# \restrict lines that an older psql left in a cached base image cannot read.
RUN apt-get update \
    && apt-get install -y --no-install-recommends --only-upgrade postgresql-client \
    && apt-get install -y --no-install-recommends python3-jwt python3-pip \
    && pip3 install --no-cache-dir --break-system-packages openupgradelib \
    && rm -rf /var/lib/apt/lists/*

COPY --chown=odoo:odoo custom-addons/ /mnt/extra-addons/

USER odoo

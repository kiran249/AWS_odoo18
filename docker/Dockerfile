FROM odoo:18.0

USER root

# Python libraries needed by custom addons (external_dependencies):
#   tbip_metabase_api -> jwt (PyJWT); requests already ships with Odoo
RUN apt-get update \
    && apt-get install -y --no-install-recommends python3-jwt \
    && rm -rf /var/lib/apt/lists/*

COPY --chown=odoo:odoo custom-addons/ /mnt/extra-addons/

USER odoo

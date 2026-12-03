FROM odoo:18.0

USER root

RUN mkdir -p /mnt/extra-addons

COPY custom-addons/ /mnt/extra-addons/

RUN chown -R odoo:odoo /mnt/extra-addons

USER odoo
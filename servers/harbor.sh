#!/usr/bin/env bash
# UAT-HARBOR-01: Harbor, the Docker image registry, https://harbor-uat.<domain>.
# Images are stored on the 250 GiB block storage volume.
source "$(dirname "$0")/lib.sh"
require_server HARBOR_IP
require_certificate

base_packages
docker_engine
mount_volume /data

dir=/opt/harbor
if [[ ! -f "${dir}/harbor.yml" ]]; then
    log "Harbor ${HARBOR_VERSION}"
    curl -fsSL "https://github.com/goharbor/harbor/releases/download/${HARBOR_VERSION}/harbor-online-installer-${HARBOR_VERSION}.tgz" \
        | tar -xz -C /opt
    install -d -m 0700 /data/cert
    (umask 077
     openssl rand -hex 12 > /root/harbor-admin-password
     sed -e "s|^hostname: .*|hostname: harbor${HOST_SUFFIX}.${DOMAIN}|" \
         -e "s|^  certificate: .*|  certificate: /data/cert/server.crt|" \
         -e "s|^  private_key: .*|  private_key: /data/cert/server.key|" \
         -e "s|^harbor_admin_password: .*|harbor_admin_password: $(cat /root/harbor-admin-password)|" \
         -e "s|^  password: root123|  password: $(openssl rand -hex 24)|" \
         -e "s|^data_volume: .*|data_volume: /data|" \
         "${dir}/harbor.yml.tmpl" > "${dir}/harbor.yml")
fi
install -m 0600 "${TLS_CERT}" /data/cert/server.crt
install -m 0600 "${TLS_KEY}" /data/cert/server.key
(cd "${dir}" && ./install.sh)

# Start Harbor after a reboot.
cat > /etc/systemd/system/harbor.service <<UNIT
[Unit]
Description=Harbor
After=docker.service data.mount
Requires=docker.service
RequiresMountsFor=/data

[Service]
Type=oneshot
RemainAfterExit=yes
WorkingDirectory=${dir}
ExecStart=/usr/bin/docker compose up -d
ExecStop=/usr/bin/docker compose stop

[Install]
WantedBy=multi-user.target
UNIT
systemctl daemon-reload
systemctl enable --now harbor
node_exporter "${HARBOR_IP}"
log "Done. https://harbor${HOST_SUFFIX}.${DOMAIN}  user admin, password: sudo cat /root/harbor-admin-password"

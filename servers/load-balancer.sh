#!/usr/bin/env bash
# UAT-LB-01: HAProxy. Ends HTTPS and forwards users to the ingress on the three
# workers, and the Kubernetes API (private address only) to the three control
# plane nodes. Run it again after changing servers/haproxy.cfg or renewing the
# certificate.
source "$(dirname "$0")/lib.sh"
require_server LB_IP
require_certificate

base_packages haproxy
log "HAProxy"
install -d -m 0750 -o root -g haproxy /etc/haproxy/certs
(umask 077; { cat "${TLS_CERT}"; echo; cat "${TLS_KEY}"; } > /etc/haproxy/certs/uat.pem)
new="$(mktemp)"
sed -e "s|__DOMAIN__|${DOMAIN}|g" -e "s|__HOST_SUFFIX__|${HOST_SUFFIX}|g" -e "s|__VPC_CIDR__|${VPC_CIDR}|g" -e "s|__LB_IP__|${LB_IP}|g" \
    -e "s|__CP01_IP__|${CP01_IP}|g" -e "s|__CP02_IP__|${CP02_IP}|g" -e "s|__CP03_IP__|${CP03_IP}|g" \
    -e "s|__WK01_IP__|${WK01_IP}|g" -e "s|__WK02_IP__|${WK02_IP}|g" -e "s|__WK03_IP__|${WK03_IP}|g" \
    "${ROOT}/${OVERLAY:-servers}/haproxy.cfg" > "${new}"
haproxy -c -f "${new}" || die "The HAProxy configuration is not valid; the running one was not changed."
install -m 0644 "${new}" /etc/haproxy/haproxy.cfg
rm -f "${new}"
systemctl enable haproxy
systemctl reload-or-restart haproxy
node_exporter "${LB_IP}"
log "Done"

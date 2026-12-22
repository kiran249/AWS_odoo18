#!/usr/bin/env bash
# UAT-VPN-01: WireGuard, the administrators' way into the private network.
#   sudo ./servers/vpn.sh                  install the server
#   sudo ./servers/vpn.sh add-client NAME  print the settings for one person
source "$(dirname "$0")/lib.sh"
require_server VPN_IP

conf=/etc/wireguard/wg0.conf
port=51820

if [[ "${1:-}" == "add-client" ]]; then
    name="${2:-}"
    [[ "${name}" =~ ^[A-Za-z0-9._-]+$ ]] || die "Usage: $0 add-client NAME"
    [[ -r "${conf}" ]] || die "Install the server first: $0"
    grep -qx "# ${name}" "${conf}" && die "There is already a client ${name}."
    umask 077
    for n in $(seq 2 254); do
        grep -qF "AllowedIPs = 10.8.0.${n}/32" "${conf}" || break
    done
    grep -qF "AllowedIPs = 10.8.0.${n}/32" "${conf}" && die "No free client address left."
    key="$(wg genkey)"
    printf '\n[Peer]\n# %s\nPublicKey = %s\nAllowedIPs = 10.8.0.%s/32\n' "${name}" "$(wg pubkey <<<"${key}")" "${n}" >> "${conf}"
    wg syncconf wg0 <(wg-quick strip wg0)
    cat <<CLIENT
# Save as uat-${name}.conf and import it in the WireGuard app. It contains a
# private key: send it over a safe channel, to this person only.
[Interface]
PrivateKey = ${key}
Address = 10.8.0.${n}/32

[Peer]
PublicKey = $(wg show wg0 public-key)
Endpoint = ${VPN_PUBLIC_IP}:${port}
AllowedIPs = ${VPC_CIDR}
PersistentKeepalive = 25
CLIENT
    exit 0
fi

base_packages wireguard iptables
log "WireGuard"
echo 'net.ipv4.ip_forward = 1' > /etc/sysctl.d/90-wireguard.conf
sysctl -p /etc/sysctl.d/90-wireguard.conf
if [[ ! -f "${conf}" ]]; then
    umask 077
    vpc_if="$(interface_of "${VPN_IP}")"
    # Clients appear in the private network with the address of this server.
    cat > "${conf}" <<WG
[Interface]
Address = 10.8.0.1/24
ListenPort = ${port}
PrivateKey = $(wg genkey)
PostUp = iptables -t nat -A POSTROUTING -s 10.8.0.0/24 -o ${vpc_if} -j MASQUERADE
PostDown = iptables -t nat -D POSTROUTING -s 10.8.0.0/24 -o ${vpc_if} -j MASQUERADE
WG
fi
systemctl enable --now wg-quick@wg0
node_exporter "${VPN_IP}"
log "Done. Next: $0 add-client NAME for every administrator."

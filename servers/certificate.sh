#!/usr/bin/env bash
# Check the files of the certificate authority and make the two files the
# servers use: TLS_CERT (certificate + intermediates) and TLS_KEY.
#   sudo ./servers/certificate.sh <certificate> <CA bundle> <private key>
source "$(dirname "$0")/lib.sh"
[[ $# -eq 3 ]] || die "Usage: $0 <certificate> <CA bundle> <private key>"
for file in "$@"; do [[ -r "${file}" ]] || die "Cannot read ${file}"; done

umask 077
tmp="$(mktemp -d)"
trap 'rm -rf "${tmp}"' EXIT

# openssl reads PEM and DER (.cer) alike, and the output has Unix line ends.
openssl x509 -in "$1" -out "${tmp}/leaf.pem" 2>/dev/null || die "$1 is not a certificate."
openssl pkey -in "$3" -passin pass: -out "${tmp}/key.pem" 2>/dev/null \
    || die "$3 is not a private key, or it has a passphrase. Remove that with: openssl pkey -in <key> -out <new key>"
[[ "$(openssl x509 -in "${tmp}/leaf.pem" -noout -pubkey)" == "$(openssl pkey -in "${tmp}/key.pem" -pubout)" ]] \
    || die "The private key does NOT belong to this certificate. Find the key that was made together with the certificate request, or have the certificate reissued."
openssl x509 -in "${tmp}/leaf.pem" -noout -checkend 0 >/dev/null || die "The certificate has expired."
for name in odoo metabase auth gateway grafana apim harbor rancher; do
    host="${name}${HOST_SUFFIX}.${DOMAIN}"
    if [[ "$(openssl x509 -in "${tmp}/leaf.pem" -noout -checkhost "${host}")" != *"does match"* ]]; then
        openssl x509 -in "${tmp}/leaf.pem" -noout -ext subjectAltName >&2 || true
        die "The certificate does not cover ${host}. It covers only the names above; a wildcard for *.${DOMAIN} is needed."
    fi
done

# Split the bundle, then follow the issuers from the certificate upwards. The
# order in the file does not matter, and the root itself is left out.
if grep -q 'BEGIN CERTIFICATE' "$2"; then
    awk -v dir="${tmp}" '/BEGIN CERTIFICATE/ {n++} n {print > (dir "/ca-" n ".pem")}' "$2"
else
    openssl x509 -in "$2" -out "${tmp}/ca-1.pem" 2>/dev/null || die "$2 contains no certificate."
fi
cp "${tmp}/leaf.pem" "${tmp}/fullchain.pem"
: > "${tmp}/intermediates.pem"
current="${tmp}/leaf.pem"
while :; do
    next=""
    for ca in "${tmp}"/ca-*.pem; do
        [[ -e "${ca}" ]] || continue
        [[ "$(openssl x509 -in "${ca}" -noout -subject_hash)" != "$(openssl x509 -in "${ca}" -noout -issuer_hash)" ]] || continue
        openssl verify -partial_chain -trusted "${ca}" "${current}" >/dev/null 2>&1 || continue
        next="${ca}"
        break
    done
    [[ -n "${next}" ]] || break
    openssl x509 -in "${next}" | tee -a "${tmp}/fullchain.pem" >> "${tmp}/intermediates.pem"
    mv "${next}" "${tmp}/used.pem"
    current="${tmp}/used.pem"
done
[[ -s "${tmp}/intermediates.pem" ]] || die "$2 does not contain the intermediate certificate that issued $1."
openssl verify -untrusted "${tmp}/intermediates.pem" "${tmp}/leaf.pem" >/dev/null \
    || die "This server does not trust the certificate, so Docker and Kubernetes would not either. Update the package ca-certificates and check the CA bundle."

install -D -m 0600 "${tmp}/fullchain.pem" "${TLS_CERT}"
install -D -m 0600 "${tmp}/key.pem" "${TLS_KEY}"
openssl x509 -in "${TLS_CERT}" -noout -subject -enddate
log "Certificate is ready: ${TLS_CERT} and ${TLS_KEY}"

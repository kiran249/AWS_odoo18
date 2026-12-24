# Applied by scripts/deploy.sh to a copy of k8s/ when OVERLAY=aws-test.
# 1. Addresses: one port of UAT-LB-01 per application instead of names.
s#https://odoo__HOST_SUFFIX__\.__DOMAIN__#https://__LB_PUBLIC_IP__#g
s#https://metabase__HOST_SUFFIX__\.__DOMAIN__#https://__LB_PUBLIC_IP__:3000#g
s#https://auth__HOST_SUFFIX__\.__DOMAIN__#https://__LB_PUBLIC_IP__:8443#g
s#https\{0,1\}://gateway__HOST_SUFFIX__\.__DOMAIN__#https://__LB_PUBLIC_IP__:8243#g
# Only over the VPN: the private address.
s#https://grafana__HOST_SUFFIX__\.__DOMAIN__#https://__LB_IP__:3001#g
s#https%3A%2F%2Fgrafana__HOST_SUFFIX__\.__DOMAIN__#https%3A%2F%2F__LB_IP__%3A3001#g
s#https://apim__HOST_SUFFIX__\.__DOMAIN__#https://__LB_IP__:9443#g
s#^hostname = "apim__HOST_SUFFIX__\.__DOMAIN__"#hostname = "__LB_IP__"#
s#^proxyPort = 443#proxyPort = 9443#
# 2. Sizes that are arguments, not Kubernetes resources.
s#shared_buffers=[12]GB#shared_buffers=256MB#
s#effective_cache_size=[35]GB#effective_cache_size=768MB#
s#maintenance_work_mem=512MB#maintenance_work_mem=128MB#
s#work_mem=32MB#work_mem=16MB#
s#max_connections=300#max_connections=150#
s#max_slot_wal_keep_size=5GB#max_slot_wal_keep_size=1GB#
s#retention.size=15GB#retention.size=3GB#
s#-Xmx2g#-Xmx1g#

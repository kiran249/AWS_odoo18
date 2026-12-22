# Odoo 18 UAT environment

Everything needed to build and run the Odoo UAT environment on DigitalOcean:
12 Droplets, a self-hosted Kubernetes cluster, and the release pipeline for the
custom modules. Planned for 50 concurrent connections.

1. [Architecture](#1-architecture)
2. [Servers](#2-servers)
3. [What is in this repository](#3-what-is-in-this-repository)
4. [Pods and resources](#4-pods-and-resources)
5. [Installation, step by step](#5-installation-step-by-step)
6. [Addresses and passwords](#6-addresses-and-passwords)
7. [Release a custom module](#7-release-a-custom-module)
8. [Roll back and restore](#8-roll-back-and-restore)
9. [Backup](#9-backup)
10. [Daily operation](#10-daily-operation)
11. [Troubleshooting](#11-troubleshooting)
12. [Choices made where the design was open](#12-choices-made-where-the-design-was-open)

---

## 1. Architecture

```mermaid
flowchart TB
    users["Users (browser)"] -->|HTTPS| lb["UAT-LB-01<br/>Load balancer"]
    admins["Administrators"] -->|WireGuard| vpn["UAT-VPN-01<br/>VPN"]
    azure["Azure DevOps<br/>Custom module code"] --> jenkins

    subgraph k8s["Kubernetes cluster: 3 control plane + 3 worker nodes"]
        odoo["Odoo (2 pods)"] --> pg[("PostgreSQL<br/>primary")]
        pg -->|replication| replica[("PostgreSQL<br/>read replica")]
        metabase["Metabase"] -->|reports| replica
        keycloak["Keycloak"]
        wso2["WSO2 API Manager"]
        mon["Prometheus, Grafana"]
    end

    subgraph admin["Admin tools"]
        jenkins["UAT-JENKINS-01"] -->|push image| harbor["UAT-HARBOR-01"]
        rancher["UAT-RANCHER-01"]
        backup["UAT-BACKUP-01"]
    end

    lb --> k8s
    vpn --> admin
    jenkins -->|deploy| k8s
    harbor -->|pull image| k8s
    rancher -->|manage| k8s
    k8s -->|modules, databases, filestore| backup
```

- **Users** reach the applications only through the load balancer. It ends
  HTTPS and forwards to the NGINX ingress on the three workers.
- **Administrators** connect to the VPN first. Jenkins, Harbor, Rancher, the
  backup server, Grafana and the Keycloak and WSO2 consoles answer only there.
- **All application pods run on the workers.** The control plane nodes run only
  Kubernetes itself, and the cluster stays manageable with one of them down.

## 2. Servers

Operating system: Ubuntu 24.04 LTS, all in the same region and VPC.

| Server | Role | Droplet (DigitalOcean size) | vCPU | RAM GiB | SSD GiB | Block storage GiB |
|---|---|---|--:|--:|--:|--:|
| UAT-VPN-01 | VPN | Basic Regular (`s-1vcpu-2gb`) | 1 | 2 | 50 | – |
| UAT-LB-01 | Load balancer | Basic Regular (`s-2vcpu-4gb`) | 2 | 4 | 80 | – |
| UAT-K8S-CP01 | Control plane | Basic Regular (`s-2vcpu-4gb`) | 2 | 4 | 80 | – |
| UAT-K8S-CP02 | Control plane | Basic Regular (`s-2vcpu-4gb`) | 2 | 4 | 80 | – |
| UAT-K8S-CP03 | Control plane | Basic Regular (`s-2vcpu-4gb`) | 2 | 4 | 80 | – |
| UAT-K8S-WK01 | Worker | General Purpose (`g-8vcpu-32gb`) | 8 | 32 | 100 | 250 |
| UAT-K8S-WK02 | Worker | General Purpose (`g-8vcpu-32gb`) | 8 | 32 | 100 | 250 |
| UAT-K8S-WK03 | Worker | General Purpose (`g-8vcpu-32gb`) | 8 | 32 | 100 | 250 |
| UAT-RANCHER-01 | Rancher | Basic Regular (`s-4vcpu-8gb`) | 4 | 8 | 160 | – |
| UAT-JENKINS-01 | Jenkins | Basic Regular (`s-4vcpu-8gb`) | 4 | 8 | 160 | – |
| UAT-HARBOR-01 | Harbor registry | Basic Regular (`s-2vcpu-4gb`) | 2 | 4 | 80 | 250 |
| UAT-BACKUP-01 | Backup | Basic Regular (`s-2vcpu-4gb`) | 2 | 4 | 80 | 500 |
| **Total** | **12 Droplets** | | **45** | **138** | **1,150** | **1,500** |

UAT-K8S-CP03 is marked optional in the sizing sheet. Keep it: etcd needs 2 of 3
members, and with only two control plane nodes the loss of either one stops
cluster management.

## 3. What is in this repository

```
uat.env.example     Settings: domain, server addresses, versions. Copy to uat.env.

servers/            One install script per server
  certificate.sh      Checks and prepares the certificate files
  vpn.sh              UAT-VPN-01       WireGuard
  load-balancer.sh    UAT-LB-01        HAProxy (settings: haproxy.cfg)
  k8s-control-plane.sh  CP01-CP03      K3s server with etcd
  k8s-worker.sh       WK01-WK03        K3s agent + block storage
  backup.sh           UAT-BACKUP-01    NFS on the block storage volume
  harbor.sh           UAT-HARBOR-01    Harbor
  jenkins.sh          UAT-JENKINS-01   Jenkins, Docker, kubectl, Helm
  rancher.sh          UAT-RANCHER-01   Rancher
  lib.sh              Shared functions, not run directly

scripts/deploy.sh   Installs everything below into the cluster

k8s/                Kubernetes manifests, one folder per application
  helm/               Settings of Longhorn (storage) and the NGINX ingress
  odoo/               Odoo: 2 pods, filestore, odoo.conf, ingress
  postgres/           PostgreSQL primary and read replica
  metabase/           Metabase
  keycloak/           Keycloak and its realm "odoo"
  wso2/               WSO2 API Manager
  monitoring/         Prometheus, Grafana, exporters, alerts, dashboard
  backup/             Nightly backup
  jobs/               Templates the pipeline uses: module install, restore

custom-addons/      The Odoo custom modules
docker/Dockerfile   Image: Odoo 18 + custom modules
Jenkinsfile         Release pipeline
ci/                 The steps of the pipeline

docs/previous-single-server/   Documents of the earlier one-server setup.
                               They do not describe this environment.
```

## 4. Pods and resources

"Request" is reserved for the pod; "limit" is the most memory it may use. There
are no CPU limits, so a busy pod can use idle cores.

| Pod | Namespace | Number | CPU request | Memory request | Memory limit | Storage |
|---|---|--:|--:|--:|--:|--:|
| Odoo (5 workers each) | odoo18 | 2 | 2 | 4 Gi | 12 Gi | 60 Gi shared |
| PostgreSQL primary | odoo18 | 1 | 2 | 6 Gi | 12 Gi | 60 Gi |
| PostgreSQL replica | odoo18 | 1 | 1 | 4 Gi | 8 Gi | 60 Gi |
| WSO2 API Manager | odoo18 | 1 | 1 | 3 Gi | 4 Gi | – |
| Metabase | odoo18 | 1 | 0.5 | 2 Gi | 3 Gi | – |
| Keycloak | odoo18 | 1 | 0.5 | 1 Gi | 2 Gi | – |
| Prometheus | monitoring | 1 | 0.5 | 2 Gi | 4 Gi | 20 Gi |
| Grafana | monitoring | 1 | 0.2 | 0.5 Gi | 1 Gi | 5 Gi |
| Exporters | both | 4, and 1 per node | 0.1 | 0.2 Gi | 0.8 Gi | – |
| **Total on the workers** | | | **9.8** | **26.7 Gi** | **58.8 Gi** | **205 Gi** |

**It fits with one worker down.** Two workers have 16 vCPU and 64 GiB, of which
15 vCPU and 62 GiB are left after the part kept for the operating system. The
ingress (0.1 CPU per worker) and Longhorn (about 1 CPU per worker) come on top
of the table.

**Odoo for 50 users:** 2 pods x 5 workers = 10 worker processes, about 5 users
per process. The two pods run on different workers.

**Storage:** Longhorn joins the 250 GiB volumes of the workers and keeps two
copies of everything on two different workers, so 205 GiB of volumes use
410 GiB of the 750 GiB. The Odoo filestore is a shared volume (ReadWriteMany),
because Odoo runs on more than one worker.

---

## 5. Installation, step by step

Follow the steps in this order. Commands run as root on the server named in the
step, inside the folder of this repository.

### Step 1: Create the Droplets

1. In DigitalOcean create a **VPC** (for example `10.110.0.0/20`) and the
   12 Droplets from [section 2](#2-servers) in it, with Ubuntu 24.04 and your
   SSH key.
2. Create the block storage volumes and attach them: 250 GiB to each worker,
   250 GiB to UAT-HARBOR-01, 500 GiB to UAT-BACKUP-01. Choose **Manually format
   and mount**; the scripts do both.

### Step 2: Firewall

In DigitalOcean, **Networking → Firewalls**. Do this before installing anything:
the Droplets also have public addresses.

| Firewall | Droplets | Inbound rules |
|---|---|---|
| `uat-internal` | all 12 | All TCP, all UDP and ICMP from the VPC range only |
| `uat-lb` | UAT-LB-01 | TCP 80 and 443 from everywhere |
| `uat-vpn` | UAT-VPN-01 | UDP 51820 from everywhere |
| `uat-setup` | all 12 | TCP 22 from your own public address. **Delete it after step 6**; from then on use SSH over the VPN |

Outbound: allow everything.

### Step 3: DNS

Create these A records for `technobraingroup.com`. The suffix `-uat`
(`HOST_SUFFIX` in `uat.env`) keeps them apart from other environments.

| Name | Points to | For |
|---|---|---|
| `odoo-uat`, `metabase-uat`, `auth-uat`, `gateway-uat` | **public** address of UAT-LB-01 | Users and connected systems |
| `grafana-uat`, `apim-uat` | **private** address of UAT-LB-01 | Administrators (VPN) |
| `harbor-uat` | private address of UAT-HARBOR-01 | Administrators, Jenkins, workers |
| `jenkins-uat` | private address of UAT-JENKINS-01 | Administrators |
| `rancher-uat` | private address of UAT-RANCHER-01 | Administrators, cluster |

### Step 4: Certificate

The environment uses the existing certificate of `technobraingroup.com`. It must
be a **wildcard** certificate (`*.technobraingroup.com`). To check on Windows,
double-click `technobraingroup.com.cer` → **Details** → **Subject Alternative
Name**.

Three of the files are needed:

| File | Purpose |
|---|---|
| `technobraingroup.com.cer` | The certificate |
| `OV CA Bundle.crt` | Intermediate certificates of the authority |
| `technobraingroup.com.key` | The private key |

`Root R46` and `OV intermediate` are not needed: browsers and servers have the
root, and the bundle contains the intermediate.

**The `.key` file is a secret.** Never commit it (this repository is public),
e-mail it or put it in a chat. Copy it only to the servers in the next step.

### Step 5: Settings, and the repository on every server

On your computer:

```bash
cp uat.env.example uat.env
```

Fill in `uat.env`: domain, VPC range, the private address of each server and the
public address of UAT-VPN-01. Then copy this repository, including `uat.env`, to
`/root/uat` on every server.

On each server, work in that folder:

```bash
cd /root/uat
```

Each server script checks that it runs on the right server and stops if not.

**Certificate**, on UAT-LB-01, UAT-HARBOR-01 and UAT-RANCHER-01. Create the
folder on the server:

```bash
mkdir -m 700 -p /root/cert-files
```

From the certificate folder on your computer, copy the three files (PowerShell,
once per server):

```bash
scp technobraingroup.com.cer "OV CA Bundle.crt" technobraingroup.com.key root@<server>:/root/cert-files/
```

On the server, check them and create `/root/tls/fullchain.pem` and
`/root/tls/privkey.pem`:

```bash
./servers/certificate.sh /root/cert-files/technobraingroup.com.cer "/root/cert-files/OV CA Bundle.crt" /root/cert-files/technobraingroup.com.key
```

When it says `Certificate is ready`, remove the copies:

```bash
rm -r /root/cert-files
```

### Step 6: VPN (UAT-VPN-01)

```bash
./servers/vpn.sh
```

For each administrator:

```bash
./servers/vpn.sh add-client firstname
```

Save the printed settings as a file and import it in the
[WireGuard app](https://www.wireguard.com/install/). Connect, check that you can
SSH to a private address, then delete the `uat-setup` firewall.

### Step 7: Load balancer (UAT-LB-01)

```bash
./servers/load-balancer.sh
```

### Step 8: Control plane (CP01, then CP02, then CP03)

On UAT-K8S-CP01. At the end it prints the **token** for the other nodes:

```bash
./servers/k8s-control-plane.sh CP01
```

On UAT-K8S-CP02, and when that has finished, on UAT-K8S-CP03 with `CP03`:

```bash
K3S_TOKEN='<token>' ./servers/k8s-control-plane.sh CP02
```

### Step 9: Workers (WK01, WK02, WK03)

On each worker, with its own name:

```bash
K3S_TOKEN='<token>' ./servers/k8s-worker.sh WK01
```

Check on CP01 that all six nodes are `Ready`:

```bash
kubectl get nodes -o wide
```

### Step 10: Backup, Harbor and Jenkins servers

On UAT-BACKUP-01:

```bash
./servers/backup.sh
```

On UAT-HARBOR-01:

```bash
./servers/harbor.sh
```

On UAT-JENKINS-01:

```bash
./servers/jenkins.sh
```

In Harbor (`https://harbor-uat.technobraingroup.com`):

1. **Projects → New Project**: name `odoo`, private.
2. In that project, **Robot Accounts → New**: name `jenkins`, no expiry, with
   permission to push and pull repositories. Note its full name (it looks like
   `robot$odoo+jenkins`) and its secret.

### Step 11: Applications (from UAT-JENKINS-01)

Copy `/root/uat-kubeconfig.yaml` from CP01 to the same path on UAT-JENKINS-01.
Then, on UAT-JENKINS-01:

```bash
export KUBECONFIG=/root/uat-kubeconfig.yaml
```

```bash
HARBOR_USERNAME='robot$odoo+jenkins' HARBOR_PASSWORD='<secret>' ./scripts/deploy.sh
```

This installs Longhorn, the ingress and every application, creates all passwords
at random, and waits until everything runs. It is safe to run again: passwords,
data and the released Odoo version are kept. Use it for every later change in
`k8s/` or `uat.env`.

Odoo now runs **without** the custom modules. They arrive with the first release.

### Step 12: Jenkins, first release

1. Put this repository in **Azure DevOps**. `IMAGE_NAME` in the
   `Jenkinsfile` is already set to `harbor-uat.technobraingroup.com`.
2. Open `http://jenkins-uat.technobraingroup.com:8080`, unlock it, and install the
   plugins **Pipeline**, **Git**, **Credentials Binding** and **Timestamper**.
3. **Manage Jenkins → Credentials**, add:

   | ID | Kind | Content |
   |---|---|---|
   | `azure-devops` | Username with password | Azure DevOps user and personal access token (Code: read) |
   | `harbor-robot` | Username with password | The robot account from step 10 |
   | `uat-kubeconfig` | Secret file | `/root/uat-kubeconfig.yaml` |

4. Create a **Pipeline** job → *Pipeline script from SCM* → Git → the Azure
   DevOps address, credential `azure-devops`, script path `Jenkinsfile`.
5. **Build Now** once. This run stops at *Validate modules* because no modules
   were chosen; it only makes Jenkins load the parameters.
6. **Build with Parameters**: `ACTION` = `INSTALL`, `MODULES` = the modules you
   want, `DATABASE` = the database name. A database that does not exist yet is
   created.
7. A new database has the login `admin` / `admin`. **Change that password
   immediately**: Odoo is open to the internet.

### Step 13: Rancher, Keycloak and Metabase

**Rancher.** On UAT-RANCHER-01:

```bash
./servers/rancher.sh
```

Log in, then **Cluster Management → Import Existing → Generic**, name it `uat`,
and run the `kubectl apply` command it shows on UAT-JENKINS-01.

**Keycloak.** At `https://auth-uat.technobraingroup.com/admin`, choose the realm `odoo`
and create the users. For the login button in Odoo, release the module
`tbip_keycloak_sso` (`ACTION` = `INSTALL`). What a user may do in Odoo is still
set in Odoo.

**Metabase.** At `https://metabase-uat.technobraingroup.com`, finish the setup wizard
right away (it is open to the internet), then add the database **from the
replica**:

| Field | Value |
|---|---|
| Type | PostgreSQL |
| Host, port | `postgres-replica`, `5432` |
| Database name | your Odoo database |
| User | `metabase` |
| Password | see [section 6](#6-addresses-and-passwords) |

### Step 14: Check

| Check | Expected |
|---|---|
| `kubectl get nodes` | 6 nodes `Ready` |
| `kubectl get pods -A -o wide` | All `Running` or `Completed`; application pods only on `wk01`–`wk03`; the two Odoo pods on different workers |
| `https://odoo-uat.technobraingroup.com` | Login page |
| `https://grafana-uat.technobraingroup.com` without VPN | Does not open |
| Grafana dashboard *Odoo stack overview* | Services up, replica streaming, 12 servers shown |
| Take a backup ([section 9](#9-backup)) | Ends with `BACKUP COMPLETE` |

---

## 6. Addresses and passwords

| Application | Address | Reachable from | User | Password in Secret |
|---|---|---|---|---|
| Odoo | `https://odoo-uat.technobraingroup.com` | Internet | your users | – |
| Metabase | `https://metabase-uat.technobraingroup.com` | Internet | set in the wizard | – |
| Keycloak login | `https://auth-uat.technobraingroup.com` | Internet | – | – |
| Keycloak console | `https://auth-uat.technobraingroup.com/admin` | VPN | `admin` | `odoo18/keycloak-secret` `KC_BOOTSTRAP_ADMIN_PASSWORD` |
| WSO2 API gateway | `https://gateway-uat.technobraingroup.com` | Internet | API tokens | – |
| WSO2 portals | `https://apim-uat.technobraingroup.com/publisher`, `/devportal`, `/admin`, `/carbon` | VPN | `admin` | `odoo18/wso2-secret` `WSO2_ADMIN_PASSWORD` |
| Grafana | `https://grafana-uat.technobraingroup.com` | VPN | `admin`, or Keycloak | `monitoring/grafana-secret` `GF_SECURITY_ADMIN_PASSWORD` |
| Jenkins | `http://jenkins-uat.technobraingroup.com:8080` | VPN | set at first login | – |
| Harbor | `https://harbor-uat.technobraingroup.com` | VPN | `admin` | file `/root/harbor-admin-password` on UAT-HARBOR-01 |
| Rancher | `https://rancher-uat.technobraingroup.com` | VPN | `admin` | printed by `servers/rancher.sh` |

Other passwords: Odoo master password in `odoo18/odoo-admin-secret`
(`ODOO_ADMIN_PASSWD`), Metabase's database user in `odoo18/metabase-secret`
(`MB_DB_PASS`).

To read a password, give the namespace, Secret and key from the table:

```bash
kubectl -n odoo18 get secret keycloak-secret -o jsonpath='{.data.KC_BOOTSTRAP_ADMIN_PASSWORD}' | base64 -d; echo
```

No password is stored in this repository.

## 7. Release a custom module

1. Change the module, raise `version` in its `__manifest__.py`, and push to
   Azure DevOps.
2. In Jenkins, **Build with Parameters**:

   | Parameter | Value |
   |---|---|
   | `ACTION` | `UPGRADE` for a changed module, `INSTALL` for a new one |
   | `MODULES` | Module names, separated by commas |
   | `DATABASE` | The Odoo database |

What the pipeline does:

| Stage | What happens |
|---|---|
| Check, Validate modules | Tools and cluster are reachable; the modules exist and their manifests are valid |
| Build image | Odoo 18 + `custom-addons/`, with its own version number `18.0.<build>` |
| Push to Harbor | The image is stored in Harbor |
| Backup | Databases, filestore and modules are saved **before** anything changes |
| Install / upgrade modules | A Job runs the installation in the database with the new image |
| Deploy | The Odoo pods are replaced one after the other, without downtime |

If a stage fails, the next ones do not run and Odoo keeps running the previous
image. If *Install / upgrade modules* failed, the database can be partly
changed: restore the backup of that build.

## 8. Roll back and restore

| Situation | `ACTION` | Other parameters |
|---|---|---|
| The new code is bad, the database is fine | `ROLLBACK` | `VERSION` = the earlier image version, e.g. `18.0.41` |
| The database must go back too | `RESTORE` | `RESTORE_BACKUP`, `VERSION`, `DATABASE` |

A rollback changes only the image, **not the database**. If the release changed
the database (new fields, changed data), use `RESTORE`.

For a restore, find the backup and its version on UAT-BACKUP-01:

```bash
ls /backup
```

```bash
cat /backup/<folder>/version.txt
```

Use the folder name as `RESTORE_BACKUP` and the version as `VERSION`. The backup
of build 42 is called `<date>-<time>-odoo-backup-before-build-42`.

A restore first takes a new backup, then stops Odoo, replaces the database and
its filestore **together**, and starts Odoo with that version. Everything entered
in Odoo after the backup is lost. Other databases are not touched.

## 9. Backup

A backup runs every night at 20:00 UTC and before every pipeline run. Each run is
one folder in `/backup` on UAT-BACKUP-01:

| File | Content |
|---|---|
| `<database>.dump` | One per database: Odoo, Keycloak, Metabase, WSO2 |
| `globals.sql` | PostgreSQL users |
| `filestore.tar.gz` | Attachments |
| `custom-addons.tar.gz` | Custom modules of the running release |
| `version.txt` | Image version of the running release |

**Retention** has to be decided on the size of the backups. It is set to 7 days
(`BACKUP_KEEP_DAYS` in `uat.env`). After the first backups, look at the size of
one folder (`du -sh /backup/*`), calculate the number of days that fit in
500 GiB (pipeline runs add folders too), change the value and run
`scripts/deploy.sh`.

Take a backup now:

```bash
kubectl -n odoo18 create job odoo-backup-manual-$(date +%s) --from=cronjob/odoo-backup
```

## 10. Daily operation

| Task | How |
|---|---|
| Pods and their workers | `kubectl get pods -A -o wide`, or Rancher |
| Odoo log | `kubectl -n odoo18 logs deploy/odoo -f` |
| Restart Odoo without downtime | `kubectl -n odoo18 rollout restart deploy/odoo` |
| CPU and memory now | `kubectl top nodes`, `kubectl top pods -A` |
| Active alerts | Grafana dashboard. Rules: `k8s/monitoring/alerts.yml`. They are shown there but **not sent** by e-mail |
| Storage (Longhorn) console | `kubectl -n longhorn-system port-forward svc/longhorn-frontend 8000:80`, then `http://localhost:8000` |
| Change a setting | Edit `k8s/` or `uat.env`, run `./scripts/deploy.sh` |
| See the manifests without applying them | `./scripts/deploy.sh --render` |
| Renew the certificate | Run `certificate.sh` with the new files (step 5), then `load-balancer.sh`, `harbor.sh` and `rancher.sh` again on their servers |
| Maintenance on a worker | `kubectl drain uat-k8s-wk01 --ignore-daemonsets --delete-emptydir-data`, afterwards `kubectl uncordon uat-k8s-wk01` |
| Remove a VPN client | Delete its `[Peer]` block in `/etc/wireguard/wg0.conf`, then `systemctl restart wg-quick@wg0` |

**What happens when a server fails**

| Server | Effect |
|---|---|
| One worker | The other Odoo pod keeps serving. Pods from the lost worker start on the other two after a few minutes; if PostgreSQL was there, Odoo waits for it |
| One control plane node | None |
| UAT-LB-01 | Users cannot reach Odoo until it is back. Single server by design |
| UAT-VPN-01 | Administrators have no access until it is back. Users are not affected |
| Jenkins, Harbor, Rancher or Backup | No releases, images, console or backups until it is back. Users are not affected, but without Harbor a pod cannot start on a worker that does not have the image yet |

## 11. Troubleshooting

| Problem | Look at |
|---|---|
| Pod stays `Pending` | `kubectl describe pod <pod> -n <namespace>`: not enough CPU or memory, or a volume that is not ready |
| `ImagePullBackOff` for Odoo | Run `scripts/deploy.sh` again with `HARBOR_USERNAME` and `HARBOR_PASSWORD`; check from a worker that `https://harbor-uat.technobraingroup.com` opens |
| `ImagePullBackOff` for other images, "too many requests" | Docker Hub limits anonymous downloads. Wait an hour; Kubernetes retries by itself |
| 503 from the load balancer | No worker answers: `kubectl -n nginx-ingress get pods` |
| 502 for one application | That pod is not ready: `kubectl -n odoo18 get pods` |
| 403 for Grafana, `/admin` or the WSO2 portals | You are not on the VPN, or the name points to the public address |
| Replica does not follow | `kubectl -n odoo18 logs deploy/postgres-replica`. If it was off for too long, delete the Deployment and the PersistentVolumeClaim, both named `postgres-replica`, and run `scripts/deploy.sh`: it copies the primary again. Delete the old volume in the Longhorn console afterwards |
| Backup fails at `mount` | On UAT-BACKUP-01: `exportfs -v` must show the three workers |

## 12. Choices made where the design was open

The technical document describes what is needed; for these points it does not name
a product or value:

| Point | Choice | Why |
|---|---|---|
| Kubernetes distribution | K3s with embedded etcd | Runs all control plane parts on 4 GiB nodes, and Rancher supports it |
| Shared storage for the filestore | Longhorn on the workers' block storage | Gives ReadWriteMany and survives the loss of a worker without an extra server |
| Load balancer, VPN | HAProxy, WireGuard | Standard, small, no licence |
| Backup transport | NFS, open to the workers only | No keys or extra software needed in the cluster |
| Metabase open to users | Yes, with its own login | Odoo shows Metabase dashboards inside its pages. To close it, remove `metabase` from `public_host` in `servers/haproxy.cfg` and point its DNS record to the private address |
| Metabase's own settings | On the PostgreSQL primary | The replica is read-only. All **reports** use the replica |
| PostgreSQL failover | None: if the primary's worker fails, the primary starts again on another worker | The replica is for reports, as designed |
| Traffic inside the VPC | HTTP between load balancer and workers | HTTPS ends at the load balancer; the VPC is private |

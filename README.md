# Odoo 18 UAT environment

This repository builds and runs the Odoo **UAT** (user acceptance test)
environment on DigitalOcean: 12 servers, planned for 50 users at the same time.

It also contains a **small test environment on AWS**: the same 12 servers in a
small size, for 2-3 users, opened by IP address without a domain. See
[AWS test environment](#aws-test-environment).

## Where do I start?

| I want to… | Go to |
|---|---|
| **Set up the small test environment on AWS** | [AWS test environment](#aws-test-environment) |
| Understand the environment | [1. Overview](#1-overview) |
| Install it for the first time | [3. Installation](#3-installation) |
| Open an application or find a password | [4. Addresses and passwords](#4-addresses-and-passwords) |
| Bring a changed module to UAT | [5. Release a module](#5-release-a-module) |
| Undo a release or restore data | [6. Roll back and restore](#6-roll-back-and-restore) |
| Take or check a backup | [7. Backup](#7-backup) |
| Look at logs, restart, renew the certificate | [8. Daily operation](#8-daily-operation) |
| Fix a problem | [9. Troubleshooting](#9-troubleshooting) |

For reference: [2. Servers](#2-servers) ·
[10. Pods and resources](#10-pods-and-resources) ·
[11. Files in this repository](#11-files-in-this-repository) ·
[12. Choices made where the design was open](#12-choices-made-where-the-design-was-open)

---

## AWS test environment

This section is only about AWS. Sections 1 to 12 describe UAT on DigitalOcean.

| Server | Number | AWS type | RAM GiB |
|---|--:|---|--:|
| VPN, load balancer, backup | 3 | `t3.micro` | 1 |
| Kubernetes control plane | 3 | `t3.small` | 2 |
| Kubernetes workers | 3 | `m7i-flex.large` | 8 |
| Rancher | 1 | `c7i-flex.large` | 4 |
| Jenkins, Harbor | 2 | `t3.small` | 2 |

> **Cost:** about 0.51 USD per hour while all 12 servers run (about 405 USD per
> month non-stop, an estimate for US East). 100 USD of free credits last about a
> week non-stop. Stop the servers when you do not use them.

**Step 1: Check the limit.** AWS console → **Service Quotas → Amazon EC2 →
Running On-Demand Standard instances**. You need **24 vCPU** or more; if it is
less, request 32.

**Step 2: Create the servers.**

1. **EC2 → Key pairs**: create `odoo-test` in the format `.pem`.
2. **CloudFormation → Create stack**: upload
   [aws-test/servers.yaml](aws-test/servers.yaml) and name the stack `odoo-test`.
   Enter the key pair, your own IP address with `/32`
   (<https://checkip.amazonaws.com>) and any zone.
3. Wait for `CREATE_COMPLETE`. The tab **Outputs** shows the two public addresses.

**Step 3: Install everything.** On your computer, copy the key to the VPN server:

```bash
scp -i odoo-test.pem odoo-test.pem ubuntu@<VpnPublicIp>:key.pem
```

Connect to it:

```bash
ssh -i odoo-test.pem ubuntu@<VpnPublicIp>
```

On the VPN server, one after the other:

```bash
git clone --depth 1 https://github.com/kiran249/AWS_odoo18.git
```

```bash
cd AWS_odoo18
```

```bash
./aws-test/install.sh ~/key.pem
```

At the end it prints all addresses and passwords. After an error, correct the
cause and run the same command again.

**Step 4: Open the applications.** The browser warns once per address, because
the certificate is self-made.

| Application | Address |
|---|---|
| Odoo | `https://<LoadBalancerPublicIp>` |
| Metabase | `https://<LoadBalancerPublicIp>:3000` |
| Keycloak login | `https://<LoadBalancerPublicIp>:8443` |
| WSO2 gateway | `https://<LoadBalancerPublicIp>:8243` |
| Grafana (VPN) | `https://10.20.0.11:3001` |
| Keycloak console (VPN) | `https://10.20.0.11:8443/admin` |
| WSO2 portals (VPN) | `https://10.20.0.11:9443/publisher` |
| Harbor (VPN) | `https://10.20.1.33` |
| Rancher (VPN) | `https://10.20.1.31` |
| Jenkins (VPN) | `http://10.20.1.32:8080` |

**No custom modules are installed.** They are listed in Odoo under **Apps**;
install the ones you want.

The VPN connection, the first login to Rancher and Jenkins, stopping, starting and
deleting the servers are in [aws-test/README.md](aws-test/README.md).

---

## 1. Overview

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

In short:

- **Users** open Odoo in the browser. They reach it only through the load
  balancer.
- **Administrators** connect to the VPN first. Jenkins, Harbor, Rancher, Grafana
  and the admin consoles open only there.
- **Applications** run on the three workers. If one worker fails, the other two
  can carry all of them.
- **New module code** goes from Azure DevOps to Jenkins, which builds it, takes a
  backup and releases it.

**What each part does**

| Part | Purpose |
|---|---|
| Odoo | The application the users work in |
| PostgreSQL primary | The database |
| PostgreSQL replica | A live, read-only copy of the database, so that reports do not slow Odoo down |
| Metabase | Reports; reads from the replica |
| Keycloak | Central login |
| WSO2 API Manager | Connects other systems to Odoo |
| Prometheus, Grafana | Monitoring: collects figures, shows them on a dashboard |
| Jenkins | Builds and releases the custom modules |
| Harbor | Stores the built Odoo images |
| Rancher | Web console for the cluster |

**Words used in this document**

| Word | Meaning |
|---|---|
| Droplet | A server at DigitalOcean |
| VPC, private address | The internal network of the servers, and a server's address in it (`10.…`) |
| Cluster | The six Kubernetes servers that together run the applications |
| Control plane (CP), worker (WK) | CP servers manage the cluster; WK servers run the applications |
| Pod | One running copy of an application in the cluster |
| Image | A packaged version of Odoo with the custom modules, e.g. `18.0.42` |
| Ingress | The entrance of the cluster: sends each address to the right application |
| Filestore | The files attached in Odoo (documents, pictures) |
| Secret | Where the cluster keeps a password |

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

---

## 3. Installation

Do the 14 steps **in this order**. Each step says **where** to run it and how to
**check** it. If a check fails, stop there and see
[9. Troubleshooting](#9-troubleshooting).

| Steps | Result |
|---|---|
| 1–3 | Servers, firewall and names exist |
| 4–5 | Settings and certificate are on the servers |
| 6–7 | VPN and load balancer run |
| 8–10 | Cluster, backup, Harbor and Jenkins run |
| 11–13 | Applications run, first modules are installed |
| 14 | Everything is checked |

**What you need before you start**

- [ ] A DigitalOcean account that may create 12 Droplets of the sizes in
      [2. Servers](#2-servers)
- [ ] An SSH key on your computer, added to DigitalOcean
- [ ] Access to the DNS settings of `technobraingroup.com`
- [ ] The certificate files `technobraingroup.com.cer`, `OV CA Bundle.crt` and
      `technobraingroup.com.key`
- [ ] The certificate is a **wildcard**: in Windows, double-click
      `technobraingroup.com.cer` → **Details** → **Subject Alternative Name**. It
      must show `*.technobraingroup.com`. If not, get a wildcard certificate first
- [ ] An Azure DevOps project for the code

**How to read the commands**

- *Your computer* means PowerShell, in the folder of this repository.
- A server name means: connect to it with `ssh root@<address>` and run the
  command in `/root/uat`.
- Replace everything in `<…>`, including the brackets.
- Until step 6 use the **public** address of a server; after it the **private**
  one, with the VPN connected.
- All `servers/` scripts can be run again. If one stops with `ERROR`, correct
  what it says and run it again.

### Step 1: Create the servers

**Where:** DigitalOcean website

1. Create a **VPC**, for example `10.110.0.0/20`.
2. Create the 12 Droplets from [2. Servers](#2-servers): all in the same region
   and in this VPC, Ubuntu 24.04, with your SSH key.
3. Create five block storage volumes and attach them. Choose **Manually format
   and mount**; the scripts do that later.

   | Server | Volume |
   |---|--:|
   | UAT-K8S-WK01, WK02, WK03 | 250 GiB each |
   | UAT-HARBOR-01 | 250 GiB |
   | UAT-BACKUP-01 | 500 GiB |

**Check:** 12 Droplets are running. Note the public and private address of each.

### Step 2: Firewall

**Where:** DigitalOcean website, **Networking → Firewalls**

Do this before you install anything, because the servers can be reached from the
internet. Create four firewalls:

| Firewall | Droplets | Allow inbound |
|---|---|---|
| `uat-internal` | all 12 | All TCP, all UDP and ICMP, only from the VPC range |
| `uat-lb` | UAT-LB-01 | TCP 80 and 443 from everywhere |
| `uat-vpn` | UAT-VPN-01 | UDP 51820 from everywhere |
| `uat-setup` | all 12 | TCP 22 from your own public address. **Temporary: delete it in step 6** |

Outbound: allow everything.

**Check:** `ssh root@<public address>` works for one of the servers.

### Step 3: DNS names

**Where:** DNS settings of `technobraingroup.com`

Create these nine **A records**:

| Name | Address to enter |
|---|---|
| `odoo-uat` | **public** address of UAT-LB-01 |
| `metabase-uat` | **public** address of UAT-LB-01 |
| `auth-uat` | **public** address of UAT-LB-01 |
| `gateway-uat` | **public** address of UAT-LB-01 |
| `grafana-uat` | **private** address of UAT-LB-01 |
| `apim-uat` | **private** address of UAT-LB-01 |
| `harbor-uat` | **private** address of UAT-HARBOR-01 |
| `jenkins-uat` | **private** address of UAT-JENKINS-01 |
| `rancher-uat` | **private** address of UAT-RANCHER-01 |

**Check** on your computer. It must show the public address of UAT-LB-01:

```bash
nslookup odoo-uat.technobraingroup.com
```

### Step 4: Settings, and copy the repository to the servers

**Where:** your computer

Create the settings file:

```bash
cp uat.env.example uat.env
```

Open `uat.env` and fill in:

| Setting | Value |
|---|---|
| `VPC_CIDR` | The range of your VPC |
| `VPN_IP` … `BACKUP_IP` | The **private** address of each server |
| `VPN_PUBLIC_IP` | The **public** address of UAT-VPN-01 |

Leave the other settings as they are.

Pack the repository together with `uat.env`:

```bash
tar -czf ../uat.tar.gz --exclude=.git .
```

Then run the next two commands **once for each of the 12 servers**. The first
copies the package:

```bash
scp ../uat.tar.gz root@<public address>:/root/
```

The second unpacks it to `/root/uat`:

```bash
ssh root@<public address> "mkdir -p /root/uat && tar -xzf /root/uat.tar.gz -C /root/uat && chmod +x /root/uat/servers/*.sh /root/uat/scripts/*.sh"
```

**Check:** `ls /root/uat` on a server shows `servers`, `scripts`, `k8s` and more.

If you change `uat.env` or a file later, copy it to the servers again the same way.

### Step 5: Certificate

**Where:** UAT-LB-01, UAT-HARBOR-01 and UAT-RANCHER-01. Do all four parts on
**each** of the three.

> **The `.key` file is a secret.** Never put it in git, an e-mail or a chat.

1. On the server, create a folder:

   ```bash
   mkdir -m 700 -p /root/cert-files
   ```

2. On your computer, in the folder **with the certificate files**, copy the three
   files. The files *Root R46* and *OV intermediate* are not needed.

   ```bash
   scp technobraingroup.com.cer "OV CA Bundle.crt" technobraingroup.com.key root@<public address>:/root/cert-files/
   ```

3. On the server, check and install them:

   ```bash
   cd /root/uat
   ```

   ```bash
   ./servers/certificate.sh /root/cert-files/technobraingroup.com.cer "/root/cert-files/OV CA Bundle.crt" /root/cert-files/technobraingroup.com.key
   ```

4. When it says `Certificate is ready`, delete the copies:

   ```bash
   rm -r /root/cert-files
   ```

**Check:** all three servers said `Certificate is ready`.

### Step 6: VPN

**Where:** UAT-VPN-01, in `/root/uat`

Install the VPN:

```bash
./servers/vpn.sh
```

Create access for each administrator, starting with yourself:

```bash
./servers/vpn.sh add-client <name>
```

It prints the person's settings. Then, on that person's computer:

1. Install the [WireGuard app](https://www.wireguard.com/install/).
2. Save the printed settings as `uat.conf`, import the file and choose
   **Activate**. The file is a secret: one per person, never shared.

**Check:** with the VPN active, `ssh root@<private address>` works for another
server, for example UAT-LB-01.

**Only when this works, delete the firewall `uat-setup`** from step 2. From now
on, use the private addresses.

### Step 7: Load balancer

**Where:** UAT-LB-01, in `/root/uat`

```bash
./servers/load-balancer.sh
```

**Check:** it ends with `Done`. Odoo does not open yet; that is normal until
step 11.

### Step 8: Control plane

**Where:** first UAT-K8S-CP01, then CP02, then CP03. Wait until one has finished
before you start the next.

On UAT-K8S-CP01:

```bash
./servers/k8s-control-plane.sh CP01
```

At the end it prints a **token**. Keep it: the other five cluster servers need
it. It is a secret.

On UAT-K8S-CP02:

```bash
K3S_TOKEN='<token>' ./servers/k8s-control-plane.sh CP02
```

On UAT-K8S-CP03:

```bash
K3S_TOKEN='<token>' ./servers/k8s-control-plane.sh CP03
```

**Check:** the list at the end shows three servers with `Ready`.

### Step 9: Workers

On UAT-K8S-WK01:

```bash
K3S_TOKEN='<token>' ./servers/k8s-worker.sh WK01
```

On UAT-K8S-WK02:

```bash
K3S_TOKEN='<token>' ./servers/k8s-worker.sh WK02
```

On UAT-K8S-WK03:

```bash
K3S_TOKEN='<token>' ./servers/k8s-worker.sh WK03
```

**Check** on UAT-K8S-CP01. It must show **six** servers with `Ready`:

```bash
kubectl get nodes
```

### Step 10: Backup, Harbor and Jenkins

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

Now give Jenkins access to Harbor:

1. Show Harbor's password on UAT-HARBOR-01:

   ```bash
   cat /root/harbor-admin-password
   ```

2. Open `https://harbor-uat.technobraingroup.com` and log in as `admin`.
3. **Projects → New Project**: name `odoo`, private.
4. Open the project → **Robot Accounts → New**: name `jenkins`, no expiry,
   permission to push and pull repositories.
5. Note its **full name** (like `robot$odoo+jenkins`) and its **secret**. Harbor
   shows the secret only once; steps 11 and 12 need both.

**Check:** the project `odoo` and its robot account exist.

### Step 11: Install the applications

Jenkins needs the access file of the cluster. On your computer, fetch it from
CP01:

```bash
scp root@<private address of CP01>:/root/uat-kubeconfig.yaml .
```

Copy it to UAT-JENKINS-01:

```bash
scp uat-kubeconfig.yaml root@<private address of UAT-JENKINS-01>:/root/
```

Keep the file on your computer until step 12, then delete it: it gives full
access to the cluster.

**Now on UAT-JENKINS-01**, in `/root/uat`:

```bash
export KUBECONFIG=/root/uat-kubeconfig.yaml
```

```bash
HARBOR_USERNAME='<full name of the robot>' HARBOR_PASSWORD='<secret of the robot>' ./scripts/deploy.sh
```

Keep the single quotes. This installs storage, the ingress and all applications
and creates all passwords. The first time takes 10 to 20 minutes or more.

**Check:** it ends with `Done`, and `https://odoo-uat.technobraingroup.com` opens.
Odoo still runs **without** your custom modules; they come in the next step.

### Step 12: Jenkins and the first release

1. In **Azure DevOps**, create a repository and push this code to it.
2. Show the first Jenkins password on UAT-JENKINS-01:

   ```bash
   cat /var/lib/jenkins/secrets/initialAdminPassword
   ```

3. Open `http://jenkins-uat.technobraingroup.com:8080`, enter the password and
   install the plugins **Pipeline**, **Git**, **Credentials Binding** and
   **Timestamper**.
4. **Manage Jenkins → Credentials**: add these three. The IDs must be exactly as
   shown.

   | ID | Kind | Content |
   |---|---|---|
   | `azure-devops` | Username with password | Azure DevOps user and personal access token (Code: read) |
   | `harbor-robot` | Username with password | Robot name and secret from step 10 |
   | `uat-kubeconfig` | Secret file | The file `uat-kubeconfig.yaml` from step 11 |

5. **New Item → Pipeline**. Choose *Pipeline script from SCM* → Git, and enter
   the Azure DevOps address, the credential `azure-devops`, your branch and the
   script path `Jenkinsfile`.
6. Choose **Build Now** once. **This run fails at *Validate modules*, and that is
   expected**: it only makes Jenkins load the input fields.
7. Choose **Build with Parameters**:

   | Field | Value |
   |---|---|
   | `ACTION` | `INSTALL` |
   | `MODULES` | The modules you want, separated by commas |
   | `DATABASE` | Name of the Odoo database. It is created if it does not exist |

**Check:** the run is green, and Odoo shows the modules.

> **Change the Odoo password now.** A new database has the login `admin` with the
> password `admin`, and Odoo is open to the internet.

### Step 13: Metabase, Keycloak and Rancher

**Metabase: do this first.** Until its setup is finished, anyone on the internet
can open it.

1. Show the password of its database user on UAT-K8S-CP01:

   ```bash
   kubectl -n odoo18 get secret metabase-secret -o jsonpath='{.data.MB_DB_PASS}' | base64 -d; echo
   ```

2. Open `https://metabase-uat.technobraingroup.com`, create the administrator and
   add the database:

   | Field | Value |
   |---|---|
   | Type | PostgreSQL |
   | Host | `postgres-replica` |
   | Port | `5432` |
   | Database name | Your Odoo database |
   | User | `metabase` |
   | Password | From point 1 |

**Keycloak**

1. The console opens only from the private network, but `auth-uat` points to the
   public address. So on **your computer**, add this line to the hosts file. On
   Windows, open Notepad with **Run as administrator** and open
   `C:\Windows\System32\drivers\etc\hosts`:

   ```
   <private address of UAT-LB-01>  auth-uat.technobraingroup.com
   ```

   Every Keycloak administrator needs this line. With it, the Keycloak login on
   that computer works only while the VPN is active.
2. With the VPN active, open `https://auth-uat.technobraingroup.com/admin`. User
   `admin`; password: see [4. Addresses and passwords](#4-addresses-and-passwords).
3. Choose the realm `odoo` and create the users.
4. For the login button in Odoo, release the module `tbip_keycloak_sso` as in
   step 12, point 7. What a user may do in Odoo is still set in Odoo.

**Rancher**

1. On UAT-RANCHER-01:

   ```bash
   ./servers/rancher.sh
   ```

2. At the end it prints a command that shows the first password. Run it.
3. Open `https://rancher-uat.technobraingroup.com` and log in as `admin`.
4. **Cluster Management → Import Existing → Generic**, name `uat`. Run the
   `kubectl apply` command it shows on UAT-K8S-CP01.

**Check:** Rancher shows the cluster `uat` as *Active*.

### Step 14: Final check

Run the commands on UAT-K8S-CP01.

| Check | Expected |
|---|---|
| `kubectl get nodes` | 6 servers `Ready` |
| `kubectl get pods -A -o wide` | All `Running` or `Completed`; the two Odoo pods on different workers |
| Open `https://odoo-uat.technobraingroup.com` | Login page |
| Open `https://grafana-uat.technobraingroup.com` **without** VPN | Does not open |
| The same **with** VPN | Login page. The dashboard *Odoo stack overview* shows the services up and 12 servers |
| Take a backup ([7. Backup](#7-backup)) | `BACKUP COMPLETE` |

The installation is finished.

---

## 4. Addresses and passwords

All addresses end in `-uat.technobraingroup.com`.

**Open to users**

| Application | Address | Login |
|---|---|---|
| Odoo | `https://odoo-uat.technobraingroup.com` | Each user's own |
| Metabase | `https://metabase-uat.technobraingroup.com` | Created in step 13 |
| Keycloak login page | `https://auth-uat.technobraingroup.com` | Opened by the applications |
| WSO2 gateway | `https://gateway-uat.technobraingroup.com` | For connected systems, with a token |

**Only with the VPN.** The user is `admin` everywhere.

| Application | Address | Where the password is |
|---|---|---|
| Grafana | `https://grafana-uat.technobraingroup.com` | Command 1 |
| Keycloak console | `https://auth-uat.technobraingroup.com/admin`. Needs the hosts line of [step 13](#step-13-metabase-keycloak-and-rancher) | Command 2 |
| WSO2 portals | `https://apim-uat.technobraingroup.com/publisher`, also `/devportal`, `/admin`, `/carbon` | Command 3 |
| Harbor | `https://harbor-uat.technobraingroup.com` | On UAT-HARBOR-01: `cat /root/harbor-admin-password` |
| Jenkins | `http://jenkins-uat.technobraingroup.com:8080` | Set at the first login |
| Rancher | `https://rancher-uat.technobraingroup.com` | Set at the first login |

Run the commands on UAT-K8S-CP01.

1. Grafana:

   ```bash
   kubectl -n monitoring get secret grafana-secret -o jsonpath='{.data.GF_SECURITY_ADMIN_PASSWORD}' | base64 -d; echo
   ```

2. Keycloak:

   ```bash
   kubectl -n odoo18 get secret keycloak-secret -o jsonpath='{.data.KC_BOOTSTRAP_ADMIN_PASSWORD}' | base64 -d; echo
   ```

3. WSO2:

   ```bash
   kubectl -n odoo18 get secret wso2-secret -o jsonpath='{.data.WSO2_ADMIN_PASSWORD}' | base64 -d; echo
   ```

4. Odoo master password (Odoo's database manager):

   ```bash
   kubectl -n odoo18 get secret odoo-admin-secret -o jsonpath='{.data.ODOO_ADMIN_PASSWD}' | base64 -d; echo
   ```

No password is stored in this repository.

## 5. Release a module

1. Change the module and raise `version` in its `__manifest__.py`.
2. Push the change to Azure DevOps.
3. In Jenkins, open the job and choose **Build with Parameters**:

   | Field | Value |
   |---|---|
   | `ACTION` | `UPGRADE` for a changed module, `INSTALL` for a new one |
   | `MODULES` | Module names, separated by commas |
   | `DATABASE` | The Odoo database |

4. Wait until the run is green, then test the change in Odoo.

Jenkins does the rest:

| Stage | What happens |
|---|---|
| Check, Validate modules | Checks the connections and the modules |
| Build image, Push to Harbor | Packs Odoo and the modules as version `18.0.<build number>` and stores it |
| Backup | Saves databases, filestore and modules **before** anything changes |
| Install / upgrade modules | Updates the database |
| Deploy | Replaces the Odoo pods one after the other, so Odoo stays available |

**If a stage fails**, the next ones do not run and Odoo keeps the previous
version. Look at the log of the failed stage. If it was *Install / upgrade
modules*, the database can be partly changed: restore the backup of that run, as
in the next section.

## 6. Roll back and restore

**Which one do I need?**

| Situation | Use | Effect on data |
|---|---|---|
| The new code has an error, the data is fine | `ROLLBACK` | None |
| The release changed the database (new fields, changed data), or data is wrong | `RESTORE` | **Everything entered after the backup is lost** |

**Roll back**: in Jenkins, **Build with Parameters**:

| Field | Value |
|---|---|
| `ACTION` | `ROLLBACK` |
| `VERSION` | The earlier version, e.g. `18.0.41` (listed in Harbor) |

**Restore**

1. On UAT-BACKUP-01, list the backups. The one taken before build 42 is called
   `<date>-<time>-odoo-backup-before-build-42`.

   ```bash
   ls /backup
   ```

2. Show the Odoo version that belongs to it:

   ```bash
   cat /backup/<folder>/version.txt
   ```

3. In Jenkins, **Build with Parameters**:

   | Field | Value |
   |---|---|
   | `ACTION` | `RESTORE` |
   | `RESTORE_BACKUP` | The folder name from point 1 |
   | `VERSION` | The version from point 2, e.g. `18.0.41` |
   | `DATABASE` | The Odoo database to restore |

Jenkins first takes a new backup and then stops Odoo, so **users cannot work
during a restore**. It replaces the database and its filestore together and
starts Odoo again. Other databases are not touched.

## 7. Backup

Backups run **by themselves**: every night at 20:00 UTC and at every Jenkins
release, rollback and restore. They are kept for 7 days.

**Take a backup now**, on UAT-K8S-CP01:

```bash
kubectl -n odoo18 create job odoo-backup-manual --from=cronjob/odoo-backup
```

Wait until it is finished:

```bash
kubectl -n odoo18 wait --for=condition=complete job/odoo-backup-manual --timeout=1h
```

Check the result. The last lines must show `BACKUP COMPLETE`:

```bash
kubectl -n odoo18 logs job/odoo-backup-manual
```

Delete the job, so that the name is free for the next time. The backup stays:

```bash
kubectl -n odoo18 delete job odoo-backup-manual
```

**Where they are:** on UAT-BACKUP-01 in `/backup`, one folder per backup:

| File | Content |
|---|---|
| `<database>.dump` | One per database: Odoo, Keycloak, Metabase, WSO2 |
| `globals.sql` | Database users |
| `filestore.tar.gz` | Files attached in Odoo |
| `custom-addons.tar.gz` | The custom modules |
| `version.txt` | The Odoo version that was running |

**How long to keep them:** this still has to be decided. After the first backups,
look at their size on UAT-BACKUP-01:

```bash
du -sh /backup/*
```

Calculate how many fit in 500 GiB; every Jenkins run adds one too. Then set
`BACKUP_KEEP_DAYS` in `uat.env` and [apply it](#change-a-setting).

## 8. Daily operation

Run the `kubectl` commands on UAT-K8S-CP01.

| I want to… | Do this |
|---|---|
| See all pods and their workers | `kubectl get pods -A -o wide`, or open Rancher |
| Read the Odoo log | `kubectl -n odoo18 logs deploy/odoo -f` (Ctrl+C ends it) |
| Restart Odoo without downtime | `kubectl -n odoo18 rollout restart deploy/odoo` |
| See CPU and memory use | `kubectl top nodes`, `kubectl top pods -A` |
| See alerts | Grafana dashboard. Alerts are **not** sent by e-mail |
| Give someone VPN access | `./servers/vpn.sh add-client <name>` on UAT-VPN-01 |
| Remove VPN access | On UAT-VPN-01, delete the person's `[Peer]` block in `/etc/wireguard/wg0.conf`, then `systemctl restart wg-quick@wg0` |

### Change a setting

Edit `uat.env` or a file in `k8s/` in `/root/uat` on UAT-JENKINS-01, and make the
same change in your own copy. Then on UAT-JENKINS-01:

```bash
export KUBECONFIG=/root/uat-kubeconfig.yaml
```

```bash
./scripts/deploy.sh
```

Passwords, data and the released Odoo version are kept.

### Renew the certificate

1. Do step 5 again with the new files on the three servers.
2. Run `./servers/load-balancer.sh` on UAT-LB-01, `./servers/harbor.sh` on
   UAT-HARBOR-01 and `./servers/rancher.sh` on UAT-RANCHER-01.

### Maintenance on a worker

Move its pods to the other workers, on UAT-K8S-CP01:

```bash
kubectl drain uat-k8s-wk01 --ignore-daemonsets --delete-emptydir-data
```

After the maintenance, use it again:

```bash
kubectl uncordon uat-k8s-wk01
```

Do one worker at a time. If PostgreSQL runs on it, Odoo is interrupted briefly.

### Open the storage console (Longhorn)

On UAT-K8S-CP01, with its private address:

```bash
kubectl -n longhorn-system port-forward --address <private address of CP01> svc/longhorn-frontend 8000:80
```

With the VPN active, open `http://<private address of CP01>:8000`. The console has
no login, so end the command with Ctrl+C when you are finished.

### What happens when a server fails

| Server | Can users work? | What to expect |
|---|---|---|
| One worker | Yes, possibly after an interruption | Its pods start on the other workers after a few minutes. If PostgreSQL was there, Odoo waits for it |
| One control plane server | Yes | Nothing else changes |
| UAT-LB-01 | **No** | Until it is back; there is only one by design |
| UAT-VPN-01 | Yes | Administrators have no access |
| Jenkins, Rancher, Backup | Yes | No releases, console or backups |
| Harbor | Yes | No releases, and Odoo cannot start on a worker that does not have its image yet |

## 9. Troubleshooting

**Start here**, on UAT-K8S-CP01. It lists every pod; look for one that is not
`Running` or `Completed`:

```bash
kubectl get pods -A
```

Then ask why, with the namespace and pod name from that list:

```bash
kubectl -n <namespace> describe pod <pod>
```

```bash
kubectl -n <namespace> logs <pod>
```

| Problem | Cause and solution |
|---|---|
| A server script says `Wrong server?` | You are on another server, or its private address in `uat.env` is wrong |
| A server script says `Expected one attached block storage volume` | The volume of step 1 is not attached to this server |
| `certificate.sh` says the key does **not** belong to the certificate | The `.key` file is from another request. Find the right one or have the certificate reissued |
| `deploy.sh` says `kubectl cannot reach the cluster` | Run the `export KUBECONFIG=…` command of step 11 again; it is needed in every new session |
| Pod is `Pending` | Not enough CPU or memory, or its storage is not ready. The end of `describe` says which |
| Odoo pod has `ImagePullBackOff` | The cluster cannot log in to Harbor: run the `deploy.sh` command of step 11 again with the robot's name and secret |
| Another pod has `ImagePullBackOff`, "too many requests" | Docker Hub's download limit. Wait an hour; it retries by itself |
| The browser shows 503 | The cluster entrance does not answer: `kubectl -n nginx-ingress get pods` |
| The browser shows 502 | That application is not ready: `kubectl -n odoo18 get pods` |
| The browser shows 403 for Grafana, the Keycloak console or the WSO2 portals | The VPN is not active, or the address goes to the public address. See below |
| Backup fails at `mount` | On UAT-BACKUP-01, `exportfs -v` must show the three workers |
| Reports are out of date | The replica does not follow. See below |

**403 for the Keycloak console with the VPN active:** `auth-uat` points to the
public address, so your request does not go through the VPN. Add the line of
[step 13](#step-13-metabase-keycloak-and-rancher), *Keycloak*, to your hosts file.

**The replica does not follow:** look at its log:

```bash
kubectl -n odoo18 logs deploy/postgres-replica
```

If it was off for too long, create it again from the primary. This deletes only
the copy, not the database:

```bash
kubectl -n odoo18 delete deployment/postgres-replica pvc/postgres-replica
```

Then run `./scripts/deploy.sh` as in [Change a setting](#change-a-setting), and
delete the old volume in the [storage console](#open-the-storage-console-longhorn).

---

## 10. Pods and resources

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

## 11. Files in this repository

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

aws-test/           The same 12 servers in a small size on AWS, opened by IP
                    address, for 2-3 users (see aws-test/README.md)

docs/previous-single-server/   Documents of the earlier one-server setup.
                               They do not describe this environment.
```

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

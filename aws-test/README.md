# Small test environment on AWS

The same **12 servers** as UAT (main README) in a small size, for 2-3 users.
There is no domain: everything opens by **IP address**. No custom modules are
installed; you choose them yourself in Odoo.

> **Read [Cost](#cost) first.** 12 servers use up the credits of a free AWS
> account in days to weeks. Stop the servers whenever you do not use them.

## Servers

| Server | Private address | Type | RAM GiB | Disk GiB |
|---|---|---|--:|--:|
| TEST-VPN-01 | 10.20.0.10 | `t3.micro` | 1 | 8 |
| TEST-LB-01 | 10.20.0.11 | `t3.micro` | 1 | 8 |
| TEST-K8S-CP01, CP02, CP03 | 10.20.1.11 - 13 | `t3.small` | 2 | 16 |
| TEST-K8S-WK01, WK02, WK03 | 10.20.1.21 - 23 | `m7i-flex.large` | 8 | 30 + 25 |
| TEST-RANCHER-01 | 10.20.1.31 | `c7i-flex.large` | 4 | 25 |
| TEST-JENKINS-01 | 10.20.1.32 | `t3.small` | 2 | 30 |
| TEST-HARBOR-01 | 10.20.1.33 | `t3.small` | 2 | 16 + 20 |
| TEST-BACKUP-01 | 10.20.1.34 | `t3.micro` | 1 | 8 + 20 |

Every type has 2 vCPU: **24 vCPU** together. Only the VPN server and the load
balancer have a public address.

## 1. Check the vCPU limit

AWS console, top right: choose your region. Then **Service Quotas → AWS services
→ Amazon EC2 → Running On-Demand Standard (A, C, D, H, I, M, R, T, Z)
instances**. The applied value must be **24 or more**. New accounts often have
less: choose **Request increase at account level**, enter 32 and wait for the
approval. AWS may ask you to upgrade from the free plan to the paid plan; your
credits stay valid.

## 2. Create the 12 servers

1. **EC2 → Key pairs → Create key pair**: name `odoo-test`, type RSA, format
   `.pem`. Keep the downloaded file.
2. Look up your own address: <https://checkip.amazonaws.com>.
3. Download [servers.yaml](servers.yaml).
4. **CloudFormation → Create stack → With new resources → Upload a template
   file** → `servers.yaml`. Name: `odoo-test`.

   | Field | Value |
   |---|---|
   | `KeyName` | `odoo-test` |
   | `MyAddress` | Your address with `/32`, e.g. `203.0.113.7/32` |
   | `Tester2Address`, `Tester3Address` | The other testers, or empty |
   | `Zone` | Any |

   Leave the rest as it is, then **Next** and **Submit**.
5. Wait for `CREATE_COMPLETE`. The tab **Outputs** shows the two public addresses.

## 3. Install everything

On your computer, in the folder with the `.pem` file, copy the key to the VPN
server:

```bash
scp -i odoo-test.pem odoo-test.pem ubuntu@<VpnPublicIp>:key.pem
```

Connect:

```bash
ssh -i odoo-test.pem ubuntu@<VpnPublicIp>
```

On the server:

```bash
git clone --depth 1 https://github.com/kiran249/AWS_odoo18.git
```

```bash
cd AWS_odoo18
```

`tmux` keeps the installation running if your connection breaks; `tmux attach`
brings it back:

```bash
tmux new -s install
```

```bash
./aws-test/install.sh ~/key.pem
```

It installs all 12 servers and all applications. If it stops with an error, it
shows the log; correct the cause and run the same script again. At the end it
prints **all addresses and passwords**. Show them again:

```bash
cat ~/odoo-test/passwords.txt
```

## 4. Open Odoo and install your modules

Open `https://<LoadBalancerPublicIp>`. The browser warns because the certificate
is self-made: **Advanced → Proceed**. This happens once for each address and port.

Log in as `admin`. All custom modules are listed under **Apps** (remove the filter
*Apps*); install the ones you want. For your information:

- Odoo then also installs `tbip_change_log`, and later the two
  `tbip_approval_history_report_...` modules, by itself: they are marked
  `auto_install`.
- `tbip_auth_jwt` needs `tbip_base` installed first.
- `tbip_budget_control` failed on a new database in a test.

| Application | Address |
|---|---|
| Odoo | `https://<LoadBalancerPublicIp>` |
| Metabase (create its administrator now) | `https://<LoadBalancerPublicIp>:3000` |
| Keycloak login | `https://<LoadBalancerPublicIp>:8443` |
| WSO2 gateway | `https://<LoadBalancerPublicIp>:8243` |

## 5. Connect the VPN for the admin tools

1. Install the [WireGuard app](https://www.wireguard.com/install/).
2. Copy the settings to your computer, import the file and activate it:

   ```bash
   scp -i odoo-test.pem ubuntu@<VpnPublicIp>:odoo-test/vpn-admin.conf .
   ```

| Application | Address |
|---|---|
| Keycloak console | `https://10.20.0.11:8443/admin` |
| Grafana | `https://10.20.0.11:3001` |
| WSO2 portals | `https://10.20.0.11:9443/publisher`, also `/devportal`, `/admin`, `/carbon` |
| Harbor | `https://10.20.1.33` |
| Rancher | `https://10.20.1.31` |
| Jenkins | `http://10.20.1.32:8080` |

From the VPN server you reach every other server:

```bash
ssh -i ~/key.pem ubuntu@10.20.1.11
```

## 6. Finish Rancher and Jenkins

**Rancher.** On TEST-RANCHER-01 (`10.20.1.31`), show the first password:

```bash
sudo k3s kubectl -n cattle-system get secret bootstrap-secret -o jsonpath='{.data.bootstrapPassword}' | base64 -d; echo
```

Log in, keep the server address `https://10.20.1.31`, then **Cluster Management →
Import Existing → Generic**, name `test`. Run the command it shows for
**insecure** certificates on TEST-K8S-CP01, with `sudo` before `kubectl`.

**Jenkins** (needed only to release changed module code). On TEST-JENKINS-01
(`10.20.1.32`), show the first password:

```bash
sudo cat /var/lib/jenkins/secrets/initialAdminPassword
```

1. Install the plugins **Pipeline**, **Git**, **Credentials Binding** and
   **Timestamper**.
2. **Manage Jenkins → System → Global properties → Environment variables**:

   | Name | Value |
   |---|---|
   | `ODOO_IMAGE_NAME` | `10.20.1.33/odoo/odoo-uat` |
   | `JOB_CPU_REQUEST` | `250m` |

3. **Manage Jenkins → Credentials**: `harbor-robot` (username with password; both
   are in `passwords.txt`) and `uat-kubeconfig` (secret file;
   `~/odoo-test/kubeconfig.yaml` on the VPN server).
4. Create the pipeline as in the main README, step 12, points 5-7, with the
   address of this repository and the database `odoo_test`.

## Stop and start

**Stop:** EC2 → Instances → select all `TEST-` servers → **Instance state → Stop**.

**Start:** first TEST-VPN-01 (the others reach the internet through it), then the
rest. The addresses stay the same. Give the applications some minutes.

If your own address changes: EC2 → Security Groups → the groups with `VpnAccess`
and `UserAccess` in the name → edit the inbound rules.

## Cost

Estimate for US East; check the current prices, other regions differ.

| | USD |
|---|--:|
| 12 servers running, per hour | 0.51 |
| Disks (348 GiB) and 2 public addresses, per month, also when stopped | 35 |
| **Running all the time, per month** | **about 405** |
| **8 hours on 22 days, per month** | **about 125** |

A free account has 100 USD of credits, up to 200 USD. 100 USD last about a week
of non-stop running. Set an alert in **Billing → Budgets**.

**Delete everything** (all data is lost): CloudFormation → `odoo-test` →
**Delete**.

## Limits of this small size

- For 2-3 users and test data only, not for load tests.
- The disks are small: Odoo files 5 GiB, database 8 GiB, backups 20 GiB.
- Do not update the CloudFormation stack: a newer Ubuntu image would replace the
  servers and their data.

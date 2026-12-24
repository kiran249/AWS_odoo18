# Small test environment on AWS

Odoo 18 with the custom modules and PostgreSQL on **one EC2 server**, for 2-3
users, opened as `http://<IP address>`. No domain, certificate or Kubernetes.
It is separate from the UAT environment in the main README. Keycloak, Metabase,
WSO2 and monitoring are not part of it.

> **HTTP is not encrypted.** Use test data only, and open port 80 only to the
> IP addresses of your testers (step 1).

## 1. Create the server

AWS console → **EC2** → **Launch instance**:

| Setting | Value |
|---|---|
| Name | `odoo-test` |
| Image (AMI) | Ubuntu Server 24.04 LTS, 64-bit (x86) |
| Instance type | `t3.small` (2 vCPU, 2 GiB) |
| Key pair | Create one and keep the `.pem` file |
| Auto-assign public IP | Enable |
| Security group, rule 1 | SSH, port 22, source **My IP** |
| Security group, rule 2 | HTTP, port 80, source **My IP** |
| Storage | 30 GiB, gp3 |

For each other tester, add a rule for port 80 with the source `<their IP>/32`.
They find their address at <https://checkip.amazonaws.com>. Do not open port
5432 or 8069.

**Keep the same address:** without this step the IP address changes each time the
server is stopped and started. EC2 → **Elastic IPs** → **Allocate**, then
**Actions** → **Associate** → choose `odoo-test`.

## 2. Install

Select the server → **Connect** → **SSH client** shows the exact command. It
looks like this:

```bash
ssh -i odoo-test.pem ubuntu@<IP address>
```

On the server:

```bash
git clone --depth 1 https://github.com/kiran249/AWS_odoo18.git
```

```bash
cd AWS_odoo18
```

```bash
sudo ./aws-test/setup.sh
```

At the end it prints the login and password. Open `http://<IP address>` (type
`http://`; `https://` does not work).

## 3. Install the custom modules

Install `tbip_base` first; some modules use its menus without declaring it:

```bash
sudo ./aws-test/modules.sh install tbip_base
```

Then the modules to test, separated by commas without spaces:

```bash
sudo ./aws-test/modules.sh install module_a,module_b
```

After a code change:

```bash
git pull
```

```bash
sudo ./aws-test/modules.sh upgrade module_a
```

## 4. Daily use

| Task | How |
|---|---|
| Add users | Odoo → Settings → Users. No mail server is configured: set the password with **Action → Change Password** |
| See the log | `sudo docker logs -f odoo-test-odoo-1` |
| Show the first password again | `sudo cat aws-test/.env` |
| Save cost | EC2 → **Stop instance**. Odoo starts by itself with the server |
| Back up | EC2 → Volumes → **Create snapshot** |
| Too slow | Stop the server → **Change instance type** → `m7i-flex.large` (8 GiB) |

## 5. Cost

Accounts created since 15 July 2025 get **credits** (100 USD, up to 200 USD),
and the free plan ends after 6 months or when the credits are used up. Roughly,
in US East, running all the time: 15 USD server + 2.40 USD disk + 3.60 USD IP
address = **about 21 USD per month**, taken from the credits. Check the current
prices and set an alert in **Billing → Budgets**.

A stopped server still costs its disk and Elastic IP. When the test is over,
terminate the server **and** release the Elastic IP.

## Problems

| Problem | Cause |
|---|---|
| The page does not open at all | Your IP address changed, or it is missing in the security group; or the browser used `https://` |
| Odoo does not answer | `sudo docker logs --tail 100 odoo-test-odoo-1` |
| A module does not install | The error is in the output of `modules.sh`; Odoo is started again without it |

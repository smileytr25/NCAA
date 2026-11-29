# Courtside on a free cloud server

> **Most setups don't need this.** [deploy/static](../static/README.md) keeps the TV and phone working with the Mac off,
> with no server and no card. A cloud server only adds a private, key-protected copy, and "Open on TV" from the phone
> while the Mac is off.

This runs Courtside on a free cloud server so the TV app and your phone keep working while the Mac is off. The Mac is
still used when it's on, and it's still the only place Watch with Pivot works, because that needs something on your
home Wi-Fi to control the TV.

There are two free choices:

| | Google Cloud | Oracle Cloud |
|---|---|---|
| Server | e2-micro: 2 shared CPUs, 1 GB memory | Ampere A1: 2 CPUs, 12 GB memory |
| Free for | No end date, in 3 US regions | No end date |
| Data out | 1 GB a month (enough for personal use) | 10 TB a month |
| Catch | Small. The script adds swap so it fits. Past 1 GB of data you pay cents per GB. | Sign-up is stricter, and new servers are often "out of capacity" |

Both ask for a card to verify you, and neither charges it if you stay within the free limits. **Use Google Cloud
unless you already have an Oracle account.**

Allow about 30 minutes, mostly waiting. Do step 1 and then **either 2A or 2B** in your browser, step 3 on the server,
and step 4 on the Mac.

## 1. A free name: DuckDNS

1. Go to <https://www.duckdns.org> and sign in (GitHub or Google works).
2. Add a subdomain, for example `courtside-yourname`. You'll get `courtside-yourname.duckdns.org`.
3. Copy the **token** shown at the top of the page.

## 2A. A free server: Google Cloud

1. Go to <https://console.cloud.google.com> and sign in with your Google account. Accept the terms.
2. Set up billing: when prompted, or from **Billing**, start the free trial and add a card.
   - The trial's $300 credit lasts 90 days. **Before day 90**, open **Billing** and click **Activate full account**
     (also labeled **Upgrade**). Without it, Google stops the server when the trial ends. The free server stays free
     after you upgrade.
3. Create a project: use the project picker at the top, then **New project**, name it `courtside`, and select it.
4. Set a spending alert so nothing surprises you: **Billing › Budgets & alerts › Create budget**. Choose the
   `courtside` project, set the amount to **$1**, and keep the default email alerts.
5. Create the server: **Compute Engine › VM instances**. Click **Enable** if it asks to turn on the Compute Engine
   API, then **Create instance**:
   - **Name:** `courtside`.
   - **Region:** `us-west1` (Oregon), `us-central1` (Iowa), or `us-east1` (South Carolina). Only these three are free.
     Any zone in the region is fine.
   - **Machine configuration:** series **E2**, machine type **e2-micro**. The page should note that it's free-tier
     eligible.
   - **OS and storage › Change:** operating system **Ubuntu**, version **Ubuntu 24.04 LTS (x86/64)**, disk type
     **Standard persistent disk**, size **30 GB**. Click **Select**.
   - **Networking › Firewall:** check **Allow HTTP traffic** and **Allow HTTPS traffic**.
   - Click **Create**. When it's running, the list shows its **External IP**.
6. Open a terminal on the server: in the VM list, click **SSH** next to `courtside`. A terminal opens in your browser.
   Go on to step 3 in that window.

## 2B. A free server: Oracle Cloud (instead of 2A)

1. Sign up at <https://www.oracle.com/cloud/free/>. Pick a home region near you; it can't be changed later.
2. **Compute › Instances › Create instance**:
   - **Image:** Canonical Ubuntu 24.04.
   - **Shape:** Ampere `VM.Standard.A1.Flex`, 2 OCPUs and 12 GB of memory, which is within Always Free.
     If Oracle says it's out of capacity, try another availability domain, or try again later.
   - **SSH keys:** let it generate a key pair and **download the private key**.
   - Click **Create** and wait until it shows Running. Note the **Public IP address**.
3. Open the web ports: on the instance page, click the **Subnet**, open its **Default Security List**, then **Add Ingress
   Rules** twice:
   - Source `0.0.0.0/0`, TCP, destination port `80`.
   - Source `0.0.0.0/0`, TCP, destination port `443`.
4. Open a terminal on the server, from Terminal on the Mac:

   ```bash
   chmod 600 ~/Downloads/ssh-key-*.key
   ssh -i ~/Downloads/ssh-key-*.key ubuntu@<public-ip>
   ```

## 3. Install Courtside on the server

In the server's terminal, from step 2A or 2B, use your DuckDNS name and token:

```bash
curl -fsSLO https://raw.githubusercontent.com/smileytr25/NCAA/main/deploy/cloud/setup.sh
sudo bash setup.sh courtside-yourname.duckdns.org <duckdns-token>
```

The first run takes 10–20 minutes on Oracle, and up to about 30 on Google's smaller server. It installs everything,
builds Courtside, and pulls the data. When it finishes, it prints your **address** and **access key**.

## 4. Link the Mac, the TV, and your phone

On the Mac, from the Courtside folder:

```bash
venv/bin/python -m utility.cloud_link https://courtside-yourname.duckdns.org <access-key>
```

That saves the server on the Mac and passes it to the TV app over Wi-Fi. It also prints a link for your phone: open it
in Safari, then tap **Share › Add to Home Screen**. You can find the link and code again on the Mac under
**Settings › Watch on your TV**.

## Day to day

- The server keeps itself current: it picks up new code from GitHub's `main` branch and new data from the snapshots
  GitHub Actions publish, the same way the Mac does.
- To check on it: `sudo journalctl -u courtside -n 80` (logs) and `sudo systemctl restart courtside` (restart).
- To change the access key, edit `/etc/courtside/access-key` and `/etc/courtside/env`, restart, and run step 4 again.
  Phones will need the new link.
- On Google Cloud, the $1 budget alert emails you if anything starts costing money.

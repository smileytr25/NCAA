#!/usr/bin/env bash
# Set up Courtside on a free cloud server (Google Cloud's e2-micro or Oracle Cloud's Ampere A1, Ubuntu 24.04), so the
# TV and phone work while the Mac is off. Steps in deploy/cloud/README.md. Run on the server, from a copy of this file:
#
#   sudo bash setup.sh <your-name>.duckdns.org <duckdns-token>
#
# It installs Python, Node and Caddy; clones Courtside to /opt/courtside; makes an access key; and runs Courtside as a
# service behind Caddy, which gets the HTTPS certificate on its own. Courtside then keeps itself current: code from
# GitHub's main branch and data from the snapshot GitHub Actions publish (utility.repo_sync), as on the Mac.
#
# At the end it prints the address and access key: give them to the Mac (deploy/cloud/README.md, last step).
# Safe to run again (it keeps the key and updates the rest).
set -euo pipefail

DOMAIN="${1:?Usage: sudo bash setup.sh <name>.duckdns.org <duckdns-token>}"
DUCKDNS_TOKEN="${2:?Usage: sudo bash setup.sh <name>.duckdns.org <duckdns-token>}"
REPO="https://github.com/smileytr25/NCAA.git"
APP=/opt/courtside
USER_NAME=courtside
PORT=8000

if [[ $EUID -ne 0 ]]; then echo "Run with sudo." >&2; exit 1; fi
if [[ "$DOMAIN" != *.duckdns.org ]]; then echo "The address should look like name.duckdns.org" >&2; exit 1; fi

echo "== Packages"
apt-get update -q
apt-get install -y -q git python3 python3-venv python3-dev build-essential curl debian-keyring debian-archive-keyring \
    apt-transport-https iptables-persistent
if ! command -v node >/dev/null || [[ "$(node -v)" != v2[2-9]* ]]; then
    curl -fsSL https://deb.nodesource.com/setup_22.x | bash -
    apt-get install -y -q nodejs
fi
if ! command -v caddy >/dev/null; then
    curl -1sLf 'https://dl.cloudsmith.io/public/caddy/stable/gpg.key' | gpg --dearmor -o /usr/share/keyrings/caddy-stable-archive-keyring.gpg
    curl -1sLf 'https://dl.cloudsmith.io/public/caddy/stable/debian.deb.txt' > /etc/apt/sources.list.d/caddy-stable.list
    apt-get update -q && apt-get install -y -q caddy
fi

echo "== Point $DOMAIN at this server (DuckDNS), and keep it pointed"
SUB="${DOMAIN%.duckdns.org}"
curl -fsS "https://www.duckdns.org/update?domains=$SUB&token=$DUCKDNS_TOKEN&ip=" | grep -q OK \
    || { echo "DuckDNS didn't accept the name and token." >&2; exit 1; }
echo "*/10 * * * * root curl -fsS 'https://www.duckdns.org/update?domains=$SUB&token=$DUCKDNS_TOKEN&ip=' >/dev/null" > /etc/cron.d/duckdns
chmod 600 /etc/cron.d/duckdns

echo "== Open ports 80 and 443 on the server (Oracle's Ubuntu image blocks them; Google's doesn't, which is harmless)"
for port in 80 443; do
    iptables -C INPUT -p tcp --dport $port -j ACCEPT 2>/dev/null || iptables -I INPUT 1 -p tcp --dport $port -j ACCEPT
done
netfilter-persistent save >/dev/null

# Google's free e2-micro has 1 GB of memory; Courtside uses about 600 MB, and installing packages or building the
# frontend needs more for a minute. Swap covers it (Oracle's free shape has plenty and skips this).
MEMORY_MB=$(awk '/MemTotal/ {print int($2 / 1024)}' /proc/meminfo)
if (( MEMORY_MB < 3000 )) && ! swapon --show | grep -q /swapfile; then
    echo "== Add 2 GB of swap (this server has ${MEMORY_MB} MB of memory)"
    fallocate -l 2G /swapfile && chmod 600 /swapfile && mkswap /swapfile >/dev/null && swapon /swapfile
    grep -q '^/swapfile' /etc/fstab || echo '/swapfile none swap sw 0 0' >> /etc/fstab
fi

echo "== Courtside"
id -u $USER_NAME >/dev/null 2>&1 || useradd --system --create-home --home-dir /var/lib/$USER_NAME --shell /usr/sbin/nologin $USER_NAME
if [[ ! -d $APP/.git ]]; then
    git clone --depth 50 "$REPO" $APP
fi
chown -R $USER_NAME:$USER_NAME $APP
sudo -u $USER_NAME python3 -m venv $APP/venv
sudo -u $USER_NAME $APP/venv/bin/pip install --quiet --upgrade pip
sudo -u $USER_NAME bash -c "cd $APP && venv/bin/pip install --quiet -r requirements.txt"
echo "   data snapshot (first time takes a minute)"
sudo -u $USER_NAME bash -c "cd $APP && venv/bin/python -m utility.data_branch sync"

KEY_FILE=/etc/courtside/access-key
mkdir -p /etc/courtside
if [[ ! -s $KEY_FILE ]]; then
    # Easy to type on a phone: four groups of four letters and numbers, without look-alikes.
    python3 -c "import secrets; a='abcdefghjkmnpqrstuvwxyz23456789'; print('-'.join(''.join(secrets.choice(a) for _ in range(4)) for _ in range(4)))" > $KEY_FILE
fi
chmod 640 $KEY_FILE && chown root:$USER_NAME $KEY_FILE
KEY="$(cat $KEY_FILE)"
# Lean on a small server: the booklet builder (a Mac feature: a report for every finished game) and AI game
# assessments (they need the Mac's Claude key) stay off here; live scores keep polling ESPN.
cat > /etc/courtside/env <<EOF
NCAA_CLOUD=1
NCAA_ACCESS_KEY=$KEY
PORT=$PORT
BOOKLET_AUTO_BUILD=0
GAME_ASSESSMENT_WORKER_ENABLED=0
PREGAME_ARCHIVING_ENABLED=0
EOF
chmod 640 /etc/courtside/env && chown root:$USER_NAME /etc/courtside/env

cat > /etc/systemd/system/courtside.service <<EOF
[Unit]
Description=Courtside (cloud)
After=network-online.target
Wants=network-online.target

[Service]
User=$USER_NAME
WorkingDirectory=$APP
EnvironmentFile=/etc/courtside/env
# Builds what changed (Python packages, the frontend), syncs the data snapshot, then serves on 127.0.0.1:$PORT.
ExecStart=$APP/venv/bin/python -m utility.desktop serve --port $PORT
Restart=always
RestartSec=5
KillMode=mixed
TimeoutStopSec=20

[Install]
WantedBy=multi-user.target
EOF

cat > /etc/caddy/Caddyfile <<EOF
$DOMAIN {
    encode gzip
    reverse_proxy 127.0.0.1:$PORT
}
EOF

systemctl daemon-reload
systemctl enable --now courtside
systemctl restart courtside
systemctl reload caddy || systemctl restart caddy

echo "== Waiting for Courtside to answer (the first start builds the frontend: a few minutes)"
for _ in $(seq 1 120); do
    curl -fsS "http://127.0.0.1:$PORT/api/health" >/dev/null 2>&1 && break
    sleep 5
done
curl -fsS "http://127.0.0.1:$PORT/api/health" >/dev/null || { echo "Courtside didn't start: journalctl -u courtside -n 80" >&2; exit 1; }

cat <<EOF

Courtside is running.

  Address:    https://$DOMAIN
  Access key: $KEY

On the Mac, run (from the Courtside folder):
  venv/bin/python -m utility.cloud_link https://$DOMAIN $KEY
EOF

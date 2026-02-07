#!/usr/bin/env bash
# ─────────────────────────────────────────────────────────────
# deploy/setup_droplet.sh
#
# One-shot provisioning script for an Ubuntu 22.04/24.04
# DigitalOcean Droplet.
#
# Run as root (or with sudo) on a fresh droplet:
#
#   chmod +x deploy/setup_droplet.sh
#   sudo bash deploy/setup_droplet.sh
#
# What it does:
#   1. System updates + essential packages
#   2. Installs Python 3.11+, pip, venv, Nginx, PostgreSQL
#   3. Creates OS user "ticketforge" + app directory /opt/ticketforge
#   4. Clones / copies the repo (or uses the current directory)
#   5. Python venv + pip install
#   6. PostgreSQL database + role
#   7. Flask DB migrations
#   8. Nginx config + systemd service
#   9. Optional: Certbot for HTTPS
# ─────────────────────────────────────────────────────────────
set -euo pipefail

# ─── Configuration (edit these before running) ───────────────
APP_NAME="ticketforge"
APP_DIR="/opt/${APP_NAME}"
APP_USER="ticketforge"
DOMAIN_OR_IP="${1:-$(curl -s ifconfig.me)}"   # pass domain as $1 or auto-detect IP
DB_NAME="ticketforge_db"
DB_USER="ticketforge"
DB_PASS="${TF_DB_PASS:-$(openssl rand -base64 18)}"
REPO_URL="https://github.com/tokelomakafane/ticketforge.git"
BRANCH="main"

echo "============================================="
echo "  TicketForge Droplet Setup"
echo "  Domain/IP : ${DOMAIN_OR_IP}"
echo "  App dir   : ${APP_DIR}"
echo "============================================="

# ─── 1. System packages ─────────────────────────────────────
echo ">>> Updating system packages..."
apt-get update -qq && apt-get upgrade -y -qq

echo ">>> Installing essentials..."
apt-get install -y -qq \
  python3 python3-pip python3-venv python3-dev \
  build-essential libpq-dev \
  nginx certbot python3-certbot-nginx \
  postgresql postgresql-contrib \
  git curl ufw

# ─── 2. Firewall ────────────────────────────────────────────
echo ">>> Configuring UFW firewall..."
ufw allow OpenSSH      >/dev/null 2>&1 || true
ufw allow 'Nginx Full' >/dev/null 2>&1 || true
ufw --force enable      >/dev/null 2>&1 || true

# ─── 3. OS user + app directory ─────────────────────────────
echo ">>> Creating app user and directory..."
id -u "${APP_USER}" &>/dev/null || useradd --system --shell /bin/bash --home "${APP_DIR}" "${APP_USER}"
mkdir -p "${APP_DIR}"

# ─── 4. Clone / copy repo ───────────────────────────────────
if [ -d "${APP_DIR}/.git" ]; then
    echo ">>> Repo exists, pulling latest..."
    cd "${APP_DIR}"
    git fetch origin && git reset --hard "origin/${BRANCH}"
else
    echo ">>> Cloning repo into ${APP_DIR}..."
    git clone --branch "${BRANCH}" "${REPO_URL}" "${APP_DIR}"
fi
cd "${APP_DIR}"

# ─── 5. Python venv + dependencies ──────────────────────────
echo ">>> Setting up Python virtual environment..."
python3 -m venv "${APP_DIR}/venv"
source "${APP_DIR}/venv/bin/activate"
pip install --upgrade pip setuptools wheel -q
pip install -r requirements.txt -q

# ─── 6. PostgreSQL database ─────────────────────────────────
echo ">>> Setting up PostgreSQL..."
systemctl enable --now postgresql

sudo -u postgres psql -tc "SELECT 1 FROM pg_roles WHERE rolname='${DB_USER}'" | grep -q 1 || \
    sudo -u postgres psql -c "CREATE ROLE ${DB_USER} WITH LOGIN PASSWORD '${DB_PASS}';"

sudo -u postgres psql -tc "SELECT 1 FROM pg_database WHERE datname='${DB_NAME}'" | grep -q 1 || \
    sudo -u postgres createdb -O "${DB_USER}" "${DB_NAME}"

echo ">>> DB role: ${DB_USER} / DB: ${DB_NAME}"

# ─── 7. Environment file ────────────────────────────────────
if [ ! -f "${APP_DIR}/.env" ]; then
    echo ">>> Writing .env from template..."
    SECRET=$(python3 -c "import secrets; print(secrets.token_urlsafe(48))")
    cat > "${APP_DIR}/.env" <<EOF
SECRET_KEY=${SECRET}
FLASK_APP=run.py
FLASK_ENV=production

DATABASE_URI=postgresql+psycopg2://${DB_USER}:${DB_PASS}@localhost:5432/${DB_NAME}

MAIL_SERVER=smtp.gmail.com
MAIL_PORT=587
MAIL_USE_TLS=true
MAIL_USERNAME=your_email@gmail.com
MAIL_PASSWORD=your_app_password
MAIL_DEFAULT_SENDER=TicketForge <your_email@gmail.com>
EOF
    echo "⚠️  EDIT ${APP_DIR}/.env — fill in MAIL_* values!"
else
    echo ">>> .env already exists, skipping."
fi

# ─── 8. Log directory ───────────────────────────────────────
mkdir -p /var/log/ticketforge
chown "${APP_USER}:www-data" /var/log/ticketforge

# ─── 9. Flask DB migrations ─────────────────────────────────
echo ">>> Running Flask DB migrations..."
export FLASK_APP=run.py
cd "${APP_DIR}"
source "${APP_DIR}/venv/bin/activate"

# Initialize migrations only if the folder doesn't exist
if [ ! -d "${APP_DIR}/migrations" ]; then
    flask db init
fi
flask db migrate -m "deploy" 2>/dev/null || true
flask db upgrade

# ─── 10. Ownership ──────────────────────────────────────────
chown -R "${APP_USER}:www-data" "${APP_DIR}"
chmod -R 750 "${APP_DIR}"

# ─── 11. systemd service ────────────────────────────────────
echo ">>> Installing systemd service..."
cp "${APP_DIR}/deploy/systemd/ticketforge.service" /etc/systemd/system/ticketforge.service
systemctl daemon-reload
systemctl enable --now ticketforge

# ─── 12. Nginx ──────────────────────────────────────────────
echo ">>> Configuring Nginx..."
# Remove default site
rm -f /etc/nginx/sites-enabled/default

# Copy and patch domain/IP into Nginx config
sed "s/YOUR_DOMAIN_OR_IP/${DOMAIN_OR_IP}/g" \
    "${APP_DIR}/deploy/nginx/ticketforge.conf" \
    > /etc/nginx/sites-available/ticketforge

ln -sf /etc/nginx/sites-available/ticketforge /etc/nginx/sites-enabled/ticketforge
nginx -t && systemctl reload nginx

# ─── 13. Optional SSL ───────────────────────────────────────
echo ""
echo "============================================="
echo "  ✅  TicketForge is live!"
echo "  http://${DOMAIN_OR_IP}"
echo "============================================="
echo ""
echo "  DB password : ${DB_PASS}"
echo "  (save this — it's in .env too)"
echo ""
echo "  Next steps:"
echo "  1. Edit /opt/ticketforge/.env  (MAIL_* fields)"
echo "  2. Create a super_admin user:"
echo "       cd /opt/ticketforge"
echo "       source venv/bin/activate"
echo "       python seed_admin.py"
echo "  3. (Optional) Enable HTTPS:"
echo "       sudo certbot --nginx -d ${DOMAIN_OR_IP}"
echo "  4. Restart after .env changes:"
echo "       sudo systemctl restart ticketforge"
echo ""

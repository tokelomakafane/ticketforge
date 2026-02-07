#!/usr/bin/env bash
# ─────────────────────────────────────────────────────────────
# deploy/update.sh
#
# Quick re-deploy script: pull latest code, install deps,
# run migrations, restart services.
#
# Usage (on the droplet):
#   sudo bash /opt/ticketforge/deploy/update.sh
# ─────────────────────────────────────────────────────────────
set -euo pipefail

APP_DIR="/opt/ticketforge"
APP_USER="ticketforge"

echo ">>> Pulling latest code..."
cd "${APP_DIR}"
git fetch origin && git reset --hard origin/main

echo ">>> Installing dependencies..."
source "${APP_DIR}/venv/bin/activate"
pip install -r requirements.txt -q

echo ">>> Running DB migrations..."
export FLASK_APP=run.py
flask db migrate -m "update" 2>/dev/null || true
flask db upgrade

echo ">>> Fixing ownership..."
chown -R "${APP_USER}:www-data" "${APP_DIR}"

echo ">>> Restarting services..."
systemctl restart ticketforge
systemctl reload nginx

echo "✅ Update complete!"

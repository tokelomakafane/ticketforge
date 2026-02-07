# TicketForge — DigitalOcean Droplet Deployment

## Architecture

```
Internet → Nginx (port 80/443) → Gunicorn (127.0.0.1:8000) → Flask app
                                         ↕
                                    PostgreSQL
```

## Prerequisites

| What | Version |
|------|---------|
| Droplet OS | Ubuntu 22.04 or 24.04 LTS |
| Droplet size | $6/mo (1 vCPU / 1 GB) is enough to start |
| Domain (optional) | Point an A-record to the droplet IP |

---

## Quick Deploy (one command)

SSH into the droplet as **root** and run:

```bash
apt-get update && apt-get install -y git
git clone https://github.com/tokelomakafane/ticketforge.git /opt/ticketforge
chmod +x /opt/ticketforge/deploy/setup_droplet.sh
bash /opt/ticketforge/deploy/setup_droplet.sh your-domain.com
```

> Replace `your-domain.com` with your domain or omit it to auto-detect the droplet IP.

The script handles **everything**: packages, PostgreSQL, Python venv, Nginx, systemd, firewall.

---

## Post-Install Steps

### 1. Edit environment variables

```bash
nano /opt/ticketforge/.env
```

Fill in the `MAIL_*` fields with your Gmail address and [app password](https://myaccount.google.com/apppasswords).

### 2. Create a super-admin user

```bash
cd /opt/ticketforge
source venv/bin/activate
python seed_admin.py
```

### 3. Enable HTTPS (free, via Let's Encrypt)

```bash
sudo certbot --nginx -d your-domain.com
```

Certbot will auto-renew via a systemd timer.

### 4. Restart after config changes

```bash
sudo systemctl restart ticketforge
```

---

## Updating the App

```bash
sudo bash /opt/ticketforge/deploy/update.sh
```

This pulls the latest code, installs new deps, runs migrations, and restarts Gunicorn + Nginx.

---

## File Layout on the Droplet

```
/opt/ticketforge/           ← app root
├── .env                    ← secrets (never in git)
├── venv/                   ← Python virtual environment
├── wsgi.py                 ← Gunicorn entry point
├── gunicorn.conf.py        ← Gunicorn settings
├── run.py                  ← Flask app factory + local dev
├── app/                    ← Flask application package
├── migrations/             ← Alembic migrations
├── deploy/
│   ├── nginx/ticketforge.conf
│   ├── systemd/ticketforge.service
│   ├── setup_droplet.sh    ← first-time provisioning
│   └── update.sh           ← re-deploy helper
└── seed_admin.py           ← one-time admin creation

/etc/nginx/sites-available/ticketforge  ← Nginx vhost
/etc/systemd/system/ticketforge.service ← systemd unit
/var/log/ticketforge/                   ← Gunicorn logs
```

---

## Useful Commands

| Action | Command |
|--------|---------|
| View app status | `sudo systemctl status ticketforge` |
| Tail logs | `sudo journalctl -u ticketforge -f` |
| Gunicorn access log | `tail -f /var/log/ticketforge/access.log` |
| Gunicorn error log | `tail -f /var/log/ticketforge/error.log` |
| Restart app | `sudo systemctl restart ticketforge` |
| Reload Nginx | `sudo systemctl reload nginx` |
| Run migrations manually | `cd /opt/ticketforge && source venv/bin/activate && flask db upgrade` |
| Open PostgreSQL shell | `sudo -u postgres psql ticketforge_db` |

---

## Scaling Notes

- **More traffic?** Increase `workers` in `gunicorn.conf.py` (or upgrade to a 2-vCPU droplet).
- **Managed DB?** Switch `DATABASE_URI` in `.env` to a DigitalOcean Managed PostgreSQL connection string.
- **CDN?** Put DigitalOcean Spaces + CDN in front of `/static/` for faster asset delivery.
- **CI/CD?** Add a GitHub Action that SSHes in and runs `deploy/update.sh` on push to `main`.

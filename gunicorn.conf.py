"""
Gunicorn configuration for TicketForge on a DigitalOcean Droplet.

Tune workers = (2 × CPU cores) + 1 for your droplet size.
A $6 droplet (1 vCPU) → 3 workers is fine.
"""
import multiprocessing
import os

# ── Binding ─────────────────────────────────────────────
bind = os.getenv("GUNICORN_BIND", "127.0.0.1:8000")

# ── Workers ─────────────────────────────────────────────
workers = int(os.getenv("GUNICORN_WORKERS", (2 * multiprocessing.cpu_count()) + 1))
worker_class = "gthread"
threads = 2
worker_tmp_dir = "/dev/shm"           # faster heartbeat on Linux

# ── Timeouts ────────────────────────────────────────────
timeout = 120                          # ticket generation can be slow
graceful_timeout = 30
keepalive = 5

# ── Logging ─────────────────────────────────────────────
accesslog = "/var/log/ticketforge/access.log"
errorlog  = "/var/log/ticketforge/error.log"
loglevel  = os.getenv("GUNICORN_LOG_LEVEL", "info")

# ── Security ────────────────────────────────────────────
limit_request_line = 8190
limit_request_fields = 100
limit_request_field_size = 8190

# ── Process naming ──────────────────────────────────────
proc_name = "ticketforge"

# ── Preload for faster worker fork ──────────────────────
preload_app = True

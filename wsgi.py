"""
WSGI entry point for Gunicorn / production servers.

Usage:
    gunicorn wsgi:application -c gunicorn.conf.py
"""
from run import app as application

if __name__ == "__main__":
    application.run()

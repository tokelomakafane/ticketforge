"""
One-time script to create a super_admin user.

Usage (on the droplet):
    cd /opt/ticketforge
    source venv/bin/activate
    python seed_admin.py
"""
import sys
from app import create_app, db
from app.models import User


def main():
    app = create_app()
    with app.app_context():
        username = input("Super-admin username [admin]: ").strip() or "admin"
        email = input("Email (optional): ").strip() or None
        password = input("Password: ").strip()

        if not password:
            print("Password cannot be empty.")
            sys.exit(1)

        if User.query.filter_by(username=username).first():
            print(f"User '{username}' already exists.")
            sys.exit(1)

        user = User(username=username, email=email, role="super_admin")
        user.set_password(password)
        db.session.add(user)
        db.session.commit()

        print(f"✅ Super-admin '{username}' created (id={user.id}).")


if __name__ == "__main__":
    main()

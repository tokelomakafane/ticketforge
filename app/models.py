from datetime import datetime

from flask_login import UserMixin
from werkzeug.security import generate_password_hash, check_password_hash

from sqlalchemy.dialects.postgresql import JSONB

from . import db


# ─────────────────────────────────────────────
# Association table: many organizers ↔ many events
# IMPORTANT: keep only event_id + user_id because your DB table
# does NOT have created_at (you hit "column created_at does not exist")
# ─────────────────────────────────────────────

event_organizers = db.Table(
    "event_organizers",
    db.Column("event_id", db.Integer, db.ForeignKey("events.id", ondelete="CASCADE"), primary_key=True),
    db.Column("user_id", db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), primary_key=True),
)


# ─────────────────────────────────────────────
# Users
# ─────────────────────────────────────────────

class User(db.Model, UserMixin):
    __tablename__ = "users"

    id = db.Column(db.Integer, primary_key=True)

    username = db.Column(db.String(120), unique=True, index=True, nullable=False)
    email = db.Column(db.String(255), unique=True, index=True, nullable=True)

    password_hash = db.Column(db.String(255), nullable=False)

    # roles: "super_admin", "event_organizer"
    role = db.Column(db.String(50), nullable=False, default="event_organizer")

    created_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)

    # Many-to-many: organizer assigned to events
    events = db.relationship(
        "Event",
        secondary=event_organizers,
        back_populates="organizers",
        lazy="dynamic",
    )

    def set_password(self, password: str):
        self.password_hash = generate_password_hash(password)

    def check_password(self, password: str) -> bool:
        return check_password_hash(self.password_hash, password)

    def __repr__(self) -> str:
        return f"<User {self.username} ({self.role})>"


# ─────────────────────────────────────────────
# Events
# ─────────────────────────────────────────────

class Event(db.Model):
    __tablename__ = "events"

    id = db.Column(db.Integer, primary_key=True)

    name = db.Column(db.String(240), nullable=False)
    venue = db.Column(db.String(240), nullable=True)
    description = db.Column(db.Text, nullable=True)

    date = db.Column(db.DateTime, nullable=True)

    ticket_template_path = db.Column(db.String(500), nullable=True)

    created_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)

    categories = db.relationship(
        "TicketCategory",
        back_populates="event",
        cascade="all, delete-orphan",
        passive_deletes=True,
        lazy="select",
    )

    tickets = db.relationship(
        "Ticket",
        back_populates="event",
        cascade="all, delete-orphan",
        passive_deletes=True,
        lazy="select",
    )

    organizers = db.relationship(
        "User",
        secondary=event_organizers,
        back_populates="events",
        lazy="select",
    )

    def __repr__(self) -> str:
        return f"<Event {self.name}>"


# ─────────────────────────────────────────────
# Ticket Categories
# ─────────────────────────────────────────────

class TicketCategory(db.Model):
    __tablename__ = "ticket_categories"

    id = db.Column(db.Integer, primary_key=True)

    event_id = db.Column(
        db.Integer,
        db.ForeignKey("events.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )

    name = db.Column(db.String(120), nullable=False)
    code_prefix = db.Column(db.String(10), nullable=False)

    price = db.Column(db.Numeric(10, 2), nullable=True)
    total_quantity = db.Column(db.Integer, nullable=True)

    created_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=True)

    event = db.relationship(
        "Event",
        back_populates="categories",
        lazy="select",
    )

    tickets = db.relationship(
        "Ticket",
        back_populates="category",
        cascade="all, delete-orphan",
        passive_deletes=True,
        lazy="select",
    )

    def __repr__(self) -> str:
        return f"<TicketCategory {self.name} (event_id={self.event_id})>"


# ─────────────────────────────────────────────
# Tickets
# ─────────────────────────────────────────────

class Ticket(db.Model):
    __tablename__ = "tickets"

    id = db.Column(db.Integer, primary_key=True)

    event_id = db.Column(
        db.Integer,
        db.ForeignKey("events.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    category_id = db.Column(
        db.Integer,
        db.ForeignKey("ticket_categories.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )

    unique_identifier = db.Column(db.String(200), unique=True, index=True, nullable=False)

    redeemed = db.Column(db.Boolean, default=False, nullable=False)
    redeemed_at = db.Column(db.DateTime, nullable=True)

    ticket_image_path = db.Column(db.String(500), nullable=True)

    created_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)

    event = db.relationship("Event", back_populates="tickets", lazy="select")
    category = db.relationship("TicketCategory", back_populates="tickets", lazy="select")

    def __repr__(self) -> str:
        return f"<Ticket {self.unique_identifier} redeemed={self.redeemed}>"


# ─────────────────────────────────────────────
# Activity Audit Logs
# ─────────────────────────────────────────────

class ActivityLog(db.Model):
    __tablename__ = "activity_logs"

    id = db.Column(db.Integer, primary_key=True)

    actor_id = db.Column(db.Integer, nullable=True)
    actor_username = db.Column(db.String(120), nullable=True)
    actor_role = db.Column(db.String(50), nullable=True)

    action = db.Column(db.String(120), nullable=False)

    target_type = db.Column(db.String(50), nullable=True)
    target_id = db.Column(db.Integer, nullable=True)

    ip_address = db.Column(db.String(64), nullable=True)

    meta = db.Column(JSONB, nullable=True)

    created_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)

    def __repr__(self) -> str:
        return f"<ActivityLog {self.action} actor={self.actor_username}>"

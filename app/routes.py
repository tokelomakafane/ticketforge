from flask import (
    Blueprint, render_template, request,
    redirect, url_for, flash,
    current_app, send_from_directory, jsonify
)
from flask_login import (
    login_required, login_user,
    logout_user, current_user
)
from datetime import datetime
import uuid
import os
import secrets
import string
from functools import wraps
from sqlalchemy import func, case
from werkzeug.utils import secure_filename
from PIL import Image

from . import db
from .models import User, Event, TicketCategory, Ticket, ActivityLog, event_organizers
from .export_service import create_ticket_pdf
from .email_service import send_ticket_pdf, send_new_user_credentials
from .qr_code_generator import generate_ticket_assets

main = Blueprint("main", __name__)


# ─────────────────────────────────────────────
# Helpers
# ─────────────────────────────────────────────

def require_role(*roles):
    def decorator(fn):
        @wraps(fn)
        def wrapper(*args, **kwargs):
            if not current_user.is_authenticated or current_user.role not in roles:
                flash("You do not have permission to access this page.", "danger")
                return redirect(url_for("main.login"))
            return fn(*args, **kwargs)
        return wrapper
    return decorator


def _log(action: str, target_type=None, target_id=None, meta=None):
    try:
        actor_id = current_user.id if getattr(current_user, "is_authenticated", False) else None
        actor_username = current_user.username if getattr(current_user, "is_authenticated", False) else None
        actor_role = current_user.role if getattr(current_user, "is_authenticated", False) else None
        ip = request.headers.get("X-Forwarded-For", request.remote_addr)

        row = ActivityLog(
            actor_id=actor_id,
            actor_username=actor_username,
            actor_role=actor_role,
            action=action,
            target_type=target_type,
            target_id=target_id,
            ip_address=ip,
            meta=meta or None
        )
        db.session.add(row)
        db.session.commit()
    except Exception:
        db.session.rollback()


def _random_password(n=12):
    alphabet = string.ascii_letters + string.digits
    return "".join(secrets.choice(alphabet) for _ in range(n))


def _can_manage_event(event: Event) -> bool:
    if not current_user.is_authenticated:
        return False
    if current_user.role == "super_admin":
        return True
    return any(u.id == current_user.id for u in (event.organizers or []))


# ─────────────────────────────────────────────
# Authentication
# ─────────────────────────────────────────────

@main.route("/login", methods=["GET", "POST"])
def login():
    if current_user.is_authenticated:
        return redirect(url_for("main.admin_menu"))

    if request.method == "POST":
        username = request.form.get("username", "").strip()
        password = request.form.get("password", "")

        user = User.query.filter_by(username=username).first()
        if user and user.check_password(password):
            login_user(user)
            _log("LOGIN_SUCCESS", target_type="user", target_id=user.id)
            return redirect(url_for("main.admin_menu"))

        _log("LOGIN_FAILED", meta={"username": username})
        flash("Invalid username or password.", "danger")

    return render_template("login.html")


@main.route("/logout")
@login_required
def logout():
    _log("LOGOUT")
    logout_user()
    return redirect(url_for("main.dashboard"))


# ─────────────────────────────────────────────
# Admin menu
# ─────────────────────────────────────────────

@main.route("/admin")
@login_required
def admin_menu():
    return render_template("admin_menu.html")


# ─────────────────────────────────────────────
# Public dashboard
# ─────────────────────────────────────────────

@main.route("/")
def index():
    return redirect(url_for("main.dashboard"))


@main.route("/dashboard")
def dashboard():
    events = Event.query.order_by(Event.date.asc()).all()

    can_manage = {}
    can_delete = {}

    for ev in events:
        can_manage[ev.id] = _can_manage_event(ev)
        can_delete[ev.id] = (
            current_user.is_authenticated and current_user.role == "super_admin"
        )

    return render_template(
        "dashboard.html",
        events=events,
        can_manage=can_manage,
        can_delete=can_delete
    )


# ─────────────────────────────────────────────
# USER MANAGEMENT (SUPER ADMIN)
# ─────────────────────────────────────────────

@main.route("/admin/users/create", methods=["GET", "POST"])
@login_required
@require_role("super_admin")
def create_user():
    events = Event.query.order_by(Event.date.asc()).all()

    if request.method == "POST":
        username = request.form.get("username", "").strip()
        email = request.form.get("email", "").strip()
        role = request.form.get("role")
        password = request.form.get("password", "").strip()

        selected_event_ids = request.form.getlist("event_ids")

        if not username:
            flash("Username is required.", "danger")
            return render_template("create_user.html", events=events)

        if role not in ("event_organizer", "super_admin"):
            flash("Invalid role.", "danger")
            return render_template("create_user.html", events=events)

        if User.query.filter_by(username=username).first():
            flash("Username already exists.", "danger")
            return render_template("create_user.html", events=events)

        if email and User.query.filter_by(email=email).first():
            flash("Email already exists.", "danger")
            return render_template("create_user.html", events=events)

        if not password:
            password = _random_password(12)

        user = User(username=username, email=email or None, role=role)
        user.set_password(password)

        db.session.add(user)
        db.session.flush()

        assigned_event_names = []
        if role == "event_organizer" and selected_event_ids:
            selected_events = Event.query.filter(Event.id.in_(selected_event_ids)).all()
            for ev in selected_events:
                ev.organizers.append(user)
                assigned_event_names.append(ev.name)

        db.session.commit()

        _log("CREATE_USER", target_type="user", target_id=user.id, meta={"role": role, "email": email})

        if email:
            try:
                send_new_user_credentials(email, username, password, role, assigned_event_names)
                flash("User created and credentials emailed.", "success")
            except Exception:
                current_app.logger.exception("Credential email failed")
                flash("User created, but failed to email credentials. Check SMTP settings.", "warning")
        else:
            flash("User created (no email provided; credentials not sent).", "info")

        return redirect(url_for("main.admin_menu"))

    return render_template("create_user.html", events=events)


# ✅ NEW: Manage users (list event organizers)
@main.route("/admin/users")
@login_required
@require_role("super_admin")
def manage_users():
    organizers = User.query.filter_by(role="event_organizer").order_by(User.username.asc()).all()
    return render_template("manage_users.html", organizers=organizers)


# ✅ NEW: Delete event organizer user (super admin only)
@main.route("/admin/users/<int:user_id>/delete", methods=["POST"])
@login_required
@require_role("super_admin")
def delete_user(user_id):
    user = User.query.get_or_404(user_id)

    # Only allow deleting event organizers here (safety)
    if user.role != "event_organizer":
        flash("Only event organizers can be deleted here.", "danger")
        return redirect(url_for("main.manage_users"))

    # Prevent deleting yourself
    if current_user.id == user.id:
        flash("You cannot delete your own account while logged in.", "danger")
        return redirect(url_for("main.manage_users"))

    try:
        # Remove join table assignments first (safe even if DB cascades)
        db.session.execute(
            event_organizers.delete().where(event_organizers.c.user_id == user.id)
        )

        db.session.delete(user)
        db.session.commit()

        _log("DELETE_USER", target_type="user", target_id=user_id, meta={"username": user.username, "role": user.role})
        flash(f"User '{user.username}' deleted.", "success")
    except Exception:
        db.session.rollback()
        current_app.logger.exception("Failed to delete user %s", user_id)
        flash("Failed to delete user. Check server logs.", "danger")

    return redirect(url_for("main.manage_users"))


# ─────────────────────────────────────────────
# EVENT MANAGEMENT (SUPER ADMIN)
# ─────────────────────────────────────────────

@main.route("/events/create", methods=["GET", "POST"])
@login_required
@require_role("super_admin")
def create_event():
    organizers = User.query.filter_by(role="event_organizer").order_by(User.username.asc()).all()

    if request.method == "POST":
        name = request.form.get("name", "").strip()
        venue = request.form.get("venue", "").strip()
        description = request.form.get("description", "").strip()
        date_str = request.form.get("date", "").strip()

        organizer_ids = request.form.getlist("organizer_ids")

        if not name:
            flash("Event name is required.", "danger")
            return render_template("event_create.html", organizers=organizers)

        date = None
        if date_str:
            try:
                date = datetime.fromisoformat(date_str)
            except ValueError:
                flash("Invalid date format.", "danger")
                return render_template("event_create.html", organizers=organizers)

        event = Event(name=name, venue=venue, description=description, date=date)
        db.session.add(event)
        db.session.flush()

        if organizer_ids:
            assigned = User.query.filter(User.id.in_(organizer_ids)).all()
            for u in assigned:
                event.organizers.append(u)

        db.session.commit()

        _log("CREATE_EVENT", target_type="event", target_id=event.id, meta={"name": name})
        flash("Event created successfully.", "success")
        return redirect(url_for("main.event_detail", event_id=event.id))

    return render_template("event_create.html", organizers=organizers)


@main.route("/events/<int:event_id>/delete", methods=["POST"])
@login_required
@require_role("super_admin")
def delete_event(event_id):
    event = Event.query.get_or_404(event_id)

    try:
        # IMPORTANT: your DB may not cascade FKs; delete children explicitly.
        Ticket.query.filter_by(event_id=event.id).delete(synchronize_session=False)
        TicketCategory.query.filter_by(event_id=event.id).delete(synchronize_session=False)
        db.session.execute(event_organizers.delete().where(event_organizers.c.event_id == event.id))

        db.session.delete(event)
        db.session.commit()

        _log("DELETE_EVENT", target_type="event", target_id=event_id, meta={"name": event.name})
        flash("Event deleted.", "success")
    except Exception:
        db.session.rollback()
        current_app.logger.exception("Failed to delete event %s", event_id)
        flash("Failed to delete event. Check server logs.", "danger")

    return redirect(url_for("main.dashboard"))


@main.route("/events/delete-all", methods=["POST"])
@login_required
@require_role("super_admin")
def delete_all_events():
    try:
        Ticket.query.delete(synchronize_session=False)
        TicketCategory.query.delete(synchronize_session=False)
        db.session.execute(event_organizers.delete())
        Event.query.delete(synchronize_session=False)
        db.session.commit()

        _log("DELETE_ALL_EVENTS")
        flash("All events and tickets deleted.", "success")
    except Exception:
        db.session.rollback()
        current_app.logger.exception("Failed to delete all events")
        flash("Failed to delete all events. Check server logs.", "danger")

    return redirect(url_for("main.dashboard"))


# ─────────────────────────────────────────────
# EVENT DETAIL (SUPER ADMIN + ASSIGNED ORGANIZERS)
# ─────────────────────────────────────────────

@main.route("/events/<int:event_id>")
@login_required
def event_detail(event_id):
    event = Event.query.get_or_404(event_id)

    if not _can_manage_event(event):
        flash("You are not allowed to manage this event.", "danger")
        return redirect(url_for("main.dashboard"))

    categories = TicketCategory.query.filter_by(event_id=event.id).all()
    redeemed_count = Ticket.query.filter_by(event_id=event.id, redeemed=True).count()
    total_count = Ticket.query.filter_by(event_id=event.id).count()

    return render_template(
        "event_detail.html",
        event=event,
        categories=categories,
        redeemed_count=redeemed_count,
        total_count=total_count
    )


# ✅ NEW: Remove organizer from event (super admin only)
@main.route("/events/<int:event_id>/organizers/<int:user_id>/remove", methods=["POST"])
@login_required
@require_role("super_admin")
def remove_organizer_from_event(event_id, user_id):
    event = Event.query.get_or_404(event_id)
    user = User.query.get_or_404(user_id)

    if user.role != "event_organizer":
        flash("Only event organizers can be removed from events.", "danger")
        return redirect(url_for("main.event_detail", event_id=event.id))

    try:
        # Remove association row
        db.session.execute(
            event_organizers.delete().where(
                (event_organizers.c.event_id == event.id) &
                (event_organizers.c.user_id == user.id)
            )
        )
        db.session.commit()

        _log("REMOVE_ORGANIZER_FROM_EVENT", target_type="event", target_id=event.id,
             meta={"organizer_id": user.id, "organizer_username": user.username})

        flash(f"Removed organizer '{user.username}' from this event.", "success")
    except Exception:
        db.session.rollback()
        current_app.logger.exception("Failed to remove organizer %s from event %s", user_id, event_id)
        flash("Failed to remove organizer from event. Check server logs.", "danger")

    return redirect(url_for("main.event_detail", event_id=event.id))

@main.route("/events/<int:event_id>/template/upload", methods=["POST"])
@login_required
def upload_ticket_template(event_id):
    event = Event.query.get_or_404(event_id)

    if not _can_manage_event(event):
        flash("Not allowed.", "danger")
        return redirect(url_for("main.dashboard"))

    f = request.files.get("template")
    if not f or not f.filename:
        flash("Please choose an image file to upload.", "danger")
        return redirect(url_for("main.event_detail", event_id=event.id))

    filename = secure_filename(f.filename)
    ext = os.path.splitext(filename)[1].lower()
    if ext not in {".jpg", ".jpeg", ".png", ".webp"}:
        flash("Unsupported file type. Use JPG, PNG, or WEBP.", "danger")
        return redirect(url_for("main.event_detail", event_id=event.id))

    # Basic image validation (prevents non-image uploads)
    try:
        img = Image.open(f.stream)
        img.verify()
        f.stream.seek(0)
    except Exception:
        flash("That file is not a valid image.", "danger")
        return redirect(url_for("main.event_detail", event_id=event.id))

    static_root = current_app.static_folder
    out_dir = os.path.join(static_root, "event_templates", f"event_{event.id}")
    os.makedirs(out_dir, exist_ok=True)

    out_name = f"template{ext}"
    abs_path = os.path.join(out_dir, out_name)
    f.save(abs_path)

    # store relative-to-static path
    event.ticket_template_path = os.path.relpath(abs_path, static_root).replace("\\", "/")
    db.session.commit()

    _log("UPLOAD_TICKET_TEMPLATE", target_type="event", target_id=event.id,
         meta={"path": event.ticket_template_path})

    flash("Ticket template uploaded successfully.", "success")
    return redirect(url_for("main.event_detail", event_id=event.id))


# ─────────────────────────────────────────────
# Ticket categories (PROTECTED)
# ─────────────────────────────────────────────

@main.route("/events/<int:event_id>/categories/create", methods=["POST"])
@login_required
def create_category(event_id):
    event = Event.query.get_or_404(event_id)

    if not _can_manage_event(event):
        flash("Not allowed.", "danger")
        return redirect(url_for("main.dashboard"))

    name = (request.form.get("name") or "").strip()
    price = request.form.get("price")
    total_quantity = request.form.get("total_quantity")

    if not name:
        flash("Category name is required.", "danger")
        return redirect(url_for("main.event_detail", event_id=event.id))

    lname = name.lower()
    prefix = (
        "gen" if lname == "general"
        else "vip" if lname == "vip"
        else "gol" if lname in ("golden circle", "golden cirlce")
        else lname.replace(" ", "")[:3]
    )

    category = TicketCategory(
        event_id=event.id,
        name=name,
        price=price if price else None,
        total_quantity=int(total_quantity) if total_quantity else None,
        code_prefix=prefix
    )
    db.session.add(category)
    db.session.commit()

    _log("CREATE_CATEGORY", target_type="category", target_id=category.id, meta={"event_id": event.id, "name": name})
    flash("Category created.", "success")
    return redirect(url_for("main.event_detail", event_id=event.id))


@main.route("/events/<int:event_id>/categories/<int:category_id>/delete", methods=["POST"])
@login_required
def delete_category(event_id, category_id):
    event = Event.query.get_or_404(event_id)
    category = TicketCategory.query.get_or_404(category_id)

    if category.event_id != event.id:
        flash("Category does not belong to this event.", "danger")
        return redirect(url_for("main.dashboard"))

    if not _can_manage_event(event):
        flash("You are not allowed to delete categories for this event.", "danger")
        return redirect(url_for("main.dashboard"))

    try:
        Ticket.query.filter_by(category_id=category.id).delete(synchronize_session=False)
        db.session.delete(category)
        db.session.commit()

        _log("DELETE_CATEGORY", target_type="category", target_id=category_id, meta={"event_id": event.id, "name": category.name})
        flash(f"Category '{category.name}' deleted.", "success")
    except Exception:
        db.session.rollback()
        current_app.logger.exception("Failed to delete category %s", category_id)
        flash("Failed to delete category. Check server logs.", "danger")

    return redirect(url_for("main.event_detail", event_id=event.id))


# ─────────────────────────────────────────────
# Ticket generation → PDF → Email (PROTECTED)
# ─────────────────────────────────────────────

@main.route("/events/<int:event_id>/categories/<int:category_id>/generate", methods=["POST"])
@login_required
def generate_tickets(event_id, category_id):
    event = Event.query.get_or_404(event_id)
    if not _can_manage_event(event):
        flash("Not allowed.", "danger")
        return redirect(url_for("main.dashboard"))

    category = TicketCategory.query.get_or_404(category_id)

    count = int(request.form.get("count", 0))
    email = (request.form.get("email") or "").strip()

    if count <= 0:
        flash("Invalid ticket quantity.", "danger")
        return redirect(url_for("main.event_detail", event_id=event.id))

    static_root = current_app.static_folder
    ticket_images_abs = []

    for _ in range(count):
        uid = f"{category.code_prefix}-{uuid.uuid4()}"
        ticket = Ticket(event_id=event.id, category_id=category.id, unique_identifier=uid)
        db.session.add(ticket)
        db.session.flush()

        _, ticket_rel = generate_ticket_assets(ticket, event, category)
        ticket.ticket_image_path = ticket_rel
        ticket_images_abs.append(os.path.join(static_root, ticket_rel.replace("/", os.sep)))

    db.session.commit()

    _log("GENERATE_TICKETS", target_type="event", target_id=event.id, meta={"category": category.name, "count": count})

    exports_dir = os.path.join(static_root, "exports", f"event_{event.id}")
    os.makedirs(exports_dir, exist_ok=True)

    timestamp = datetime.utcnow().strftime("%Y%m%d_%H%M%S")
    base_name = f"{event.name}_{category.name}_{count}_{timestamp}".replace("/", "-")
    pdf_path = os.path.join(exports_dir, f"{base_name}.pdf")

    create_ticket_pdf(ticket_images_abs, pdf_path)

    if email:
        try:
            send_ticket_pdf(email, pdf_path, event.name)
            flash(f"Tickets generated and emailed to {email}.", "success")
        except Exception:
            current_app.logger.exception("Email sending failed")
            flash("Tickets generated, but email failed. Download the PDF manually.", "warning")
    else:
        flash("Tickets generated. No email provided.", "info")

    pdf_rel = os.path.relpath(pdf_path, static_root).replace("\\", "/")
    return redirect(url_for("main.download_export", export_path=pdf_rel))


# ─────────────────────────────────────────────
# Export download (PROTECTED)
# ─────────────────────────────────────────────

@main.route("/exports/download")
@login_required
def download_export():
    export_path = request.args.get("export_path", "")

    if not export_path.startswith("exports/"):
        flash("Invalid export path.", "danger")
        return redirect(url_for("main.dashboard"))

    static_root = current_app.static_folder
    abs_path = os.path.join(static_root, export_path)

    if not os.path.exists(abs_path):
        flash("File not found.", "danger")
        return redirect(url_for("main.dashboard"))

    return send_from_directory(
        os.path.dirname(abs_path),
        os.path.basename(abs_path),
        as_attachment=True
    )


# ─────────────────────────────────────────────
# Audit logs (SUPER ADMIN ONLY)
# ─────────────────────────────────────────────

@main.route("/admin/audit-logs")
@login_required
@require_role("super_admin")
def audit_logs():
    page = int(request.args.get("page", 1))
    per_page = 50
    logs = ActivityLog.query.order_by(ActivityLog.created_at.desc()).paginate(page=page, per_page=per_page, error_out=False)
    return render_template("audit_logs.html", logs=logs)


# ─────────────────────────────────────────────
# Live redemption monitoring
# ─────────────────────────────────────────────

@main.route("/redemption-monitor")
@login_required
def redemption_monitor():
    if current_user.role == "super_admin":
        events = Event.query.order_by(Event.date.asc()).all()
    else:
        events = current_user.events.order_by(Event.date.asc()).all()

    return render_template("redemption_monitor.html", events=events)


@main.route("/api/redemption-counts")
@login_required
def redemption_counts():
    if current_user.role == "super_admin":
        event_ids = [e.id for e in Event.query.all()]
    else:
        event_ids = [e.id for e in current_user.events.all()]

    if not event_ids:
        return jsonify([])

    rows = (
        db.session.query(
            Ticket.event_id,
            func.count(Ticket.id).label("total"),
            func.sum(
                case((Ticket.redeemed.is_(True), 1), else_=0)
            ).label("redeemed"),
        )
        .filter(Ticket.event_id.in_(event_ids))
        .group_by(Ticket.event_id)
        .all()
    )

    stats = {r.event_id: {"total": int(r.total or 0), "redeemed": int(r.redeemed or 0)} for r in rows}

    payload = []
    for eid in event_ids:
        payload.append({
            "event_id": eid,
            "total": stats.get(eid, {}).get("total", 0),
            "redeemed": stats.get(eid, {}).get("redeemed", 0),
        })
    return jsonify(payload)


# ─────────────────────────────────────────────
# Ticket redemption (PUBLIC)
# ─────────────────────────────────────────────

@main.route("/events/<int:event_id>/redeem")
def redeem_page(event_id):
    event = Event.query.get_or_404(event_id)
    return render_template("redeem_ticket.html", event=event)


@main.route("/api/events/<int:event_id>/redeem-ticket", methods=["POST"])
def redeem_ticket(event_id):
    event = Event.query.get_or_404(event_id)
    ticket_id = (request.json or {}).get("ticket_id", "").strip()

    if not ticket_id:
        return jsonify({"status": "invalid", "message": "No ticket ID provided"}), 400

    ticket = Ticket.query.filter_by(event_id=event.id, unique_identifier=ticket_id).first()
    if not ticket:
        _log("REDEEM_INVALID_TICKET", target_type="event", target_id=event.id, meta={"ticket_id": ticket_id})
        return jsonify({"status": "invalid", "message": "Invalid ticket"}), 404

    if ticket.redeemed:
        _log("REDEEM_ALREADY_REDEEMED", target_type="ticket", target_id=ticket.id, meta={"event_id": event.id})
        return jsonify({
            "status": "already_redeemed",
            "message": "Ticket already redeemed",
            "ticket_type": ticket.category.name,
            "redeemed_at": ticket.redeemed_at.isoformat()
        })

    ticket.redeemed = True
    ticket.redeemed_at = datetime.utcnow()
    db.session.commit()

    _log("REDEEM_SUCCESS", target_type="ticket", target_id=ticket.id, meta={"event_id": event.id, "category": ticket.category.name})

    return jsonify({
        "status": "success",
        "message": "Ticket redeemed successfully",
        "ticket_type": ticket.category.name
    })

import os
import smtplib
from email.message import EmailMessage


def _smtp_send(msg: EmailMessage):
    mail_server = os.getenv("MAIL_SERVER")
    mail_port = int(os.getenv("MAIL_PORT", 587))
    mail_username = os.getenv("MAIL_USERNAME")
    mail_password = os.getenv("MAIL_PASSWORD")
    use_tls = (os.getenv("MAIL_USE_TLS", "true").lower() == "true")

    if not all([mail_server, mail_port, mail_username, mail_password]):
        raise RuntimeError("Email service not configured (MAIL_SERVER/PORT/USERNAME/PASSWORD missing)")

    with smtplib.SMTP(mail_server, mail_port) as server:
        server.ehlo()
        if use_tls:
            server.starttls()
            server.ehlo()
        server.login(mail_username, mail_password)
        server.send_message(msg)


def send_ticket_pdf(to_email: str, pdf_path: str, event_name: str):
    if not to_email:
        raise ValueError("Recipient email is required")

    default_sender = os.getenv("MAIL_DEFAULT_SENDER", os.getenv("MAIL_USERNAME"))

    if not os.path.exists(pdf_path):
        raise FileNotFoundError("PDF attachment not found")

    msg = EmailMessage()
    msg["Subject"] = f"Your tickets for {event_name}"
    msg["From"] = default_sender
    msg["To"] = to_email

    msg.set_content(
        f"""
Hello,

Attached are the tickets for:

Event: {event_name}

Please print them and present the QR codes at the entrance.

— TicketForge
        """.strip()
    )

    with open(pdf_path, "rb") as f:
        pdf_data = f.read()

    msg.add_attachment(
        pdf_data,
        maintype="application",
        subtype="pdf",
        filename=os.path.basename(pdf_path)
    )

    _smtp_send(msg)


def send_new_user_credentials(to_email: str, username: str, password: str, role: str, event_names=None):
    """
    Sends login credentials to a newly created user.
    """
    if not to_email:
        raise ValueError("User email is required to send credentials")

    default_sender = os.getenv("MAIL_DEFAULT_SENDER", os.getenv("MAIL_USERNAME"))

    events_line = ""
    if event_names:
        events_line = "Assigned events:\n- " + "\n- ".join(event_names)

    msg = EmailMessage()
    msg["Subject"] = "TicketForge – Your account credentials"
    msg["From"] = default_sender
    msg["To"] = to_email

    msg.set_content(
        f"""
Hello,

A TicketForge account has been created for you.

Role: {role}
Username: {username}
Password: {password}

Login URL: (ask the super admin for the system link)

{events_line}

Please change your password after your first login.

— TicketForge
        """.strip()
    )

    _smtp_send(msg)

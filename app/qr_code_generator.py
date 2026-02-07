import os
from typing import Optional, Tuple, List

import qrcode
from flask import current_app
from PIL import Image, ImageDraw, ImageFont

from .models import Ticket, Event, TicketCategory

# Ticket canvas size (px)
W, H = 1654, 496

PALETTE = {
    "navy": "#080826",
    "muted": "#222222",
    "white": "#FFFFFF",
}


def _ensure_dir(path: str) -> None:
    os.makedirs(path, exist_ok=True)


def _hex_to_rgb(h: str) -> Tuple[int, int, int]:
    h = h.lstrip("#")
    return tuple(int(h[i : i + 2], 16) for i in (0, 2, 4))


def _rounded_rect(
    draw: ImageDraw.ImageDraw,
    xy: Tuple[int, int, int, int],
    radius: int,
    fill,
    outline=None,
    width: int = 2,
) -> None:
    draw.rounded_rectangle(list(xy), radius=radius, fill=fill, outline=outline, width=width)


def _load_fonts() -> Tuple[ImageFont.ImageFont, ImageFont.ImageFont, ImageFont.ImageFont]:
    # Try common fonts across Windows/Linux; fallback to default
    candidates = [
        # Windows
        "C:/Windows/Fonts/SegoeUI.ttf",
        "C:/Windows/Fonts/segoeui.ttf",
        "C:/Windows/Fonts/Arial.ttf",
        "arial.ttf",
        # Linux
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    ]

    def first_available(size: int) -> ImageFont.ImageFont:
        for p in candidates:
            try:
                return ImageFont.truetype(p, size)
            except Exception:
                continue
        return ImageFont.load_default()

    title_font = first_available(44)
    body_font = first_available(28)
    small_font = first_available(22)
    return title_font, body_font, small_font


def _wrap_text(
    draw: ImageDraw.ImageDraw, text: str, font: ImageFont.ImageFont, max_w: int
) -> List[str]:
    words = (text or "").split()
    if not words:
        return []

    lines: List[str] = []
    cur = words[0]
    for w in words[1:]:
        test = f"{cur} {w}"
        bbox = draw.textbbox((0, 0), test, font=font)
        if (bbox[2] - bbox[0]) <= max_w:
            cur = test
        else:
            lines.append(cur)
            cur = w
    lines.append(cur)
    return lines


def _load_template(static_root: str, event_template_rel: Optional[str]) -> Optional[Image.Image]:
    """
    Prefer per-event template if provided; fall back to global candidates.
    Returns RGB image or None.
    """
    # 1) Event-specific template
    if event_template_rel:
        abs_path = os.path.join(static_root, event_template_rel.replace("/", os.sep))
        if os.path.exists(abs_path):
            try:
                return Image.open(abs_path).convert("RGB")
            except Exception:
                return None

    # 2) Fallback candidates
    candidates = [
        os.path.join(static_root, "Template.jpg"),
        os.path.join(static_root, "ticket_template.jpg"),
        os.path.join(static_root, "templates", "Template.jpg"),
        os.path.join(static_root, "templates", "ticket_template.jpg"),
        os.path.join(static_root, "assets", "Template.jpg"),
        os.path.join(static_root, "assets", "ticket_template.jpg"),
    ]
    for p in candidates:
        if os.path.exists(p):
            try:
                return Image.open(p).convert("RGB")
            except Exception:
                continue
    return None


def _fit_template_to_ticket(template_rgb: Image.Image) -> Image.Image:
    """
    Fit template into (W,H) WITHOUT cropping (contain/letterbox).
    Preserves the full template (important for QR whitespace and logo placement).
    """
    tw, th = template_rgb.size
    if tw <= 0 or th <= 0:
        return Image.new("RGB", (W, H), (255, 255, 255))

    scale = min(W / tw, H / th)
    nw, nh = int(tw * scale), int(th * scale)

    resized = template_rgb.resize((nw, nh), Image.Resampling.LANCZOS)
    canvas_img = Image.new("RGB", (W, H), (255, 255, 255))
    ox = (W - nw) // 2
    oy = (H - nh) // 2
    canvas_img.paste(resized, (ox, oy))
    return canvas_img


def generate_ticket_assets(ticket: Ticket, event: Event, category: TicketCategory):
    """
    Generates and saves:
      - QR code image under static/qr_codes/event_<id>/
      - Ticket image under static/tickets/event_<id>/

    Returns:
      (qr_rel_path, ticket_rel_path) both relative to static/
    """
    static_root = current_app.static_folder

    qr_dir = os.path.join(static_root, "qr_codes", f"event_{event.id}")
    ticket_dir = os.path.join(static_root, "tickets", f"event_{event.id}")
    _ensure_dir(qr_dir)
    _ensure_dir(ticket_dir)

    # ── Build QR code ──────────────────────────────────────────────────────
    qr = qrcode.QRCode(version=1, box_size=10, border=2)
    qr.add_data(ticket.unique_identifier)
    qr.make(fit=True)
    qr_img = qr.make_image(fill_color="black", back_color="white").convert("RGB")

    qr_filename = f"{ticket.unique_identifier}.png"
    qr_path = os.path.join(qr_dir, qr_filename)
    qr_img.save(qr_path)

    # ── Load template (event-specific preferred) ────────────────────────────
    tpl_rel = getattr(event, "ticket_template_path", None)
    template = _load_template(static_root, tpl_rel)

    if template is None:
        base = Image.new("RGB", (W, H), (245, 245, 245))
    else:
        base = _fit_template_to_ticket(template)

    ticket_rgba = base.convert("RGBA")
    draw = ImageDraw.Draw(ticket_rgba)

    title_font, body_font, small_font = _load_fonts()
    navy = _hex_to_rgb(PALETTE["navy"])
    muted = _hex_to_rgb(PALETTE["muted"])
    white = _hex_to_rgb(PALETTE["white"])

    # ── Layout constants ───────────────────────────────────────────────────
    margin = int(W * 0.03)  # outer padding
    gap = int(W * 0.02)     # gap between textbox and QR

    # QR placement (right side)
    qr_size = int(H * 0.80)
    qr_size = max(220, min(qr_size, 420))
    qr_img2 = qr_img.resize((qr_size, qr_size), Image.Resampling.NEAREST)

    qr_x0 = W - margin - qr_size
    qr_y0 = (H - qr_size) // 2

    # ── ✅ SMALLER TEXTBOX (reduced width + height) ─────────────────────────
    # Keeps left logo area clear and avoids QR collision
    logo_safe_w = int(W * 0.26)

    left_bound = logo_safe_w + margin
    right_bound = qr_x0 - gap

    # If bounds collapse (weird template/placement), fall back to a safe center band
    if right_bound <= left_bound + 80:
        left_bound = int(W * 0.30)
        right_bound = int(W * 0.70)

    # Smaller box size knobs (tune these)
    box_w = int(W * 0.34)  # ↓ width  (try 0.28–0.40)
    box_h = int(H * 0.62)  # ↓ height (try 0.50–0.75)

    center_x = (left_bound + right_bound) // 2
    center_y = H // 2

    # Compute box coords (clamp to bounds)
    box_x0 = center_x - (box_w // 2)
    box_x1 = center_x + (box_w // 2)
    box_y0 = center_y - (box_h // 2)
    box_y1 = center_y + (box_h // 2)

    # Horizontal clamp
    if box_x0 < left_bound:
        box_x0 = left_bound
        box_x1 = box_x0 + box_w
    if box_x1 > right_bound:
        box_x1 = right_bound
        box_x0 = box_x1 - box_w

    # Vertical clamp
    top_bound = margin
    bottom_bound = H - margin
    if box_y0 < top_bound:
        box_y0 = top_bound
        box_y1 = box_y0 + box_h
    if box_y1 > bottom_bound:
        box_y1 = bottom_bound
        box_y0 = box_y1 - box_h

    # Draw textbox
    _rounded_rect(
        draw,
        (box_x0, box_y0, box_x1, box_y1),
        radius=26,
        fill=(*white, 245),
        outline=navy,
        width=3,
    )

    tx = box_x0 + 26
    ty = box_y0 + 22
    max_text_w = (box_x1 - box_x0) - 52

    # ── Text content ───────────────────────────────────────────────────────
    event_name = (event.name or "EVENT").strip()
    name_lines = _wrap_text(draw, event_name.upper(), title_font, max_text_w)[:2]
    for i, line in enumerate(name_lines):
        draw.text((tx, ty + i * 52), line, font=title_font, fill=navy)
    ty += 52 * len(name_lines) + 16

    if getattr(event, "date", None):
        dt = event.date.strftime("%a, %d %b %Y %H:%M")
        for line in _wrap_text(draw, f"Date: {dt}", body_font, max_text_w):
            draw.text((tx, ty), line, font=body_font, fill=muted)
            ty += 38
        ty += 6

    if getattr(event, "venue", None):
        for line in _wrap_text(draw, f"Venue: {event.venue}", body_font, max_text_w):
            draw.text((tx, ty), line, font=body_font, fill=muted)
            ty += 38
        ty += 6

    cat_name = (category.name or "").strip()
    if cat_name:
        draw.text((tx, ty), f"Category: {cat_name}", font=body_font, fill=muted)
        ty += 38

    if category.price is not None:
        draw.text((tx, ty), f"Price: {category.price}", font=body_font, fill=muted)
        ty += 38

    draw.text(
        (tx, box_y1 - 48),
        " ",
        font=small_font,
        fill=navy,
    )

    # Paste QR on the right (over the template white space)
    ticket_rgba.paste(qr_img2, (qr_x0, qr_y0))

    # ── Save ticket image ──────────────────────────────────────────────────
    ticket_filename = f"{ticket.unique_identifier}_ticket.png"
    ticket_path = os.path.join(ticket_dir, ticket_filename)
    ticket_rgba.convert("RGB").save(ticket_path)

    qr_rel = os.path.relpath(qr_path, static_root).replace("\\", "/")
    ticket_rel = os.path.relpath(ticket_path, static_root).replace("\\", "/")
    return qr_rel, ticket_rel

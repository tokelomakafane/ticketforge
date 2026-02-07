import os
from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas
from reportlab.lib.units import cm
from PIL import Image

# Ticket size (14cm x 4.2cm)
TICKET_W_CM = 14
TICKET_H_CM = 4.2

# Page layout
PAGE_MARGIN_CM = 1.5
VERTICAL_GAP_CM = 0.4


def create_ticket_docx(*args, **kwargs):
    """
    DOCX export is intentionally disabled.

    We keep this function ONLY so that any old imports
    do not crash the application.
    """
    raise RuntimeError(
        "DOCX export is disabled. Tickets are generated directly as PDF."
    )


def convert_docx_to_pdf(*args, **kwargs):
    """
    Deprecated.

    PDF generation is now done directly via ReportLab.
    This function is intentionally a no-op.
    """
    pass


def create_ticket_pdf(ticket_images_abs, pdf_path):
    """
    Generate a printable A4 PDF directly from ticket images.

    - No Microsoft Word
    - No COM
    - Safe for Flask threads
    - Works on Windows, Linux, servers, Docker
    """

    os.makedirs(os.path.dirname(pdf_path), exist_ok=True)

    c = canvas.Canvas(pdf_path, pagesize=A4)
    page_width, page_height = A4

    y = page_height - PAGE_MARGIN_CM * cm

    for img_path in ticket_images_abs:
        if not os.path.exists(img_path):
            continue

        # Open image to preserve aspect ratio
        img = Image.open(img_path)
        iw, ih = img.size
        aspect = iw / ih

        draw_w = TICKET_W_CM * cm
        draw_h = draw_w / aspect

        # New page if needed
        if y - draw_h < PAGE_MARGIN_CM * cm:
            c.showPage()
            y = page_height - PAGE_MARGIN_CM * cm

        x = (page_width - draw_w) / 2
        y -= draw_h

        c.drawImage(
            img_path,
            x,
            y,
            draw_w,
            draw_h,
            preserveAspectRatio=True,
            mask='auto'
        )

        y -= VERTICAL_GAP_CM * cm

    c.save()

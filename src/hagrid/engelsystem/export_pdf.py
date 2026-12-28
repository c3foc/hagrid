from django.utils import timezone
from django.utils.html import escape
from reportlab.lib.styles import ParagraphStyle
from reportlab.platypus import Paragraph

from hagrid.products.pdf_code import Document

TITLE_STYLE = ParagraphStyle("shifttitle", fontSize=18, leading=22, fontName="SpaceMonoBold")
INFO_STYLE = ParagraphStyle("shiftinfo", fontSize=11, leading=15, fontName="SpaceMono")
ANGEL_TYPE_STYLE = ParagraphStyle("angeltype", fontSize=13, leading=17, fontName="SpaceMonoBold")

ROW_HEIGHT = 22
CHECKBOX_SIZE = 12


def draw_paragraph(doc: Document, text: str, style: ParagraphStyle):
    paragraph = Paragraph(escape(text), style=style)
    _, height = paragraph.wrap(doc.w - doc.ml - doc.mr, doc.h)
    paragraph.drawOn(doc.canvas, doc.x, doc.y - height)
    doc.y -= height


def draw_row(doc: Document, text: str, checkbox=True):
    baseline = doc.y - 15
    # the canvas font is reset on every new page
    doc.canvas.setFont("SpaceMono", 12)
    if checkbox:
        doc.canvas.rect(doc.x, baseline - 2, CHECKBOX_SIZE, CHECKBOX_SIZE, fill=0)
    doc.canvas.drawString(doc.x + CHECKBOX_SIZE + 10, baseline, text)
    doc.y -= ROW_HEIGHT


def draw_page_header(doc: Document, shift, heading: str):
    """Repeat the shift info on every page, as pages may be handed out separately."""
    starts_at = timezone.localtime(shift["starts_at"])
    ends_at = timezone.localtime(shift["ends_at"])

    draw_paragraph(doc, shift["name"], TITLE_STYLE)
    draw_paragraph(
        doc, f"{starts_at:%a %d.%m.%Y %H:%M}–{ends_at:%H:%M}, {shift['location']}", INFO_STYLE
    )
    doc.y -= 16
    draw_paragraph(doc, heading, ANGEL_TYPE_STYLE)
    doc.y -= 4


def generate_shift_pdf(shift, filename: str):
    """Render the attendance list of a shift, one page per angel type, and return the PDF bytes."""
    doc = Document(filename)

    if not shift["angel_types"]:
        draw_page_header(doc, shift, "No angels needed")

    for index, angel_type in enumerate(shift["angel_types"]):
        angels = angel_type["angels"]
        heading = f"{angel_type['name']} ({len(angels)}/{angel_type['needs']})"

        if index > 0:
            doc.new_page()
        draw_page_header(doc, shift, heading)

        if not angels:
            draw_row(doc, "Nobody signed up", checkbox=False)
        for angel in angels:
            if doc.y < doc.mb + ROW_HEIGHT:
                doc.new_page()
                draw_page_header(doc, shift, f"{heading}, continued")
            draw_row(doc, angel)

    return doc.wrap_up()

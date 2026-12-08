"""Shared PDF styling and diagram primitives for the submission report.

Adapted from Juniper's build_submission_report.py / report_diagrams.py. Build the
B1 report by importing p(), table(), make_footer() and box()/arrow() from here.
Requires the `report` extra: pip install -e .[report]
"""

import math
from collections.abc import Callable, Sequence
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.pdfgen.canvas import Canvas
from reportlab.platypus.doctemplate import BaseDocTemplate
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.platypus import Paragraph, Table, TableStyle

INK = colors.HexColor("#183344")
TEAL = colors.HexColor("#146B73")
PALE = colors.HexColor("#EAF3F4")
GRAY = colors.HexColor("#50616B")

styles = getSampleStyleSheet()
styles.add(ParagraphStyle("ReportTitle", fontName="Helvetica-Bold", fontSize=27,
                          leading=31, textColor=INK, spaceAfter=14))
styles.add(ParagraphStyle("Deck", fontName="Helvetica", fontSize=12,
                          leading=17, textColor=GRAY, spaceAfter=15))
styles.add(ParagraphStyle("SectionTitle", fontName="Helvetica-Bold", fontSize=18,
                          leading=23, textColor=INK, spaceAfter=13))
styles.add(ParagraphStyle("Subhead", fontName="Helvetica-Bold", fontSize=11,
                          leading=15, textColor=TEAL, spaceBefore=10, spaceAfter=5))
styles.add(ParagraphStyle("Copy", fontName="Helvetica", fontSize=10,
                          leading=14, textColor=INK, spaceAfter=8))
styles.add(ParagraphStyle("SmallCopy", parent=styles["Copy"], fontSize=8.3,
                          leading=11, spaceAfter=5))
styles.add(ParagraphStyle("Cell", parent=styles["Copy"], fontSize=9,
                          leading=12, spaceAfter=0))
styles.add(ParagraphStyle("HeaderCell", parent=styles["Cell"],
                          fontName="Helvetica-Bold", textColor=colors.white))


def p(text: str, style: str = "Copy") -> Paragraph:
    return Paragraph(text, styles[style])


def table(rows: Sequence[Sequence[object]], widths: Sequence[float]) -> Table:
    """Striped table; first row is the header. Cell text is escaped."""
    cells = [[p(escape(str(x)), "HeaderCell" if i == 0 else "Cell")
              for x in row] for i, row in enumerate(rows)]
    obj = Table(cells, colWidths=widths, repeatRows=1, hAlign="LEFT")
    obj.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), TEAL),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [PALE, colors.white]),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("LEFTPADDING", (0, 0), (-1, -1), 9),
        ("RIGHTPADDING", (0, 0), (-1, -1), 9),
        ("TOPPADDING", (0, 0), (-1, -1), 8),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 8),
        ("LINEBELOW", (0, -1), (-1, -1), 0.5, colors.HexColor("#CFDDE0")),
    ]))
    return obj


def make_footer(label: str) -> Callable[[Canvas, BaseDocTemplate], None]:
    """Return a SimpleDocTemplate onPage callback that prints label and page number."""
    def footer(canvas: Canvas, doc: BaseDocTemplate) -> None:
        canvas.setStrokeColor(colors.HexColor("#CCDADD"))
        canvas.line(48, 40, 564, 40)
        canvas.setFont("Helvetica", 8)
        canvas.setFillColor(GRAY)
        canvas.drawString(48, 26, label)
        canvas.drawRightString(564, 26, str(doc.page))
    return footer


def arrow(canvas: Canvas, x1: float, y1: float, x2: float, y2: float,
          dashed: bool = False) -> None:
    canvas.setStrokeColor(INK)
    canvas.setFillColor(INK)
    canvas.setLineWidth(0.8)
    if dashed:
        canvas.setDash(3, 2)
    else:
        canvas.setDash()
    canvas.line(x1, y1, x2, y2)
    canvas.setDash()
    angle = math.atan2(y2 - y1, x2 - x1)
    shape = canvas.beginPath()
    shape.moveTo(x2, y2)
    for delta in (-0.5, 0.5):
        shape.lineTo(x2 - 5 * math.cos(angle + delta), y2 - 5 * math.sin(angle + delta))
    shape.close()
    canvas.drawPath(shape, fill=1, stroke=0)


def box(canvas: Canvas, x: float, y: float, width: float, height: float,
        text: str) -> None:
    canvas.setFillColor(PALE)
    canvas.setStrokeColor(TEAL)
    canvas.roundRect(x, y, width, height, 5, fill=1, stroke=1)
    canvas.setFillColor(INK)
    canvas.setFont("Helvetica", 8)
    lines = text.split("\n")
    for i, line in enumerate(lines):
        canvas.drawCentredString(x + width / 2, y + height / 2 + (len(lines) - 1) * 5 - i * 10 - 3, line)

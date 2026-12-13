"""In-memory PDF export of an approved snapshot. No API or database writes."""
from html import escape
from io import BytesIO
from pathlib import Path
import re

import reportlab
from reportlab.lib.colors import HexColor
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import ParagraphStyle
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import KeepTogether, Paragraph, SimpleDocTemplate, Table, TableStyle

from reports import COLORS, local_time
from standards import PRIORITY, BRAND, LOGO, LOCATION

DISCLAIMER = ("This demonstration audit contains fictional observations and does not "
              "represent actual violations at Wolf Creek Golf Club.")
GREEN = "#103f36"
FONTS = Path(reportlab.__file__).parent / "fonts"
pdfmetrics.registerFont(TTFont("Audit", str(FONTS / "Vera.ttf")))
pdfmetrics.registerFont(TTFont("AuditBold", str(FONTS / "VeraBd.ttf")))
pdfmetrics.registerFontFamily("Audit", normal="Audit", bold="AuditBold")


def filename(record, number):
    location = re.sub(r"[^A-Za-z0-9]+", "-", record["location"]).strip("-") or "FieldAudit"
    return f"{location}-Report-{number}-{record['audit_date']}.pdf"


def paragraph(text, **options):
    base = dict(fontName="Audit", fontSize=10, leading=15, textColor=HexColor("#173931"),
                spaceAfter=5, splitLongWords=True, allowOrphans=False, allowWidows=False)
    return Paragraph(text, ParagraphStyle("audit", **(base | options)))


def field(label, value):
    text = escape(value).replace("\n", "<br/>")
    return paragraph(f"<b>{escape(label)}</b> · {text}")


def heading(text):
    return paragraph(text, fontName="AuditBold", fontSize=14, leading=20,
                     spaceBefore=10, spaceAfter=8, keepWithNext=True)


def counts(items):
    cells = []
    style = [("VALIGN", (0, 0), (-1, -1), "MIDDLE")]
    for index, level in enumerate(PRIORITY):
        bg, fg = COLORS[level]
        total = sum(item["severity"] == level for item in items)
        cells.append(paragraph(f"<b>{level} · {total}</b>", textColor=HexColor(fg),
                               alignment=1, spaceAfter=0))
        style.append(("BACKGROUND", (index, 0), (index, 0), HexColor(bg)))
    return Table([cells], colWidths=[129]*4, rowHeights=[28], style=TableStyle(style))


def finding(item):
    bg, fg = COLORS[item["severity"]]
    title = paragraph(f"{escape(item['severity'])} · {escape(item['category'])}",
                      fontName="AuditBold", textColor=HexColor(fg), backColor=HexColor(bg),
                      borderPadding=6, borderRadius=6, leftIndent=6, rightIndent=6,
                      spaceBefore=17, spaceAfter=12, keepWithNext=True)
    rows = [title, field("Applicable demonstration standard", item["standard"]),
            field("Original response", item["response"])]
    rows.extend(field(source, value) for source, value in item["evidence"].items())
    rows.extend([field("Suggested action", item["action"]), field("Suggested deadline", item["deadline"])])
    return KeepTogether(rows)


def render_pdf(record, number):
    output = BytesIO()
    doc = SimpleDocTemplate(output, pagesize=letter, leftMargin=42, rightMargin=42,
                            topMargin=85, bottomMargin=57, title=f"Approved field audit #{number}",
                            author="BroadPeak Investment Group")

    def page(canvas, document):
        canvas.saveState()
        canvas.setFillColor(HexColor(GREEN))
        canvas.roundRect(42, 714, 528, 44, 9, fill=1, stroke=0)
        canvas.setFillColor(HexColor("#101925"))
        canvas.roundRect(42, 714, 151, 44, 8, fill=1, stroke=0)
        canvas.drawImage(str(BRAND), 54, 722, 126, 28, mask="auto", preserveAspectRatio=True)
        canvas.setFillColorRGB(1, 1, 1)
        if record["location"] == LOCATION:
            canvas.roundRect(505, 716, 60, 40, 6, fill=1, stroke=0)
            canvas.drawImage(str(LOGO), 509, 718, 52, 36, mask="auto", preserveAspectRatio=True)
        canvas.setFont("AuditBold", 14)
        canvas.drawString(210, 731, "FieldAudit AI")
        canvas.setFont("Audit", 10)
        canvas.drawRightString(488, 732, "Proof of concept")
        canvas.setStrokeColor(HexColor("#c6dcd4"))
        canvas.line(48, 46, 564, 46)
        canvas.setFillColor(HexColor(GREEN))
        canvas.setFont("Audit", 9)
        canvas.drawString(48, 29, f"Demo audit · Report #{number}")
        canvas.drawRightString(564, 29, f"Page {document.page}")
        canvas.restoreState()

    items = record["findings"]
    story = [heading(f"Approved field audit #{number}"),
             paragraph("<b>Disclaimer</b> · " + escape(DISCLAIMER.replace("Wolf Creek Golf Club", record["location"])), backColor=HexColor("#f2f6f4"),
                       borderPadding=7, leftIndent=7, rightIndent=7, spaceBefore=8, spaceAfter=14),
             field("Location", record["location"]), field("Address", record["address"]),
             field("Visit", record["audit_date"]), field("Approved by", record["consultant"]),
             field("Approved at", local_time(record["approved_at"])),
             heading("Assessment summary"),
             paragraph(f"<b>Total findings · {len(items)}</b> &nbsp; | &nbsp; Unanswered questions · 0"
                       " &nbsp; | &nbsp; <b>Approved</b>", keepWithNext=True),
             counts(items)]
    story.extend(finding(item) for item in items)
    if not items:
        story.append(paragraph("No supported findings. This does not certify compliance.", spaceBefore=10))
    story.append(heading("Consultant record"))
    for name, answer in record["answers"].items():
        group = [field(name, answer["response"])]
        if answer["observations"]:
            group.append(field("Observation", answer["observations"]))
        for reply in record["clarifications"].get(name, []):
            if reply.get("heading"):
                group.append(field(reply["heading"], reply["explanation"]))
            group.extend([field("Question", reply["question"]), field("Answer", reply["answer"])])
        story.append(KeepTogether(group))
    if record["photo_description"]:
        story.append(field("Written photo description", record["photo_description"]))
    doc.build(story, onFirstPage=page, onLaterPages=page)
    return output.getvalue()

"""Client-facing PDF report built with ReportLab."""

import io
from pathlib import Path
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import Image, KeepTogether, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

LOGO = Path(__file__).parent / "assets" / "tryone-logo.png"
FONT_DIR = Path("/usr/share/fonts/truetype/dejavu")
LIME, CHARCOAL = colors.HexColor("#83D161"), colors.HexColor("#545454")
URLS_PER_ISSUE = 25


def _fonts() -> tuple[str, str]:
    """DejaVu covers far more characters than the built-in fonts; fall back if it is absent."""
    try:
        pdfmetrics.registerFont(TTFont("DejaVu", str(FONT_DIR / "DejaVuSans.ttf")))
        pdfmetrics.registerFont(TTFont("DejaVu-Bold", str(FONT_DIR / "DejaVuSans-Bold.ttf")))
        pdfmetrics.registerFontFamily("DejaVu", normal="DejaVu", bold="DejaVu-Bold")
        return "DejaVu", "DejaVu-Bold"
    except Exception:
        return "Helvetica", "Helvetica-Bold"


def build_pdf(data: dict) -> bytes:
    regular, bold = _fonts()
    body = ParagraphStyle(
        "body", fontName=regular, fontSize=9, leading=13, textColor=colors.HexColor("#222222"), splitLongWords=1
    )
    small = ParagraphStyle("small", parent=body, fontSize=7.5, leading=10, textColor=CHARCOAL, wordWrap="CJK")
    h1 = ParagraphStyle("h1", parent=body, fontName=bold, fontSize=20, leading=25, spaceAfter=4)
    h2 = ParagraphStyle("h2", parent=body, fontName=bold, fontSize=13, leading=17, spaceBefore=14, spaceAfter=6)
    h3 = ParagraphStyle("h3", parent=body, fontName=bold, fontSize=10, leading=14, spaceBefore=8, spaceAfter=2)

    def p(text, style=body):
        return Paragraph(escape(str(text)), style)

    def table(rows, widths):
        t = Table([[p(c) for c in row] for row in rows], colWidths=widths, hAlign="LEFT")
        t.setStyle(
            TableStyle(
                [
                    ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#DDDDDD")),
                    ("BACKGROUND", (0, 0), (0, -1), colors.HexColor("#F3F8F0")),
                    ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ]
            )
        )
        return t

    story = []
    if LOGO.exists():
        story.append(Image(str(LOGO), width=46 * mm, height=26.3 * mm, hAlign="LEFT"))
    scores = data["scores"]
    story += [
        p("Technical SEO Audit Report", h1),
        p(data["project"]["name"], h3),
        table(
            [
                ["Website", data["start_url"]],
                ["Description", data["project"]["description"] or "-"],
                ["Audit date", data["audit_date"]],
                ["Crawl status", data["status"]],
                *([["Prepared for", data["prepared_for"]]] if data.get("prepared_for") else []),
            ],
            [35 * mm, 135 * mm],
        ),
        p("Crawl summary", h2),
        table([[k, v] for k, v in data["summary"].items()], [70 * mm, 40 * mm]),
        p(f"SEO health score: {scores.get('overall', 'not available')} / 100", h2),
        table(
            [
                [label, scores.get(key) if scores.get(key) is not None else "n/a"]
                for label, key in (
                    ("Technical SEO", "technical_seo"),
                    ("On-page", "on_page"),
                    ("Crawlability", "crawlability"),
                    ("Metadata", "metadata"),
                    ("Content structure", "content_structure"),
                    ("Link health", "link_health"),
                )
            ],
            [70 * mm, 40 * mm],
        ),
        Spacer(1, 4),
        p(
            "The score is calculated from the checks in this report. It is not a Google score and does not predict rankings "
            "or traffic.",
            small,
        ),
    ]
    for severity, heading in (
        ("critical", "Critical issues"),
        ("warning", "Warnings"),
        ("recommendation", "Recommendations"),
        ("info", "Informational observations"),
    ):
        groups: dict[str, list] = {}
        for issue in data["issues"]:
            if issue["severity"] == severity:
                groups.setdefault(issue["code"], []).append(issue)
        story.append(p(f"{heading} ({sum(len(g) for g in groups.values())})", h2))
        if not groups:
            story.append(p("None detected."))
        for group in sorted(groups.values(), key=len, reverse=True):
            first = group[0]
            story.append(
                KeepTogether(
                    [
                        p(f"{first['title']} - {len(group)} URL(s) - {first['kind']}", h3),
                        p(f"Why it matters: {first['why']}"),
                        p(f"Suggested fix: {first['fix']}"),
                    ]
                )
            )
            for issue in group[:URLS_PER_ISSUE]:
                mark = " [marked resolved]" if issue["resolved"] else ""
                story.append(p(f"• {issue['url']}{mark} — {issue['explanation'][:300]}", small))
            if len(group) > URLS_PER_ISSUE:
                story.append(p(f"…and {len(group) - URLS_PER_ISSUE} more. The CSV and JSON exports list every URL.", small))

    def footer(canvas, doc):
        canvas.saveState()
        canvas.setFillColor(LIME)
        canvas.rect(20 * mm, 14 * mm, 170 * mm, 0.6, stroke=0, fill=1)
        canvas.setFont(regular, 7.5)
        canvas.setFillColor(CHARCOAL)
        canvas.drawString(20 * mm, 9 * mm, "Generated with TRYONE OpenSEO — Tryone Digital Labs")
        canvas.drawRightString(190 * mm, 9 * mm, f"Page {doc.page}")
        canvas.restoreState()

    out = io.BytesIO()
    doc = SimpleDocTemplate(
        out,
        pagesize=A4,
        leftMargin=20 * mm,
        rightMargin=20 * mm,
        topMargin=18 * mm,
        bottomMargin=22 * mm,
        title=f"SEO audit - {data['project']['name']}",
        author="TRYONE OpenSEO",
    )
    doc.build(story, onFirstPage=footer, onLaterPages=footer)
    return out.getvalue()

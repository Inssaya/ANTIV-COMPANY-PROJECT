# Built by Yassine Sinif - AI & Data Engineer Intern - Aptiv, Tangier
# Development period: 1 July 2026 - 21 August 2026

"""Render a stored weekly report as a PDF.

The report row already holds everything: `data` (figures and chart series, all
computed by the platform's own tools) and `narrative` (the prose the model
wrote around them). This module only lays that out — it never recomputes a
number and never calls the LLM, so a PDF downloaded months later is identical
to the report as it was generated.

ReportLab's platypus flowables are used rather than an HTML-to-PDF engine: no
headless browser in the image, no network, deterministic output, and it works
on the same CPU-only container as everything else.
"""
from __future__ import annotations

import io
from datetime import datetime

from reportlab.lib import colors
from reportlab.lib.enums import TA_LEFT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import (
    KeepTogether,
    PageBreak,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)

# The console's palette, so a printed report is recognisably the same product.
ACCENT = colors.HexColor("#e56207")
INK = colors.HexColor("#131820")
INK_SOFT = colors.HexColor("#4c5665")
INK_FAINT = colors.HexColor("#7e8896")
RULE = colors.HexColor("#d8dde3")
BAND = colors.HexColor("#f4f6f8")
OK = colors.HexColor("#148a4e")
BAD = colors.HexColor("#d33638")


def _styles() -> dict[str, ParagraphStyle]:
    base = getSampleStyleSheet()
    return {
        "title": ParagraphStyle(
            "title", parent=base["Title"], fontName="Helvetica-Bold",
            fontSize=20, leading=24, textColor=INK, alignment=TA_LEFT, spaceAfter=2,
        ),
        "subtitle": ParagraphStyle(
            "subtitle", parent=base["Normal"], fontName="Helvetica",
            fontSize=9, leading=13, textColor=INK_FAINT, spaceAfter=10,
        ),
        "h2": ParagraphStyle(
            "h2", parent=base["Heading2"], fontName="Helvetica-Bold",
            fontSize=11, leading=14, textColor=ACCENT, spaceBefore=14, spaceAfter=6,
        ),
        "body": ParagraphStyle(
            "body", parent=base["Normal"], fontName="Helvetica",
            fontSize=9.5, leading=14, textColor=INK_SOFT, spaceAfter=4,
        ),
        "bullet": ParagraphStyle(
            "bullet", parent=base["Normal"], fontName="Helvetica",
            fontSize=9.5, leading=14, textColor=INK_SOFT, leftIndent=10, bulletIndent=2, spaceAfter=3,
        ),
        "tile_label": ParagraphStyle(
            "tile_label", parent=base["Normal"], fontName="Helvetica",
            fontSize=7, leading=9, textColor=INK_FAINT,
        ),
        "tile_value": ParagraphStyle(
            "tile_value", parent=base["Normal"], fontName="Helvetica-Bold",
            fontSize=16, leading=19, textColor=INK,
        ),
        "tile_caption": ParagraphStyle(
            "tile_caption", parent=base["Normal"], fontName="Helvetica",
            fontSize=7, leading=9, textColor=INK_FAINT,
        ),
    }


def _fmt(value, suffix: str = "") -> str:
    if value is None:
        return "—"
    if isinstance(value, float):
        return f"{value:g}{suffix}"
    return f"{value}{suffix}"


def _delta_caption(value: float | int | None, unit: str, lower_is_better: bool = True) -> str:
    """'▲ 3 h worse' — direction AND judgement, so the reader never has to
    remember whether up is good for this particular measure."""
    if not value:
        return "same as previous week"
    better = (value < 0) if lower_is_better else (value > 0)
    arrow = "▲" if value > 0 else "▼"
    return f"{arrow} {abs(value)}{unit} {'better' if better else 'worse'} vs previous week"


def _kpi_tiles(data: dict, st: dict) -> Table:
    overall = data.get("overall", {})
    delta = data.get("delta", {})
    tiles = [
        ("INTERVENTIONS", _fmt(overall.get("interventions")),
         _delta_caption(delta.get("interventions"), "", lower_is_better=True)),
        ("DOWNTIME", _fmt(overall.get("downtime_hours"), " h"),
         _delta_caption(delta.get("downtime_hours"), " h", lower_is_better=True)),
        ("AVAILABILITY", _fmt(overall.get("availability_pct"), "%"), "vs planned time"),
        ("MTTR", _fmt(overall.get("mttr_minutes"), " min"), "mean time to repair"),
    ]
    cells = [[
        [Paragraph(label, st["tile_label"]),
         Paragraph(value, st["tile_value"]),
         Paragraph(caption, st["tile_caption"])]
        for label, value, caption in tiles
    ]]
    table = Table(cells, colWidths=[42.5 * mm] * 4)
    table.setStyle(TableStyle([
        ("BOX", (0, 0), (-1, -1), 0.5, RULE),
        ("INNERGRID", (0, 0), (-1, -1), 0.5, RULE),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("LEFTPADDING", (0, 0), (-1, -1), 7),
        ("RIGHTPADDING", (0, 0), (-1, -1), 7),
        ("TOPPADDING", (0, 0), (-1, -1), 7),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 7),
        # The accent rule on top of each tile mirrors the console's stat cards.
        ("LINEABOVE", (0, 0), (-1, 0), 1.4, ACCENT),
    ]))
    return table


def _data_table(headers: list[str], rows: list[list[str]], widths: list[float]) -> Table:
    table = Table([headers] + rows, colWidths=widths, repeatRows=1)
    style = [
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("FONTSIZE", (0, 0), (-1, 0), 7),
        ("TEXTCOLOR", (0, 0), (-1, 0), INK_FAINT),
        ("LINEBELOW", (0, 0), (-1, 0), 0.7, RULE),
        ("FONTNAME", (0, 1), (-1, -1), "Helvetica"),
        ("FONTSIZE", (0, 1), (-1, -1), 8.5),
        ("TEXTCOLOR", (0, 1), (-1, -1), INK_SOFT),
        ("ALIGN", (1, 0), (-1, -1), "RIGHT"),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("TOPPADDING", (0, 0), (-1, -1), 5),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
        ("LEFTPADDING", (0, 0), (-1, -1), 6),
        ("RIGHTPADDING", (0, 0), (-1, -1), 6),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, BAND]),
    ]
    table.setStyle(TableStyle(style))
    return table


def _bar_chart_table(chart: dict, st: dict, max_rows: int = 8) -> list:
    """A chart series drawn as a labelled bar table.

    Deliberately not a raster image: bars made of table cells stay crisp at any
    zoom, keep the numbers selectable/searchable in the PDF, and add no image
    dependency. The bar is a filled cell whose width is proportional to value.
    """
    rows = (chart.get("data") or [])[:max_rows]
    if not rows:
        return []
    x_key, v_key = chart.get("x_key"), chart.get("value_key")
    values = [float(r.get(v_key) or 0) for r in rows]
    peak = max(values) or 1.0

    body = []
    for row, value in zip(rows, values):
        label = str(row.get(x_key, ""))[:28]
        # 52mm of track: the filled portion encodes the value.
        filled = max(0.6, (value / peak) * 52)
        bar = Table([[""]], colWidths=[filled * mm], rowHeights=[3.2 * mm])
        bar.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, -1), ACCENT),
            ("LEFTPADDING", (0, 0), (-1, -1), 0),
            ("RIGHTPADDING", (0, 0), (-1, -1), 0),
            ("TOPPADDING", (0, 0), (-1, -1), 0),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 0),
        ]))
        body.append([Paragraph(label, st["body"]), bar, Paragraph(_fmt(round(value, 1)), st["body"])])

    table = Table(body, colWidths=[58 * mm, 56 * mm, 16 * mm])
    table.setStyle(TableStyle([
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("ALIGN", (2, 0), (2, -1), "RIGHT"),
        ("LEFTPADDING", (1, 0), (1, -1), 0),
        ("TOPPADDING", (0, 0), (-1, -1), 2),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 2),
    ]))
    return [Paragraph(chart.get("title", ""), st["h2"]), table]


def _narrative_block(narrative: dict, st: dict) -> list:
    story: list = []
    summary = narrative.get("executive_summary")
    sections = [
        ("Went well", narrative.get("highlights")),
        ("Needs attention", narrative.get("concerns")),
        ("Recommended actions", narrative.get("recommendations")),
    ]
    if not summary and not any(items for _, items in sections):
        return story

    story.append(Paragraph("Summary", st["h2"]))
    if summary:
        story.append(Paragraph(summary, st["body"]))
    for heading, items in sections:
        if not items:
            continue
        story.append(Spacer(1, 4))
        story.append(Paragraph(f"<b>{heading}</b>", st["body"]))
        for item in items:
            story.append(Paragraph(item, st["bullet"], bulletText="•"))
    return story


def _header_footer(canvas, doc) -> None:
    """APTIV wordmark top-left, page number bottom-right, on every page."""
    canvas.saveState()
    width, _ = A4

    canvas.setFillColor(ACCENT)
    canvas.circle(20 * mm, doc.pagesize[1] - 14 * mm, 0.9 * mm, fill=1, stroke=0)
    canvas.setFont("Helvetica-Bold", 10)
    canvas.setFillColor(INK)
    canvas.drawString(23 * mm, doc.pagesize[1] - 15.4 * mm, "APTIV")
    text_width = canvas.stringWidth("APTIV", "Helvetica-Bold", 10)
    canvas.setFillColor(ACCENT)
    canvas.circle(23 * mm + text_width + 2.2 * mm, doc.pagesize[1] - 14 * mm, 0.9 * mm, fill=1, stroke=0)

    canvas.setFont("Helvetica", 7.5)
    canvas.setFillColor(INK_FAINT)
    canvas.drawRightString(width - 18 * mm, doc.pagesize[1] - 15.4 * mm, "Maintenance weekly report")
    canvas.setStrokeColor(RULE)
    canvas.setLineWidth(0.5)
    canvas.line(18 * mm, doc.pagesize[1] - 18 * mm, width - 18 * mm, doc.pagesize[1] - 18 * mm)

    canvas.drawRightString(width - 18 * mm, 12 * mm, f"Page {doc.page}")
    canvas.restoreState()


def render_report_pdf(report) -> bytes:
    """Serialize one AiReport row to PDF bytes."""
    import json

    data = json.loads(report.data or "{}")
    narrative = json.loads(report.narrative or "{}")
    st = _styles()

    buffer = io.BytesIO()
    doc = SimpleDocTemplate(
        buffer,
        pagesize=A4,
        leftMargin=18 * mm,
        rightMargin=18 * mm,
        topMargin=24 * mm,
        bottomMargin=18 * mm,
        title=f"Weekly report W{report.cw} {report.year}",
        author="APTIV Maintenance Console",
    )

    period = data.get("period", {})
    generated = report.created_at.strftime("%Y-%m-%d %H:%M") if report.created_at else ""
    origin = (
        f"narrative by {report.model}" if report.status == "complete"
        else "data only — AI narrative unavailable for this run"
    )

    story: list = [
        Paragraph(f"Week {report.cw} · {report.year}", st["title"]),
        Paragraph(
            f"{period.get('label', '')} &nbsp;·&nbsp; generated {generated} &nbsp;·&nbsp; "
            f"all figures computed by the platform, {origin}",
            st["subtitle"],
        ),
        _kpi_tiles(data, st),
    ]

    narrative_story = _narrative_block(narrative, st)
    if narrative_story:
        story.extend(narrative_story)

    per_project = data.get("per_project") or []
    if per_project:
        story.append(Paragraph("KPIs per project", st["h2"]))
        story.append(_data_table(
            ["PROJECT", "INTERVENTIONS", "MTTR (MIN)", "AVAILABILITY", "DOWNTIME (H)"],
            [[
                str(p.get("scope_name", "")),
                _fmt(p.get("interventions")),
                _fmt(p.get("mttr_minutes")),
                _fmt(p.get("availability_pct"), "%"),
                _fmt(p.get("downtime_hours")),
            ] for p in per_project[:12]],
            [52 * mm, 30 * mm, 27 * mm, 28 * mm, 27 * mm],
        ))

    charts = data.get("charts") or []
    if charts:
        story.append(PageBreak())
        for chart in charts:
            block = _bar_chart_table(chart, st) if chart.get("kind") != "line" else []
            if not block and chart.get("kind") == "line":
                # A trend series reads better as a compact table than as fake bars.
                rows = (chart.get("data") or [])[:12]
                if rows:
                    x_key, v_key = chart.get("x_key"), chart.get("value_key")
                    block = [
                        Paragraph(chart.get("title", ""), st["h2"]),
                        _data_table(
                            [str(x_key or "").upper(), (chart.get("unit") or "VALUE").upper()],
                            [[str(r.get(x_key, "")), _fmt(r.get(v_key))] for r in rows],
                            [60 * mm, 40 * mm],
                        ),
                    ]
            if block:
                story.append(KeepTogether(block))

    risks = (data.get("current_risks") or {}).get("top_risks") or []
    if risks:
        story.append(Paragraph("Machines to watch", st["h2"]))
        story.append(Paragraph(
            "Risk ranking at the time the report was generated.", st["body"],
        ))
        story.append(_data_table(
            ["MACHINE", "LINE", "RISK", "SCORE"],
            [[
                str(r.get("equipment_name", "")),
                str(r.get("line_name", "")),
                {"red": "High", "orange": "Medium", "green": "Low"}.get(str(r.get("risk_level")), "—"),
                f"{round(float(r.get('score') or 0) * 100)}%",
            ] for r in risks[:10]],
            [58 * mm, 48 * mm, 30 * mm, 28 * mm],
        ))

    story.append(Spacer(1, 10))
    story.append(Paragraph(
        f"Generated by the APTIV Maintenance Console on {datetime.now().strftime('%Y-%m-%d')}. "
        "Every figure in this report comes from recorded interventions.",
        st["tile_caption"],
    ))

    doc.build(story, onFirstPage=_header_footer, onLaterPages=_header_footer)
    return buffer.getvalue()

"""Formal PDF for multifamily monthly and annual minutes (printed copy in Spanish)."""

from __future__ import annotations

from dataclasses import dataclass, field
from io import BytesIO
from pathlib import Path

from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER, TA_JUSTIFY, TA_LEFT, TA_RIGHT
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import (
    HRFlowable,
    Image,
    KeepTogether,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)

from app.domain.periodic_minutes import KIND_ANNUAL
from app.services.agreement_pdf_service import _escape

INK = colors.HexColor("#1a1a1a")
MUTED = colors.HexColor("#555555")
RULE = colors.HexColor("#CCCCCC")
HEADER_FILL = colors.HexColor("#EEF2F7")


@dataclass(frozen=True)
class MinutesTopicLine:
    """One topic row printed in the minutes."""

    title: str
    category: str
    status: str
    due_date: str


@dataclass(frozen=True)
class MinutesDecisionLine:
    """One Owner decision (approval approved or rejected)."""

    title: str
    decision: str
    decided_on: str


@dataclass(frozen=True)
class PeriodicMinutesContent:
    """Everything the PDF prints; built by PeriodicMinutesService."""

    kind: str
    title: str
    code: str
    minutes_number: int
    building_name: str
    period_label: str
    period_range: str
    issued_on: str
    counts: list[tuple[str, int]]
    topics_created: list[MinutesTopicLine] = field(default_factory=list)
    topics_closed: list[MinutesTopicLine] = field(default_factory=list)
    decisions: list[MinutesDecisionLine] = field(default_factory=list)
    monthly_breakdown: list[tuple[str, int, int, int]] = field(default_factory=list)


def _logo_path() -> Path | None:
    brand = Path(__file__).resolve().parents[2] / "docs" / "brand"
    for name in ("logo-multifamily-horizontal.png", "tu-comite-logo.png"):
        path = brand / name
        if path.is_file():
            return path
    return None


def build_periodic_minutes_pdf(content: PeriodicMinutesContent) -> bytes:
    """Return PDF bytes for one monthly or annual minutes document."""
    buffer = BytesIO()
    page_width, _ = letter
    left = right = 22 * mm
    width = page_width - left - right
    document = SimpleDocTemplate(
        buffer,
        pagesize=letter,
        leftMargin=left,
        rightMargin=right,
        topMargin=18 * mm,
        bottomMargin=18 * mm,
        title=f"{content.title} · {content.code}",
        author="TuComité Multifamily",
    )
    styles = getSampleStyleSheet()
    normal = styles["Normal"]
    brand_sub = ParagraphStyle("MinutesSub", parent=normal, fontSize=9, leading=12, textColor=MUTED)
    code_style = ParagraphStyle(
        "MinutesCode", parent=normal, fontName="Helvetica-Bold", fontSize=11, leading=14,
        textColor=INK, alignment=TA_RIGHT,
    )
    code_sub = ParagraphStyle("MinutesCodeSub", parent=brand_sub, alignment=TA_RIGHT)
    doc_title = ParagraphStyle(
        "MinutesTitle", parent=normal, fontName="Helvetica-Bold", fontSize=16, leading=20,
        textColor=INK, alignment=TA_CENTER, spaceAfter=2,
    )
    doc_subtitle = ParagraphStyle(
        "MinutesSubtitle", parent=normal, fontSize=12, leading=16, textColor=MUTED,
        alignment=TA_CENTER, spaceAfter=6,
    )
    section = ParagraphStyle(
        "MinutesSection", parent=normal, fontName="Helvetica-Bold", fontSize=11, leading=15,
        textColor=INK, spaceBefore=10, spaceAfter=4,
    )
    body = ParagraphStyle(
        "MinutesBody", parent=normal, fontSize=10, leading=14, textColor=INK, alignment=TA_JUSTIFY,
    )
    meta = ParagraphStyle("MinutesMeta", parent=normal, fontSize=10, leading=14, textColor=INK)
    cell = ParagraphStyle("MinutesCell", parent=normal, fontSize=9, leading=12, textColor=INK, alignment=TA_LEFT)
    cell_head = ParagraphStyle("MinutesCellHead", parent=cell, fontName="Helvetica-Bold")
    footer = ParagraphStyle(
        "MinutesFooter", parent=normal, fontSize=8, leading=10, textColor=MUTED, alignment=TA_CENTER,
    )

    annual = content.kind == KIND_ANNUAL
    number_label = f"{content.minutes_number:03d}"
    story: list = []

    left_bits: list = []
    logo = _logo_path()
    if logo is not None:
        left_bits.append(Image(str(logo), width=48 * mm, height=13 * mm, kind="proportional"))
        left_bits.append(Spacer(1, 4))
    left_bits.extend(
        [
            Paragraph(f"Edificio: {_escape(content.building_name)}", brand_sub),
            Paragraph("Documento oficial de gestión del edificio", brand_sub),
        ],
    )
    right_bits = [
        Paragraph(f"Acta N° {number_label}", code_style),
        Paragraph(_escape(content.code), code_sub),
        Paragraph(f"Emitida el {_escape(content.issued_on)}", code_sub),
    ]
    header = Table([[left_bits, right_bits]], colWidths=[width * 0.6, width * 0.4])
    header.setStyle(
        TableStyle(
            [
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("LEFTPADDING", (0, 0), (-1, -1), 0),
                ("RIGHTPADDING", (0, 0), (-1, -1), 0),
                ("TOPPADDING", (0, 0), (-1, -1), 0),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 0),
            ],
        ),
    )
    story.append(header)
    story.append(Spacer(1, 8))
    story.append(HRFlowable(width="100%", thickness=1, color=INK, spaceAfter=8))
    story.append(Paragraph("ACTA ANUAL DE GESTIÓN" if annual else "ACTA MENSUAL DE GESTIÓN", doc_title))
    story.append(Paragraph(_escape(content.period_label), doc_subtitle))
    story.append(HRFlowable(width="100%", thickness=0.6, color=RULE, spaceAfter=6))

    story.append(Paragraph("1. Identificación", section))
    for label, value in (
        ("Edificio", content.building_name),
        ("Número de acta", number_label),
        ("Código", content.code),
        ("Período", content.period_range),
        ("Fecha de emisión", content.issued_on),
    ):
        story.append(Paragraph(f"<b>{label}:</b> {_escape(value)}", meta))

    story.append(Paragraph("2. Antecedentes", section))
    scope = "del año" if annual else "del mes"
    story.append(
        Paragraph(
            "La presente acta deja constancia formal de la gestión realizada en el edificio "
            "durante el período indicado, a partir de los registros de TuComité Multifamily. "
            f"Resume los temas registrados, las decisiones del Owner y los temas cerrados {scope}.",
            body,
        ),
    )

    story.append(Paragraph("3. Resumen del período", section))
    story.append(
        _table(
            [[Paragraph("Indicador", cell_head), Paragraph("Cantidad", cell_head)]]
            + [[Paragraph(_escape(label), cell), Paragraph(str(value), cell)] for label, value in content.counts],
            [width * 0.75, width * 0.25],
        ),
    )

    number = 4
    if annual:
        story.append(Paragraph(f"{number}. Detalle por mes", section))
        rows = [[
            Paragraph("Mes", cell_head),
            Paragraph("Temas registrados", cell_head),
            Paragraph("Decisiones", cell_head),
            Paragraph("Temas cerrados", cell_head),
        ]]
        rows += [
            [Paragraph(_escape(month), cell), Paragraph(str(a), cell), Paragraph(str(b), cell), Paragraph(str(c), cell)]
            for month, a, b, c in content.monthly_breakdown
        ]
        story.append(_table(rows, [width * 0.34, width * 0.22, width * 0.22, width * 0.22]))
        number += 1

    story.append(Paragraph(f"{number}. Temas registrados", section))
    story.extend(_topic_table(content.topics_created, width, cell, cell_head, body, "No se registraron temas nuevos."))
    number += 1

    story.append(Paragraph(f"{number}. Decisiones del Owner", section))
    if content.decisions:
        rows = [[Paragraph("Tema", cell_head), Paragraph("Decisión", cell_head), Paragraph("Fecha", cell_head)]]
        rows += [
            [
                Paragraph(_escape(item.title), cell),
                Paragraph(_escape(item.decision), cell),
                Paragraph(_escape(item.decided_on), cell),
            ]
            for item in content.decisions
        ]
        story.append(_table(rows, [width * 0.6, width * 0.2, width * 0.2]))
    else:
        story.append(Paragraph("No se registraron decisiones.", body))
    number += 1

    story.append(Paragraph(f"{number}. Temas cerrados", section))
    story.extend(_topic_table(content.topics_closed, width, cell, cell_head, body, "No se cerraron temas."))
    number += 1

    story.append(Paragraph(f"{number}. Constancia", section))
    story.append(
        Paragraph(
            f"Se emite la presente acta N° {number_label}, código {_escape(content.code)}, "
            "generada automáticamente por TuComité Multifamily como respaldo oficial de la gestión del período.",
            body,
        ),
    )
    story.append(Spacer(1, 28))
    signatures = Table(
        [["_____________________________", "_____________________________"], ["Owner", "Property Manager"]],
        colWidths=[width / 2, width / 2],
    )
    signatures.setStyle(
        TableStyle(
            [
                ("ALIGN", (0, 0), (-1, -1), "CENTER"),
                ("FONTSIZE", (0, 0), (-1, -1), 9),
                ("TEXTCOLOR", (0, 1), (-1, 1), MUTED),
            ],
        ),
    )
    story.append(KeepTogether([signatures]))
    story.append(Spacer(1, 12))
    story.append(HRFlowable(width="100%", thickness=0.6, color=RULE, spaceAfter=8))
    story.append(Paragraph("Documento generado con TuComité Multifamily.", footer))

    def _draw_page(canvas, doc) -> None:  # noqa: ANN001
        canvas.saveState()
        canvas.setFont("Helvetica", 8)
        canvas.setFillColor(MUTED)
        canvas.drawString(left, 12 * mm, f"TuComité Multifamily · {content.code}")
        canvas.drawRightString(page_width - right, 12 * mm, f"Página {doc.page}")
        canvas.restoreState()

    document.build(story, onFirstPage=_draw_page, onLaterPages=_draw_page)
    return buffer.getvalue()


def _table(rows: list, widths: list[float]) -> Table:
    table = Table(rows, colWidths=widths, repeatRows=1)
    table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), HEADER_FILL),
                ("GRID", (0, 0), (-1, -1), 0.5, RULE),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("TOPPADDING", (0, 0), (-1, -1), 4),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
            ],
        ),
    )
    return table


def _topic_table(
    lines: list[MinutesTopicLine],
    width: float,
    cell: ParagraphStyle,
    cell_head: ParagraphStyle,
    body: ParagraphStyle,
    empty: str,
) -> list:
    if not lines:
        return [Paragraph(empty, body)]
    rows = [[
        Paragraph("Tema", cell_head),
        Paragraph("Categoría", cell_head),
        Paragraph("Estado", cell_head),
        Paragraph("Vencimiento", cell_head),
    ]]
    rows += [
        [
            Paragraph(_escape(item.title), cell),
            Paragraph(_escape(item.category), cell),
            Paragraph(_escape(item.status), cell),
            Paragraph(_escape(item.due_date), cell),
        ]
        for item in lines
    ]
    return [_table(rows, [width * 0.46, width * 0.18, width * 0.2, width * 0.16])]

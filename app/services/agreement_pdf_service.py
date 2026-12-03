"""Builds a formal invoice-style PDF acta for a closed topic agreement."""

from __future__ import annotations

from io import BytesIO
from pathlib import Path

from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER, TA_JUSTIFY, TA_LEFT, TA_RIGHT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import cm
from reportlab.platypus import (
    Flowable,
    HRFlowable,
    Image,
    KeepTogether,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)

from app.domain.agreements import (
    VOTE_RESULT_APPROVED,
    VOTE_RESULT_CUSTOM,
    VOTE_RESULT_NO_VOTES,
    VOTE_RESULT_REJECTED,
    VOTE_RESULT_TIED,
)
from app.domain.topics import (
    TopicCompletionRoundRecord,
    TopicConfirmationRecord,
    TopicOpinionRecord,
    TopicVoteRecord,
)

INK = colors.HexColor("#111827")
MUTED = colors.HexColor("#4B5563")
LINE = colors.HexColor("#D1D5DB")
RULE = colors.HexColor("#111827")
HEADER_BG = colors.HexColor("#F3F4F6")
ACCENT = colors.HexColor("#001545")
SUCCESS = colors.HexColor("#0F7B4B")
DANGER = colors.HexColor("#B42318")
WHITE = colors.white

CATEGORY_LABELS = {
    "maintenance": "Mantención",
    "security": "Seguridad",
    "coexistence": "Convivencia",
    "administration": "Administración",
    "finance": "Finanzas",
    "proposal": "Propuesta",
    "other": "Otro",
}

VOTE_LABELS = {
    "yes": "A favor",
    "no": "En contra",
    "abstain": "Abstención",
}

RESULT_LABELS = {
    VOTE_RESULT_APPROVED: "APROBADO",
    VOTE_RESULT_REJECTED: "RECHAZADO",
    VOTE_RESULT_TIED: "EMPATE",
    VOTE_RESULT_NO_VOTES: "SIN VOTOS",
    VOTE_RESULT_CUSTOM: "OPCIONES PERSONALIZADAS",
}


class _TopRule(Flowable):
    """Thin formal rule used under the document header."""

    def __init__(self, width: float, thickness: float = 1.4) -> None:
        super().__init__()
        self.width = width
        self.height = thickness
        self._thickness = thickness

    def draw(self) -> None:
        self.canv.setStrokeColor(RULE)
        self.canv.setLineWidth(self._thickness)
        self.canv.line(0, self._thickness / 2, self.width, self._thickness / 2)


def _logo_path() -> Path | None:
    path = Path(__file__).resolve().parents[2] / "docs" / "brand" / "tu-comite-logo.png"
    return path if path.is_file() else None


def _folio_from_id(document_id: str | None) -> str:
    raw = (document_id or "").strip().replace("-", "").upper()
    if len(raw) >= 8:
        return f"AC-{raw[:4]}-{raw[4:8]}"
    if raw:
        return f"AC-{raw}"
    return "AC-SIN-FOLIO"


def build_agreement_pdf(
    *,
    title: str,
    decision: str,
    description: str,
    category_key: str,
    vote_yes: int,
    vote_no: int,
    vote_abstain: int,
    vote_result: str,
    closed_at: str | None,
    votes: list[TopicVoteRecord],
    opinions: list[TopicOpinionRecord],
    building_name: str | None = None,
    vote_option_counts: list[tuple[str, int]] | None = None,
    vote_choice_labels: dict[str, str] | None = None,
    completion_note: str | None = None,
    confirmations: list[TopicConfirmationRecord] | None = None,
    completion_rounds: list[TopicCompletionRoundRecord] | None = None,
    assignee_name: str | None = None,
    document_id: str | None = None,
    issued_at: str | None = None,
) -> bytes:
    """Return PDF bytes for one formal agreement acta (invoice-style)."""
    buffer = BytesIO()
    page_width, _page_height = A4
    content_width = page_width - 3.2 * cm

    document = SimpleDocTemplate(
        buffer,
        pagesize=A4,
        leftMargin=1.6 * cm,
        rightMargin=1.6 * cm,
        topMargin=1.5 * cm,
        bottomMargin=2.0 * cm,
        title=f"Acta de acuerdo · {title}",
        author="Tu Comité",
    )
    styles = getSampleStyleSheet()
    brand_style = ParagraphStyle(
        "AgreementBrand",
        parent=styles["Normal"],
        fontName="Helvetica-Bold",
        fontSize=14,
        leading=17,
        textColor=ACCENT,
        alignment=TA_LEFT,
    )
    brand_sub_style = ParagraphStyle(
        "AgreementBrandSub",
        parent=styles["Normal"],
        fontName="Helvetica",
        fontSize=8,
        leading=10,
        textColor=MUTED,
        alignment=TA_LEFT,
    )
    doc_type_style = ParagraphStyle(
        "AgreementDocType",
        parent=styles["Normal"],
        fontName="Helvetica-Bold",
        fontSize=13,
        leading=16,
        textColor=INK,
        alignment=TA_RIGHT,
    )
    meta_right_style = ParagraphStyle(
        "AgreementMetaRight",
        parent=styles["Normal"],
        fontName="Helvetica",
        fontSize=9,
        leading=12,
        textColor=INK,
        alignment=TA_RIGHT,
    )
    section_style = ParagraphStyle(
        "AgreementSection",
        parent=styles["Normal"],
        fontName="Helvetica-Bold",
        fontSize=9,
        leading=12,
        textColor=INK,
        alignment=TA_LEFT,
        spaceBefore=10,
        spaceAfter=5,
    )
    label_style = ParagraphStyle(
        "AgreementLabel",
        parent=styles["Normal"],
        fontName="Helvetica-Bold",
        fontSize=8.5,
        leading=11,
        textColor=MUTED,
        alignment=TA_LEFT,
    )
    value_style = ParagraphStyle(
        "AgreementValue",
        parent=styles["Normal"],
        fontName="Helvetica",
        fontSize=9.5,
        leading=13,
        textColor=INK,
        alignment=TA_LEFT,
    )
    body_style = ParagraphStyle(
        "AgreementBody",
        parent=styles["Normal"],
        fontName="Helvetica",
        fontSize=9.5,
        leading=13,
        textColor=INK,
        alignment=TA_JUSTIFY,
    )
    table_header_style = ParagraphStyle(
        "AgreementTableHeader",
        parent=styles["Normal"],
        fontName="Helvetica-Bold",
        fontSize=8.5,
        leading=11,
        textColor=WHITE,
        alignment=TA_LEFT,
    )
    table_cell_style = ParagraphStyle(
        "AgreementTableCell",
        parent=styles["Normal"],
        fontName="Helvetica",
        fontSize=8.5,
        leading=11,
        textColor=INK,
        alignment=TA_LEFT,
    )
    footer_style = ParagraphStyle(
        "AgreementFooter",
        parent=styles["Normal"],
        fontName="Helvetica",
        fontSize=7.5,
        leading=9,
        textColor=MUTED,
        alignment=TA_CENTER,
    )

    folio = _folio_from_id(document_id)
    issued = _format_date(issued_at or closed_at or "")
    closed = _format_date(closed_at) if closed_at else "—"
    result_label = RESULT_LABELS.get(vote_result, vote_result.upper())
    result_color = ACCENT
    if vote_result == VOTE_RESULT_APPROVED:
        result_color = SUCCESS
    elif vote_result == VOTE_RESULT_REJECTED:
        result_color = DANGER

    if vote_option_counts:
        tally_parts = [f"{_escape(label)}: {count}" for label, count in vote_option_counts]
        tally_parts.append(f"Abstenciones: {vote_abstain}")
        tally_line = " · ".join(tally_parts)
    else:
        tally_line = f"A favor: {vote_yes} · En contra: {vote_no} · Abstenciones: {vote_abstain}"

    choice_labels = {**VOTE_LABELS, **(vote_choice_labels or {})}
    story: list = []

    logo = _logo_path()
    if logo is not None:
        brand_cell = [
            Image(str(logo), width=5.4 * cm, height=1.8 * cm, kind="proportional"),
            Spacer(1, 0.12 * cm),
            Paragraph("Organización para comités de edificio", brand_sub_style),
        ]
    else:
        brand_cell = [
            Paragraph("Tu Comité", brand_style),
            Paragraph("Organización para comités de edificio", brand_sub_style),
        ]

    header_right = [
        Paragraph("ACTA DE ACUERDO", doc_type_style),
        Spacer(1, 0.12 * cm),
        Paragraph(f"<b>N° de documento:</b> {folio}", meta_right_style),
        Paragraph(f"<b>Fecha de emisión:</b> {_escape(issued or '—')}", meta_right_style),
        Paragraph(f"<b>Fecha de cierre:</b> {_escape(closed)}", meta_right_style),
    ]
    if building_name:
        header_right.append(
            Paragraph(f"<b>Comunidad:</b> {_escape(building_name)}", meta_right_style),
        )

    header = Table(
        [[brand_cell, header_right]],
        colWidths=[content_width * 0.48, content_width * 0.52],
    )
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
    story.append(Spacer(1, 0.35 * cm))
    story.append(_TopRule(content_width, 1.6))
    story.append(Spacer(1, 0.15 * cm))
    story.append(
        HRFlowable(width="100%", thickness=0.4, color=LINE, spaceBefore=0, spaceAfter=8),
    )

    story.append(Paragraph("1. IDENTIFICACIÓN DEL ACUERDO", section_style))
    identity_rows = [
        _kv_row("Título / concepto", title, label_style, value_style),
        _kv_row("Categoría", CATEGORY_LABELS.get(category_key, category_key or "—"), label_style, value_style),
        _kv_row("Decisión sometida a votación", decision or "Sin decisión registrada.", label_style, value_style),
        [
            Paragraph("Resultado", label_style),
            Paragraph(f"<font color='{result_color.hexval()}'><b>{result_label}</b></font>", value_style),
        ],
        _kv_row("Resumen de votación", tally_line, label_style, value_style),
    ]
    if assignee_name:
        identity_rows.append(_kv_row("Responsable de ejecución", assignee_name, label_style, value_style))
    story.append(_boxed_table(identity_rows, content_width))

    story.append(Paragraph("2. DESCRIPCIÓN DEL TEMA", section_style))
    story.append(
        _boxed_paragraph(
            _escape(description or "Sin descripción."),
            body_style,
            content_width,
        ),
    )

    story.append(Paragraph("3. DETALLE DE LA VOTACIÓN", section_style))
    if votes:
        vote_data = [[
            Paragraph("Integrante", table_header_style),
            Paragraph("Voto", table_header_style),
        ]]
        for vote in votes:
            vote_data.append(
                [
                    Paragraph(_escape(vote.author_name or "Sin nombre"), table_cell_style),
                    Paragraph(_escape(choice_labels.get(vote.choice, vote.choice)), table_cell_style),
                ],
            )
        story.append(_data_table(vote_data, [content_width * 0.62, content_width * 0.38]))
    else:
        story.append(_boxed_paragraph("No se registraron votos.", body_style, content_width))

    story.append(Paragraph("4. EJECUCIÓN Y SOLUCIÓN", section_style))
    execution_rows = []
    if assignee_name:
        execution_rows.append(_kv_row("Responsable", assignee_name, label_style, value_style))
    execution_rows.append(
        _kv_row("Solución entregada", completion_note or "Sin nota de solución.", label_style, value_style),
    )
    story.append(_boxed_table(execution_rows, content_width))

    rounds = list(completion_rounds or [])
    if rounds:
        story.append(Paragraph("5. HISTORIAL DE RESULTADOS RECHAZADOS", section_style))
        history_blocks: list = []
        for round_item in rounds:
            history_blocks.append(
                Paragraph(
                    f"<b>Resultado N° {round_item.round_number}</b> "
                    f"({_escape(round_item.outcome or 'failed')})",
                    value_style,
                ),
            )
            history_blocks.append(Paragraph(_escape(round_item.note or "Sin nota."), body_style))
            for item in round_item.confirmations or []:
                choice = "Sí" if (item.choice or "yes").casefold() == "yes" else "No"
                reason = f" — {_escape(item.reason)}" if item.reason else ""
                history_blocks.append(
                    Paragraph(
                        f"• {_escape(item.author_name or 'Integrante')}: {choice}{reason}",
                        body_style,
                    ),
                )
            history_blocks.append(Spacer(1, 0.15 * cm))
        story.append(KeepTogether(history_blocks))

    confirmation_heading = "6. CONFIRMACIÓN DEL COMITÉ" if rounds else "5. CONFIRMACIÓN DEL COMITÉ"
    story.append(Paragraph(confirmation_heading, section_style))
    confirmation_rows = list(confirmations or [])
    if confirmation_rows:
        ready_data = [[
            Paragraph("Integrante", table_header_style),
            Paragraph("Confirmación", table_header_style),
            Paragraph("Comentario", table_header_style),
        ]]
        for item in confirmation_rows:
            choice = "Sí" if (item.choice or "yes").casefold() == "yes" else "No"
            ready_data.append(
                [
                    Paragraph(_escape(item.author_name or "Sin nombre"), table_cell_style),
                    Paragraph(choice, table_cell_style),
                    Paragraph(_escape(item.reason or "—"), table_cell_style),
                ],
            )
        story.append(
            _data_table(
                ready_data,
                [content_width * 0.34, content_width * 0.18, content_width * 0.48],
            ),
        )
    else:
        story.append(
            _boxed_paragraph("No se registraron confirmaciones de resultado.", body_style, content_width),
        )

    comments_heading = "7. COMENTARIOS Y OPINIONES" if rounds else "6. COMENTARIOS Y OPINIONES"
    story.append(Paragraph(comments_heading, section_style))
    if opinions:
        comment_rows = []
        for opinion in opinions:
            when = _format_date(opinion.created_at) if opinion.created_at else "—"
            author = opinion.author_name or "Integrante"
            comment_rows.append(
                _kv_row(
                    f"{author} · {when}",
                    opinion.body or "—",
                    label_style,
                    body_style,
                ),
            )
        story.append(_boxed_table(comment_rows, content_width))
    else:
        story.append(_boxed_paragraph("No se registraron comentarios.", body_style, content_width))

    story.append(Spacer(1, 0.7 * cm))
    story.append(HRFlowable(width="100%", thickness=0.6, color=RULE, spaceBefore=2, spaceAfter=6))
    story.append(
        Paragraph(
            "Documento oficial generado automáticamente por Tu Comité. "
            "Conservar como respaldo formal del acuerdo del comité de administración.",
            footer_style,
        ),
    )

    def _draw_page(canvas, doc) -> None:  # noqa: ANN001
        canvas.saveState()
        canvas.setStrokeColor(LINE)
        canvas.setLineWidth(0.5)
        canvas.line(1.6 * cm, 1.35 * cm, page_width - 1.6 * cm, 1.35 * cm)
        canvas.setFont("Helvetica", 7.5)
        canvas.setFillColor(MUTED)
        canvas.drawString(1.6 * cm, 0.9 * cm, f"Acta de acuerdo {folio}")
        canvas.drawRightString(page_width - 1.6 * cm, 0.9 * cm, f"Página {doc.page}")
        canvas.restoreState()

    document.build(story, onFirstPage=_draw_page, onLaterPages=_draw_page)
    return buffer.getvalue()


def _kv_row(
    label: str,
    value: str,
    label_style: ParagraphStyle,
    value_style: ParagraphStyle,
) -> list:
    return [
        Paragraph(_escape(label), label_style),
        Paragraph(_escape(value), value_style),
    ]


def _boxed_table(rows: list, width: float) -> Table:
    table = Table(rows, colWidths=[width * 0.32, width * 0.68])
    table.setStyle(
        TableStyle(
            [
                ("BOX", (0, 0), (-1, -1), 0.8, RULE),
                ("INNERGRID", (0, 0), (-1, -1), 0.4, LINE),
                ("BACKGROUND", (0, 0), (0, -1), HEADER_BG),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("LEFTPADDING", (0, 0), (-1, -1), 8),
                ("RIGHTPADDING", (0, 0), (-1, -1), 8),
                ("TOPPADDING", (0, 0), (-1, -1), 6),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
            ],
        ),
    )
    return table


def _boxed_paragraph(text: str, style: ParagraphStyle, width: float) -> Table:
    table = Table([[Paragraph(text, style)]], colWidths=[width])
    table.setStyle(
        TableStyle(
            [
                ("BOX", (0, 0), (-1, -1), 0.8, RULE),
                ("BACKGROUND", (0, 0), (-1, -1), WHITE),
                ("LEFTPADDING", (0, 0), (-1, -1), 8),
                ("RIGHTPADDING", (0, 0), (-1, -1), 8),
                ("TOPPADDING", (0, 0), (-1, -1), 8),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 8),
            ],
        ),
    )
    return table


def _data_table(data: list, col_widths: list[float]) -> Table:
    table = Table(data, colWidths=col_widths)
    style_cmds = [
        ("BACKGROUND", (0, 0), (-1, 0), ACCENT),
        ("TEXTCOLOR", (0, 0), (-1, 0), WHITE),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("BOX", (0, 0), (-1, -1), 0.8, RULE),
        ("INNERGRID", (0, 0), (-1, -1), 0.4, LINE),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("LEFTPADDING", (0, 0), (-1, -1), 7),
        ("RIGHTPADDING", (0, 0), (-1, -1), 7),
        ("TOPPADDING", (0, 0), (-1, -1), 5),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
    ]
    if len(data) > 1:
        for index in range(1, len(data)):
            if index % 2 == 0:
                style_cmds.append(("BACKGROUND", (0, index), (-1, index), HEADER_BG))
    table.setStyle(TableStyle(style_cmds))
    return table


def _escape(value: str) -> str:
    return (
        value.replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
        .replace('"', "&quot;")
        .replace("\n", "<br/>")
    )


def _format_date(value: str | None) -> str:
    cleaned = (value or "").strip()
    if len(cleaned) >= 10 and cleaned[4] == "-" and cleaned[7] == "-":
        return f"{cleaned[8:10]}/{cleaned[5:7]}/{cleaned[0:4]}"
    return cleaned

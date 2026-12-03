"""Builds an agreement PDF matching Chilean DTE / factura electrónica layout."""

from __future__ import annotations

from datetime import datetime
from io import BytesIO
from pathlib import Path

from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER, TA_LEFT, TA_RIGHT
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import (
    Flowable,
    Image,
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

INK = colors.black
MUTED = colors.HexColor("#333333")
LIGHT_GRAY = colors.HexColor("#EEEEEE")
RED = colors.HexColor("#CC0000")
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
    VOTE_RESULT_APPROVED: "Aprobado",
    VOTE_RESULT_REJECTED: "Rechazado",
    VOTE_RESULT_TIED: "Empate",
    VOTE_RESULT_NO_VOTES: "Sin votos",
    VOTE_RESULT_CUSTOM: "Opciones personalizadas",
}


class _RedStampBox(Flowable):
    """Right-side red stamp used on Chilean electronic invoices."""

    def __init__(self, width: float, height: float, rut_line: str, title: str, number: str) -> None:
        super().__init__()
        self.width = width
        self.height = height
        self._rut_line = rut_line
        self._title = title
        self._number = number

    def draw(self) -> None:
        canvas = self.canv
        canvas.setStrokeColor(RED)
        canvas.setFillColor(WHITE)
        canvas.setLineWidth(2.2)
        canvas.rect(0, 0, self.width, self.height, stroke=1, fill=1)
        canvas.setFillColor(RED)
        canvas.setFont("Helvetica-Bold", 11)
        canvas.drawCentredString(self.width / 2, self.height - 18, self._rut_line)
        canvas.setFont("Helvetica-Bold", 12)
        canvas.drawCentredString(self.width / 2, self.height / 2 - 2, self._title)
        canvas.setFont("Helvetica-Bold", 13)
        canvas.drawCentredString(self.width / 2, 14, self._number)


def _logo_path() -> Path | None:
    path = Path(__file__).resolve().parents[2] / "docs" / "brand" / "tu-comite-logo.png"
    return path if path.is_file() else None


def _format_folio(folio: int | None, document_id: str | None = None) -> str:
    if folio is not None and int(folio) > 0:
        return str(int(folio))
    raw = (document_id or "").strip().replace("-", "").upper()
    if len(raw) >= 8:
        return f"{raw[:4]}-{raw[4:8]}"
    if raw:
        return raw
    return "S/N"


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
    completion_submitted_at: str | None = None,
    confirmations: list[TopicConfirmationRecord] | None = None,
    completion_rounds: list[TopicCompletionRoundRecord] | None = None,
    assignee_name: str | None = None,
    document_id: str | None = None,
    issued_at: str | None = None,
    folio: int | None = None,
) -> bytes:
    """Return PDF bytes for one agreement acta in Chilean DTE invoice layout."""
    buffer = BytesIO()
    page_width, page_height = letter
    left = 18
    right = 18
    content_width = page_width - left - right

    document = SimpleDocTemplate(
        buffer,
        pagesize=letter,
        leftMargin=left,
        rightMargin=right,
        topMargin=18,
        bottomMargin=28,
        title=f"Acta de acuerdo · {title}",
        author="Tu Comité",
    )
    styles = getSampleStyleSheet()
    company_style = ParagraphStyle(
        "DteCompany",
        parent=styles["Normal"],
        fontName="Helvetica-Bold",
        fontSize=11,
        leading=13,
        textColor=INK,
        alignment=TA_LEFT,
    )
    company_sub = ParagraphStyle(
        "DteCompanySub",
        parent=styles["Normal"],
        fontName="Helvetica",
        fontSize=8,
        leading=10,
        textColor=MUTED,
        alignment=TA_LEFT,
    )
    section_title = ParagraphStyle(
        "DteSectionTitle",
        parent=styles["Normal"],
        fontName="Helvetica-Bold",
        fontSize=9,
        leading=11,
        textColor=INK,
        alignment=TA_LEFT,
    )
    label_style = ParagraphStyle(
        "DteLabel",
        parent=styles["Normal"],
        fontName="Helvetica",
        fontSize=8,
        leading=10,
        textColor=INK,
        alignment=TA_LEFT,
    )
    value_style = ParagraphStyle(
        "DteValue",
        parent=styles["Normal"],
        fontName="Helvetica",
        fontSize=8,
        leading=10,
        textColor=INK,
        alignment=TA_LEFT,
    )
    th_style = ParagraphStyle(
        "DteTh",
        parent=styles["Normal"],
        fontName="Helvetica-Bold",
        fontSize=7.5,
        leading=9,
        textColor=WHITE,
        alignment=TA_CENTER,
    )
    td_style = ParagraphStyle(
        "DteTd",
        parent=styles["Normal"],
        fontName="Helvetica",
        fontSize=8,
        leading=10,
        textColor=INK,
        alignment=TA_LEFT,
    )
    td_center = ParagraphStyle(
        "DteTdCenter",
        parent=td_style,
        alignment=TA_CENTER,
    )
    td_right = ParagraphStyle(
        "DteTdRight",
        parent=td_style,
        alignment=TA_RIGHT,
    )
    amount_words = ParagraphStyle(
        "DteAmountWords",
        parent=styles["Normal"],
        fontName="Helvetica-Bold",
        fontSize=8,
        leading=10,
        textColor=INK,
        alignment=TA_LEFT,
    )
    tiny = ParagraphStyle(
        "DteTiny",
        parent=styles["Normal"],
        fontName="Helvetica",
        fontSize=7,
        leading=9,
        textColor=MUTED,
        alignment=TA_CENTER,
    )
    total_label = ParagraphStyle(
        "DteTotalLabel",
        parent=styles["Normal"],
        fontName="Helvetica",
        fontSize=8,
        leading=10,
        textColor=INK,
        alignment=TA_LEFT,
    )
    total_value = ParagraphStyle(
        "DteTotalValue",
        parent=styles["Normal"],
        fontName="Helvetica-Bold",
        fontSize=8,
        leading=10,
        textColor=INK,
        alignment=TA_RIGHT,
    )
    folio_label = _format_folio(folio, document_id)
    issued = _format_date(issued_at or closed_at or "") or "—"
    closed = _format_date(closed_at) if closed_at else "—"
    result_label = _sentence_case(RESULT_LABELS.get(vote_result, vote_result))
    category = CATEGORY_LABELS.get(category_key, category_key or "—")
    community = building_name or "Comunidad"
    choice_labels = {**VOTE_LABELS, **(vote_choice_labels or {})}
    completion_date = _format_date(completion_submitted_at) if completion_submitted_at else ""
    if not completion_date and completion_note:
        completion_date = closed if closed != "—" else issued

    if vote_option_counts:
        tally = " · ".join(f"{label}: {count}" for label, count in vote_option_counts)
        tally = f"{tally} · Abstenciones: {vote_abstain}"
    else:
        tally = f"A favor {vote_yes} · En contra {vote_no} · Abstenciones {vote_abstain}"

    story: list = []

    # --- Header: issuer + red stamp ---
    logo = _logo_path()
    brand_bits: list = []
    if logo is not None:
        brand_bits.append(Image(str(logo), width=42 * mm, height=14 * mm, kind="proportional"))
        brand_bits.append(Spacer(1, 2))
    brand_bits.extend(
        [
            Paragraph("TU COMITÉ", company_style),
            Paragraph("Organización para comités de edificio", company_sub),
            Paragraph(f"Comunidad: {_escape(community)}", company_sub),
            Paragraph("Documento interno del comité de administración", company_sub),
        ],
    )
    stamp = _RedStampBox(
        width=190,
        height=78,
        rut_line="ACTA OFICIAL",
        title="ACTA DE ACUERDO",
        number=f"Nº {folio_label}",
    )
    header = Table([[brand_bits, stamp]], colWidths=[content_width - 200, 200])
    header.setStyle(
        TableStyle(
            [
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("LEFTPADDING", (0, 0), (-1, -1), 0),
                ("RIGHTPADDING", (0, 0), (-1, -1), 0),
                ("TOPPADDING", (0, 0), (-1, -1), 0),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 0),
                ("ALIGN", (1, 0), (1, 0), "RIGHT"),
            ],
        ),
    )
    story.append(header)
    story.append(Spacer(1, 10))

    # --- Datos del acuerdo (receptor-style block) ---
    receptor_title = Table(
        [[Paragraph("Datos del acuerdo", section_title)]],
        colWidths=[content_width],
    )
    receptor_title.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, -1), LIGHT_GRAY),
                ("BOX", (0, 0), (-1, -1), 0.8, INK),
                ("LEFTPADDING", (0, 0), (-1, -1), 6),
                ("RIGHTPADDING", (0, 0), (-1, -1), 6),
                ("TOPPADDING", (0, 0), (-1, -1), 4),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
            ],
        ),
    )
    story.append(receptor_title)

    left_meta = [
        _meta_line("Título", title, label_style, value_style),
        _meta_line("Categoría", category, label_style, value_style),
        _meta_line("Decisión", decision or "Sin decisión registrada.", label_style, value_style),
        _meta_line("Comunidad", community, label_style, value_style),
        _meta_line("Responsable", assignee_name or "Comité / administración", label_style, value_style),
    ]
    right_meta = [
        _meta_line("Fecha emisión", issued, label_style, value_style),
        _meta_line("Fecha cierre", closed, label_style, value_style),
        _meta_line("Resultado", result_label, label_style, value_style),
    ]
    meta = Table([[left_meta, right_meta]], colWidths=[content_width / 2, content_width / 2])
    meta.setStyle(
        TableStyle(
            [
                ("BOX", (0, 0), (-1, -1), 0.8, INK),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("LEFTPADDING", (0, 0), (-1, -1), 6),
                ("RIGHTPADDING", (0, 0), (-1, -1), 6),
                ("TOPPADDING", (0, 0), (-1, -1), 5),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
                ("LINEBEFORE", (1, 0), (1, 0), 0.5, INK),
            ],
        ),
    )
    story.append(meta)
    story.append(Spacer(1, 8))

    # --- Detail table (DTE-like columns) ---
    table_header = [
        Paragraph("ÍTEM", th_style),
        Paragraph("DESCRIPCIÓN", th_style),
        Paragraph("DETALLE", th_style),
        Paragraph("RESULTADO", th_style),
    ]
    rows: list[list] = [table_header]
    rows.append(
        [
            Paragraph("1", td_center),
            Paragraph("Descripción del tema", td_style),
            Paragraph(_escape(description or "Sin descripción."), td_style),
            Paragraph(_escape(result_label), td_center),
        ],
    )
    rows.append(
        [
            Paragraph("2", td_center),
            Paragraph("Solución entregada", td_style),
            Paragraph(_escape(completion_note or "Sin nota de solución."), td_style),
            Paragraph(_escape(completion_date or "—"), td_center),
        ],
    )

    item_no = 3
    if votes:
        for vote in votes:
            rows.append(
                [
                    Paragraph(str(item_no), td_center),
                    Paragraph("Voto del integrante", td_style),
                    Paragraph(_escape(vote.author_name or "Sin nombre"), td_style),
                    Paragraph(
                        _escape(_sentence_case(choice_labels.get(vote.choice, vote.choice))),
                        td_center,
                    ),
                ],
            )
            item_no += 1
    else:
        rows.append(
            [
                Paragraph(str(item_no), td_center),
                Paragraph("Votación", td_style),
                Paragraph("No se registraron votos.", td_style),
                Paragraph("—", td_center),
            ],
        )
        item_no += 1

    confirmation_rows = list(confirmations or [])
    if confirmation_rows:
        for item in confirmation_rows:
            choice = "Sí" if (item.choice or "yes").casefold() == "yes" else "No"
            detail = item.author_name or "Integrante"
            if item.reason:
                detail = f"{detail} — {item.reason}"
            rows.append(
                [
                    Paragraph(str(item_no), td_center),
                    Paragraph("Confirmación del comité", td_style),
                    Paragraph(_escape(detail), td_style),
                    Paragraph(_escape(_sentence_case(choice)), td_center),
                ],
            )
            item_no += 1

    col_widths = [
        content_width * 0.08,
        content_width * 0.28,
        content_width * 0.46,
        content_width * 0.18,
    ]
    detail = Table(rows, colWidths=col_widths, repeatRows=1)
    detail.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), INK),
                ("TEXTCOLOR", (0, 0), (-1, 0), WHITE),
                ("BOX", (0, 0), (-1, -1), 1.0, INK),
                ("INNERGRID", (0, 0), (-1, -1), 0.5, INK),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("LEFTPADDING", (0, 0), (-1, -1), 4),
                ("RIGHTPADDING", (0, 0), (-1, -1), 4),
                ("TOPPADDING", (0, 0), (-1, -1), 4),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
            ],
        ),
    )
    story.append(detail)
    story.append(Spacer(1, 8))

    story.append(
        Paragraph(
            f"Resultado del acuerdo: {_escape(result_label)} · {_escape(tally)}",
            amount_words,
        ),
    )
    story.append(Spacer(1, 8))

    # --- Footer: seal + totals (DTE style) ---
    seal = Table(
        [
            [Paragraph("<b>Respaldo Tu Comité</b>", tiny)],
            [Paragraph("Documento generado automáticamente", tiny)],
            [Paragraph("Conservar como respaldo del acuerdo del comité", tiny)],
            [Paragraph("Verifique el historial en la plataforma Tu Comité", tiny)],
        ],
        colWidths=[content_width * 0.48],
    )
    seal.setStyle(
        TableStyle(
            [
                ("BOX", (0, 0), (-1, -1), 1.0, INK),
                ("BACKGROUND", (0, 0), (-1, -1), WHITE),
                ("TOPPADDING", (0, 0), (-1, -1), 6),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
                ("LEFTPADDING", (0, 0), (-1, -1), 6),
                ("RIGHTPADDING", (0, 0), (-1, -1), 6),
                ("ALIGN", (0, 0), (-1, -1), "CENTER"),
            ],
        ),
    )

    yes_ready = sum(
        1 for item in confirmation_rows if (item.choice or "yes").casefold() == "yes"
    )
    no_ready = sum(1 for item in confirmation_rows if (item.choice or "").casefold() == "no")
    totals_data = [
        [
            Paragraph("Votos a favor", total_label),
            Paragraph("(=)", td_center),
            Paragraph(str(vote_yes), total_value),
        ],
        [
            Paragraph("Votos en contra", total_label),
            Paragraph("(+)", td_center),
            Paragraph(str(vote_no), total_value),
        ],
        [
            Paragraph("Abstenciones", total_label),
            Paragraph("(+)", td_center),
            Paragraph(str(vote_abstain), total_value),
        ],
        [
            Paragraph("Confirmaciones sí", total_label),
            Paragraph("(=)", td_center),
            Paragraph(str(yes_ready), total_value),
        ],
        [
            Paragraph("Confirmaciones no", total_label),
            Paragraph("(+)", td_center),
            Paragraph(str(no_ready), total_value),
        ],
        [
            Paragraph("<b>Resultado</b>", total_label),
            Paragraph("(=)", td_center),
            Paragraph(f"<b>{_escape(result_label)}</b>", total_value),
        ],
    ]
    totals = Table(totals_data, colWidths=[content_width * 0.28, content_width * 0.08, content_width * 0.14])
    totals.setStyle(
        TableStyle(
            [
                ("BOX", (0, 0), (-1, -1), 1.0, INK),
                ("INNERGRID", (0, 0), (-1, -1), 0.5, INK),
                ("TOPPADDING", (0, 0), (-1, -1), 4),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
                ("LEFTPADDING", (0, 0), (-1, -1), 5),
                ("RIGHTPADDING", (0, 0), (-1, -1), 5),
                ("BACKGROUND", (0, -1), (-1, -1), LIGHT_GRAY),
            ],
        ),
    )

    footer = Table([[seal, totals]], colWidths=[content_width * 0.5, content_width * 0.5])
    footer.setStyle(
        TableStyle(
            [
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("LEFTPADDING", (0, 0), (-1, -1), 0),
                ("RIGHTPADDING", (0, 0), (-1, -1), 0),
                ("ALIGN", (1, 0), (1, 0), "RIGHT"),
            ],
        ),
    )
    story.append(footer)

    story.append(Spacer(1, 10))
    story.append(Paragraph("COMENTARIOS", section_title))
    story.append(Spacer(1, 8))
    comment_header = [
        Paragraph("INTEGRANTE", th_style),
        Paragraph("FECHA", th_style),
        Paragraph("COMENTARIO", th_style),
    ]
    comment_rows: list[list] = [comment_header]
    if opinions:
        for opinion in opinions:
            when = _format_date(opinion.created_at) if opinion.created_at else "—"
            comment_rows.append(
                [
                    Paragraph(_escape(opinion.author_name or "Integrante"), td_style),
                    Paragraph(_escape(when), td_center),
                    Paragraph(_escape(opinion.body or "—"), td_style),
                ],
            )
    else:
        comment_rows.append(
            [
                Paragraph("—", td_center),
                Paragraph("—", td_center),
                Paragraph("No se registraron comentarios.", td_style),
            ],
        )
    comments_table = Table(
        comment_rows,
        colWidths=[content_width * 0.28, content_width * 0.18, content_width * 0.54],
    )
    comments_table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), INK),
                ("TEXTCOLOR", (0, 0), (-1, 0), WHITE),
                ("BOX", (0, 0), (-1, -1), 1.0, INK),
                ("INNERGRID", (0, 0), (-1, -1), 0.5, INK),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("LEFTPADDING", (0, 0), (-1, -1), 4),
                ("RIGHTPADDING", (0, 0), (-1, -1), 4),
                ("TOPPADDING", (0, 0), (-1, -1), 4),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
            ],
        ),
    )
    story.append(comments_table)

    rounds = list(completion_rounds or [])
    if rounds:
        story.append(Spacer(1, 8))
        story.append(Paragraph("Historial de resultados rechazados", section_title))
        for round_item in rounds:
            when = _format_date(round_item.submitted_at or round_item.closed_at)
            when_bit = f" · {when}" if when else ""
            story.append(
                Paragraph(
                    f"Resultado N° {round_item.round_number} "
                    f"({_escape(round_item.outcome or 'failed')}{when_bit}): "
                    f"{_escape(round_item.note or 'Sin nota.')}",
                    label_style,
                ),
            )

    def _draw_page(canvas, doc) -> None:  # noqa: ANN001
        canvas.saveState()
        canvas.setFont("Helvetica", 7)
        canvas.setFillColor(MUTED)
        canvas.drawString(left, 12, "Documento generado usando Tu Comité")
        canvas.drawRightString(page_width - right, 12, f"Página {doc.page} de {doc.page}")
        canvas.restoreState()

    document.build(story, onFirstPage=_draw_page, onLaterPages=_draw_page)
    return buffer.getvalue()


def _meta_line(
    label: str,
    value: str,
    label_style: ParagraphStyle,
    value_style: ParagraphStyle,
) -> Table:
    table = Table(
        [[
            Paragraph(_escape(label), label_style),
            Paragraph(":", label_style),
            Paragraph(_escape(value), value_style),
        ]],
        colWidths=[70, 10, 180],
    )
    table.setStyle(
        TableStyle(
            [
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("LEFTPADDING", (0, 0), (-1, -1), 0),
                ("RIGHTPADDING", (0, 0), (-1, -1), 2),
                ("TOPPADDING", (0, 0), (-1, -1), 1),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 1),
            ],
        ),
    )
    return table


def _escape(value: str) -> str:
    return (
        value.replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
        .replace('"', "&quot;")
        .replace("\n", "<br/>")
    )


def _format_date(value: str | datetime | None) -> str:
    """Normalize any PDF date to dd-mm-YYYY (e.g. 03-12-2026)."""
    if value is None:
        return ""
    if isinstance(value, datetime):
        return value.strftime("%d-%m-%Y")

    cleaned = str(value).strip()
    if not cleaned:
        return ""

    # Already dd-mm-YYYY (with optional time after).
    if (
        len(cleaned) >= 10
        and cleaned[2] == "-"
        and cleaned[5] == "-"
        and cleaned[0:2].isdigit()
        and cleaned[3:5].isdigit()
        and cleaned[6:10].isdigit()
    ):
        return cleaned[:10]

    parsed = _parse_date(cleaned)
    if parsed is not None:
        return parsed.strftime("%d-%m-%Y")

    # ISO date prefix YYYY-MM-DD...
    if len(cleaned) >= 10 and cleaned[4] == "-" and cleaned[7] == "-":
        return f"{cleaned[8:10]}-{cleaned[5:7]}-{cleaned[0:4]}"
    return cleaned


def _parse_date(value: str) -> datetime | None:
    candidate = value.strip()
    if candidate.endswith("Z"):
        candidate = f"{candidate[:-1]}+00:00"
    try:
        return datetime.fromisoformat(candidate)
    except ValueError:
        pass

    for fmt in (
        "%Y-%m-%d %H:%M:%S.%f",
        "%Y-%m-%d %H:%M:%S",
        "%Y-%m-%d",
        "%d/%m/%Y %H:%M:%S",
        "%d/%m/%Y",
        "%d-%m-%Y %H:%M:%S",
        "%d-%m-%Y",
    ):
        try:
            return datetime.strptime(candidate, fmt)
        except ValueError:
            continue
    return None


def _sentence_case(value: str) -> str:
    """Lowercase the phrase and capitalize only the first letter (hola → Hola).

    A single all-caps token of 3 letters or fewer stays as-is (IVA, SII).
    Longer shouty text is normalized (APROBADO → Aprobado, EN CONTRA → En contra).
    """
    text = " ".join((value or "").split())
    if not text:
        return text
    if " " not in text and text.isupper() and len(text) <= 3:
        return text
    lowered = text.lower()
    return lowered[0].upper() + lowered[1:]

"""Builds a professional agreement PDF in meeting-minutes style."""

from __future__ import annotations

from datetime import datetime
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
    ListFlowable,
    ListItem,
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

INK = colors.HexColor("#1a1a1a")
MUTED = colors.HexColor("#555555")
RULE = colors.HexColor("#CCCCCC")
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


def _logo_path() -> Path | None:
    path = Path(__file__).resolve().parents[2] / "docs" / "brand" / "tu-comite-logo.png"
    return path if path.is_file() else None


def _format_folio(folio: int | None, document_id: str | None = None) -> str:
    if folio is not None and int(folio) > 0:
        return f"{int(folio):02d}" if int(folio) < 100 else str(int(folio))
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
    participation_notes: list[str] | None = None,
) -> bytes:
    """Return PDF bytes for one agreement as professional committee minutes."""
    buffer = BytesIO()
    page_width, _page_height = letter
    left = 22 * mm
    right = 22 * mm
    content_width = page_width - left - right

    document = SimpleDocTemplate(
        buffer,
        pagesize=letter,
        leftMargin=left,
        rightMargin=right,
        topMargin=18 * mm,
        bottomMargin=18 * mm,
        title=f"Acta de acuerdo · {title}",
        author="Tu Comité",
    )
    styles = getSampleStyleSheet()

    brand_title = ParagraphStyle(
        "MinutesBrand",
        parent=styles["Normal"],
        fontName="Helvetica-Bold",
        fontSize=12,
        leading=15,
        textColor=INK,
        alignment=TA_LEFT,
    )
    brand_sub = ParagraphStyle(
        "MinutesBrandSub",
        parent=styles["Normal"],
        fontName="Helvetica",
        fontSize=9,
        leading=12,
        textColor=MUTED,
        alignment=TA_LEFT,
    )
    admin_style = ParagraphStyle(
        "MinutesAdmin",
        parent=styles["Normal"],
        fontName="Helvetica",
        fontSize=10,
        leading=13,
        textColor=INK,
        alignment=TA_LEFT,
    )
    folio_style = ParagraphStyle(
        "MinutesFolio",
        parent=styles["Normal"],
        fontName="Helvetica-Bold",
        fontSize=12,
        leading=15,
        textColor=INK,
        alignment=TA_RIGHT,
    )
    folio_date = ParagraphStyle(
        "MinutesFolioDate",
        parent=styles["Normal"],
        fontName="Helvetica",
        fontSize=10,
        leading=13,
        textColor=MUTED,
        alignment=TA_RIGHT,
    )
    doc_title = ParagraphStyle(
        "MinutesDocTitle",
        parent=styles["Normal"],
        fontName="Helvetica-Bold",
        fontSize=16,
        leading=20,
        textColor=INK,
        alignment=TA_CENTER,
        spaceBefore=4,
        spaceAfter=2,
    )
    section = ParagraphStyle(
        "MinutesSection",
        parent=styles["Normal"],
        fontName="Helvetica-Bold",
        fontSize=11,
        leading=15,
        textColor=INK,
        alignment=TA_LEFT,
        spaceBefore=10,
        spaceAfter=4,
    )
    body = ParagraphStyle(
        "MinutesBody",
        parent=styles["Normal"],
        fontName="Helvetica",
        fontSize=10,
        leading=14,
        textColor=INK,
        alignment=TA_JUSTIFY,
    )
    body_left = ParagraphStyle(
        "MinutesBodyLeft",
        parent=body,
        alignment=TA_LEFT,
    )
    meta_line = ParagraphStyle(
        "MinutesMeta",
        parent=styles["Normal"],
        fontName="Helvetica",
        fontSize=10,
        leading=14,
        textColor=INK,
        alignment=TA_LEFT,
    )
    bullet = ParagraphStyle(
        "MinutesBullet",
        parent=styles["Normal"],
        fontName="Helvetica",
        fontSize=10,
        leading=14,
        textColor=INK,
        alignment=TA_LEFT,
    )
    footer_style = ParagraphStyle(
        "MinutesFooter",
        parent=styles["Normal"],
        fontName="Helvetica",
        fontSize=8,
        leading=10,
        textColor=MUTED,
        alignment=TA_CENTER,
    )

    folio_label = _format_folio(folio, document_id)
    issued = _format_date(issued_at or closed_at or "") or "—"
    closed = _format_date(closed_at) if closed_at else "—"
    result_label = _sentence_case(RESULT_LABELS.get(vote_result, vote_result))
    category = CATEGORY_LABELS.get(category_key, category_key or "—")
    community = building_name or "Comunidad"
    administrator = (assignee_name or "").strip() or "Comité de administración"
    choice_labels = {**VOTE_LABELS, **(vote_choice_labels or {})}
    completion_date = _format_date(completion_submitted_at) if completion_submitted_at else ""
    if not completion_date and completion_note:
        completion_date = closed if closed != "—" else issued

    if vote_option_counts:
        tally_bits = [f"{label}: {count}" for label, count in vote_option_counts]
        tally_bits.append(f"Abstenciones: {vote_abstain}")
        tally = " · ".join(tally_bits)
    else:
        tally = f"A favor {vote_yes} · En contra {vote_no} · Abstenciones {vote_abstain}"

    story: list = []

    # --- Header: logo + brand left, folio + date right ---
    left_bits: list = []
    logo = _logo_path()
    if logo is not None:
        left_bits.append(Image(str(logo), width=38 * mm, height=13 * mm, kind="proportional"))
        left_bits.append(Spacer(1, 4))
    left_bits.extend(
        [
            Paragraph("TU COMITÉ", brand_title),
            Paragraph("Organización para comités de edificio", brand_sub),
            Paragraph(f"Comunidad: {_escape(community)}", brand_sub),
            Paragraph("Documento interno del comité de administración", brand_sub),
            Spacer(1, 6),
            Paragraph(f"<b>Administrador:</b> {_escape(administrator)}", admin_style),
        ],
    )
    right_bits = [
        Paragraph(f"Folio {_escape(folio_label)}", folio_style),
        Paragraph(_escape(issued), folio_date),
    ]
    header = Table([[left_bits, right_bits]], colWidths=[content_width * 0.68, content_width * 0.32])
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
    story.append(Spacer(1, 8))
    story.append(HRFlowable(width="100%", thickness=1, color=INK, spaceBefore=0, spaceAfter=8))
    story.append(Paragraph("ACTA DE ACUERDO", doc_title))
    story.append(Paragraph(_escape(title), ParagraphStyle(
        "MinutesTopicTitle",
        parent=doc_title,
        fontName="Helvetica",
        fontSize=12,
        leading=16,
        textColor=MUTED,
        spaceBefore=0,
        spaceAfter=6,
    )))
    story.append(HRFlowable(width="100%", thickness=0.6, color=RULE, spaceBefore=0, spaceAfter=6))

    # --- Ordered minutes body ---
    story.append(Paragraph("1. Identificación", section))
    story.append(Paragraph(f"<b>Categoría:</b> {_escape(category)}", meta_line))
    story.append(Paragraph(f"<b>Fecha de emisión:</b> {_escape(issued)}", meta_line))
    story.append(Paragraph(f"<b>Fecha de cierre:</b> {_escape(closed)}", meta_line))
    story.append(Paragraph(f"<b>Resultado:</b> {_escape(result_label)}", meta_line))

    story.append(Paragraph("2. Decisión sometida a acuerdo", section))
    story.append(Paragraph(_escape(decision or "Sin decisión registrada."), body))

    story.append(Paragraph("3. Descripción del tema", section))
    story.append(Paragraph(_escape(description or "Sin descripción."), body))

    story.append(Paragraph("4. Solución entregada", section))
    if completion_note:
        date_bit = f" ({completion_date})" if completion_date else ""
        story.append(Paragraph(_escape(completion_note) + _escape(date_bit), body))
    else:
        story.append(Paragraph("Sin nota de solución.", body_left))

    story.append(Paragraph("5. Resultado de la votación", section))
    story.append(Paragraph(f"<b>{_escape(result_label)}</b> · {_escape(tally)}", body_left))

    story.append(Paragraph("6. Registro de votos", section))
    vote_items: list[ListItem] = []
    if votes:
        for vote in votes:
            choice = _sentence_case(choice_labels.get(vote.choice, vote.choice))
            vote_items.append(
                ListItem(
                    Paragraph(
                        f"<b>{_escape(vote.author_name or 'Sin nombre')}</b> — {_escape(choice)}",
                        bullet,
                    ),
                    leftIndent=12,
                    bulletColor=INK,
                ),
            )
    else:
        vote_items.append(ListItem(Paragraph("No se registraron votos.", bullet), leftIndent=12))
    story.append(ListFlowable(vote_items, bulletType="bullet", start="•", leftIndent=8))

    confirmation_rows = list(confirmations or [])
    if confirmation_rows:
        story.append(Paragraph("7. Confirmaciones del comité", section))
        conf_items: list[ListItem] = []
        for item in confirmation_rows:
            choice = "Sí" if (item.choice or "yes").casefold() == "yes" else "No"
            detail = item.author_name or "Integrante"
            if item.reason:
                detail = f"{detail} — {item.reason}"
            conf_items.append(
                ListItem(
                    Paragraph(f"<b>{_escape(detail)}</b>: {_escape(_sentence_case(choice))}", bullet),
                    leftIndent=12,
                ),
            )
        story.append(ListFlowable(conf_items, bulletType="bullet", start="•", leftIndent=8))
        comments_n = "8"
        history_n = "9"
    else:
        comments_n = "7"
        history_n = "8"

    story.append(Paragraph(f"{comments_n}. Comentarios", section))
    if opinions:
        comment_items: list[ListItem] = []
        for opinion in opinions:
            when = _format_date(opinion.created_at) if opinion.created_at else "—"
            comment_items.append(
                ListItem(
                    Paragraph(
                        f"<b>{_escape(opinion.author_name or 'Integrante')}</b> "
                        f"({_escape(when)}): {_escape(opinion.body or '—')}",
                        bullet,
                    ),
                    leftIndent=12,
                ),
            )
        story.append(ListFlowable(comment_items, bulletType="bullet", start="•", leftIndent=8))
    else:
        story.append(Paragraph("No se registraron comentarios.", body_left))

    rounds = list(completion_rounds or [])
    if rounds:
        story.append(Paragraph(f"{history_n}. Historial de resultados rechazados", section))
        for round_item in rounds:
            when = _format_date(round_item.submitted_at or round_item.closed_at)
            when_bit = f" · {when}" if when else ""
            story.append(
                Paragraph(
                    f"Resultado N° {round_item.round_number} "
                    f"({_escape(round_item.outcome or 'failed')}{when_bit}): "
                    f"{_escape(round_item.note or 'Sin nota.')}",
                    body_left,
                ),
            )

    backup = [item.strip() for item in (participation_notes or []) if item and item.strip()]
    if backup:
        backup_n = str(int(history_n) + (1 if rounds else 0))
        story.append(Paragraph(f"{backup_n}. Respaldo de participación", section))
        backup_items: list[ListItem] = []
        for note in backup:
            backup_items.append(
                ListItem(Paragraph(_escape(note), bullet), leftIndent=12, bulletColor=INK),
            )
        story.append(ListFlowable(backup_items, bulletType="bullet", start="•", leftIndent=8))

    story.append(Spacer(1, 16))
    story.append(HRFlowable(width="100%", thickness=0.6, color=RULE, spaceBefore=0, spaceAfter=8))
    story.append(
        KeepTogether(
            [
                Paragraph(
                    "Documento generado con Tu Comité como respaldo oficial del acuerdo del comité.",
                    footer_style,
                ),
            ],
        ),
    )

    def _draw_page(canvas, doc) -> None:  # noqa: ANN001
        canvas.saveState()
        canvas.setFont("Helvetica", 8)
        canvas.setFillColor(MUTED)
        canvas.drawString(left, 12 * mm, "Tu Comité · Acta de acuerdo")
        canvas.drawRightString(page_width - right, 12 * mm, f"Página {doc.page}")
        canvas.restoreState()

    document.build(story, onFirstPage=_draw_page, onLaterPages=_draw_page)
    return buffer.getvalue()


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

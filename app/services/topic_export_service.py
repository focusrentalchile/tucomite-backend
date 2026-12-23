"""Professional Excel and PDF exports of multifamily Temas (one or many)."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, timezone
from io import BytesIO
from pathlib import Path
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.pagesizes import landscape, letter
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.platypus import Image, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.domain.topics import (
    CLOSED_STATUS_ID,
    DOING_STATUS_ID,
    OPEN_STATUS_ID,
    WAITING_STATUS_ID,
    TopicRecord,
)
from app.models.topic_categories import TopicSubcategoryModel
from app.repositories.access_repository import SqlAccessRepository
from app.services.periodic_minutes_service import CATEGORY_LABELS
from app.services.topic_category_service import TopicCategoryService
from app.services.xlsx_writer import build_xlsx

BRAND = colors.HexColor("#1554D1")
INK = colors.HexColor("#001545")
MUTED = colors.HexColor("#5A6A8A")
RULE = colors.HexColor("#D5DEEE")
ZEBRA = colors.HexColor("#F7F9FC")

STATUS_LABELS = {
    OPEN_STATUS_ID: "Abierto",
    WAITING_STATUS_ID: "Esperando decisión",
    DOING_STATUS_ID: "En ejecución",
    CLOSED_STATUS_ID: "Cerrado",
}
PRIORITY_LABELS = {1: "Alta", 2: "Media", 3: "Baja"}

HEADERS = [
    "Título",
    "Categoría",
    "Subcategoría",
    "Estado",
    "Prioridad",
    "Responsable",
    "Fecha límite",
    "Creado por",
    "Personas relacionadas",
    "Creado el",
    "Descripción",
]
COLUMN_WIDTHS = [34, 18, 18, 18, 10, 24, 13, 24, 34, 13, 60]


@dataclass(frozen=True)
class TopicExportRow:
    """One Tema with every id already resolved to a readable label."""

    title: str
    category: str
    subcategory: str
    status: str
    priority: str
    assignee: str
    due_date: str
    created_by: str
    participants: str
    created_at: str
    description: str

    def values(self) -> list[str]:
        return [
            self.title,
            self.category,
            self.subcategory,
            self.status,
            self.priority,
            self.assignee,
            self.due_date,
            self.created_by,
            self.participants,
            self.created_at,
            self.description,
        ]


def _format_date(value: str | None) -> str:
    """ISO date or instant -> dd-mm-yyyy."""
    if not value:
        return ""
    try:
        if len(value) <= 10:
            return date.fromisoformat(value).strftime("%d-%m-%Y")
        return datetime.fromisoformat(value.replace("Z", "+00:00")).strftime("%d-%m-%Y")
    except ValueError:
        return value[:10]


def build_export_rows(db: Session, client_id: str, topics: list[TopicRecord]) -> list[TopicExportRow]:
    """Resolve categories, subcategories, and people for the export."""
    category_names = {**CATEGORY_LABELS, **TopicCategoryService(db).names_for_client(client_id)}
    subcategory_names = {
        row.subcategory_id: row.name
        for row in db.scalars(
            select(TopicSubcategoryModel).where(TopicSubcategoryModel.client_id == client_id),
        ).all()
    }
    people = {user.id: user.full_name for user in SqlAccessRepository(db).list_users()}
    rows: list[TopicExportRow] = []
    for topic in topics:
        rows.append(
            TopicExportRow(
                title=topic.title,
                category=category_names.get(topic.category_key, topic.category_key or ""),
                subcategory=subcategory_names.get(topic.subcategory_id or "", ""),
                status=STATUS_LABELS.get(topic.status_id, ""),
                priority=PRIORITY_LABELS.get(topic.priority_id, ""),
                assignee=people.get(topic.assignee_user_id or "", ""),
                due_date=_format_date(topic.due_date),
                created_by=people.get(topic.created_by_user_id or "", ""),
                participants=", ".join(
                    people[user_id] for user_id in topic.participant_user_ids if user_id in people
                ),
                created_at=_format_date(topic.created_at),
                description=topic.description or "",
            ),
        )
    return rows


def _generated_label(now: datetime | None = None) -> str:
    moment = now or datetime.now(timezone.utc)
    try:
        from zoneinfo import ZoneInfo

        moment = moment.astimezone(ZoneInfo("America/Santiago"))
    except Exception:  # noqa: BLE001 — tz database may be missing; keep UTC
        pass
    return moment.strftime("%d-%m-%Y %H:%M")


def export_xlsx(building_name: str, rows: list[TopicExportRow]) -> bytes:
    """Excel with a title, generation date, and one row per Tema."""
    title = f"Temas · {building_name}" if len(rows) != 1 else f"Tema · {rows[0].title}"
    return build_xlsx(
        sheet_name="Temas",
        title=title,
        subtitle=f"{building_name} · {len(rows)} tema(s) · Generado el {_generated_label()}",
        headers=HEADERS,
        rows=[row.values() for row in rows],
        column_widths=COLUMN_WIDTHS,
    )


def _logo_path() -> Path | None:
    path = Path(__file__).resolve().parents[2] / "docs" / "brand" / "tu-comite-logo.png"
    return path if path.is_file() else None


def _styles() -> dict[str, ParagraphStyle]:
    return {
        "title": ParagraphStyle("title", fontName="Helvetica-Bold", fontSize=17, leading=21, textColor=INK),
        "subtitle": ParagraphStyle("subtitle", fontName="Helvetica", fontSize=9.5, leading=13, textColor=MUTED),
        "section": ParagraphStyle(
            "section", fontName="Helvetica-Bold", fontSize=11.5, leading=15, textColor=INK, spaceBefore=6,
        ),
        "cell": ParagraphStyle("cell", fontName="Helvetica", fontSize=8.5, leading=11, textColor=INK),
        "head": ParagraphStyle(
            "head", fontName="Helvetica-Bold", fontSize=8.5, leading=11, textColor=colors.white,
        ),
        "label": ParagraphStyle("label", fontName="Helvetica-Bold", fontSize=9, leading=12, textColor=MUTED),
        "value": ParagraphStyle("value", fontName="Helvetica", fontSize=10, leading=13.5, textColor=INK),
        "body": ParagraphStyle("body", fontName="Helvetica", fontSize=10, leading=14, textColor=INK),
    }


def _p(text: str, style: ParagraphStyle) -> Paragraph:
    return Paragraph(escape(text or "—").replace("\n", "<br/>"), style)


def _header(story: list, styles: dict, *, title: str, subtitle: str, width: float) -> None:
    logo = _logo_path()
    heading = [_p(title, styles["title"]), Spacer(1, 2), _p(subtitle, styles["subtitle"])]
    if logo is not None:
        image = Image(str(logo), width=34 * mm, height=11 * mm, kind="proportional")
        table = Table([[heading, image]], colWidths=[width - 40 * mm, 40 * mm])
        table.setStyle(
            TableStyle(
                [
                    ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                    ("ALIGN", (1, 0), (1, 0), "RIGHT"),
                    ("LEFTPADDING", (0, 0), (-1, -1), 0),
                    ("RIGHTPADDING", (0, 0), (-1, -1), 0),
                ],
            ),
        )
        story.append(table)
    else:
        story.extend(heading)
    rule = Table([[""]], colWidths=[width], rowHeights=[2])
    rule.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, -1), BRAND)]))
    story.extend([Spacer(1, 6), rule, Spacer(1, 10)])


def _footer(canvas, document) -> None:
    canvas.saveState()
    canvas.setFont("Helvetica", 8)
    canvas.setFillColor(MUTED)
    canvas.drawString(document.leftMargin, 10 * mm, "TuComité · Reporte de temas")
    canvas.drawRightString(
        document.pagesize[0] - document.rightMargin,
        10 * mm,
        f"Página {canvas.getPageNumber()}",
    )
    canvas.restoreState()


def _group_story(building_name: str, rows: list[TopicExportRow], width: float) -> list:
    styles = _styles()
    story: list = []
    _header(
        story,
        styles,
        title="Reporte de temas",
        subtitle=f"{building_name} · {len(rows)} tema(s) · Generado el {_generated_label()}",
        width=width,
    )
    counts: dict[str, int] = {}
    for row in rows:
        counts[row.status or "Sin estado"] = counts.get(row.status or "Sin estado", 0) + 1
    summary = [[_p(label, styles["label"]) for label in counts] or [_p("Sin temas", styles["label"])]]
    summary.append([_p(str(value), styles["title"]) for value in counts.values()] or [_p("0", styles["title"])])
    summary_table = Table(summary, colWidths=[width / max(len(counts), 1)] * max(len(counts), 1))
    summary_table.setStyle(
        TableStyle(
            [
                ("BOX", (0, 0), (-1, -1), 0.6, RULE),
                ("INNERGRID", (0, 0), (-1, -1), 0.6, RULE),
                ("BACKGROUND", (0, 0), (-1, -1), ZEBRA),
                ("TOPPADDING", (0, 0), (-1, -1), 6),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
            ],
        ),
    )
    story.extend([summary_table, Spacer(1, 12)])
    columns = ["Título", "Categoría", "Estado", "Prioridad", "Responsable", "Fecha límite", "Descripción"]
    ratios = [0.2, 0.13, 0.12, 0.08, 0.14, 0.09, 0.24]
    data = [[_p(label, styles["head"]) for label in columns]]
    for row in rows:
        category = row.category + (f" · {row.subcategory}" if row.subcategory else "")
        description = row.description if len(row.description) <= 280 else f"{row.description[:277]}..."
        data.append(
            [
                _p(row.title, styles["cell"]),
                _p(category, styles["cell"]),
                _p(row.status, styles["cell"]),
                _p(row.priority, styles["cell"]),
                _p(row.assignee, styles["cell"]),
                _p(row.due_date, styles["cell"]),
                _p(description, styles["cell"]),
            ],
        )
    table = Table(data, colWidths=[width * ratio for ratio in ratios], repeatRows=1)
    style = [
        ("BACKGROUND", (0, 0), (-1, 0), BRAND),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("BOX", (0, 0), (-1, -1), 0.6, RULE),
        ("INNERGRID", (0, 0), (-1, -1), 0.4, RULE),
        ("TOPPADDING", (0, 0), (-1, -1), 5),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
    ]
    for index in range(2, len(data), 2):
        style.append(("BACKGROUND", (0, index), (-1, index), ZEBRA))
    table.setStyle(TableStyle(style))
    story.append(table)
    return story


def _single_story(building_name: str, row: TopicExportRow, width: float) -> list:
    styles = _styles()
    story: list = []
    _header(
        story,
        styles,
        title=row.title,
        subtitle=f"{building_name} · Ficha del tema · Generado el {_generated_label()}",
        width=width,
    )
    fields = [
        ("Categoría", row.category),
        ("Subcategoría", row.subcategory),
        ("Estado", row.status),
        ("Prioridad", row.priority),
        ("Responsable", row.assignee),
        ("Fecha límite", row.due_date),
        ("Creado por", row.created_by),
        ("Creado el", row.created_at),
        ("Personas relacionadas", row.participants),
    ]
    data = [[_p(label, styles["label"]), _p(value, styles["value"])] for label, value in fields]
    table = Table(data, colWidths=[width * 0.3, width * 0.7])
    style = [
        ("BOX", (0, 0), (-1, -1), 0.6, RULE),
        ("INNERGRID", (0, 0), (-1, -1), 0.4, RULE),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("TOPPADDING", (0, 0), (-1, -1), 6),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
    ]
    for index in range(0, len(data), 2):
        style.append(("BACKGROUND", (0, index), (-1, index), ZEBRA))
    table.setStyle(TableStyle(style))
    story.extend([table, Spacer(1, 14), _p("Descripción", styles["section"]), Spacer(1, 4)])
    story.append(_p(row.description, styles["body"]))
    return story


def export_pdf(building_name: str, rows: list[TopicExportRow]) -> bytes:
    """One Tema -> detail sheet (portrait). Several -> summary table (landscape)."""
    buffer = BytesIO()
    single = len(rows) == 1
    page = letter if single else landscape(letter)
    document = SimpleDocTemplate(
        buffer,
        pagesize=page,
        leftMargin=16 * mm,
        rightMargin=16 * mm,
        topMargin=14 * mm,
        bottomMargin=18 * mm,
        title="Reporte de temas",
        author="TuComité",
    )
    width = page[0] - document.leftMargin - document.rightMargin
    story = _single_story(building_name, rows[0], width) if single else _group_story(building_name, rows, width)
    document.build(story, onFirstPage=_footer, onLaterPages=_footer)
    return buffer.getvalue()

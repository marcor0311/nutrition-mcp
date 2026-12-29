"""Borradores de etiquetas que una persona revisa y aprueba en una tarjeta visual."""

import sqlite3
from contextlib import closing
from secrets import token_urlsafe
from typing import Any, Literal
from urllib.parse import urlsplit

from mcp.types import CallToolResult, TextContent
from pydantic import ValidationError

from portion_bank.catalog import database_path, open_catalog_readonly

from .catalog import _get_label, _store_label
from .label import LabelPhoto, ProductLabel


def _result(
    text: str, status: str, label: dict[str, Any], meta: dict[str, Any] | None = None
) -> CallToolResult:
    return CallToolResult(
        content=[TextContent(type="text", text=text)],
        structuredContent={"status": status, "label": label},
        _meta=meta or {},
    )


def prepare_product_label(photo: LabelPhoto, label: ProductLabel) -> CallToolResult:
    """Muestra una tarjeta para que la persona revise y apruebe una etiqueta nueva.

    Llama a esta herramienta solo cuando la persona pide registrar la etiqueta,
    identifica el producto y adjunta la foto. Copia el nombre indicado por la
    persona a label.name. Leer la foto, preparar una receta, registrar consumo
    o calcular nutrientes son tareas de consulta y no autorizan el registro.

    Transcribe una entrada por nutriente y columna visible. Usa el tamaño de
    ración impreso para la base por porción. Conserva unidades, %VD y
    calificadores como <. Omite lo que no esté visible y enumera lo ilegible en
    unreadable_fields. Si faltan el nombre, la foto o los valores legibles, pide
    la información faltante antes de llamar a esta herramienta.

    Crea un borrador. El producto se guarda únicamente cuando la persona pulsa
    Aprobar en la tarjeta. No repitas los datos en el chat ni afirmes que la
    etiqueta quedó guardada.
    """
    url = urlsplit(photo["download_url"])
    file_id = photo["file_id"].strip()
    if url.scheme != "https" or not url.hostname or not file_id:
        raise ValueError("Adjunta una foto de la etiqueta desde ChatGPT")
    if photo.get("mime_type") and not photo["mime_type"].lower().startswith("image/"):
        raise ValueError("El archivo debe ser una imagen")

    with closing(open_catalog_readonly()) as db:
        existing = db.execute("SELECT id FROM product_label WHERE file_id = ?", (file_id,)).fetchone()
        if existing:
            return _result(
                "Esta foto ya estaba registrada. La tarjeta muestra los datos guardados.",
                "approved", _get_label(db, existing[0]),
            )

    draft_id = token_urlsafe(24)
    with closing(sqlite3.connect(database_path())) as db, db:
        db.execute(
            "INSERT INTO label_draft (id, file_id, file_name, label_json) VALUES (?, ?, ?, ?)",
            (draft_id, file_id, photo.get("file_name"), label.model_dump_json()),
        )
    # draft_id viaja solo en _meta: lo recibe la tarjeta y queda fuera del contexto del modelo.
    return _result(
        "Borrador pendiente. La persona debe revisarlo y pulsar Aprobar en la tarjeta. "
        "Todavía no está guardado en el banco de productos.",
        "pending", label.model_dump(),
        {"draft_id": draft_id, "photo_url": photo["download_url"]},
    )


def _validated(label: dict[str, Any]) -> ProductLabel:
    try:
        return ProductLabel.model_validate(label)
    except ValidationError as error:
        details = "; ".join(
            f"{'.'.join(map(str, e['loc'])) or 'etiqueta'}: {e['msg'].removeprefix('Value error, ')}"
            for e in error.errors()[:5]
        )
        raise ValueError(f"Revisa estos datos: {details}") from None


def review_product_label(
    draft_id: str,
    action: Literal["status", "approve", "cancel"],
    label: dict[str, Any] | None = None,
) -> CallToolResult:
    """Uso exclusivo de la tarjeta: consulta, aprueba o cancela un borrador."""
    approved_label = None
    if action == "approve":
        if label is None:
            raise ValueError("Falta la etiqueta revisada")
        approved_label = _validated(label)

    with closing(sqlite3.connect(database_path(), isolation_level=None)) as db:
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA foreign_keys = ON")
        db.execute("BEGIN IMMEDIATE")
        try:
            draft = db.execute("SELECT * FROM label_draft WHERE id = ?", (draft_id,)).fetchone()
            if draft is None:
                raise ValueError("No se encontró el borrador")
            status, label_id, created = draft["status"], draft["label_id"], False
            if action == "approve" and status == "cancelled":
                raise ValueError("Este borrador fue cancelado")
            if approved_label is not None and status == "pending":
                label_id, created = _store_label(
                    db, approved_label, draft["file_id"], draft["file_name"]
                )
                status = "approved"
                db.execute(
                    "UPDATE label_draft SET status = ?, label_id = ?, label_json = ? WHERE id = ?",
                    (status, label_id, approved_label.model_dump_json(), draft_id),
                )
            elif action == "cancel" and status == "pending":
                status = "cancelled"
                db.execute("UPDATE label_draft SET status = ? WHERE id = ?", (status, draft_id))
            db.execute("COMMIT")
        except BaseException:
            db.execute("ROLLBACK")
            raise
        if label_id is not None:
            current = _get_label(db, label_id)
        else:
            current = ProductLabel.model_validate_json(draft["label_json"]).model_dump()

    text = {
        "approved": "Etiqueta guardada." if created else "La etiqueta ya estaba guardada.",
        "cancelled": "Borrador cancelado. No se guardó.",
        "pending": "Borrador pendiente de aprobación.",
    }[status]
    return _result(text, status, current)

import json
import sqlite3
from contextlib import closing
from pathlib import Path
from typing import Annotated, Any, Literal
from urllib.parse import urlsplit

from pydantic import Field

from portion_bank.catalog import database_path, normalize_search_key, open_catalog_readonly

from .label import LabelPhoto, PositiveAmount, ProductLabel, RequestUnit


BANK_DIR = Path(__file__).resolve().parent


def initialize_product_bank() -> None:
    with closing(sqlite3.connect(database_path())) as db, db:
        db.execute("PRAGMA foreign_keys = ON")
        db.executescript("BEGIN IMMEDIATE;\n" + (BANK_DIR / "schema.sql").read_text(encoding="utf-8"))
        columns = {row[1] for row in db.execute("PRAGMA table_info(product_label)")}
        if "source_sha256" not in columns:
            db.execute("ALTER TABLE product_label ADD COLUMN source_sha256 TEXT")
        db.execute(
            "CREATE UNIQUE INDEX IF NOT EXISTS product_label_source_sha256_idx "
            "ON product_label (source_sha256) WHERE source_sha256 IS NOT NULL"
        )


def _identity_key(label: ProductLabel, file_id: str) -> str:
    if label.barcode:
        return f"gtin:{label.barcode.zfill(14)}"
    if label.brand and (label.presentation or label.net_amount):
        return json.dumps([
            normalize_search_key(label.brand),
            normalize_search_key(label.name),
            normalize_search_key(label.presentation),
            label.net_amount,
            label.net_unit,
        ])
    return f"file:{file_id}"


def _store_label(
    db: sqlite3.Connection,
    label: ProductLabel,
    file_id: str,
    file_name: str | None,
    source_sha256: str | None = None,
) -> tuple[int, bool]:
    """Guarda la etiqueta dentro de la transacción abierta por quien llama."""
    existing = db.execute(
        """
        SELECT l.id, p.name, p.brand, p.presentation, p.barcode, p.net_amount, p.net_unit
        FROM product_label l JOIN product p ON p.id = l.product_id
        WHERE l.file_id = ? OR l.source_sha256 = ?
        ORDER BY (l.file_id = ?) DESC LIMIT 1
        """,
        (file_id, source_sha256, file_id),
    ).fetchone()
    if existing:
        label_id, name, brand, presentation, barcode, net_amount, net_unit = existing
        if source_sha256 is not None:
            same_name = normalize_search_key(label.name) == normalize_search_key(name)
            conflicting_details = (
                label.brand and brand and normalize_search_key(label.brand) != normalize_search_key(brand)
                or label.presentation and presentation
                and normalize_search_key(label.presentation) != normalize_search_key(presentation)
                or label.barcode and barcode and label.barcode.zfill(14) != barcode.zfill(14)
                or label.net_amount and net_amount and (label.net_amount, label.net_unit) != (net_amount, net_unit)
            )
            if not same_name or conflicting_details:
                raise ValueError("Esta foto ya está asociada a otro producto. Adjunta una foto del producto elegido.")
        return label_id, False

    identity = _identity_key(label, file_id)
    db.execute(
        """
        INSERT INTO product (
            identity_key, name, brand, presentation, barcode, net_amount, net_unit, portion_group_id
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT (identity_key) DO UPDATE
        SET name = coalesce(product.name, excluded.name),
            brand = coalesce(product.brand, excluded.brand),
            presentation = coalesce(product.presentation, excluded.presentation),
            net_amount = coalesce(product.net_amount, excluded.net_amount),
            net_unit = coalesce(product.net_unit, excluded.net_unit),
            portion_group_id = coalesce(product.portion_group_id, excluded.portion_group_id)
        """,
        (identity, label.name, label.brand, label.presentation, label.barcode,
         label.net_amount, label.net_unit, label.portion_group_id),
    )
    product_id = db.execute("SELECT id FROM product WHERE identity_key = ?", (identity,)).fetchone()[0]
    label_id = db.execute(
        """
        INSERT INTO product_label (
            product_id, file_id, file_name, source_sha256, serving_amount,
            serving_unit, serving_description, servings_per_package,
            servings_per_package_approximate, daily_value_reference, unreadable_fields
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            product_id, file_id, file_name, source_sha256, label.serving_amount,
            label.serving_unit, label.serving_description, label.servings_per_package,
            label.servings_per_package_approximate, label.daily_value_reference,
            json.dumps(label.unreadable_fields, ensure_ascii=False),
        ),
    ).lastrowid
    for panel in label.panels:
        panel_id = db.execute(
            "INSERT INTO nutrition_panel (label_id, basis, preparation) VALUES (?, ?, ?)",
            (label_id, panel.basis, panel.preparation),
        ).lastrowid
        db.executemany(
            """
            INSERT INTO nutrient_reading (
                panel_id, position, code, other_name, amount, unit, qualifier, daily_value_percent
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            [
                (panel_id, index, n.code, n.other_name, n.amount, n.unit, n.qualifier, n.daily_value_percent)
                for index, n in enumerate(panel.nutrients, 1)
            ],
        )
    return label_id, True


def _get_label(db: sqlite3.Connection, label_id: int) -> dict[str, Any]:
    label = dict(db.execute(
        """
        SELECT l.*, p.name, p.brand, p.presentation, p.barcode,
               p.net_amount, p.net_unit, p.portion_group_id, g.name AS portion_group
        FROM product_label l
        JOIN product p ON p.id = l.product_id
        LEFT JOIN portion_group g ON g.id = p.portion_group_id
        WHERE l.id = ?
        """,
        (label_id,),
    ).fetchone())
    label["unreadable_fields"] = json.loads(label["unreadable_fields"])
    label["servings_per_package_approximate"] = bool(label["servings_per_package_approximate"])
    panels = db.execute(
        "SELECT id AS panel_id, basis, preparation FROM nutrition_panel WHERE label_id = ? ORDER BY id",
        (label_id,),
    ).fetchall()
    label["panels"] = [
        dict(panel, nutrients=[dict(row) for row in db.execute(
            """
            SELECT code, other_name, amount, unit, qualifier, daily_value_percent
            FROM nutrient_reading WHERE panel_id = ? ORDER BY position
            """,
            (panel["panel_id"],),
        )])
        for panel in panels
    ]
    return label


def import_product_label(
    photo: LabelPhoto,
    label: ProductLabel,
    user_requested_registration: Annotated[
        Literal[True],
        Field(description="Solo true si la persona pidió explícitamente registrar la nueva etiqueta e indicó el producto."),
    ],
) -> dict[str, Any]:
    """Guarda una etiqueta nutricional nueva cuando la persona lo pide explícitamente.

    Llama a esta herramienta solo cuando la persona pide registrar la etiqueta,
    identifica el producto y adjunta la foto. Copia el nombre indicado por la
    persona a label.name. Leer la foto, preparar una receta, registrar consumo
    o calcular nutrientes son tareas de consulta y no autorizan el registro.

    Transcribe una entrada por nutriente y columna visible. Usa el tamaño de
    ración impreso para la base por porción. Conserva unidades, %VD y
    calificadores como <. Omite lo que no esté visible y enumera lo ilegible en
    unreadable_fields. Si faltan el nombre, la foto o los valores legibles, pide
    la información faltante antes de llamar a esta herramienta.

    Devuelve la etiqueta guardada para mostrar qué se leyó. Repetir el mismo
    archivo devuelve el registro anterior.
    """
    if user_requested_registration is not True:
        raise ValueError("La persona debe pedir explícitamente registrar la etiqueta")

    url = urlsplit(photo["download_url"])
    file_id = photo["file_id"].strip()
    if url.scheme != "https" or not url.hostname or not file_id:
        raise ValueError("Adjunta una foto de la etiqueta desde ChatGPT")
    if photo.get("mime_type") and not photo["mime_type"].lower().startswith("image/"):
        raise ValueError("El archivo debe ser una imagen")

    return register_product_label(photo, label)


def register_product_label(
    photo: LabelPhoto, label: ProductLabel, source_sha256: str | None = None
) -> dict[str, Any]:
    with closing(sqlite3.connect(database_path())) as db, db:
        db.execute("PRAGMA foreign_keys = ON")
        db.execute("BEGIN IMMEDIATE")
        label_id, created = _store_label(db, label, photo["file_id"].strip(), photo.get("file_name"), source_sha256)
    with closing(open_catalog_readonly()) as db:
        return {"created": created, "label": _get_label(db, label_id)}


def search_products(query: str = "", brand: str = "", limit: int = 20) -> dict[str, Any]:
    """Busca productos registrados por nombre, presentación, código de barras o marca."""
    if not 1 <= limit <= 100:
        raise ValueError("limit debe estar entre 1 y 100")

    with closing(open_catalog_readonly()) as db:
        rows = db.execute(
            """
            SELECT p.id AS product_id, p.name, p.brand, p.presentation, p.barcode,
                   p.net_amount, p.net_unit, p.portion_group_id, g.name AS portion_group,
                   MAX(l.id) AS latest_label_id
            FROM product p
            JOIN product_label l ON l.product_id = p.id
            LEFT JOIN portion_group g ON g.id = p.portion_group_id
            WHERE instr(search_key(
                coalesce(p.name, '') || ' ' || coalesce(p.presentation, '') || ' ' || coalesce(p.barcode, '')
            ), :query) > 0
              AND instr(search_key(p.brand), :brand) > 0
            GROUP BY p.id
            ORDER BY p.id
            LIMIT :limit
            """,
            {"query": normalize_search_key(query), "brand": normalize_search_key(brand), "limit": limit},
        )
        return {"items": [dict(row) for row in rows]}


def _scale_label(
    label: dict[str, Any], amount: float, unit: RequestUnit, panel_id: int | None
) -> dict[str, Any]:
    candidates = []
    for panel in label["panels"]:
        if panel_id is not None and panel["panel_id"] != panel_id:
            continue
        if panel["basis"] == f"per_100_{unit}":
            candidates.append((panel, 100.0))
        elif panel["basis"] == "per_serving":
            if unit == "serving":
                candidates.append((panel, 1.0))
            elif unit == label["serving_unit"] and label["serving_amount"] is not None:
                candidates.append((panel, label["serving_amount"]))
        elif unit == "serving" and panel["basis"] == f'per_100_{label["serving_unit"]}':
            candidates.append((panel, 100.0 / label["serving_amount"]))

    if not candidates:
        raise ValueError("La etiqueta no tiene una base compatible para esa cantidad y unidad")
    preparations = {normalize_search_key(panel["preparation"]) for panel, _ in candidates}
    if len(preparations) > 1:
        raise ValueError("La etiqueta tiene varias preparaciones. Consulta sus paneles y elige panel_id")

    preferred_basis = "per_serving" if unit == "serving" else f"per_100_{unit}"
    panel, basis_amount = next(
        (candidate for candidate in candidates if candidate[0]["basis"] == preferred_basis),
        candidates[0],
    )
    nutrients = [
        {
            "code": n["code"], "other_name": n["other_name"], "unit": n["unit"],
            "qualifier": n["qualifier"], "amount": round(n["amount"] * amount / basis_amount, 4),
        }
        for n in panel["nutrients"]
        if n["amount"] is not None
    ]
    energy = next((n for n in nutrients if n["code"] == "energy" and n["unit"] == "kcal"), None)
    if energy is None:
        kj = next((n for n in nutrients if n["code"] == "energy" and n["unit"] == "kJ"), None)
        if kj is not None:
            energy = dict(kj, unit="kcal", amount=round(kj["amount"] / 4.184, 4))
            nutrients.append(energy)
    return {
        "amount": amount,
        "unit": unit,
        "panel_id": panel["panel_id"],
        "basis": panel["basis"],
        "preparation": panel["preparation"],
        "energy_kcal": energy["amount"] if energy else None,
        "energy_qualifier": energy["qualifier"] if energy else None,
        "nutrients": nutrients,
    }


def get_product_nutrition(
    product_id: int,
    amount: PositiveAmount | None = None,
    unit: RequestUnit | None = None,
    panel_id: int | None = None,
) -> dict[str, Any]:
    """Devuelve la última etiqueta de un producto y calcula nutrientes para g, ml o porciones.

    Sin amount ni unit devuelve los valores impresos y los panel_id disponibles.
    El cálculo usa la etiqueta registrada del producto. Indica panel_id cuando
    la etiqueta distingue varias preparaciones para una misma cantidad.
    """
    if (amount is None) != (unit is None):
        raise ValueError("Indica la cantidad y su unidad juntas")
    with closing(open_catalog_readonly()) as db:
        row = db.execute(
            "SELECT MAX(id) FROM product_label WHERE product_id = ?", (product_id,)
        ).fetchone()
        if row[0] is None:
            raise ValueError("No se encontró ese producto")
        label = _get_label(db, row[0])
    response: dict[str, Any] = {"label": label}
    if amount is not None and unit is not None:
        response["calculated"] = _scale_label(label, amount, unit, panel_id)
    return response

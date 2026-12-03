import os
import sqlite3
import unicodedata
from contextlib import closing
from pathlib import Path
from typing import Any


BANK_DIR = Path(__file__).resolve().parent
SCHEMA_VERSION = 2
CARBOHYDRATE_SECTION_IDS = {
    "cereales_y_harinas": "carbohidratos_cereales_y_harinas",
    "vegetales_harinosos": "carbohidratos_vegetales_harinosos",
    "legumbres": "carbohidratos_legumbres",
}


def database_path() -> Path:
    configured_path = os.environ.get("PORTION_BANK_DB_PATH")
    if configured_path:
        return Path(configured_path).expanduser()
    return BANK_DIR / "data" / "portions.sqlite3"


def initialize_catalog() -> Path:
    path = database_path()
    path.parent.mkdir(parents=True, exist_ok=True)

    with closing(sqlite3.connect(path)) as db, db:
        db.execute("PRAGMA foreign_keys = ON")
        version = db.execute("PRAGMA user_version").fetchone()[0]
        if version == 0:
            schema = (BANK_DIR / "schema.sql").read_text(encoding="utf-8")
            seed = (BANK_DIR / "seed.sql").read_text(encoding="utf-8")
            db.executescript(
                f"BEGIN IMMEDIATE;\n{schema}\n{seed}\n"
                f"PRAGMA user_version = {SCHEMA_VERSION};\nCOMMIT;"
            )
        elif version == 1:
            db.execute("BEGIN IMMEDIATE")
            db.execute("PRAGMA defer_foreign_keys = ON")
            renames = [(new, old) for old, new in CARBOHYDRATE_SECTION_IDS.items()]
            db.executemany("UPDATE section SET id = ? WHERE id = ?", renames)
            db.executemany("UPDATE portion SET section_id = ? WHERE section_id = ?", renames)
            db.execute("PRAGMA user_version = 2")
        elif version != SCHEMA_VERSION:
            raise RuntimeError(f"Versión de esquema SQLite no compatible: {version}")

    return path


def normalize_search_key(value: str | None) -> str:
    decomposed = unicodedata.normalize("NFKD", value or "")
    text = "".join(char for char in decomposed if not unicodedata.combining(char))
    return " ".join(text.casefold().replace("_", " ").split())


def open_catalog_readonly() -> sqlite3.Connection:
    db = sqlite3.connect(f"{database_path().resolve().as_uri()}?mode=ro", uri=True)
    db.row_factory = sqlite3.Row
    db.create_function("search_key", 1, normalize_search_key, deterministic=True)
    return db


def _source(db: sqlite3.Connection) -> dict[str, Any]:
    return dict(db.execute("SELECT * FROM catalog_source WHERE id = 1").fetchone())


def search_portion_bank(
    query: str = "",
    group: str = "",
    limit: int = 25,
    offset: int = 0,
) -> dict[str, Any]:
    """Busca en la guía de porciones por nombre de alimento, grupo o sección.

    Devuelve medidas de una porción, cantidades crudas y cocidas, macros y kcal
    de referencia del grupo, equivalencias declaradas y páginas de la fuente.
    Los valores null indican que la guía no especifica ese dato.
    """
    if not 1 <= limit <= 100:
        raise ValueError("limit debe estar entre 1 y 100")
    if offset < 0:
        raise ValueError("offset debe ser mayor o igual a 0")

    group_key = normalize_search_key(group)
    legacy_id = group_key.replace(" ", "_")
    if legacy_id in CARBOHYDRATE_SECTION_IDS:
        group_key = normalize_search_key(CARBOHYDRATE_SECTION_IDS[legacy_id])

    with closing(open_catalog_readonly()) as db:
        rows = db.execute(
            """
            SELECT p.id, p.name, s.id AS section_id, s.name AS section,
                   s.source_page, s.note AS section_note, p.measurement,
                   p.raw_quantity, p.raw_unit, p.cooked_quantity, p.cooked_unit,
                   g.id AS group_id, g.name AS portion_group,
                   g.kcal AS group_kcal, g.carbs_g AS group_carbs_g,
                   g.protein_g AS group_protein_g, g.fat_g AS group_fat_g,
                   g.note AS group_note, g.source_page AS group_source_page,
                   p.stated_kcal, p.kcal_approximate, p.volume_ml, p.volume_oz,
                   e.name AS equivalent_group, p.equivalent_portions,
                   e.kcal * p.equivalent_portions AS equivalent_kcal
            FROM portion p
            JOIN section s ON s.id = p.section_id
            LEFT JOIN portion_group g ON g.id = s.group_id
            LEFT JOIN portion_group e ON e.id = p.equivalent_group_id
            WHERE instr(search_key(p.name), :query) > 0
              AND (:group = '' OR :group IN (
                    search_key(s.id), search_key(s.name),
                    search_key(g.id), search_key(g.name)
              ))
            ORDER BY p.id
            LIMIT :limit OFFSET :offset
            """,
            {
                "query": normalize_search_key(query),
                "group": group_key,
                "limit": limit + 1,
                "offset": offset,
            },
        ).fetchall()
        return {
            "source": _source(db),
            "items": [dict(row) for row in rows[:limit]],
            "next_offset": offset + limit if len(rows) > limit else None,
        }


def get_portion_exchange_graph() -> dict[str, Any]:
    """Devuelve los dos ciclos dirigidos de intercambios calóricos de la guía.

    Incluye las combinaciones de porciones, sus kcal según los perfiles de la
    guía y la diferencia destino menos origen de cada flecha. Los intercambios
    son aproximados y pueden tener perfiles de macros distintos.
    """
    with closing(open_catalog_readonly()) as db:
        nodes = {
            row["id"]: dict(row, parts=[])
            for row in db.execute(
                """
                SELECT n.id, n.cycle, n.label, k.kcal, n.source_page
                FROM exchange_node n
                JOIN exchange_node_energy k ON k.id = n.id
                ORDER BY n.rowid
                """
            )
        }
        for row in db.execute(
            "SELECT node_id, group_id, portions FROM exchange_part ORDER BY rowid"
        ):
            nodes[row["node_id"]]["parts"].append(
                {"group_id": row["group_id"], "portions": row["portions"]}
            )
        edges = db.execute(
            """
            SELECT e.from_id, e.to_id, target.kcal - origin.kcal AS delta_kcal
            FROM exchange_edge e
            JOIN exchange_node_energy origin ON origin.id = e.from_id
            JOIN exchange_node_energy target ON target.id = e.to_id
            ORDER BY e.rowid
            """
        )
        return {
            "source": _source(db),
            "approximate": True,
            "nodes": list(nodes.values()),
            "edges": [dict(row) for row in edges],
        }


if __name__ == "__main__":
    print(initialize_catalog())

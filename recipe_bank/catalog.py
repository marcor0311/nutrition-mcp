import hashlib
import json
import sqlite3
from contextlib import closing
from pathlib import Path
from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, Field

from portion_bank.catalog import database_path, normalize_search_key, open_catalog_readonly
from product_bank.catalog import _get_label, _scale_label


BANK_DIR = Path(__file__).resolve().parent
NUTRIENT_UNITS = {
    "energy_kcal": "kcal",
    "carbohydrates_g": "g",
    "protein_g": "g",
    "fat_g": "g",
}
MACRO_CODES = {
    "carbohydrates": "carbohydrates_g",
    "protein": "protein_g",
    "total_fat": "fat_g",
}
GRAM_FACTORS = {"g": 1.0, "mg": 0.001, "µg": 0.000001}

Amount = Annotated[float, Field(gt=0, le=1_000_000, allow_inf_nan=False)]
PositiveId = Annotated[int, Field(gt=0, le=2**63 - 1)]
Servings = Annotated[int, Field(gt=0, le=1000)]
RecipeName = Annotated[str, Field(min_length=1, max_length=200)]
Step = Annotated[str, Field(min_length=1, max_length=1000)]
PageSize = Annotated[int, Field(gt=0, le=100)]
Offset = Annotated[int, Field(ge=0, le=2**63 - 1)]
PreviewHash = Annotated[str, Field(pattern=r"^[0-9a-f]{64}$")]


class RecipeModel(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class PortionIngredient(RecipeModel):
    source: Literal["portion"]
    portion_id: PositiveId
    amount: Amount
    unit: Literal["portion", "g", "ml"]
    preparation: Literal["raw", "cooked"] | None = Field(
        None, description="Para g/ml, indica el estado cuando la guía distingue crudo y cocido."
    )


class ProductIngredient(RecipeModel):
    source: Literal["product"]
    product_id: PositiveId
    amount: Amount
    unit: Literal["serving", "g", "ml"]
    panel_id: PositiveId | None = None


Ingredient = Annotated[PortionIngredient | ProductIngredient, Field(discriminator="source")]


class RecipeDraft(RecipeModel):
    name: RecipeName
    servings: Servings
    ingredients: Annotated[list[Ingredient], Field(min_length=1, max_length=40)]
    instructions: Annotated[
        list[Step],
        Field(
            min_length=1,
            max_length=20,
            description="Pasos culinarios. Remite a la lista de ingredientes para las cantidades escalables.",
        ),
    ]


def initialize_recipe_bank() -> None:
    with closing(sqlite3.connect(database_path())) as db, db:
        db.executescript((BANK_DIR / "schema.sql").read_text(encoding="utf-8"))


def _canonical_json(value: Any) -> str:
    return json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(",", ":"), allow_nan=False)


def _portion_multiplier(ingredient: PortionIngredient, portion: sqlite3.Row) -> float:
    if ingredient.unit == "portion":
        return ingredient.amount

    matches = {
        preparation: portion[f"{preparation}_quantity"]
        for preparation in ("raw", "cooked")
        if portion[f"{preparation}_unit"] == ingredient.unit
    }
    if ingredient.preparation is not None:
        basis = matches.get(ingredient.preparation)
    elif len(matches) > 1:
        raise ValueError(f"Indica si la cantidad de {portion['name']} se pesa cruda o cocida")
    elif matches:
        basis = next(iter(matches.values()))
    else:
        basis = portion["volume_ml"] if ingredient.unit == "ml" else None

    if basis is None:
        raise ValueError(f"La guía no especifica esa unidad y preparación para {portion['name']}")
    return ingredient.amount / basis


def _portion_data(db: sqlite3.Connection, ingredient: PortionIngredient) -> dict[str, Any]:
    portion = db.execute(
        """
        SELECT p.*, s.source_page, g.kcal, g.carbs_g, g.protein_g, g.fat_g,
               g.source_page AS group_page, src.title AS guide, src.version AS guide_version
        FROM portion p
        JOIN section s ON s.id = p.section_id
        LEFT JOIN portion_group g ON g.id = s.group_id
        JOIN catalog_source src ON src.id = 1
        WHERE p.id = ?
        """,
        (ingredient.portion_id,),
    ).fetchone()
    if portion is None:
        raise ValueError(f"Porción inexistente: {ingredient.portion_id}")

    factor = _portion_multiplier(ingredient, portion)
    values = {
        "carbohydrates_g": portion["carbs_g"],
        "protein_g": portion["protein_g"],
        "fat_g": portion["fat_g"],
    }
    energy = portion["stated_kcal"]
    energy_basis = "stated" if energy is not None else None
    if energy is None and portion["kcal"] is not None:
        energy = portion["kcal"]
        energy_basis = "group"
    values["energy_kcal"] = energy
    nutrients = {
        key: {"amount": amount * factor, "qualifier": "~"}
        for key, amount in values.items()
        if amount is not None
    }
    if energy_basis == "stated" and not portion["kcal_approximate"]:
        nutrients["energy_kcal"]["qualifier"] = "="

    return {
        "name": portion["name"],
        "nutrients": nutrients,
        "reference": {
            "guide": portion["guide"],
            "guide_version": portion["guide_version"],
            "page": portion["source_page"],
            "group_page": portion["group_page"],
            "energy_basis": energy_basis,
            "household_measure_per_portion": portion["measurement"],
            "raw_quantity_per_portion": portion["raw_quantity"],
            "raw_unit": portion["raw_unit"],
            "cooked_quantity_per_portion": portion["cooked_quantity"],
            "cooked_unit": portion["cooked_unit"],
            "ml_per_portion": portion["volume_ml"],
        },
    }


def _product_data(db: sqlite3.Connection, ingredient: ProductIngredient) -> dict[str, Any]:
    if ingredient.panel_id is None:
        selected = db.execute(
            "SELECT MAX(id) FROM product_label WHERE product_id = ?", (ingredient.product_id,)
        ).fetchone()[0]
    else:
        row = db.execute(
            """
            SELECT labels.id
            FROM product_label labels JOIN nutrition_panel panels ON panels.label_id = labels.id
            WHERE labels.product_id = ? AND panels.id = ?
            """,
            (ingredient.product_id, ingredient.panel_id),
        ).fetchone()
        selected = row[0] if row else None
    if selected is None:
        raise ValueError(f"No se encontró la etiqueta solicitada para el producto {ingredient.product_id}")

    # Usa la etiqueta dentro de la misma transacción de lectura que el resto de los ingredientes.
    label = _get_label(db, selected)
    scaled = _scale_label(label, ingredient.amount, ingredient.unit, ingredient.panel_id)
    nutrients = {}
    for reading in scaled["nutrients"]:
        key = MACRO_CODES.get(reading["code"])
        factor = GRAM_FACTORS.get(reading["unit"])
        if key is not None and factor is not None:
            nutrients[key] = {"amount": reading["amount"] * factor, "qualifier": reading["qualifier"]}
    if scaled["energy_kcal"] is not None:
        nutrients["energy_kcal"] = {"amount": scaled["energy_kcal"], "qualifier": scaled["energy_qualifier"]}

    return {
        "name": label["name"],
        "nutrients": nutrients,
        "reference": {
            "product_label_id": label["id"],
            "panel_id": scaled["panel_id"],
            "basis": scaled["basis"],
            "preparation": scaled["preparation"],
            "brand": label["brand"],
            "serving_amount": label["serving_amount"],
            "serving_unit": label["serving_unit"],
        },
    }


def _estimate_ingredients(recipe: RecipeDraft) -> list[dict[str, Any]]:
    with closing(open_catalog_readonly()) as db:
        db.execute("BEGIN")
        estimates = []
        for ingredient in recipe.ingredients:
            if isinstance(ingredient, PortionIngredient):
                data = _portion_data(db, ingredient)
            else:
                data = _product_data(db, ingredient)
            estimates.append(ingredient.model_dump() | data)
        return estimates


def _nutrition_summary(ingredients: list[dict[str, Any]], servings: int) -> dict[str, Any]:
    result = {}
    for key, unit in NUTRIENT_UNITS.items():
        readings = [ingredient["nutrients"].get(key) for ingredient in ingredients]
        usable = [
            entry for entry in readings
            if entry is not None and entry["qualifier"] in ("=", "~")
        ]
        total = sum(entry["amount"] for entry in usable) if usable else None
        result[key] = {
            "total": round(total, 4) if total is not None else None,
            "per_serving": round(total / servings, 4) if total is not None else None,
            "unit": unit,
            "partial": len(usable) < len(ingredients),
            "approximate": any(entry["qualifier"] == "~" for entry in usable),
        }
    return result


def _render_recipe(
    draft: dict[str, Any], ingredients: list[dict[str, Any]], servings: int | None = None
) -> dict[str, Any]:
    original = draft["servings"]
    requested = servings if servings is not None else original
    factor = requested / original
    scaled = [
        ingredient | {
            "amount": ingredient["amount"] * factor,
            "nutrients": {
                key: reading | {"amount": reading["amount"] * factor}
                for key, reading in ingredient["nutrients"].items()
            },
        }
        for ingredient in ingredients
    ]
    return {
        "name": draft["name"],
        "servings": requested,
        "original_servings": original,
        "ingredients": scaled,
        "instructions": draft["instructions"],
        "nutrition": _nutrition_summary(scaled, requested),
    }


def preview_recipe(recipe: RecipeDraft) -> dict[str, Any]:
    """Arma un borrador sin guardarlo. Usa los IDs de search_portion_bank y search_products.

    Escribe el nombre y los pasos según lo pedido por la persona. Los gramos,
    mililitros y porciones se calculan a partir de las fuentes registradas.
    Presenta los valores parciales y la procedencia. Si hay un plan, distingue
    su meta de la energía estimada. Muestra este borrador antes de guardar.
    """
    draft = recipe.model_dump()
    ingredients = _estimate_ingredients(recipe)
    return {
        "preview_sha256": _snapshot_hash(draft, ingredients),
        "recipe": _render_recipe(draft, ingredients),
    }


def _snapshot_hash(draft: dict[str, Any], ingredients: list[dict[str, Any]]) -> str:
    snapshot = _canonical_json({"draft": draft, "ingredients": ingredients})
    return hashlib.sha256(snapshot.encode()).hexdigest()


def _saved_recipe(row: sqlite3.Row, servings: int | None = None) -> dict[str, Any]:
    draft = json.loads(row["draft_json"])
    ingredients = json.loads(row["ingredients_json"])
    return {
        "recipe_id": row["id"],
        "created_at": row["created_at"],
        "recipe": _render_recipe(draft, ingredients, servings),
    }


def save_recipe(
    recipe: RecipeDraft,
    preview_sha256: PreviewHash,
    user_requested_save: Annotated[
        Literal[True], Field(description="Solo true si la persona pidió guardar este borrador.")
    ],
) -> dict[str, Any]:
    """Guarda la receta revisada solo por solicitud explícita. Usa el mismo borrador y su hash.

    Guarda los ingredientes, sus cantidades y los datos nutricionales usados para
    el cálculo. Si cambian los datos desde la vista previa, genera y muestra otra.
    """
    if user_requested_save is not True:
        raise ValueError("La persona debe pedir que se guarde esta receta")

    draft = recipe.model_dump()
    draft_json = _canonical_json(draft)
    with closing(open_catalog_readonly()) as db:
        existing = db.execute("SELECT * FROM recipe WHERE preview_sha256 = ?", (preview_sha256,)).fetchone()
        if existing is not None and existing["draft_json"] == draft_json:
            return {"created": False} | _saved_recipe(existing)

    ingredients = _estimate_ingredients(recipe)
    if _snapshot_hash(draft, ingredients) != preview_sha256:
        raise ValueError("El borrador o sus datos cambiaron. Genera una nueva vista previa")

    with closing(sqlite3.connect(database_path())) as db, db:
        db.row_factory = sqlite3.Row
        inserted = db.execute(
            """
            INSERT INTO recipe (name, preview_sha256, draft_json, ingredients_json)
            VALUES (?, ?, ?, ?)
            ON CONFLICT (preview_sha256) DO NOTHING
            RETURNING id
            """,
            (recipe.name, preview_sha256, draft_json, _canonical_json(ingredients)),
        ).fetchone()
        row = db.execute("SELECT * FROM recipe WHERE preview_sha256 = ?", (preview_sha256,)).fetchone()
    return {"created": inserted is not None} | _saved_recipe(row)


def search_recipes(query: str = "", limit: PageSize = 20, offset: Offset = 0) -> dict[str, Any]:
    """Busca recetas guardadas por nombre y devuelve sus IDs."""
    with closing(open_catalog_readonly()) as db:
        rows = db.execute(
            """
            SELECT id AS recipe_id, name, json_extract(draft_json, '$.servings') AS servings, created_at
            FROM recipe
            WHERE instr(search_key(name), ?) > 0
            ORDER BY id DESC
            LIMIT ? OFFSET ?
            """,
            (normalize_search_key(query), limit + 1, offset),
        ).fetchall()
    return {
        "items": [dict(row) for row in rows[:limit]],
        "next_offset": offset + limit if len(rows) > limit else None,
    }


def get_recipe(recipe_id: PositiveId, servings: Servings | None = None) -> dict[str, Any]:
    """Devuelve la receta guardada y, opcionalmente, ajusta sus cantidades a otras raciones."""
    with closing(open_catalog_readonly()) as db:
        row = db.execute("SELECT * FROM recipe WHERE id = ?", (recipe_id,)).fetchone()
    if row is None:
        raise ValueError("No se encontró la receta")
    return _saved_recipe(row, servings)

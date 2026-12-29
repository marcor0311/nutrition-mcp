import hashlib
import json
import sqlite3
from contextlib import closing
from pathlib import Path
from typing import Annotated, Any, Literal, NotRequired, TypedDict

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
# La guía da el peso de estos líquidos. Se miden en ml según su medida casera:
# 1 taza = 250 ml, 1 cucharada = 15 ml, 1 cucharadita = 5 ml.
LIQUID_ML_PER_PORTION = {
    135: 250.0,  # Leche descremada, 1 taza
    137: 250.0,  # Leche de soya, 1 taza
    151: 30.0,  # Leche de coco, 2 cucharadas
    161: 5.0,  # Aceite de oliva, canola o ajonjolí, 1 cucharadita
    169: 5.0,  # Aceite de maíz, girasol o soya, 1 cucharadita
}
GRAM_FACTORS = {"g": 1.0, "mg": 0.001, "µg": 0.000001}

Amount = Annotated[float, Field(gt=0, le=1_000_000, allow_inf_nan=False)]
PositiveId = Annotated[int, Field(gt=0, le=2**63 - 1)]
Servings = Annotated[int, Field(gt=0, le=1000)]
RecipeName = Annotated[str, Field(min_length=1, max_length=200)]
Step = Annotated[str, Field(min_length=1, max_length=1000)]
TargetKcal = Annotated[
    int,
    Field(
        gt=0,
        le=10_000,
        description="Meta exacta de kcal por ración. Envíala siempre que la persona o su plan indiquen una.",
    ),
]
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


class NutrientAmount(TypedDict):
    amount: float
    qualifier: Literal["=", "~", "<", "<="]


class EnergyCalculation(TypedDict):
    reference_kcal: float
    reference_amount: float
    reference_unit: str
    amount: float
    unit: str
    kcal: float
    operation: str


class RecipeIngredient(TypedDict):
    source: Literal["portion", "product"]
    portion_id: NotRequired[int]
    product_id: NotRequired[int]
    panel_id: NotRequired[int | None]
    preparation: NotRequired[Literal["raw", "cooked"] | None]
    name: str
    amount: float
    unit: Literal["g", "ml", "portion", "serving"]
    nutrients: dict[str, NutrientAmount]
    calculation: EnergyCalculation | None
    reference: dict[str, Any]


class NutrientTotal(TypedDict):
    total: float | None
    per_serving: float | None
    unit: str
    partial: bool
    approximate: bool


class EnergyCheck(TypedDict):
    operation: str
    total_kcal: float
    servings: int
    kcal_per_serving: int
    not_counted: list[str]


class RecipeView(TypedDict):
    name: str
    servings: int
    original_servings: int
    ingredients: list[RecipeIngredient]
    instructions: list[str]
    nutrition: dict[str, NutrientTotal]
    energy_check: EnergyCheck


class RecipePreview(TypedDict):
    preview_sha256: str
    target_kcal_per_serving: int | None
    draft: RecipeDraft
    recipe: RecipeView


class StoredRecipe(TypedDict):
    recipe_id: int
    created_at: str
    recipe: RecipeView


class SaveResult(StoredRecipe):
    created: bool


def initialize_recipe_bank() -> None:
    with closing(sqlite3.connect(database_path())) as db, db:
        db.executescript((BANK_DIR / "schema.sql").read_text(encoding="utf-8"))


def _canonical_json(value: Any) -> str:
    return json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(",", ":"), allow_nan=False)


def _portion_row(db: sqlite3.Connection, portion_id: int) -> sqlite3.Row:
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
        (portion_id,),
    ).fetchone()
    if portion is None:
        raise ValueError(f"Porción inexistente: {portion_id}")
    return portion


def _ml_per_portion(portion: sqlite3.Row) -> float | None:
    return LIQUID_ML_PER_PORTION.get(portion["id"], portion["volume_ml"])


def _portion_basis(ingredient: PortionIngredient, portion: sqlite3.Row) -> float:
    """Cantidad de una porción de la guía, en la unidad del ingrediente."""
    if ingredient.unit == "portion":
        return 1.0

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
        basis = _ml_per_portion(portion) if ingredient.unit == "ml" else None

    if basis is None:
        raise ValueError(f"La guía no especifica esa unidad y preparación para {portion['name']}")
    return basis


def _measure_portion(db: sqlite3.Connection, ingredient: PortionIngredient) -> PortionIngredient:
    portion = _portion_row(db, ingredient.portion_id)
    if _ml_per_portion(portion) is not None:
        unit, preparation = "ml", None
    elif ingredient.unit != "portion":
        return ingredient
    else:
        unit = "g"
        weighed = [name for name in ("raw", "cooked") if portion[f"{name}_quantity"] is not None]
        if not weighed:
            return ingredient  # La guía no da su peso, por ejemplo en los vegetales.
        preparation = ingredient.preparation or (weighed[0] if len(weighed) > 1 else None)
        unit = portion[f"{preparation or weighed[0]}_unit"] or unit
    if ingredient.unit == unit:
        return ingredient
    measured = ingredient.model_copy(update={"unit": unit, "preparation": preparation})
    amount = ingredient.amount / _portion_basis(ingredient, portion) * _portion_basis(measured, portion)
    return measured.model_copy(update={"amount": max(round(amount, 1), 0.1)})


def _measure_product(db: sqlite3.Connection, ingredient: ProductIngredient) -> ProductIngredient:
    if ingredient.unit != "serving":
        return ingredient
    label = _get_label(db, _label_id(db, ingredient))
    if label["serving_amount"] is None:
        return ingredient
    return ingredient.model_copy(update={
        "amount": max(round(ingredient.amount * label["serving_amount"], 1), 0.1),
        "unit": label["serving_unit"],
    })


def _in_grams_and_ml(recipe: RecipeDraft) -> RecipeDraft:
    """Pasa las porciones a gramos y los líquidos a ml. Repetirlo da el mismo borrador."""
    with closing(open_catalog_readonly()) as db:
        db.execute("BEGIN")
        return recipe.model_copy(update={"ingredients": [
            _measure_portion(db, item) if isinstance(item, PortionIngredient) else _measure_product(db, item)
            for item in recipe.ingredients
        ]})


def _portion_data(db: sqlite3.Connection, ingredient: PortionIngredient) -> dict[str, Any]:
    portion = _portion_row(db, ingredient.portion_id)
    basis = _portion_basis(ingredient, portion)
    factor = ingredient.amount / basis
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
            "energy": None if energy is None else {
                "kcal": energy, "amount": basis, "unit": ingredient.unit,
            },
            "household_measure_per_portion": portion["measurement"],
            "raw_quantity_per_portion": portion["raw_quantity"],
            "raw_unit": portion["raw_unit"],
            "cooked_quantity_per_portion": portion["cooked_quantity"],
            "cooked_unit": portion["cooked_unit"],
            "ml_per_portion": _ml_per_portion(portion),
        },
    }


def _label_id(db: sqlite3.Connection, ingredient: ProductIngredient) -> int:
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
    return selected


def _product_data(db: sqlite3.Connection, ingredient: ProductIngredient) -> dict[str, Any]:
    # Usa la etiqueta dentro de la misma transacción de lectura que el resto de los ingredientes.
    label = _get_label(db, _label_id(db, ingredient))
    scaled = _scale_label(label, ingredient.amount, ingredient.unit, ingredient.panel_id)
    basis = scaled["basis_amount"]
    printed = _scale_label(label, basis, ingredient.unit, ingredient.panel_id)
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
            "energy": None if printed["energy_kcal"] is None else {
                "kcal": printed["energy_kcal"], "amount": basis, "unit": ingredient.unit,
            },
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


def _number(value: float) -> str:
    return f"{value:.2f}".rstrip("0").rstrip(".")


def _energy_calculation(ingredient: dict[str, Any]) -> dict[str, Any] | None:
    """Rehace las kcal desde el dato de la guía o la etiqueta y muestra la operación."""
    reading = ingredient["nutrients"].get("energy_kcal")
    if reading is None or reading["qualifier"] not in ("=", "~"):
        return None
    source = ingredient["reference"]["energy"]
    kcal = source["kcal"] / source["amount"] * ingredient["amount"]
    if abs(kcal - reading["amount"]) > 0.001 + 0.00001 * kcal:
        raise ValueError(f"Las kcal de {ingredient['name']} no coinciden con su fuente")
    return {
        "reference_kcal": source["kcal"],
        "reference_amount": source["amount"],
        "reference_unit": source["unit"],
        "amount": ingredient["amount"],
        "unit": ingredient["unit"],
        "kcal": round(kcal, 4),
        "operation": f"{_number(source['kcal'])} kcal ÷ {_number(source['amount'])} {source['unit']}"
                     f" × {_number(ingredient['amount'])} {ingredient['unit']} = {_number(kcal)} kcal",
    }


def _energy_check(ingredients: list[dict[str, Any]], servings: int, total: float | None) -> dict[str, Any]:
    """Suma las operaciones de cada ingrediente y exige que den el total informado."""
    counted = [item["calculation"]["kcal"] for item in ingredients if item["calculation"]]
    energy = sum(counted)
    if abs(energy - (total or 0)) > 0.01 + 0.00001 * energy:
        raise ValueError("La suma de los ingredientes no coincide con las kcal de la receta")
    return {
        "operation": f"{' + '.join(map(_number, counted)) or '0'} = {_number(energy)} kcal",
        "total_kcal": round(energy, 4),
        "servings": servings,
        "kcal_per_serving": round(energy / servings),
        "not_counted": [item["name"] for item in ingredients if not item["calculation"]],
    }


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
    for ingredient in scaled:
        ingredient["calculation"] = _energy_calculation(ingredient)
    nutrition = _nutrition_summary(scaled, requested)
    return {
        "name": draft["name"],
        "servings": requested,
        "original_servings": original,
        "ingredients": scaled,
        "instructions": draft["instructions"],
        "nutrition": nutrition,
        "energy_check": _energy_check(scaled, requested, nutrition["energy_kcal"]["total"]),
    }


def _fit_to_target(recipe: RecipeDraft, target_kcal: int, fixed_indexes: set[int]) -> RecipeDraft:
    """Ajusta los g o ml para que cada ración dé la meta en kcal enteras.

    Mantiene los ingredientes que se pidieron por porciones si hay otro que ajustar.
    """
    ingredients = _estimate_ingredients(recipe)
    unknown = [
        item["name"] for item in ingredients
        if item["nutrients"].get("energy_kcal", {}).get("qualifier") not in ("=", "~")
    ]
    if unknown:
        raise ValueError(f"No se puede asegurar la meta: faltan las kcal exactas de {', '.join(unknown)}")

    energy = [item["nutrients"]["energy_kcal"]["amount"] for item in ingredients]
    measured = {
        index: energy[index] / item["amount"]
        for index, item in enumerate(ingredients)
        if item["unit"] in ("g", "ml") and energy[index] > 0
    }
    if not measured:
        raise ValueError("Ningún ingrediente con kcal se puede medir en g o ml para ajustar la receta a la meta")
    adjustable = {index: value for index, value in measured.items() if index not in fixed_indexes} or measured

    goal = target_kcal * recipe.servings
    fixed = sum(value for index, value in enumerate(energy) if index not in adjustable)
    factor = (goal - fixed) / (sum(energy) - fixed)
    if not 0.5 <= factor <= 2:
        raise ValueError(
            f"La receta da {sum(energy) / recipe.servings:.0f} kcal por ración y queda lejos de {target_kcal}. "
            "Cambia las porciones o los ingredientes y vuelve a intentarlo"
        )

    # Prueba con gramos enteros. Usa décimas si un gramo del ingrediente aporta demasiadas kcal.
    for decimals in (0, 1):
        amounts = {index: round(ingredients[index]["amount"] * factor, decimals) for index in adjustable}
        for index in sorted(adjustable, key=adjustable.get):
            others = fixed + sum(amounts[i] * adjustable[i] for i in adjustable if i != index)
            amount = round((goal - others) / adjustable[index], decimals)
            total = others + amount * adjustable[index]
            if amount > 0 and abs(total - goal) < 0.5 * recipe.servings:
                amounts[index] = amount
                return recipe.model_copy(update={"ingredients": [
                    item.model_copy(update={"amount": amounts[i]}) if i in amounts else item
                    for i, item in enumerate(recipe.ingredients)
                ]})
    raise ValueError(f"No se pudo ajustar la receta a {target_kcal} kcal. Cambia las cantidades")


def preview_recipe(recipe: RecipeDraft, target_kcal_per_serving: TargetKcal | None = None) -> RecipePreview:
    """Arma un borrador sin guardarlo. Usa los IDs de search_portion_bank y search_products.

    Escribe el nombre y los pasos según lo pedido por la persona. El servidor
    calcula todas las kcal: usa sus cifras y no las sumes ni las corrijas por tu
    cuenta. Devuelve los sólidos en g y los líquidos en ml. Muestra esas
    cantidades. Los alimentos sin peso en la guía quedan en porciones.

    Cada ingrediente trae en calculation el dato de su fuente y la operación.
    energy_check suma esas operaciones. Muéstralas si preguntan de dónde sale un
    valor. not_counted lista lo que quedó fuera de la suma: avísalo.

    Si la persona o su plan indican una meta de kcal, envía target_kcal_per_serving
    en cada opción. El servidor ajusta los ingredientes que envíes en g o ml y
    mantiene los que envíes en porciones, hasta que energy_check.kcal_per_serving
    sea igual a la meta. Presenta solo opciones ajustadas.

    Muestra el borrador antes de guardar. Para guardarlo, envía a save_recipe el
    draft que devuelve esta herramienta.
    """
    fixed = {index for index, item in enumerate(recipe.ingredients) if item.unit in ("portion", "serving")}
    recipe = _in_grams_and_ml(recipe)
    if target_kcal_per_serving is not None:
        recipe = _fit_to_target(recipe, target_kcal_per_serving, fixed)
    draft = recipe.model_dump()
    ingredients = _estimate_ingredients(recipe)
    return {
        "preview_sha256": _snapshot_hash(draft, ingredients),
        "target_kcal_per_serving": target_kcal_per_serving,
        "draft": draft,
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
) -> SaveResult:
    """Guarda la receta revisada solo por solicitud explícita. Usa el draft de la vista previa y su hash.

    Guarda los ingredientes, sus cantidades y los datos nutricionales usados para
    el cálculo. Si cambian los datos desde la vista previa, genera y muestra otra.
    """
    if user_requested_save is not True:
        raise ValueError("La persona debe pedir que se guarde esta receta")

    recipe = _in_grams_and_ml(recipe)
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


def get_recipe(recipe_id: PositiveId, servings: Servings | None = None) -> StoredRecipe:
    """Devuelve la receta guardada y, opcionalmente, ajusta sus cantidades a otras raciones.

    Para llevarla a una meta de kcal, envía sus ingredientes a preview_recipe con
    target_kcal_per_serving.
    """
    with closing(open_catalog_readonly()) as db:
        row = db.execute("SELECT * FROM recipe WHERE id = ?", (recipe_id,)).fetchone()
    if row is None:
        raise ValueError("No se encontró la receta")
    return _saved_recipe(row, servings)

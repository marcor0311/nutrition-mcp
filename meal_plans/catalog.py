import re
import sqlite3
from contextlib import closing
from dataclasses import dataclass
from hashlib import sha256
from pathlib import Path
from typing import Annotated, Any, Literal, Sequence

from pydantic import Field

from portion_bank.catalog import database_path, normalize_search_key, open_catalog_readonly


BANK_DIR = Path(__file__).resolve().parent
PageNumber = Annotated[int, Field(gt=0)]
PositiveKcal = Annotated[int, Field(gt=0)]
Amount = Annotated[float, Field(ge=0, allow_inf_nan=False)]
ShortText = Annotated[str, Field(min_length=1, max_length=160)]
DocumentText = Annotated[str, Field(min_length=1, max_length=4000)]
MealTime = Annotated[str, Field(pattern=r"^(?:[01][0-9]|2[0-3]):[0-5][0-9]$")]


@dataclass(frozen=True)
class PortionTarget:
    group_id: ShortText
    quantity: Amount | None  # None conserva una porción libre indicada en el PDF.
    source_page: PageNumber


@dataclass(frozen=True)
class MenuOption:
    menu_text: DocumentText
    source_page: PageNumber
    label: ShortText | None = None


@dataclass(frozen=True)
class DailyEnergyTarget:
    scenario: ShortText
    intake_kcal: PositiveKcal
    source_page: PageNumber
    expenditure_kcal: PositiveKcal | None = None


@dataclass(frozen=True)
class ExtractionIssue:
    field: ShortText
    status: Literal["ilegible", "ambiguo"]
    detail: DocumentText
    source_page: PageNumber
    meal_position: PageNumber | None = None
    affects_calculation: bool = False


@dataclass(frozen=True)
class MealTarget:
    meal_type_id: ShortText
    portions: tuple[PortionTarget, ...]
    time: MealTime | None = None
    time_source_page: PageNumber | None = None
    declared_kcal: Amount | None = None
    declared_kcal_source_page: PageNumber | None = None
    end_time: MealTime | None = None
    menu_options: tuple[MenuOption, ...] = ()


def _meal_key(name: str) -> str:
    return re.sub(r"[^a-z0-9]", "", normalize_search_key(name))


def initialize_meal_plans() -> None:
    with closing(sqlite3.connect(database_path())) as db, db:
        db.execute("PRAGMA foreign_keys = ON")
        db.executescript("BEGIN IMMEDIATE;\n" + (BANK_DIR / "schema.sql").read_text(encoding="utf-8"))
        columns = {row[1] for row in db.execute("PRAGMA table_info(meal_plan_meal)")}
        if "end_time" not in columns:
            db.execute("""
                ALTER TABLE meal_plan_meal ADD COLUMN end_time TEXT CHECK (
                    end_time IS NULL OR (
                        end_time GLOB '[0-2][0-9]:[0-5][0-9]' AND end_time < '24:00'
                        AND time IS NOT NULL AND end_time > time
                    )
                )
            """)


def save_plan_version(
    pdf: bytes,
    *,
    filename: str,
    plan_number: int,
    meals: Sequence[MealTarget],
    objective: str | None = None,
    objective_kcal_range: tuple[int, int] | None = None,
    daily_requirement_text: str | None = None,
    goal_source_page: int | None = None,
    daily_energy_targets: Sequence[DailyEnergyTarget] = (),
    issues: Sequence[ExtractionIssue] = (),
) -> int:
    """Archiva el PDF y las metas extraídas en una transacción."""
    if not pdf.startswith(b"%PDF-") or not meals:
        raise ValueError("Se requiere un PDF y al menos un tiempo de comida")

    digest = sha256(pdf).hexdigest()
    kcal_min, kcal_max = objective_kcal_range or (None, None)

    with closing(sqlite3.connect(database_path())) as db, db:
        db.execute("PRAGMA foreign_keys = ON")
        db.execute("BEGIN IMMEDIATE")
        existing = db.execute(
            "SELECT id, plan_number FROM meal_plan_version WHERE document_sha256 = ?",
            (digest,),
        ).fetchone()
        if existing:
            version_id, existing_plan_number = existing
            if existing_plan_number != plan_number:
                raise ValueError("El PDF ya pertenece a otro número de plan")
            return version_id

        revision = db.execute(
            "SELECT coalesce(MAX(revision), 0) + 1 FROM meal_plan_version WHERE plan_number = ?",
            (plan_number,),
        ).fetchone()[0]
        db.execute(
            "INSERT INTO meal_plan_document (sha256, filename, pdf) VALUES (?, ?, ?)",
            (digest, Path(filename).name, pdf),
        )
        version_id = db.execute(
            """
            INSERT INTO meal_plan_version (
                plan_number, revision, document_sha256, objective,
                objective_kcal_min, objective_kcal_max, daily_requirement_text, goal_source_page
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                plan_number, revision, digest, objective, kcal_min, kcal_max,
                daily_requirement_text, goal_source_page,
            ),
        ).lastrowid
        for position, meal in enumerate(meals, 1):
            meal_key = _meal_key(meal.meal_type_id)
            if not meal_key:
                raise ValueError("Indica un nombre para cada tiempo de comida")
            db.execute(
                "INSERT INTO meal_type (id, name) VALUES (?, ?) ON CONFLICT (id) DO NOTHING",
                (meal_key, meal.meal_type_id.strip()),
            )
            meal_id = db.execute(
                """
                INSERT INTO meal_plan_meal (
                    version_id, position, meal_type_id, time, end_time, time_source_page,
                    declared_kcal, declared_kcal_source_page
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    version_id, position, meal_key, meal.time, meal.end_time,
                    meal.time_source_page, meal.declared_kcal, meal.declared_kcal_source_page,
                ),
            ).lastrowid
            db.executemany(
                "INSERT INTO meal_plan_portion (meal_id, group_id, quantity, source_page) VALUES (?, ?, ?, ?)",
                [(meal_id, p.group_id, p.quantity, p.source_page) for p in meal.portions],
            )
            db.executemany(
                """
                INSERT INTO meal_plan_menu_option (meal_id, position, label, menu_text, source_page)
                VALUES (?, ?, ?, ?, ?)
                """,
                [
                    (meal_id, i, option.label, option.menu_text, option.source_page)
                    for i, option in enumerate(meal.menu_options, 1)
                ],
            )
        db.executemany(
            """
            INSERT INTO meal_plan_daily_energy_target (
                version_id, position, scenario, intake_kcal, expenditure_kcal, source_page
            ) VALUES (?, ?, ?, ?, ?, ?)
            """,
            [
                (version_id, i, target.scenario, target.intake_kcal, target.expenditure_kcal, target.source_page)
                for i, target in enumerate(daily_energy_targets, 1)
            ],
        )
        db.executemany(
            """
            INSERT INTO meal_plan_extraction_issue (
                version_id, position, meal_position, field, status, detail, source_page, affects_calculation
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            [
                (version_id, i, issue.meal_position, issue.field, issue.status,
                 issue.detail, issue.source_page, issue.affects_calculation)
                for i, issue in enumerate(issues, 1)
            ],
        )
    return version_id


def get_meal_plan_targets(
    plan_number: int | None = None,
    meal_type: str = "",
    revision: int | None = None,
) -> dict[str, Any]:
    """Consulta porciones y kcal objetivo de un plan para diseñar comidas.

    Indica el número de plan si la persona lo especifica. Por defecto devuelve
    el mayor número de plan disponible, sin afirmar que esté vigente. Puedes
    filtrar por tiempo de comida, como preentreno, desayuno, almuerzo, merienda
    o cena. Incluye las opciones de menú guardadas y las dudas de extracción.
    Usa kcal como objetivo del tiempo de comida. kcal_source indica si la
    cifra viene del PDF o de las porciones. declared_kcal y calculated_kcal
    se devuelven por separado. Cuando el PDF declara las kcal, menciónalo y
    conserva esa cifra al proponer comidas. Si calculation_incomplete es true,
    presenta las kcal calculadas disponibles como un subtotal de las porciones
    conocidas. Si además falta la cifra declarada, pide aclarar la duda antes
    de usar el subtotal como meta.
    """
    if revision is not None and plan_number is None:
        raise ValueError("Indica el número de plan para consultar una revisión")
    if meal_type.strip() and not _meal_key(meal_type):
        raise ValueError("Indica un nombre válido para el tiempo de comida")
    return _get_plan_targets(plan_number=plan_number, meal_type=meal_type, revision=revision)


def _get_plan_targets(
    *,
    plan_number: int | None = None,
    meal_type: str = "",
    revision: int | None = None,
    version_id: int | None = None,
) -> dict[str, Any]:
    with closing(open_catalog_readonly()) as db:
        selected = db.execute(
            """
            SELECT v.id AS version_id, v.plan_number, v.revision, v.imported_at,
                   v.objective, v.objective_kcal_min, v.objective_kcal_max,
                   v.daily_requirement_text, v.goal_source_page,
                   d.filename AS source_filename, d.sha256 AS source_sha256
            FROM meal_plan_version v
            JOIN meal_plan_document d ON d.sha256 = v.document_sha256
            WHERE (:number IS NULL OR v.plan_number = :number)
              AND (:revision IS NULL OR v.revision = :revision)
              AND (:version_id IS NULL OR v.id = :version_id)
            ORDER BY v.plan_number DESC, v.revision DESC
            LIMIT 1
            """,
            {"number": plan_number, "revision": revision, "version_id": version_id},
        ).fetchone()
        if selected is None:
            raise ValueError("No hay una versión guardada que coincida con el plan solicitado")

        plan = dict(selected)
        version_id = plan["version_id"]
        plan["daily_energy_targets"] = [
            dict(row) for row in db.execute(
                """
                SELECT scenario, intake_kcal, expenditure_kcal, source_page
                FROM meal_plan_daily_energy_target WHERE version_id = ? ORDER BY position
                """,
                (version_id,),
            )
        ]
        issues = [
            dict(row, affects_calculation=bool(row["affects_calculation"]))
            for row in db.execute(
                """
                SELECT meal_position, field, status, detail, source_page, affects_calculation
                FROM meal_plan_extraction_issue WHERE version_id = ? ORDER BY position
                """,
                (version_id,),
            )
        ]
        totals = db.execute(
            """
            SELECT SUM(coalesce(m.declared_kcal, e.calculated_kcal)) AS kcal,
                   SUM(e.calculated_kcal) AS calculated_kcal,
                   COUNT(m.declared_kcal) AS meals_with_declared_kcal,
                   COUNT(e.calculated_kcal) AS meals_with_calculated_kcal,
                   COUNT(*) - COUNT(e.calculated_kcal) AS meals_without_calculated_kcal,
                   COUNT(*) - COUNT(coalesce(m.declared_kcal, e.calculated_kcal)) AS meals_without_kcal,
                   SUM(e.free_group_count) AS free_group_count
            FROM meal_plan_meal m
            JOIN meal_plan_meal_energy e ON e.meal_id = m.id
            WHERE m.version_id = ?
            """,
            (version_id,),
        ).fetchone()
        meal_rows = db.execute(
            """
            SELECT m.id AS meal_id, m.position, m.meal_type_id, t.name, m.time, m.end_time, m.time_source_page,
                   m.declared_kcal, m.declared_kcal_source_page,
                   e.calculated_kcal, e.free_group_count,
                   coalesce(m.declared_kcal, e.calculated_kcal) AS kcal,
                   CASE WHEN m.declared_kcal IS NOT NULL THEN 'declarada'
                        WHEN e.calculated_kcal IS NOT NULL THEN 'calculada' END AS kcal_source
            FROM meal_plan_meal m
            JOIN meal_type t ON t.id = m.meal_type_id
            JOIN meal_plan_meal_energy e ON e.meal_id = m.id
            WHERE m.version_id = ?
              AND (? = '' OR m.meal_type_id = ?)
            ORDER BY m.position
            """,
            (version_id, _meal_key(meal_type), _meal_key(meal_type)),
        )
        meals = [dict(row, portions=[]) for row in meal_rows]
        for meal in meals:
            rows = db.execute(
                """
                SELECT p.group_id, g.name AS group_name, p.quantity,
                       CASE WHEN p.quantity IS NULL THEN 'libre' ELSE 'cuantificada' END AS mode,
                       g.kcal AS kcal_per_portion,
                       p.quantity * g.kcal AS calculated_kcal,
                       g.carbs_g AS carbs_g_per_portion, g.protein_g AS protein_g_per_portion,
                       g.fat_g AS fat_g_per_portion, p.source_page
                FROM meal_plan_portion p
                JOIN portion_group g ON g.id = p.group_id
                WHERE p.meal_id = :meal_id
                ORDER BY p.rowid
                """,
                {"meal_id": meal["meal_id"]},
            )
            meal["portions"] = [dict(row) for row in rows]
            meal["menu_options"] = [
                dict(row) for row in db.execute(
                    """
                    SELECT label, menu_text, source_page FROM meal_plan_menu_option
                    WHERE meal_id = ? ORDER BY position
                    """,
                    (meal["meal_id"],),
                )
            ]
            meal["calculation_incomplete"] = meal["calculated_kcal"] is None or any(
                issue["affects_calculation"] and issue["meal_position"] in (None, meal["position"])
                for issue in issues
            )
        declared_positions = {
            row[0] for row in db.execute(
                "SELECT position FROM meal_plan_meal WHERE version_id = ? AND declared_kcal IS NOT NULL",
                (version_id,),
            )
        }
        day = dict(
            totals,
            calculated_kcal_incomplete=bool(totals["meals_without_calculated_kcal"]) or any(
                issue["affects_calculation"] for issue in issues
            ),
            calculation_incomplete=bool(totals["meals_without_kcal"]) or any(
                issue["affects_calculation"] and issue["meal_position"] not in declared_positions
                for issue in issues
            ),
        )
        return {"plan": plan, "day": day, "meals": meals, "issues": issues}

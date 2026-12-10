"""Deterministic reader for the documented Spanish meal table layout."""

import re
from dataclasses import replace
from fractions import Fraction

from meal_plans.catalog import (
    DailyEnergyTarget,
    ExtractionIssue,
    MealTarget,
    MenuOption,
    PortionTarget,
)
from meal_plans.transcription import PlanTranscription
from portion_bank.catalog import normalize_search_key


_COLUMNS = ("tiempo de comida", "horario", "porciones", "kcal")
_TIME = r"(?:[01]?\d|2[0-3]):[0-5]\d"
_NUMBER = r"[0-9]{1,6}(?:[.,][0-9]{1,4})?"
_RANGE_SEPARATOR = r"\s*(?:[-–—]|a)\s*"
_MISSING = {"", "-", "–", "—"}
_PORTION_NAME_ALIASES = {
    "frutas": "fruta",
    "carbohidratos": "carbohidrato",
    "proteinas magras": "proteina_magra",
    "proteinas medias": "proteina_media",
    "grasas": "grasa",
    "lacteos": "lacteo",
}


def _meal_row(
    columns: list[str], page: int, position: int, groups: dict[str, str]
) -> tuple[MealTarget, list[ExtractionIssue]]:
    name, time_cell, portions_cell, kcal_cell = columns
    issues = []
    time, end_time, kcal = None, None, None

    times = re.fullmatch(rf"({_TIME})(?:{_RANGE_SEPARATOR}({_TIME}))?", time_cell, re.IGNORECASE)
    if times:
        time = times.group(1).zfill(5)
        end_time = times.group(2).zfill(5) if times.group(2) else None
        if end_time and end_time <= time:
            times = None
            time, end_time = None, None
    if not times and time_cell not in _MISSING:
        issues.append(ExtractionIssue("horario", "ambiguo", time_cell, page, position))

    energy = re.fullmatch(rf"({_NUMBER})(?:\s+kcal)?", kcal_cell, re.IGNORECASE)
    if energy:
        kcal = float(energy.group(1).replace(",", "."))
    elif kcal_cell not in _MISSING:
        issues.append(ExtractionIssue("kcal declaradas", "ambiguo", kcal_cell, page, position))

    portions = {}
    duplicate_groups = set()
    for token in portions_cell.split(";"):
        token = token.strip()
        if token in _MISSING:
            continue
        item = re.fullmatch(rf"(.+?)\s*:\s*({_NUMBER}|[0-9]{{1,6}}/[0-9]{{1,6}}|libre)", token, re.IGNORECASE)
        group_id = groups.get(normalize_search_key(item.group(1))) if item else None
        if not item or not group_id:
            issues.append(ExtractionIssue("porciones", "ambiguo", token, page, position, True))
            continue
        if group_id in duplicate_groups:
            continue
        if group_id in portions:
            duplicate_groups.add(group_id)
            del portions[group_id]
            issues.append(ExtractionIssue("porciones", "ambiguo", f"Grupo repetido: {group_id}", page, position, True))
            continue
        amount = item.group(2).lower()
        try:
            quantity = None if amount == "libre" else float(Fraction(amount.replace(",", ".")))
        except (ValueError, ZeroDivisionError):
            issues.append(ExtractionIssue("porciones", "ambiguo", token, page, position, True))
            continue
        portions[group_id] = PortionTarget(group_id, quantity, page)
    if not portions and not any(issue.affects_calculation for issue in issues):
        issues.append(ExtractionIssue("porciones", "ilegible", "Sin cantidades de porciones", page, position, True))

    return MealTarget(
        meal_type_id=name,
        time=time,
        end_time=end_time,
        time_source_page=page if time is not None else None,
        declared_kcal=kcal,
        declared_kcal_source_page=page if kcal is not None else None,
        portions=tuple(portions.values()),
    ), issues


def extract_plan_table(
    pages: list[str], portion_groups: list[dict[str, str]]
) -> tuple[int | None, PlanTranscription]:
    """Read the supported layout, recording unclear cells and refusing unreadable rows."""
    groups = {}
    for entry in portion_groups:
        groups[normalize_search_key(entry["name"])] = entry["group_id"]
        groups[normalize_search_key(entry["group_id"])] = entry["group_id"]
    groups.update({name: group for name, group in _PORTION_NAME_ALIASES.items() if group in groups.values()})

    plan_numbers = set()
    meals, issues, options, daily_targets = [], [], [], []
    plan_fields = {}
    found_table = False
    for page, text in enumerate(pages, 1):
        section = None
        if not text.strip():
            raise ValueError(f"La página {page} no tiene texto extraíble")
        for line in text.splitlines():
            line = line.strip()
            if not line:
                continue
            columns = re.split(r"\s{2,}|\t+", line)
            if tuple(map(normalize_search_key, columns)) == _COLUMNS:
                found_table = True
                section = "table"
                continue

            key = normalize_search_key(line)
            heading = re.fullmatch(
                r"plan de alimentacion(?:\s*(?:n(?:[.°º]*o?\.?)|numero|#))?\s*([1-9]\d{0,8})", key
            )
            if heading:
                plan_numbers.add(int(heading.group(1)))
                continue
            if re.fullmatch(r"pagina\s+\d+(?:\s+de\s+\d+)?", key):
                continue
            if key.rstrip(":") in {"opciones de menu", "alternativas de menu"}:
                section = "menu"
                continue
            if key.rstrip(":") == "notas":
                section = None
                continue

            objective = re.fullmatch(r"objetivo\s*:\s*(.+)", line, re.IGNORECASE)
            goal = re.fullmatch(
                r"meta diaria(?:\s*\(([^)]+)\))?\s*:\s*(.+)", line, re.IGNORECASE
            )
            if objective:
                plan_fields["objective"] = objective.group(1)
                plan_fields.setdefault("goal_source_page", page)
                continue
            if goal:
                scenario, value = goal.groups()
                energy = re.fullmatch(
                    rf"([1-9][0-9]{{0,5}})(?:{_RANGE_SEPARATOR}([1-9][0-9]{{0,5}}))?\s*kcal"
                    r"(?:\s*;\s*gasto\s+([1-9][0-9]{0,5})\s*kcal)?",
                    value,
                    re.IGNORECASE,
                )
                if scenario and energy and not energy.group(2):
                    intake, _, expenditure = energy.groups()
                    daily_targets.append(
                        DailyEnergyTarget(scenario, int(intake), page, int(expenditure) if expenditure else None)
                    )
                elif scenario is None and energy and not energy.group(3) and "objective_kcal_range" not in plan_fields:
                    minimum, maximum, _ = energy.groups()
                    plan_fields["objective_kcal_range"] = (int(minimum), int(maximum or minimum))
                    plan_fields["daily_requirement_text"] = value
                    plan_fields.setdefault("goal_source_page", page)
                else:
                    issues.append(ExtractionIssue("meta diaria", "ambiguo", line, page))
                continue

            if section == "table":
                if len(columns) != len(_COLUMNS):
                    raise ValueError(f"Una fila de la tabla no se pudo leer en la página {page}")
                meal, row_issues = _meal_row(columns, page, len(meals) + 1, groups)
                meals.append(meal)
                issues.extend(row_issues)
            elif section == "menu":
                values = [value.strip() for value in line.split("|", 2)]
                if len(values) == 3 and all(values):
                    options.append((values[0], MenuOption(values[2], page, values[1])))
                else:
                    issues.append(ExtractionIssue("opción de menú", "ambiguo", line, page))
            elif len(columns) >= 3 and (re.search(_TIME, columns[1]) or ":" in columns[2]):
                raise ValueError(f"Hay posibles filas de comidas sin encabezado en la página {page}")
            elif line.count("|") == 2:
                raise ValueError(f"Hay posibles opciones de menú sin encabezado en la página {page}")

    if not found_table or not meals:
        raise ValueError("No se encontró una tabla legible con Tiempo de comida, Horario, Porciones y Kcal")
    if len(plan_numbers) > 1:
        raise ValueError("El PDF contiene más de un número de plan")

    for meal_name, option in options:
        positions = [
            index for index, meal in enumerate(meals)
            if normalize_search_key(meal.meal_type_id) == normalize_search_key(meal_name)
        ]
        if len(positions) != 1:
            issues.append(ExtractionIssue("opción de menú", "ambiguo", meal_name, option.source_page))
            continue
        index = positions[0]
        meals[index] = replace(meals[index], menu_options=meals[index].menu_options + (option,))

    return next(iter(plan_numbers), None), PlanTranscription(
        **plan_fields, meals=meals, issues=issues, daily_energy_targets=daily_targets
    )

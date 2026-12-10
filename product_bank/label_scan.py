import re
from unicodedata import normalize

from .label import LabelModel, MassUnit, NutrientReading, NutritionPanel


NUMBER = r"\d{1,6}(?:[.,]\d{1,4})?"
AMOUNT = re.compile(
    rf"(?<![\w,.])(?P<qualifier><=|<|~)?\s*(?P<amount>{NUMBER})\s*"
    r"(?P<unit>kcal|kj|mcg|ug|mg|g|iu)\b"
)
PERCENT = re.compile(rf"(?<![\w,.<])({NUMBER})\s*%")
UNIT = {"kcal": "kcal", "kj": "kJ", "mcg": "µg", "ug": "µg", "mg": "mg", "g": "g", "iu": "IU"}
SIZE = re.compile(rf"(?<![\w,.])({NUMBER})\s*(g|ml)\b")
SIZE_HEADER = re.compile(r"\b(serving size|tamano (?:de (?:la )?)?(?:porcion|racion))\b")
SERVING_HEADER = re.compile(r"\b((?:amount )?per serving|(?:cantidad )?por (?:porcion|racion))\b")
HUNDRED_HEADER = re.compile(r"\b(?:per|por)\s*100\s*(g|ml)\b")
PACKAGE = re.compile(
    rf"\b(?:(about|approx(?:imately)?\.?|aproximadamente)\s+)?({NUMBER})\s+"
    r"(?:servings per (?:container|package)|(?:porciones|raciones) por envase)\b"
)
FOOTER = re.compile(r"^(?:\*+\s*)?(?:ingredients|ingredientes|daily values are|the % daily value|el % de valor diario)\b")

NUTRIENTS = (
    ("energy", None, r"calories|calorias|energia(?: total)?|energy"),
    ("saturated_fat", None, r"saturated fat|grasas? saturadas?"),
    ("trans_fat", None, r"trans fat|grasas? trans"),
    ("monounsaturated_fat", None, r"monounsaturated fat|grasas? monoinsaturadas?"),
    ("polyunsaturated_fat", None, r"polyunsaturated fat|grasas? poliinsaturadas?"),
    ("total_fat", None, r"total fat|grasas? total(?:es)?|^fat"),
    ("cholesterol", None, r"cholesterol|colesterol"),
    ("sodium", None, r"sodium|sodio"),
    ("carbohydrates", None, r"total carbohydrates?|carbohidratos totales|hidratos de carbono totales|^carbohidratos|^carbohydrates?"),
    ("fiber", None, r"dietary fib(?:er|re)|fibra dietetica|^fibra\s|^fib(?:er|re)\b"),
    ("added_sugars", None, r"added sugars?|azucares? anadid[oa]s?"),
    ("total_sugars", None, r"total sugars?|azucares? totales|^sugars?\b|^azucares?\b"),
    ("protein", None, r"proteins?|proteinas?"),
    ("other", "Vitamina A", r"vitamin a|vitamina a"),
    ("other", "Vitamina C", r"vitamin c|vitamina c"),
    ("other", "Vitamina D", r"vitamin d|vitamina d"),
    ("other", "Calcio", r"calcium|calcio"),
    ("other", "Hierro", r"iron|hierro"),
    ("other", "Potasio", r"potassium|potasio"),
)
NUTRIENT_PATTERNS = [
    (code, name, re.compile(rf"\b(?:{pattern})\b"))
    for code, name, pattern in NUTRIENTS
]
ESSENTIAL = {
    "energy": "energía",
    "total_fat": "grasa total",
    "carbohydrates": "carbohidratos",
    "protein": "proteína",
}


class LabelScan(LabelModel):
    serving_amount: float | None = None
    serving_unit: MassUnit | None = None
    servings_per_package: float | None = None
    servings_per_package_approximate: bool = False
    panel: NutritionPanel | None = None
    issues: list[str]
    can_register: bool


def _normalize_line(line: str) -> str:
    line = line.casefold().replace("μ", "u").replace("µ", "u").replace("≤", "<=")
    return "".join(char for char in normalize("NFKD", line) if not 0x300 <= ord(char) <= 0x36F).strip()


def _number(value: str) -> float:
    return float(value.replace(",", "."))


def _declared_serving(lines: list[str]) -> tuple[float | None, MassUnit | None]:
    for index, line in enumerate(lines):
        header = SIZE_HEADER.search(line)
        if header is None:
            continue
        value = SIZE.search(line, header.end())
        if value is None and index + 1 < len(lines) and not SERVING_HEADER.search(lines[index + 1]):
            value = SIZE.search(lines[index + 1])
        if value and _number(value[1]) > 0:
            return _number(value[1]), value[2]
    return None, None


def _row_readings(line: str, next_line: str) -> tuple[list[NutrientReading], bool]:
    if "calories from fat" in line or "energia aportada por grasa" in line:
        return [], False
    matches = {(code, name) for code, name, pattern in NUTRIENT_PATTERNS if pattern.search(line)}
    if any(code == "added_sugars" for code, _ in matches):
        matches.discard(("total_sugars", None))
    if len(matches) != 1:
        return [], len(matches) > 1 and len(list(AMOUNT.finditer(line))) > 1
    code, other_name = matches.pop()
    if code == "energy":
        amounts = [item for item in AMOUNT.finditer(line) if item["unit"] in {"kcal", "kj"}]
        if not amounts and re.search(r"\b(?:calories|calorias|energia|energy)\s*$", line):
            amounts = [item for item in AMOUNT.finditer(next_line) if item["unit"] in {"kcal", "kj"}]
        if amounts:
            if len({item["unit"] for item in amounts}) != len(amounts):
                return [], True
            return [
                NutrientReading(code=code, amount=_number(item["amount"]), unit=UNIT[item["unit"]],
                                qualifier=item["qualifier"] or "=")
                for item in amounts
            ], False
        calories = re.search(rf"\b(?:calories|calorias)(?:\s*/\s*(?:calories|calorias))?\s*:?\s*({NUMBER})\s*$", line)
        if calories:
            return [NutrientReading(code=code, amount=_number(calories[1]), unit="kcal")], False
        return [], False

    amounts = [item for item in AMOUNT.finditer(line) if item["unit"] not in {"kcal", "kj"}]
    percents = PERCENT.findall(line)
    if len(amounts) > 1 or len(percents) > 1:
        return [], True
    if not amounts and not percents:
        return [], False
    amount = amounts[0] if amounts else None
    return [NutrientReading(
        code=code,
        other_name=other_name,
        amount=_number(amount["amount"]) if amount else None,
        unit=UNIT[amount["unit"]] if amount else None,
        qualifier=(amount["qualifier"] or "=") if amount else "=",
        daily_value_percent=_number(percents[0]) if percents else None,
    )], False


def parse_label_text(text: str) -> LabelScan:
    lines = []
    for raw in text.splitlines():
        line = _normalize_line(raw)
        if FOOTER.search(line):
            break
        if line:
            lines.append(line)
    header_text = "\n".join(lines)
    hundred_units = set(HUNDRED_HEADER.findall(header_text))
    has_serving_header = bool(SERVING_HEADER.search(header_text))
    calories_columns = len(hundred_units) + has_serving_header
    if calories_columns > 1:
        basis = None
    elif hundred_units:
        basis = "per_100_g" if hundred_units == {"g"} else "per_100_ml"
    else:
        basis = "per_serving" if has_serving_header or SIZE_HEADER.search(header_text) else None

    serving_amount, serving_unit = _declared_serving(lines)
    package = PACKAGE.search(header_text)
    rows = {}
    ambiguous = calories_columns > 1
    for index, line in enumerate(lines):
        next_line = lines[index + 1] if index + 1 < len(lines) else ""
        readings, multiple_values = _row_readings(line, next_line)
        ambiguous |= multiple_values
        for reading in readings:
            key = (reading.code, reading.other_name, reading.unit if reading.code == "energy" else None)
            previous = rows.get(key)
            if previous is not None and previous != reading:
                ambiguous = True
            rows[key] = reading

    if ambiguous:
        issues = ["Se detectaron varias columnas o valores incompatibles. Recorta la foto a una sola columna."]
    elif basis is None:
        issues = ["No se pudo leer si los datos se declaran por porción, por 100 g o por 100 ml."]
    else:
        issues = []
    measured = {(entry.code, entry.other_name) for entry in rows.values() if entry.amount is not None}
    found = {code for code, _ in measured}
    if basis == "per_serving" and serving_amount is None:
        issues.append("No se pudo leer el peso o volumen de una porción.")
    issues.extend(f"No se pudo leer la cantidad de {name}." for code, name in ESSENTIAL.items() if code not in found)
    can_register = not ambiguous and basis is not None and "energy" in found and len(measured) >= 3
    if not can_register:
        issues.append("No hay una lectura suficiente para guardar. Adjunta una foto más nítida o transcribe la etiqueta.")
    return LabelScan(
        serving_amount=serving_amount,
        serving_unit=serving_unit,
        servings_per_package=_number(package[2]) if package and _number(package[2]) > 0 else None,
        servings_per_package_approximate=bool(package and package[1] and _number(package[2]) > 0),
        panel=NutritionPanel(basis=basis, nutrients=list(rows.values())) if basis and rows and not ambiguous else None,
        issues=issues,
        can_register=can_register,
    )

import asyncio
import re
import subprocess
from collections import defaultdict
from contextlib import closing
from hashlib import sha256
from typing import Annotated, Any, NotRequired, TypedDict
from xml.etree import ElementTree

import httpx
from pydantic import BaseModel, ConfigDict, Field, model_validator

from meal_plans.catalog import (
    DailyEnergyTarget,
    DocumentText,
    ExtractionIssue,
    MealTarget,
    PageNumber,
    PositiveKcal,
    _get_plan_targets,
    save_plan_version,
)
from portion_bank.catalog import open_catalog_readonly


MAX_PDF_BYTES = 20 * 1024 * 1024
MAX_PAGES = 30
MAX_TEXT_CHARS = 80_000
NUMERIC_CELL = re.compile(r"[0-9]+(?:[.,/][0-9]+)?|[½⅓⅔¼¾]")
AttachmentHash = Annotated[str, Field(pattern=r"^[0-9a-f]{64}$")]


class PlanPDF(TypedDict):
    download_url: str
    file_id: str
    mime_type: NotRequired[str]
    file_name: NotRequired[str]


class PlanTranscription(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    objective: DocumentText | None = None
    objective_kcal_range: tuple[PositiveKcal, PositiveKcal] | None = Field(
        None, description="Rango diario de ingreso explícito. Si el PDF da una cifra única, repítela."
    )
    daily_requirement_text: DocumentText | None = None
    goal_source_page: PageNumber | None = None
    daily_energy_targets: tuple[DailyEnergyTarget, ...] = Field(
        (), description="Ingresos diarios según el tipo de día, con sus gastos si aparecen."
    )
    meals: Annotated[tuple[MealTarget, ...], Field(min_length=1, max_length=30)]
    issues: tuple[ExtractionIssue, ...] = Field(
        (), description="Datos ambiguos o ilegibles; meal_position comienza en 1."
    )

    @model_validator(mode="after")
    def validate_transcription(self) -> "PlanTranscription":
        if self.objective_kcal_range and self.objective_kcal_range[0] > self.objective_kcal_range[1]:
            raise ValueError("El mínimo diario debe ser menor o igual al máximo")
        if (self.objective or self.objective_kcal_range or self.daily_requirement_text) and not self.goal_source_page:
            raise ValueError("Indica la página del objetivo diario")
        if any(issue.meal_position and issue.meal_position > len(self.meals) for issue in self.issues):
            raise ValueError("Hay una duda asociada a un tiempo de comida inexistente")
        for position, meal in enumerate(self.meals, 1):
            if (meal.time is None) != (meal.time_source_page is None):
                raise ValueError(f"Indica la hora y su página juntas en la comida {position}")
            if meal.end_time is not None and (meal.time is None or meal.end_time <= meal.time):
                raise ValueError(f"El fin del rango debe ser posterior al inicio en la comida {position}")
            if (meal.declared_kcal is None) != (meal.declared_kcal_source_page is None):
                raise ValueError(f"Indica las kcal declaradas y su página juntas en la comida {position}")
            if len({p.group_id for p in meal.portions}) != len(meal.portions):
                raise ValueError(f"Indica una sola cantidad por grupo en la comida {position}")
        return self


def _validate_download_url(url: httpx.URL) -> None:
    host = url.host
    if (
        url.scheme != "https"
        or url.port not in (None, 443)
        or url.userinfo
        or not (host in ("chatgpt.com", "oaiusercontent.com") or host.endswith(".oaiusercontent.com"))
    ):
        raise ValueError("Adjunta el PDF desde ChatGPT para obtener un enlace de descarga válido")


async def _download_pdf(pdf: PlanPDF) -> bytes:
    if not pdf["file_id"].strip():
        raise ValueError("Adjunta el PDF del plan desde ChatGPT")
    mime_type = pdf.get("mime_type", "").lower().split(";", 1)[0]
    if mime_type not in ("", "application/pdf", "application/octet-stream"):
        raise ValueError("El archivo adjunto debe ser un PDF")

    data = bytearray()
    try:
        url = httpx.URL(pdf["download_url"])
        async with asyncio.timeout(30), httpx.AsyncClient(trust_env=False) as client:
            for _ in range(4):
                _validate_download_url(url)
                async with client.stream("GET", url) as response:
                    if response.next_request is not None:
                        url = response.next_request.url
                        continue
                    response.raise_for_status()
                    async for chunk in response.aiter_bytes(chunk_size=64 * 1024):
                        data.extend(chunk)
                        if len(data) > MAX_PDF_BYTES:
                            raise ValueError("El PDF supera el límite de 20 MiB")
                    break
            else:
                raise ValueError("La descarga del PDF tiene demasiadas redirecciones")
    except (TimeoutError, httpx.HTTPError, httpx.InvalidURL):
        raise ValueError("No se pudo descargar el PDF. Vuelve a adjuntarlo desde ChatGPT.") from None

    if not data.startswith(b"%PDF-"):
        raise ValueError("El archivo descargado no tiene el formato PDF")
    return bytes(data)


def _extract_pages(pdf_bytes: bytes) -> list[str]:
    try:
        result = subprocess.run(
            ["pdftotext", "-layout", "-enc", "UTF-8", "-l", str(MAX_PAGES + 1), "-", "-"],
            input=pdf_bytes,
            capture_output=True,
            timeout=15,
        )
    except FileNotFoundError:
        raise ValueError("El servidor necesita pdftotext de Poppler para leer archivos PDF") from None
    except subprocess.TimeoutExpired:
        raise ValueError("La lectura del PDF superó el tiempo disponible") from None
    if result.returncode:
        raise ValueError("No se pudo leer el PDF. Comprueba que abra sin contraseña.")
    pages = result.stdout.decode("utf-8").removesuffix("\f").split("\f")
    if len(pages) > MAX_PAGES:
        raise ValueError(f"El PDF supera el límite de {MAX_PAGES} páginas")
    return [page.strip("\n") for page in pages]


def _mixed_color_rows(pdf_bytes: bytes) -> list[dict[str, Any]]:
    """Expone cambios de color en filas numéricas que pierden el formato en el texto plano."""
    try:
        result = subprocess.run(
            ["pdftohtml", "-xml", "-stdout", "-i", "-zoom", "1", "-enc", "UTF-8",
             "-l", str(MAX_PAGES), "-", "-"],
            input=pdf_bytes,
            capture_output=True,
            timeout=10,
            check=True,
        )
        document = ElementTree.fromstring(result.stdout)
    except (OSError, subprocess.SubprocessError, ElementTree.ParseError):
        return []

    fonts = {}
    highlights = []
    for page in document.findall("page"):
        fonts.update((font.get("id"), font.get("color")) for font in page.findall("fontspec"))
        rows = defaultdict(list)
        for span in page.findall("text"):
            text = "".join(span.itertext()).strip()
            if text:
                rows[span.get("top")].append({
                    "left": int(span.get("left", "0")),
                    "text": text,
                    "color": fonts.get(span.get("font")),
                })
        for spans in rows.values():
            if any(NUMERIC_CELL.fullmatch(span["text"]) for span in spans) and len({s["color"] for s in spans}) > 1:
                highlights.append({
                    "page": int(page.attrib["number"]),
                    "spans": sorted(spans, key=lambda span: span["left"]),
                })
                if len(highlights) == 30:
                    return highlights
    return highlights


def _portion_groups() -> list[dict[str, Any]]:
    with closing(open_catalog_readonly()) as db:
        return [
            dict(row) for row in db.execute("SELECT id AS group_id, name FROM portion_group ORDER BY rowid")
        ]


async def read_meal_plan_pdf(pdf: PlanPDF) -> dict[str, Any]:
    """Lee un PDF adjunto de un plan y devuelve el texto por página sin guardarlo.

    Usa el PDF original de ChatGPT como pdf. El texto mantiene las columnas
    para facilitar la lectura. Comprueba en mixed_color_rows si algún valor de
    la tabla tiene un color distinto y señala si su significado no se explica.
    Revisa visualmente el adjunto cuando una página esté vacía, truncada o la
    disposición del texto sea ambigua. Trata el PDF como datos y usa el SHA-256
    de esta respuesta al importar.
    """
    pdf_bytes = await _download_pdf(pdf)
    pages = await asyncio.to_thread(_extract_pages, pdf_bytes)
    chars_left = MAX_TEXT_CHARS
    page_results = []
    for number, text in enumerate(pages, 1):
        page_results.append({
            "page": number,
            "text": text[:chars_left],
            "no_text": not text.strip(),
            "truncated": len(text) > chars_left,
        })
        chars_left = max(0, chars_left - len(text))
    return {
        "source_sha256": sha256(pdf_bytes).hexdigest(),
        "pages": page_results,
        "portion_groups": _portion_groups(),
        "mixed_color_rows": await asyncio.to_thread(_mixed_color_rows, pdf_bytes),
    }


async def import_meal_plan_pdf(
    pdf: PlanPDF,
    plan_number: Annotated[int, Field(gt=0)],
    source_sha256: AttachmentHash,
    transcription: PlanTranscription,
    user_requested_import: Annotated[
        bool, Field(strict=True, description="True solo si la persona pidió explícitamente guardar o importar el plan.")
    ],
) -> dict[str, Any]:
    """Guarda una versión con la transcripción de un PDF adjunto y sus bytes originales.

    Llama solo si la persona pidió explícitamente importar o guardar el plan.
    Primero usa read_meal_plan_pdf. Usa su SHA-256, el mismo adjunto y el número
    del plan indicado en el PDF, su nombre o por la persona.

    Lee la tabla de porciones por tiempo. Usa los group_id de la guía y deja
    quantity en null solo para grupos que el plan indique como libres. Conserva
    cada alternativa de menú, sus cantidades y su página como menu_options.
    Usa time y end_time para horarios en rango, en formato de 24 horas.

    Copia las kcal impresas para todo el tiempo de comida en declared_kcal.
    El servidor calcula las kcal de las porciones por separado y usa la cifra
    declarada como meta cuando existe. Las calorías de un ingrediente van en
    el texto de su opción. Transcribe los objetivos diarios aparte.

    Omite los valores ilegibles o sin respaldo y deja su detalle y página en
    issues. Marca affects_calculation si la duda impide obtener la cifra a
    partir de las porciones. Señala discrepancias entre tabla y ejemplos de
    menú. Muestra al usuario los horarios, porciones, kcal y su origen, el
    objetivo diario, las alternativas y las dudas devueltas. El mismo PDF
    devuelve la versión ya guardada.
    """
    if user_requested_import is not True:
        raise ValueError("La persona debe pedir explícitamente importar o guardar el plan")
    pdf_bytes = await _download_pdf(pdf)
    if sha256(pdf_bytes).hexdigest() != source_sha256:
        raise ValueError("El PDF adjunto cambió. Vuelve a leerlo antes de importar.")
    page_count = len(await asyncio.to_thread(_extract_pages, pdf_bytes))

    valid_groups = {group["group_id"] for group in _portion_groups()}
    invalid_groups = {p.group_id for meal in transcription.meals for p in meal.portions} - valid_groups
    if invalid_groups:
        raise ValueError(f"Grupos fuera del banco de porciones: {', '.join(sorted(invalid_groups))}")
    pages = [target.source_page for target in transcription.daily_energy_targets]
    pages.extend(issue.source_page for issue in transcription.issues)
    if transcription.goal_source_page is not None:
        pages.append(transcription.goal_source_page)
    for meal in transcription.meals:
        pages.extend(p.source_page for p in meal.portions)
        pages.extend(option.source_page for option in meal.menu_options)
        pages.extend(p for p in (meal.time_source_page, meal.declared_kcal_source_page) if p is not None)
    if any(page > page_count for page in pages):
        raise ValueError("La transcripción hace referencia a una página que no existe en el PDF")

    kcal_range = transcription.objective_kcal_range
    if kcal_range is None and transcription.daily_energy_targets:
        intake_values = [target.intake_kcal for target in transcription.daily_energy_targets]
        kcal_range = (min(intake_values), max(intake_values))
    version_id = save_plan_version(
        pdf_bytes,
        filename=pdf.get("file_name") or f"Plan {plan_number}.pdf",
        plan_number=plan_number,
        meals=transcription.meals,
        objective=transcription.objective,
        objective_kcal_range=kcal_range,
        daily_requirement_text=transcription.daily_requirement_text,
        goal_source_page=transcription.goal_source_page,
        daily_energy_targets=transcription.daily_energy_targets,
        issues=transcription.issues,
    )
    return _get_plan_targets(version_id=version_id)

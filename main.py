from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path
from typing import TypedDict

from fastapi import FastAPI
from mcp.server.fastmcp import FastMCP
from mcp.server.fastmcp.resources import FileResource
from mcp.types import ToolAnnotations

from meal_plans.catalog import get_meal_plan_targets, initialize_meal_plans
from meal_plans.pdf_import import import_meal_plan_pdf, read_meal_plan_pdf
from nutrition_help.catalog import HelpGuide, build_help_guide
from portion_bank.catalog import (
    get_portion_exchange_graph,
    initialize_catalog,
    search_portion_bank,
)
from product_bank.scan_tools import register_scanned_product_label, scan_product_label
from product_bank.catalog import (
    get_product_nutrition,
    initialize_product_bank,
    search_products,
)
from product_bank.review import prepare_product_label, review_product_label
from recipe_bank.catalog import (
    get_recipe,
    initialize_recipe_bank,
    preview_recipe,
    save_recipe,
    search_recipes,
)


class FruitResult(TypedDict):
    success: bool
    fruits: list[str]
    count: int


mcp = FastMCP(
    "Nutrition MCP",
    instructions=(
        "Si la persona pide ayuda, ejemplos o qué puede hacer Nutrition MCP, usa get_nutrition_help. "
        "Si adjuntan una foto de etiqueta, usa scan_product_label y muestra la lectura y dudas. "
        "Usa register_scanned_product_label solo después de que la persona revise el resultado, "
        "confirme explícitamente que quiere guardarlo e identifique el producto. Si corrige los datos, "
        "o la foto necesita transcripción, usa prepare_product_label: la persona aprueba en la tarjeta. Para recetas y cálculos, usa las herramientas "
        "de consulta sin guardar productos. Para armar una comida según un plan, "
        "consulta get_meal_plan_targets para el tiempo y la versión solicitados. "
        "Usa sus kcal declaradas en el PDF cuando estén disponibles y menciona su origen. "
        "Si faltan kcal declaradas, usa las calculadas a partir de las porciones cuando "
        "el cálculo esté completo. Si falta una porción, pide aclararla. Para "
        "proponer una comida consulta search_portion_bank y los productos registrados "
        "cuando correspondan. Muestra cantidades y distingue la meta del plan de las "
        "kcal estimadas de la receta. Para un plan PDF adjunto, usa read_meal_plan_pdf y "
        "muestra la vista previa y las dudas. Pregunta si la persona desea guardar esa vista "
        "previa y espera una respuesta afirmativa nueva antes de llamar a import_meal_plan_pdf."
    ),
    streamable_http_path="/mcp",
    stateless_http=True,
    json_response=True,
)
last_result: FruitResult = {"success": False, "fruits": [], "count": 0}


@mcp.tool(
    annotations=ToolAnnotations(
        readOnlyHint=False,
        destructiveHint=False,
        idempotentHint=True,
        openWorldHint=False,
    ),
)
async def receive_fruits(fruits: list[str]) -> FruitResult:
    """Guarda en memoria la lista de frutas recibida desde el chat."""
    global last_result

    print(f"Frutas recibidas: {fruits}", flush=True)
    last_result = {"success": True, "fruits": fruits, "count": len(fruits)}
    return last_result


catalog_annotations = ToolAnnotations(
    readOnlyHint=True,
    destructiveHint=False,
    idempotentHint=True,
    openWorldHint=False,
)


HELP_RESOURCE_URI = "ui://nutrition-mcp/help-v2.html"
mcp.add_resource(FileResource(
    uri=HELP_RESOURCE_URI,
    name="nutrition-help",
    title="Guía de Nutrition MCP",
    path=Path(__file__).with_name("nutrition_help") / "guide.html",
    mime_type="text/html;profile=mcp-app",
    meta={"ui": {"prefersBorder": True}},
))


@mcp.tool(
    title="Guía de Nutrition MCP",
    annotations=catalog_annotations,
    meta={"ui": {"resourceUri": HELP_RESOURCE_URI}},
)
async def get_nutrition_help() -> HelpGuide:
    """Muestra todas las capacidades y ejemplos para usar Nutrition MCP en el chat."""
    return build_help_guide(await mcp.list_tools())


mcp.add_tool(search_portion_bank, annotations=catalog_annotations)
mcp.add_tool(get_portion_exchange_graph, annotations=catalog_annotations)
mcp.add_tool(get_meal_plan_targets, annotations=catalog_annotations)
mcp.add_tool(
    read_meal_plan_pdf,
    annotations=catalog_annotations,
    meta={"openai/fileParams": ["pdf"]},
)
mcp.add_tool(
    import_meal_plan_pdf,
    annotations=ToolAnnotations(
        readOnlyHint=False, destructiveHint=False, idempotentHint=True, openWorldHint=False
    ),
    meta={"openai/fileParams": ["pdf"]},
)
mcp.add_tool(search_products, annotations=catalog_annotations)
mcp.add_tool(get_product_nutrition, annotations=catalog_annotations)
mcp.add_tool(
    scan_product_label,
    annotations=catalog_annotations,
    meta={"openai/fileParams": ["photo"]},
)
mcp.add_tool(
    register_scanned_product_label,
    annotations=ToolAnnotations(
        readOnlyHint=False, destructiveHint=False, idempotentHint=True, openWorldHint=False
    ),
    meta={"openai/fileParams": ["photo"]},
)

# Cambia la versión del URI al modificar la tarjeta: el cliente puede usarlo como clave de caché.
REVIEW_CARD_URI = "ui://nutrition-mcp/label-review-v1.html"
mcp.add_resource(FileResource(
    uri=REVIEW_CARD_URI,
    name="label-review",
    title="Revisión de etiqueta",
    path=Path(__file__).with_name("product_bank") / "review_card.html",
    mime_type="text/html;profile=mcp-app",
    meta={"ui": {
        "prefersBorder": True,
        "csp": {"connectDomains": [], "resourceDomains": ["https://*.oaiusercontent.com"]},
    }},
))
mcp.add_tool(
    prepare_product_label,
    annotations=ToolAnnotations(
        readOnlyHint=False, destructiveHint=False, idempotentHint=False, openWorldHint=False
    ),
    meta={
        "openai/fileParams": ["photo"],
        "ui": {"resourceUri": REVIEW_CARD_URI, "visibility": ["model"]},
    },
)
mcp.add_tool(
    review_product_label,
    annotations=ToolAnnotations(
        readOnlyHint=False, destructiveHint=False, idempotentHint=True, openWorldHint=False
    ),
    meta={"ui": {"visibility": ["app"]}},
)


mcp.add_tool(preview_recipe, annotations=catalog_annotations)
mcp.add_tool(search_recipes, annotations=catalog_annotations)
mcp.add_tool(get_recipe, annotations=catalog_annotations)
mcp.add_tool(
    save_recipe,
    annotations=ToolAnnotations(
        readOnlyHint=False, destructiveHint=False, idempotentHint=True, openWorldHint=False
    ),
)


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    initialize_catalog()
    initialize_product_bank()
    initialize_meal_plans()
    initialize_recipe_bank()
    async with mcp.session_manager.run():
        yield


app = FastAPI(title="Nutrition MCP", lifespan=lifespan)


@app.get("/health")
async def health() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/fruits")
async def get_fruits() -> FruitResult:
    return last_result


# El subservidor MCP ya define /mcp. Las rutas REST se registran primero.
app.mount("/", mcp.streamable_http_app())

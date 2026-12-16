from typing import NamedTuple, TypedDict

from mcp.types import Tool


class ToolExample(NamedTuple):
    name: str
    title: str
    example: str
    confirmation: str | None = None


GROUPS = (
    ("portions", "Porciones", (
        ToolExample("search_portion_bank", "Buscar porciones",
                    "¿Cuánto pesa una porción de pechuga de pollo cruda y cocida?"),
        ToolExample("get_portion_exchange_graph", "Consultar intercambios",
                    "¿Qué intercambios permite la guía para una porción de carbohidrato?"),
    )),
    ("products", "Productos y etiquetas", (
        ToolExample("search_products", "Buscar productos guardados",
                    "Busca los yogures que tengo registrados."),
        ToolExample("get_product_nutrition", "Calcular nutrientes por cantidad",
                    "Según la etiqueta de mi yogur, ¿cuántas kcal hay en 85 g?"),
        ToolExample("scan_product_label", "Escanear una etiqueta",
                    "Escanea esta foto de la etiqueta y muéstrame qué se lee."),
        ToolExample("register_scanned_product_label", "Guardar una etiqueta escaneada",
                    "Sí, registra esta lectura como [nombre del producto].",
                    "Confirma la lectura después de revisarla e indica el nombre del producto."),
        ToolExample("import_product_label", "Guardar una etiqueta transcrita",
                    "Registra la etiqueta corregida que acabo de revisar para [nombre del producto].",
                    "Pide el registro explícitamente e identifica el producto con su foto adjunta."),
    )),
    ("plans", "Planes PDF", (
        ToolExample("read_meal_plan_pdf", "Revisar un plan PDF",
                    "Revisa este PDF y muéstrame horarios, porciones, kcal y dudas."),
        ToolExample("import_meal_plan_pdf", "Guardar un plan revisado",
                    "Sí, guarda la vista previa de este plan.",
                    "Confirma la vista previa del mismo PDF en un segundo mensaje."),
        ToolExample("get_meal_plan_targets", "Consultar un plan guardado",
                    "Muéstrame las porciones y el origen de las kcal del almuerzo del Plan 14."),
    )),
    ("recipes", "Recetas", (
        ToolExample("preview_recipe", "Armar un borrador de receta",
                    "Arma un tazón de banano con el yogur de mi banco para dos personas."),
        ToolExample("save_recipe", "Guardar un borrador de receta",
                    "Guarda este tazón en mi banco de recetas.",
                    "Pide guardar el borrador que acabas de revisar."),
        ToolExample("search_recipes", "Buscar recetas guardadas",
                    "Busca mi receta de tazón de banano."),
        ToolExample("get_recipe", "Consultar o escalar una receta",
                    "Muéstrame mi tazón guardado para cuatro personas."),
    )),
    ("support", "Ayuda y diagnóstico", (
        ToolExample("get_nutrition_help", "Abrir la guía de Nutrition MCP",
                    "¿Qué puede hacer Nutrition MCP? Muéstrame la guía."),
        ToolExample("receive_fruits", "Probar la conexión",
                    "Prueba la conexión con las frutas kiwi y mango."),
    )),
)


class HelpArgument(TypedDict):
    name: str
    required: bool
    attachment: bool


class HelpTool(TypedDict):
    name: str
    title: str
    description: str
    example: str
    confirmation: str | None
    read_only: bool
    arguments: list[HelpArgument]


class HelpGroup(TypedDict):
    id: str
    title: str
    tools: list[HelpTool]


class HelpGuide(TypedDict):
    title: str
    tool_count: int
    groups: list[HelpGroup]


def _describe_tool(tool: Tool, example: ToolExample) -> HelpTool:
    schema = tool.inputSchema
    required = schema.get("required", [])
    attachments = (tool.meta or {}).get("openai/fileParams", [])
    description = (tool.description or "").split("\n\n", 1)[0]
    return {
        "name": tool.name,
        "title": example.title,
        "description": " ".join(description.split()),
        "example": example.example,
        "confirmation": example.confirmation,
        "read_only": tool.annotations is not None and tool.annotations.readOnlyHint is True,
        "arguments": [
            {"name": name, "required": name in required, "attachment": name in attachments}
            for name in schema.get("properties", {})
        ],
    }


def _is_model_visible(tool: Tool) -> bool:
    return "model" in (tool.meta or {}).get("ui", {}).get("visibility", ["model"])


def build_help_guide(tools: list[Tool]) -> HelpGuide:
    tools = [tool for tool in tools if _is_model_visible(tool)]
    by_name = {tool.name: tool for tool in tools}
    groups: list[HelpGroup] = []
    for group_id, title, examples in GROUPS:
        entries = [
            _describe_tool(by_name.pop(example.name), example)
            for example in examples
            if example.name in by_name
        ]
        if entries:
            groups.append({"id": group_id, "title": title, "tools": entries})
    if by_name:
        groups.append({
            "id": "other",
            "title": "Otras herramientas",
            "tools": [
                _describe_tool(tool, ToolExample(tool.name, tool.title or tool.name, ""))
                for tool in sorted(by_name.values(), key=lambda tool: tool.name)
            ],
        })
    return {"title": "Guía de Nutrition MCP", "tool_count": len(tools), "groups": groups}

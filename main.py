from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import TypedDict

from fastapi import FastAPI
from mcp.server.fastmcp import FastMCP
from mcp.types import ToolAnnotations


class FruitResult(TypedDict):
    success: bool
    fruits: list[str]
    count: int


mcp = FastMCP(
    "Nutrition MCP",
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


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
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

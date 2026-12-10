import importlib
import os
import shutil
import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import httpx
from fastapi.testclient import TestClient

import main
from meal_plans.pdf_import import _extract_pages


FIXTURE = Path(__file__).parent / "fixtures" / "plan_ficticio.pdf"
ATTACHMENT = {
    "download_url": "https://files.oaiusercontent.com/fake/plan_ficticio.pdf",
    "file_id": "file-demo-plan",
    "file_name": FIXTURE.name,
    "mime_type": "application/pdf",
}


@unittest.skipUnless(shutil.which("pdftotext"), "Poppler es necesario para probar la extracción PDF")
class MealPlanPDFTest(unittest.TestCase):
    def setUp(self):
        database = Path(self.enterContext(tempfile.TemporaryDirectory())) / "plans.sqlite3"
        self.enterContext(patch.dict(os.environ, {"PORTION_BANK_DB_PATH": str(database)}))
        self.db = self.enterContext(sqlite3.connect(database))
        self.original_pdf = FIXTURE.read_bytes()
        self.download_bytes = self.original_pdf

        def download(request: httpx.Request) -> httpx.Response:
            self.assertEqual(request.method, "GET")
            self.assertEqual(str(request.url), ATTACHMENT["download_url"])
            return httpx.Response(200, content=self.download_bytes)

        async_client = httpx.AsyncClient
        self.enterContext(patch(
            "meal_plans.pdf_import.httpx.AsyncClient",
            side_effect=lambda **kwargs: async_client(transport=httpx.MockTransport(download), **kwargs),
        ))
        self.client = self.enterContext(TestClient(importlib.reload(main).app, base_url="http://127.0.0.1:8000"))
        self.headers = {"Accept": "application/json, text/event-stream"}
        initialized = self.rpc("initialize", {
            "protocolVersion": "2025-06-18",
            "capabilities": {},
            "clientInfo": {"name": "meal-plan-test", "version": "1"},
        })
        self.headers["MCP-Protocol-Version"] = initialized["protocolVersion"]

    def rpc(self, method, params):
        response = self.client.post(
            "/mcp",
            json={"jsonrpc": "2.0", "method": method, "id": 1, "params": params},
            headers=self.headers,
        )
        self.assertEqual(response.status_code, 200, response.text)
        data = response.json()
        self.assertIn("result", data)
        return data["result"]

    def tool(self, name, arguments=None, *, error=None):
        result = self.rpc("tools/call", {"name": name, "arguments": arguments or {}})
        if error is not None:
            self.assertTrue(result["isError"], result)
            self.assertIn(error, result["content"][0]["text"])
            return None
        self.assertFalse(result.get("isError", False), result)
        return result["structuredContent"]

    def counts(self):
        return (
            self.db.execute("SELECT count(*) FROM meal_plan_document").fetchone()[0],
            self.db.execute("SELECT count(*) FROM meal_plan_version").fetchone()[0],
        )

    def test_extract_review_confirm_and_reuse_same_pdf(self):
        tools = {tool["name"]: tool for tool in self.rpc("tools/list", {})["tools"]}
        self.assertTrue(tools["read_meal_plan_pdf"]["annotations"]["readOnlyHint"])
        self.assertFalse(tools["import_meal_plan_pdf"]["annotations"]["readOnlyHint"])
        self.assertEqual(tools["read_meal_plan_pdf"]["_meta"]["openai/fileParams"], ["pdf"])

        preview = self.tool("read_meal_plan_pdf", {"pdf": ATTACHMENT})
        self.assertEqual(preview, self.tool("read_meal_plan_pdf", {"pdf": ATTACHMENT}))
        self.assertEqual(preview["status"], "awaiting_confirmation")
        self.assertEqual(preview["extraction_mode"], "deterministic")
        self.assertEqual(preview["plan_number"], 42)
        self.assertEqual(len(preview["pages"]), 2)
        self.assertIn("¿Confirmas", preview["confirmation_prompt"])
        self.assertEqual(self.counts(), (0, 0))

        extracted = preview["preview"]
        breakfast, lunch, dinner = extracted["meals"]
        self.assertEqual(extracted["objective"], "Practicar la revisión de porciones")
        self.assertEqual(extracted["daily_energy_targets"][0], {
            "scenario": "Entreno", "intake_kcal": 1900, "expenditure_kcal": 2300, "source_page": 1,
        })
        self.assertEqual([p["quantity"] for p in breakfast["portions"]], [1.5, 1, 0.5])
        self.assertEqual((lunch["time"], lunch["end_time"]), ("12:00", "13:00"))
        self.assertEqual(lunch["declared_kcal"], 340)
        self.assertIsNone(lunch["portions"][2]["quantity"])
        self.assertEqual(lunch["menu_options"][0]["menu_text"], "Pollo con arroz y ensalada.")
        self.assertIsNone(dinner["declared_kcal"])
        self.assertEqual(dinner["portions"][0]["source_page"], 2)
        self.assertEqual(extracted["issues"], [{
            "field": "porciones", "status": "ambiguo", "detail": "Lácteo: ?", "source_page": 2,
            "meal_position": 3, "affects_calculation": True,
        }])

        request = {
            "pdf": ATTACHMENT,
            "plan_number": preview["plan_number"],
            "source_sha256": preview["source_sha256"],
            "confirmation_token": preview["confirmation_token"],
            "user_requested_import": True,
        }
        self.tool("import_meal_plan_pdf", dict(request, user_requested_import=False), error="Confirma explícitamente")
        self.tool("import_meal_plan_pdf", dict(request, confirmation_token="0" * 64), error="vista previa cambió")
        self.tool("import_meal_plan_pdf", dict(request, plan_number=1), error="número indicado no coincide")
        self.tool("import_meal_plan_pdf", dict(request, pdf=dict(ATTACHMENT, file_id="another")), error="vista previa cambió")
        self.download_bytes += b"\n"
        self.tool("import_meal_plan_pdf", request, error="PDF adjunto cambió")
        self.download_bytes = self.original_pdf
        self.assertEqual(self.counts(), (0, 0))

        saved = self.tool("import_meal_plan_pdf", request)
        self.assertEqual(self.counts(), (1, 1))
        (stored_bytes,) = self.db.execute("SELECT pdf FROM meal_plan_document").fetchone()
        self.assertEqual(stored_bytes, self.original_pdf)
        self.assertEqual(saved["plan"]["revision"], 1)
        self.assertEqual((saved["plan"]["objective_kcal_min"], saved["plan"]["objective_kcal_max"]), (1700, 1900))
        self.assertEqual(saved["meals"][1]["kcal_source"], "declarada")
        self.assertEqual(saved["meals"][1]["calculated_kcal"], 250)
        self.assertTrue(saved["meals"][2]["calculation_incomplete"])
        self.assertEqual(self.tool("import_meal_plan_pdf", request), saved)
        self.assertEqual(self.tool("get_meal_plan_targets", {"plan_number": 42}), saved)
        self.assertEqual(self.counts(), (1, 1))

    def test_missing_header_on_continued_table_requires_manual_review(self):
        pages = _extract_pages(self.original_pdf)
        pages[1] = "\n".join(line for line in pages[1].splitlines() if "Tiempo de comida" not in line)
        with patch("meal_plans.pdf_import._extract_pages", return_value=pages):
            preview = self.tool("read_meal_plan_pdf", {"pdf": ATTACHMENT})

        self.assertEqual(preview["status"], "needs_transcription")
        self.assertIn("sin encabezado en la página 2", preview["reason"])
        self.assertNotIn("confirmation_token", preview)
        self.assertEqual(self.counts(), (0, 0))

    def test_manual_preview_is_bound_to_the_reviewed_transcription(self):
        transcription = {
            "meals": [{
                "meal_type_id": "Almuerzo",
                "portions": [{"group_id": "carbohidrato", "quantity": 1, "source_page": 1}],
            }],
        }
        preview = self.tool("read_meal_plan_pdf", {
            "pdf": ATTACHMENT, "plan_number": 42, "transcription": transcription,
        })
        self.assertEqual(preview["extraction_mode"], "manual")
        self.assertEqual(self.counts(), (0, 0))

        request = {
            "pdf": ATTACHMENT,
            "plan_number": 42,
            "source_sha256": preview["source_sha256"],
            "confirmation_token": preview["confirmation_token"],
            "user_requested_import": True,
        }
        changed = {
            "meals": [{
                "meal_type_id": "Almuerzo",
                "portions": [{"group_id": "carbohidrato", "quantity": 2, "source_page": 1}],
            }],
        }
        self.tool("import_meal_plan_pdf", dict(request, transcription=changed), error="vista previa cambió")
        self.assertEqual(self.counts(), (0, 0))
        saved = self.tool("import_meal_plan_pdf", dict(request, transcription=transcription))
        self.assertEqual(saved["meals"][0]["portions"][0]["quantity"], 1)
        self.assertEqual(self.counts(), (1, 1))

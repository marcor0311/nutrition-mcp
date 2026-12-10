import asyncio
import os
import sqlite3
import unittest
from contextlib import closing
from pathlib import Path
from runpy import run_module
from tempfile import TemporaryDirectory
from unittest.mock import AsyncMock, patch

import httpx
from fastapi.testclient import TestClient

from portion_bank.catalog import initialize_catalog
from product_bank.catalog import get_product_nutrition, initialize_product_bank
from product_bank.label_image import download_label_image, read_label_text
from product_bank.label_scan import parse_label_text


FOTO = {
    "download_url": "https://files.oaiusercontent.com/etiqueta.png",
    "file_id": "test-photo",
    "mime_type": "image/png",
}
LABEL_TEXT = """Nutrition Facts/Información nutricional
About 5 servings per container
Serving size/Tamaño de ración
1 cup (30 g)
Amount per serving/Cantidad por ración
Calories/Energía
503 kJ (120 kcal)
Total Fat/Grasa Total 3 g 4%
Total Carbohydrate/Carbohidratos Totales 18 g 7%
Includes <1 g Added Sugars 1%
Protein/Proteína 4 g
Sodium/Sodio 10 mg 0%
Calcium/Calcio 40 mg 3%
Ingredients: oats, oil, salt.
"""


class ScanParserTests(unittest.TestCase):
    def test_bilingual_serving_and_units(self):
        scan = parse_label_text(LABEL_TEXT)
        self.assertTrue(scan.can_register)
        self.assertEqual((scan.serving_amount, scan.serving_unit), (30, "g"))
        self.assertTrue(scan.servings_per_package_approximate)
        self.assertEqual(scan.servings_per_package, 5)
        self.assertEqual(scan.panel.basis, "per_serving")
        readings = {(row.code, row.unit): row for row in scan.panel.nutrients}
        self.assertEqual(readings["energy", "kJ"].amount, 503)
        self.assertEqual(readings["energy", "kcal"].amount, 120)
        self.assertEqual(readings["added_sugars", "g"].qualifier, "<")
        self.assertEqual(readings["other", "mg"].other_name, "Calcio")

    def test_hundred_milliliter_panel_and_ambiguous_columns(self):
        text = "Por 100 mL\nEnergía 20 kcal\nCarbohidratos 3 g\nProteína 1 g"
        scan = parse_label_text(text)
        self.assertTrue(scan.can_register)
        self.assertEqual(scan.panel.basis, "per_100_ml")
        self.assertFalse(parse_label_text(text + "\nCantidad por porción").can_register)
        self.assertFalse(parse_label_text(text.replace("3 g", "3 g 6 g")).can_register)
        self.assertFalse(parse_label_text(text.replace("Energía 20 kcal", "Energía no legible")).can_register)

    def test_image_download_rejects_untrusted_redirect(self):
        requested = []

        def redirect(req):
            requested.append(req.url.host)
            return httpx.Response(302, headers={"Location": "https://127.0.0.1/private"})

        client = httpx.AsyncClient(transport=httpx.MockTransport(redirect))
        with patch("product_bank.label_image.httpx.AsyncClient", return_value=client):
            with self.assertRaisesRegex(ValueError, "Adjunta la foto"):
                asyncio.run(download_label_image(FOTO))
        self.assertEqual(requested, ["files.oaiusercontent.com"])

    def test_unrecognized_bytes_are_rejected_before_starting_ocr(self):
        with self.assertRaisesRegex(ValueError, "No se pudo abrir"):
            read_label_text(b"<html>unrelated</html>")


class ScanMCPTests(unittest.TestCase):
    def test_legacy_sqlite_label_survives_source_hash_migration(self):
        schema = Path(__file__).resolve().parents[1] / "product_bank" / "schema.sql"
        with TemporaryDirectory() as tmp, patch.dict(os.environ, PORTION_BANK_DB_PATH=str(Path(tmp) / "old.sqlite3")):
            db_path = initialize_catalog()
            with closing(sqlite3.connect(db_path)) as db, db:
                db.executescript(schema.read_text().replace("    source_sha256 TEXT,\n", ""))
                db.execute("INSERT INTO product (id, identity_key, name) VALUES (1, 'old', 'Etiqueta anterior')")
                db.execute(
                    """
                    INSERT INTO product_label (id, product_id, file_id, servings_per_package_approximate, unreadable_fields)
                    VALUES (1, 1, 'legacy-file', 0, '[]')
                    """
                )
            initialize_product_bank()
            initialize_product_bank()
            result = get_product_nutrition(1)
            self.assertEqual(result["label"]["name"], "Etiqueta anterior")
            self.assertEqual(result["label"]["file_id"], "legacy-file")
            self.assertIsNone(result["label"]["source_sha256"])

    def test_preview_and_confirmation_over_streamable_http(self):
        app = run_module("main", run_name="product_scan_test_app")["app"]
        with TemporaryDirectory() as tmp:
            db_path = str(Path(tmp) / "portions.sqlite3")
            with (
                patch.dict(os.environ, PORTION_BANK_DB_PATH=db_path),
                patch("product_bank.scan_tools.download_label_image", new_callable=AsyncMock) as download,
                patch("product_bank.scan_tools.read_label_text", return_value=LABEL_TEXT),
                TestClient(app, base_url="http://127.0.0.1:8000") as client,
            ):
                download.return_value = b"deterministic test image"
                with closing(sqlite3.connect(db_path)) as db:
                    self.assert_workflow(client, db, download)

    def assert_workflow(self, client, db, download):
        headers = {"Accept": "application/json, text/event-stream"}

        def rpc(method, params=None):
            body = {"jsonrpc": "2.0", "id": 1, "method": method}
            if params is not None:
                body["params"] = params
            return client.post("/mcp", json=body, headers=headers).raise_for_status().json()["result"]

        def call(name, **arguments):
            return rpc("tools/call", {"name": name, "arguments": arguments})

        settings = rpc("initialize", {
            "protocolVersion": "2025-11-25", "clientInfo": {"name": "scan-test", "version": "1"},
            "capabilities": {},
        })
        headers["MCP-Protocol-Version"] = settings["protocolVersion"]
        tools = {tool["name"]: tool for tool in rpc("tools/list")["tools"]}
        self.assertEqual(tools["scan_product_label"]["_meta"]["openai/fileParams"], ["photo"])
        self.assertTrue(tools["scan_product_label"]["annotations"]["readOnlyHint"])
        self.assertFalse(tools["register_scanned_product_label"]["annotations"]["readOnlyHint"])

        def count():
            return db.execute("SELECT count(*) FROM product_label").fetchone()[0]

        scan = call("scan_product_label", photo=FOTO)["structuredContent"]
        self.assertTrue(scan["scan"]["can_register"])
        self.assertEqual(count(), 0)
        registration = {
            "photo": FOTO,
            "product": {"name": "Cereal de prueba", "portion_group_id": "carbohidrato"},
            "scan_fingerprint": scan["scan_fingerprint"],
            "user_confirmed_registration": True,
        }
        self.assertTrue(call("register_scanned_product_label",
                             **(registration | {"user_confirmed_registration": False}))["isError"])
        self.assertEqual(download.await_count, 1)
        self.assertEqual(count(), 0)

        download.return_value = b"replacement image bytes"
        self.assertTrue(call("register_scanned_product_label", **registration)["isError"])
        self.assertEqual(count(), 0)

        download.return_value = b"deterministic test image"
        saved = call("register_scanned_product_label", **registration)["structuredContent"]
        self.assertTrue(saved["created"])
        self.assertEqual(saved["label"]["source_sha256"], scan["source_sha256"])
        self.assertEqual(count(), 1)
        same_photo = registration | {"photo": FOTO | {"file_id": "new-upload"}}
        self.assertFalse(call("register_scanned_product_label", **same_photo)["structuredContent"]["created"])
        other_product = same_photo | {"product": {"name": "Otro producto"}}
        self.assertTrue(call("register_scanned_product_label", **other_product)["isError"])
        self.assertEqual(count(), 1)

        product_id = saved["label"]["product_id"]
        result = call("get_product_nutrition", product_id=product_id, amount=15, unit="g")
        self.assertEqual(result["structuredContent"]["calculated"]["energy_kcal"], 60)
        legacy = call(
            "import_product_label",
            photo=FOTO | {"file_id": "previous-flow"},
            user_requested_registration=True,
            label={
                "name": "Etiqueta transcrita",
                "panels": [{"basis": "per_100_g", "nutrients": [{"code": "energy", "amount": 50, "unit": "kcal"}]}],
            },
        )["structuredContent"]
        self.assertTrue(legacy["created"])
        self.assertIsNone(legacy["label"]["source_sha256"])
        self.assertEqual(count(), 2)


if __name__ == "__main__":
    unittest.main()

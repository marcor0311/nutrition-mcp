import os
from contextlib import closing
from copy import deepcopy
from pathlib import Path
from runpy import run_module
from tempfile import TemporaryDirectory
from unittest import TestCase, main as unittest_main
from unittest.mock import patch

from fastapi.testclient import TestClient

from portion_bank.catalog import initialize_catalog
from product_bank.catalog import initialize_product_bank
from recipe_bank import catalog


class RecipeBankMCPTests(TestCase):
    def setUp(self):
        directory = self.enterContext(TemporaryDirectory())
        self.enterContext(
            patch.dict(os.environ, {"PORTION_BANK_DB_PATH": str(Path(directory) / "existing.sqlite3")})
        )
        initialize_catalog()
        initialize_product_bank()
        app = run_module("main", run_name="recipe_bank_test_app")["app"]
        self.client = self.enterContext(TestClient(app, base_url="http://127.0.0.1:8000"))
        self.request_id = 0
        self.headers = {"Accept": "application/json, text/event-stream"}
        session = self.rpc("initialize", {
            "protocolVersion": "2025-03-26",
            "capabilities": {},
            "clientInfo": {"name": "recipe-bank-tests", "version": "1"},
        })
        self.headers["MCP-Protocol-Version"] = session["protocolVersion"]

    def rpc(self, method, params=None):
        self.request_id += 1
        request = {"jsonrpc": "2.0", "id": self.request_id, "method": method}
        if params is not None:
            request["params"] = params
        response = self.client.post("/mcp", json=request, headers=self.headers)
        self.assertEqual(response.status_code, 200, response.text)
        return response.json()["result"]

    def tool(self, name, arguments=None, *, expect_error=False):
        result = self.rpc("tools/call", {"name": name, "arguments": arguments or {}})
        if expect_error:
            self.assertTrue(result.get("isError"), result)
            return result["content"][0]["text"]
        self.assertFalse(result.get("isError"), result)
        return result["structuredContent"]

    def register_yogurt(self, *, file_id="yogurt-v1", kcal=120):
        draft = self.rpc("tools/call", {"name": "prepare_product_label", "arguments": {
            "photo": {"download_url": "https://example.com/label.jpg", "file_id": file_id},
            "label": {
                "name": "Yogur griego de prueba",
                "barcode": "123456789012",
                "serving_amount": 170,
                "serving_unit": "g",
                "panels": [{
                    "basis": "per_serving",
                    "nutrients": [
                        {"code": "energy", "amount": kcal, "unit": "kcal"},
                        {"code": "protein", "amount": 14, "unit": "g"},
                        {"code": "carbohydrates", "amount": 16, "unit": "g"},
                        {"code": "total_fat", "amount": 1, "unit": "g", "qualifier": "<"},
                    ],
                }],
            },
        }})
        return self.tool("review_product_label", {
            "draft_id": draft["_meta"]["draft_id"],
            "action": "approve",
            "label": draft["structuredContent"]["label"],
        })["label"]

    def draft_bowl(self):
        product = self.register_yogurt()
        banana = self.tool("search_portion_bank", {"query": "banano"})["items"][0]
        return {
            "name": "Tazón de banano y yogur",
            "servings": 2,
            "ingredients": [
                {"source": "portion", "portion_id": banana["id"], "amount": 130, "unit": "g"},
                {"source": "product", "product_id": product["product_id"], "amount": 170, "unit": "g"},
            ],
            "instructions": ["Corta el banano.", "Reparte el yogur y el banano entre los tazones."],
        }

    def test_preview_save_search_and_scale(self):
        tools = {tool["name"]: tool for tool in self.rpc("tools/list")["tools"]}
        self.assertTrue(tools["preview_recipe"]["annotations"]["readOnlyHint"])
        self.assertFalse(tools["save_recipe"]["annotations"]["readOnlyHint"])
        recipe = self.draft_bowl()
        first = self.tool("preview_recipe", {"recipe": recipe})
        self.assertEqual(first, self.tool("preview_recipe", {"recipe": recipe}))
        view = first["recipe"]
        self.assertEqual(view["nutrition"]["energy_kcal"], {
            "total": 240.0,
            "per_serving": 120.0,
            "unit": "kcal",
            "partial": False,
            "approximate": True,
        })
        self.assertTrue(view["nutrition"]["protein_g"]["partial"])
        self.assertEqual(view["nutrition"]["protein_g"]["total"], 14.0)
        self.assertIsNone(view["nutrition"]["fat_g"]["total"])
        self.assertEqual(view["ingredients"][1]["nutrients"]["fat_g"]["qualifier"], "<")
        self.assertEqual([item["source"] for item in view["ingredients"]], ["portion", "product"])
        self.assertEqual(view["ingredients"][0]["reference"]["page"], 3)
        self.assertIn("panel_id", view["ingredients"][1]["reference"])

        confirmed = {
            "recipe": recipe,
            "preview_sha256": first["preview_sha256"],
            "user_requested_save": True,
        }
        self.tool("save_recipe", confirmed | {"user_requested_save": False}, expect_error=True)
        self.assertEqual(self.tool("search_recipes")["items"], [])
        saved = self.tool("save_recipe", confirmed)
        self.assertTrue(saved["created"])
        recipe_id = saved["recipe_id"]
        retry = self.tool("save_recipe", confirmed)
        self.assertEqual(retry["recipe_id"], recipe_id)
        self.assertFalse(retry["created"])
        self.assertEqual(self.tool("search_recipes", {"query": "tazon"})["items"][0]["recipe_id"], recipe_id)

        self.register_yogurt(file_id="yogurt-v2", kcal=180)
        retry_after_revision = self.tool("save_recipe", confirmed)
        self.assertEqual(retry_after_revision["recipe_id"], recipe_id)
        self.assertFalse(retry_after_revision["created"])
        scaled = self.tool("get_recipe", {"recipe_id": recipe_id, "servings": 4})["recipe"]
        self.assertEqual((scaled["original_servings"], scaled["servings"]), (2, 4))
        self.assertEqual([item["amount"] for item in scaled["ingredients"]], [260.0, 340.0])
        self.assertEqual(scaled["nutrition"]["energy_kcal"]["total"], 480.0)
        self.assertEqual(scaled["nutrition"]["energy_kcal"]["per_serving"], 120.0)
        self.assertEqual(scaled["ingredients"][1]["reference"], view["ingredients"][1]["reference"])

    def test_existing_sources_require_new_preview_after_label_change(self):
        recipe = self.draft_bowl()
        first = self.tool("preview_recipe", {"recipe": recipe})
        self.register_yogurt(file_id="yogurt-v2", kcal=180)
        failure = self.tool("save_recipe", {
            "recipe": recipe,
            "preview_sha256": first["preview_sha256"],
            "user_requested_save": True,
        }, expect_error=True)
        self.assertIn("nueva vista previa", failure)
        self.assertEqual(self.tool("search_recipes")["items"], [])
        updated = self.tool("preview_recipe", {"recipe": recipe})
        self.assertNotEqual(updated["preview_sha256"], first["preview_sha256"])
        self.assertEqual(updated["recipe"]["nutrition"]["energy_kcal"]["total"], 300.0)

    def test_preparation_and_review_are_checked(self):
        recipe = self.draft_bowl()
        chicken = self.tool("search_portion_bank", {"query": "pechuga de pollo"})["items"][0]
        recipe["ingredients"][0] = {
            "source": "portion",
            "portion_id": chicken["id"],
            "amount": 60,
            "unit": "g",
        }
        error = self.tool("preview_recipe", {"recipe": recipe}, expect_error=True)
        self.assertIn("cruda o cocida", error)

        recipe["ingredients"][0]["preparation"] = "cooked"
        preview = self.tool("preview_recipe", {"recipe": recipe})
        self.assertEqual(preview["recipe"]["nutrition"]["energy_kcal"]["total"], 210.0)

        changed = deepcopy(recipe)
        changed["name"] = "Tazón editado"
        error = self.tool("save_recipe", {
            "recipe": changed,
            "preview_sha256": preview["preview_sha256"],
            "user_requested_save": True,
        }, expect_error=True)
        self.assertIn("nueva vista previa", error)
        self.assertEqual(self.tool("search_recipes")["items"], [])

    def test_target_kcal_is_met_exactly(self):
        recipe = self.draft_bowl()
        recipe["servings"] = 1
        recipe["ingredients"][0] |= {"amount": 2, "unit": "portion"}
        recipe["ingredients"][1]["amount"] = 340
        preview = self.tool("preview_recipe", {"recipe": recipe, "target_kcal_per_serving": 355})
        energy = preview["recipe"]["nutrition"]["energy_kcal"]
        self.assertEqual(round(energy["per_serving"]), 355)
        amounts = [item["amount"] for item in preview["recipe"]["ingredients"]]
        self.assertEqual(amounts, [130, 333])
        self.assertEqual([item["unit"] for item in preview["recipe"]["ingredients"]], ["g", "g"])
        self.assertEqual(preview["recipe"]["ingredients"][1]["calculation"]["operation"],
                         "120 kcal ÷ 170 g × 333 g = 235.06 kcal")
        self.assertEqual(preview["recipe"]["energy_check"], {
            "operation": "120 + 235.06 = 355.06 kcal",
            "total_kcal": 355.0588,
            "servings": 1,
            "kcal_per_serving": 355,
            "not_counted": [],
        })
        saved = self.tool("save_recipe", {
            "recipe": preview["draft"],
            "preview_sha256": preview["preview_sha256"],
            "user_requested_save": True,
        })
        self.assertEqual(saved["recipe"]["nutrition"]["energy_kcal"], energy)

        for servings in (1, 2, 3, 7):
            for target in range(300, 420):
                draft = deepcopy(recipe)
                draft["servings"] = servings
                draft["ingredients"][0]["amount"] = 2 * servings
                draft["ingredients"][1]["amount"] = 340 * servings
                fitted = catalog.preview_recipe(catalog.RecipeDraft(**draft), target)
                self.assertEqual(round(fitted["recipe"]["nutrition"]["energy_kcal"]["per_serving"]), target)

        dense = recipe | {"ingredients": [
            {"source": "portion", "portion_id": 141, "amount": 2, "unit": "portion"},
        ]}
        fitted = self.tool("preview_recipe", {"recipe": dense, "target_kcal_per_serving": 355})
        self.assertEqual(round(fitted["recipe"]["nutrition"]["energy_kcal"]["per_serving"]), 355)

    def test_target_kcal_rejects_recipes_it_cannot_fit(self):
        recipe = self.draft_bowl()
        far = self.tool("preview_recipe", {"recipe": recipe, "target_kcal_per_serving": 900}, expect_error=True)
        self.assertIn("queda lejos de 900", far)
        recipe["ingredients"] = [{"source": "portion", "portion_id": 86, "amount": 1, "unit": "portion"}]
        unweighed = self.tool("preview_recipe", {"recipe": recipe, "target_kcal_per_serving": 25}, expect_error=True)
        self.assertIn("g o ml", unweighed)

    def test_solids_use_grams_and_liquids_use_ml(self):
        def item(portion_id, amount, unit="portion", **extra):
            return {"source": "portion", "portion_id": portion_id, "amount": amount, "unit": unit} | extra

        recipe = self.draft_bowl()
        serving = recipe["ingredients"][1] | {"amount": 2, "unit": "serving"}
        recipe["ingredients"] = [
            serving, item(46, 0.5), item(135, 1), item(135, 125, "g"), item(161, 2), item(14, 1), item(86, 1),
        ]
        preview = self.tool("preview_recipe", {"recipe": recipe})
        self.assertEqual([(i["amount"], i["unit"]) for i in preview["recipe"]["ingredients"]], [
            (340, "g"), (100, "g"), (250, "ml"), (125, "ml"), (10, "ml"), (350, "ml"), (1, "portion"),
        ])
        self.assertEqual([i["calculation"]["kcal"] for i in preview["recipe"]["ingredients"]],
                         [240, 30, 100, 50, 90, 80, 25])
        self.assertEqual(preview["recipe"]["energy_check"]["total_kcal"], 615)
        saved = self.tool("save_recipe", {
            "recipe": recipe, "preview_sha256": preview["preview_sha256"], "user_requested_save": True,
        })
        self.assertEqual(saved["recipe"], preview["recipe"])

    def test_every_guide_portion_can_be_traced(self):
        with closing(catalog.open_catalog_readonly()) as db:
            portions = db.execute("""
                SELECT p.id, coalesce(p.stated_kcal, g.kcal) AS kcal
                FROM portion p JOIN section s ON s.id = p.section_id LEFT JOIN portion_group g ON g.id = s.group_id
            """).fetchall()
        self.assertEqual(len(portions), 195)
        for portion in portions:
            view = catalog.preview_recipe(catalog.RecipeDraft(
                name="Prueba", servings=1, instructions=["Sirve."],
                ingredients=[{"source": "portion", "portion_id": portion["id"], "amount": 1, "unit": "portion"}],
            ))["recipe"]
            calculation = view["ingredients"][0]["calculation"]
            if portion["kcal"] is None:
                self.assertIsNone(calculation)
                self.assertEqual(len(view["energy_check"]["not_counted"]), 1)
            else:
                self.assertEqual(calculation["kcal"], portion["kcal"])


if __name__ == "__main__":
    unittest_main()

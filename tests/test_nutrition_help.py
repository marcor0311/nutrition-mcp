import os
from pathlib import Path
from runpy import run_module
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from fastapi.testclient import TestClient


class NutritionHelpTests(TestCase):
    def test_help_matches_the_server_and_links_to_an_mcp_app(self):
        app = run_module("main", run_name="nutrition_help_test_app")["app"]
        with TemporaryDirectory() as scratch, patch.dict(
            os.environ, {"PORTION_BANK_DB_PATH": str(Path(scratch) / "catalog.sqlite3")}
        ), TestClient(app, base_url="http://127.0.0.1:8000") as client:
            headers = {"Accept": "application/json, text/event-stream"}

            def rpc(method, params=None):
                message = {"jsonrpc": "2.0", "id": 1, "method": method}
                if params is not None:
                    message["params"] = params
                response = client.post("/mcp", headers=headers, json=message)
                self.assertEqual(response.status_code, 200, response.text)
                self.assertIn("result", response.json())
                return response.json()["result"]

            session = rpc("initialize", {
                "protocolVersion": "2025-11-25",
                "capabilities": {},
                "clientInfo": {"name": "nutrition-help-tests", "version": "1"},
            })
            headers["MCP-Protocol-Version"] = session["protocolVersion"]
            tools = {tool["name"]: tool for tool in rpc("tools/list")["tools"]}
            request = {"name": "get_nutrition_help", "arguments": {}}
            response = rpc("tools/call", request)
            self.assertFalse(response.get("isError", False))
            guide = response["structuredContent"]
            self.assertEqual(guide, rpc("tools/call", request)["structuredContent"])
            self.assertTrue(response["content"][0]["text"])

            listed = [tool for group in guide["groups"] for tool in group["tools"]]
            self.assertEqual(len(listed), guide["tool_count"])
            self.assertCountEqual([tool["name"] for tool in listed], [
                name for name, tool in tools.items()
                if "model" in tool.get("_meta", {}).get("ui", {}).get("visibility", ["model"])
            ])
            docs = (Path(__file__).resolve().parents[1] / "docs/mcp.md").read_text(encoding="utf-8")
            for entry in listed:
                with self.subTest(tool=entry["name"]):
                    tool = tools[entry["name"]]
                    schema = tool["inputSchema"]
                    required = schema.get("required", [])
                    attachments = tool.get("_meta", {}).get("openai/fileParams", [])
                    self.assertIn(f"`{entry['name']}`", docs)
                    self.assertTrue(entry["example"])
                    self.assertEqual(entry["read_only"], tool["annotations"]["readOnlyHint"])
                    self.assertEqual(entry["arguments"], [
                        {"name": name, "required": name in required, "attachment": name in attachments}
                        for name in schema["properties"]
                    ])

            help_tool = tools["get_nutrition_help"]
            self.assertTrue(help_tool["annotations"]["readOnlyHint"])
            uri = help_tool["_meta"]["ui"]["resourceUri"]
            resources = rpc("resources/list")["resources"]
            self.assertEqual([item["uri"] for item in resources], [uri])
            self.assertEqual(resources[0]["mimeType"], "text/html;profile=mcp-app")
            content, = rpc("resources/read", {"uri": uri})["contents"]
            self.assertEqual(content["mimeType"], "text/html;profile=mcp-app")
            self.assertEqual(content["uri"], uri)
            self.assertIn("ui/notifications/tool-result", content["text"])

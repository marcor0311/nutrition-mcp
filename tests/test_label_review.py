import os
import sqlite3
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from portion_bank.catalog import initialize_catalog
from product_bank.catalog import initialize_product_bank, search_products
from product_bank.label import ProductLabel
from product_bank.review import prepare_product_label, review_product_label


PHOTO = {"download_url": "https://files.oaiusercontent.com/label.jpg", "file_id": "label-1"}
LABEL = {
    "name": "Yogur de prueba",
    "panels": [{"basis": "per_100_g", "nutrients": [
        {"code": "energy", "amount": 120, "unit": "kcal"},
        {"code": "protein", "amount": 41, "unit": "g"},
    ]}],
}


class LabelReviewTests(TestCase):
    def setUp(self):
        scratch = self.enterContext(TemporaryDirectory())
        self.db_path = str(Path(scratch) / "catalog.sqlite3")
        self.enterContext(patch.dict(os.environ, PORTION_BANK_DB_PATH=self.db_path))
        initialize_catalog()
        initialize_product_bank()

    def prepare(self):
        result = prepare_product_label(PHOTO, ProductLabel.model_validate(LABEL))
        return result, result.meta["draft_id"]

    def test_draft_stays_out_of_the_bank_and_its_id_out_of_model_context(self):
        result, draft_id = self.prepare()
        self.assertEqual(result.structuredContent["status"], "pending")
        self.assertEqual(search_products()["items"], [])
        self.assertNotIn(draft_id, result.model_dump_json(exclude={"meta"}))

    def test_approval_saves_corrections_once(self):
        result, draft_id = self.prepare()
        label = result.structuredContent["label"]
        label["panels"][0]["nutrients"][1]["amount"] = 14
        saved = review_product_label(draft_id, "approve", label).structuredContent
        self.assertEqual(saved["status"], "approved")
        self.assertEqual(saved["label"]["panels"][0]["nutrients"][1]["amount"], 14)
        self.assertEqual(review_product_label(draft_id, "approve", label).structuredContent, saved)
        self.assertEqual(review_product_label(draft_id, "cancel").structuredContent, saved)
        self.assertEqual(len(search_products()["items"]), 1)
        repeated = prepare_product_label(PHOTO, ProductLabel.model_validate(LABEL))
        self.assertEqual(repeated.structuredContent, saved)

    def test_cancelled_draft_cannot_be_approved(self):
        result, draft_id = self.prepare()
        self.assertEqual(review_product_label(draft_id, "cancel").structuredContent["status"], "cancelled")
        with self.assertRaisesRegex(ValueError, "cancelado"):
            review_product_label(draft_id, "approve", result.structuredContent["label"])
        self.assertEqual(search_products()["items"], [])

    def test_invalid_correction_keeps_the_draft_pending(self):
        result, draft_id = self.prepare()
        with self.assertRaisesRegex(ValueError, "Revisa estos datos"):
            review_product_label(draft_id, "approve", result.structuredContent["label"] | {"name": ""})
        self.assertEqual(review_product_label(draft_id, "status").structuredContent["status"], "pending")
        with closing(sqlite3.connect(self.db_path)) as db:
            self.assertEqual(db.execute("SELECT count(*) FROM product_label").fetchone()[0], 0)

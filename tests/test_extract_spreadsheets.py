import io
import tempfile
import unittest
import zipfile
from html.parser import HTMLParser
from pathlib import Path
from unittest.mock import patch

import numpy as np
from openpyxl import Workbook

from ragdesk import ingest
from ragdesk.config import settings
from ragdesk.extract import extract
from ragdesk.index import Index


class SpreadsheetTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)

    def workbook(self):
        book = Workbook()
        book.active.title = "Empty"
        sheet = book.create_sheet("Inventory")
        sheet.append([None, None, None])
        sheet.append(["Item", "Count", "Available"])
        sheet.append(["Paper fox", 0, False])
        sheet.append([None, 12, None])
        second = book.create_sheet("Notes")
        second.append(["Topic", None])
        second.append(["Tea", "Jasmine"])
        out = io.BytesIO()
        book.save(out)
        book.close()
        return out.getvalue()

    def test_csv_quoted_values_bom_and_missing_columns(self):
        path = self.root / "table.CSV"
        path.write_text('\nItem,Count,\n"Tea, jasmine",0,available,extra\n,,\nPaper fox,,yes\n',
                        encoding="utf-8-sig")
        self.assertEqual(list(extract(path)), [(1, "Item: Tea, jasmine | Count: 0 | Column 3: available | Column 4: extra\nItem: Paper fox | Column 3: yes", "text")])

    def test_xlsx_empty_sheets_and_value_types(self):
        path = self.root / "table.XLSX"
        path.write_bytes(self.workbook())
        self.assertEqual(list(extract(path)), [
            (2, "Sheet: Inventory\nItem: Paper fox | Count: 0 | Available: False\nCount: 12", "text"),
            (3, "Sheet: Notes\nTopic: Tea | Column 2: Jasmine", "text"),
        ])

    def test_empty_csv(self):
        path = self.root / "empty.csv"
        path.write_text(",,\n\n")
        self.assertEqual(list(extract(path)), [])

    def test_upload_zip_and_index_search(self):
        archive = io.BytesIO()
        with zipfile.ZipFile(archive, "w") as zf:
            zf.writestr("folder/table.xlsx", self.workbook())
        index = Index(self.root / "index")
        job = {"added_chunks": 0, "errors": []}
        with patch.object(settings, "docs_dir", self.root / "documents"), \
             patch.object(ingest, "index", index), \
             patch.object(ingest, "embed", side_effect=lambda texts: np.ones((len(texts), 1), dtype=np.float32)):
            collection, paths = ingest.save_uploads([
                ("stock.csv", b"Product,Location\nTea,Blue shelf\n"),
                ("tables.zip", archive.getvalue()),
            ], "Test")
            self.assertEqual(len(paths), 2)
            for path in paths:
                ingest._index_file(path, collection, job)
        self.assertEqual(job["errors"], [])
        self.assertEqual(job["added_chunks"], 3)
        results = index.search(np.ones(1, dtype=np.float32), collection="Test")
        self.assertEqual({record["page"] for record, _ in results}, {1, 2, 3})
        self.assertTrue(any("Product: Tea | Location: Blue shelf" in record["text"] for record, _ in results))
        self.assertTrue(any("Sheet: Inventory" in record["text"] and "Count: 0" in record["text"] for record, _ in results))

    def test_file_picker(self):
        class Inputs(HTMLParser):
            def handle_starttag(self, tag, attrs):
                attrs = dict(attrs)
                if tag == "input" and attrs.get("id") == "fileInput":
                    self.accept = attrs["accept"].split(",")
        parser = Inputs()
        parser.feed((Path(__file__).resolve().parents[1] / "web/index.html").read_text())
        self.assertTrue({".csv", ".xlsx"}.issubset(parser.accept))

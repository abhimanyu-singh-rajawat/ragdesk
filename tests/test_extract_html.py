import io
import tempfile
import unittest
import zipfile
from html.parser import HTMLParser
from pathlib import Path
from unittest.mock import patch

import numpy as np

from ragdesk import ingest
from ragdesk.config import settings
from ragdesk.extract import extract
from ragdesk.index import Index


class HtmlExtractionTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)

    def file(self, name, content):
        path = self.root / name
        path.write_bytes(content)
        return path

    def test_visible_body_text_and_inline_words(self):
        path = self.file("saved.html", b"""<html><head><title>Metadata</title>
          <style>not indexed</style></head><body><h1>Saved page</h1>
          <div>co<strong>ffee</strong> &amp; tea<br>next line</div>
          <script>ignored script</script><template>ignored template</template>
          <p hidden>ignored hidden</p><p>Last paragraph.</p></body></html>""")
        self.assertEqual(list(extract(path)),
                         [(1, "Saved page coffee & tea next line Last paragraph.", "text")])

    def test_legacy_encoding_and_uppercase_extension(self):
        path = self.file("saved.HTM", '<meta charset="windows-1252"><p>caf\xe9</p>'.encode("cp1252"))
        self.assertEqual(list(extract(path)), [(1, "caf\xe9", "text")])

    def test_empty_and_non_html(self):
        path = self.file("empty.html", b"<head><title>Only metadata</title></head><body><script>no</script></body>")
        self.assertEqual(list(extract(path)), [])
        path = self.file("plain.txt", b"Literal <b>text</b>")
        self.assertEqual(list(extract(path)), [(1, "Literal <b>text</b>", "text")])

    def test_upload_zip_and_retrieval(self):
        blob = io.BytesIO()
        with zipfile.ZipFile(blob, "w") as archive:
            archive.writestr("notes/chapter.htm", "<p>A fictional fox reads in the library.</p>")
        index = Index(self.root / "index")
        job = {"added_chunks": 0, "errors": []}
        with patch.object(settings, "docs_dir", self.root / "docs"), \
             patch.object(ingest, "index", index), \
             patch.object(ingest, "embed", side_effect=lambda texts: np.ones((len(texts), 1), dtype=np.float32)):
            collection, paths = ingest.save_uploads([
                ("page.html", b"<p>A fictional owl keeps a notebook.</p><script>hidden</script>"),
                ("files.zip", blob.getvalue()),
            ], "Test")
            self.assertEqual(len(paths), 2)
            for path in paths:
                ingest._index_file(path, collection, job)
        self.assertEqual(job["errors"], [])
        self.assertEqual(job["added_chunks"], 2)
        results = index.search(np.ones(1, dtype=np.float32), collection="Test")
        self.assertEqual({record["text"] for record, _ in results}, {
            "A fictional owl keeps a notebook.", "A fictional fox reads in the library.",
        })

    def test_file_picker_accepts_both_extensions(self):
        class Inputs(HTMLParser):
            def handle_starttag(self, tag, attrs):
                attrs = dict(attrs)
                if tag == "input" and attrs.get("id") == "fileInput":
                    self.accept = attrs["accept"].split(",")
        parser = Inputs()
        parser.feed((Path(__file__).resolve().parents[1] / "web/index.html").read_text())
        self.assertTrue({".html", ".htm"}.issubset(parser.accept))

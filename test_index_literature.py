import json
import os
import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path

from tools.private_storage import private
from tools.index_literature import URL, build, rights_signal
from tools.review_sources import digest


class ParagraphTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.d = Path(tmp.name).resolve()
        xml = b"""<article><front><article-meta>
        <article-id pub-id-type="doi">10.1234/example</article-id>
        <article-id pub-id-type="pmid">1</article-id></article-meta></front>
        <body><sec><p id="a">Time <italic>series</italic> and carryover.</p>
        <fig><caption><p>Hidden</p></caption></fig>
        <p>Test <table-wrap><p>Omitted</p></table-wrap> autocorrelation.</p>
        </sec></body><back><p>References</p></back></article>"""
        self.xml = self.d / "PMC1.xml"
        self.xml.write_bytes(xml)
        proof = {"sha256": digest(xml), "license_links": []}
        (self.d / "PMC1.json").write_text(json.dumps(proof))
        one = {"source": "MED", "id": "1", "pmcid": "PMC1", "doi": "10.1234/example"}
        self.meta = {
            "source": "MED",
            "id": "2",
            "pmcid": "PMC2",
            "doi": "10.1234/example2",
            "isOpenAccess": "Y",
        }
        self.rights = self.d / "ncbi-rights-PMC2.json"
        self.receipt = {
            "approved": False,
            "url": URL + "2",
            "doi": self.meta["doi"],
            "rights": ["https://creativecommons.org/publicdomain/zero/1.0/"],
        }
        self.rights.write_text(json.dumps(self.receipt))
        report = {
            "approved_for_ingestion": False,
            "approved_for_distribution": False,
            "records": {
                "1": {"metadata": one, "status": "xml_review", "proof": proof},
                "2": {"status": "metadata_only", "metadata": self.meta},
            },
        }
        raw = json.dumps(report).encode()
        (self.d / f"review-{digest(raw)}.json").write_bytes(raw)
        self.index = self.d / "paragraph-review-v1.sqlite"

    def test_search_and_locator(self):
        summary, hits = build(
            self.d,
            [
                "time series",
                "carryover",
                "autocorrelation",
                "hidden",
                "omitted",
                "references",
            ],
        )
        self.assertEqual(summary, (1, 2, 0, {"CC0 link": 1}))
        self.assertEqual(hits, [(1, 1)] * 3 + [(0, 0)] * 3)
        with closing(sqlite3.connect(self.index)) as db:
            self.assertEqual(
                db.execute("SELECT ordinal FROM passages ORDER BY id").fetchall(),
                [(1,), (3,)],
            )
            self.assertEqual(
                db.execute("SELECT body FROM words").fetchall(), [(None,), (None,)]
            )
            self.assertEqual(
                db.execute("SELECT * FROM scope").fetchone(), ("review_only", 0, 0)
            )
        self.assertTrue(private(self.index))
        if os.name != "nt":
            self.assertEqual(self.index.stat().st_mode & 0o777, 0o600)

    def test_repeat_and_tamper(self):
        build(self.d)
        first = self.index.stat().st_ino
        build(self.d)
        self.xml.write_bytes(b"edited")
        with self.assertRaises(ValueError):
            build(self.d)
        self.assertEqual(first, self.index.stat().st_ino)

    def test_changed_receipt(self):
        self.receipt["doi"] = "wrong"
        self.rights.write_text(json.dumps(self.receipt))
        with self.assertRaises(ValueError):
            build(self.d)
        self.assertFalse(self.index.exists())

    def test_licence_review(self):
        for words, expected in [
            ([], "empty rights field"),
            (["copyright example"], "copyright wording"),
            (["CC BY-NC"], "possible restrictions"),
            (["other"], "other wording"),
        ]:
            self.receipt["rights"] = words
            self.rights.write_text(json.dumps(self.receipt))
            self.assertEqual(rights_signal(self.d, self.meta), expected)

    def test_existing_private_file(self):
        self.index.write_bytes(b"keep")
        with self.assertRaises(ValueError):
            build(self.d)
        self.assertEqual(self.index.read_bytes(), b"keep")

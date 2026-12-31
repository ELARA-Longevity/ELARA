from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from test_literature import article, xml
from test_disciplines import fixture
from tools import catalogue as c

lit = c.lit


class Catalogue(unittest.TestCase):
    def test_mention_only(self):
        tags = c.annotations("Exercise did not improve memory. (run injected)")
        self.assertEqual(tags, ["activity", "cognition"])
        self.assertEqual(c.annotations("exercisebook mtors"), [])

    def test_design(self):
        self.assertEqual(c.design({"title": "randomized controlled trial"}), [])
        self.assertEqual(c.design({"pubTypeList": {"pubType": ["Randomized Controlled Trial"]}}),
                         ["randomized_trial"])

    def test_cooccurrence(self):
        row = dict(claim_review="pending", revision_flags=[], status="xml_review",
                   sections=c.project([("body/1", "exercise"), ("body/2", "memory"),
                                       ("title", "exercise and memory")]))
        self.assertFalse(c.leads({"1": row}, "cognition"))
        row["sections"] += c.project([("body/3", "walking and memory")])
        self.assertEqual(c.leads({"1": row}, "cognition"), {"1": ["body/3"]})
        row["revision_flags"] = ["review_correction"]
        self.assertFalse(c.leads({"1": row}, "cognition"))
        row.update(revision_flags=[], claim_review="excluded")
        self.assertFalse(c.leads({"1": row}, "cognition"))

    def test_rebuild(self):
        with TemporaryDirectory() as tmp:
            p = Path(tmp).resolve()
            old = p / "original"
            old.mkdir()
            flags = dict(approved_for_ingestion=False, approved_for_distribution=False)
            record = article("5")
            src = lit.checkpoint(old, "review", {"records": {"5": {"metadata": record}}})
            raw = xml("5")
            f = old / "PMC5.xml"
            f.write_bytes(raw)
            locs = [[n, i, c.digest(t.encode())] for n, i, t in c.passages(raw, record)]
            info = dict(record, notices=[], status="xml_review", xml_sha256=c.digest(raw),
                        body_locators=locs)
            lit.checkpoint(p, "literature-v1", dict(flags, records={"5": info},
                           report_sha256=c.digest(src.read_bytes())))
            lit.checkpoint(p, "citations-v2", dict(flags, records={}))
            for i, label in enumerate(("aging", "anchors", "social", "sleep"), 1):
                lit.checkpoint(p, label, {"resultList":{"result":[article(str(i))]}})
            with patch.object(lit, "fetch", return_value=xml()):
                lit.run(p, True)
            with patch.object(c.ext, "fetch", side_effect=fixture):
                c.ext.run(p, True)
            (p / "index-stale.sqlite").write_bytes(b"not a database")
            with patch("socket.socket", side_effect=AssertionError):
                from tools.paths import Graph
                from tools.paths import CompoundScan
                scan = CompoundScan("example")
                captured = []
                c.build(p, old, before_appraisal=lambda rows: captured.append(Graph(rows)), observe=scan.observe)
                self.assertEqual(len(captured), 1)
                c.build(p, old)
            _, data = lit.load(p, "discovery")
            self.assertFalse(data["approved_for_inference"])
            self.assertEqual(len(data["external"]), 23)
            self.assertEqual(sum("xml_sha256" in r for r in data["records"].values()), 2)
            f.write_bytes(raw + b" ")
            with self.assertRaises(ValueError):
                c.build(p, old)

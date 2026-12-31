import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from tools import foundations as f


def receipt(rows):
    return {"approved_for_ingestion": False, "approved_for_distribution": False,
            "records": rows}


class Foundations(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.d = Path(tmp.name).resolve()
        self.row = dict(doi=f.ANCHORS["function"]["11253156"].upper(), notices=[],
                        status="xml_review", body_locators=[[1, "text", "hash"]])

    def test_offline(self):
        f.checkpoint(self.d, "literature-v1", receipt({"11253156": self.row}))
        f.checkpoint(self.d, "citations-v2", receipt({}))
        with patch("socket.socket", side_effect=AssertionError):
            result = f.plan(self.d)
        self.assertEqual(set(f.ANCHORS), set(result["questions"]))
        self.assertFalse(result["approved_for_ingestion"])
        self.assertFalse(result["approved_for_distribution"])
        self.assertEqual(result["records"]["11253156"]["next"], "review_passages")
        self.assertEqual(result["records"]["18826625"]["next"], "check_other_sources")
        self.assertTrue(all(r["claim_review"] == r["rights_review"] == "pending"
                            for r in result["records"].values()))

    def test_notice_and_identifier_holds(self):
        expected = f.doi(self.row)
        for cat, route in [("comment", "read_commentary"), ("version", "inspect_relationship"),
                           ("integrity", "inspect_relationship"), ("other", "inspect_relationship")]:
            row = dict(self.row, notices=[{"category": cat}])
            self.assertEqual(f.classify(row, expected, {expected: 1}), route)
        self.assertEqual(f.classify(self.row, expected, {expected: 2}), "identifier_hold")
        self.assertEqual(f.classify(self.row, "wrong", {}), "identifier_hold")
        self.assertEqual(f.classify(dict(self.row, body_locators=[]), expected,
                                    {expected: 1}), "check_access")

    def test_conflicting_receipts(self):
        for kind in ("literature-v1", "citations-v2"):
            f.checkpoint(self.d, kind, receipt({"11253156": self.row}))
        with self.assertRaises(ValueError):
            f.plan(self.d)

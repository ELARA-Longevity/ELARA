import unittest
from tools.revisions import analyze, propagate, impact


def link(kind, other=None):
    return {"relation": kind, "linked_pmid": other, "category": "version"}


class Revisions(unittest.TestCase):
    def test_reciprocal_and_multiple(self):
        rows = {"1": {"notices": [link("Erratum in", "2"), link("Erratum in", "3")]},
                "2": {"notices": [link("Erratum for", "1")]}}
        audit = analyze(rows, {})
        self.assertEqual([x["reciprocal"] for x in audit["relations"]], [True, False])
        self.assertEqual(audit["flags"]["2"], ["notice_only"])

    def test_absent_and_returning(self):
        for rows in ({}, {"41141425": {}}):
            self.assertIn("exclude_retracted", analyze(rows, {})["flags"]["41141425"])
        rows = {"2": {"notices": [link("Retraction of", "1")]}}
        self.assertIn("exclude_retracted", analyze(rows, {})["flags"]["1"])

    def test_missing(self):
        rows = {"1": {"notices": [link("Erratum in")]}}
        a = analyze(rows, {})
        self.assertEqual(a["missing_ids"], [["1", "erratum in"]])
        self.assertEqual(a["flags"]["1"], ["review_correction"])

    def test_calerie_dependencies(self):
        result = impact(analyze({"37118425": {"notices": [link("Erratum in", "37161091")]}}, {}))
        self.assertIn("summary/37118425", result)
        self.assertEqual(result["group/calerie"], ["37118425"])
        self.assertNotIn("group/itp2009", result)

    def test_cycles_and_untrusted_ids(self):
        with self.assertRaises(ValueError):
            propagate({}, {"a": ["b"], "b": ["a"]})
        with self.assertRaises(ValueError):
            analyze({"1": {"notices": [link("Update of", "(run)")] }}, {})

    def test_preprint(self):
        result = impact(analyze({"37118425": {"notices": [link("Preprint in")]}}, {}))
        self.assertFalse(result)

    def test_public_correction_pairs(self):
        pairs = {"42035384":"41790168", "33027677":"31105044", "31269427":"31105044",
                 "31155221":"28626828", "30802240":"30596641", "30712898":"30638909",
                 "29710144":"29466592", "29614160":"29466592", "28610583":"28558739"}
        rows = {}
        for notice, original in pairs.items():
            for key, other, kind in [(notice, original, "Erratum for"),
                                     (original, notice, "Erratum in")]:
                row = rows.setdefault(key, {"commentCorrectionList":{"commentCorrection":[]}})
                row["commentCorrectionList"]["commentCorrection"].append(
                    {"type":kind, "source":"MED", "id":other})
        edges = analyze(rows, rows)["relations"]
        self.assertEqual(len(edges), 9)
        self.assertEqual(len({r["original"] for r in edges}), 7)
        self.assertTrue(all(r["reciprocal"] for r in edges))

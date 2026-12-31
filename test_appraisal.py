import unittest
from tools import catalogue as c, appraisal as a


def fixture(text, **changes):
    row = dict(status="metadata_only", claim_review="pending", revision_flags=[],
               design_tags=[], sections=c.project([("abstract", text)], assess=True))
    row.update(changes)
    return row


def analyze(rows):
    return a.review(dict(records=rows, flourishing=c.flourishing.screen(rows),
                         activity_leads={}))


class Appraisal(unittest.TestCase):
    def test_split(self):
        self.assertFalse(analyze({"1": fixture("Joy increased. Mortality fell.")})["pairs"])

    def test_null(self):
        result = analyze({"1": fixture("No association between joy and mortality (95% CI).")})
        self.assertEqual(result["pairs"]["joy/longevity"][0]["queue"], "check_uncertainty")
        self.assertIsNone(result["truth_value"])
        self.assertFalse(result["approved_for_inference"])

    def test_plan(self):
        self.assertEqual(a.route([], ["measurement", "plan", "estimate"]), "context")

    def test_synthesis(self):
        self.assertEqual(a.route(["meta_analysis", "trial"], ["estimate"]), "synthesis")

    def test_held(self):
        for change in [dict(status="notice_hold"), dict(revision_flags=["exclude_retracted"]),
                       dict(claim_review="suspended")]:
            self.assertFalse(analyze({"1": fixture("Joy and mortality", **change)})["pairs"])

    def test_overlap(self):
        rows = {k: fixture("Joy and mortality NCT12345678") for k in ("1", "2")}
        out = analyze(rows)
        self.assertEqual(out["shared_trial_mentions"], {"NCT12345678": ["1", "2"]})
        self.assertEqual(out["independence"], "unknown")
        self.assertNotIn("_spans", str(rows))

    def test_locator(self):
        s = "Joy and mortality were measured between groups."
        item = analyze({"1": fixture("Intro. " + s)})["pairs"]["joy/longevity"][0]
        self.assertEqual(item["sentence_sha256"], a.digest(s.encode()))
        self.assertEqual(item["sentence"], 2)
        self.assertEqual(item["queue"], "check_comparison")
        self.assertNotIn(s, str(item))

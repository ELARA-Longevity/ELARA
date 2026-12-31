from contextlib import redirect_stdout
from fractions import Fraction
from io import StringIO
from unittest import TestCase
from unittest.mock import patch
from tools import paths as p


class Discovery(TestCase):
    def setUp(self):
        self.rows = dict(p.teaching_set())
        self.g = p.Graph(self.rows)
        self.path = ("meaning", "activity", "mitochondria")

    def test_search(self):
        self.assertEqual(self.g.paths("meaning", "mitochondria")[0], self.path)
        self.assertEqual(self.g.paths("quantum", "joy"), [])

    def test_removal(self):
        altered = p.Graph(self.rows, "25104777")
        remain = altered.paths("meaning", "mitochondria")
        self.assertNotIn(self.path, remain)
        self.assertEqual(p.investigate(altered, remain[0])["status"], "role mismatch")
        self.assertEqual(self.g.paths("meaning", "mitochondria")[0], self.path)

    def test_hold(self):
        for change in [dict(status="notice_hold"), dict(revision_flags=["retraction"]),
                       dict(design_tags=["notice"]), dict(claim_review="suspended")]:
            rows = dict(self.rows)
            rows["25104777"] = dict(rows["25104777"], **change)
            self.assertNotIn(self.path, p.Graph(rows).paths("meaning", "mitochondria"))

    def test_audit(self):
        r = self.g.audit(*self.path)
        self.assertEqual(r["observed"], 0)
        self.assertEqual(r["strength"], Fraction(1, 20))
        self.assertIsNone(r["confidence"])
        self.assertFalse(r["approved_for_inference"])

    def test_reuse(self):
        self.assertEqual(self.g.overlaps(("meaning", "faith", "longevity")), (1, 0))

    def test_question(self):
        plan = p.investigate(self.g, self.path)
        self.assertIn("physical activity", plan["question"])
        self.assertIn("baseline health", plan["alternative"])
        self.assertFalse(plan["approved_for_inference"])

    def test_new_graph(self):
        for i, text in enumerate(["sleep and social support", "social support and cognition"]):
            self.rows[str(900+i)] = dict(self.rows["25104777"],
                sections=p.catalogue.project([("abstract", text)], assess=True))
        pair = p.parse_question("Might sleep patterns be linked to cognition?")
        self.assertEqual(p.Graph(self.rows).paths(*pair)[0], ("sleep","social","cognition"))

    def test_non_echo(self):
        buf = StringIO()
        with patch("socket.socket", side_effect=AssertionError), redirect_stdout(buf), \
                patch("sys.argv", ["paths", "--ask"]), \
                patch("sys.stdin", StringIO("purpose and mitochondria (private-canary)")):
            p.main()
        self.assertNotIn("private-canary", buf.getvalue())

    def test_ambiguous(self):
        for text in ("mystery", "sleep exercise cognition", "a"*501):
            with self.assertRaises(ValueError):
                p.parse_question(text)

    def test_boundaries(self):
        with self.assertRaises(ValueError):
            p.Graph(self.rows, "0000")
        self.rows["25104777"]["sections"] = p.catalogue.project(
            [("title","exercise and purpose in life"),("abstract","Exercise. Purpose in life.")],
            assess=True)
        self.assertFalse(p.Graph(self.rows).edge("activity", "meaning"))

    def test_survival_bridge(self):
        r = p.investigate(self.g, ("meaning", "longevity", "activity"))
        self.assertEqual(r["status"], "role mismatch")
        self.assertNotIn("test", r)

    def test_compound_question(self):
        self.assertEqual(p.compound_question(
            "Is there any evidence that the supplement shilajit can attenuate hallmarks of aging?"),
            "shilajit")
        self.assertEqual(p.compound_question("supplement omega-3 and hallmarks of ageing"), "omega-3")

    def test_literal(self):
        scan = p.CompoundScan("example")
        row = self.rows["25104777"]
        scan.observe("5", row, [("abstract", "Example and hsCRP. Cellular senescence.")])
        self.assertEqual(scan.hits["5"][1:], ([], ["inflammation markers"]))
        scan.observe("6", row, [("abstract", "Examples and hsCRP.")])
        self.assertNotIn("6", scan.hits)
        scan.observe("7", dict(row, revision_flags=["held"]), [("title", "example")])
        self.assertNotIn("7", scan.hits)

    def test_no_query_operators(self):
        with self.assertRaises(ValueError):
            p.CompoundScan(".*")

import unittest
from tools.replication import fixture, revise, replace, parse_result, expression, influence, F


class Replication(unittest.TestCase):
    def setUp(self):
        self.a = fixture()
        self.b = replace(self.a, report="two", origins=frozenset({"trial2"}))

    def test_links(self):
        self.assertEqual(influence(["x", "x", "y"]), 2)
        self.assertIsNone(revise(self.a, self.a, independent=True)[1])

    def test_partial_overlap(self):
        b = replace(self.b, origins=self.a.origins | self.b.origins)
        self.assertEqual(revise(self.a, b, independent=True), ("shared data", None))

    def test_unknown(self):
        self.assertIsNone(revise(self.a, self.b)[1])
        for b in [replace(self.b, origins=frozenset()), replace(self.b, reviewed=False),
                  replace(self.b, claim=self.a.claim[:-1]+("worse",))]:
            self.assertIsNone(revise(self.a, b, independent=True)[1])

    def test_equal_independent(self):
        result = revise(self.a, self.b, independent=True)[1]
        self.assertEqual(result, (F(4, 5), F(18, 19)))
        parse_result("(stv 0.8 0.9473684210526316)\n", result)
        parse_result("trace\n\x1b[0m(stv 0.8 0.9473684210526316)\n", result)
        self.assertNotIn("trial", expression((self.a, self.b), independent=True))

    def test_mismatch(self):
        with self.assertRaises(ValueError):
            parse_result("(stv 0.8 0.9)", (F(4, 5), F(18, 19)))
        with self.assertRaises(ValueError):
            expression((self.a, self.a))

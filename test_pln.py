import unittest
from fractions import Fraction as F
from tools.pln import audit, atoms, example


class Deduction(unittest.TestCase):
    def test_bounds(self):
        result = audit(example())
        self.assertEqual(result["bounds"], (F(1, 2), F(9, 10)))
        self.assertIsNone(result["strength"])

    def test_strength(self):
        result = audit(example(), assume_independence=True)
        self.assertEqual(result["strength"], F(31, 50))
        self.assertIsNone(result["confidence"])
        self.assertFalse(result["approved_for_inference"])

    def test_suspended(self):
        for key in example():
            result = audit(example(), assume_independence=True, suspended=[key])
            self.assertIsNone(result["bounds"])
            self.assertIsNone(result["strength"])

    def test_missing(self):
        self.assertEqual(audit(dict(example(), A=None))["status"], "missing premise")

    def test_reject(self):
        for v in (F(0), F(1), F(1, 10), 0.5, True, "(bad)"):
            with self.assertRaises(ValueError):
                audit(dict(example(), B=v))

    def test_export(self):
        self.assertEqual(list(atoms(example()))[-1], "(DemoStrength C_given_A 31 50)")

    def test_joint_tables(self):
        # Independent oracle: enumerate all nonempty subsets of eight binary cells.
        checked = 0
        for mask in range(1, 256):
            rows = [i for i in range(8) if mask & (1 << i)]
            def p(bits):
                return F(sum(i & bits == bits for i in rows), len(rows))
            a, b, c = p(4), p(2), p(1)
            if not a or not 0 < b < 1:
                continue
            ab, bc = p(6)/a, p(3)/b
            result = audit(dict(A=a, B=b, C=c, B_given_A=ab, C_given_B=bc),
                           assume_independence=True)
            lo, hi = result["bounds"]
            self.assertTrue(lo <= p(5)/a <= hi)
            self.assertEqual(result["strength"], ab*bc + (1-ab)*(c-b*bc)/(1-b))
            checked += 1
        self.assertGreater(checked, 200)

    def test_attainable(self):
        # Counts for 000,001,...,111 in A,B,C bit order.
        for counts, bound in zip(((5,3,0,2,2,0,3,5), (7,1,2,0,0,2,1,7)),
                                 audit(example())["bounds"]):
            def mass(bits):
                return F(sum(n for i, n in enumerate(counts) if i & bits == bits), 20)
            self.assertEqual(sum(counts), 20)
            self.assertEqual([mass(4), mass(2), mass(1), mass(6)/mass(4), mass(3)/mass(2)],
                             list(example().values()))
            self.assertEqual(mass(5)/mass(4), bound)

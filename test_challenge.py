import unittest
from tools.challenge import assess, FRACTURE, overlaps, annotations


class Challenge(unittest.TestCase):
    def test_false_match(self):
        self.assertTrue({"activity", "longevity"} <= set(annotations(" ".join(FRACTURE.values()))))
        result = assess(FRACTURE, "habitual walking", "survival to age 100")
        self.assertEqual(len(result["missing_match"]), 2)
        self.assertFalse(result["approved_for_inference"])

    def test_exact_roles_still_pending(self):
        result = assess(FRACTURE, FRACTURE["comparison"], FRACTURE["primary"])
        self.assertEqual(result["status"], "review design")
        self.assertIsNone(result["truth_value"])

    def test_transitive(self):
        groups = {"NCT00000001": ["1", "2"], "NCT00000002": ["3", "2"],
                  "NCT00000003": ["4", "5"]}
        self.assertEqual(overlaps(groups), [["1", "2", "3"], ["4", "5"]])

    def test_duplicates(self):
        with self.assertRaises(ValueError):
            overlaps({"NCT12345678": ["1", "1"]})

    def test_bad_identifier(self):
        with self.assertRaises(ValueError):
            overlaps({"NCT12345678": ["1", "invalid"]})

    def test_extended(self):
        from tools.campaign import EXTENDED, TOPICS, query
        self.assertFalse(EXTENDED.keys() & TOPICS.keys())
        for key in EXTENDED:
            self.assertIn("TITLE_ABS:", query(key))
        self.assertEqual(annotations("blockchain"), ["blockchain", "privacy"])

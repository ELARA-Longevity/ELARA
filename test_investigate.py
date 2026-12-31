import unittest
from unittest.mock import patch
from tools.investigate import compare, SOURCES


class Investigations(unittest.TestCase):
    def test_endpoints(self):
        text = compare("life")
        self.assertIn("5.4 percentage points", text)
        self.assertIn("24 months", text)
        self.assertIn("NCT01072500", text)

    def test_context(self):
        text = compare("purpose")
        self.assertIn("17% lower relative risk", text)
        self.assertIn("baseline health", text)
        self.assertIn("confidence unassigned", text)

    def test_hold_each(self):
        for case, papers in SOURCES.items():
            for p in papers:
                text = compare(case, p)
                self.assertIn("Comparison suspended", text)
                self.assertEqual(text.count("available https"), 1)
                self.assertNotIn("%", text)

    def test_scope(self):
        with self.assertRaises(ValueError):
            compare("life", "26630073")

    def test_offline(self):
        with patch("socket.socket", side_effect=AssertionError):
            for case, ids in SOURCES.items():
                for p in ids:
                    self.assertIn("pubmed.ncbi.nlm.nih.gov/" + p, compare(case))

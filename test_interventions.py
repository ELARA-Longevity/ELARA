import unittest
from unittest.mock import patch
import research
from tools import interventions as pack


class InterventionTests(unittest.TestCase):
    def test_sources(self):
        cards = research.interventions()
        self.assertEqual(len(cards), 22)
        self.assertFalse(cards.keys() & research.catalog().keys())
        for key, row in cards.items():
            self.assertEqual(row["url"], f"https://pubmed.ncbi.nlm.nih.gov/{key}/")
            self.assertTrue(row["limit"] and row["locator"])
            self.assertEqual(research.answer(key)["results"][0]["topic"], row["topic"])

    def test_tamper(self):
        with patch("pathlib.Path.read_bytes", return_value=b"{}"):
            with self.assertRaises(ValueError):
                research.interventions()

    def test_specific(self):
        answer = research.answer("Is there any evidence that the supplement shilajit can attenuate hallmarks of aging?")
        self.assertEqual([x["sources"][0]["id"] for x in answer["results"]],
                         ["35933897", "31161927"])

    def test_aliases(self):
        book = research.lookup_catalog()
        for key, row in research.interventions().items():
            for alias in row["keywords"]:
                self.assertIn(key, research.rank(alias, book))

    def test_separate(self):
        rows = research.answer("sauna and cold plunge")["results"]
        self.assertEqual(len(rows), 2)
        self.assertTrue(all(len(r["sources"]) == 1 for r in rows))

    def test_screen(self):
        audit = pack.Audit(research.interventions())
        row = dict(claim_review="pending", revision_flags=[], design_tags=[], status="xml_review")
        parts = [("abstract", "Cold-water immersion"), ("body/1", "Ice bath"),
                 ("body/2", "Cold plunge"), ("title", "infrared lights")]
        audit.observe("1", row, parts)
        audit.observe("2", dict(row, revision_flags=["hold"]), parts)
        self.assertEqual(audit.counts["cold"], [2, 1, 1, 1])
        self.assertEqual(audit.counts["light"], [0]*4)

    def test_opt_in(self):
        with patch.object(pack.registry, "add") as add, patch.object(pack.catalogue, "build"), \
             patch.object(pack.registry, "collect", return_value=({}, {}, {}, {})), patch("builtins.print"):
            pack.run("cache", "original")
            add.assert_not_called()
            pack.run("cache", "original", True)
            add.assert_called_once_with("cache", "interventions", sorted(research.interventions()), recover=True)

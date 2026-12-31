import subprocess
import sys
import unittest
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path
from statistics import mean
from unittest.mock import patch

from elara import main
from evidence import CARDS, render, search, sleep_example


class EvidenceTest(unittest.TestCase):
    def test_elara_entrypoint(self):
        for args, expected in [
            ([], "N-of-1"),
            (["--demo"], "Opposite changes cancel"),
            (["social relationships"], "20668659"),
        ]:
            output = StringIO()
            with patch("sys.argv", ["elara.py", *args]), redirect_stdout(output):
                main()
            result = output.getvalue()
            self.assertTrue(
                result.startswith(
                    "ELARA — Evidence-Led Adaptive Rejuvenation Assistant"
                )
            )
            self.assertIn(expected, result)

    def test_credit_matches_notice(self):
        notice = Path(__file__).with_name("NOTICE").read_text(encoding="utf-8")
        with (
            patch("sys.argv", ["elara.py", "--credits"]),
            redirect_stdout(StringIO()) as output,
        ):
            main()
        self.assertEqual(output.getvalue(), notice)
        self.assertIn("Concept by Jasmine K. Smith.", notice)
        self.assertIn("BGI-Foundry/Omega", notice)

    def test_isolated_cli(self):
        path = Path(__file__).with_name("elara.py")
        result = subprocess.run(
            [sys.executable, "-IB", str(path), "--demo"],
            capture_output=True,
            encoding="utf-8",
            check=True,
        )
        self.assertIn("ELARA", result.stdout)
        self.assertIn("Equal-person mean 0 min", result.stdout)

    def test_identifiers(self):
        for field in ["pmid", "doi"]:
            self.assertEqual(len({card[field] for card in CARDS}), 7)
            for card in CARDS:
                self.assertEqual(search(card[field])[0], card)
                self.assertIn(card[field], render(card))

    def test_methods(self):
        self.assertEqual(len(search("N-of-1")), 3)
        self.assertEqual(
            search("How do I combine N of 1 studies?")[0]["pmid"], "38283071"
        )
        self.assertEqual(search("n-of-one protocol")[0]["pmid"], "32107202")

    def test_source_boundaries(self):
        self.assertIn("1.42–1.59", render(search("social relationships")[0]))
        self.assertIn("Correction", render(search("CALERIE")[0]))
        self.assertEqual(search("omega 3")[0]["pmid"], "39900648")
        for card in CARDS:
            self.assertTrue(card["limit"] and card["locator"])

    def test_no_match(self):
        self.assertFalse(search("unrelated"))
        self.assertFalse(search(""))

    def test_heterogeneity(self):
        changes = sleep_example()
        self.assertEqual([mean(v) for v in changes.values()], [10, -10])
        self.assertEqual(mean(map(mean, changes.values())), 0)

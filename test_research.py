import json
import os
import subprocess
import sys
import unittest
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import research
from n_of_one import Pair, Protocol, compare, describe
from research_adapters import omega_lookup, telegram_text, web_request
from tools.coverage import compare as compare_batch
from tools.intervals import EXPECTED, aggregate, verify


class PackTests(unittest.TestCase):
    def test_purpose_lookup(self):
        from tools.investigate import SOURCES, purpose

        for query in ("purpose", purpose()[0], "Does purpose in life affect mortality?",
                      "PMID 42166433", "https://pubmed.ncbi.nlm.nih.gov/26630073/"):
            with self.subTest(query=query):
                rows = json.loads(omega_lookup(query))["results"]
                self.assertEqual(len(rows), 1)
                self.assertEqual(tuple(x["id"] for x in rows[0]["sources"]), SOURCES["purpose"])
                self.assertIn("baseline health", telegram_text(query))
                self.assertNotIn("CALERIE", telegram_text(query))

    def test_unrelated_purpose(self):
        self.assertNotIn("42166433", telegram_text("What is the purpose of fasting?"))

    def test_every_entry(self):
        cards = research.catalog()
        self.assertEqual(len(cards), 42)
        for key, c in cards.items():
            for q in [key, c["question"], c["topic"], c["url"], c.get("doi", key)]:
                with self.subTest(q=q):
                    result = research.answer(q, technical=True)["results"][0]
                    self.assertEqual(result["sources"][0]["id"], key)
                    self.assertIn(c["locator"], str(result))
                    if "correction" in c:
                        self.assertIn(c["correction"], str(result))

    def test_editions(self):
        for year, count in ((2013, 9), (2023, 12), (2025, 14)):
            for word in ("aging", "ageing"):
                r = research.answer(f"How many hallmarks of {word} in {year}?")[
                    "results"
                ][0]
                self.assertTrue(r["summary"].startswith(str(count) + " "))
                self.assertNotIn("CALERIE", str(r))
                self.assertEqual("psychosocial isolation" in r["finding"], year == 2025)
        r = research.answer("How many hallmarks of aging are there?")["results"][0]
        self.assertEqual(len(r["sources"]), 3)
        self.assertIn(
            "2023 (12) added disabled macroautophagy, chronic inflammation, dysbiosis",
            r["finding"],
        )
        self.assertIn(
            "2025 (14) added extracellular matrix changes, psychosocial isolation",
            r["finding"],
        )

    def test_focused_queries(self):
        for q, key in [
            ("What is CRP?", "crp"),
            ("What does HbA1c tell me?", "a1c"),
            ("Does fasting extend lifespan?", "41586347"),
            ("what about caloric restriction and an eating window?", "35443107"),
            ("Can I score N of one trials?", "38283071"),
            ("What is quantum biology?", "32284982"),
            ("What is a smart contract?", "oracle"),
            ("What is DeSci?", "desci"),
            ("CBT and anxiety", "38973756"),
            ("rapamycin in mice", "19587680"),
        ]:
            self.assertEqual(research.answer(q)["results"][0]["sources"][0]["id"], key)
        for q in ("ageing", "Hallmarks of cancer", "Did anything happen?", "unrelated"):
            self.assertEqual(research.answer(q)["status"], "no_match")

    def test_no_generated_numbers(self):
        r = research.answer(
            "Did rapamycin increase human lifespan by 912%?", technical=True
        )
        self.assertNotIn("912%", str(r))
        self.assertIn("600 days", str(r))
        self.assertIn("cannot establish a human", str(r))

    def test_pinned_content(self):
        with self.assertRaises(ValueError):
            research.load(b"{}")

    def test_transport_parity(self):
        for c in research.catalog().values():
            q = c["question"]
            web = web_request({"question": q, "technical": True})
            self.assertEqual(json.loads(omega_lookup(q)), web)
            self.assertEqual(research.render(web), telegram_text(q, technical=True))

    def test_capabilities_absent(self):
        for field in (
            "action",
            "role",
            "chat_id",
            "tenant",
            "history",
            "memory",
            "session",
            "tool",
            "url",
            "approved",
            "store",
            "environment",
        ):
            with self.assertRaises(ValueError):
                web_request({"question": "CRP", field: "example"})
        for bad in (
            {},
            {"question": 55},
            {"question": " "},
            {"question": "A" * 501},
            {"question": "CRP", "technical": "yes"},
        ):
            with self.assertRaises(ValueError):
                web_request(bad)
        with (
            patch("socket.socket", side_effect=AssertionError),
            patch("subprocess.Popen", side_effect=AssertionError),
        ):
            self.assertEqual(
                web_request({"question": "Remember my secret phrase forever"})[
                    "results"
                ],
                [],
            )

    def test_concurrent_isolation(self):
        with ThreadPoolExecutor(max_workers=6) as p:
            replies = list(
                p.map(telegram_text, ["first canary CRP", "second canary HbA1c"] * 16)
            )
        for i, text in enumerate(replies):
            self.assertNotIn("canary", text)
            self.assertEqual("MedlinePlus · C-Reactive" in text, i % 2 == 0)

    def test_isolated_entry(self):
        path = Path(__file__).with_name("research.py").resolve()
        with TemporaryDirectory() as tmp:
            data = subprocess.check_output(
                [sys.executable, "-IB", str(path), "--json", "HbA1c"],
                cwd=tmp,
                env={**os.environ, "HOME": tmp},
            )
            self.assertEqual(json.loads(data)["results"][0]["sources"][0]["id"], "a1c")
            self.assertFalse(list(Path(tmp).iterdir()))

    def test_metadata_only(self):
        with TemporaryDirectory() as tmp:
            folder = Path(tmp).resolve()
            meta = {
                "id": "32107202",
                "source": "MED",
                "doi": "10.1136/bmj.m122",
                "commentCorrectionList": {
                    "commentCorrection": [{"type": "Erratum in"}]
                },
            }
            obj = {
                "approved_for_ingestion": False,
                "approved_for_distribution": False,
                "records": {"32107202": {"status": "metadata_only", "metadata": meta}},
            }
            raw = json.dumps(obj).encode()
            path = folder / ("review-" + sha256(raw).hexdigest() + ".json")
            path.write_bytes(raw)
            stats = compare_batch(folder, research.catalog())
            self.assertEqual(stats["matched_identifiers"], 1)
            self.assertEqual(stats["notice_hold"], 1)
            with self.assertRaises(ValueError):
                compare_batch(folder, {"32107202": {"doi": "wrong"}})
            self.assertEqual(list(folder.iterdir()), [path])


class IndividualTests(unittest.TestCase):
    def setUp(self):
        self.p = Protocol("latency", "min", "one week", "usual", "alternative", True, 5)
        self.a = [
            Pair("AB", 30, 20, True, False, False),
            Pair("BA", 28, 18, True, False, False),
        ]
        self.b = [
            replace(x, baseline=x.alternative, alternative=x.baseline) for x in self.a
        ]

    def test_cancel(self):
        r = compare([(self.p, self.a), (self.p, self.b)])
        self.assertEqual(r["descriptive_equal_person_mean"], 0)
        self.assertEqual([s["mean_change"] for s in r["individuals"]], [10, -10])
        self.assertEqual(r["individuals"][1]["meaningful_declines"], 2)

    def test_missing(self):
        rows = [
            self.a[0],
            replace(
                self.a[1],
                alternative=None,
                adherent=None,
                carryover_concern=True,
                adverse_event=True,
            ),
        ]
        r = compare([(self.p, rows)])
        self.assertIsNone(r["descriptive_equal_person_mean"])
        self.assertEqual(r["individuals"][0]["observed"], 1)
        self.assertEqual(len(r["individuals"][0]["review_flags"]), 5)
        self.assertIsNone(describe(self.p, [rows[1]])["mean_change"])

    def test_incompatible(self):
        with self.assertRaises(ValueError):
            compare([(self.p, self.a), (replace(self.p, unit="h"), self.b)])
        for x in (True, float("nan"), float("inf")):
            with self.assertRaises(ValueError):
                describe(self.p, [replace(self.a[0], baseline=x)])


class GroupTests(unittest.TestCase):
    def test_groups(self):
        for compound, n in (("rapamycin", 37), ("metformin", 54)):
            self.assertEqual(sum(g[0] for g in EXPECTED[compound].values()), n)

    def test_extrema(self):
        a = {
            "id": "A",
            "compound": "example",
            "species": "synthetic",
            "average_lifespan_change_pct": "-3.1",
            "build": "DrugAge 5",
        }
        b = {**a, "id": "B", "average_lifespan_change_pct": "4"}
        c = {**b, "id": "C"}
        self.assertEqual(
            aggregate([c, a, b], "example")["synthetic"][3:], (["A"], ["B", "C"])
        )
        for invalid in (
            a,
            {**b, "build": "DrugAge 6"},
            {**b, "average_lifespan_change_pct": "NaN"},
        ):
            with self.assertRaises(ValueError):
                aggregate([a, invalid], "example")
        with self.assertRaises(ValueError):
            verify([], "rapamycin")


class PublicQuestions(unittest.TestCase):
    def test_separate_from_finding(self):
        data = research.answer("How many hallmarks of aging are there?")
        before = json.dumps(data)
        text = research.render(data)
        self.assertIn("Kroemer", text)
        self.assertIn("A question to explore", text)
        self.assertEqual(before, json.dumps(data))
        self.assertNotIn("A question to explore", before)

    def test_no_personal_echo(self):
        with patch("socket.socket", side_effect=AssertionError):
            text = telegram_text("How many hallmarks of aging are there? private-canary-873")
        self.assertNotIn("private-canary-873", text)

    def test_optional_prompt(self):
        self.assertIsNone(research.next_question("unknown"))
        self.assertIn("routine", research.next_question("Designing an N-of-1 study"))

    def test_no_match(self):
        text = research.render(dict(results=[], version="test"))
        self.assertIn("in this edition", text)
        self.assertNotIn("A question to explore", text)

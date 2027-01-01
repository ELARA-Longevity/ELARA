import io
import json
import os
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch

import research
from tools.private_storage import private
from tools import batch, frozen, reference
from tools.review_sources import digest


class ScientificTests(unittest.TestCase):
    def test_primary_endpoints(self):
        reply = research.answer("rapamycin in mice", technical=True)["results"][0]
        self.assertIn("1245 − 1094", reply["calculation"])
        self.assertIn("1179 − 1078", reply["calculation"])
        self.assertIn("14%", reply["calculation"])
        self.assertIn("9%", reply["calculation"])
        self.assertIn("90% mortality", reply["calculation"])
        self.assertNotIn("calculation", research.answer("19587680")["results"][0])

    def test_withdrawn_record(self):
        for key in ("23432189", "10.1056/NEJMoa1200303", "PREDIMED"):
            row = research.answer(key, technical=True)["results"][0]
            self.assertIn("withdrawn", row["notice"])
            self.assertEqual(row["sources"][0]["id"], "29897866")
            self.assertIn("29897867", row["sources"][0]["correction"])
            self.assertIn("= 288", row["calculation"])
            self.assertIn("0.69", row["finding"])

    def test_inconsistent_observations(self):
        for key in ("19587680", "29897866"):
            row = research.catalog()[key]
            if key == "19587680":
                row["observations"][0][3] += 1
            else:
                row["observations"]["reported_total"] += 1
            with self.assertRaises(ValueError):
                research.calculation(row)

    def test_public_groups(self):
        for compound, width in (("rapamycin", "34.11"), ("metformin", "83.24")):
            row = research.catalog()["drugage-" + compound]
            self.assertEqual(row["corpus_sha256"], reference.CORPUS)
            self.assertEqual({s: tuple(g) for s, g in row["groups"].items()}, frozen.EXPECTED[compound])
            reply = research.answer("DrugAge " + compound, technical=True)
            self.assertIn(width + " percentage points", reply["results"][0]["calculation"])
            self.assertIn("human lifespan", reply["results"][0]["limit"])

    def test_unknown_build(self):
        for q in ("DrugAge Build 6 metformin", "hallmarks of aging 2019"):
            self.assertEqual(research.answer(q)["status"], "no_match")

    def test_reported_contrast(self):
        self.assertIn("0.029", research.answer("US POINTER", technical=True)["results"][0]["finding"])


class PrivateSources(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.d = Path(tmp.name).resolve()

    def test_register(self):
        self.assertEqual(sum(reference.expected("clinical_reference").values()), 459226)
        self.assertEqual(sum(reference.expected("geroscience").values()), 12333)
        self.assertEqual(len(reference.register()), 17)
        for row in reference.register().values():
            self.assertFalse(row["redistribute"])
            self.assertTrue(row["terms_url"].startswith("https://"))

    def test_replication(self):
        path = batch.checkpoint(self.d, "review", {"a": 1})
        self.assertTrue(private(path))
        if os.name != "nt":
            self.assertEqual(path.stat().st_mode & 0o777, 0o600)
        self.assertEqual(path, batch.checkpoint(self.d, "review", {"a": 1}))
        path.write_bytes(b"changed")
        with self.assertRaises(ValueError):
            batch.checkpoint(self.d, "review", {"a": 1})
        self.assertEqual(path.read_bytes(), b"changed")

    def test_reject_untrusted_cache(self):
        path = batch.checkpoint(self.d, "review", {"a": 1})
        original = path.read_bytes()
        with patch.object(batch, "private", side_effect=lambda p: p != path and private(p)):
            with self.assertRaises(ValueError):
                batch.checkpoint(self.d, "review", {"a": 1})
        self.assertEqual(path.read_bytes(), original)

    def test_reject_worktree(self):
        (self.d / ".git").mkdir()
        with self.assertRaises(ValueError):
            batch.checkpoint(self.d, "review", {})

    def test_wrong_pair_and_duplicate(self):
        for raw in (b'{"a":1,"a":2}', b'{"approved_for_ingestion":false,"approved_for_distribution":false,"records":{}}'):
            path = self.d / ("review-" + digest(raw) + ".json")
            path.write_bytes(raw)
            with self.assertRaises(ValueError):
                batch.prepare(path)

    def test_triage(self):
        for kind, category in [
            ("Comment in", "comment"), ("Erratum in", "version"),
            ("Republished from", "version"), ("Retraction of", "integrity"),
            ("Expression of concern", "integrity"), ("Other", "unclassified"),
        ]:
            meta = {"doi": "10.1234/example", "commentCorrectionList": {
                "commentCorrection": [{"type": kind, "id": 12, "source": "MED"}]
            }}
            item = batch.entry(self.d, {"metadata": meta, "status": "metadata_only"}, None)
            self.assertEqual(item["notices"][0]["category"], category)
            self.assertEqual(item["notices"][0]["linked_pmid"], "12")
            self.assertEqual(item["next"], "read_commentary" if category == "comment" else "resolve_notice")
            self.assertIsNone(item["elara_significance"])

    def test_untrusted_inputs(self):
        p = self.d / "sample"
        p.write_bytes(b"{}")
        for check in (reference.clinical, reference.science):
            with self.assertRaises(ValueError):
                check(p)
        with self.assertRaises(ValueError):
            frozen.reproduce(p, p)
        with self.assertRaises(ValueError):
            reference.directory(self.d)

    def test_import(self):
        stream = io.BytesIO()
        with zipfile.ZipFile(stream, "w") as z:
            z.writestr("one.xml", '<root>' + ''.join(
                f'<health-topic language="English" id="{key}" title="Example" url="https://medlineplus.gov/">{body}</health-topic>'
                for key, body in [("156",""), ("3012",""), ("3","<full-summary>Excluded</full-summary>")]
            ) + '</root>')
        assets = [
            stream.getvalue(), b'<root><gene-summary id="1"><name>X</name></gene-summary></root>',
            b'[Term]\nid: MONDO:1\nname: sample\nis_obsolete: true\n',
        ]
        specs = reference.register()
        for name, raw, count in zip(reference.IMPORTS, assets, [3, 1, 1]):
            rec = specs[name]
            rec.update(count=count, sha256=digest(raw))
            path = self.d / rec["asset"]
            path.parent.mkdir(exist_ok=True)
            path.write_bytes(raw)
        with patch.object(reference, "register", return_value=specs):
            data = reference.directory(self.d)
            self.assertNotIn("Excluded", str(data))
            self.assertIn("obsolete", str(data))
            self.assertFalse(data["approved_for_ingestion"])
            path.write_bytes(b"changed")
            with self.assertRaises(ValueError):
                reference.directory(self.d)

    def test_frozen_chain(self):
        # Toy set. Never generate missing benchmark observations from target extrema.
        two = ["elara-drugage-b5-" + x * 24 for x in "ab"]
        items = [{"id": key, "metadata": {
            "source": "DrugAge", "source_version": "Build 5",
            "field_species": "example", "field_compound_name": "Test",
            "field_avg_lifespan_change_percent": value,
        }} for key, value in zip(two, ["-1.1", "0.2"])]
        raw = b"\n".join(json.dumps(x).encode() for x in items)
        m = {"dataset":"DrugAge Build 5","suite_sha256": frozen.SUITE, "corpus_sha256":digest(raw)}
        manifest, corpus = self.d/"manifest", self.d/"corpus"
        manifest.write_text(json.dumps(m))
        corpus.write_bytes(raw)
        pin = digest(json.dumps(m, sort_keys=True, separators=(",", ":")).encode())
        endpoints = digest(json.dumps([["test", "example", *two]]).encode())
        with patch.dict(frozen.EXPECTED, {"test":{"example":(2,"-1.1","0.2")}}, clear=True), patch.multiple(
            frozen, MANIFEST=pin, ENDPOINTS=endpoints
        ):
            n, results = frozen.reproduce(manifest, corpus)
            self.assertEqual(n, 2)
            self.assertEqual(results[0]["span_pp"], "1.3")
            items[0]["id"], items[1]["id"] = two[::-1]
            with self.assertRaises(ValueError):
                frozen.validate(frozen.project(items)[0])
            items[0]["metadata"]["source_version"] = "Build 6"
            with self.assertRaises(ValueError):
                frozen.project(items)
            corpus.write_bytes(b"changed")
            with self.assertRaises(ValueError):
                frozen.reproduce(manifest, corpus)


class AcquisitionTests(unittest.TestCase):
    def test_screen(self):
        from tools.acquire import PMIDS, screen

        cards = research.catalog()
        rows = [{"source": "MED", "id": key, "doi": cards[key]["doi"],
                 "abstractText": "must stay out"} for key in PMIDS]
        def run():
            return screen(json.dumps({
                "resultList": {"result": rows}, "hitCount": len(rows)
            }).encode())
        out = run()
        self.assertEqual(len(out["records"]), 16)
        self.assertNotIn("must stay out", str(out))
        self.assertTrue(all(r["matched"] for r in out["records"].values()))
        self.assertFalse(out["approved_for_ingestion"])
        rows[0]["doi"] = "10.1/wrong"
        self.assertFalse(run()["records"][PMIDS[0]]["matched"])
        del rows[0]
        self.assertEqual(run()["missing"], [PMIDS[0]])
        rows.append(rows[0])
        with self.assertRaises(ValueError):
            run()

    def test_fixed_public_url(self):
        from tools.acquire import request_url, PMIDS
        from urllib.parse import parse_qs, urlsplit
        parts = urlsplit(request_url())
        self.assertEqual(parts.hostname, "www.ebi.ac.uk")
        query = parse_qs(parts.query)["query"][0]
        self.assertEqual(query.count("EXT_ID:"), len(PMIDS))
        self.assertTrue(all(p in query for p in PMIDS))
        self.assertEqual(len([k for k in research.catalog() if k.isdigit()]), 29)

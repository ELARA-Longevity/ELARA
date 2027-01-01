import json
import os
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from tools.private_storage import private
from tools import literature as lit

LINK = "https://creativecommons.org/licenses/by/4.0/"


def article(key="1"):
    return {"source": "MED", "id": key, "doi": "10.1000/" + key,
            "pmcid": "PMC" + key, "isOpenAccess": "Y",
            "license": "cc by", "abstractText": "Example frailty index"}


def xml(key="1"):
    return f"""<article xmlns:xlink="http://www.w3.org/1999/xlink">
    <front><article-meta><article-id pub-id-type="doi">10.1000/{key}</article-id>
    <article-id pub-id-type="pmid">{key}</article-id>
    <article-id pub-id-type="pmc">{key}</article-id>
    <permissions><license xlink:href="{LINK}"/></permissions>
    </article-meta></front><body><p>Example frailty index</p>
    <fig><p>Excluded</p></fig></body></article>""".encode()


class Literature(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.d = Path(tmp.name).resolve()
        for label in ("citations-v2", "literature-v1"):
            lit.checkpoint(self.d, label, {"approved_for_ingestion": False,
                                          "approved_for_distribution": False, "records": {}})

    def put(self, *rows):
        return lit.checkpoint(self.d, "aging", {"resultList": {"result": rows}})

    def test_lookup_and_cache(self):
        self.put(article())
        with patch.object(lit, "fetch", return_value=xml()) as fetch:
            self.assertEqual(lit.run(self.d)["counts"]["abstracts"], 1)
            self.assertEqual(lit.lookup(self.d, "frailty"), (1, 0, 0))
            fetch.assert_not_called()
            data = lit.run(self.d, True)
            self.assertFalse(data["approved_for_ingestion"])
            self.assertEqual(lit.lookup(self.d, "frailty index"), (1, 1, 1))
            self.assertEqual(lit.lookup(self.d, "excluded"), (0, 0, 0))
            lit.run(self.d, True)
            fetch.assert_called_once_with(lit.API + "PMC1/fullTextXML")
            path = next(self.d.glob("xml-*/*.xml"))
            self.assertTrue(private(path))
            if os.name != "nt":
                self.assertEqual(path.stat().st_mode & 0o777, 0o600)
            path.write_bytes(b"edited")
            self.assertEqual(lit.run(self.d)["counts"]["papers"], 0)

    def test_version_and_preprint(self):
        for kind, expected in (("Preprint in", "eligible"), ("Comment in", "eligible"),
                               ("Erratum in", "notice_hold"), ("Unknown", "notice_hold"),
                               ("Republished from", "notice_hold"), ("Retraction in", "notice_hold")):
            row = article()
            row["commentCorrectionList"] = {"commentCorrection": [{"type": kind}]}
            self.assertEqual(dict(lit.routes({}, {"1": row}))["1"]["status"], expected)
        row = dict(article(), pubTypeList={"pubType": ["Preprint"]})
        self.assertEqual(dict(lit.routes({}, {"1": row}))["1"]["status"], "publication_hold")

    def test_duplicates_and_licence(self):
        for field in ("doi", "pmcid"):
            x = article("2")
            x[field] = article()[field]
            result = dict(lit.routes({"1": article()}, {"2": x}))
            self.assertEqual(result["2"]["status"], "duplicate_review")
        self.put(dict(article(), license="cc by-nc"))
        with patch.object(lit, "fetch", side_effect=AssertionError):
            self.assertEqual(lit.run(self.d, True)["counts"]["papers"], 0)

    def test_integrity(self):
        for raw in (xml("2"), xml().replace(b"/by/", b"/by-nc/"),
                    xml().replace(b"commons.org", b"commonsXorg"), b"<!ENTITY invalid"):
            with self.assertRaises(ValueError):
                lit.inspect(raw, article(), "CC BY")
        self.put(article()).write_bytes(b"{}")
        with self.assertRaises(ValueError):
            lit.run(self.d)

    def test_service_pause(self):
        self.put(article(), article("2"))
        with patch.object(lit, "fetch", side_effect=lit.Pause) as fetch:
            data = lit.run(self.d, True)
        self.assertEqual(fetch.call_count, 1)
        self.assertEqual(data["records"]["1"]["status"], "service_pause")
        self.assertEqual(data["records"]["2"]["status"], "not_fetched")

    def test_ambiguous_or_duplicate_inputs(self):
        self.put(article(), article())
        with self.assertRaises(ValueError):
            lit.inventory(self.d)
        self.put(article())
        with self.assertRaises(ValueError):
            lit.inventory(self.d)

    @patch.object(lit.time, "sleep")
    @patch.object(lit, "build_opener")
    def test_http_pause_and_cache(self, opener, sleep):
        self.put(article(), article("2"), article("3"))
        with patch.object(lit, "fetch", side_effect=[lit.Pause(429)]):
            lit.run(self.d, True)
        response = opener.return_value.open
        response.side_effect = lit.HTTPError("hidden", 500, "hidden", {}, None)
        data = lit.run(self.d, True)
        self.assertEqual(response.call_count, 1)
        self.assertEqual(data["records"]["1"]["http_status"], 500)
        self.assertEqual(data["records"]["2"]["status"], "not_fetched")
        self.assertNotIn("hidden", str(data))
        with patch.object(lit, "fetch", side_effect=[
                lit.HTTPError("hidden", 404, "hidden", {}, None), xml("2"), xml("3")]):
            data = lit.run(self.d, True)
        self.assertEqual(data["records"]["1"]["status"], "http_error")
        self.assertEqual(data["counts"]["papers"], 2)
        response.reset_mock()
        data = lit.run(self.d, True)
        self.assertEqual(response.call_count, 1)
        self.assertEqual(data["counts"]["papers"], 2)

    def test_classify_errors(self):
        self.put(article(), article("2"))
        for issue, status in [(lit.URLError("hidden"), "transport_pause"),
                              (PermissionError("hidden"), "io_pause")]:
            with patch.object(lit, "fetch", side_effect=issue) as fetch:
                data = lit.run(self.d, True)
            self.assertEqual(fetch.call_count, 1)
            self.assertEqual(data["records"]["1"]["status"], status)
            self.assertNotIn("hidden", str(data))

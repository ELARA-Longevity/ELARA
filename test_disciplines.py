import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from tools import disciplines as d


def feed(keys):
    items = "".join(f"<entry><id>http://arxiv.org/abs/{k}v1</id><title>Test</title>"
                    "<summary>Data only</summary></entry>" for k in keys)
    return f'<feed xmlns="http://www.w3.org/2005/Atom">{items}</feed>'.encode()


def fixture(url):
    if url == dict(d.sources())["arxiv"]:
        return feed(d.IDS)
    return json.dumps({"status": "ok", "message": {
        "DOI": url.split("/works/")[1], "title": ["Test"]}}).encode()


class Sources(unittest.TestCase):
    def test_unsafe(self):
        with self.assertRaises(ValueError):
            d.fetch("https://example.org/")
        for raw in (feed([]), feed([*d.IDS, *d.IDS]), b"<!DOCTYPE foo>"):
            with self.assertRaises(ValueError):
                d.parse("arxiv", raw)

    def test_wrong_doi(self):
        with self.assertRaises(ValueError):
            d.parse("diet", fixture(dict(d.sources())["causality"]))

    @patch.object(d, "collect", return_value=({}, {}, {}, {}))
    def test_offline_cache(self, _):
        with TemporaryDirectory() as tmp, patch.object(d, "fetch", side_effect=fixture) as fetch:
            p = Path(tmp).resolve()
            self.assertTrue(d.run(p, True))
            self.assertTrue(d.run(p, True))
            self.assertTrue(d.run(p))
            self.assertEqual(fetch.call_count, 9)
            _, result = d.lit.load(p, "interdisciplinary")
            self.assertEqual(len(result["records"]), 23)
            self.assertFalse(result["approved_for_ingestion"])
            next(p.glob("external-diet-*.json")).write_bytes(b"{}")
            with self.assertRaises(ValueError):
                d.run(p, True)

    @patch.object(d, "collect", return_value=({}, {}, {}, {}))
    def test_partial(self, _):
        with TemporaryDirectory() as tmp, patch.object(d, "fetch", side_effect=TimeoutError) as fetch:
            self.assertFalse(d.run(Path(tmp).resolve(), True))
            self.assertEqual(fetch.call_count, 2)

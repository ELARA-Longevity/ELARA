import gzip
import json
import unittest
import zlib
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from tools import harvest, literature as lit, pmc
from test_literature import article, xml


def envelope(key):
    body = xml(key).decode().replace("<article ", '<article xmlns="urn:test:jats" ')
    return (f'<OAI-PMH xmlns="{pmc.NS[1:-1]}"><GetRecord><record>'
            f'<header><identifier>{pmc.PREFIX}{key}</identifier></header>'
            f'<metadata>{body}</metadata></record></GetRecord></OAI-PMH>').encode()


class Harvest(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.d = Path(tmp.name).resolve()
        for label in ("literature-v1", "citations-v2"):
            lit.checkpoint(self.d, label, {"approved_for_ingestion": False,
                                          "approved_for_distribution": False, "records": {}})
        lit.checkpoint(self.d, "aging", {"resultList": {"result": [article()]}})

    def test_namespace_and_compression(self):
        raw = envelope("1")
        for style, compressed in (("gzip", gzip.compress(raw)),
                                  ("deflate", zlib.compress(raw)), ("", raw)):
            text = pmc.extract(pmc.unpack(compressed, style), "PMC1")
            self.assertTrue(lit.inspect(text, article(), "CC BY"))
        with self.assertRaises(ValueError):
            pmc.extract(raw, "PMC2")
        with self.assertRaises(ValueError):
            pmc.url("PMC3&identifier=other")
        with self.assertRaises(pmc.Unavailable):
            pmc.extract(b'<OAI-PMH xmlns="http://www.openarchives.org/OAI/2.0/">'
                        b'<error code="cannotDisseminateFormat"/></OAI-PMH>', "PMC1")

    def test_archive_replay(self):
        harvest.run(self.d, lambda key: envelope(key[3:]))
        with patch("socket.socket", side_effect=AssertionError):
            harvest.run(self.d, pmc.Reader())
            self.assertEqual(lit.lookup(self.d, "frailty"), (1, 1, 1))
        next(self.d.glob("xml-*/*.oai")).write_bytes(b"modified")
        harvest.run(self.d, False)
        self.assertEqual(lit.lookup(self.d, "frailty"), (1, 0, 0))

    def test_two_batches(self):
        key = "18826625"
        doi = harvest.SUPPLEMENT[key]
        row = dict(article(key), doi=doi)
        lit.checkpoint(self.d, "anchors", {"resultList": {"result": [row]}})
        def get(pmcid):
            return envelope(pmcid[3:]).replace(("10.1000/" + key).encode(), doi.encode())
        harvest.run(self.d, get)
        for label in ("foundation-screen", "screening"):
            obj = json.loads(next(self.d.glob(label + "-*.json")).read_bytes())
            self.assertFalse(obj["approved_for_distribution"])
            self.assertFalse(obj["approved_for_ingestion"])
            self.assertEqual(obj["counts"]["papers"], 1)
        with self.assertRaises(ValueError):
            harvest.supplement(self.d, {key})

    def test_hold_doi(self):
        lit.checkpoint(self.d, "anchors", {"resultList": {"result": [article("18826625")]}})
        with self.assertRaises(ValueError):
            harvest.run(self.d, False)

    @patch.object(pmc, "peak", return_value=True)
    def test_timing(self, _):
        client = pmc.Reader()
        client.calls = 100
        with self.assertRaises(pmc.OffPeak):
            client("PMC1")

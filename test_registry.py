import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from tools import registry as reg
from test_literature import article


class Registry(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.d = Path(tmp.name).resolve()
        for label in ("literature-v1", "citations-v2"):
            reg.lit.checkpoint(self.d, label, {"records": {}, "approved_for_ingestion": False,
                                              "approved_for_distribution": False})
        for i, label in enumerate(("aging", "anchors", "social", "sleep"), 1):
            row = article(str(i))
            if i == 2:
                row = dict(article("18826625"), doi=reg.ANCHORS["function"]["18826625"])
            reg.lit.checkpoint(self.d, label, {"resultList": {"result": [row]}})
            reg.lit.checkpoint(self.d, label + "-screen", {})

    def test_offline(self):
        with patch("socket.socket", side_effect=AssertionError):
            data = reg.register(self.d)
            self.assertEqual(data["foundations"]["18826625"], "eligible")
            self.assertEqual(len(data["records"]), 4)
            reg.add(self.d, "example", ["1"])
            self.assertFalse(data["approved_for_ingestion"])

    def test_duplicate(self):
        reg.lit.checkpoint(self.d, "batch-extra", {"resultList": {"result": [article()]}})
        with self.assertRaises(ValueError):
            reg.register(self.d)

    def test_multiple_originals(self):
        reg.lit.checkpoint(self.d, "sleep", {})
        with self.assertRaises(ValueError):
            reg.collect(self.d)

    @patch.object(reg.lit, "build_opener")
    def test_add(self, opener):
        reply = opener.return_value.open.return_value.__enter__.return_value
        reply.status = 200
        reply.read.return_value = json.dumps({"resultList":{"result":[article("5")]}}).encode()
        with self.assertRaises(ValueError):
            reg.add(self.d, "trial", ["5", "6"])
        self.assertFalse(list(self.d.glob("batch-*")))
        reg.add(self.d, "trial", ["1", "5"])
        self.assertEqual(len(reg.register(self.d)["records"]), 5)

    @patch.object(reg.lit, "build_opener")
    def test_partial_resume(self, opener):
        reply = opener.return_value.open.return_value.__enter__.return_value
        reply.status = 200
        ids = ["5", "6"]
        for key in ids:
            reply.read.return_value = json.dumps(
                {"hitCount": 1, "resultList": {"result": [article(key)]}}).encode()
            reg.add(self.d, "trial", ids, recover=True)
        reg.add(self.d, "trial", ids, recover=True)
        self.assertEqual(reply.read.call_count, 2)
        self.assertEqual(len(reg.collect(self.d)[1]), 6)
        pending, = self.d.glob("pending-*.json")
        self.assertEqual(json.loads(pending.read_bytes())["missing"], ["6"])

    @patch.object(reg.lit, "build_opener")
    def test_empty_recovery(self, opener):
        reply = opener.return_value.open.return_value.__enter__.return_value
        reply.status = 200
        reply.read.return_value = b'{"hitCount":0,"resultList":{"result":[]}}'
        reg.add(self.d, "trial", ["5"], recover=True)
        self.assertFalse(list(self.d.glob("batch-*")))
        self.assertTrue(list(self.d.glob("pending-*")))

    @patch.object(reg.lit, "build_opener")
    def test_invalid_recovery(self, opener):
        reply = opener.return_value.open.return_value.__enter__.return_value
        reply.status = 200
        for keys, count in [(["5","5"], 2), (["7"], 1), (["5"], 2)]:
            reply.read.return_value = json.dumps(
                {"hitCount": count, "resultList": {"result": list(map(article, keys))}}).encode()
            with self.assertRaises(ValueError):
                reg.add(self.d, "trial", ["5","6"], recover=True)
        self.assertFalse(list(self.d.glob("batch-*")))

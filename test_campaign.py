import unittest
from tempfile import TemporaryDirectory
from unittest.mock import patch
from pathlib import Path

from tools import campaign as c


def sample(*ids):
    return dict(hitCount=len(ids), resultList=dict(result=[
        dict(source="MED", id=k) for k in ids]))


class Campaign(unittest.TestCase):
    def test_round_robin(self):
        self.assertEqual(c.queue([["1", "2", "3"], ["4", "2", "5"]], {"1"}, {"5"}),
                         ["4", "2", "3"])

    def test_invalid(self):
        for doc in [sample("1", "1"), sample("abc"), dict(sample("1"), hitCount=3),
                    dict(hitCount=1, resultList=dict(result=[dict(source="PMC", id="2")]))]:
            with self.assertRaises(ValueError):
                c.validate(doc)

    def test_sample(self):
        doc = sample(*map(str, range(1, 61)))
        doc["hitCount"] = 800
        self.assertEqual(len(c.validate(doc)), 60)

    @patch.object(c.time, "sleep")
    @patch.object(c, "search", return_value=sample("7"))
    def test_cache(self, search, sleep):
        with TemporaryDirectory() as d:
            p = Path(d).resolve()
            self.assertIsNone(c.snapshot(p, "oldest", False))
            for _ in range(2):
                self.assertEqual(c.snapshot(p, "oldest", True), ["7"])
            search.assert_called_once()
            next(p.glob("campaign-*")).write_bytes(b"{}")
            with self.assertRaises(ValueError):
                c.snapshot(p, "oldest", True)

    @patch.object(c.time, "sleep")
    def test_fetch(self, sleep):
        with TemporaryDirectory() as d, patch.object(c.registry, "collect",
                return_value=({}, {}, {}, {})), patch.object(c, "snapshot",
                side_effect=[list(map(str, range(1, 61))), ["61", "41141425"],
                             [], [], [], []]), patch.object(c.registry, "add") as add, \
                patch.object(c.registry, "register", return_value={"records": {}}):
            self.assertEqual(c.run(Path(d).resolve(), fetch=True), 2)
            self.assertEqual(add.call_count, 2)
            sent = [k for call in add.call_args_list for k in call.args[2]]
            self.assertEqual(sent[:3], ["1", "61", "2"])
            self.assertCountEqual(sent, map(str, range(1, 62)))

import unittest
from tools import discover as d
from tools.paths import catalogue, teaching_set


def record(text, trials=()):
    parts = catalogue.project([("abstract", text)], assess=True)
    parts[0]["_trials"] = list(trials)
    return dict(status="metadata_only", claim_review="pending",
                revision_flags=[], design_tags=[], sections=parts)


def sample():
    return {"101": record("Sleep and happiness."), "102": record("Sleep and grip strength.")}


class Discovery(unittest.TestCase):
    def test_unprompted(self):
        _, _, leads = d.discover(sample())
        self.assertEqual([x["path"] for x in leads], [("frailty", "sleep", "joy")])
        self.assertIn("sleep", leads[0]["question"])
        self.assertFalse(leads[0]["approved_for_inference"])
        self.assertIsNone(leads[0]["confidence"])

    def test_change(self):
        rows = sample()
        rows["101"] = record("Sleep and mitochondrial function.")
        self.assertEqual(d.discover(rows)[2][0]["path"], ("frailty", "sleep", "mitochondria"))

    def test_withdraw(self):
        self.assertFalse(d.discover(sample(), "101")[2])

    def test_direct(self):
        rows = dict(sample(), **{"103": record("Happiness and frailty.")})
        self.assertFalse(d.discover(rows)[2])

    def test_overlap(self):
        rows = {"101": record("Sleep and happiness. Sleep and frailty.")}
        self.assertFalse(d.discover(rows)[2])
        for row in (rows := sample()).values():
            row["sections"][0]["_trials"] = ["NCT00000001"]
        self.assertFalse(d.discover(rows)[2])

    def test_hold(self):
        rows = sample()
        rows["101"]["revision_flags"] = ["correction"]
        self.assertFalse(d.discover(rows)[2])

    def test_uncertainty(self):
        rows = sample()
        rows["101"] = record("No association between sleep and happiness.")
        self.assertFalse(d.discover(rows)[2])

    def test_stable(self):
        rows = dict(teaching_set())
        self.assertEqual(d.discover(rows)[2], d.discover(dict(reversed(rows.items())))[2])
        self.assertFalse(d.discover(rows, "25104777")[2])

    def test_empty(self):
        self.assertFalse(d.discover({})[2])

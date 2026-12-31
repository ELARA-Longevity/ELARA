import unittest
from tools.catalogue import project
from tools.flourishing import proposal, screen, tradeoff


def row(*texts):
    return dict(status="metadata_only", claim_review="pending", design_tags=[],
                revision_flags=[], sections=project(("body/" + str(i), s)
                                                    for i, s in enumerate(texts)))


class Flourishing(unittest.TestCase):
    def test_sections(self):
        r = row("joy", "mortality", "joyful survival", "placebo group cortisol")
        self.assertFalse(screen({"1": r})["pairs"])

    def test_unique(self):
        r = row("Prayer and cortisol", "PRAYER and cortisol")
        out = screen({"1": r})
        self.assertEqual(len(out["pairs"]["faith/physiology"]["1"]), 2)
        self.assertIsNone(out["truth_value"])
        self.assertFalse(out["approved_for_inference"])

    def test_gates(self):
        for change in [dict(status="notice_hold"), dict(revision_flags=["erratum"]),
                       dict(claim_review="suspended"), dict(design_tags=["notice"])]:
            r = row("life satisfaction and centenarians")
            r.update(change)
            self.assertEqual(screen({"1": r})["held_publications"], 1)
            self.assertFalse(screen({"1": r})["pairs"])

    def test_title(self):
        r = row("joy and sleep")
        r["sections"][0]["at"] = "title"
        self.assertFalse(screen({"1": r})["pairs"])

    def test_costs(self):
        self.assertEqual(tradeoff(dict(calm=4, joy=-2, burden=3), 1, 1, 2),
                         ["joy_loss", "excess_burden"])
        self.assertEqual(tradeoff(dict(calm=None, joy=-2, burden=0), 1, 1, 2),
                         ["joy_loss", "incomplete"])
        self.assertEqual(tradeoff(dict(calm=2, joy=-1, burden=2), 2, 1, 2),
                         ["within_preferences_only"])

    def test_limits(self):
        for bad in (True, 11, float("nan"), "text"):
            with self.assertRaises(ValueError):
                tradeoff(dict(calm=bad, joy=0, burden=0), 1, 1, 1)

    def test_modes(self):
        for mode in ("self_initiated", "researcher"):
            self.assertFalse(proposal(mode)["authorized_to_run"])
        with self.assertRaises(ValueError):
            proposal("assign")

    def test_placebo_comparator(self):
        r = row("Placebo inhaler, subjective improvement and forced expiratory volume")
        self.assertEqual(set(screen({"1": r})["pairs"]),
                         {"expectancy/experience", "expectancy/physiology"})

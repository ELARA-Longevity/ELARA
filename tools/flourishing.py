"""Public literature discovery and synthetic study planning. No participant input."""
from collections import Counter
from .review_sources import require

TERMS = {
    "flourishing": r"human flourishing|flourishing index|psychological flourishing",
    "wellbeing": r"well[ -]?being|quality of life|life satisfaction",
    "joy": r"enjoyment|joy|happiness|positive affect",
    "meaning": r"(?:meaning|purpose) in life|life purpose|sense of purpose",
    "agency": r"personal autonomy|self[ -]determination|perceived control",
    "connection": r"close relationships|social (?:connection|integration|ties)|belonging",
    "faith": r"religiosity|religious (?:participation|coping|attendance|beliefs?|practice|services?)|spirituality|prayer|faith",
    "expectancy": r"treatment expectations?|placebo (?:effects?|responses?|interventions?|inhalers?)|nocebo|mindsets?",
    "consciousness": r"consciousness|noetic|distant intention|nonlocal awareness",
    "experience": r"self[ -]reported|patient[ -]reported|perceived stress|subjective (?:improvement|response|symptoms?|outcomes?)|reported improvement",
    "physiology": r"cortisol|heart rate variability|blood pressure|hypertension|forced expiratory volume|FEV1|C[ -]reactive protein",
    "oldest": r"(?:super|semi-super)?centenarians?|nonagenarians?|exceptional longevity",
}
TOPICS = set(TERMS) - {"experience", "physiology", "oldest"}
CONTEXT = {"experience", "physiology", "oldest", "longevity", "activity",
           "sleep", "social", "frailty", "cognition"}


def screen(records):
    """One lead per PMID and pair, retaining every same-section locator."""
    hits = {}
    blocked = set()
    for key, row in records.items():
        for part in row["sections"]:
            if part["at"] == "title":
                continue
            tags = set(part["mentions"])
            pairs = [(a, b) for a in sorted(tags & TOPICS) for b in sorted(tags & CONTEXT)]
            if not pairs:
                continue
            if (row["claim_review"] != "pending" or row["revision_flags"]
                    or "notice" in row["design_tags"]
                    or row["status"] not in {"xml_review", "metadata_only", "eligible",
                                             "identifier_review", "rights_review"}):
                blocked.add(key)
                continue
            for a, b in pairs:
                hits.setdefault(a + "/" + b, {}).setdefault(key, []).append(
                    [part["at"], part["sha256"]])
    return dict(pairs=hits, held_publications=len(blocked), relation="co_mention",
                truth_value=None, approved_for_inference=False)


def report(result):
    counts = Counter({k: len(v) for k, v in result["pairs"].items()})
    print("Flourishing candidate PMIDs", len({p for group in result["pairs"].values()
                                              for p in group}),
          "held separately", result["held_publications"])
    for label in ("joy/longevity", "meaning/longevity", "faith/physiology",
                  "expectancy/experience", "expectancy/physiology", "wellbeing/oldest"):
        print(label, counts[label], *sorted(result["pairs"].get(label, {}))[:5])


def tradeoff(changes, minimum_gain, maximum_loss, maximum_burden):
    """Synthetic B minus A contrasts on 0–10 ratings. No statistical inference."""
    require(type(changes) is dict and set(changes) == {"calm", "joy", "burden"})
    require(all(type(x) is int and 0 <= x <= 10 for x in
                (minimum_gain, maximum_loss, maximum_burden)) and minimum_gain > 0)
    for x in changes.values():
        require(x is None or (type(x) is int and -10 <= x <= 10))
    flags = []
    if changes["joy"] is not None and changes["joy"] < -maximum_loss:
        flags.append("joy_loss")
    if changes["burden"] is not None and changes["burden"] > maximum_burden:
        flags.append("excess_burden")
    if None in changes.values():
        flags.append("incomplete")
    if changes["calm"] is not None and changes["calm"] < minimum_gain:
        flags.append("below_target")
    return flags or ["within_preferences_only"]


def proposal(mode):
    require(mode in ("self_initiated", "researcher"))
    return {
        "status": "draft_only", "mode": mode,
        "question": "Does a chosen reflection break change immediate calm versus quiet rest?",
        "A": "five minutes of quiet rest", "B": "five minutes of voluntary reflection",
        "primary": "Change in calm from before to immediately after, 0–10 rating",
        "secondary": "Enjoyment and burden separately after each session, 0–10",
        "design": ("Optional repeated paired days at the same time, random AB or BA per pair. "
                   "Check order and carryover. Compare within-pair changes for this person only."
                   if mode == "self_initiated" else
                   "Proposed parallel randomized groups. Obtain ethics review and consent, "
                   "predefine sample size, allocation concealment and intention-to-treat analysis."),
        "before_start": "Specify meaningful gain, acceptable losses, missing data and stopping rules.",
        "limits": "Stop freely for discomfort. Consider expectancy and reporting bias. "
                  "No physiological, survival or belief mechanism inferred.",
        "authorized_to_run": False,
    }


if __name__ == "__main__":
    import json
    for mode in ("self_initiated", "researcher"):
        print(json.dumps(proposal(mode), indent=2))
    print("Synthetic comparison", tradeoff(dict(calm=3, joy=-2, burden=1), 2, 1, 1))

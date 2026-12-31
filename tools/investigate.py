"""Two curated offline abstract comparisons. No live search or clinical advice."""
import argparse
from decimal import Decimal
from .revisions import propagate

SOURCES = {"life": ("24866862", "26305648"), "purpose": ("26630073", "42166433")}


def life():
    activity, education = Decimal("30.1"), Decimal("35.5")
    return [
        "Did the LIFE exercise programme preserve both mobility and cognition?",
        "One randomized trial (NCT01072500), two reports. Sedentary adults aged 70–89 at risk of mobility disability.",
        f"[1] Major mobility disability over 2.6 years: {activity}% with activity vs {education}% with health education.",
        f"Difference from rounded percentages: {education - activity} percentage points lower with activity.",
        "[2] At 24 months, the groups showed no statistically significant difference on the two main cognitive tests.",
        "The mobility finding stands. The cognitive comparison leaves uncertainty about smaller effects.",
        "Different endpoints from one trial cannot count as independent confirmations of a general benefit.",
        "Next question: would a longer follow-up change the cognitive comparison?",
    ]


def purpose():
    rr = Decimal("0.83")
    return [
        "Could a sense of purpose influence healthy longevity independently of conventional biological risk factors?",
        f"[1] Higher purpose and all-cause mortality: adjusted pooled relative risk {rr} (CI 0.75–0.91).",
        f"The association corresponds to {(1-rr)*100:.0f}% lower relative risk. It cannot tell us what changing purpose would do.",
        "[2] A Health and Retirement Study analysis examined sensitivity to baseline health.",
        "With objective health adjustment and exclusions for existing illness, later intervals included the null.",
        "Health may shape purpose, or it may reflect earlier effects of purpose. Timing matters.",
        "The studies address mortality. Years lived in good health remain a separate question.",
        "Next test: measure purpose, function and health repeatedly, including before major health changes.",
    ]


def compare(case, withhold=None):
    sources = SOURCES[case]
    if withhold is not None and withhold not in sources:
        raise ValueError("Unknown source for this case")
    deps = {"report/" + p: ["pmid/" + p] for p in sources}
    deps["comparison"] = list(deps)
    blocked = propagate({withhold: ["simulated_hold"]} if withhold else {}, deps)
    lines = ["Curated abstract review | source status is not refreshed online"]
    if blocked:
        lines.extend(["Simulated hold on PMID " + withhold, "Comparison suspended."])
    else:
        lines.extend(life() if case == "life" else purpose())
    for i, p in enumerate(sources, 1):
        state = "held" if "report/" + p in blocked else "available"
        lines.append(f"[{i}] {state} https://pubmed.ncbi.nlm.nih.gov/{p}/")
    lines.append("No pooling across reports. PLN confidence unassigned.")
    return "\n".join(lines)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("case", choices=SOURCES)
    parser.add_argument("--withhold")
    args = parser.parse_args()
    if args.withhold and args.withhold not in SOURCES[args.case]:
        parser.error("Select a PMID listed for this case")
    print(compare(args.case, args.withhold))

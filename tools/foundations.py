"""Map fixed research questions to existing citation receipts, entirely offline."""

import argparse
from collections import Counter
from pathlib import Path

from .batch import checkpoint, private_dir
from .literature import doi, load
from .review_sources import require

# Persistent public references. Curatorial choices are revisable, never rankings.
QUESTIONS = {
    "theory": "How do evolutionary hypotheses differ from observed morbidity?",
    "frameworks": "Which framework, edition and objections apply to this mechanism?",
    "function": "How do frailty definitions differ from individual risk markers?",
    "clocks": "What changed, how reliable was the measure and was survival measured?",
    "translation": "Which species, intervention, comparator and endpoint were tested?",
}
ANCHORS = {
    "theory": {
        "593350": "10.1038/270301a0",
        "7383070": "10.1056/nejm198007173030304",
    },
    "frameworks": {
        "23746838": "10.1016/j.cell.2013.05.039",
        "34271186": "10.1016/j.arr.2021.101407",
        "36599349": "10.1016/j.cell.2022.11.001",
        "40250404": "10.1016/j.cell.2025.03.011",
    },
    "function": {
        "11253156": "10.1093/gerona/56.3.m146",
        "18826625": "10.1186/1471-2318-8-24",
        "21205966": "10.1001/jama.2010.1923",
        "25982160": "10.1016/s0140-6736(14)62000-6",
    },
    "clocks": {
        "24138928": "10.1186/gb-2013-14-10-r115",
        "29676998": "10.18632/aging.101414",
        "30669119": "10.18632/aging.101684",
        "35029144": "10.7554/elife.73420",
        "36277076": "10.1038/s43587-022-00248-2",
        "37118425": "10.1038/s43587-022-00357-y",
        "38355974": "10.1038/s41591-023-02784-9",
    },
    "translation": {
        "19587680": "10.1038/nature08221",
        "20974732": "10.1093/gerona/glq178",
        "23900241": "10.1038/ncomms3192",
        "25540326": "10.1126/scitranslmed.3009892",
    },
}


def classify(row, expected, occurrences):
    if row is None:
        return "check_other_sources"
    if doi(row) != expected or occurrences[expected] != 1:
        return "identifier_hold"
    notices = row["notices"]
    require(isinstance(notices, list))
    if any(n["category"] != "comment" for n in notices):
        return "inspect_relationship"
    if notices:
        return "read_commentary"
    if row.get("status") == "xml_review" and row.get("body_locators"):
        return "review_passages"
    return "check_access"


def plan(folder):
    private_dir(folder)
    sources, rows = {}, {}
    for label in ("literature-v1", "citations-v2"):
        pin, data = load(folder, label)
        require(data["approved_for_ingestion"] is False)
        require(data["approved_for_distribution"] is False)
        require(not rows.keys() & data["records"].keys())
        rows.update(data["records"])
        sources[label] = pin
    occurrences = Counter(doi(row) for row in rows.values())
    records = {}
    for topic, pairs in ANCHORS.items():
        for pmid, expected in pairs.items():
            require(pmid not in records)
            row = rows.get(pmid)
            records[pmid] = {
                "topic": topic, "doi": expected,
                "next": classify(row, expected, occurrences),
                "xml_reported": bool(row and row.get("status") == "xml_review"),
                "claim_review": "pending", "rights_review": "pending",
            }
    return {"schema": 1, "inputs": sources, "questions": QUESTIONS, "records": records,
            "approved_for_ingestion": False, "approved_for_distribution": False}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("--save", action="store_true")
    args = parser.parse_args()
    try:
        folder = args.directory.absolute()
        result = plan(folder)
        if args.save:
            checkpoint(folder, "foundations", result)
        for topic in QUESTIONS:
            counts = Counter(x["next"] for x in result["records"].values()
                             if x["topic"] == topic)
            print(topic, dict(sorted(counts.items())))
        print("Two citation receipts only. Check other caches before acquisition.")
        print("No claim approvals, distribution or live updates.")
    except Exception as exc:
        parser.exit(1, f"Foundation check incomplete ({type(exc).__name__}).\n")


if __name__ == "__main__":
    main()

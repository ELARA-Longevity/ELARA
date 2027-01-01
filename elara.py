"""Offline evidence lookup with fixed citations. Python 3.10+."""

import argparse
import json
import re
from pathlib import Path
from statistics import mean

PROJECT = "ELARA — Evidence-Led Adaptive Rejuvenation Assistant"
CARDS = json.loads(
    Path(__file__).with_name("evidence.json").read_text(encoding="utf-8")
)
SKIP = {
    "a",
    "an",
    "and",
    "are",
    "can",
    "did",
    "do",
    "does",
    "for",
    "from",
    "how",
    "i",
    "in",
    "is",
    "it",
    "me",
    "my",
    "of",
    "on",
    "or",
    "the",
    "to",
    "was",
    "what",
    "were",
    "will",
    "with",
}


def terms(text):
    text = re.sub(r"\bn[ -]?of[ -]?(?:one|1)\b", "singlecase", text.casefold())
    text = re.sub(r"\bomega[ -]?3\b", "omega3", text)
    return set(re.findall(r"[a-z0-9]+", text)) - SKIP


def search(question):
    """Rank by matching topic and keyword tokens. Return only matching cards."""
    query = terms(question)
    hits = []
    for card in CARDS:
        labels = terms(" ".join([card["topic"], *card["keywords"]]))
        score = len(query & labels)
        if (
            score
            or card["pmid"] == question.strip()
            or card["doi"].lower() == question.strip().lower()
        ):
            hits.append((score, card))
    return [card for _, card in sorted(hits, key=lambda hit: -hit[0])]


def render(card):
    lines = [
        card["topic"],
        card["finding"],
        card["limit"],
        f"https://pubmed.ncbi.nlm.nih.gov/{card['pmid']}/  ·  {card['locator']}",
        f"https://doi.org/{card['doi']}",
    ]
    if "correction" in card:
        lines.append("Correction  " + card["correction"])
    return "\n".join(lines)


def sleep_example():
    """Two invented sequences of paired period means in minutes, for teaching."""
    pairs = {"A": [(30, 19), (26, 17), (28, 18)], "B": [(18, 28), (23, 31), (20, 32)]}
    changes = {
        person: [usual - comparison for usual, comparison in cycles]
        for person, cycles in pairs.items()
    }
    return changes


def demonstrate():
    print("Synthetic example · minutes to fall asleep")
    print(
        "Usual minus comparison. A positive difference means a shorter time to sleep."
    )
    changes = sleep_example()
    for person, values in changes.items():
        print(
            f"Person {person}  |  paired differences {values}  |  mean {mean(values):+g} min"
        )
    print(
        f"Equal-person mean {mean(map(mean, changes.values())):g} min. Opposite changes cancel."
    )
    print(
        "This arithmetic example omits uncertainty, sequence and carryover. No causal estimate or validated score."
    )
    print(render(search("multilevel")[0]))


def main():
    parser = argparse.ArgumentParser(description=f"{PROJECT} · {__doc__}")
    parser.add_argument("question", nargs="*")
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument(
        "--credits", action="store_true", help="show concept and framework credits"
    )
    modes.add_argument(
        "--demo", action="store_true", help="show a synthetic N-of-1 example"
    )
    args = parser.parse_args()
    if args.credits:
        if args.question:
            parser.error("--credits takes no question")
        print(Path(__file__).with_name("NOTICE").read_text(encoding="utf-8").strip())
        return
    print(PROJECT)
    print("Offline research preview · candidate summaries for review")
    if args.demo:
        demonstrate()
    elif args.question:
        hits = search(" ".join(args.question))
        print(
            "\n\n".join(map(render, hits))
            if hits
            else "No matching topic in this pack."
        )
    else:
        for card in CARDS:
            print(card["pmid"], card["topic"])


if __name__ == "__main__":
    import sys

    # Isolated mode ignores PYTHONUTF8. Keep redirected output portable.
    if not sys.stdout.isatty():
        sys.stdout.reconfigure(encoding="utf-8")

    main()

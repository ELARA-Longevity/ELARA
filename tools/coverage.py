"""Compare a local review batch with the research pack. Output aggregate counts only."""

import argparse
from collections import Counter
from pathlib import Path

from .review_sources import load_report, require, summarise


def compare(folder, cards):
    rows = load_report(folder)
    summarise(folder, rows)
    stats = Counter()
    for key, record in rows.items():
        stats[record["status"]] += 1
        meta = record["metadata"]
        notices = (meta.get("commentCorrectionList") or {}).get("commentCorrection", [])
        flags = [str(item.get("type", "")).casefold() for item in notices]
        if any(
            any(t in flag for t in ("retract", "concern", "correct", "erratum"))
            for flag in flags
        ):
            stats["notice_hold"] += 1
        if key in cards:
            card = cards[key]
            require(
                "doi" in card
                and card["doi"].casefold() == (meta.get("doi") or "").casefold()
            )
            stats["matched_identifiers"] += 1
            if flags:
                stats["matched_with_notices"] += 1
    stats["batch_only"] = len(rows) - stats["matched_identifiers"]
    stats["pack_only"] = len(cards) - stats["matched_identifiers"]
    return dict(sorted(stats.items()))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    folder = parser.parse_args().directory.absolute()
    from research import catalog

    try:
        print(compare(folder, catalog()))
    except (
        ValueError,
        KeyError,
        TypeError,
        RuntimeError,
        AttributeError,
        OSError,
        RecursionError,
    ):
        parser.exit(1, "Review mismatch. No records imported.\n")
    print("Local identifier comparison only. No records imported.")


if __name__ == "__main__":
    main()

"""One offline operator audit. No remote services, live agent access or writes by default."""

import argparse
from pathlib import Path

from .batch import checkpoint, prepare, totals
from .reference import clinical, directory, science
from .review_sources import require


def literature(report):
    data = prepare(report)
    counts = totals(data)
    for key, n in {
        "xml_review": 29, "metadata_only": 147, "body_paragraphs": 1625,
        "overlap": 13, "overlap_with_links": 7,
    }.items():
        require(counts[key] == n)
    records = data["records"]
    for pmid in ("29897866", "37118425"):
        require(records[pmid]["next"] == "resolve_notice")
    previous = {
        n["linked_pmid"] for n in records["29897866"]["notices"]
        if n["relation"].casefold() == "republished from"
    }
    require(previous == {"23432189", "29897867"})
    return data, counts


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--corpus", type=Path)
    p.add_argument("--report", type=Path)
    p.add_argument("--clinical", type=Path)
    p.add_argument("--upstream", type=Path)
    p.add_argument("--save-in", type=Path)
    args = p.parse_args()
    failed = False
    for name in ("corpus", "report", "clinical", "upstream"):
        path = getattr(args, name)
        if not path:
            print(name, "not supplied")
            failed = True
            continue
        try:
            path = path.absolute()
            if name == "corpus":
                counts, results = science(path)
                print("Geroscience", sum(counts.values()), "rows across", len(counts), "sources")
                print("Build 5 verified", sum(x["records"] for x in results), "records,",
                      len(results) * 2, "endpoint positions")
            elif name == "report":
                data, stats = literature(path)
                if args.save_in:
                    checkpoint(args.save_in.absolute(), "literature-v1", data)
                print("Receipt audit", stats)
            elif name == "clinical":
                counts = clinical(path)
                print("Clinical reference", sum(counts.values()), "entries across", len(counts), "sources")
            else:
                data = directory(path)
                if args.save_in:
                    checkpoint(args.save_in.absolute(), "reference-v1", data)
                print("Rebuilt reference subset", sum(
                    len(v["entries"]) for v in data["sources"].values()
                ), "directory entries")
        except Exception as exc:
            failed = True
            print(name, "check incomplete", type(exc).__name__)
    print("Review only. No publication or live changes.")
    if failed:
        raise SystemExit(1)


if __name__ == "__main__":
    main()

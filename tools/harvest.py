"""Resume licensed full-text acquisition via the PMC OAI-PMH service."""

import argparse
import os
from collections import Counter
from pathlib import Path

from . import literature as lit
from .foundations import ANCHORS
from .pmc import Reader
from .review_sources import require

SUPPLEMENT = {
    "18826625": ANCHORS["function"]["18826625"],
    "12806071": "10.1100/tsw.2001.58",
    "8126356": "10.1093/geronj/49.2.m85",
    "16129869": "10.1503/cmaj.050051",
    "24866862": "10.1001/jama.2014.5616",
    "17634321": "10.1093/gerona/62.7.738",
    "33977284": "10.1016/s2666-7568(21)00062-3",
    "30596641": "10.1371/journal.pmed.1002718",
}


def supplement(folder, existing):
    if not list(folder.glob("anchors-*.json")):
        return None, {}
    pin, data = lit.load(folder, "anchors")
    rows = {}
    for item in data["resultList"]["result"]:
        key = str(item["id"])
        require(key in SUPPLEMENT and item["source"] == "MED")
        require(key not in rows and key not in existing)
        require(lit.doi(item) == SUPPLEMENT[key])
        rows[key] = item
    return pin, rows


def index(folder, label, pin, rows, review, client):
    count = sum(x["status"] == "eligible" for x in review.values())
    print(label, "eligible including cache", count, flush=True)
    sha, totals, stopped = lit.build(folder, pin, rows, review, client)
    result = {"schema": 1, "source_sha256": pin, "index_sha256": sha,
              "approved_for_ingestion": False, "approved_for_distribution": False,
              "records": review, "counts": totals}
    lit.checkpoint(folder, label, result)
    print(label, totals, dict(sorted(Counter(
        x["status"] for x in review.values()).items())), flush=True)
    return stopped


def run(folder, client):
    pin, prior, rows = lit.inventory(folder)
    extra_pin, extra = supplement(folder, prior.keys() | rows.keys())
    missing = SUPPLEMENT.keys() - (prior.keys() | rows.keys() | extra.keys())
    print("New foundation DOI matches", len(extra), "missing", len(missing), flush=True)
    print("Distinct PubMed IDs", len(prior) + len(rows) + len(extra), flush=True)
    stopped = False
    if extra:
        review = dict(lit.routes({**prior, **rows}, extra))
        stopped = index(folder, "foundation-screen", extra_pin, extra, review, client)
    review = dict(lit.routes({**prior, **extra}, rows))
    stop = index(folder, "screening", pin, rows, review, False if stopped else client)
    if stopped or stop:
        print("Incomplete. Reuse the cache after the service or timing restriction clears.")
    print("Private review only. No approvals or live changes.")


def main():
    os.umask(0o077)
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("--fetch", action="store_true")
    args = parser.parse_args()
    try:
        run(args.directory.absolute(), Reader() if args.fetch else False)
    except Exception as exc:
        parser.exit(1, f"Harvest incomplete ({type(exc).__name__}). Preserve the cache.\n")


if __name__ == "__main__":
    main()

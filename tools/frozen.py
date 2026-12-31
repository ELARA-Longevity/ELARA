"""Recompute both animal benchmarks against a pinned, public-only JSONL snapshot."""

import argparse
import json
import re
from decimal import Decimal
from pathlib import Path

from .batch import unique
from .intervals import EXPECTED, verify
from .review_sources import digest, read, require

MANIFEST = "8c71c6ef9e09434328072409d4cbe90887ef4add88980de6ed209d417126acee"
SUITE = "0404451ecc8e5717de6ceba91c89b7362815f101f1cf4c110e420df84a2eb179"
# Digest of sorted [compound, species, min ID, max ID] lists in the acceptance table.
ENDPOINTS = "2b0457771dda781ab6de970f2de9f1b26f74e2af30e0aa4797c5a543ae73ad5b"


def decode(line):
    return json.loads(line, object_pairs_hook=unique, parse_float=Decimal)


def project(items):
    groups = {key: [] for key in EXPECTED}
    seen = set()
    labels = {}
    for item in items:
        meta = item["metadata"]
        if meta["source"] != "DrugAge":
            continue
        require(meta["source_version"] == "Build 5")
        key = item["id"]
        require(re.fullmatch("elara-drugage-b5-[0-9a-f]{24}", key) and key not in seen)
        seen.add(key)
        label = meta.get("field_compound_name", "")
        compound = label.strip().casefold()
        if compound not in groups:
            continue
        require(labels.setdefault(compound, label) == label)
        value = str(meta["field_avg_lifespan_change_percent"]).strip()
        require(re.fullmatch(r"[+-]?[0-9]+(?:\.[0-9]+)?", value))
        groups[compound].append({
            "id": key, "build": "DrugAge 5", "compound": compound,
            "species": meta["field_species"], "average_lifespan_change_pct": value,
        })
    return groups, len(seen)


def validate(groups):
    require(groups.keys() == EXPECTED.keys())
    ids, results = [], []
    for compound, rows in groups.items():
        for species, group in sorted(verify(rows, compound).items()):
            n, low, high, left, right = group
            require(len(left) == len(right) == 1)
            ids.append([compound, species, left[0], right[0]])
            results.append({
                "compound": compound, "species": species, "records": n,
                "low_pct": str(low), "high_pct": str(high),
                "span_pp": str(high - low), "min_id": left[0], "max_id": right[0],
            })
    require(digest(json.dumps(sorted(ids)).encode()) == ENDPOINTS)
    return results


def reproduce(manifest, corpus):
    meta = json.loads(read(manifest), object_pairs_hook=unique)
    canonical = json.dumps(meta, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    require(digest(canonical.encode()) == MANIFEST)
    require(meta["dataset"] == "DrugAge Build 5" and meta["suite_sha256"] == SUITE)
    require(corpus.resolve() == corpus and corpus.is_file())
    require(0 < corpus.stat().st_size <= 256_000_000)
    raw = corpus.read_bytes()
    require(digest(raw) == meta["corpus_sha256"])
    groups, count = project(decode(line) for line in raw.splitlines() if line.strip())
    return count, validate(groups)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("manifest", type=Path)
    parser.add_argument("corpus", type=Path)
    parser.add_argument("--show-ids", action="store_true")
    args = parser.parse_args()
    try:
        count, rows = reproduce(args.manifest.absolute(), args.corpus.absolute())
    except Exception as exc:
        parser.exit(1, f"Frozen comparison stopped ({type(exc).__name__}).\n")
    print("DrugAge Build 5 rows in snapshot", count)
    for row in rows:
        if not args.show_ids:
            del row["min_id"], row["max_id"]
        print(json.dumps(row))
    print("Counts, extrema and endpoint identities matched for both compounds.")
    print("Animal records can share a study. No pooled estimate or human benefit follows.")


if __name__ == "__main__":
    main()

"""Summarise Europe PMC access and notice metadata offline without listing citations."""

import argparse
import hashlib
import json
import re
from collections import Counter
from pathlib import Path

MAX_BYTES = 24_000_000
CC_BY = re.compile(
    r"https?://creativecommons\.org/licenses/by/[0-9]+\.[0-9]+/?", re.IGNORECASE
)


def require(ok):
    if not ok:
        raise ValueError("Invalid review data")


def read(path):
    require(
        path.resolve() == path and path.is_file() and path.stat().st_size <= MAX_BYTES
    )
    return path.read_bytes()


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def load_report(folder):
    require(folder.is_absolute() and folder.resolve() == folder and folder.is_dir())
    report = max(folder.glob("review-*.json"), key=lambda p: p.lstat().st_mtime_ns)
    raw = read(report)
    require(report.stem == "review-" + digest(raw))
    data = json.loads(raw)
    require(
        data["approved_for_ingestion"] is False
        and data["approved_for_distribution"] is False
    )
    return data["records"]


def rights_hint(value):
    label = " ".join((value or "").lower().split())
    if not label:
        return "unspecified"
    if label in {
        "cc by",
        "cc by-nc",
        "cc by-nc-nd",
        "cc by-nc-sa",
        "cc by-nd",
        "cc by-sa",
        "cc0",
        "cc zero",
    }:
        return label.upper()
    return "other"


def verify_xml(folder, meta, proof):
    pmc = meta["pmcid"]
    require(re.fullmatch(r"PMC[0-9]+", pmc))
    require(json.loads(read(folder / (pmc + ".json"))) == proof)
    require(digest(read(folder / (pmc + ".xml"))) == proof["sha256"])
    links = proof["license_links"]
    require(isinstance(links, list))
    return (
        "BY links only"
        if links and all(CC_BY.fullmatch(x) for x in links)
        else "manual licence check"
    )


def summarise(folder, rows):
    groups = Counter()
    access = Counter()
    notices = Counter()
    corrections = Counter()
    seen = set()
    for key, record in rows.items():
        status = record["status"]
        require(status in {"xml_review", "metadata_only"})
        meta = record["metadata"]
        require(str(meta["id"]) == key and meta["source"] == "MED")
        linked = (meta.get("commentCorrectionList") or {}).get("commentCorrection", [])
        require(isinstance(linked, list))
        types = {str(item.get("type", "")).lower() for item in linked}
        correction = any("erratum" in t or "correct" in t for t in types)
        caution = any("retrac" in t or "concern" in t for t in types)
        if status == "xml_review":
            group = verify_xml(folder, meta, record["proof"])
            require(meta["pmcid"] not in seen)
            seen.add(meta["pmcid"])
            if linked:
                notices["XML with notices"] += 1
            if linked and not correction:
                notices["XML with notices but no correction flag"] += 1
        elif meta.get("pmcid"):
            group = "metadata with PMC ID"
            oa = {"Y": "yes", "N": "no"}.get(meta.get("isOpenAccess"), "unknown")
            access[f"OA {oa} / {rights_hint(meta.get('license'))}"] += 1
        else:
            group = "metadata without PMC ID"
        groups[group] += 1
        if correction:
            corrections[group] += 1
        if caution:
            notices["retraction or concern flags"] += 1
    return {
        "Records": groups,
        "Correction flags by group": corrections,
        "Notice checks": notices,
        "PMC metadata candidates": access,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    folder = parser.parse_args().directory.absolute()
    try:
        results = summarise(folder, load_report(folder))
    except (
        ValueError,
        TypeError,
        KeyError,
        OSError,
        AttributeError,
        RuntimeError,
        RecursionError,
    ):
        parser.exit(
            1, "Source review stopped. Check the review file, receipts and XML.\n"
        )
    for title, counts in results.items():
        print(title, dict(sorted(counts.items())))
    print("Offline review only. No permissions inferred.")


if __name__ == "__main__":
    main()

"""Offline receipt-to-review queue. No ingest or publication operation."""

import argparse
import json
import os
import re
import tempfile
from collections import Counter
from pathlib import Path

from research import catalog
from .private_storage import private
from .index_literature import passages, rights_signal
from .review_sources import digest, read, require, rights_hint, summarise, verify_xml

# SHA-256 of sorted JSON mapping PMID to lowercase DOI, 173 references + 3 methods.
PAIR_SET = "5a55a522c26ad3ed504a82e0b7281762ca953cb96d96e973dfff29aa5f93ca13"
ROOT = Path(__file__).resolve().parents[1]


def unique(items):
    obj = dict(items)
    require(len(obj) == len(items))
    return obj


def private_dir(folder):
    require(folder.is_dir() and folder.resolve() == folder)
    require(os.name != "nt" or private(folder))
    require(not folder.is_relative_to(ROOT))
    require(not any((d / ".git").exists() for d in (folder, *folder.parents)))


def checkpoint(folder, label, data):
    """Content-addressed atomic create. Never follow a symlink or replace a file."""
    private_dir(folder)
    require(re.fullmatch("[a-z0-9-]+", label))
    raw = (json.dumps(data, sort_keys=True, ensure_ascii=False) + "\n").encode()
    target = folder / f"{label}-{digest(raw)}.json"
    with tempfile.NamedTemporaryFile(dir=folder) as tmp:
        require(private(Path(tmp.name)))
        tmp.write(raw)
        tmp.flush()
        os.fsync(tmp.fileno())
        try:
            os.link(tmp.name, target)
        except FileExistsError:
            require(private(target))
            require(read(target) == raw)
    return target


def notice_list(meta):
    linked = (meta.get("commentCorrectionList") or {}).get("commentCorrection", [])
    require(type(linked) is list)
    results = []
    for item in linked:
        kind = item.get("type") or ""
        require(type(kind) is str)
        key = re.sub("[^a-z]", "", kind.casefold())
        if any(w in key for w in ("retract", "concern", "withdraw")):
            category = "integrity"
        elif any(w in key for w in ("errat", "correct", "republ", "updat")):
            category = "version"
        elif key in ("commenton", "commentin", "comment"):
            category = "comment"
        else:
            category = "unclassified"
        other = str(item.get("id", ""))
        # Keep the original relationship direction in the operator-only queue.
        results.append({
            "category": category, "relation": kind[:100],
            "linked_pmid": other if item.get("source") == "MED"
            and re.fullmatch("[0-9]{1,10}", other) else None,
        })
    return results


def entry(folder, row, card):
    meta = row["metadata"]
    doi = meta["doi"].casefold()
    require(card is None or doi == card["doi"].casefold())
    notices = notice_list(meta)
    categories = {n["category"] for n in notices}
    pmc = meta.get("pmcid")
    if pmc:
        require(re.fullmatch("PMC[0-9]+", pmc))
    signal = rights_hint(meta.get("license"))
    proof = {}
    if row["status"] == "xml_review":
        proof = row["proof"]
        signal = verify_xml(folder, meta, proof)
        raw = read(folder / (pmc + ".xml"))
        require(digest(raw) == proof["sha256"])
        locators = [
            [number, ident, digest(text.encode())]
            for number, ident, text in passages(raw, meta)
        ]
        route = "review_passages" if locators else "inspect_layout"
    else:
        locators = []
        if pmc:
            signal = rights_signal(folder, meta) + " / " + signal
        route = "check_pmc_access" if pmc else "check_publisher"
    if categories - {"comment"}:
        route = "resolve_notice"
    elif notices:
        route = "read_commentary"
    return {
        "doi": doi, "pmcid": pmc, "matched": card is not None,
        "known_correction": card.get("correction") if card else None,
        "notices": notices, "next": route, "status": row["status"],
        "rights_signal": signal, "license_links": proof.get("license_links", []),
        "xml_sha256": proof.get("sha256"), "body_locators": locators,
        "rights_review": "pending", "claim_review": "pending",
        "elara_significance": None,
    }


def prepare(report):
    raw = read(report)
    require(report.name == "review-" + digest(raw) + ".json")
    obj = json.loads(raw, object_pairs_hook=unique)
    require(obj["approved_for_ingestion"] is False)
    require(obj["approved_for_distribution"] is False)
    rows = obj["records"]
    pairs = {p: r["metadata"]["doi"].casefold() for p, r in rows.items()}
    require(digest(json.dumps(pairs, sort_keys=True).encode()) == PAIR_SET)
    summarise(report.parent, rows)
    cards = catalog()
    records = {p: entry(report.parent, r, cards.get(p)) for p, r in rows.items()}
    return {
        "schema": 1, "report_sha256": digest(raw), "pairs_sha256": PAIR_SET,
        "approved_for_ingestion": False, "approved_for_distribution": False,
        "records": records,
    }


def totals(queue):
    stats = Counter()
    for row in queue["records"].values():
        stats[row["status"]] += 1
        stats["body_paragraphs"] += len(row["body_locators"])
        stats[row["next"]] += 1
        if row["matched"]:
            stats["overlap"] += 1
            if row["notices"]:
                stats["overlap_with_links"] += 1
            stats["overlap_" + row["next"]] += 1
    return dict(sorted(stats.items()))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("report", type=Path)
    parser.add_argument("--save-in", type=Path)
    args = parser.parse_args()
    try:
        queue = prepare(args.report.absolute())
        if args.save_in:
            checkpoint(args.save_in.absolute(), "literature-v1", queue)
        print(totals(queue))
        print("Private review. No records admitted or distributed.")
    except Exception as exc:
        parser.exit(1, f"Batch stopped ({type(exc).__name__}).\n")


if __name__ == "__main__":
    main()

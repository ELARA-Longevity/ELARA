"""Private citation registry. Offline unless --add is requested."""
import argparse
import json
import os
import re
from collections import Counter
from pathlib import Path
from urllib.parse import urlencode

from . import literature as lit
from .revisions import analyze, impact
from .foundations import ANCHORS, classify

LABEL = re.compile(r"[a-z][a-z0-9]{0,30}")


def collect(folder):
    lit.private_dir(folder)
    sources, rows, owners, pages = {}, {}, {}, {}
    def insert(label, key, row):
        lit.require(lit.PUBLIC_ID.fullmatch(key) and key not in owners)
        owners[key] = label
        rows[key] = row

    for label in ("literature-v1", "citations-v2"):
        sources[label], doc = lit.load(folder, label)
        for flag in ("approved_for_ingestion", "approved_for_distribution"):
            lit.require(doc[flag] is False)
        for key, row in doc["records"].items():
            insert(label, key, row)
    labels = {"aging", "anchors", "social", "sleep"}
    for path in folder.glob("batch-*.json"):
        match = re.fullmatch(r"batch-([a-z][a-z0-9]{0,30})-[a-f0-9]{64}.json", path.name)
        if match:
            labels.add("batch-" + match[1])
    for label in sorted(labels):
        sources[label], doc = lit.load(folder, label, 96_000_000)
        items = doc["resultList"]["result"]
        lit.require(0 < len(items) <= 1000)
        for row in items:
            key = str(row["id"])
            lit.require(row["source"] == "MED")
            insert(label, key, row)
            pages[key] = row
    return sources, rows, owners, pages


def register(folder):
    sources, rows, owners, pages = collect(folder)
    prior = {k: v for k, v in rows.items() if k not in pages}
    routes = dict(lit.routes(prior, pages))
    counts = Counter(lit.doi(v) for v in rows.values())
    goals = {k: v for group in ANCHORS.values() for k, v in group.items()}
    actions, records = {}, {}
    for key, row in rows.items():
        info = routes.get(key, row)
        status = info.get("status", "citation_only")
        if status == "eligible":
            cache = folder / ("xml-" + sources[owners[key]])
            if cache.exists():
                lit.private_dir(cache)
                if lit.retrieve(cache, row, info, False):
                    status = "xml_review"
        records[key] = {"batch": owners[key], "doi": lit.doi(row), "status": status,
                        "claim_review": "pending", "rights_review": "pending"}
    for key, expected in goals.items():
        info = routes.get(key, prior.get(key))
        action = classify(info, expected, counts)
        if key in routes and action == "check_access":
            action = records[key]["status"]
            if action == "xml_review":
                action = "verify_passages"
        actions[key] = action
    audit = analyze(rows, pages)
    audit["suspended"] = impact(audit)
    for key, item in records.items():
        item["revision_flags"] = audit["flags"].get(key, [])
        if set(item["revision_flags"]) & {"exclude_retracted", "notice_only"}:
            item["claim_review"] = "excluded"
        elif set(item["revision_flags"]) - {"check_shared_version", "read_commentary"}:
            item["claim_review"] = "suspended"
        if key in actions and item["claim_review"] != "pending":
            actions[key] = item["claim_review"]
    doc = {"schema": 2, "revision_audit": audit, "inputs": sources, "records": records, "foundations": actions,
           "approved_for_ingestion": False, "approved_for_distribution": False}
    lit.checkpoint(folder, "registry", doc)
    corrections = [r for r in audit["relations"] if r["event"] == "correction"
                   and owners.get(r["linked"]) == "batch-corrections"]
    print("Correction batch reciprocal", sum(r["reciprocal"] for r in corrections),
          "originals", len({r["original"] for r in corrections}))
    print("Missing linked IDs", len(audit["missing_ids"]), "all batches")
    print("Retraction exclusions", sorted(k for k, v in audit["flags"].items()
                                          if "exclude_retracted" in v))
    print("Suspended review nodes", dict(Counter(
        k.split("/")[0] for k in audit["suspended"])))
    print("Distinct PMIDs", len(rows), "batches", len(sources))
    for label in sources:
        print(label, dict(Counter(r["status"] for r in records.values() if r["batch"] == label)))
    print("Foundation review", dict(Counter(actions.values())))
    print("XML includes prior receipt counts. Eligible means uncached. No approvals.")
    return doc


def add(folder, name, ids, *, recover=False):
    lit.require(LABEL.fullmatch(name) and 0 < len(ids) <= 60)
    lit.require(all(lit.PUBLIC_ID.fullmatch(x) for x in ids))
    sources, rows, _, _ = collect(folder)
    label = "batch-" + name
    wanted = sorted(set(ids) - rows.keys())
    if not wanted:
        print("All requested IDs already present.")
        return
    if recover and label in sources:
        label = "batch-retry" + lit.digest(",".join(wanted).encode())[:24]
    lit.require(label not in sources)
    terms = " OR ".join("EXT_ID:" + x for x in wanted)
    url = lit.API + "search?" + urlencode(dict(query="SRC:MED AND (" + terms + ")",
                                                resultType="core", format="json", pageSize=60))
    with lit.build_opener(lit.NoRedirect).open(url, timeout=45) as reply:
        lit.require(reply.status == 200)
        raw = reply.read(lit.MAX_BYTES + 1)
    lit.require(len(raw) <= lit.MAX_BYTES)
    data = json.loads(raw, object_pairs_hook=lit.unique)
    items = data["resultList"]["result"]
    lit.require(all(x["source"] == "MED" for x in items))
    lit.require(type(items) is list)
    found = [str(x["id"]) for x in items]
    lit.require(len(set(found)) == len(found) and set(found) <= set(wanted))
    missing = sorted(set(wanted) - set(found))
    if missing:
        lit.require(recover)
        lit.require(type(data.get("hitCount")) is int and data["hitCount"] == len(items))
        lit.checkpoint(folder, "pending", dict(
            requested=wanted, missing=missing, received=sorted(found),
            label=label, response_sha256=lit.digest(raw),
            approved_for_ingestion=False, approved_for_distribution=False))
        print("Missing from response", *missing)
        if not found:
            return
    print("Receipt label", label)
    lit.save(folder / (label + "-" + lit.digest(raw) + ".json"), raw)
    print("New citations", len(items), "abstracts", sum(bool(x.get("abstractText")) for x in items))


def main():
    os.umask(0o077)
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--recover", nargs="+", metavar="LABEL_OR_PMID")
    group.add_argument("--add", nargs="+", metavar="LABEL_OR_PMID")
    args = parser.parse_args()
    try:
        folder = args.folder.absolute()
        if args.add:
            add(folder, args.add[0], args.add[1:])
        if args.recover:
            add(folder, args.recover[0], args.recover[1:], recover=True)
        register(folder)
    except Exception as exc:
        parser.exit(1, f"Registry incomplete ({type(exc).__name__}). Preserve source files.\n")


if __name__ == "__main__":
    main()

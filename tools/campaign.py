"""Bounded Europe PMC discovery. Fixed public queries only."""
import argparse
import json
import os
import re
import time
from itertools import zip_longest
from pathlib import Path
from urllib.parse import urlencode
from urllib.error import HTTPError

from .private_storage import private
from . import registry
from .registry import lit
from .review_sources import require

TOPICS = {
    "oldest": '("centenarians" OR "nonagenarians") AND ("cognition" OR "quality of life")',
    "purpose": '("purpose in life" OR "life satisfaction") AND ("mortality" OR "healthspan")',
    "context": '("religious coping" OR "spirituality") AND ("cortisol" OR "blood pressure")',
    "expectation": '("placebo effect" OR "treatment expectations") AND ("subjective" OR "objective")',
    "methods": '("n-of-1 trials" OR "single patient trials") AND ("randomized" OR "guidelines")',
    "privacy": '("federated learning" OR "differential privacy") AND "health" AND "review"',
}
EXTENDED = {
    "blockchain": '("blockchain" OR "distributed ledger") AND ("consent" OR "provenance" OR "health records")',
    "quantum": '("quantum computing" OR "quantum simulation") AND ("medicine" OR "healthcare" OR "drug discovery")',
    "history": '("history of medicine" OR "medical history of") AND ("aging" OR "ageing" OR "public health")',
    "causality": '("causal inference" OR "target trial emulation") AND ("aging" OR "longevity")',
    "equity": '("social determinants" OR "health inequalities") AND ("healthy ageing" OR "healthy aging")',
    "replication": '("reproducibility" OR "replication crisis") AND ("biomedicine" OR "psychology")',
}
LIMIT = 60


def query(topic):
    return "SRC:MED AND (" + re.sub('"[^"]+"', lambda m: "TITLE_ABS:" + m[0], (TOPICS | EXTENDED)[topic]) + ")"


def search(q):
    url = lit.API + "search?" + urlencode(dict(query=q, resultType="idlist",
                                                format="json", pageSize=LIMIT))
    with lit.build_opener(lit.NoRedirect).open(url, timeout=45) as reply:
        require(reply.status == 200)
        raw = reply.read(1_000_001)
    require(len(raw) <= 1_000_000)
    return json.loads(raw, object_pairs_hook=lit.unique)


def validate(doc):
    count = doc["hitCount"]
    rows = doc["resultList"]["result"]
    require(type(count) is int and count >= 0 and type(rows) is list)
    require(len(rows) == min(count, LIMIT))
    ids = []
    for row in rows:
        require(row["source"] == "MED" and type(row["id"]) is str
                and lit.PUBLIC_ID.fullmatch(row["id"]) and row["id"] not in ids)
        ids.append(row["id"])
    return ids


def snapshot(folder, topic, discover):
    q = query(topic)
    label = "campaign-" + lit.digest(q.encode())[:24]
    if not list(folder.glob(label + "-*.json")):
        if not discover:
            return None
        time.sleep(1)
        doc = search(q)
        validate(doc)
        lit.checkpoint(folder, label, dict(query=q, response=doc,
                                          approved_for_ingestion=False))
    _, saved = lit.load(folder, label)
    require(saved["query"] == q and saved["approved_for_ingestion"] is False)
    doc = saved["response"]
    ids = validate(doc)
    print(topic, "hits", doc["hitCount"], "sample", len(ids))
    return ids


def queue(groups, known, excluded):
    ordered = dict.fromkeys(k for row in zip_longest(*groups) for k in row if k)
    return [k for k in ordered if k not in known and k not in excluded]


def run(folder, discover=False, fetch=False, extended=False):
    lit.private_dir(folder)
    require(private(folder) and not (discover and fetch))
    _, known, _, pages = registry.collect(folder)
    audit = registry.analyze(known, pages)
    excluded = {k for k, flags in audit["flags"].items() if "exclude_retracted" in flags}
    groups = [snapshot(folder, t, discover) for t in (EXTENDED if extended else TOPICS)]
    if None in groups:
        print("Missing snapshots. Run --discover before --fetch.")
        return 1
    wanted = queue(groups, known, excluded)
    print("Distinct sampled", len(set().union(*groups)), "queued", len(wanted))
    if fetch:
        for i in range(0, len(wanted), LIMIT):
            chunk = wanted[i:i + LIMIT]
            name = "scan" + lit.digest(",".join(chunk).encode())[:24]
            time.sleep(1)
            registry.add(folder, name, chunk, recover=True)
        doc = registry.register(folder)
        pending = set(wanted) - doc["records"].keys()
        print("Added", len(wanted) - len(pending), "unresolved", len(pending))
        if pending:
            return 2
    return 0


if __name__ == "__main__":
    os.umask(0o077)
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("--extended", action="store_true")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--discover", action="store_true")
    mode.add_argument("--fetch", action="store_true")
    args = parser.parse_args()
    try:
        raise SystemExit(run(args.folder.absolute(), args.discover, args.fetch, args.extended))
    except HTTPError as exc:
        parser.exit(1, f"HTTP {exc.code}. Paused. Preserve receipts.\n")
    except Exception as exc:
        parser.exit(1, f"Campaign stopped ({type(exc).__name__}). Preserve receipts.\n")

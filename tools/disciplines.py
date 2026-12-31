"""Private, fixed-list bibliographic acquisition. No agent interface."""
import argparse
from collections import Counter
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import re
import time
from urllib.parse import urlencode
from urllib.request import Request
import xml.etree.ElementTree as ET

from . import literature as lit
from .registry import collect

ARXIV = {
    "learning": "1706.03762 2108.07258 2203.02155 2005.11401",
    "evaluation": "1706.04599 1702.08608 1705.07874 1911.01547",
    "governance": "1803.09010 1810.03993 1606.06565 1805.00899",
    "distributed": "1602.05629 1912.04977",
    "quantum": "1801.00862",
}
DOIS = {
    "governance": "10.1257/aer.100.3.641",
    "causality": "10.1145/3241036",
    "ethics": "10.1007/s11023-018-9482-5",
    "blockchain": "10.1145/3316481",
    "judgment": "10.1126/science.185.4157.1124",
    "mortality": "10.1098/rstl.1825.0026",
    "diet": "10.1093/jn/10.1.63",
    "evolution": "10.1111/j.1558-5646.1957.tb02911.x",
}
IDS = {i: topic for topic, line in ARXIV.items() for i in line.split()}
ATOM = "{http://www.w3.org/2005/Atom}"
LIMIT = 4000000


def sources():
    yield "arxiv", "https://export.arxiv.org/api/query?" + urlencode(
        {"id_list": ",".join(IDS), "max_results": len(IDS)})
    for label, doi in DOIS.items():
        yield label, "https://api.crossref.org/works/" + doi


def parse(label, raw):
    lit.require(0 < len(raw) <= LIMIT)
    if label != "arxiv":
        data = json.loads(raw, object_pairs_hook=lit.unique)
        row = data["message"]
        lit.require(data["status"] == "ok" and row["DOI"].lower() == DOIS[label])
        lit.require(isinstance(row.get("title"), list) and row["title"][0].strip())
        return {DOIS[label]: {"domain": label, "doi": DOIS[label],
                              "has_abstract": bool(row.get("abstract"))}}
    lit.require(b"<!DOCTYPE" not in raw and b"<!ENTITY" not in raw and b"\x00" not in raw)
    feed = ET.fromstring(raw)
    lit.require(feed.tag == ATOM + "feed")
    out = {}
    for item in feed.findall(ATOM + "entry"):
        match = re.fullmatch(r"https?://arxiv.org/abs/([0-9]{4}\.[0-9]{5})v([1-9][0-9]*)",
                             item.findtext(ATOM + "id", "").strip())
        lit.require(match and item.findtext(ATOM + "title", "").strip())
        key, version = match.groups()
        lit.require(key in IDS and key not in out)
        out[key] = {"domain": IDS[key], "version": version,
                    "doi": item.findtext("{http://arxiv.org/schemas/atom}doi", "").strip().lower(),
                    "has_abstract": bool(item.findtext(ATOM + "summary", "").strip())}
    lit.require(set(out) == set(IDS))
    return out


def fetch(url):
    lit.require(url in dict(sources()).values())
    time.sleep(3.1)
    req = Request(url, headers={"User-Agent": "ELARA-Bibliography/1.0"})
    with lit.build_opener(lit.NoRedirect).open(req, timeout=45) as reply:
        lit.require(reply.status == 200)
        return reply.read(LIMIT + 1)


def run(folder, online=False):
    _, rows, owners, pages = collect(folder)
    known = {lit.doi(row) for row in rows.values()} - {""}
    psych = [v for k, v in pages.items() if owners[k] == "batch-psychology"]
    print("Psychology", len(psych), "without DOI", sum(not lit.doi(x) for x in psych),
          "without usable PMCID", sum(not re.fullmatch(r"PMC[1-9][0-9]{0,10}",
                                                     x.get("pmcid") or "") for x in psych))
    records, pins, errors = {}, {}, {}
    stopped = set()
    for label, url in sources():
        host = "arxiv" if label == "arxiv" else "crossref"
        if host == "crossref" and DOIS[label] in known:
            print(label, "already in PMID registry")
            continue
        prefix = "external-" + label
        if list(folder.glob(prefix + "-*.json")):
            pin, receipt = lit.load(folder, prefix)
            raw = receipt["response"].encode()
            lit.require(receipt["url"] == url and receipt["sha256"] == lit.digest(raw))
            result = parse(label, raw)
        else:
            if not online or host in stopped:
                errors[label] = "pending"
                continue
            try:
                raw = fetch(url)
                result = parse(label, raw)
                response = raw.decode("utf-8")
            except Exception as exc:
                errors[label] = type(exc).__name__
                print(label, type(exc).__name__, getattr(exc, "code", ""), flush=True)
                if getattr(exc, "code", None) != 404:
                    stopped.add(host)
                continue
            path = lit.checkpoint(folder, prefix, {"response": response, "url": url,
                "sha256": lit.digest(raw), "retrieved": datetime.now(timezone.utc).isoformat(),
                "approved_for_ingestion": False, "approved_for_distribution": False})
            pin = path.stem.split("-")[-1]
        pins[label] = pin
        records.update(result)
    counts = Counter(v["doi"] for v in records.values() if v["doi"])
    for row in records.values():
        key = row["doi"]
        row["possible_overlap"] = key in known or counts[key] > 1
        row["status"] = "metadata_review"
    lit.checkpoint(folder, "interdisciplinary", {"records": records, "inputs": pins,
        "unresolved": errors, "approved_for_ingestion": False, "approved_for_distribution": False})
    print("External records", len(records), "abstract fields", sum(
        v["has_abstract"] for v in records.values()), "possible DOI overlaps", sum(
        v["possible_overlap"] for v in records.values()))
    print("Unresolved requests", len(errors), "PMID registry unchanged", len(rows))
    return not errors


def main():
    os.umask(0o077)
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("--fetch", action="store_true")
    args = parser.parse_args()
    try:
        complete = run(args.directory.absolute(), args.fetch)
    except Exception as exc:
        parser.exit(1, f"Review stopped ({type(exc).__name__}). Preserve cache.\n")
    if not complete:
        parser.exit(2, "Incomplete. Keep verified receipts. Check service status before retry.\n")


if __name__ == "__main__":
    main()

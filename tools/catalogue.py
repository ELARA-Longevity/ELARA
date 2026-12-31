"""Offline discovery only. Index typed mentions, never instructions or claims."""
import argparse
from collections import Counter
import json
import os
from pathlib import Path
import re
import xml.etree.ElementTree as ET

from . import flourishing, appraisal
from . import disciplines as ext, literature as lit, registry
from .index_literature import passages
from .reference import register
from .review_sources import digest, read, require

TERMS = {
    **flourishing.TERMS,
    "history": r"history of medicine|medical historiography|history of public health",
    "causality": r"causal inference|target trial emulation",
    "equity": r"social determinants|health inequalities",
    "replication": r"reproducibility|replication crisis",
    "activity": r"physical activity|exercise|aerobic training|resistance training|walking",
    "mitochondria": r"mitochondri(?:a|on|al)|oxidative phosphorylation",
    "cognition": r"cogniti\w*|memory|dementia|alzheimer\w*",
    "longevity": r"longevity|lifespan|life span|survival|mortality|healthspan",
    "sleep": r"sleep|circadian|insomnia",
    "social": r"social isolation|loneliness|social support",
    "frailty": r"frail(?:ty)?|grip strength|gait speed",
    "rapamycin": r"rapamycin|sirolimus",
    "metformin": r"metformin",
    "gene": r"FOXO3A?|APOE|SIRT1|MTOR|TP53",
    "human": r"human[s]?|participants|patients",
    "mouse": r"mouse|mice|murine",
    "ai": r"machine learning|neural networks?|artificial intelligence|language models?",
    "privacy": r"privacy|federated learning|decentralized|blockchain",
    "quantum": r"quantum",
}
PATTERN = re.compile("|".join(r"(?P<" + k + r">\b(?:" + v + r")\b)"
                              for k, v in TERMS.items()), re.I)
TYPES = {"randomized controlled trial": "randomized_trial", "clinical trial": "trial",
         "meta-analysis": "meta_analysis", "systematic review": "systematic_review",
         "observational study": "observational", "review": "review",
         "comparative study": "comparative", "published erratum": "notice"}
PAIRS = ("mitochondria", "cognition", "longevity")


def annotations(text):
    require(isinstance(text, str) and len(text) <= 2000000)
    terms = {m.lastgroup for m in PATTERN.finditer(text)}
    if re.search(r"\b(?:blockchains?|distributed ledgers?)\b", text, re.I):
        terms.add("blockchain")
    return sorted(terms)


def design(row):
    values = (row.get("pubTypeList") or {}).get("pubType") or []
    require(type(values) is list)
    return sorted({TYPES[t.casefold()] for t in values if t.casefold() in TYPES})


def sections(folder, original, key, row, owner, pin, current):
    if row.get("title"):
        yield "title", row["title"]
    if row.get("abstractText"):
        yield "abstract", row["abstractText"]
    if current["status"] != "xml_review":
        return
    pmc = row["pmcid"]
    require(re.fullmatch(r"PMC[1-9][0-9]{0,10}", pmc))
    legacy = owner == "literature-v1"
    cache = original if legacy else folder / ("xml-" + pin)
    if legacy:
        sha = row["xml_sha256"]
        meta = dict(row, id=key)
    else:
        info = dict(lit.routes({}, {key: row}))[key]
        require(info["status"] == "eligible")
        sha = lit.retrieve(cache, row, info, False)["sha256"]
        meta = row
    raw = read(cache / (pmc + ".xml"))
    require(digest(raw) == sha)
    locators = []
    for ordinal, ident, text in passages(raw, meta):
        locators.append([ordinal, ident, digest(text.encode())])
        yield "body/" + str(ordinal), text
    if legacy:
        require(locators == row["body_locators"])
    current["xml_sha256"] = sha


def project(parts, *, assess=False):
    items = []
    for location, text in parts:
        tags = annotations(text)
        items.append({"at": location, "sha256": digest(text.encode()), "mentions": tags})
        if assess:
            items[-1].update(_trials=sorted(set(appraisal.TRIAL.findall(text.upper()))),
                             _spans=list(appraisal.scan(text, annotations)) if len(tags) >= 2 else [])
    return items


def external(folder):
    inputs, records = {}, {}
    for label, url in ext.sources():
        if not list(folder.glob("external-" + label + "-*.json")):
            continue
        pin, receipt = lit.load(folder, "external-" + label)
        raw = receipt["response"].encode()
        require(receipt["url"] == url and digest(raw) == receipt["sha256"])
        require(receipt["approved_for_ingestion"] is False and
                receipt["approved_for_distribution"] is False)
        items = ext.parse(label, raw)
        inputs[label] = pin
        if label == "arxiv":
            for entry in ET.fromstring(raw).findall(ext.ATOM + "entry"):
                key = entry.findtext(ext.ATOM + "id").strip().split("/")[-1].split("v")[0]
                items[key]["sections"] = project((tag, entry.findtext(ext.ATOM + tag))
                    for tag in ("title", "summary") if entry.findtext(ext.ATOM + tag))
        else:
            row = json.loads(raw)["message"]
            items[ext.DOIS[label]]["sections"] = project(
                (k, v) for k, v in [("title", row["title"][0]),
                                    ("abstract", row.get("abstract"))] if v)
        for key, item in items.items():
            item.update(source=label, claim_review="metadata_only")
            records[label + "/" + key] = item
    return inputs, records


def leads(records, term):
    require(term in PAIRS)
    result = {}
    for key, row in records.items():
        if (row["claim_review"] != "pending" or row["revision_flags"]
                or row["status"] not in {"xml_review", "metadata_only", "eligible",
                                          "identifier_review", "rights_review"}):
            continue
        hits = [part["at"] for part in row["sections"] if
                part["at"] != "title" and {"activity", term} <= set(part["mentions"])]
        if hits:
            result[key] = hits
    return result


def build(folder, original, *, before_appraisal=None, observe=None):
    doc = registry.register(folder)
    pins, rows, owners, _ = registry.collect(folder)
    require(pins == doc["inputs"] and original.resolve() == original)
    receipt_pin, receipt = lit.load(folder, "literature-v1")
    require(receipt_pin == pins["literature-v1"])
    source = receipt["report_sha256"]
    require(re.fullmatch("[0-9a-f]{64}", source))
    raw = read(original / ("review-" + source + ".json"))
    require(digest(raw) == source)
    old = json.loads(raw, object_pairs_hook=lit.unique)["records"]
    require(old.keys() == receipt["records"].keys())
    for key, entry in old.items():
        meta = entry["metadata"]
        require(lit.doi(meta) == lit.doi(rows[key]) and str(meta["id"]) == key)
        for field in ("title", "abstractText", "pubTypeList"):
            rows[key][field] = meta.get(field)
    records = doc["records"]
    for key, row in rows.items():
        current = records[key]
        current["design_tags"] = design(row)
        parts = sections(folder, original, key, row, owners[key], pins[owners[key]], current)
        if observe is not None:
            parts = list(parts)
            observe(key, current, parts)
        current["sections"] = project(parts, assess=True)
    inputs, outside = external(folder)
    counts = Counter(row["doi"] for row in [*records.values(), *outside.values()] if row["doi"])
    for item in outside.values():
        item["possible_overlap"] = counts[item["doi"]] > 1
    groups = {term: leads(records, term) for term in PAIRS}
    doc.update(schema="elara-discovery-3", flourishing=flourishing.screen(records), external=outside, external_inputs=inputs,
               approved_for_inference=False, activity_leads=groups,
               datasets={k: {"group": v["group"], "version": v["version"],
                             "count": v.get("count")} for k, v in register().items()})
    if before_appraisal is not None:
        before_appraisal(records)
    doc["appraisal"] = appraisal.review(doc)
    lit.checkpoint(folder, "discovery", doc)
    print("Catalogue PMIDs", len(records), "external", len(outside),
          "XML", sum("xml_sha256" in r for r in records.values()),
          "paragraphs", sum(x["at"].startswith("body/") for r in records.values()
                            for x in r["sections"]))
    print("Publication tags", dict(Counter(t for r in records.values() for t in r["design_tags"])))
    for term, hits in groups.items():
        print("Activity +", term, len(hits), "PMIDs", *sorted(hits)[:5])
    flourishing.report(doc["flourishing"])
    appraisal.report(doc["appraisal"])
    clusters = appraisal.overlaps(doc["appraisal"]["shared_trial_mentions"])
    print("Trial overlap review groups", len(clusters), "publications", sum(map(len, clusters)))
    for term in ("blockchain", "quantum", "history", "causality", "equity", "replication"):
        print("Coverage", term, sum(any(term in part["mentions"] for part in row["sections"])
                                    for row in records.values()), "PMIDs")
    print("Discovery only. No inference or release.")


if __name__ == "__main__":
    os.umask(0o077)
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("original", type=Path)
    args = parser.parse_args()
    try:
        build(args.folder.absolute(), args.original.absolute())
    except Exception as exc:
        parser.exit(1, f"Catalogue incomplete ({type(exc).__name__}). Keep receipts.\n")

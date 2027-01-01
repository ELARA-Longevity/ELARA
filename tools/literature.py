"""Build a private, searchable review index from Europe PMC core snapshots."""

import argparse
import json
import os
import re
import sqlite3
import tempfile
import time
import shutil
import xml.etree.ElementTree as ET
from collections import Counter
from contextlib import closing
from datetime import datetime, timezone
from http.client import HTTPException
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import build_opener

from .private_storage import private
from . import pmc as archive
from .acquire import NoRedirect
from .batch import checkpoint, notice_list, private_dir, unique
from .index_literature import SCHEMA, add_article, search, verify_locators
from .review_sources import MAX_BYTES, digest, read, require, rights_hint

API = "https://www.ebi.ac.uk/europepmc/webservices/rest/"
LICENCES = {
    "CC BY": r"https?://creativecommons\.org/licenses/by/(?:[1234]\.0|2\.5)/?",
    "CC0": r"https?://creativecommons\.org/publicdomain/zero/1\.0/?",
}
PUBLIC_ID = re.compile(r"[1-9][0-9]{0,9}")


def load(folder, label, limit=MAX_BYTES):
    paths = list(folder.glob(label + "-" + "[0-9a-f]" * 64 + ".json"))
    require(len(paths) == 1)
    path = paths[0]
    require(path.resolve() == path and path.is_file() and path.stat().st_size <= limit)
    raw = path.read_bytes()
    pin = digest(raw)
    require(path.name == label + "-" + pin + ".json")
    return pin, json.loads(raw, object_pairs_hook=unique)


def inventory(folder):
    private_dir(folder)
    prior = {}
    for name in ("literature-v1", "citations-v2"):
        _, data = load(folder, name)
        require(data["approved_for_distribution"] is False)
        require(data["approved_for_ingestion"] is False)
        require(not prior.keys() & data["records"].keys())
        prior.update(data["records"])
    pin, page = load(folder, "aging", 96_000_000)
    items = page["resultList"]["result"]
    require(0 < len(items) <= 1000)
    rows = {}
    for item in items:
        key = str(item["id"])
        require(item["source"] == "MED" and PUBLIC_ID.fullmatch(key))
        require(key not in rows)
        rows[key] = item
    return pin, prior, rows


def doi(row):
    return (row.get("doi") or "").strip().casefold()


def routes(prior, rows):
    sources = [*prior.values(), *rows.values()]
    dois = Counter(doi(x) for x in sources)
    pmcs = Counter(x.get("pmcid") for x in sources)
    for key, row in rows.items():
        pmc = row.get("pmcid") or ""
        label = rights_hint(row.get("license"))
        if label == "CC ZERO":
            label = "CC0"
        notices = notice_list(row)
        for link in notices:
            if link["relation"].strip().casefold() == "preprint in":
                link["category"] = "linked_preprint"
        kinds = {n["category"] for n in notices}
        types = json.dumps(row.get("pubTypeList") or {}).casefold()
        if key in prior or (doi(row) and dois[doi(row)] > 1) or (pmc and pmcs[pmc] > 1):
            route = "duplicate_review"
        elif re.search("retract|preprint|expression of concern|erratum|corrigendum", types):
            route = "publication_hold"
        elif kinds - {"comment", "linked_preprint"}:
            route = "notice_hold"
        elif not re.fullmatch(r"PMC[1-9][0-9]{0,10}", pmc) or not doi(row):
            route = "identifier_review"
        elif row.get("isOpenAccess") != "Y" or label not in LICENCES:
            route = "rights_review"
        else:
            route = "eligible"
        yield key, {"status": route, "notices": notices, "signal": label,
                    "abstract_sha256": digest((row.get("abstractText") or "").encode()),
                    "doi": doi(row), "pmcid": pmc, "claim_review": "pending"}


def inspect(raw, row, label):
    require(raw and len(raw) <= MAX_BYTES and b"<!ENTITY" not in raw)
    root = ET.fromstring(raw)
    meta = root.find("./front/article-meta")
    require(root.tag == "article" and meta is not None and root.find("body") is not None)
    require(root.get("article-type") not in {"retraction", "correction", "expression-of-concern"})
    ids = {}
    for node in meta.findall("article-id"):
        kind = node.get("pub-id-type")
        if kind in {"pmid", "doi", "pmc", "pmcid"}:
            value = (node.text or "").strip().casefold()
            require(ids.setdefault(kind, value) == value)
    require(ids.get("doi") == doi(row))
    require(ids.get("pmid") == str(row["id"]))
    for kind in ("pmc", "pmcid"):
        if kind in ids:
            require(ids[kind].upper().removeprefix("PMC") == row["pmcid"][3:])
    links = set()
    for lic in meta.findall("permissions/license"):
        href = lic.get("{http://www.w3.org/1999/xlink}href") or lic.get("href")
        if href:
            links.add(href.strip())
        for node in lic.iter():
            if node.tag.endswith("license_ref") and node.text:
                links.add(node.text.strip())
            for attr, value in node.attrib.items():
                if attr.endswith("href") and "creativecommons.org/" in value.casefold():
                    links.add(value.strip())
    require(links and all(re.fullmatch(LICENCES[label], x, re.I) for x in links))
    return sorted(links)


def save(path, raw):
    require(not path.is_symlink())
    if path.exists():
        require(private(path) and read(path) == raw)
        return
    with tempfile.NamedTemporaryFile(dir=path.parent) as f:
        require(private(Path(f.name)))
        f.write(raw)
        f.flush()
        os.fsync(f.fileno())
        os.link(f.name, path)


Pause = archive.Pause


def fetch(url):
    require(re.fullmatch(re.escape(API) + r"PMC[1-9][0-9]{0,10}/fullTextXML", url))
    time.sleep(1)
    try:
        with build_opener(NoRedirect).open(url, timeout=35) as reply:
            require(reply.status == 200)
            return reply.read(MAX_BYTES + 1)
    except HTTPError as exc:
        if (exc.code in (403, 429) or 500 <= exc.code < 600
                or (exc.headers and exc.headers.get("Retry-After"))):
            raise Pause(exc.code) from None
        raise


def retrieve(folder, row, info, online):
    pmc = row["pmcid"]
    xml, proof = folder / (pmc + ".xml"), folder / (pmc + ".json")
    url = API + pmc + "/fullTextXML"
    require(not xml.is_symlink() and not proof.is_symlink())
    if proof.exists():
        receipt = json.loads(read(proof), object_pairs_hook=unique)
        raw = read(xml)
        require(receipt["sha256"] == digest(raw))
        if receipt["url"] == archive.url(pmc):
            envelope = read(folder / (pmc + ".oai"))
            require(receipt["envelope_sha256"] == digest(envelope))
            require(archive.extract(envelope, pmc) == raw)
        else:
            require(receipt["url"] == url)
        require(inspect(raw, row, info["signal"]) == receipt["license_links"])
        return receipt
    if not online:
        return None
    # An interrupted write is recoverable only by comparing a fresh response.
    require(shutil.disk_usage(folder).free > 256_000_000)
    envelope = None
    if callable(online):
        url = archive.url(pmc)
        envelope = online(pmc)
        raw = archive.extract(envelope, pmc)
    else:
        raw = fetch(url)
    links = inspect(raw, row, info["signal"])
    receipt = {"url": url, "sha256": digest(raw), "license_links": links,
               "retrieved": datetime.now(timezone.utc).isoformat()}
    if envelope is not None:
        receipt["envelope_sha256"] = digest(envelope)
        save(folder / (pmc + ".oai"), envelope)
    save(xml, raw)
    save(proof, json.dumps(receipt, sort_keys=True).encode())
    return receipt


def build(folder, pin, rows, review, online):
    cache = folder / ("xml-" + pin)
    cache.mkdir(mode=0o700, exist_ok=True)
    private_dir(cache)
    paused = False
    with tempfile.TemporaryDirectory(dir=folder) as temp:
        path = Path(temp) / "search.sqlite"
        with closing(sqlite3.connect(path)) as db:
            db.execute("PRAGMA temp_store=MEMORY")
            db.executescript(SCHEMA)
            db.execute("CREATE VIRTUAL TABLE abstracts USING fts5(body,content='')")
            for number, (key, info) in enumerate(review.items(), 1):
                row = rows[key]
                if row.get("abstractText"):
                    db.execute("INSERT INTO abstracts(rowid,body) VALUES(?,?)",
                               (int(key), row["abstractText"]))
                if info["status"] == "eligible":
                    try:
                        proof = retrieve(cache, row, info, False if paused else online)
                    except archive.Unavailable:
                        info["status"] = "pmc_unavailable"
                    except archive.OffPeak:
                        paused = True
                        info["status"] = "off_peak_pending"
                    except Pause as exc:
                        paused = True
                        info["status"] = "service_pause"
                        if exc.args:
                            info["http_status"] = exc.args[0]
                            print("Requests paused after HTTP", exc.args[0], flush=True)
                    except HTTPError as exc:
                        info.update(status="http_error", http_status=exc.code)
                    except (URLError, HTTPException, TimeoutError, ConnectionError):
                        paused = True
                        info["status"] = "transport_pause"
                    except OSError:
                        paused = True
                        info["status"] = "io_pause"
                    except (ValueError, ET.ParseError, LookupError, RecursionError):
                        info["status"] = "xml_or_license_hold"
                    else:
                        if proof is None:
                            info["status"] = "not_fetched"
                        else:
                            add_article(db, cache, key, {"metadata": row, "proof": proof})
                            info.update(status="xml_review", xml_sha256=proof["sha256"])
                if number % 50 == 0:
                    print("Screened", number, "of", len(rows), flush=True)
            for table in ("words", "abstracts"):
                db.execute(f"INSERT INTO {table}({table}) VALUES('integrity-check')")
            verify_locators(db, cache, {k: {"metadata": r} for k, r in rows.items()})
            counts = {t: db.execute(f"SELECT count(*) FROM {t}").fetchone()[0]
                      for t in ("abstracts", "papers", "passages")}
            require(counts["papers"] == sum(x["status"] == "xml_review" for x in review.values()))
            require(counts["abstracts"] == sum(bool(r.get("abstractText")) for r in rows.values()))
            require(db.execute("PRAGMA integrity_check").fetchall() == [("ok",)])
            db.commit()
        os.chmod(path, 0o600)
        require(private(path))
        index = digest(path.read_bytes())
        dest = folder / ("index-" + index + ".sqlite")
        if dest.exists():
            require(private(dest))
            require(not dest.is_symlink() and digest(dest.read_bytes()) == index)
        else:
            os.link(path, dest)
    return index, counts, paused


def run(folder, online=False):
    pin, prior, rows = inventory(folder)
    print("Prior IDs", len(prior), "batch IDs", len(rows), flush=True)
    review = dict(routes(prior, rows))
    print("Eligible for XML checks", sum(x["status"] == "eligible" for x in review.values()), flush=True)
    index, totals, paused = build(folder, pin, rows, review, online)
    report = {"schema": 1, "source_sha256": pin, "index_sha256": index,
              "approved_for_ingestion": False, "approved_for_distribution": False,
              "records": review, "counts": totals}
    checkpoint(folder, "screening", report)
    print("Unique PubMed IDs", len(prior.keys() | rows.keys()))
    print("New batch", totals)
    print("Screening", dict(sorted(Counter(x["status"] for x in review.values()).items())))
    print("Private review only. No live or public updates.")
    if paused:
        print("Requests paused. Check the reason before resuming.")
    return report


def lookup(folder, phrase):
    private_dir(folder)
    require(0 < len(phrase.strip()) <= 128)
    report = max(folder.glob("screening-*.json"), key=lambda p: p.lstat().st_mtime_ns)
    raw = read(report)
    require(report.name == "screening-" + digest(raw) + ".json")
    data = json.loads(raw, object_pairs_hook=unique)
    require(data["approved_for_ingestion"] is False)
    pin = data["index_sha256"]
    require(re.fullmatch("[0-9a-f]{64}", pin))
    path = folder / ("index-" + pin + ".sqlite")
    require(path.resolve() == path and digest(path.read_bytes()) == pin)
    with closing(sqlite3.connect(path.as_uri() + "?mode=ro&immutable=1", uri=True)) as db:
        db.execute("PRAGMA trusted_schema=OFF")
        quoted = '"' + phrase.replace('"', '""') + '"'
        n = db.execute("SELECT count(*) FROM abstracts WHERE abstracts MATCH ?", (quoted,)).fetchone()[0]
        papers, passages = search(db, phrase)
        print("Matching abstracts", n, "full-text papers", papers, "paragraphs", passages)
        return n, papers, passages


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("directory", type=Path)
    mode = p.add_mutually_exclusive_group()
    mode.add_argument("--fetch", action="store_true")
    mode.add_argument("--count")
    args = p.parse_args()
    os.umask(0o077)
    try:
        if args.count is not None:
            lookup(args.directory.absolute(), args.count)
        else:
            run(args.directory.absolute(), args.fetch)
    except Exception as exc:
        p.exit(1, f"Review stopped ({type(exc).__name__}). Preserve the cache.\n")


if __name__ == "__main__":
    main()

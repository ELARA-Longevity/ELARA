"""Create an offline, review-only search index of staged JATS body paragraphs."""

import argparse
import json
import os
import re
import sqlite3
import tempfile
import time
import xml.etree.ElementTree as ET
from collections import Counter
from contextlib import closing
from pathlib import Path

from .private_storage import private
from .review_sources import digest, load_report, read, require, verify_xml

SCHEMA = """
CREATE TABLE scope (state TEXT, ingestion INTEGER CHECK(ingestion=0),
                    distribution INTEGER CHECK(distribution=0));
INSERT INTO scope VALUES ('review_only', 0, 0);
CREATE TABLE papers (pmid TEXT PRIMARY KEY, doi TEXT, pmcid TEXT UNIQUE,
                    xml_sha256 TEXT, licence_signal TEXT, notices TEXT);
CREATE TABLE passages (id INTEGER PRIMARY KEY, pmid TEXT REFERENCES papers,
                       ordinal INTEGER, element_id TEXT, text_sha256 TEXT,
                       UNIQUE(pmid,ordinal));
CREATE VIRTUAL TABLE words USING fts5(body, content='');
"""
SKIP = {
    "fig",
    "fig-group",
    "table-wrap",
    "table-wrap-group",
    "supplementary-material",
    "ref-list",
    "fn-group",
    "fn",
    "boxed-text",
    "media",
    "graphic",
    "disp-formula",
    "caption",
}
URL = "https://pmc.ncbi.nlm.nih.gov/api/oai/v1/mh/?verb=GetRecord&metadataPrefix=oai_dc&identifier=oai:pubmedcentral.nih.gov:"


def rights_signal(folder, meta):
    """Classify saved notices conservatively. Never infer permission from access."""
    pmc = meta["pmcid"]
    require(re.fullmatch(r"PMC[0-9]+", pmc))
    path = folder / f"ncbi-rights-{pmc}.json"
    if not path.exists():
        return "missing receipt"
    r = json.loads(read(path))
    require(r["url"] == URL + pmc[3:] and r["approved"] is False)
    require(r["doi"].lower() == meta["doi"].lower())
    require(isinstance(r["rights"], list))
    text = " ".join(r["rights"]).strip().casefold()
    if not text:
        return "empty rights field"
    if re.search(
        r"non[- ]?commercial|no[- ]?deriv|by[- ](?:nc|nd)|all rights reserved|permission required",
        text,
    ):
        return "possible restrictions"
    if "creativecommons.org/publicdomain/zero/" in text:
        return "CC0 link"
    if "creativecommons.org/licenses/" in text or "creative commons" in text:
        return "other Creative Commons wording"
    if "copyright" in text or "©" in text:
        return "copyright wording"
    return "other wording"


def paragraph_text(node):
    """Omit nested non-prose blocks. Keep inline text and tails in order."""
    parts = [node.text or ""]
    for child in node:
        if child.tag in SKIP:
            parts.append(" ")
        else:
            parts.append(paragraph_text(child))
        parts.append(child.tail or "")
    return "".join(parts)


def passages(raw, meta):
    require(b"<!ENTITY" not in raw)
    article = ET.fromstring(raw)
    require(article.tag == "article")
    ids = {
        x.get("pub-id-type"): (x.text or "").strip()
        for x in article.findall("./front/article-meta/article-id")
    }
    require(ids.get("doi", "").lower() == meta["doi"].lower())
    require(ids.get("pmid", str(meta["id"])) == str(meta["id"]))
    for key in ("pmc", "pmcid"):
        if key in ids:
            require(ids[key].upper().removeprefix("PMC") == meta["pmcid"][3:])
    body = article.find("body")
    require(body is not None)
    # Count even excluded paragraphs, so the ordinal resolves against the original.
    omitted = {
        id(p)
        for block in body.iter()
        if block.tag in SKIP or block.tag == "p"
        for p in block.iter("p")
        if p is not block
    }
    for ordinal, p in enumerate(body.iter("p"), 1):
        if id(p) in omitted:
            continue
        text = " ".join(paragraph_text(p).split())
        if text:
            yield ordinal, p.get("id"), text


def add_article(db, folder, key, row):
    meta = row["metadata"]
    proof = row["proof"]
    group = verify_xml(folder, meta, proof)
    raw = read(folder / (meta["pmcid"] + ".xml"))
    require(digest(raw) == proof["sha256"])
    notices = (meta.get("commentCorrectionList") or {}).get("commentCorrection", [])
    db.execute(
        "INSERT INTO papers VALUES (?,?,?,?,?,?)",
        (key, meta["doi"], meta["pmcid"], proof["sha256"], group, json.dumps(notices)),
    )
    for ordinal, element_id, text in passages(raw, meta):
        cursor = db.execute(
            "INSERT INTO passages(pmid,ordinal,element_id,text_sha256) VALUES(?,?,?,?)",
            (key, ordinal, element_id, digest(text.encode())),
        )
        db.execute(
            "INSERT INTO words(rowid,body) VALUES (?,?)", (cursor.lastrowid, text)
        )


def verify_locators(db, folder, rows):
    """Reopen each source and resolve every indexed ordinal before publication to disk."""
    for key, pmc, sha in db.execute("SELECT pmid, pmcid, xml_sha256 FROM papers"):
        raw = read(folder / (pmc + ".xml"))
        require(digest(raw) == sha)
        article = ET.fromstring(raw)
        source = list(article.find("body").iter("p"))
        require(rows[key]["metadata"]["pmcid"] == pmc)
        records = db.execute(
            "SELECT ordinal,element_id,text_sha256 FROM passages WHERE pmid=?", (key,)
        )
        for ordinal, element_id, expected in records:
            require(1 <= ordinal <= len(source))
            node = source[ordinal - 1]
            require(node.get("id") == element_id)
            text = " ".join(paragraph_text(node).split())
            require(digest(text.encode()) == expected)


def search(db, phrase):
    """Return only aggregate paper and paragraph counts for a literal phrase."""
    require(bool(phrase.strip()) and len(phrase) <= 128)
    quoted = '"' + phrase.replace('"', '""') + '"'
    return db.execute(
        """SELECT count(distinct p.pmid), count(*) FROM words w
                         JOIN passages p ON p.id=w.rowid WHERE words MATCH ?""",
        (quoted,),
    ).fetchone()


def populate(db, folder, rows, progress):
    db.executescript(SCHEMA)
    receipts = Counter()
    articles = 0
    total = sum(r["status"] == "xml_review" for r in rows.values())
    require(total > 0)
    start = time.monotonic()
    for key, row in rows.items():
        m = row["metadata"]
        require(m["source"] == "MED" and str(m["id"]) == key)
        if row["status"] == "metadata_only":
            if m.get("pmcid") and m.get("isOpenAccess") == "Y":
                receipts[rights_signal(folder, m)] += 1
            continue
        require(row["status"] == "xml_review")
        add_article(db, folder, key, row)
        articles += 1
        if progress:
            print(
                f"\rVerified XML {articles}/{total} | {time.monotonic() - start:.1f}s",
                end="",
                flush=True,
            )
    if progress:
        print()
    n = db.execute("SELECT count(*) FROM passages").fetchone()[0]
    empty = db.execute(
        "SELECT count(*) FROM papers WHERE pmid NOT IN (SELECT pmid FROM passages)"
    ).fetchone()[0]
    require(n > 0 and db.execute("SELECT count(*) FROM words").fetchone()[0] == n)
    db.execute("INSERT INTO words(words) VALUES('integrity-check')")
    db.commit()
    require(db.execute("PRAGMA integrity_check").fetchall() == [("ok",)])
    return articles, n, empty, dict(sorted(receipts.items()))


def build(folder, queries=(), progress=False):
    require(
        folder.resolve() == folder
        and not folder.is_relative_to(Path(__file__).resolve().parents[1])
    )
    require(os.name != "nt" or private(folder))
    rows = load_report(folder)
    with tempfile.TemporaryDirectory(dir=folder) as scratch:
        tmp = Path(scratch) / "review.sqlite"
        with closing(sqlite3.connect(tmp)) as db:
            db.execute("PRAGMA temp_store=MEMORY")
            summary = populate(db, folder, rows, progress)
            verify_locators(db, folder, rows)
            hits = [search(db, q) for q in queries]
        os.chmod(tmp, 0o600)
        require(private(tmp))
        dest = folder / "paragraph-review-v1.sqlite"
        require(not dest.is_symlink())
        if dest.exists():
            require(private(dest))
            require(dest.is_file() and dest.stat().st_size == tmp.stat().st_size)
            with dest.open("rb") as old, tmp.open("rb") as new:
                while chunk := new.read(65536):
                    require(chunk == old.read(len(chunk)))
        else:
            os.link(tmp, dest)
    return summary, hits


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("--count", action="append", default=[], metavar="PHRASE")
    args = parser.parse_args()
    try:
        (articles, n, empty, receipts), hits = build(
            args.directory.absolute(), args.count, True
        )
    except (
        ValueError,
        TypeError,
        KeyError,
        OSError,
        ET.ParseError,
        AttributeError,
        RuntimeError,
        sqlite3.Error,
        LookupError,
    ) as exc:
        parser.exit(
            1, f"\nStopped ({type(exc).__name__}). No existing index replaced.\n"
        )
    print(
        f"XML {articles} | body paragraphs {n} | articles without indexed prose {empty}"
    )
    print("Locator check passed. NCBI rights signals", receipts)
    for i, (papers, paragraphs) in enumerate(hits, 1):
        print(f"Query {i} | {papers} papers | {paragraphs} paragraphs")
    print("Private review only. No ingestion or distribution approved.")


if __name__ == "__main__":
    main()

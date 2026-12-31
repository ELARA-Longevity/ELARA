"""Offline bulk reference imports. Outputs are operator-only provenance directories."""

import argparse
import io
import json
import sqlite3
import xml.etree.ElementTree as ET
import zipfile
from collections import Counter
from contextlib import closing
from hashlib import sha256
from pathlib import Path

from .batch import ROOT, checkpoint, unique
from .frozen import decode, project, validate
from .review_sources import digest, require

REGISTER = "fab8144e0ce3a4a4454d4ab6644ce7a0f1a226f2c3198d0e3bf5a94e74163460"
CORPUS = "181869ba21dec4c0473d6f723004b85ab5c0fea3355653ed39a7d0f3d79eb030"
CLINICAL = "0dbaa03343c8b58d85e77a7b0a8d40765f5cc5a2db3f847a85cf7927e7b065d3"


def register():
    raw = (ROOT / "sources.json").read_bytes()
    require(digest(raw) == REGISTER)
    return json.loads(raw, object_pairs_hook=unique)


def expected(group):
    return {s: r["count"] for s, r in register().items() if r["group"] == group}


def source_bytes(path, pin):
    require(path.resolve() == path and path.is_file())
    require(0 < path.stat().st_size < 256_000_000)
    raw = path.read_bytes()
    require(digest(raw) == pin)
    return raw


def science(path):
    raw = source_bytes(path, CORPUS)
    sources = register()
    counts = Counter()
    ids = set()
    items = []
    for line in raw.splitlines():
        if not line.strip():
            continue
        item = decode(line)
        meta = item["metadata"]
        name = meta["source"]
        require(sources[name]["group"] == "geroscience")
        require(meta["source_version"] == sources[name]["version"])
        require(item["id"] and item["id"] not in ids)
        ids.add(item["id"])
        counts[name] += 1
        items.append(item)
    require(counts == expected("geroscience"))
    groups, _ = project(items)
    return dict(counts), validate(groups)


def clinical(path):
    """Only inspect the exact audited database, never a supplied patient database."""
    require(path.resolve() == path and path.is_file())
    require(0 < path.stat().st_size < 1_200_000_000)
    fingerprint = sha256()
    with path.open("rb") as fp:
        while chunk := fp.read(1 << 20):
            fingerprint.update(chunk)
    require(fingerprint.hexdigest() == CLINICAL)
    with closing(sqlite3.connect(path.as_uri() + "?mode=ro&immutable=1", uri=True)) as db:
        db.execute("PRAGMA query_only=ON")
        db.execute("PRAGMA trusted_schema=OFF")
        counts = dict(db.execute("SELECT source,count(*) FROM records GROUP BY source"))
        counts["RxNorm atoms"] = db.execute("SELECT count(*) FROM rxnorm_atoms").fetchone()[0]
        require(counts == expected("clinical_reference"))
        require(db.execute("SELECT count(*) FROM source_assets").fetchone()[0] == 413)
        require(db.execute(
            "SELECT count(*) FROM records r LEFT JOIN source_assets a "
            "ON r.artifact=a.path WHERE a.path IS NULL"
        ).fetchone()[0] == 0)
        for row in register().values():
            if "asset" in row:
                require(db.execute(
                    "SELECT sha256 FROM source_assets WHERE path=?", (row["asset"],)
                ).fetchone() == (row["sha256"],))
    return counts


def topics(raw):
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        member, = [m for m in z.infolist() if m.filename.endswith(".xml")]
        require(member.file_size <= 100_000_000)
        root = ET.fromstring(z.read(member))
    missing = set()
    for node in root.findall("health-topic"):
        if node.get("language", "").lower() != "english":
            continue
        key = node.attrib["id"]
        require(node.attrib["url"].startswith("https://medlineplus.gov/"))
        if node.find("full-summary") is None:
            missing.add(key)
        yield key, node.attrib["title"], "directory" if key in missing else "pending"
    require(missing == {"156", "3012"})


def genetics(raw):
    for node in ET.fromstring(raw):
        kind = node.tag.split("}")[-1]
        key = kind + ":" + node.attrib["id"]
        fields = {
            x.tag.split("}")[-1]: " ".join("".join(x.itertext()).split())
            for x in node if x.tag.split("}")[-1] in {"name", "gene-symbol"}
        }
        yield key, fields.get("name") or fields.get("gene-symbol") or key, "pending"


def terms(raw):
    stanza = None
    for line in [*raw.decode().splitlines(), "[End]"]:
        if line.startswith("[") and line.endswith("]"):
            if stanza and stanza.get("id", "").startswith("MONDO:"):
                status = "obsolete" if stanza.get("is_obsolete") == "true" else "pending"
                names = list(stanza["names"])
                yield stanza["id"], names[0] if len(names) == 1 else names, status if len(names) == 1 else "conflict_" + status
            stanza = {} if line == "[Term]" else None
        elif stanza is not None:
            key, sep, value = line.partition(": ")
            if sep and key in {"id", "name", "is_obsolete"}:
                if key == "name":
                    stanza.setdefault("names", {})[value] = None
                    continue
                require(stanza.get(key, value) == value)
                stanza[key] = value


IMPORTS = {
    "MedlinePlus Health Topics": topics,
    "MedlinePlus Genetics": genetics,
    "Mondo": terms,
}


def directory(folder):
    """Import three frozen upstream assets in one transaction, with no text bodies."""
    sources = register()
    indexes = {}
    for name, parse in IMPORTS.items():
        spec = sources[name]
        raw = source_bytes(folder / spec["asset"], spec["sha256"])
        rows = {}
        for key, title, status in parse(raw):
            require(key and title and key not in rows)
            rows[key] = [title, status]
        require(len(rows) == spec["count"])
        indexes[name] = {
            "source_sha256": spec["sha256"], "version": spec["version"],
            "terms_url": spec["terms_url"], "entries": rows,
        }
    return {
        "schema": 1, "scope": "clinical_reference", "register_sha256": REGISTER,
        "approved_for_ingestion": False, "approved_for_distribution": False,
        "sources": indexes,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source_folder", type=Path)
    parser.add_argument("--save-in", type=Path)
    args = parser.parse_args()
    try:
        data = directory(args.source_folder.absolute())
        if args.save_in:
            checkpoint(args.save_in.absolute(), "reference-v1", data)
        print({k: len(v["entries"]) for k, v in data["sources"].items()})
        print("Directory only. Clinical interpretation and release pending.")
    except Exception as exc:
        parser.exit(1, f"Reference import stopped ({type(exc).__name__}).\n")


if __name__ == "__main__":
    main()

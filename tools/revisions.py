"""Offline publication relationships. No raw prose, inference or approvals."""
import re
from collections import defaultdict

from claim_review import review, _FACTS
from research import lookup_catalog
from .batch import notice_list
from .review_sources import require

# https://pubmed.ncbi.nlm.nih.gov/42688844/ names this original.
# Keep the exclusion even when neither record is in the local batch.
PINNED = {"41141425": "42688844"}
DIRECTIONS = {
    "erratum in": ("correction", False),
    "erratum for": ("correction", True),
    "retraction in": ("retraction", False),
    "retraction of": ("retraction", True),
    "update in": ("update", False),
    "update of": ("update", True),
}


def analyze(rows, pages):
    edges = defaultdict(set)
    flags = defaultdict(set)
    missing = []
    for original, notice in PINNED.items():
        flags[original].add("exclude_retracted")
        flags[notice].add("notice_only")
    for key, row in sorted(rows.items()):
        links = notice_list(row) if key in pages else row.get("notices", [])
        require(type(links) is list)
        for link in links:
            kind = " ".join(link["relation"].casefold().split())
            other = link.get("linked_pmid") or None
            require(other is None or (re.fullmatch("[1-9][0-9]{0,9}", other) and other != key))
            if kind not in DIRECTIONS:
                if kind == "preprint in":
                    flags[key].add("check_shared_version")
                elif link["category"] == "comment":
                    flags[key].add("read_commentary")
                else:
                    flags[key].add("inspect_relationship")
                    if other:
                        flags[other].add("inspect_relationship")
                continue
            event, reverse = DIRECTIONS[kind]
            original, notice = (other, key) if reverse else (key, other)
            if original:
                flags[original].add({"correction": "review_correction",
                                     "retraction": "exclude_retracted",
                                     "update": "compare_versions"}[event])
            if notice:
                flags[notice].add("compare_versions" if event == "update" else "notice_only")
            if not other:
                missing.append([key, kind])
                continue
            edges[event, original, notice].add(key)
    pairs = [{"event": e, "original": o, "linked": n, "reciprocal": len(v) == 2,
              "observed_from": sorted(v)} for (e, o, n), v in sorted(edges.items())]
    return {"relations": pairs, "missing_ids": missing, "pinned": PINNED,
            "flags": {k: sorted(v) for k, v in sorted(flags.items())}}


def propagate(flags, dependencies):
    """Return contributing flagged PMIDs per node, including indirect dependencies."""
    affected = defaultdict(set)
    for pmid in flags:
        affected["pmid/" + pmid].add(pmid)
    remaining = dict(dependencies)
    while remaining:
        ready = [k for k, deps in remaining.items() if not set(deps) & remaining.keys()]
        require(ready)
        for k in ready:
            deps = remaining.pop(k)
            require(deps and not k.startswith("pmid/"))
            for dep in deps:
                require(dep.startswith("pmid/") or dep in dependencies)
                affected[k].update(affected[dep])
    return {k: sorted(affected[k]) for k in dependencies if affected[k]}


def impact(report):
    deps = {"summary/" + k: ["pmid/" + k] for k in lookup_catalog() if k.isdigit()}
    for row in review(list(_FACTS))["records"]:
        node = "claim/" + row["id"]
        deps[node] = ["pmid/" + row["pmid"]]
        deps.setdefault("group/" + row["dependency_group"], []).append(node)
    blocked = {k: v for k, v in report["flags"].items()
               if set(v) - {"check_shared_version", "read_commentary"}}
    return propagate(blocked, deps)

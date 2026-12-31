"""Choose endpoint pairs and bridges offline. Rank reading leads, never effects."""
import argparse
from collections import Counter
from contextlib import redirect_stdout
import io
from itertools import combinations
from pathlib import Path

from . import paths

# Broad concept families for exploratory screening. These do not imply causal roles.
FAMILIES = {
    "experience": "meaning wellbeing agency connection social joy faith expectancy flourishing experience consciousness",
    "function": "frailty cognition longevity oldest",
    "behaviour": "activity sleep",
    "biology": "mitochondria physiology gene",
}
FAMILY = {tag: group for group, tags in FAMILIES.items() for tag in tags.split()}
BRIDGES = set("activity sleep social connection frailty cognition physiology".split())
LABEL = dict(paths.LABELS, physiology="physiology", faith="faith or spirituality",
             gene="gene-related measures", oldest="exceptional longevity",
             longevity="longevity outcomes", meaning="purpose in life")


def discover(records, held=None):
    graph = paths.Graph(records, held)
    counts, leads = Counter(), []
    topics = sorted(FAMILY.keys() & graph.mentions.keys())
    for a, c in combinations(topics, 2):
        if FAMILY[a] == FAMILY[c]:
            continue
        counts["pairs"] += 1
        if graph.edge(a, c):
            counts["direct"] += 1
            continue
        for b in sorted(BRIDGES.intersection(topics) - {a, c}):
            path = a, b, c
            edges = graph.edge(a, b), graph.edge(b, c)
            if not all(edges):
                continue
            if any(graph.overlaps(path)):
                counts["overlap"] += 1
                continue
            if paths.investigate(graph, path)["status"] != "question only":
                counts["role"] += 1
                continue
            refs = []
            for edge in edges:
                usable = {}
                for key, locations in sorted(edge.items()):
                    if paths.ACTIVITY.get(key) == "postoperative outcome":
                        continue
                    if any(loc[-1] == "check_uncertainty" for loc in locations):
                        continue
                    for loc in locations:
                        if loc[-1] in {"mention", "measurement_language", "check_comparison"}:
                            usable[key] = loc
                            break
                refs.append(usable)
            if not all(refs):
                counts["screen"] += 1
                continue
            # Prefer balanced coverage. Multiple papers may still reuse participants.
            sizes = list(map(len, refs))
            rank = (-min(sizes), -sum(sizes), path)
            x, y, z = [LABEL.get(tag, tag) for tag in path]
            leads.append(dict(rank=rank, path=path, refs=refs,
                question=f"Is there an association between {x} and {z}, and does accounting for {y} change that association?",
                alternative="Baseline health or selection could explain both observations.",
                check=f"Define compatible measures of {x}, {y} and {z} in one population. "
                      "Prespecify timing and confounders. Compare estimates with and without "
                      f"{y}. Include a null result as a possible outcome.",
                approved_for_inference=False, confidence=None))
    return graph, counts, sorted(leads, key=lambda lead: lead["rank"])


def report(records, held=None):
    graph, counts, leads = discover(records, held)
    print("Readable PMIDs", len(graph.ids), "| excluded", graph.excluded,
          "| cross-domain pairs", counts["pairs"], "| direct hits", counts["direct"])
    print("Candidate paths", len(leads), "| rejected for overlap", counts["overlap"],
          "role", counts["role"], "screening", counts["screen"])
    seen = set()
    for lead in leads:
        a, b, c = lead["path"]
        if (a, c) in seen:
            continue
        seen.add((a, c))
        print(" / ".join(lead["path"]), "|", lead["question"])
        for pair, refs in zip(((a, b), (b, c)), lead["refs"]):
            key = min(refs)
            at, number, digest, route = refs[key]
            print(" + ".join(pair), len(refs), "PMIDs | example", key, at, number, digest[:12], route)
        if len(seen) == 1:
            print("Alternative:", lead["alternative"])
            print("Check:", lead["check"])
        if len(seen) == 3:
            break
    if not seen:
        print("No path passed screening.")
    print("No direct sentence hit in screened material. Novelty and independence unknown."
          if seen else "No hypothesis proposed.")
    print("Term matches only. Verify roles, negation and populations. No causal or PLN confidence assigned.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--local", nargs=2, type=Path, metavar=("CACHE", "ORIGINAL"))
    parser.add_argument("--withhold")
    args = parser.parse_args()
    try:
        if args.local:
            snapshot = io.StringIO()
            def capture(rows):
                with redirect_stdout(snapshot):
                    report(rows, args.withhold)
            with redirect_stdout(io.StringIO()):
                paths.catalogue.build(*(p.absolute() for p in args.local),
                                      before_appraisal=capture)
            print("Private catalogue | offline")
            print(snapshot.getvalue(), end="")
            return
        else:
            records = dict(paths.teaching_set())
            print("Selected teaching notes | offline")
        report(records, args.withhold)
    except Exception as exc:
        parser.exit(1, f"Discovery incomplete ({type(exc).__name__}). Check receipts or PMID.\n")


if __name__ == "__main__":
    main()

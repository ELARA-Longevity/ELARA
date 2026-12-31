"""Private sentence screening. No effect estimation or answer generation."""
import re
from collections import defaultdict
from .review_sources import digest, require

CUES = {
    "measurement": r"measured|assessed|recorded|primary outcome|secondary outcome",
    "contrast": r"compared (?:with|to)|versus|between groups|vs",
    "estimate": r"confidence intervals?|95%\s*ci|odds ratio|hazard ratio|risk ratio",
    "uncertainty": r"non[- ]?significant|no (?:significant |statistically significant )?(?:difference|association|effect)|not significant|did not|was not|were not",
    "plan": r"protocol|will (?:assess|measure|test|evaluate|compare)|we plan|we aim",
    "background": r"previous (?:work|studies)|prior studies|has been shown|other studies",
}
RULES = {k: re.compile(r"\b(?:" + v + r")\b", re.I) for k, v in CUES.items()}
BREAK = re.compile(r"(?<=[.!?])\s+|[\r\n]+")
TRIAL = re.compile(r"\bNCT[0-9]{8}\b", re.I)
REVIEWS = {"review", "meta_analysis", "systematic_review"}


def scan(text, annotate):
    for i, sentence in enumerate(BREAK.split(text), 1):
        tags = annotate(sentence)
        if len(tags) >= 2:
            yield dict(number=i, sha256=digest(sentence.encode()), tags=tags,
                       cues=[k for k, rule in RULES.items() if rule.search(sentence)])


def route(designs, cues):
    if REVIEWS.intersection(designs):
        return "synthesis"
    if {"background", "plan"}.intersection(cues):
        return "context"
    if "uncertainty" in cues:
        return "check_uncertainty"
    if "estimate" in cues or {"measurement", "contrast"} <= set(cues):
        return "check_comparison"
    if "measurement" in cues:
        return "measurement_language"
    return "mention"


def review(doc):
    records = doc["records"]
    targets = defaultdict(set)
    for pair, ids in doc["flourishing"]["pairs"].items():
        for key in ids:
            targets[key].add(pair)
    for term, ids in doc["activity_leads"].items():
        for key in ids:
            targets[key].add("activity/" + term)
    shared = defaultdict(set)
    by_pair = defaultdict(list)
    for key, row in records.items():
        for part in row["sections"]:
            for trial in part.pop("_trials", []):
                shared[trial].add(key)
            spans = part.pop("_spans", [])
            if (key not in targets or part["at"] == "title" or row["revision_flags"]
                    or row["claim_review"] != "pending" or "notice" in row["design_tags"]
                    or row["status"] not in {"xml_review", "metadata_only", "eligible",
                                              "identifier_review", "rights_review"}):
                continue
            for span in spans:
                for pair in sorted(targets[key]):
                    if set(pair.split("/")) <= set(span["tags"]):
                        by_pair[pair].append(dict(pmid=key, at=part["at"],
                            section_sha256=part["sha256"], sentence=span["number"],
                            sentence_sha256=span["sha256"], cues=span["cues"],
                            queue=route(row["design_tags"], span["cues"])))
    return dict(pairs=dict(by_pair), shared_trial_mentions={
        trial: sorted(keys) for trial, keys in shared.items() if len(keys) > 1},
        independence="unknown", truth_value=None, approved_for_inference=False,
        approved_for_distribution=False)


def report(result):
    groups = defaultdict(set)
    for rows in result["pairs"].values():
        for item in rows:
            groups[item["queue"]].add(item["pmid"])
    print("Sentence queues (overlapping PMIDs)", {k: len(v) for k, v in sorted(groups.items())})
    print("Shared trial identifiers", len(result["shared_trial_mentions"]))
    for pair in ("joy/longevity", "meaning/longevity", "faith/physiology",
                 "expectancy/experience", "expectancy/physiology", "wellbeing/oldest",
                 "activity/cognition", "activity/mitochondria", "activity/longevity"):
        rows = result["pairs"].get(pair, [])
        ids = {r["pmid"] for r in rows}
        checks = sorted({r["pmid"] for r in rows if r["queue"].startswith("check_")})
        print(pair, "same sentence", len(ids), "comparison or uncertainty", len(checks),
              *checks[:4])


def overlaps(groups):
    """Connected components of co-mentions, never counts of independent studies."""
    links = {}
    for trial, papers in groups.items():
        require(re.fullmatch(r"NCT[0-9]{8}", trial) and type(papers) is list
                and len(set(papers)) == len(papers) >= 2)
        for p in papers:
            require(re.fullmatch(r"[1-9][0-9]{0,9}", p))
            links.setdefault(p, set()).update(papers)
    result = []
    while links:
        todo = {min(links)}
        seen = set()
        while todo:
            key = todo.pop()
            if key not in seen:
                seen.add(key)
                todo.update(links.pop(key) - seen)
        result.append(sorted(seen))
    return result

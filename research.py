"""Source-bound, stateless research lookup for Python 3.10 or later."""

import argparse
import hashlib
import json
import re
from collections import Counter
from pathlib import Path
from decimal import Decimal

VERSION = "0.2.0-rc2"
DIGEST = "622050897af158cda95384cd9387f1b90fc9bfcff2e5b56a9e105093e9b136e7"
DOMAINS = frozenset(
    (
        "geroscience",
        "human",
        "n-of-1",
        "clinical",
        "psychology",
        "methods",
        "web3",
        "quantum",
    )
)


def load(raw):
    """Pin the reviewed checkout snapshot. A digest cannot validate the science."""
    if hashlib.sha256(raw).hexdigest() != DIGEST:
        raise ValueError("Pack has changed. Review the diff and version before use.")
    pack = json.loads(raw)
    if pack["version"] != VERSION or pack["review"] != "candidate":
        raise ValueError("Unexpected pack")
    rows = pack["records"]
    index = {c["id"]: c for c in rows}
    if len(index) != len(rows) or {c["domain"] for c in rows} != DOMAINS:
        raise ValueError("Incomplete pack or duplicate ID")
    for c in rows:
        if not all(
            c[k]
            for k in (
                "topic",
                "locator",
                "question",
                "summary",
                "finding",
                "limit",
                "keywords",
            )
        ) or not c["url"].startswith("https://"):
            raise ValueError("Missing evidence metadata")
    return index


def catalog():
    return load(Path(__file__).with_name("atlas.json").read_bytes())


def interventions():
    raw = Path(__file__).with_name("interventions.json").read_bytes()
    if hashlib.sha256(raw).hexdigest() != "c698ee4e188bf88a8871afd9bc44485439a592e0280bed4becdbe98ff6534dcc":
        raise ValueError("Intervention pack changed")
    return {r["id"]: r for r in json.loads(raw)["records"]}


PURPOSE = {
    "id": "purpose",
    "url": "https://pubmed.ncbi.nlm.nih.gov/26630073/",
    "locator": "PMID 26630073",
    "domain": "psychology",
    "topic": "Sense of purpose and mortality",
    "question": "Could a sense of purpose influence healthy longevity independently of conventional biological risk factors?",
    "keywords": ["sense of purpose", "purpose in life"],
    "summary": "Higher purpose was associated with lower all-cause mortality in a pooled analysis. In a separate study, adjustment for baseline health weakened the evidence.",
    "finding": "The pooled adjusted relative risk was 0.83 (CI 0.75–0.91). In the Health and Retirement Study, later intervals included the null after health adjustment and exclusions.",
    "limit": "Baseline health may influence purpose. These studies cannot establish that increasing purpose extends healthy life.",
}


def lookup_catalog():
    return {**catalog(), **interventions(), "purpose": PURPOSE.copy()}


def normalise(text):
    text = re.sub(r"\bn[ -]?of[ -]?(?:one|1)\b", "singlecase", text.casefold())
    text = re.sub(r"\baging\b", "ageing", text)
    return " ".join(re.findall(r"[a-z0-9]+", text))


def rank(question, index):
    q = normalise(question)
    if not q:
        return []
    if re.search(r"\b(?:23432189|nejmoa1200303)\b", q):
        return ["29897866"]
    for key, row in index.items():
        if question.strip().lower() in {
            key,
            row["url"].lower(),
            row.get("doi", "").lower(),
            ("pmid " + key),
        } or q in (normalise(row["question"]), normalise(row["topic"])):
            return [key]
    if "purpose" in index and (
        q == "purpose" or re.search(r"\b(?:sense of purpose|purpose in life|life purpose)\b", q)
        or re.fullmatch(r"(?:pmid |https pubmed ncbi nlm nih gov )?(?:26630073|42166433)", q)
    ):
        return ["purpose"]
    hits = [k for k, row in index.items() if row["domain"] == "interventions"
            and any(" " + normalise(w) + " " in " " + q + " " for w in row["keywords"])]
    if hits:
        return hits
    if re.search(r"\bdrug ?age\b", q):
        if re.search(r"\bbuild (?!5\b)\d+", q):
            return []
        return ["drugage-" + c for c in ("rapamycin", "metformin") if c in q.split()]
    if re.search(r"\bhallmarks?\b", q) and "cancer" in q:
        return []
    if re.search(
        r"\bhallmarks?\b|precision geromedicine|psychosocial isolation|extracellular matrix changes",
        q,
    ):
        years = {c["edition"]: k for k, c in index.items() if "edition" in c}
        requested = [y for y in years if str(y) in q.split()]
        if not requested and re.search(r"\b(?:19|20)[0-9]{2}\b", q):
            return []
        if len(requested) > 1:
            return [years[max(requested)]]
        year = (
            max(requested)
            if requested
            else min(years)
            if "original" in q
            else max(years)
        )
        return [years[year]]
    if re.search(r"\b(tre|fasting|time restricted eating|eating windows?)\b", q):
        if re.search(r"\b(lifespan|healthspan|live longer|longevity)\b", q):
            return ["41586347", "35443107"]
        if re.search(r"matched|equal|same calories", q):
            return ["38639542"]
        if re.search(r"glucose|hba1c|blood sugar", q):
            return ["39348690"]
        if re.search(
            r"cutting|restrict|calorie restriction", q.replace("time restricted", "")
        ):
            return ["35443107"]
        return ["41586347"]
    if re.search(r"\b(?:a1c|hba1c)\b", q) and "timet" not in q:
        return ["a1c"]
    if "singlecase" in q:
        if re.search(r"pool|series|combin|aggregat|scor|compar|compil|bayesian", q):
            return ["38283071", "25976162", "32107202"]
        if re.search(r"report|diary|record|adherence", q):
            return ["25976162", "32107202", "38283071"]
        return ["32107202", "25976162", "38283071"]
    scored = []
    phrase = f" {q} "
    for key, row in index.items():
        if "edition" in row:
            continue
        words = {normalise(w) for w in row["keywords"]}
        if key == "did" and not re.search(r"\bDID\b", question):
            words.discard("did")
        hits = [w for w in words if f" {w} " in phrase]
        if hits:
            score = sum(len(w.split()) ** 2 for w in hits)
            scored.append((score, key))
    scored.sort(key=lambda pair: -pair[0])
    return [key for score, key in scored[:3] if score == scored[0][0]]


def ranges(row):
    """Describe the frozen aggregate table without inferring a distribution."""
    lines = []
    spans = {}
    for species, (count, low, high) in row["groups"].items():
        width = Decimal(high) - Decimal(low)
        spans[species] = width
        lines.append(f"{species} · n={count}, {low}% to {high}%, span {width} pp.")
    widest = max(spans, key=spans.get)
    lines.append(f"Widest span · {widest}, {spans[widest]} percentage points.")
    return "\n".join(lines)


def calculation(row):
    """Use integer inputs for exact count checks and rounding to whole percentages."""
    obs = row["observations"]
    if row["id"] == "19587680":
        lines = []
        for sex, control, treated, reported in obs:
            delta = treated - control
            rounded = (200 * delta + control) // (2 * control)
            if rounded != reported:
                raise ValueError("Reported and derived percentages disagree")
            lines.append(
                f"{sex.capitalize()} mice, pooled sites · {control} to {treated} days. "
                f"100 × ({treated} − {control}) / {control} rounds to {rounded}%."
            )
        lines.append("Age at 90% mortality differs from average lifespan in DrugAge.")
        return " ".join(lines)
    if row["id"] == "29897866":
        oil, nuts, control = (obs[k] for k in ("olive_oil", "nuts", "control"))
        total = oil + nuts + control
        if total != obs["reported_total"]:
            raise ValueError("Inconsistent event total")
        return (
            f"Primary events · {oil} (olive oil) + {nuts} (nuts) + {control} (control) "
            f"= {total}, matching the reported total. "
            "The adjusted hazard ratios require the study analysis."
        )
    raise ValueError("No calculation for this endpoint")


def reference(row):
    result = {
        k: row[k] for k in ("id", "url", "doi", "locator", "correction") if k in row
    }
    return result


def framework(row, index):
    year = row["edition"]
    cohort = sorted(
        (c for c in index.values() if "edition" in c and c["edition"] <= year),
        key=lambda c: c["edition"],
    )
    prior = set()
    steps = []
    for c in cohort:
        members = c["members"]
        if len(set(members)) != len(members) or not prior.issubset(members):
            raise ValueError("Unexpected framework transition")
        new = [m for m in members if m not in prior]
        steps.append(
            f"{c['edition']} ({len(members)}) "
            + ("added " if prior else "included ")
            + ", ".join(new)
            + "."
        )
        prior = set(members)
    lead = "Kroemer" if year == 2025 else "López-Otín"
    return {
        "summary": f"{len(prior)} in the {year} framework from {lead} and colleagues.",
        "finding": "\n".join(steps),
        "limit": row["limit"],
        "sources": [reference(c) for c in reversed(cohort)],
    }


def answer(question, *, technical=False):
    """Only the installed snapshot supplies output text and references."""
    if (
        type(question) is not str
        or not question.strip() or len(question) > 500
        or type(technical) is not bool
    ):
        raise ValueError("Expected one research question")
    index = lookup_catalog()
    results = []
    for key in rank(question, index):
        row = index[key]
        if "edition" in row:
            item = framework(row, index)
        else:
            item = {
                "summary": row["summary"],
                "finding": row["finding"],
                "limit": row["limit"],
                "sources": [reference(row)],
            }
            if key == "purpose":
                item["sources"] = [
                    {"id": pmid, "locator": "PMID " + pmid,
                     "url": f"https://pubmed.ncbi.nlm.nih.gov/{pmid}/"}
                    for pmid in ("26630073", "42166433")
                ]
            if technical and "groups" in row:
                item["calculation"] = ranges(row)
                item["snapshot"] = row["corpus_sha256"]
            if "notice" in row:
                item["notice"] = row["notice"]
            if technical and "observations" in row:
                item["calculation"] = calculation(row)
            if not technical:
                del item["finding"]
        results.append({"topic": row["topic"], **item})
    return {
        "version": VERSION,
        "review": "candidate",
        "status": "matched" if results else "no_match",
        "results": results,
    }


def handle(payload):
    """A public knowledge-only operation. No channel, user, history or action claims."""
    if type(payload) is not dict or set(payload) not in (
        {"question"},
        {"question", "technical"},
    ):
        raise ValueError("Unexpected input")
    return answer(payload["question"], technical=payload.get("technical", False))


# Public teaching prompts. Select by vetted topic only. Never interpolate a question.
def next_question(topic):
    if topic.startswith("Shilajit"):
        return "What would you most want to see change in daily life, beyond a laboratory measurement?"
    if topic.startswith("Hallmarks of ageing"):
        return "Here’s what I find interesting. When a new hallmark is proposed, what would convince us it helps drive ageing rather than simply accompanying it?"
    if topic == "Designing an N-of-1 study":
        return "What change would you actually welcome in your day, and what part of your routine would you want to keep?"
    if topic == "Reporting an N-of-1 study":
        return "Which days went differently from plan? Those are often the ones I’d want to understand first."
    if topic == "Combining N-of-1 studies":
        return "If one person slept better and another slept worse, what would their average hide?"
    if topic == "Optimism and survival to older age":
        return "I’d look in both directions. Could feeling healthier change how someone imagines their future?"
    if topic in {"Social relationships and survival", "Loneliness and social isolation"}:
        return "Who feels connected, and who simply has a busy calendar? I’d want to know which one the study measured."
    if topic.startswith("Eating windows") or topic.startswith("Meal timing"):
        return "If the timing of meals changed, did the amount people ate change too?"
    if topic.startswith(("Rapamycin", "Metformin")):
        return "Before carrying this result across species, I’d ask which outcome we’d need to see in people."
    if topic == "Blockchains and external data":
        return "Suppose the reading was wrong before it reached the ledger. How would we know?"
    if topic == "Quantum simulation and drug discovery":
        return "Which prediction could we take from the simulation and check in the lab?"
    return None


def render(result):
    lines = [f"ELARA  ·  {result['version']}  ·  Research preview"]
    if not result["results"]:
        lines.append(
            "I don’t have a source for that in this edition. Try a publication ID, or run research.py without a question to see what I can cover."
        )
    for row in result["results"]:
        lines.extend(["", row["topic"], row["summary"]])
        if row.get("finding"):
            lines.append(row["finding"])
        if "calculation" in row:
            lines.append("Calculation · " + row["calculation"])
        if "snapshot" in row:
            lines.append("Frozen corpus SHA-256 · " + row["snapshot"])
        if "notice" in row:
            lines.append("Source history · " + row["notice"])
        lines.append("Limit · " + row["limit"])
        for src in row["sources"]:
            lines.append(f"{src['locator']} · {src['url']}")
            if "doi" in src:
                lines.append("https://doi.org/" + src["doi"])
            if "correction" in src:
                lines.append("Correction · " + src["correction"])
    if result["results"]:
        follow_up = next_question(result["results"][0]["topic"])
        if follow_up:
            lines.extend(["", "A question to explore", follow_up])
    return "\n".join(lines)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("question", nargs="*")
    parser.add_argument("--technical", action="store_true")
    parser.add_argument("--json", action="store_true")
    parser.add_argument("--demo", action="store_true")
    args = parser.parse_args()
    if args.demo:
        for q in (
            "How many hallmarks of aging are there?",
            "Does time-restricted eating help people live longer?",
            "Rapamycin in mice",
            "DrugAge rapamycin",
            "DrugAge metformin",
            "PREDIMED",
            "US POINTER",
            "What does HbA1c measure?",
            "Optimism",
            "Algorithmic bias",
            "How do I combine N of 1 studies?",
            "How do oracles connect a blockchain to external data?",
            "What is quantum biology?",
        ):
            print("\n" + q)
            print(render(answer(q, technical=True)))
    elif args.question:
        result = answer(" ".join(args.question), technical=args.technical)
        print(json.dumps(result, ensure_ascii=False) if args.json else render(result))
    else:
        index = lookup_catalog()
        print(
            "ELARA",
            VERSION,
            "·",
            len(index),
            "source summaries · CC BY 4.0 · review pending",
        )
        for domain, n in sorted(Counter(c["domain"] for c in index.values()).items()):
            print(f"\n{domain} ({n})")
            for c in index.values():
                if c["domain"] == domain:
                    print(c["id"], c["question"])


if __name__ == "__main__":
    import sys

    # Isolated mode ignores PYTHONUTF8. Keep redirected output portable.
    if not sys.stdout.isatty():
        sys.stdout.reconfigure(encoding="utf-8")

    main()

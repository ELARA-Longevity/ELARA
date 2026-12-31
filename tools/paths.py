"""Offline cross-topic discovery and a publication-level PLN assumption check."""
import argparse
import io
import os
import re
import sys
from collections import defaultdict
from contextlib import redirect_stdout
from fractions import Fraction as F
from itertools import combinations
from pathlib import Path

from . import appraisal, catalogue, pln
from .review_sources import require

# Original abstract notes for a small, deliberately selected teaching set.
NOTES = {
    "25104777": "Purpose in life was associated with accelerometer-measured physical activity in volunteers.",
    "28273480": "Some exercise training programmes improved skeletal muscle mitochondrial respiration.",
    "26630073": "A meta-analysis linked higher purpose in life with lower mortality.",
    "42166433": "The association between life purpose and longevity was sensitive to baseline health adjustment.",
    "37372699": "Researchers studied purpose in life and social support as possible pathways between spirituality and mortality.",
    "24866862": "Structured physical activity reduced major mobility disability in the LIFE trial.",
    "26305648": "The LIFE trial found no significant difference on the main cognitive tests after exercise versus health education.",
    "39518560": "A hip fracture registry recorded walking ability and in-hospital mortality among centenarians and younger patients.",
}
ALLOWED = {"xml_review", "metadata_only", "eligible", "identifier_review", "rights_review"}
TOPICS = sorted(set(catalogue.TERMS) - {"human", "mouse"})


# A public question is reduced to controlled topics. No raw input is logged.
ALIASES = {"purpose": "meaning", "movement": "activity", "mitochondrial health": "mitochondria",
           "lifespan": "longevity", "thinking": "cognition", "well-being": "wellbeing",
           "religion": "faith", "social ties": "connection"}
LABELS = {"meaning": "sense of purpose", "activity": "physical activity",
          "mitochondria": "mitochondrial function", "longevity": "survival",
          "social": "social support or isolation", "faith": "religious participation",
          "physiology": "physiological measures", "oldest": "exceptional longevity"}
# Only these specific abstract notes have human-labelled activity roles.
ACTIVITY = {"25104777": "observed movement", "28273480": "assigned training",
            "39518560": "postoperative outcome", "24866862": "assigned training",
            "26305648": "assigned training"}


def eligible(row):
    return (row["claim_review"] == "pending" and not row["revision_flags"]
            and row["status"] in ALLOWED and "notice" not in row["design_tags"])


def compound_question(text):
    require(type(text) is str and 0 < len(text) <= 500)
    if not re.search(r"\bhallmarks? of age?ing\b", text, re.I):
        return None
    match = re.search(r"\bsupplement\s+([a-z][a-z0-9-]{1,48})(?=\s|[?.!,]|$)", text, re.I)
    if match:
        return match[1].lower()
    return None


class CompoundScan:
    """Literal search only. The term and text never enter the checkpoint."""
    def __init__(self, term, held=None):
        from research import catalog
        require(re.fullmatch("[a-z][a-z0-9-]{1,48}", term))
        self.term = re.compile(r"(?<![\w-])" + re.escape(term) + r"(?![\w-])", re.I)
        self.held = held
        self.hits = {}
        self.blocked = 0
        self.members = catalog()["40250404"]["members"]
        self.cues = {
            "inflammation markers": r"\b(?:inflammation|hs-?crp|c-reactive protein)\b",
            "matrix biology": r"\b(?:extracellular matrix|ecm)\b",
            "mitochondrial terms": r"\bmitochondri(?:a|al|on)\b",
            "senescence terms": r"\bsenescen(?:t|ce)\b",
        }

    def observe(self, key, row, parts):
        require(catalogue.lit.PUBLIC_ID.fullmatch(key))
        if key == self.held or not eligible(row):
            self.blocked += 1
            return
        locations = []
        exact, cues = set(), set()
        for at, text in parts:
            if not self.term.search(text):
                continue
            require(re.fullmatch(r"title|abstract|body/[0-9]+", at))
            locations.append(at)
            if at == "title":
                continue
            for sentence in appraisal.BREAK.split(text):
                if self.term.search(sentence):
                    exact.update(x for x in self.members if x in sentence.casefold())
                    cues.update(label for label, rx in self.cues.items() if re.search(rx, sentence, re.I))
        if locations:
            self.hits[key] = (locations, sorted(exact), sorted(cues))

    def report(self):
        print("Local literal matches", len(self.hits), "| records excluded before search", self.blocked)
        for key, (locs, exact, cues) in sorted(self.hits.items())[:10]:
            print("PMID", key, *locs[:3], "| hallmark wording", exact, "| related terms", cues)
        print("Same-sentence terms only. No direction, efficacy or slowing of ageing established.")
        if not self.hits:
            print("No match in searchable text. Unavailable text, aliases and held records remain unresolved.")


def parse_question(text):
    require(type(text) is str and 0 < len(text) <= 500)
    hits = [(m.start(), m.lastgroup) for m in catalogue.PATTERN.finditer(text)]
    for word, tag in ALIASES.items():
        hits.extend((m.start(), tag) for m in re.finditer(r"\b"+re.escape(word)+r"\b", text, re.I))
    if re.search(r"\bblockchain\b", text, re.I):
        hits = [(i, "blockchain" if t == "privacy" and
                 text[i:i+10].lower() == "blockchain" else t) for i, t in hits]
    tags = list(dict.fromkeys(t for _, t in sorted(hits) if t in TOPICS))
    require(len(tags) == 2)
    return tuple(tags)


def teaching_set():
    for key, text in NOTES.items():
        trial = ["NCT01072500"] if key in ("24866862", "26305648") else []
        parts = catalogue.project([("abstract", text)], assess=True)
        parts[0]["_trials"] = trial
        yield key, dict(status="metadata_only", claim_review="pending", revision_flags=[],
                        design_tags=["meta_analysis"] if key == "26630073" else [], sections=parts)


class Graph:
    def __init__(self, records, held=None):
        require(held is None or held in records)
        self.ids = set()
        self.mentions = defaultdict(set)
        self.trials = defaultdict(set)
        self.links = defaultdict(dict)
        self.excluded = 0
        for key, row in sorted(records.items()):
            require(catalogue.lit.PUBLIC_ID.fullmatch(key))
            if key == held or not eligible(row):
                self.excluded += 1
                continue
            for part in row["sections"]:
                self.trials[key].update(part["_trials"])
                if part["at"] == "title":
                    continue
                self.ids.add(key)
                for tag in part["mentions"]:
                    self.mentions[tag].add(key)
                for span in part["_spans"]:
                    for edge in combinations(sorted(set(span["tags"]) & set(TOPICS)), 2):
                        self.links[edge].setdefault(key, []).append((
                            part["at"], span["number"], span["sha256"],
                            appraisal.route(row["design_tags"], span["cues"])))

    def edge(self, a, b):
        return self.links.get(tuple(sorted((a, b))), {})

    def paths(self, a, c):
        require(a in TOPICS and c in TOPICS and a != c)
        found = []
        def visit(path):
            if self.edge(path[-1], c):
                found.append(path + (c,))
            if len(path) < 3:
                for b in TOPICS:
                    if b not in path and b != c and self.edge(path[-1], b):
                        visit(path + (b,))
        visit((a,))
        return sorted(found, key=lambda p: (len(p), -min(len(self.edge(x, y))
                              for x, y in zip(p, p[1:])), p))

    def overlaps(self, path):
        seen, trials, repeated, shared = set(), set(), set(), set()
        for a, b in zip(path, path[1:]):
            keys = set(self.edge(a, b))
            codes = {n for k in keys for n in self.trials[k]}
            repeated.update(seen & keys)
            shared.update(trials & codes)
            seen.update(keys)
            trials.update(codes)
        return len(repeated), len(shared)

    def audit(self, start, bridge, end):
        # The sampling unit is a publication. Never substitute participants.
        a, b, c = (self.mentions[t] for t in (start, bridge, end))
        if not a or not b or 100*len(b) > 99*len(self.ids):
            return None
        inputs = dict(A=F(len(a), len(self.ids)), B=F(len(b), len(self.ids)),
                      C=F(len(c), len(self.ids)), B_given_A=F(len(a & b), len(a)),
                      C_given_B=F(len(b & c), len(b)))
        result = pln.audit(inputs, assume_independence=True)
        result["observed"] = F(len(a & c), len(a))
        lo, hi = result["bounds"]
        require(lo <= result["observed"] <= hi)
        return result


def investigate(graph, path):
    """Generate a falsifiable question and distinguish role and origin gaps."""
    labels = [LABELS.get(t, t) for t in path]
    a, c = labels[0], labels[-1]
    issues = []
    blocked = False
    repeated, shared = graph.overlaps(path)
    if repeated or shared:
        issues.append("Check common papers or trials before treating links as independent.")
    if "activity" in path:
        roles = {ACTIVITY[k] for x, y in zip(path, path[1:]) if "activity" in (x, y)
                 for k in graph.edge(x, y) if k in ACTIVITY}
        if any(set(graph.edge(x, y)) == {"39518560"} for x, y in zip(path, path[1:])
               if "activity" in (x, y)):
            blocked = True
        if "postoperative outcome" in roles:
            issues.append("Walking after surgery is an outcome. Exclude it as evidence of habitual exercise.")
        if {"observed movement", "assigned training"} <= roles:
            issues.append("Observed movement and assigned training are different exposures.")
    for x, y in zip(path, path[1:]):
        if any(r[-1] == "check_uncertainty" for items in graph.edge(x, y).values() for r in items):
            issues.append("Review uncertainty or negation before assigning a direction.")
            break
    if {"oldest", "longevity"}.intersection(path[1:-1]):
        issues.append("Survival or age group cannot be assumed to be an intermediate mechanism.")
        blocked = True
    if blocked:
        return dict(issues=issues, status="role mismatch", confidence=None,
                    approved_for_inference=False)
    middle = " and ".join(labels[1:-1])
    question = f"Could {a} and {c} be associated"
    question += f" through {middle}?" if middle else " in the same population?"
    alternative = f"Could a common cause explain both {a} and {c}?"
    test = f"Compare both time orders for {a} and {c} with repeated measurements."
    if middle:
        test += f" Measure {middle} between them and compare models with and without it."
    if {"longevity", "oldest"}.intersection((path[0], path[-1])):
        test = "Define eligibility at baseline and measure predictors before follow-up for the endpoint."
    if "meaning" in path:
        alternative = "Could baseline health influence both purpose and the other measures?"
        test += " Check sensitivity to baseline health."
    return dict(question=question, alternative=alternative, test=test, issues=issues,
                status="question only", approved_for_inference=False, confidence=None)


def show(graph, a, c, public):
    print("Topics in mention order", a, "+", c)
    paths = graph.paths(a, c)
    print("Readable records", len(graph.ids), "| excluded", graph.excluded,
          "| candidate paths", len(paths))
    print("Direct same-sentence PMIDs", len(graph.edge(a, c)))
    if not paths:
        print("No path within three links in this sample.")
        return
    for path in paths[:3]:
        print(" + ".join(path), "| shared PMIDs / trial IDs across links:", *graph.overlaps(path))
    indirect = [p for p in paths if len(p) > 2]
    path = next((p for p in indirect if not {"longevity", "oldest"}.intersection(p[1:-1])),
                paths[0])
    print("Inspect", " + ".join(path))
    for x, y in zip(path, path[1:]):
        edge = graph.edge(x, y)
        k = min(edge)
        at, number, sha, route = edge[k][0]
        print(x, "+", y, "| PMIDs", len(edge), "| example", k, at, number, route, sha[:12])
        if public:
            print(NOTES[k], "https://pubmed.ncbi.nlm.nih.gov/" + k + "/")
    if len(path) == 3:
        result = graph.audit(*path)
        if result:
            print("Publication tags only | P(end tag given start tag)")
            print("Logical bounds", *map(str, result["bounds"]), "| PLN under conditional independence",
                  result["strength"], "| observed", result["observed"])
        else:
            print("PLN calculation outside supported range.")
    if set(path) <= {"meaning", "activity", "mitochondria", "longevity", "wellbeing",
                    "social", "cognition", "sleep", "faith", "frailty", "physiology",
                    "joy", "connection", "agency", "oldest", "experience"}:
        plan = investigate(graph, path)
        for warning in plan["issues"]:
            print("Caution:", warning)
        if plan["status"] == "role mismatch":
            print("Hypothesis withheld: an intermediate role needs review.")
        else:
            print("Hypothesis prompt:", plan["question"])
            print("Alternative:", plan["alternative"])
            print("Proposed check:", plan["test"])
    else:
        print("Define measurable variables for these domains before proposing a study.")
    print("Review population, timing and endpoint compatibility. Independence unknown.")


def main():
    os.umask(0o077)
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("start", choices=TOPICS, nargs="?", default="meaning")
    parser.add_argument("end", choices=TOPICS, nargs="?", default="mitochondria")
    parser.add_argument("--withhold")
    parser.add_argument("--compound", help="Single public compound name for local hallmark screening")
    parser.add_argument("--ask", action="store_true", help="Read one question from stdin")
    parser.add_argument("--local", nargs=2, type=Path, metavar=("CACHE", "ORIGINAL"))
    args = parser.parse_args()
    if args.ask:
        if sys.stdin.isatty():
            print("Ask about two topics without personal details:", flush=True)
        try:
            question = sys.stdin.readline(502).rstrip("\n")
            args.compound = compound_question(question)
            if not args.compound:
                args.start, args.end = parse_question(question)
        except ValueError:
            parser.exit(2, "Please name exactly two recognised topics. Try purpose and exercise.\n")
    def run(records):
        graph = Graph(records)
        print("Local literature" if args.local else "Selected teaching notes | abstract paraphrases")
        show(graph, args.start, args.end, not args.local)
        if args.withhold:
            held = Graph(records, args.withhold)
            print("Simulated withdrawal", args.withhold)
            show(held, args.start, args.end, not args.local)
        print("Discovery only. No biological probability, causal conclusion or confidence assigned.")
    try:
        if args.compound:
            if not args.local:
                parser.exit(2, "Compound search needs --local CACHE ORIGINAL. No remote request made.\n")
            scan = CompoundScan(args.compound.lower(), args.withhold)
            with redirect_stdout(io.StringIO()):
                catalogue.build(*(p.absolute() for p in args.local), observe=scan.observe)
            scan.report()
        elif args.local:
            result = io.StringIO()
            def capture(rows):
                with redirect_stdout(result):
                    run(rows)
            with redirect_stdout(io.StringIO()):
                catalogue.build(*(p.absolute() for p in args.local), before_appraisal=capture)
            print(result.getvalue(), end="")
        else:
            run(dict(teaching_set()))
    except Exception as exc:
        parser.exit(1, f"Discovery incomplete ({type(exc).__name__}). Check topics, PMID and inputs.\n")


if __name__ == "__main__":
    main()

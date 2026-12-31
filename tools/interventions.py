"""Audit the private PMID catalogue. Only fixed public IDs may leave this command."""
import argparse
import contextlib
import io
import re
from collections import defaultdict
from pathlib import Path

from research import interventions
from . import catalogue, registry
from .paths import eligible

# Extra discovery terms do not inherit a related intervention's clinical findings.
EXTRA = {
    "botanicals": "berberine|ashwagandha|curcumin|resveratrol",
    "nutrition": "omega 3|magnesium supplementation|spermidine|taurine|urolithin a",
    "precursors": "nmn|nicotinamide mononucleotide",
    "peptides": "bpc 157|epitalon|thymosin alpha 1|ghk cu",
    "cold": "whole body cryotherapy",
    "light": "low level laser therapy|near infrared therapy",
    "infusions": "intravenous nad|intravenous vitamin c|intravenous glutathione",
    "genes": "gene editing|partial reprogramming",
    "senescence": "fisetin|senomorphics",
    "safety": "adverse events|adverse effects|contraindications|drug interactions",
    "metabolic": "time restricted eating|intermittent fasting|ketogenic diet",
    "recovery": "intermittent hypoxia|remote ischemic conditioning|compression therapy",
    "microbiome": "probiotics|prebiotics|fecal microbiota transplantation",
    "neuro": "vagus nerve stimulation|neurofeedback",
}


def clean(text):
    return re.sub("[^a-z0-9]+", " ", text.casefold()).strip()


class Audit:
    def __init__(self, cards):
        terms = defaultdict(set)
        for row in cards.values():
            terms[row["group"]].update(map(clean, row["keywords"]))
        for group, extra in EXTRA.items():
            terms[group].update(extra.split("|"))
        self.patterns = {g: re.compile(r"\b(?:" + "|".join(map(re.escape, sorted(t))) + r")\b")
                         for g, t in terms.items()}
        self.counts = {g: [0, 0, 0, 0] for g in terms}

    def observe(self, key, row, parts):
        text = defaultdict(list)
        for loc, value in parts:
            text[loc.split("/")[0]].append(clean(value))
        for group, pattern in self.patterns.items():
            places = {loc for loc, lines in text.items() if any(map(pattern.search, lines))}
            if not places:
                continue
            counts = self.counts[group]
            counts[0] += 1
            if eligible(row):
                counts[1] += int("abstract" in places)
                counts[2] += int("body" in places)
            else:
                counts[3] += 1


def run(folder, original, fetch=False):
    cards = interventions()
    audit = Audit(cards)
    if fetch:
        registry.add(folder, "interventions", sorted(cards), recover=True)
    with contextlib.redirect_stdout(io.StringIO()):
        catalogue.build(folder, original, observe=audit.observe)
    known = registry.collect(folder)[1]
    print("Registered anchors", len(cards.keys() & known.keys()), "of", len(cards))
    print("PMID mentions | total | searchable abstract | searchable body | excluded")
    for group, counts in sorted(audit.counts.items()):
        print(group, *counts)
    print("Overlapping term matches only. Safety terms are corpus-wide. No approvals.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("original", type=Path)
    parser.add_argument("--fetch", action="store_true", help="Request missing anchor metadata")
    args = parser.parse_args()
    try:
        run(args.folder.absolute(), args.original.absolute(), args.fetch)
    except (OSError, ValueError, KeyError, TypeError) as exc:
        parser.exit(1, "Audit incomplete (" + type(exc).__name__ + "). Preserve receipts.\n")

"""Offline, closed-catalogue evidence review. No executable graph expressions."""

import json
from dataclasses import dataclass
from research import DIGEST, catalog


@dataclass(frozen=True)
class Observation:
    pmid: str
    cohort: str
    population: str
    intervention: str
    endpoint: str
    result: str

    @property
    def context(self):
        return self.population, self.intervention, self.endpoint


# Reviewed code controls identifiers. Neither article prose nor caller input
# supplies predicates, execution instructions, truth values or permissions.
_FACTS = {
    "pace": Observation("37118425", "calerie", "human", "calorie_restriction",
                        "dunedinpace", "slower"),
    "pheno": Observation("37118425", "calerie", "human", "calorie_restriction",
                         "phenoage", "not_significant"),
    "grim": Observation("37118425", "calerie", "human", "calorie_restriction",
                        "grimage", "not_significant"),
    "mouse_f": Observation("19587680", "itp2009", "mouse_female", "rapamycin",
                           "age_at_90pct_mortality", "higher"),
    "mouse_m": Observation("19587680", "itp2009", "mouse_male", "rapamycin",
                           "age_at_90pct_mortality", "higher"),
}


def _assess(rows, context):
    """Directional review only. Context equality is necessary, never sufficient."""
    matched = {x for x in rows if x.context == context}
    results = {x.result for x in matched}
    if not matched:
        return "insufficient"
    if results == {"not_significant"}:
        return "inconclusive"
    if {"higher", "lower"} <= results or {"slower", "faster"} <= results:
        return "conflicting_directions"
    if len(results) > 1:
        return "mixed_review"
    return "reported_direction"


def review(keys):
    if (type(keys) is not list or not 1 <= len(keys) <= 64
            or any(type(k) is not str or k not in _FACTS for k in keys)):
        raise ValueError("Unknown evidence selection")
    cards = catalog()
    selected = {key: _FACTS[key] for key in sorted(set(keys))}
    records = []
    for key, fact in selected.items():
        card = cards[fact.pmid]
        records.append({
            "id": key, "pmid": fact.pmid, "doi": card["doi"],
            "locator": card["locator"], "correction": card.get("correction"),
            "dependency_group": fact.cohort,
            "atom": ["ReportedOutcome", *fact.context, fact.result],
            "truth_value": None, "review": "candidate",
        })
    rows = list(selected.values())
    questions = sorted({x.context for x in rows} | {
        ("human", "calorie_restriction", "lifespan"),
        ("human", "rapamycin", "lifespan")})
    return {"schema": 1, "atlas_sha256": DIGEST, "records": records,
            "publication_count": len({x.pmid for x in rows}),
            "dependency_groups": len({x.cohort for x in rows}),
            "assessments": [{"context": ctx, "status": _assess(rows, ctx)}
                            for ctx in questions],
            "approved_for_inference": False, "approved_for_distribution": False}


if __name__ == "__main__":
    print(json.dumps(review(list(_FACTS)), sort_keys=True, indent=2))

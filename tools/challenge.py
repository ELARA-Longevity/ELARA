"""Offline counterexamples. Study roles are manually curated, never inferred."""
from .catalogue import annotations
from .appraisal import overlaps
from .revisions import propagate
from .review_sources import require

# Original teaching paraphrases of the abstract, PMID 39518560.
FRACTURE = {
    "population": "centenarians with hip fracture",
    "comparison": "age groups",
    "primary": "in-hospital mortality",
    "secondary": "walking ability after surgery and quality of life",
}


def assess(roles, exposure, endpoint):
    require(set(roles) == set(FRACTURE) and all(type(v) is str and v.strip()
                                               for v in roles.values()))
    require(all(type(v) is str and v.strip() for v in (exposure, endpoint)))
    gaps = []
    if exposure != roles["comparison"]:
        gaps.append("comparison")
    if endpoint != roles["primary"]:
        gaps.append("primary endpoint")
    return {"missing_match": gaps, "status": "out of scope" if gaps else "review design",
            "truth_value": None, "approved_for_inference": False}


def main():
    print("Does walking help people live to 100?")
    print("Study   https://pubmed.ncbi.nlm.nih.gov/39518560/")
    tags = annotations(" ".join(FRACTURE.values()))
    print("Matches", ", ".join(tags))
    for role, value in FRACTURE.items():
        print(f"  {role:12} {value}")
    test = assess(FRACTURE, "habitual walking", "survival to age 100")
    print("Decision", test["status"], "| unmatched", ", ".join(test["missing_match"]))
    print("Walking was assessed after the fracture. Follow-up concerns hospital survival.")
    print("Next question: did a cohort measure walking before follow-up to age 100?")
    print()
    print("Dependency stress test (synthetic)")
    groups = {"NCT00000001": ["1", "2"], "NCT00000002": ["2", "3"]}
    print("Three reports. Overlap groups to investigate:", len(overlaps(groups)))
    deps = {"claim/a": ["pmid/1", "pmid/2"], "claim/b": ["pmid/3"],
            "summary/joint": ["claim/a", "claim/b"]}
    affected = propagate({"2": ["review_correction"]}, deps)
    print("Simulated correction to report 2. Suspend:", ", ".join(sorted(affected)))
    print("Unaffected:", ", ".join(sorted(deps.keys() - affected.keys())))
    print("Independence unknown. No effect or probability assigned.")


if __name__ == "__main__":
    main()

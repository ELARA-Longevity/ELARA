"""Exact, three-event PLN simple deduction strength and assumption audit."""
from fractions import Fraction as F
from .review_sources import require

KEYS = ("A", "B", "C", "B_given_A", "C_given_B")


def audit(inputs, *, assume_independence=False, suspended=()):
    """A single coherent synthetic population. No external expressions evaluated."""
    require(type(assume_independence) is bool and set(inputs) == set(KEYS))
    require(type(suspended) in (tuple, list) and set(suspended) <= set(KEYS))
    out = dict(strength=None, confidence=None, bounds=None, approved_for_inference=False)
    if suspended:
        return dict(out, status="suspended", blocked=sorted(set(suspended)))
    if any(v is None for v in inputs.values()):
        return dict(out, status="missing premise")
    a, b, c, ab, bc = (inputs[k] for k in KEYS)
    require(all(type(v) is F and 0 <= v <= 1 for v in inputs.values()))
    require(a > 0 and 0 < b <= F(99, 100))
    # Partition the population into B and its complement. Within each part,
    # bound the joint mass of A and C using only their known marginal masses.
    strata = [(b, a * ab, b * bc), (1 - b, a * (1 - ab), c - b * bc)]
    low = high = estimate = F(0)
    for mass, left, right in strata:
        require(0 <= left <= mass and 0 <= right <= mass)
        low += max(F(0), left + right - mass)
        high += min(left, right)
        if assume_independence:
            estimate += left * right / mass
    out.update(bounds=(low / a, high / a), status="bounds only")
    if assume_independence:
        require(low <= estimate <= high)
        out.update(strength=estimate / a, status="conditional independence assumed")
    return out


def atoms(inputs):
    """Fixed-symbol MeTTa data representation. No evaluation, no invented confidence."""
    result = audit(inputs, assume_independence=True)
    require(result["strength"] is not None)
    for key, value in [*((k, inputs[k]) for k in KEYS), ("C_given_A", result["strength"])]:
        yield f"(DemoStrength {key} {value.numerator} {value.denominator})"


def example():
    return dict(zip(KEYS, map(F, ("1/2", "1/2", "1/2", "4/5", "7/10"))))


def main():
    data = example()
    print("Synthetic events only | query P(C given A)")
    for atom in list(atoms(data))[:-1]:
        print(atom)
    lo, hi = audit(data)["bounds"]
    print(f"Without conditional independence: {lo} to {hi}")
    print("Assume A and C independent within both B strata:")
    print(list(atoms(data))[-1])
    print("Withdraw C_given_B:", audit(data, suspended=["C_given_B"])["status"])
    print("Confidence unassigned. No empirical claim.")


if __name__ == "__main__":
    main()

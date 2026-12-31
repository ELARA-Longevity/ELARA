"""Recompute group extrema on a local, source-normalised DrugAge Build 5 export."""

import argparse
import json
from decimal import Decimal, InvalidOperation
from pathlib import Path

# Historical aggregate regression targets, not reconstructed observations.
EXPECTED = {
    "rapamycin": {
        "Caenorhabditis elegans": (8, "14.14", "26"),
        "Drosophila melanogaster": (5, "4.29", "38.4"),
        "Mus musculus": (24, "0", "26"),
    },
    "metformin": {
        "Acheta domesticus": (2, "39", "79"),
        "Caenorhabditis elegans": (20, "-4.7", "57.3"),
        "Drosophila melanogaster": (21, "-66", "17.24"),
        "Mus musculus": (9, "-14", "38"),
        "Nothobranchius guentheri": (1, "34.7", "34.7"),
        "Rattus norvegicus": (1, "2.3", "2.3"),
    },
}


def aggregate(rows, compound):
    groups = {}
    seen = set()
    for row in rows:
        if (
            set(row)
            != {"id", "build", "compound", "species", "average_lifespan_change_pct"}
            or row["build"] != "DrugAge 5"
            or row["compound"] != compound
        ):
            raise ValueError("Scope mismatch")
        key = row["id"]
        if type(key) is not str or not key.strip() or key in seen:
            raise ValueError("Duplicate or invalid ID")
        seen.add(key)
        field = row["average_lifespan_change_pct"]
        if type(field) is not str or not 0 < len(field) < 32:
            raise ValueError("Expected a decimal string")
        n = Decimal(field)
        if not n.is_finite() or abs(n) > 100000 or n.as_tuple().exponent < -12:
            raise ValueError("Invalid value")
        groups.setdefault(row["species"], []).append((n, key))
    result = {}
    for species, pairs in groups.items():
        nums = [n for n, _ in pairs]
        low, high = min(nums), max(nums)
        result[species] = (
            len(nums),
            low,
            high,
            sorted(k for n, k in pairs if n == low),
            sorted(k for n, k in pairs if n == high),
        )
    return result


def verify(rows, compound):
    observed = aggregate(rows, compound)
    expected = {
        s: (n, Decimal(low), Decimal(high))
        for s, (n, low, high) in EXPECTED[compound].items()
    }
    if {s: v[:3] for s, v in observed.items()} != expected:
        raise ValueError("Unexpected groups or values")
    return observed


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("compound", choices=EXPECTED)
    parser.add_argument("--records", type=Path)
    args = parser.parse_args()
    if args.records:
        try:
            with args.records.open(encoding="utf-8") as fp:
                verify((json.loads(line) for line in fp), args.compound)
        except (
            OSError,
            InvalidOperation,
            KeyError,
            TypeError,
            ValueError,
            RecursionError,
        ):
            parser.exit(1, "Input did not match the frozen reference.\n")
        print(
            "Local counts and extrema matched. Endpoint identities need separate verification."
        )
    else:
        print("Frozen aggregate targets only. No raw records loaded.")
    total = 0
    for species, (n, low, high) in EXPECTED[args.compound].items():
        print(
            f"{species} · {n} records · {low}% to {high}% · span {Decimal(high) - Decimal(low)} percentage points"
        )
        total += n
    print(
        total,
        "indexed animal records. These ranges cannot establish pooled effects or human lifespan benefit.",
    )


if __name__ == "__main__":
    main()

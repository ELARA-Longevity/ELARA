"""Descriptive comparison of paired period summaries, with explicit reporting gaps."""

from dataclasses import dataclass
from math import isfinite
from statistics import mean, stdev


@dataclass(frozen=True)
class Protocol:
    outcome: str
    unit: str
    period: str
    comparator: str
    exposure: str
    lower_is_better: bool
    meaningful_change: float


@dataclass(frozen=True)
class Pair:
    order: str
    baseline: float | None
    alternative: float | None
    adherent: bool | None
    carryover_concern: bool | None
    adverse_event: bool | None


def number(x):
    return type(x) in (float, int) and isfinite(x)


def describe(protocol, pairs):
    if (
        not pairs
        or not all(
            type(s) is str and s.strip()
            for s in (
                protocol.outcome,
                protocol.unit,
                protocol.period,
                protocol.comparator,
                protocol.exposure,
            )
        )
        or protocol.comparator == protocol.exposure
    ):
        raise ValueError("Missing protocol or periods")
    if (
        type(protocol.lower_is_better) is not bool
        or not number(protocol.meaningful_change)
        or protocol.meaningful_change <= 0
    ):
        raise ValueError("Specify direction and a positive threshold in advance")
    deltas = []
    for p in pairs:
        if p.order not in ("AB", "BA") or any(
            x is not None and type(x) is not bool
            for x in (p.adherent, p.carryover_concern, p.adverse_event)
        ):
            raise ValueError("Invalid sequence or flag")
        if any(x is not None and not number(x) for x in (p.baseline, p.alternative)):
            raise ValueError("Invalid observation")
        if p.baseline is None or p.alternative is None:
            continue
        delta = (p.baseline - p.alternative) * (1 if protocol.lower_is_better else -1)
        if not isfinite(delta):
            raise ValueError("Invalid difference")
        deltas.append(delta)
    flags = []
    if len(deltas) != len(pairs):
        flags.append("missing pairs")
    if len(deltas) < 2:
        flags.append("too few pairs for dispersion")
    if len({p.order for p in pairs}) < 2:
        flags.append("one sequence only")
    if any(p.adherent is not True for p in pairs):
        flags.append("adherence incomplete or unknown")
    if any(p.carryover_concern is not False for p in pairs):
        flags.append("possible or unevaluated carryover")
    if any(p.adverse_event is not False for p in pairs):
        flags.append("harms reported or unknown")
    return {
        "sequence": [p.order for p in pairs],
        "paired_changes": deltas,
        "observed": len(deltas),
        "planned": len(pairs),
        "unit": protocol.unit,
        "mean_change": mean(deltas) if deltas else None,
        "sd_between_pairs": stdev(deltas) if len(deltas) > 1 else None,
        "meaningful_improvements": sum(d >= protocol.meaningful_change for d in deltas),
        "meaningful_declines": sum(d <= -protocol.meaningful_change for d in deltas),
        "review_flags": flags,
    }


def compare(series):
    if not series or len({p for p, _ in series}) != 1:
        raise ValueError("Protocols must match")
    reports = [describe(p, pairs) for p, pairs in series]
    return {
        "individuals": reports,
        "descriptive_equal_person_mean": None
        if any(r["review_flags"] for r in reports)
        else mean(r["mean_change"] for r in reports),
    }


if __name__ == "__main__":
    import sys

    # Isolated mode ignores PYTHONUTF8. Keep redirected output portable.
    if not sys.stdout.isatty():
        sys.stdout.reconfigure(encoding="utf-8")

    demo = Protocol(
        "sleep latency", "min", "weekly mean", "usual", "alternative", True, 5
    )

    def example(rows):
        return [
            Pair(order, a, b, True, False, False)
            for order, (a, b) in zip(("AB", "BA", "AB"), rows, strict=True)
        ]

    result = compare(
        [
            (demo, example([(30, 19), (26, 17), (28, 18)])),
            (demo, example([(18, 28), (23, 31), (20, 32)])),
        ]
    )
    print(
        "Synthetic paired weeks · positive is faster sleep onset · illustrative threshold 5 min"
    )
    for i, r in enumerate(result["individuals"], 1):
        print(
            f"Person {i} · {r['paired_changes']} · mean {r['mean_change']:+g} min · SD {r['sd_between_pairs']:.2f} min · improved {r['meaningful_improvements']}/{r['observed']} · worsened {r['meaningful_declines']}/{r['observed']}"
        )
    print(
        "Equal-person mean",
        result["descriptive_equal_person_mean"],
        "min. Opposite changes cancel. No causal or lifespan inference.",
    )

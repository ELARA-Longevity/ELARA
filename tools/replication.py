"""Offline evidence-dependency exercise with optional isolated Omega verification."""
import argparse
import math
import re
import subprocess
from dataclasses import dataclass, replace
from fractions import Fraction as F
from .review_sources import require


@dataclass(frozen=True)
class Finding:
    claim: tuple  # population, exposure, comparator, outcome, time, direction
    report: str
    origins: frozenset  # reviewed underlying data sources, not citation IDs
    strength: F
    confidence: F
    reviewed: bool = False


def revise(a, b, *, independent=False):
    """Two reviewed synthetic inputs. No permission to promote or chain the result."""
    for x in (a, b):
        require(type(x.claim) is tuple and len(x.claim) == 6 and
                all(type(v) is str and v.strip() for v in x.claim))
        require(type(x.report) is str and x.report.strip())
        require(type(x.origins) is frozenset and
                all(type(k) is str and k.strip() for k in x.origins))
        require(type(x.strength) is F and 0 <= x.strength <= 1)
        require(type(x.confidence) is F and 0 < x.confidence < 1)
    if a.reviewed is not True or b.reviewed is not True:
        return "review required", None
    if a.claim != b.claim:
        return "different claim or direction", None
    if a.report == b.report:
        return "same report", None
    if not a.origins or not b.origins:
        return "unknown provenance", None
    if a.origins & b.origins:
        return "shared data", None
    if independent is not True:
        return "independence unverified", None
    wa, wb = (x.confidence / (1 - x.confidence) for x in (a, b))
    return "eligible", ((wa*a.strength + wb*b.strength)/(wa+wb), (wa+wb)/(1+wa+wb))


def influence(citing_reports):
    """Count distinct supplied citation links to one publication, irrespective of stance."""
    return len(set(citing_reports))


def fixture():
    return Finding(("sample", "A", "B", "mobility", "24months", "improved"),
                   "paper1", frozenset({"trial1"}), F(4, 5), F(9, 10), True)


def expression(pair, *, independent=False):
    def stv(x):
        require((x.strength, x.confidence) == (F(4, 5), F(9, 10)))
        return "(stv 0.8 0.9)"
    require(revise(*pair, independent=independent)[1] is not None)
    return "!(Truth__Revision " + " ".join(map(stv, pair)) + ")\n"


def parse_result(output, expected):
    output = re.sub(r"^\x1b\[0m", "", output, flags=re.M)
    matches = re.findall(r"^\(stv ([0-9.]+) ([0-9.]+)\)\s*$", output, re.M)
    require(len(matches) == 1 and all(math.isclose(float(x), float(y), abs_tol=1e-12,
            rel_tol=0) for x, y in zip(matches[0], expected)))


def native(pair, expected, *, independent=False):
    image = subprocess.check_output(["docker", "inspect", "--type", "container",
             "--format", "{{.Image}}", "omega"], text=True, timeout=10).strip()
    require(re.fullmatch("sha256:[0-9a-f]{64}", image))
    cmd = ["docker", "run", "--rm", "-i", "--pull=never", "--network=none",
           "--cap-drop=ALL", "--security-opt=no-new-privileges", "--memory=1g",
           "--cpus=1", "--pids-limit=128", "--entrypoint=sh", image, "-c",
           'cd /PeTTa && test "$(git hash-object repos/Omega/lib_pln.metta)" = '
           'df6b7aa0bc4aa718f251bc6c7fae7903b40ffae5 && '
           'cat repos/Omega/lib_pln.metta - > /tmp/revision.metta && '
           'timeout 60 sh run.sh /tmp/revision.metta']
    proc = subprocess.run(cmd, input=expression(pair, independent=independent), text=True,
                          capture_output=True, timeout=90)
    require(proc.returncode == 0)
    parse_result(proc.stdout, expected)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--omega", action="store_true")
    args = parser.parse_args()
    a = fixture()
    b = replace(a, report="paper2")
    c = replace(b, origins=frozenset({"trial2"}))
    print("Synthetic | 100 citing reports:", influence(range(100)), "| original confidence 0.90")
    for candidate in (a, b, c):
        print("Hold:", revise(a, candidate)[0])
    _, result = revise(a, c, independent=True)
    print("Reviewed independent replication | strength %.3f confidence %.6f" % result)
    if args.omega:
        try:
            native((a, c), result, independent=True)
        except (OSError, ValueError, subprocess.SubprocessError) as error:
            parser.exit(1, "Native check incomplete (" + type(error).__name__ + ")\n")
        print("Omega native revision matched | synthetic only")


if __name__ == "__main__":
    main()

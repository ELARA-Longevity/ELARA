"""Check the staged public subtree against a separately trusted tree identifier."""
import argparse
import re
import subprocess
from pathlib import Path


def verify(root, expected):
    if not re.fullmatch("[0-9a-f]{40}", expected):
        raise ValueError

    def git(*args):
        return subprocess.check_output(["git", "-C", str(root), *args],
                                       stderr=subprocess.DEVNULL).strip()

    prefix = git("rev-parse", "--show-prefix").decode()
    if prefix not in ("", "open-source/"):
        raise ValueError
    if git("diff", "--no-ext-diff", "--name-only", "--", "."):
        raise ValueError
    if git("ls-files", "--others", "--exclude-standard", "--", "."):
        raise ValueError
    tree = git("write-tree", *(["--prefix=" + prefix] if prefix else []))
    if tree.decode() != expected:
        raise ValueError
    files = git("ls-tree", "--full-tree", "-rz", expected).rstrip(b"\0").split(b"\0")
    for item in files:
        head, name = item.split(b"\t", 1)
        if not head.startswith(b"100644 blob ") or not re.fullmatch(
                rb"[A-Za-z0-9_./-]+", name):
            raise ValueError
    return len(files)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("expected")
    args = parser.parse_args()
    try:
        print("Pinned public tree verified. Files:", verify(
            Path(__file__).resolve().parents[1], args.expected))
    except (ValueError, OSError, subprocess.CalledProcessError):
        parser.exit(1, "Release check failed. Nothing exported.\n")

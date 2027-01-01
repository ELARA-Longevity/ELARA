import subprocess
import unittest
from dataclasses import replace
from tempfile import TemporaryDirectory
from pathlib import Path
from unittest.mock import patch
import claim_review as c
from tools.release_check import verify


class Review(unittest.TestCase):
    def test_dependencies(self):
        with patch("socket.socket", side_effect=AssertionError):
            out = c.review(["pace", "grim", "pheno", "pace"])
        self.assertEqual((len(out["records"]), out["publication_count"],
                          out["dependency_groups"]), (3, 1, 1))
        self.assertTrue(all(x["truth_value"] is None and x["correction"]
                            for x in out["records"]))
        self.assertFalse(out["approved_for_inference"])
        self.assertFalse(out["approved_for_distribution"])

    def test_scope(self):
        out = c.review(list(c._FACTS))
        for x in out["assessments"]:
            endpoint = x["context"][-1]
            expected = {"lifespan": "insufficient", "phenoage": "inconclusive",
                        "grimage": "inconclusive"}.get(endpoint, "reported_direction")
            self.assertEqual(x["status"], expected)

    def test_conflict(self):
        x = c._FACTS["pace"]
        self.assertEqual(c._assess([x, replace(x, result="faster")], x.context),
                         "conflicting_directions")
        self.assertEqual(c._assess([x, replace(x, result="not_significant")], x.context),
                         "mixed_review")

    def test_closed_input(self):
        for keys in [[], ["pace"] * 65, ["(run)"], [{"confidence": 1}], ["unknown"],
                     {"pace": 1}, ["pace", None]]:
            with self.assertRaises(ValueError):
                c.review(keys)

    def test_release(self):
        with TemporaryDirectory() as temp:
            root = Path(temp)
            folder = root / "open-source"
            folder.mkdir()
            def git(*args):
                return subprocess.check_output(["git", "-C", temp, *args]).decode().strip()
            git("init", "-q")
            (root / "private").write_text("fixture")
            src = folder / "ok"
            src.write_text("fixture")
            git("add", ".")
            pin = git("write-tree", "--prefix=open-source/")
            self.assertEqual(verify(folder, pin), 1)
            with self.assertRaises(ValueError):
                verify(root, pin)
            src.write_text("changed")
            with self.assertRaises(ValueError):
                verify(folder, pin)
            git("add", ".")
            with self.assertRaises(ValueError):
                verify(folder, pin)
            # Exercise the actual Git symlink mode without OS symlink privileges.
            git("config", "core.symlinks", "false")
            (folder / "link").write_bytes(b"ok")
            blob = git("hash-object", "-w", "open-source/link")
            git("update-index", "--add", "--cacheinfo", f"120000,{blob},open-source/link")
            self.assertEqual(git("diff", "--name-only"), "")
            with self.assertRaises(ValueError):
                verify(folder, git("write-tree", "--prefix=open-source/"))

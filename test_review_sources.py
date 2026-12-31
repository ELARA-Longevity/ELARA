import json
import tempfile
import unittest
from pathlib import Path

from tools.review_sources import digest, load_report, summarise


class ReviewTest(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.folder = Path(d.name).resolve()
        xml = b"<article/>"
        self.path = self.folder / "PMC1.xml"
        self.path.write_bytes(xml)
        proof = {
            "sha256": digest(xml),
            "license_links": ["https://creativecommons.org/licenses/by/4.0/"],
        }
        (self.folder / "PMC1.json").write_text(json.dumps(proof))
        self.rows = {
            "1": {
                "status": "xml_review",
                "metadata": {
                    "source": "MED",
                    "id": "1",
                    "pmcid": "PMC1",
                    "commentCorrectionList": {
                        "commentCorrection": [{"type": "Comment in"}]
                    },
                },
                "proof": proof,
            },
            "2": {
                "status": "metadata_only",
                "metadata": {
                    "source": "MED",
                    "id": "2",
                    "pmcid": "PMC2",
                    "license": "cc by-nc",
                    "isOpenAccess": "Y",
                    "commentCorrectionList": {
                        "commentCorrection": [{"type": "Erratum in"}]
                    },
                },
            },
        }
        report = json.dumps(
            {
                "records": self.rows,
                "approved_for_distribution": False,
                "approved_for_ingestion": False,
            }
        ).encode()
        self.report = self.folder / f"review-{digest(report)}.json"
        self.report.write_bytes(report)

    def test_intersection(self):
        counts = summarise(self.folder, load_report(self.folder))
        self.assertEqual(
            counts["Correction flags by group"], {"metadata with PMC ID": 1}
        )
        self.assertEqual(counts["Records"]["BY links only"], 1)
        self.assertEqual(
            counts["Notice checks"]["XML with notices but no correction flag"], 1
        )
        self.assertEqual(counts["PMC metadata candidates"], {"OA yes / CC BY-NC": 1})

    def test_xml_tamper(self):
        self.path.write_bytes(b"changed")
        with self.assertRaises(ValueError):
            summarise(self.folder, self.rows)

    def test_report_tamper(self):
        self.report.write_bytes(b"{}")
        with self.assertRaises(ValueError):
            load_report(self.folder)

    def test_path_escape(self):
        self.rows["1"]["metadata"]["pmcid"] = "../test"
        with self.assertRaises(ValueError):
            summarise(self.folder, self.rows)

    def test_unknown_licence(self):
        self.rows["2"]["metadata"]["license"] = "arbitrary text"
        self.assertEqual(
            summarise(self.folder, self.rows)["PMC metadata candidates"],
            {"OA yes / other": 1},
        )

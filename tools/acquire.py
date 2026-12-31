"""Optional operator step. One Europe PMC metadata query with fixed public IDs."""

import argparse
import json
import re
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import HTTPRedirectHandler, build_opener

from research import catalog
from .batch import checkpoint, notice_list, private_dir, unique
from .review_sources import digest, require, rights_hint

PMIDS = (
    "23139642", "26039963", "31451635", "31649194", "32284982", "32611588",
    "35247352", "35443107", "37337095", "37738616", "38626948", "38639542",
    "38973756", "39348690", "40720610", "41586347",
)
API = "https://www.ebi.ac.uk/europepmc/webservices/rest/search?"
LIMIT = 4_000_000


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        raise ValueError("Unexpected endpoint")


def request_url():
    ids = " OR ".join("EXT_ID:" + p for p in PMIDS)
    return API + urlencode({
        "query": f"SRC:MED AND ({ids})", "resultType": "core",
        "format": "json", "pageSize": 20,
    })


def screen(raw):
    require(0 < len(raw) <= LIMIT)
    response = json.loads(raw, object_pairs_hook=unique)
    rows = response["resultList"]["result"]
    require(len(rows) == response["hitCount"] <= len(PMIDS))
    cards = catalog()
    records = {}
    for row in rows:
        key = str(row["id"])
        require(key in PMIDS and row["source"] == "MED" and key not in records)
        doi = (row.get("doi") or "").strip().casefold()
        pmc = row.get("pmcid")
        require(not pmc or re.fullmatch(r"PMC[0-9]+", pmc))
        records[key] = {
            "matched": bool(doi and doi == cards[key]["doi"].casefold()),
            "doi": doi, "pmcid": pmc, "license_signal": rights_hint(row.get("license")),
            "notices": notice_list(row), "claim_review": "pending",
            "elara_significance": None,
        }
    return {
        "schema": 1, "url": request_url(), "response_sha256": digest(raw),
        "approved_for_ingestion": False, "approved_for_distribution": False,
        "missing": sorted(set(PMIDS) - records.keys()), "records": records,
    }


def acquire(folder):
    private_dir(folder)
    with build_opener(NoRedirect).open(request_url(), timeout=45) as response:
        require(response.status == 200)
        data = screen(response.read(LIMIT + 1))
    data["retrieved"] = datetime.now(timezone.utc).isoformat()
    checkpoint(folder, "citations-v2", data)
    rows = list(data["records"].values())
    matched = sum(r["matched"] for r in rows)
    print("New public citations", len(rows), "DOI matches", matched,
          "with notices", sum(bool(r["notices"]) for r in rows),
          "missing", len(data["missing"]))
    require(matched == len(PMIDS))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    try:
        acquire(args.output.absolute())
    except Exception as exc:
        parser.exit(1, f"Citation acquisition incomplete ({type(exc).__name__}).\n")


if __name__ == "__main__":
    main()

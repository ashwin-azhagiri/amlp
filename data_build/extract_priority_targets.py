"""Extract verified annual priority tables from saved PDF layout text.

The input pages are layout text saved from the source PDFs with pypdf
(`page.extract_text(extraction_mode="layout")`). pypdf is not a project dependency
and this script does not import it.
Keep the source PDF and page texts together for extraction review.
"""

import argparse
import collections
import csv
import json
import re
from pathlib import Path

SOURCES = {
    "2026-27": {"snapshot": "2025-07-01", "published": "2025-12-02", "sites": 1897, "wells": 948,
                "pdf": "data/raw/colorado_jbc/fy2026-27/fy2026-27_natbrf2.pdf"},
    "2022-23": {"snapshot": "2021-07-01", "published": "2021-11-16", "sites": 547, "wells": 236,
                "pdf": "data/raw/colorado_jbc/historical_probe/fy2022-23_natbrf2.pdf"},
}


def extract(pages_dir, fiscal_year="2026-27"):
    config = SOURCES[fiscal_year]
    records = []
    for path in sorted(pages_dir.glob("page_*.txt")):
        text = path.read_text()
        is_table = ("Annual Orphaned Site List as of July 1, 2025" in text) if fiscal_year == "2026-27" else ("Table 4" in text and "FY21" in text)
        if not is_table:
            continue
        page = int(path.stem.split("_")[1])
        pending = None
        for line in text.splitlines():
            if re.match(r"^\s*\d+\s+\d{6}\b", line):
                parts = re.split(r"\s{2,}", line.strip())
                # The FY2022-23 briefing (list as of July 1, 2021) leaves Basin blank at counts 176 and 196.
                # Preserve missingness rather than filling it from a current record.
                if fiscal_year == "2022-23" and len(parts) == 7 and parts[0] in {"176", "196"}:
                    parts.insert(5, "")
                if len(parts) != 8:
                    raise ValueError(f"Unexpected target columns on PDF page {page}: {line}")
                count, site, operator, remaining, status, basin, county, rank = parts
                if rank not in {"Low", "Medium", "High"}:
                    raise ValueError(f"Unexpected priority category: {rank}")
                pending = {
                    "source_count": int(count),
                    "location_id": site,
                    "rank_snapshot_date": config["snapshot"],
                    "briefing_fiscal_year": fiscal_year,
                    "official_rank": rank,
                    "remaining_wells_to_plug": int(remaining),
                    "site_status_at_snapshot": status,
                    "basin": basin,
                    "county": county,
                    "operator_name_number_raw": operator,
                    "source_pdf_page": page,
                    "source_row_text": line.strip(),
                }
                records.append(pending)
            elif pending and re.fullmatch(r"\s*-\s*\d+\s*", line):
                # Long operator names wrap their number onto the following line.
                pending["operator_name_number_raw"] += " " + line.strip()
                pending["source_row_text"] += " / " + line.strip()
    # The report narrative provides independent total sites/wells checks.
    if [r["source_count"] for r in records] != list(range(1, config["sites"] + 1)):
        raise ValueError("Table 4 must contain all expected contiguous source counts")
    if len({r["location_id"] for r in records}) != len(records):
        raise ValueError("Repeated Location ID: resolve target grain before proceeding")
    if sum(r["remaining_wells_to_plug"] for r in records) != config["wells"]:
        raise ValueError("Remaining-well total differs from the report narrative")
    return records


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--briefing-fy", choices=tuple(SOURCES), default="2026-27")
    parser.add_argument("--pages-dir", type=Path)
    parser.add_argument("--output-dir", type=Path, default=Path("data/processed/feasibility_2026-11-08"))
    args = parser.parse_args()
    config = SOURCES[args.briefing_fy]
    pages_dir = args.pages_dir or Path("data/interim/colorado_jbc") / ("fy" + args.briefing_fy)
    records = extract(pages_dir, args.briefing_fy)
    args.output_dir.mkdir(parents=True, exist_ok=True)
    prefix = "fy" + args.briefing_fy.replace("-", "_")
    path = args.output_dir / (prefix + "_priority_targets.csv")
    with path.open("w", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(records[0]))
        writer.writeheader()
        writer.writerows(records)
    summary = {
        "source_pdf": config["pdf"],
        "source_pdf_pages_one_based": sorted({r["source_pdf_page"] for r in records}),
        "briefing_publication_date": config["published"],
        "rank_snapshot_date": config["snapshot"],
        "grain": ["location_id", "rank_snapshot_date"],
        "rows": len(records),
        "unique_location_ids": len({r["location_id"] for r in records}),
        "priority_class_counts": dict(collections.Counter(r["official_rank"] for r in records)),
        "remaining_wells_to_plug_total": sum(r["remaining_wells_to_plug"] for r in records),
        "sites_with_remaining_wells": sum(r["remaining_wells_to_plug"] > 0 for r in records),
        "sites_without_remaining_wells": sum(r["remaining_wells_to_plug"] == 0 for r in records),
        "missing_basin_rows": sum(not r["basin"] for r in records),
        "validation": "Contiguous source counts, unique IDs, valid classes and remaining-well narrative checksum passed",
        "scope": "Annual site Location IDs, including zero remaining wells; verify jurisdiction policy per source year",
    }
    checks_name = "target_extraction_checks.json" if args.briefing_fy == "2026-27" else prefix + "_target_extraction_checks.json"
    (args.output_dir / checks_name).write_text(json.dumps(summary, indent=2) + "\n")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()

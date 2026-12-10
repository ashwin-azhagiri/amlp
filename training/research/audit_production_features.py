"""Audit dated production-feature coverage, without summing unresolved revisions.

Read historical site/well links from audit_site_feasibility.py. One output row
per target site/date; absence of a report is missing evidence, not zero output.
"""

import sys
import argparse
import collections
import csv
import datetime as dt
import io
import json
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "data_build"))
from audit_site_feasibility import api10, date, number  # noqa: E402


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--targets", type=Path, required=True)
    parser.add_argument("--links", type=Path, required=True)
    parser.add_argument("--production-zip", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path, required=True)
    args = parser.parse_args()
    targets = list(csv.DictReader(args.targets.open(newline="")))
    if len({r["rank_snapshot_date"] for r in targets}) != 1:
        raise ValueError("Audit one target snapshot at a time")
    cutoff = dt.date.fromisoformat(targets[0]["rank_snapshot_date"])
    target_ids = {r["location_id"] for r in targets}
    api_sites = collections.defaultdict(set)
    for row in csv.DictReader(args.links.open(newline="")):
        if row["rank_snapshot_date"] != cutoff.isoformat() or row["location_id"] not in target_ids:
            raise ValueError("Historical crosswalk does not match target snapshot")
        api_sites[row["api10"]].add(row["location_id"])
    site_records = collections.Counter()
    late_records = collections.Counter()
    revised_records = collections.Counter()
    well_months = collections.defaultdict(set)
    statuses = collections.defaultdict(set)
    latest_accept = {}
    numeric_fields = ["DaysProduced", "OilProduced", "GasProduced", "WaterProduced", "GasPressureTubing", "GasPressureCasing", "WaterPressureTubing", "WaterPressureCasing", "FlaredVented"]
    present = {key: collections.Counter() for key in numeric_fields}
    nonzero = {key: collections.Counter() for key in numeric_fields}
    issues = collections.Counter()
    years = set()
    with zipfile.ZipFile(args.production_zip) as archive:
        name = next(n for n in archive.namelist() if n.lower().endswith(".csv"))
        with archive.open(name) as stream:
            for row in csv.DictReader(io.TextIOWrapper(stream, encoding="latin1", newline="")):
                issues["source_rows"] += 1
                api = api10(row["ApiCountyCode"], row["ApiSequenceNumber"])
                if api not in api_sites:
                    continue
                issues["historically_linked_api_rows"] += 1
                try:
                    period = dt.date(int(row["ReportYear"]), int(row["ReportMonth"]), 1)
                    years.add(period.year)
                    month_end_exclusive = dt.date(period.year + (period.month == 12), period.month % 12 + 1, 1)
                except ValueError:
                    issues["invalid_report_period"] += 1
                    continue
                accepted = date(row["AcceptedDate"])
                if accepted is None:
                    issues["linked_rows_missing_acceptance_date_excluded"] += 1
                    continue
                if accepted < period:
                    issues["linked_rows_acceptance_precedes_report_month_excluded"] += 1
                    continue
                if month_end_exclusive > cutoff or accepted >= cutoff:
                    issues["linked_rows_period_or_acceptance_after_cutoff_excluded"] += 1
                    for sid in api_sites[api]:
                        late_records[sid] += 1
                    continue
                for sid in api_sites[api]:
                    site_records[sid] += 1
                    well_months[sid].add((api, period.isoformat()))
                    if row["WellStatus"].strip():
                        statuses[sid].add(row["WellStatus"].strip())
                    if row["Revised"].strip():
                        revised_records[sid] += 1
                    latest_accept[sid] = max(accepted, latest_accept.get(sid, accepted))
                    for key in numeric_fields:
                        value = number(row.get(key))
                        if value is not None:
                            present[key][sid] += 1
                            if value != 0:
                                nonzero[key][sid] += 1
    output = []
    for target in targets:
        sid = target["location_id"]
        row = {"location_id": sid, "rank_snapshot_date": cutoff.isoformat(), "official_rank": target["official_rank"],
               "eligible_report_rows": site_records[sid], "reported_well_months": len(well_months[sid]),
               "reported_status_codes_raw": ";".join(sorted(statuses[sid])),
               "rows_with_nonblank_revision_flag": revised_records[sid],
               "excluded_late_rows": late_records[sid], "latest_accepted_date": latest_accept[sid].isoformat() if sid in latest_accept else None}
        for key in numeric_fields:
            row[key + "_numeric_report_rows"] = present[key][sid]
            row[key + "_nonzero_report_rows"] = nonzero[key][sid]
        output.append(row)
    if len(output) != len(targets) or len({(r["location_id"], r["rank_snapshot_date"]) for r in output}) != len(output):
        raise ValueError("Production join changed target grain")
    summary = {
        "source_archive": str(args.production_zip), "source_report_years": sorted(years),
        "rank_snapshot_date": cutoff.isoformat(), "target_sites": len(targets),
        "sites_with_eligible_reports": sum(site_records[sid] > 0 for sid in target_ids),
        "eligible_report_site_coverage_by_class": {rank: sum(site_records[r["location_id"]] > 0 for r in targets if r["official_rank"] == rank) for rank in ["Low", "Medium", "High"]},
        "fields": {key: {"sites_with_numeric_value": sum(present[key][sid] > 0 for sid in target_ids),
                         "sites_with_nonzero_value": sum(nonzero[key][sid] > 0 for sid in target_ids)} for key in numeric_fields},
        "sites_with_excluded_late_rows": sum(late_records[sid] > 0 for sid in target_ids),
        "issues": dict(issues), "grain_preserved": True,
        "limitations": ["Coverage only; no production totals or pressure inference until units, sidetracks, formations and revision semantics are validated.",
                        "AcceptedDate and complete report month must precede snapshot. Current export may omit superseded versions; later-revised rows cannot recover earlier knowledge.",
                        "Nonblank/nonzero quantities do not validate measurement meaning. Missing reports are not zero production.",
                        "Historical API/site mappings can be shared or change; these associations and related-site grouping need review.",
                        "Only the specified prior calendar-year archive is audited; this is not complete lifetime production history."],
    }
    args.output_dir.mkdir(parents=True, exist_ok=True)
    with (args.output_dir / "production_feature_availability.csv").open("w", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(output[0]))
        writer.writeheader()
        writer.writerows(output)
    (args.output_dir / "production_feature_checks.json").write_text(json.dumps(summary, indent=2) + "\n")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()

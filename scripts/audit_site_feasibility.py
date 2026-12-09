"""Target-led Colorado site feature coverage audit. No model is trained.

Uses only the Python standard library. Outputs separate current-GIS and
historical-event feature columns; neither is silently declared training-ready.
Run from the project root after scripts/extract_priority_targets.py.
"""

import argparse
import collections
import csv
import datetime as dt
import io
import json
import math
import functools
import re
import statistics
import struct
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path

SHEET_NS = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"


def number(value):
    try:
        value = float(str(value).strip())
        return value if math.isfinite(value) else None
    except (ValueError, TypeError):
        return None


@functools.lru_cache(maxsize=65536)
def date(value):
    value = str(value or "").strip()
    for fmt in ("%Y%m%d", "%m/%d/%Y %H:%M:%S", "%m/%d/%Y", "%Y-%m-%d", "%Y-%m-%d %H:%M:%S"):
        try:
            return dt.datetime.strptime(value, fmt).date()
        except ValueError:
            pass
    serial = number(value)
    if serial is not None and 1 < serial < 100000:
        return (dt.datetime(1899, 12, 30) + dt.timedelta(days=serial)).date()
    return None


def api10(county, sequence):
    county, sequence = str(county or "").strip(), str(sequence or "").strip()
    if county.isdigit() and sequence.isdigit() and len(county) <= 3 and len(sequence) <= 5:
        return "05" + county.zfill(3) + sequence.zfill(5)
    return None


def dbf(archive):
    with zipfile.ZipFile(archive) as handle:
        name = next(n for n in handle.namelist() if n.lower().endswith(".dbf"))
        raw = handle.read(name)
    count, header_len, row_len = struct.unpack_from("<IHH", raw, 4)
    if header_len + count * row_len > len(raw):
        raise ValueError("Truncated DBF")
    fields = []
    for start in range(32, header_len - 1, 32):
        if raw[start] == 13:
            break
        desc = raw[start:start + 32]
        fields.append((desc[:11].split(b"\0")[0].decode(), desc[16]))
    for index in range(count):
        row = raw[header_len + index * row_len:header_len + (index + 1) * row_len]
        if row[:1] == b"*":
            continue
        offset, record = 1, {}
        for name, size in fields:
            record[name] = row[offset:offset + size].decode("latin1").strip()
            offset += size
        yield record


def xlsx_rows(payload):
    """Read first-sheet cell values from the supplied MIT XLSX, without Excel dependencies."""
    with zipfile.ZipFile(io.BytesIO(payload)) as handle:
        strings = []
        if "xl/sharedStrings.xml" in handle.namelist():
            with handle.open("xl/sharedStrings.xml") as stream:
                for _, element in ET.iterparse(stream, events=["end"]):
                    if element.tag == SHEET_NS + "si":
                        strings.append("".join(t.text or "" for t in element.iter(SHEET_NS + "t")))
                        element.clear()
        header = None
        with handle.open("xl/worksheets/sheet1.xml") as stream:
            for _, element in ET.iterparse(stream, events=["end"]):
                if element.tag != SHEET_NS + "row":
                    continue
                values = {}
                for cell in element.findall(SHEET_NS + "c"):
                    value = cell.find(SHEET_NS + "v")
                    text = value.text if value is not None else "".join(t.text or "" for t in cell.iter(SHEET_NS + "t"))
                    if cell.get("t") == "s" and text:
                        text = strings[int(text)]
                    values[re.sub(r"\d", "", cell.get("r", ""))] = text
                if header is None:
                    header = values
                else:
                    yield {header.get(key, key): val for key, val in values.items()}
                element.clear()


def csv_rows(archive, name):
    with archive.open(name) as stream:
        yield from csv.DictReader(io.TextIOWrapper(stream, encoding="latin1", newline=""))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--targets", type=Path, default=Path("data/processed/feasibility_2026-11-08/fy2026_27_priority_targets.csv"))
    parser.add_argument("--inputs", type=Path, default=Path("archives/orphan_well_project_handoff/original_inputs"))
    parser.add_argument("--gis-dir", type=Path, default=Path("data/raw/colorado_ecmc/2026-11-08"))
    parser.add_argument("--output-dir", type=Path, default=Path("data/processed/feasibility_2026-11-08"))
    args = parser.parse_args()
    targets = list(csv.DictReader(args.targets.open(newline="")))
    keys = [(r["location_id"], r["rank_snapshot_date"]) for r in targets]
    if len(set(keys)) != len(keys) or len({r["rank_snapshot_date"] for r in targets}) != 1:
        raise ValueError("This audit requires a unique site/date target table with one snapshot")
    cutoff = dt.date.fromisoformat(targets[0]["rank_snapshot_date"])
    target_ids = {r["location_id"] for r in targets}
    issues = collections.Counter()

    wells = list(dbf(args.gis_dir / "WELLS_SHP.ZIP"))
    by_api, by_location = collections.defaultdict(list), collections.defaultdict(list)
    for row in wells:
        api = api10(row["API_County"], row["API_Seq"])
        if api:
            row["api10"] = api
            by_api[api].append(row)
        if row["Loc_ID"] in target_ids:
            by_location[row["Loc_ID"]].append(row)

    doc_info = collections.defaultdict(set)
    with zipfile.ZipFile(args.inputs / "Inspections_csv.zip") as archive:
        for row in csv_rows(archive, "BasicInfo.csv"):
            sid = row["LocationId"].strip()
            doc_info[row["DocNum"]].add((sid, row["InspectionDate"]))
        eligible_docs = {}
        inspection_dates = collections.defaultdict(list)
        for doc, records in doc_info.items():
            site_ids = {sid for sid, _ in records}
            dates = [date(value) for _, value in records]
            if site_ids & target_ids and len(site_ids) > 1:
                issues["inspection_documents_with_multiple_site_ids_excluded"] += 1
            if len(site_ids) != 1 or not site_ids <= target_ids:
                continue
            if not dates or any(d is None for d in dates):
                issues["target_inspection_documents_missing_date"] += 1
                continue
            if max(dates) >= cutoff:
                issues["target_inspection_documents_at_or_after_snapshot_excluded"] += 1
                continue
            sid = next(iter(site_ids))
            eligible_docs[doc] = sid
            inspection_dates[sid].append(max(dates))

        historical_apis = collections.defaultdict(set)
        api_sites = collections.defaultdict(set)
        api_evidence = collections.defaultdict(set)
        for row in csv_rows(archive, "WellInfo.csv"):
            sid = eligible_docs.get(row["DocNum"])
            event_date = date(row["InspDate"])
            api = api10(row["ApiCountyCode"], row["ApiSeqNum"])
            if sid and api and event_date and event_date < cutoff:
                historical_apis[sid].add(api)
                api_sites[api].add(sid)
                api_evidence[(sid, api)].add(row["DocNum"])
        issues["historically_linked_wells_with_multiple_target_sites"] = sum(len(v) > 1 for v in api_sites.values())

        child_counts = {}
        spill_numbers = collections.defaultdict(list)
        numeric_spill_docs = collections.defaultdict(set)
        spill_categories = collections.defaultdict(set)
        spill_category_docs = collections.defaultdict(set)
        equipment_statuses = collections.defaultdict(set)
        equipment_details = collections.defaultdict(set)
        environmental_volumes = collections.defaultdict(list)
        equipment_numbers = collections.defaultdict(list)
        for filename, prefix in {
            "CorrectiveActions.csv": "corrective",
            "Spills.csv": "spill",
            "Environmental.csv": "environmental",
            "Bradenheads.csv": "bradenhead",
            "Locations.csv": "equipment_location",
            "StormWaters.csv": "stormwater",
            "Complaints.csv": "complaint",
            "WellIdles.csv": "idle",
        }.items():
            present, action, condition = (collections.defaultdict(set) for _ in range(3))
            for row in csv_rows(archive, filename):
                doc = row["DocNum"]
                sid = eligible_docs.get(doc)
                if not sid:
                    continue
                event_date = date(row["InspDate"])
                if not event_date or event_date >= cutoff:
                    issues[prefix + "_child_rows_missing_or_after_cutoff_excluded"] += 1
                    continue
                # CorrectiveActions supplies its own location: do not silently assign a conflicting site.
                own_site = row.get("LocationId", "").strip()
                if own_site and own_site != sid:
                    issues["corrective_child_rows_with_conflicting_location_excluded"] += 1
                    continue
                present[sid].add(doc)
                if row.get("CorrAct", "").strip():
                    action[sid].add(doc)
                # Raw code presence only; no pass/fail interpretation is assumed here.
                if row.get("Status", "").strip() or row.get("BmpStatus", "").strip():
                    condition[sid].add(doc)
                if prefix == "spill":
                    category = row.get("SpillAmount", "").strip()
                    if category:
                        spill_categories[sid].add(category)
                        spill_category_docs[sid].add(doc)
                    value = number(row.get("SpillAmount"))
                    if value is not None and value >= 0:
                        spill_numbers[sid].append(value)
                        numeric_spill_docs[sid].add(doc)
                if prefix == "equipment_location":
                    if row.get("Status", "").strip():
                        equipment_statuses[sid].add(row["Status"].strip())
                    if row.get("LocDetail", "").strip():
                        equipment_details[sid].add(row["LocDetail"].strip())
                    value = number(row.get("EquipNum"))
                    if value is not None and value >= 0:
                        equipment_numbers[sid].append(value)
                if prefix == "environmental":
                    value = number(row.get("EstimatedSpillVolume"))
                    if value is not None and value >= 0:
                        environmental_volumes[sid].append(value)
            child_counts[prefix] = (present, action, condition)

    # Keep historical event eligibility distinct from evidence of record availability.
    mit_by_api = collections.defaultdict(list)
    with zipfile.ZipFile(args.inputs / "MIT.zip") as archive:
        for row in xlsx_rows(archive.read("MIT.xlsx")):
            api = api10(row.get("ApiCountyCode"), row.get("ApiSequenceNumber"))
            test_date = date(row.get("TestDate"))
            if api not in api_sites or not test_date or test_date >= cutoff:
                continue
            row["test_date"] = test_date
            row["availability_dates"] = [date(row.get(k)) for k in ("ReceiveDate", "SubmitDate", "StatusDate")]
            receipt = date(row.get("ReceiveDate")) or date(row.get("SubmitDate"))
            row["availability_eligible"] = bool(receipt) and all(d is None or d < cutoff for d in row["availability_dates"])
            mit_by_api[api].append(row)

    app_sites = json.loads(Path("apps/orphan_well_explorer/data/sites.json").read_text())
    app_ids = {s["id"] for s in app_sites}
    output = []
    for target in targets:
        sid = target["location_id"]
        mapped = by_location[sid]
        historical = historical_apis[sid]
        historical_wells = [w for api in historical for w in by_api.get(api, [])]
        ages = [(cutoff - date(w["Spud_Date"])).days / 365.25 for w in historical_wells
                if date(w["Spud_Date"]) and dt.date(1800, 1, 1) < date(w["Spud_Date"]) < cutoff]
        md = [number(w["Max_MD"]) for w in historical_wells if (number(w["Max_MD"]) or 0) > 0]
        tvd = [number(w["Max_TVD"]) for w in historical_wells if (number(w["Max_TVD"]) or 0) > 0]
        inspection_days = inspection_dates[sid]
        tests = [r for api in historical for r in mit_by_api.get(api, [])]
        available_tests = [r for r in tests if r["availability_eligible"]]
        last = max(available_tests, key=lambda r: (r["test_date"], str(r.get("DocumentNumber"))), default=None)
        row = {
            "location_id": sid,
            "rank_snapshot_date": target["rank_snapshot_date"],
            "official_rank": target["official_rank"],
            "target_remaining_wells_to_plug": int(target["remaining_wells_to_plug"]),
            "target_site_status": target["site_status_at_snapshot"],
            "target_county": target["county"],
            "target_basin": target["basin"],
            "in_teammate_explorer": int(sid in app_ids),
            "current_gis_location_well_count": len({w.get("api10") for w in mapped if w.get("api10")}),
            "pre_snapshot_historical_well_count": len(historical),
            "historical_wells_matched_to_current_gis": len({w["api10"] for w in historical_wells}),
            "historical_apis_with_multiple_target_sites": sum(len(api_sites[a]) > 1 for a in historical),
            "current_gis_spud_derived_oldest_age_years": round(max(ages), 3) if ages else None,
            "current_gis_spud_derived_median_age_years": round(statistics.median(ages), 3) if ages else None,
            "current_gis_max_measured_depth_raw": max(md) if md else None,
            "current_gis_max_vertical_depth_raw": max(tvd) if tvd else None,
            "current_gis_well_classes_raw": ";".join(sorted({w["Well_Class"] for w in historical_wells if w["Well_Class"]})),
            "pre_snapshot_inspection_document_count": len(inspection_days),
            "pre_snapshot_last_inspection_date": max(inspection_days).isoformat() if inspection_days else None,
            "pre_snapshot_days_since_last_inspection": (cutoff - max(inspection_days)).days if inspection_days else None,
            "pre_snapshot_max_spill_amount_numeric_units_unvalidated": max(spill_numbers[sid]) if spill_numbers[sid] else None,
            "pre_snapshot_spill_docs_with_numeric_amount": len(numeric_spill_docs[sid]),
            "pre_snapshot_spill_docs_with_quantity_category": len(spill_category_docs[sid]),
            "pre_snapshot_spill_quantity_categories_raw": ";".join(sorted(spill_categories[sid])),
            "pre_snapshot_max_environmental_estimated_volume_units_unvalidated": max(environmental_volumes[sid]) if environmental_volumes[sid] else None,
            "pre_snapshot_max_equipment_number_semantics_unvalidated": max(equipment_numbers[sid]) if equipment_numbers[sid] else None,
            "pre_snapshot_equipment_status_codes_raw": ";".join(sorted(equipment_statuses[sid])),
            "pre_snapshot_equipment_detail_types_raw": ";".join(sorted(equipment_details[sid])),
            "pre_snapshot_mit_test_rows": len(tests),
            "pre_snapshot_mit_rows_with_availability_evidence": len(available_tests),
            "pre_snapshot_last_mit_well_status_during_test_raw": last.get("WellTestStatus") if last else None,
            "pre_snapshot_last_mit_form_approval_status_raw": last.get("FormStatus") if last else None,
            "pre_snapshot_last_mit_test_date": last["test_date"].isoformat() if last else None,
            "pre_snapshot_last_mit_known_availability_date": max([last["test_date"]] + [d for d in last["availability_dates"] if d]).isoformat() if last else None,
            "pre_snapshot_last_mit_test_type_raw": last.get("TestType") if last else None,
        }
        for key in ("StartCasing", "Casing5Minutes", "Casing10Minutes", "FinalCasing", "Initial Tubing", "FinalTubing", "LossGain"):
            row["pre_snapshot_last_mit_" + key.replace(" ", "_")] = number(last.get(key)) if last else None
        for prefix, (present, action, condition) in child_counts.items():
            row[f"pre_snapshot_{prefix}_record_docs"] = len(present[sid])
            row[f"pre_snapshot_{prefix}_action_text_docs"] = len(action[sid])
            row[f"pre_snapshot_{prefix}_status_code_docs"] = len(condition[sid])
        output.append(row)

    if {(r["location_id"], r["rank_snapshot_date"]) for r in output} != set(keys) or len(output) != len(targets):
        raise ValueError("Feature join changed the target grain")
    def cohort_summary(rows):
        predicates = {
            "in_teammate_explorer": lambda r: r["in_teammate_explorer"],
            "current_gis_location_match": lambda r: r["current_gis_location_well_count"] > 0,
            "pre_snapshot_inspection": lambda r: r["pre_snapshot_inspection_document_count"] > 0,
            "historical_well_api": lambda r: r["pre_snapshot_historical_well_count"] > 0,
            "historical_well_api_with_current_gis_match": lambda r: r["historical_wells_matched_to_current_gis"] > 0,
            "historical_api_gis_spud_age": lambda r: r["current_gis_spud_derived_oldest_age_years"] is not None,
            "historical_api_gis_measured_depth": lambda r: r["current_gis_max_measured_depth_raw"] is not None,
            "historical_api_gis_age_and_depth": lambda r: r["current_gis_spud_derived_oldest_age_years"] is not None and r["current_gis_max_measured_depth_raw"] is not None,
            "age_and_depth_without_multi_target_api": lambda r: r["current_gis_spud_derived_oldest_age_years"] is not None and r["current_gis_max_measured_depth_raw"] is not None and r["historical_apis_with_multiple_target_sites"] == 0,
            "dated_spill_amount_numeric": lambda r: r["pre_snapshot_spill_docs_with_numeric_amount"] > 0,
            "dated_spill_quantity_category": lambda r: r["pre_snapshot_spill_docs_with_quantity_category"] > 0,
            "dated_environmental_volume_numeric": lambda r: r["pre_snapshot_max_environmental_estimated_volume_units_unvalidated"] is not None,
            "dated_equipment_condition_code": lambda r: bool(r["pre_snapshot_equipment_status_codes_raw"]),
            "dated_mit_test": lambda r: r["pre_snapshot_mit_test_rows"] > 0,
            "mit_with_availability_evidence": lambda r: r["pre_snapshot_mit_rows_with_availability_evidence"] > 0,
            "multiple_historical_target_sites": lambda r: r["historical_apis_with_multiple_target_sites"] > 0,
        }
        return {
            "sites": len(rows),
            "class_counts": dict(collections.Counter(r["official_rank"] for r in rows)),
            "coverage": {name: {"sites": sum(bool(fn(r)) for r in rows),
                                "by_class": {rank: sum(bool(fn(r)) for r in rows if r["official_rank"] == rank)
                                             for rank in ("Low", "Medium", "High")}}
                         for name, fn in predicates.items()},
        }
    summary = {
        "checked_on": "2026-11-08", "rank_snapshot_date": cutoff.isoformat(),
        "grain": ["location_id", "rank_snapshot_date"],
        "target_rows_preserved": True,
        "all_ranked_sites": cohort_summary(output),
        "sites_with_remaining_wells": cohort_summary([r for r in output if r["target_remaining_wells_to_plug"] > 0]),
        "sites_without_remaining_wells": cohort_summary([r for r in output if r["target_remaining_wells_to_plug"] == 0]),
        "exceptions": dict(issues),
        "rules": [
            "Historical inspection site membership uses BasicInfo.LocationId and pre-snapshot document and WellInfo event dates, not the current orphan inventory.",
            "Child records require both the parent inspection and child event to predate the snapshot; conflicting explicit child locations are excluded.",
            "Current GIS physical attributes are linked by historical well APIs and clearly prefixed current_gis; historical existence/availability is not proven.",
            "MIT availability rule requires a receipt or submission date and no known receive/submit/status date on or after the snapshot; this is not full version history.",
            "Latest MIT values come from one coherent row, not independent last-non-null fields.",
            "MIT metadata defines WellTestStatus as operational well status during the test, not pass/fail. FormStatus is approval status; neither is silently turned into a physical failure label.",
            "Record/status-code/action-text counts do not establish adverse conditions. Raw numeric amounts/equipment fields need unit/semantic validation.",
            "SpillAmount is normally an inequality category such as <= 1 bbl or >= 5 bbls, not an exact numeric volume. Preserve the category rather than casting its threshold to a measured amount.",
            "No PrioritySc, current rank, current well status, IDs or operator names are proposed as unconstrained predictors.",
        ],
        "limitations": [
            "Availability audit only, not a training-ready table or measured predictive performance.",
            "Inspection current exports lack version/receipt metadata; dated records approximate history and can contain later corrections.",
            "Historical inspection associations miss uninspected wells and can change over time; crosswalk conflicts need manual review.",
            "Depth, spud-derived age and well class from 2026 GIS need historical validation before a historical backtest.",
            "MIT metadata warns the old system could not accept failed MIT tests before March 2015; early histories have outcome-dependent missingness.",
            "Production, population context, detailed semantic condition labels and archived GIS have not been joined.",
        ],
    }
    args.output_dir.mkdir(parents=True, exist_ok=True)
    with (args.output_dir / "site_feature_availability.csv").open("w", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(output[0]))
        writer.writeheader()
        writer.writerows(output)
    with (args.output_dir / "historical_site_well_links.csv").open("w", newline="") as handle:
        fields = ["location_id", "rank_snapshot_date", "api10", "pre_snapshot_supporting_documents", "multiple_target_sites_for_api", "current_gis_location_ids"]
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        for sid in sorted(historical_apis):
            for api in sorted(historical_apis[sid]):
                writer.writerow({"location_id": sid, "rank_snapshot_date": cutoff.isoformat(), "api10": api,
                                 "pre_snapshot_supporting_documents": len(api_evidence[(sid, api)]),
                                 "multiple_target_sites_for_api": int(len(api_sites[api]) > 1),
                                 "current_gis_location_ids": ";".join(sorted({w["Loc_ID"] for w in by_api.get(api, []) if w["Loc_ID"]}))})
    (args.output_dir / "site_feature_checks.json").write_text(json.dumps(summary, indent=2) + "\n")
    print(json.dumps({"all_ranked_sites": summary["all_ranked_sites"], "exceptions": summary["exceptions"]}, indent=2))


if __name__ == "__main__":
    main()

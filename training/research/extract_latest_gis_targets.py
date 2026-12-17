"""Build the open-site cohort from the November 8, 2026 GIS files, kept separate from the annual-list labels."""

import sys
import collections
import csv
import datetime as dt
import json
import statistics
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "data_build"))
from audit_site_feasibility import api10, date, dbf, number  # noqa: E402


def write_csv(path, rows):
    with path.open("w", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def main():
    source = Path("data/raw/colorado_ecmc/2026-11-08")
    output = Path("data/processed/latest_snapshot_2026-11-08")
    output.mkdir(parents=True, exist_ok=True)
    snapshot = dt.date(2026, 11, 8)
    groups, wells = collections.defaultdict(list), collections.defaultdict(list)
    for row in dbf(source / "OWP_SHP.ZIP"):
        if row["TypeID"] == "Location ID":
            groups[row["SiteID"]].append(row)
    for row in dbf(source / "WELLS_SHP.ZIP"):
        row["api10"] = api10(row["API_County"], row["API_Seq"])
        wells[row["Loc_ID"]].append(row)
    ranked, unranked, physical = [], [], []
    for sid, records in sorted(groups.items()):
        statuses = {r["OWPStatus"] for r in records}
        if statuses & {"Completed", "Federal"} or not statuses & {"Planned", "In_Progress"}:
            continue
        ranks = {r["PriorityRk"] for r in records if r["PriorityRk"]}
        scores = {number(r["PrioritySc"]) for r in records if number(r["PrioritySc"]) is not None}
        counts = {number(r["CountUnplu"]) for r in records if number(r["CountUnplu"]) is not None}
        if len(ranks) > 1 or len(scores) > 1 or len(counts) != 1:
            raise ValueError(f"Conflicting/incomplete site aggregation: {sid}")
        count = next(iter(counts))
        if count < 0 or count != int(count):
            raise ValueError("Invalid remaining-well count")
        row = {
            "location_id": sid, "rank_snapshot_date": snapshot.isoformat(),
            "official_rank": next(iter(ranks)) if ranks else "",
            "official_priority_score": next(iter(scores)) if scores else "",
            "remaining_wells_to_plug": int(count),
            "site_status_at_snapshot": ";".join(sorted(statuses)),
            "basin": ";".join(sorted({r["BasinName"] for r in records if r["BasinName"]})),
            "county": "",  # Not supplied in OWP DBF; do not invent a target-source county.
            "label_snapshot_basis": "GIS export retrieval date; individual rank assignment dates unknown",
        }
        if not ranks:
            unranked.append(row)
            continue
        if not scores:
            raise ValueError("Ranked site has no numeric score")
        score = next(iter(scores))
        if not 0 <= score <= 100 or row["official_rank"] != ("Low" if score < 45 else "Medium" if score < 65 else "High"):
            raise ValueError("Score/category mismatch")
        ranked.append(row)
        site_wells = wells[sid]
        ages = [(snapshot - date(w["Spud_Date"])).days / 365.25 for w in site_wells
                if date(w["Spud_Date"]) and dt.date(1800, 1, 1) < date(w["Spud_Date"]) < snapshot]
        depths = [number(w["Max_MD"]) for w in site_wells if (number(w["Max_MD"]) or 0) > 0]
        vertical = [number(w["Max_TVD"]) for w in site_wells if (number(w["Max_TVD"]) or 0) > 0]
        physical.append({
            "location_id": sid, "snapshot_date": snapshot.isoformat(),
            "gis_associated_well_count": len({w["api10"] for w in site_wells if w["api10"]}),
            "oldest_age_years": round(max(ages), 3) if ages else None,
            "median_age_years": round(statistics.median(ages), 3) if ages else None,
            "max_measured_depth_raw": max(depths) if depths else None,
            "median_measured_depth_raw": statistics.median(depths) if depths else None,
            "max_vertical_depth_raw": max(vertical) if vertical else None,
            "well_classes_raw": ";".join(sorted({w["Well_Class"] for w in site_wells if w["Well_Class"]})),
            "county_codes_raw": ";".join(sorted({w["API_County"] for w in site_wells if w["API_County"]})),
        })
    assert len({r["location_id"] for r in ranked}) == len(ranked) == len(physical)
    write_csv(output / "latest_open_ranked_targets.csv", ranked)
    write_csv(output / "latest_open_unranked_targets.csv", unranked)
    write_csv(output / "latest_site_physical_attributes.csv", physical)
    pmap = {r["location_id"]: r for r in physical}
    def summarize(rs):
        class_counts = collections.Counter(r["official_rank"] for r in rs)
        return {"sites": len(rs), "class_counts": dict(class_counts),
                "class_percentages": {k: round(v / len(rs) * 100, 2) for k, v in class_counts.items()},
                "has_current_gis_wells": sum(pmap[r["location_id"]]["gis_associated_well_count"] > 0 for r in rs),
                "age_and_depth": sum(pmap[r["location_id"]]["oldest_age_years"] is not None and pmap[r["location_id"]]["max_measured_depth_raw"] is not None for r in rs)}
    summary = {"snapshot_basis": "retrieval date 2026-11-08, source Last-Modified 2026-11-07; no claim of rank assignment date",
               "cohort_rule": "TypeID=Location ID; any Planned/In_Progress row; exclude any Completed/Federal row; one unambiguous score/rank per site",
               "ranked_open": summarize(ranked),
               "ranked_with_remaining_wells": summarize([r for r in ranked if r["remaining_wells_to_plug"] > 0]),
               "ranked_without_remaining_wells": summarize([r for r in ranked if r["remaining_wells_to_plug"] == 0]),
               "unranked_open_sites_retained_separately": len(unranked),
               "score_category_alignment": "All ranked cohort scores map exactly to category thresholds",
               "physical_join_rule": "Current GIS Loc_ID -> target Location ID; associated wells are not automatically all orphan wells",
               "limitations": ["Candidate operational cohort, not a substitute for the July 2025 annual population.", "Depth units/plausibility and condition semantics require validation before modeling.", "Current snapshot imitation does not validate future-event prediction."]}
    (output / "latest_cohort_checks.json").write_text(json.dumps(summary, indent=2) + "\n")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()

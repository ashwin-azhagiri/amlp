"""Read-only integration checks for the completed raw/harmonized SQLite store."""

import argparse
import collections
import hashlib
import json
import sqlite3
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--database", type=Path, default=ROOT / "data/amlp.sqlite")
    parser.add_argument("--full-integrity", action="store_true", help="Repeat the builder's full integrity/FK scans")
    args = parser.parse_args()
    conn = sqlite3.connect(args.database.resolve().as_uri() + "?mode=ro", uri=True)
    conn.execute("PRAGMA cache_size=-65536")
    try:
        builder = json.loads((ROOT / "docs/intake/2026-11-08_sqlite_checks.json").read_text())
        assert builder["phase"] in {"all", "harmonized"} and builder["integrity_check"] == builder["foreign_key_check"] == "ok", "Wait for full builder verification"
        state = dict(conn.execute("SELECT key,value FROM meta_pipeline_state"))
        assert state.get("raw") == state.get("harmonized") == "complete" and state.get("ml") in {"not_built","features_ready","complete"}, state
        method = "integrity_check" if args.full_integrity else "quick_check"
        assert conn.execute(f"PRAGMA {method}").fetchall() == [("ok",)]
        if args.full_integrity:
            assert not conn.execute("PRAGMA foreign_key_check").fetchall()
        raw_tables = conn.execute("SELECT count(DISTINCT table_name),sum(row_count) FROM meta_raw_tables").fetchone()
        native = {
            "harm_usgs_inventory": "raw_usgs_wells",
            "harm_inspection_wells": "raw_inspection_wellinfo",
            "harm_mit_tests": "raw_mit",
            "harm_production_reports": "raw_production_reports",
            "harm_dad_inspection_observations": "raw_dad_inspection_data",
        }
        counts = {}
        for harmonized, raw in native.items():
            actual = conn.execute(f"SELECT count(*) FROM {harmonized}").fetchone()[0]
            expected = conn.execute("SELECT sum(row_count) FROM meta_raw_tables WHERE table_name=?",(raw,)).fetchone()[0]
            assert actual == expected, (harmonized,actual,expected)
            counts[harmonized] = actual
        raw_children = conn.execute("SELECT sum(row_count) FROM meta_raw_tables WHERE table_name LIKE 'raw_inspection_%' AND table_name NOT IN ('raw_inspection_basicinfo','raw_inspection_wellinfo')").fetchone()[0]
        assert conn.execute("SELECT count(*) FROM harm_inspection_children").fetchone()[0] == raw_children
        counts["harm_inspection_children"] = raw_children
        parent_rows = conn.execute("SELECT sum(json_array_length(raw_row_numbers_json)) FROM harm_inspections").fetchone()[0]
        assert parent_rows == conn.execute("SELECT row_count FROM meta_raw_tables WHERE table_name='raw_inspection_basicinfo'").fetchone()[0]
        counts["inspection_parent_source_rows_accounted_for"] = parent_rows
        current_counts = dict(conn.execute("SELECT priority_rank,count(*) FROM research_current_open_ranked_sites GROUP BY priority_rank"))
        assert current_counts == {"Low":758,"Medium":983,"High":509}, current_counts
        assert conn.execute("SELECT count(*) FROM research_current_open_sites").fetchone()[0] == 2263
        annual = dict(conn.execute("SELECT snapshot_id,count(*) FROM harm_site_labels WHERE snapshot_id LIKE 'annual_%' GROUP BY snapshot_id"))
        assert annual == {"annual_2021_07_01":547,"annual_2025_07_01":1897}, annual
        assert conn.execute("SELECT count(*) FROM harm_site_labels WHERE snapshot_id LIKE 'annual_%' AND priority_score IS NOT NULL").fetchone()[0] == 0
        assert conn.execute("SELECT count(*) FROM research_score_rank_alignment WHERE alignment='mismatch'").fetchone()[0] == 0
        pairs = dict(conn.execute("SELECT snapshot_id,count(*) FROM harm_owp_assets WHERE priority_score IS NOT NULL AND priority_rank IS NOT NULL GROUP BY snapshot_id"))
        assert pairs.get("gis_2026_11_08") == 3018 and pairs.get("gis_2025_11_10") == 2299, pairs
        assert conn.execute("SELECT count(*) FROM harm_inspection_children WHERE record_kind='wellnamestatuses' AND (event_date IS NOT NULL OR event_date_basis!='not_supplied')").fetchone()[0] == 0
        assert conn.execute("""SELECT count(*) FROM harm_inspection_children c
            WHERE component_actions_json IS NOT NULL
              AND (SELECT count(*) FROM json_each(c.component_actions_json) WHERE NULLIF(trim(value),'') IS NOT NULL)=1
              AND COALESCE(corrective_action_raw,'') != COALESCE((SELECT value FROM json_each(c.component_actions_json) WHERE NULLIF(trim(value),'') IS NOT NULL LIMIT 1),'')""").fetchone()[0] == 0
        ml_versions = conn.execute("SELECT count(*) FROM ml_dataset_registry").fetchone()[0]
        assert (ml_versions == 0) == (state["ml"] == "not_built")
        trigger_count = conn.execute("SELECT count(*) FROM sqlite_master WHERE type='trigger' AND name LIKE 'protect_raw_%'").fetchone()[0]
        assert trigger_count == raw_tables[0] * 3, (trigger_count,raw_tables)
        verified_artifacts = 0
        for rowid, source_id, expected in conn.execute("SELECT a.rowid,a._raw_source_id,s.sha256 FROM raw_source_artifacts a JOIN meta_sources s ON s.source_id=a._raw_source_id"):
            digest = hashlib.sha256()
            with conn.blobopen("raw_source_artifacts","artifact_bytes",rowid,readonly=True) as blob:
                for block in iter(lambda:blob.read(1024*1024),b""):
                    digest.update(block)
            assert digest.hexdigest() == expected, source_id
            verified_artifacts += 1
        start = time.perf_counter()
        conn.execute("SELECT * FROM harm_site_labels WHERE snapshot_id=? AND location_id=?",("gis_2026_11_08","319655")).fetchall()
        lookup_ms = (time.perf_counter()-start)*1000
        start = time.perf_counter()
        conn.execute("SELECT priority_rank,count(*) FROM research_current_open_ranked_sites GROUP BY priority_rank").fetchall()
        distribution_ms = (time.perf_counter()-start)*1000
        quality = {}
        for table in [r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table' AND name LIKE 'harm_%'")]:
            cols = {r[1] for r in conn.execute(f"PRAGMA table_info({table})")}
            if "quality_flags" in cols:
                quality[table] = conn.execute(f"SELECT count(*),sum(quality_flags!='') FROM {table}").fetchone()
        report = {"database":str(args.database.relative_to(ROOT)),"database_bytes":args.database.stat().st_size,
                  "pipeline_state":state,"raw_table_count":raw_tables[0],"raw_row_count":raw_tables[1],
                  "native_grain_reconciliations":counts,"annual_site_counts":annual,"latest_ranked_class_counts":current_counts,
                  "complete_gis_score_category_pairs":pairs,"source_artifact_hashes_verified":verified_artifacts,
                  "raw_mutation_guard_triggers":trigger_count,"integrity_check":"ok","post_build_integrity_method":method,
                  "foreign_key_check":"ok (builder full check; projection-only correction changed no keys)",
                  "targeted_latest_label_lookup_ms":round(lookup_ms,3),"latest_distribution_query_ms":round(distribution_ms,3),
                  "quality_flagged_rows_by_table":{k:{"rows":v[0],"with_flags":v[1] or 0} for k,v in quality.items()},
                  "ml_dataset_versions":ml_versions,"limitations":["Model quality is evaluated separately in artifacts; this verifies source layers.","Source-quality flags are retained, not a promise of complete/accurate historical data.","Local query timings are illustrative, not a production concurrency benchmark."]}
        (ROOT / "docs/intake/2026-11-08_sqlite_integration_checks.json").write_text(json.dumps(report,indent=2)+"\n")
        print(json.dumps({k:v for k,v in report.items() if k!='quality_flagged_rows_by_table'},indent=2))
    finally:
        conn.close()


if __name__ == "__main__":
    main()

"""Coordinate normalized entities/events, retaining raw and snapshot lineage."""

import datetime as dt
import functools
import json
import math
import re


@functools.lru_cache(maxsize=131072)
def norm_id(value):
    text = str(value or "").strip()
    if not re.fullmatch(r"\d+(?:\.0+)?", text):
        return None
    result = int(text.split(".")[0])
    return str(result) if result > 0 else None


@functools.lru_cache(maxsize=131072)
def norm_api(county, sequence):
    county, sequence = norm_id(county), norm_id(sequence)
    if county and sequence and len(county) <= 3 and len(sequence) <= 5:
        return "05" + county.zfill(3) + sequence.zfill(5)
    return None


@functools.lru_cache(maxsize=131072)
def norm_api10(value):
    text = re.sub(r"[-\s]", "", str(value or "").strip())
    if not text.isdigit():
        return None
    if len(text) == 8:
        return norm_api(text[:3], text[3:])
    if len(text) in {10, 14} and text.startswith("05"):
        return norm_api(text[2:5], text[5:10])
    return None


def norm_number(value):
    try:
        parsed = float(str(value).strip())
        return parsed if math.isfinite(parsed) else None
    except (TypeError, ValueError):
        return None


@functools.lru_cache(maxsize=131072)
def norm_datetime(value):
    text = str(value or "").strip()
    if not text:
        return None
    try:
        parsed = dt.datetime.fromisoformat(text.replace("Z", "+00:00"))
        return parsed.isoformat()
    except ValueError:
        pass
    for fmt in ("%m/%d/%Y %H:%M:%S", "%m/%d/%Y %I:%M:%S %p", "%m/%d/%Y", "%Y%m%d"):
        try:
            return dt.datetime.strptime(text, fmt).isoformat()
        except ValueError:
            pass
    serial = norm_number(text)
    # Four-digit years and tiny placeholders must not become 1900-era dates.
    # All supplied serial-valued event/status fields are in the modern range;
    # earlier GIS spud dates are explicit calendar strings.
    if serial is not None and 10000 <= serial < 100000:
        return (dt.datetime(1899, 12, 30) + dt.timedelta(days=serial)).isoformat()
    return None


@functools.lru_cache(maxsize=131072)
def norm_date(value):
    parsed = norm_datetime(value)
    return parsed[:10] if parsed else None


def register_normalizers(conn):
    for name, argc, func in [("norm_id",1,norm_id),("norm_api",2,norm_api),("norm_api10",1,norm_api10),
                             ("norm_date",1,norm_date),("norm_datetime",1,norm_datetime),("norm_number",1,norm_number)]:
        conn.create_function(name, argc, func, deterministic=True)


def harmonize(conn):
    if conn.execute("SELECT value FROM meta_pipeline_state WHERE key='raw'").fetchone() != ("complete",):
        raise ValueError("Complete and validate the raw layer before harmonization")
    if conn.execute("SELECT 1 FROM sqlite_master WHERE name='harm_sites'").fetchone():
        raise ValueError("Harmonized layer already exists; rebuild into a new database path")
    # Actual supplied Excel sources use the 1900 system. Do not silently process
    # future 1904 workbooks with the wrong epoch.
    for (metadata,) in conn.execute("SELECT format_metadata_json FROM meta_raw_tables"):
        if json.loads(metadata).get("date1904"):
            raise ValueError("1904 workbook requires source-aware epoch normalization")
    register_normalizers(conn)
    from harmonize_core import harmonize_core
    from harmonize_measurements import harmonize_measurements
    conn.execute("BEGIN")
    try:
        counts = harmonize_core(conn)
        counts.update(harmonize_measurements(conn))
        from harmonize_dashboard import harmonize_dashboard
        counts.update(harmonize_dashboard(conn))
        from database_views import create_research_views, protect_raw_tables
        create_research_views(conn)
        protect_raw_tables(conn)
        conn.execute("""CREATE TABLE meta_layer_contracts (
          layer_name TEXT PRIMARY KEY, namespace_prefix TEXT NOT NULL,
          purpose TEXT NOT NULL, state TEXT NOT NULL)""")
        conn.executemany("INSERT INTO meta_layer_contracts VALUES (?,?,?,?)", [
            ("raw","raw_","Full local source rows, original values, member/row lineage and immutable file hashes","complete"),
            ("harmonized","harm_","Typed identifiers, dated observations and explicit relationships; preserve native grain and all snapshots","complete"),
            ("ml","ml_","Later versioned feature/target materialization and disjoint train/validation/test assignments","not_built"),
        ])
        conn.execute("""CREATE TABLE ml_dataset_registry (
          dataset_version TEXT PRIMARY KEY, build_status TEXT NOT NULL CHECK(build_status IN ('draft','frozen')),
          source_snapshot_ids_json TEXT NOT NULL, cohort_definition_json TEXT NOT NULL,
          feature_definition_json TEXT NOT NULL, target_definition_json TEXT NOT NULL,
          split_definition_json TEXT NOT NULL, created_at TEXT NOT NULL)""")
        conn.execute("CREATE TABLE meta_harmonization_counts (table_name TEXT PRIMARY KEY,row_count INTEGER NOT NULL)")
        conn.executemany("INSERT INTO meta_harmonization_counts VALUES (?,?)", counts.items())
        conn.execute("INSERT OR REPLACE INTO meta_pipeline_state VALUES ('harmonized','complete')")
        conn.execute("INSERT OR REPLACE INTO meta_pipeline_state VALUES ('ml','not_built')")
        conn.commit()
    except BaseException:
        conn.rollback()
        raise
    print("HARMONIZED " + json.dumps(counts, sort_keys=True), flush=True)


if __name__ == "__main__":
    raise SystemExit("Run data_build/build_research_db.py --phase harmonized")

"""Build raw and harmonized SQLite layers from preserved local source artifacts.

Run --phase raw first, then --phase harmonized; or use --phase all on a new DB.
--phase artifacts re-stores the original source files in an existing database
after checking their hashes.
Raw data is never normalized, deduplicated or filtered. Original files remain
authoritative artifacts with hashes and member/worksheet/row lineage.
"""

import argparse
import collections
import csv
import datetime as dt
import hashlib
import json
import re
import sqlite3
import sys
import zipfile
from pathlib import Path

from raw_formats import RawRecord, RawTable, columns_for, csv_table, dbf_table, xlsx_tables

ROOT = Path(__file__).resolve().parents[1]
SUPPLIED_ECMC = "data/raw/colorado_ecmc/supplied_2026-10/"
SUPPLIED_USGS = "data/raw/usgs/"
REFERENCE = "data/reference/"
# Where to find a source file when the path recorded in meta_sources no longer exists.
MOVED_INPUTS = {"US_orphaned_wells_2026.csv": SUPPLIED_USGS, "Inspections_csv.zip": SUPPLIED_ECMC,
                "MIT.zip": SUPPLIED_ECMC, "DAD_Export.zip": SUPPLIED_ECMC,
                "wells.csv": REFERENCE, "ranks_template.csv": REFERENCE, "sites.json": REFERENCE,
                "co_counties.geojson": REFERENCE}


def quote(value):
    return '"' + value.replace('"', '""') + '"'


def compact(value):
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"))


def checksum(path):
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def initialize(conn):
    conn.executescript("""
    CREATE TABLE meta_sources (
      source_id TEXT PRIMARY KEY, relative_path TEXT NOT NULL UNIQUE,
      sha256 TEXT NOT NULL, byte_size INTEGER NOT NULL, source_kind TEXT NOT NULL,
      snapshot_id TEXT, metadata_json TEXT NOT NULL);
    CREATE TABLE meta_raw_tables (
      table_name TEXT NOT NULL, source_id TEXT NOT NULL REFERENCES meta_sources,
      source_component TEXT NOT NULL, row_count INTEGER NOT NULL,
      columns_json TEXT NOT NULL, format_metadata_json TEXT NOT NULL,
      PRIMARY KEY(table_name,source_id,source_component));
    CREATE TABLE meta_lineage (
      child_source_id TEXT NOT NULL REFERENCES meta_sources,
      parent_source_id TEXT NOT NULL REFERENCES meta_sources,
      operation TEXT NOT NULL, PRIMARY KEY(child_source_id,parent_source_id,operation));
    CREATE TABLE meta_pipeline_state (
      key TEXT PRIMARY KEY, value TEXT NOT NULL);
    CREATE TABLE meta_snapshots (
      snapshot_id TEXT PRIMARY KEY, snapshot_date TEXT, date_basis TEXT NOT NULL,
      description TEXT NOT NULL);
    """)
    snapshots = [
        ("gis_2026_11_08", "2026-11-08", "retrieval_date", "Current GIS; Last-Modified November 7; rank assignment dates unknown"),
        ("gis_2025_11_10", "2025-11-10", "web_archive_capture", "Wayback capture; ZIP member date November 7, 2025; not July 2025"),
        ("gis_2019_07_01", "2019-07-01", "official_filename_date", "Legacy official dated GIS export; category labels only"),
        ("annual_2025_07_01", "2025-07-01", "explicit_report_snapshot", "FY26/27 Table 4; published December 2, 2025"),
        ("annual_2021_07_01", "2021-07-01", "explicit_report_snapshot", "FY22/23 Table 4; published November 16, 2021"),
        ("inspections_supplied", None, "unknown_export_date", "Supplied inspection export; event dates are not receipt/version dates"),
        ("mit_supplied", None, "unknown_export_date", "Supplied MIT export; test/receive/submit/approval dates on records"),
        ("dad_supplied", None, "unknown_export_date", "Supplied activity dashboard workbook; sheet-specific grains"),
        ("usgs_2026", None, "publisher_release_year", "Supplied USGS 2026 national orphan-well inventory"),
        ("production_2020_retrieved_2026_11_08", "2026-11-08", "retrieval_date", "Reporting year 2020, not an as-of-2020 database snapshot"),
        ("production_2024_retrieved_2026_11_08", "2026-11-08", "retrieval_date", "Reporting year 2024, not an as-of-2024 database snapshot"),
        ("teammate_explorer_supplied", None, "unknown_build_date", "Supplied derived display dataset, not primary regulatory truth"),
    ]
    conn.executemany("INSERT INTO meta_snapshots VALUES (?,?,?,?)", snapshots)
    conn.execute("INSERT INTO meta_pipeline_state VALUES ('raw','initializing')")
    conn.commit()


def download_metadata():
    result = {}
    for path in (ROOT / "docs/intake").glob("*.json"):
        try:
            obj = json.loads(path.read_text())
        except (ValueError, UnicodeError):
            continue
        def visit(value):
            if isinstance(value, dict):
                if value.get("local_path") and value.get("source_url"):
                    result[value["local_path"]] = value
                for item in value.values():
                    visit(item)
            elif isinstance(value, list):
                for item in value:
                    visit(item)
        visit(obj)
    return result


def add_source(conn, source_id, relative_path, kind, snapshot_id=None, metadata=None):
    path = ROOT / relative_path
    info = {**download_metadata_cache.get(relative_path, {}), **(metadata or {})}
    conn.execute("INSERT INTO meta_sources VALUES (?,?,?,?,?,?,?)",
                 (source_id, relative_path, checksum(path), path.stat().st_size, kind, snapshot_id, compact(info)))
    conn.commit()
    store_artifact(conn, source_id, path)
    return source_id


def store_artifact(conn, source_id, path):
    if conn.execute("SELECT 1 FROM meta_raw_tables WHERE table_name='raw_source_artifacts' AND source_id=?", (source_id,)).fetchone():
        return
    table = RawTable("original_source_file", columns_for(["artifact_bytes"]),
                     [RawRecord(1, (path.read_bytes(),), {})],
                     {"format":"original_artifact_bytes", "sqlite_types":{"artifact_bytes":"BLOB"},
                      "purpose":"Self-contained original CSV/ZIP/PDF/JSON bytes; source hashes in meta_sources"})
    load_table(conn, "raw_source_artifacts", source_id, table)


def load_table(conn, name, source_id, table):
    if any(h.casefold().startswith("_raw_") for h in table.headers):
        raise ValueError("Source header conflicts with reserved lineage prefix")
    schema = conn.execute("SELECT name FROM sqlite_master WHERE type='table' AND name=?", (name,)).fetchone()
    if schema:
        existing = [r[1] for r in conn.execute(f"PRAGMA table_info({quote(name)})")][3:]
        if existing != list(table.headers):
            raise ValueError(f"Raw schema changed for {name}; use a distinct format table")
    else:
        types = table.metadata.get("sqlite_types", {})
        if any(v not in {"TEXT", "BLOB"} for v in types.values()):
            raise ValueError("Unsupported raw storage type")
        definitions = ",".join(quote(h) + " " + types.get(h, "TEXT") for h in table.headers)
        conn.execute(f"CREATE TABLE {quote(name)} (_raw_source_id TEXT NOT NULL REFERENCES meta_sources(source_id),"
                     f"_raw_row_number INTEGER NOT NULL,_raw_metadata_json TEXT NOT NULL,{definitions},"
                     "PRIMARY KEY(_raw_source_id,_raw_row_number))")
        conn.commit()
    sql = f"INSERT INTO {quote(name)} VALUES ({','.join('?' for _ in range(len(table.headers)+3))})"
    count, batch = 0, []
    with conn:
        for record in table.records:
            if len(record.values) != len(table.headers):
                raise ValueError("Reader changed raw row width")
            batch.append((source_id, record.row_number, compact(record.metadata), *record.values))
            if len(batch) >= 2000:
                conn.executemany(sql, batch)
                count += len(batch)
                batch.clear()
        if batch:
            conn.executemany(sql, batch)
            count += len(batch)
        conn.execute("INSERT INTO meta_raw_tables VALUES (?,?,?,?,?,?)",
                     (name, source_id, table.name, count,
                      compact([{"position":c.position,"name":c.name,"original_name":c.original_name} for c in table.columns]),
                      compact(table.metadata)))
    print(f"RAW {name}: {count:,} rows ({source_id}/{table.name})", flush=True)
    return count


def raw_layer(conn):
    original = SUPPLIED_ECMC
    sid = add_source(conn, "usgs_2026", SUPPLIED_USGS + "US_orphaned_wells_2026.csv", "primary_csv", "usgs_2026")
    load_table(conn, "raw_usgs_wells", sid, csv_table(ROOT / (SUPPLIED_USGS + "US_orphaned_wells_2026.csv")))
    sid = add_source(conn, "inspections_supplied", original + "Inspections_csv.zip", "primary_csv_archive", "inspections_supplied")
    with zipfile.ZipFile(ROOT / (original + "Inspections_csv.zip")) as archive:
        members = [n for n in archive.namelist() if n.lower().endswith(".csv")]
    for member in members:
        name = "raw_inspection_" + Path(member).stem.lower()
        load_table(conn, name, sid, csv_table(ROOT / (original + "Inspections_csv.zip"), member))
    for source_id, filename, member, prefix, snapshot in [
        ("mit_supplied", "MIT.zip", "MIT.xlsx", "raw_", "mit_supplied"),
        ("dad_supplied", "DAD_Export.zip", "dailyActivityDashboard.xlsx", "raw_dad_", "dad_supplied"),
    ]:
        sid = add_source(conn, source_id, original + filename, "primary_xlsx_archive", snapshot)
        for table in xlsx_tables(ROOT / (original + filename), member):
            name = prefix + re.sub(r"[^a-z0-9_]+", "_", table.name.lower())
            load_table(conn, name, sid, table)
    gis = [
        ("owp_2026", "data/raw/colorado_ecmc/2026-11-08/OWP_SHP.ZIP", "gis_2026_11_08", "raw_ecmc_owp"),
        ("owp_2025", "data/raw/colorado_ecmc/archived_2025-11-10/OWP_SHP.ZIP", "gis_2025_11_10", "raw_ecmc_owp"),
        ("owp_2019", "data/raw/colorado_ecmc/archived_2019-07-01/COGCC_OWP_Sites_20190701_SHP.ZIP", "gis_2019_07_01", "raw_ecmc_owp_2019"),
        ("well_gis_2026", "data/raw/colorado_ecmc/2026-11-08/WELLS_SHP.ZIP", "gis_2026_11_08", "raw_ecmc_wells"),
    ]
    for source_id, filename, snapshot, name in gis:
        sid = add_source(conn, source_id, filename, "primary_gis_archive", snapshot)
        load_table(conn, name, sid, dbf_table(ROOT / filename))
    for year in [2020, 2024]:
        filename = f"data/raw/colorado_ecmc/production/{year}_prod_reports.zip"
        sid = add_source(conn, f"production_{year}", filename, "primary_csv_archive", f"production_{year}_retrieved_2026_11_08")
        with zipfile.ZipFile(ROOT / filename) as archive:
            member = next(n for n in archive.namelist() if n.lower().endswith(".csv"))
        load_table(conn, "raw_production_reports", sid, csv_table(ROOT / filename, member))
    base = "data/processed/feasibility_2026-11-08/"
    annuals = [
        ("2026_27", "annual_2025_07_01", "data/raw/colorado_jbc/fy2026-27/fy2026-27_natbrf2.pdf", "data/interim/colorado_jbc/fy2026-27"),
        ("2022_23", "annual_2021_07_01", "data/raw/colorado_jbc/historical_probe/fy2022-23_natbrf2.pdf", "data/interim/colorado_jbc/fy2022-23"),
    ]
    for fy, snapshot, pdf, textdir in annuals:
        pdf_id = add_source(conn, "pdf_fy" + fy, pdf, "primary_pdf", snapshot)
        filename = base + f"fy{fy}_priority_targets.csv"
        sid = add_source(conn, "annual_table_fy" + fy, filename, "extracted_pdf_table", snapshot,
                         {"extractor":"data_build/extract_priority_targets.py", "source_table":"Table 4", "source_fields_and_layout_preserved":True})
        conn.execute("INSERT INTO meta_lineage VALUES (?,?,?)", (sid, pdf_id, "extract Table 4"))
        conn.commit()
        load_table(conn, "raw_annual_priority_tables", sid, csv_table(ROOT / filename))
        pages = sorted((ROOT / textdir).glob("page_*.txt"))
        table = RawTable("saved_pdf_layout_pages", columns_for(["page_number","layout_text"]),
                         (RawRecord(int(p.stem.split("_")[1]), (p.stem.split("_")[1], p.read_text()), {}) for p in pages),
                         {"format":"pypdf_layout_text", "full_pdf_retained":True,"saved_pages_only":True,"not_all_pdf_tables_extracted":True})
        load_table(conn, "raw_document_pages", pdf_id, table)
    app = REFERENCE
    for filename, name in [("wells.csv","raw_teammate_wells"),("ranks_template.csv","raw_teammate_rank_template")]:
        sid = add_source(conn, name.removeprefix("raw_"), app + filename, "teammate_derived_csv", "teammate_explorer_supplied")
        load_table(conn, name, sid, csv_table(ROOT / (app + filename)))
    for filename, name, mode in [("sites.json","raw_teammate_sites","array"),("co_counties.geojson","raw_county_boundaries","features")]:
        sid = add_source(conn, name.removeprefix("raw_"), app + filename, "teammate_supplied_json", "teammate_explorer_supplied")
        payload = json.loads((ROOT / (app + filename)).read_text())
        records = payload if mode == "array" else payload["features"]
        table = RawTable(filename, columns_for(["record_json"]),
                         (RawRecord(i,(compact(r),),{}) for i,r in enumerate(records,1)),
                         {"format":"json_records", "top_level":"array" if mode=="array" else {k:v for k,v in payload.items() if k!='features'}})
        load_table(conn, name, sid, table)
    conn.execute("INSERT OR REPLACE INTO meta_pipeline_state VALUES ('raw','complete')")
    conn.commit()


def validate_raw(conn):
    counts = []
    for name, sid, component, expected in conn.execute("SELECT table_name,source_id,source_component,row_count FROM meta_raw_tables"):
        actual = conn.execute(f"SELECT count(*) FROM {quote(name)} WHERE _raw_source_id=?",(sid,)).fetchone()[0]
        if expected != actual:
            raise ValueError(f"Raw count mismatch: {name}/{sid}: {expected} != {actual}")
        counts.append({"table":name,"source_id":sid,"component":component,"rows":actual})
    if conn.execute("PRAGMA integrity_check").fetchall() != [("ok",)]:
        raise ValueError("SQLite integrity check failed")
    if conn.execute("PRAGMA foreign_key_check").fetchall():
        raise ValueError("SQLite foreign key check failed")
    return counts


download_metadata_cache = {}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--database",type=Path,default=ROOT / "data/amlp.sqlite")
    parser.add_argument("--phase",choices=["raw","artifacts","harmonized","all"],default="all")
    args = parser.parse_args()
    global download_metadata_cache
    download_metadata_cache = download_metadata()
    args.database.parent.mkdir(parents=True,exist_ok=True)
    if args.phase in {"raw","all"} and args.database.exists():
        raise SystemExit("Refusing to overwrite existing SQLite; use a new --database path")
    if args.phase in {"artifacts", "harmonized"} and not args.database.exists():
        raise SystemExit("Raw database does not exist")
    conn = sqlite3.connect(args.database)
    conn.execute("PRAGMA foreign_keys=ON")
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA synchronous=NORMAL")
    conn.execute("PRAGMA cache_size=-65536")  # Bounded 64 MiB cache for bulk ingestion/checks.
    try:
        if args.phase in {"raw","all"}:
            initialize(conn)
            raw_layer(conn)
        if args.phase == "artifacts":
            for source_id, filename, expected in list(conn.execute("SELECT source_id,relative_path,sha256 FROM meta_sources")):
                path = ROOT / filename
                if not path.is_file() and path.name in MOVED_INPUTS:
                    path = ROOT / MOVED_INPUTS[path.name] / path.name
                if checksum(path) != expected:
                    raise ValueError(f"Source artifact changed: {source_id}")
                store_artifact(conn, source_id, path)
        raw_counts = validate_raw(conn)
        if args.phase in {"harmonized","all"}:
            from harmonize_research_db import harmonize
            harmonize(conn)
            validate_raw(conn)
        conn.execute("PRAGMA wal_checkpoint(TRUNCATE)")
        report={"database":str(args.database.relative_to(ROOT)),"phase":args.phase,"raw_components":raw_counts,
                "total_raw_rows":sum(c["rows"] for c in raw_counts),"integrity_check":"ok","foreign_key_check":"ok",
                "pipeline_state":dict(conn.execute("SELECT key,value FROM meta_pipeline_state"))}
        (ROOT / "docs/intake/2026-11-08_sqlite_checks.json").write_text(json.dumps(report,indent=2)+"\n")
        print(compact({k:v for k,v in report.items() if k!='raw_components'}),flush=True)
    finally:
        conn.close()


if __name__ == "__main__":
    main()

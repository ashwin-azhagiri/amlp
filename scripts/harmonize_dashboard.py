"""Harmonize DAD observations and county summaries while preserving their grains.

The database builder supplies raw DAD tables, core entities/inspections and the
SQL normalizers norm_api, norm_api10, norm_id, norm_date and norm_number. Every
source row is retained. Facility IDs are never interpreted as Location IDs;
aggregate county metrics are not inserted into per-well production tables.
"""

import sqlite3


def _q(name):
    return '"' + name.replace('"', '""') + '"'


def _text(name):
    return f"NULLIF(TRIM(CAST({_q(name)} AS TEXT)), '')"


def _flags(items):
    if not items:
        return "''"
    return "RTRIM(" + " || ".join(f"CASE WHEN {condition} THEN '{code};' ELSE '' END" for code, condition in items) + ", ';')"


def _columns(conn, table):
    return {row[1] for row in conn.execute(f"PRAGMA table_info({_q(table)})")}


def _lineage_trigger(conn, output, raw):
    conn.execute(f"""CREATE TRIGGER IF NOT EXISTS {_q('trg_' + output + '_' + raw)}
        BEFORE INSERT ON {_q(output)}
        WHEN NEW.raw_table='{raw}' AND NOT EXISTS (
            SELECT 1 FROM {_q(raw)}
            WHERE _raw_source_id=NEW.source_id AND _raw_row_number=NEW.raw_row_number)
        BEGIN SELECT RAISE(ABORT, 'Invalid DAD source-row lineage'); END""")


ACTIVITY_SPECS = {
    "raw_dad_noav": {
        "kind": "noav", "grain": "source enforcement notice record",
        "api": ("API County Code", "API Sequence Number"),
        "ids": {"facility_id": "Facility ID", "doc_num": "Document Number", "operator_number": "Operator Number"},
        "dates": {"event_date": "NOAV Issue Date", "issued_date": "NOAV Issue Date", "discovery_date": "Initial Discovery Date", "violation_date": "Date Of Violation", "corrective_due_date": "Corrective Due Date", "corrective_start_date": "Corrective Start Date", "corrective_complete_date": "Corrective Action Complete Date", "resolved_date": "Final Resolution Date"},
        "text": {"county_name": "County", "municipality_raw": "Municipality", "corrective_action_complete_raw": "Corrective Action Complete"},
    },
    "raw_dad_notifications": {
        "kind": "notification", "grain": "source notification record",
        "api": ("API County Code", "API Sequence Number"),
        "ids": {"location_id": "Location ID", "facility_id": "Facility ID", "doc_num": "Doc Number"},
        "dates": {"event_date": "Date"},
        "text": {"subtype_raw": "Abbr", "county_name": "County", "municipality_raw": "Municipality"},
    },
    "raw_dad_operator_change": {
        "kind": "operator_change", "grain": "source well operator interval record",
        "api": ("API County Code", "API Sequence Number"),
        "ids": {"facility_id": "Facility ID", "operator_number": "Current Operator Number", "former_operator_number": "Former Operator Number"},
        "dates": {"event_date": "Start Date", "effective_start_date": "Start Date", "effective_end_date": "End Date", "status_date": "Status Date"},
        "text": {"status_raw": "Well Status", "county_name": "County", "municipality_raw": "Municipality"},
    },
    "raw_dad_plugged_wells": {
        "kind": "plugged_well", "grain": "source well status record",
        "api": ("API County Code", "API Sequence Number"),
        "ids": {"facility_id": "Facility ID"},
        "dates": {"event_date": "Status Date", "status_date": "Status Date"},
        "text": {"status_raw": "Status", "county_name": "County", "municipality_raw": "Municipality"},
    },
    "raw_dad_spills": {
        "kind": "spill_incident", "grain": "source spill incident report record",
        "api10": "API",
        "ids": {"facility_id": "Facility ID", "doc_num": "Doc Number", "operator_number": "Operator Number"},
        "dates": {"event_date": "Incident Date", "incident_date": "Incident Date", "submitted_date": "Submit Date", "resolved_date": "Resolution Date"},
        "text": {"subtype_raw": "Facility Type", "county_name": "County", "municipality_raw": "Municipality", "closed_raw": "Closed", "groundwater_impact_raw": "Groundwater Impact", "surface_water_impact_raw": "Surface Water Impact", "berm_contained_raw": "Berm Contained"},
    },
    "raw_dad_pending_permits": {
        "kind": "pending_permit", "grain": "source permit application record",
        "ids": {"doc_num": "Doc Number", "operator_number": "Operator Number"},
        "dates": {},
        "text": {"subtype_raw": "Type", "county_name": "County", "municipality_raw": "Municipality", "related_02a_raw": "Related 02A"},
    },
}

ACTIVITY_COLUMNS = [
    "api10", "location_id", "facility_id", "doc_num", "operator_number", "former_operator_number",
    "event_date", "issued_date", "discovery_date", "violation_date", "corrective_due_date",
    "corrective_start_date", "corrective_complete_date", "resolved_date", "submitted_date",
    "effective_start_date", "effective_end_date", "status_date", "incident_date",
    "status_raw", "subtype_raw", "county_name", "municipality_raw", "closed_raw",
    "groundwater_impact_raw", "surface_water_impact_raw", "berm_contained_raw",
    "corrective_action_complete_raw", "related_02a_raw",
]

SUMMARY_SPECS = {
    "raw_dad_spud_data": {
        "kind": "spud_activity", "grain": "source snapshot / county",
        "county_name": "County", "metrics": {"permitted_not_spud": "Permitted Not Spud", "spud_last_12_months": "Spud Last 12Mo"},
    },
    "raw_dad_production_boe": {
        "kind": "production_boe", "grain": "source county / municipality / report month",
        "county_name": "County", "municipality": "Municipality", "year": "Year", "month": "Month",
        "label": "Prod Date", "metrics": {"oil": "Oil", "gas": "Gas", "water": "Water"},
    },
    "raw_dad_inspection_required_hr": {
        "kind": "high_risk_inspection_required", "grain": "source snapshot / county code",
        "county_code": "County Code", "metrics": {"not_inspected": "NotInspected"},
    },
    "raw_dad_inspection_completed_hr": {
        "kind": "high_risk_inspection_completed", "grain": "source snapshot / county code",
        "county_code": "County Code", "metrics": {"inspected": "Inspected"},
    },
}


def _create(conn):
    statements = [
        """CREATE TABLE IF NOT EXISTS harm_dad_inspection_observations (
            source_id TEXT NOT NULL REFERENCES meta_sources(source_id),
            raw_row_number INTEGER NOT NULL,
            doc_num TEXT,
            location_id TEXT REFERENCES harm_sites(location_id),
            api10 TEXT REFERENCES harm_wells(api10),
            inspection_date TEXT,
            inspection_status_raw TEXT,
            county_name TEXT,
            county_code_raw TEXT,
            municipality_raw TEXT,
            corrective_action_present INTEGER NOT NULL CHECK(corrective_action_present IN (0,1)),
            parent_inspection_id TEXT REFERENCES harm_inspections(inspection_id),
            parent_match_count INTEGER NOT NULL,
            quality_flags TEXT NOT NULL,
            PRIMARY KEY(source_id,raw_row_number),
            FOREIGN KEY(source_id,raw_row_number)
                REFERENCES raw_dad_inspection_data(_raw_source_id,_raw_row_number)
        )""",
        f"""CREATE TABLE IF NOT EXISTS harm_dad_activity_observations (
            source_id TEXT NOT NULL REFERENCES meta_sources(source_id),
            raw_table TEXT NOT NULL CHECK(raw_table IN ({','.join(repr(x) for x in ACTIVITY_SPECS)})),
            raw_row_number INTEGER NOT NULL,
            record_kind TEXT NOT NULL,
            native_grain TEXT NOT NULL,
            {','.join(name + ' TEXT' for name in ACTIVITY_COLUMNS)},
            quality_flags TEXT NOT NULL,
            PRIMARY KEY(source_id,raw_table,raw_row_number),
            FOREIGN KEY(api10) REFERENCES harm_wells(api10),
            FOREIGN KEY(location_id) REFERENCES harm_sites(location_id)
        )""",
        f"""CREATE TABLE IF NOT EXISTS harm_dad_county_summaries (
            source_id TEXT NOT NULL REFERENCES meta_sources(source_id),
            raw_table TEXT NOT NULL CHECK(raw_table IN ({','.join(repr(x) for x in SUMMARY_SPECS)})),
            raw_row_number INTEGER NOT NULL,
            summary_kind TEXT NOT NULL,
            native_grain TEXT NOT NULL,
            county_name TEXT,
            county_code TEXT,
            municipality_raw TEXT,
            report_period TEXT,
            report_label_raw TEXT,
            asof_date TEXT,
            metrics_json TEXT NOT NULL CHECK(json_valid(metrics_json)),
            metric_units_status TEXT NOT NULL,
            quality_flags TEXT NOT NULL,
            PRIMARY KEY(source_id,raw_table,raw_row_number)
        )""",
        "CREATE INDEX IF NOT EXISTS idx_harm_dad_inspection_doc ON harm_dad_inspection_observations(doc_num)",
        "CREATE INDEX IF NOT EXISTS idx_harm_dad_inspection_site_date ON harm_dad_inspection_observations(location_id,inspection_date)",
        "CREATE INDEX IF NOT EXISTS idx_harm_dad_activity_api_date ON harm_dad_activity_observations(api10,event_date)",
        "CREATE INDEX IF NOT EXISTS idx_harm_dad_activity_site_date ON harm_dad_activity_observations(location_id,event_date)",
        "CREATE INDEX IF NOT EXISTS idx_harm_dad_activity_facility ON harm_dad_activity_observations(facility_id)",
        "CREATE INDEX IF NOT EXISTS idx_harm_dad_county_period ON harm_dad_county_summaries(county_name,county_code,report_period)",
    ]
    for sql in statements:
        conn.execute(sql)
    for table in ACTIVITY_SPECS:
        _lineage_trigger(conn, "harm_dad_activity_observations", table)
    for table in SUMMARY_SPECS:
        _lineage_trigger(conn, "harm_dad_county_summaries", table)


def _register(conn, table, api_expr="NULL", site_expr="NULL"):
    conn.execute(f"INSERT OR IGNORE INTO harm_wells(api10) SELECT DISTINCT {api_expr} FROM {_q(table)} WHERE {api_expr} IS NOT NULL")
    conn.execute(f"INSERT OR IGNORE INTO harm_sites(location_id) SELECT DISTINCT {site_expr} FROM {_q(table)} WHERE {site_expr} IS NOT NULL")


def _inspections(conn):
    table = "raw_dad_inspection_data"
    api_expr = 'norm_api("County Code","Sequence Number")'
    site_expr = 'norm_id("Location ID")'
    _register(conn, table, api_expr, site_expr)
    flags = [
        ("invalid_doc_num", f"{_text('Doc Number')} IS NOT NULL AND doc_num IS NULL"),
        ("invalid_location_id", f"{_text('Location ID')} IS NOT NULL AND location_id IS NULL"),
        ("invalid_api", f"({_text('County Code')} IS NOT NULL OR {_text('Sequence Number')} IS NOT NULL) AND api10 IS NULL"),
        ("invalid_inspection_date", f"{_text('Inspection Date')} IS NOT NULL AND inspection_date IS NULL"),
        ("parent_inspection_not_found", "doc_num IS NOT NULL AND parent_matches=0"),
        ("ambiguous_parent_inspection", "parent_matches>1"),
        ("parent_location_disagreement", "parent_matches=1 AND location_id IS NOT NULL AND parent_location IS NOT NULL AND location_id<>parent_location"),
        ("parent_date_disagreement", "parent_matches=1 AND inspection_date IS NOT NULL AND parent_date IS NOT NULL AND inspection_date<>parent_date"),
    ]
    conn.execute(f"""WITH normalized AS MATERIALIZED (
            SELECT r.*, norm_id("Doc Number") AS doc_num, {site_expr} AS location_id,
                   {api_expr} AS api10, norm_date("Inspection Date") AS inspection_date
            FROM raw_dad_inspection_data r
        ), parents AS MATERIALIZED (
            SELECT doc_num AS parent_doc_num, COUNT(*) AS matches,
                   MIN(inspection_id) AS parent_id, MIN(location_id) AS parent_location,
                   MIN(inspection_date) AS parent_date
            FROM harm_inspections
            WHERE source_id='inspections_supplied' AND doc_num IS NOT NULL
            GROUP BY doc_num
        ), linked AS MATERIALIZED (
            SELECT normalized.*, COALESCE(parents.matches,0) AS parent_matches,
                   parents.parent_id, parents.parent_location, parents.parent_date
            FROM normalized LEFT JOIN parents ON parents.parent_doc_num=normalized.doc_num
        )
        INSERT OR IGNORE INTO harm_dad_inspection_observations
        SELECT _raw_source_id,_raw_row_number,doc_num,location_id,api10,inspection_date,
               {_text('Inspection Status')},{_text('County')},{_text('County Code')},
               {_text('Municipality')},CASE WHEN {_text('Corrective Action')} IS NOT NULL THEN 1 ELSE 0 END,
               CASE WHEN parent_matches=1 THEN parent_id END,parent_matches,{_flags(flags)}
        FROM linked""")


def _activities(conn):
    for table, spec in ACTIVITY_SPECS.items():
        expressions = {name: "NULL" for name in ACTIVITY_COLUMNS}
        expressions.update({name: f"norm_id({_q(raw)})" for name, raw in spec["ids"].items()})
        expressions.update({name: f"norm_date({_q(raw)})" for name, raw in spec["dates"].items()})
        expressions.update({name: _text(raw) for name, raw in spec["text"].items()})
        flags = []
        if "api" in spec:
            county, seq = spec["api"]
            expressions["api10"] = f"norm_api({_q(county)},{_q(seq)})"
            flags.append(("invalid_api", f"({_text(county)} IS NOT NULL OR {_text(seq)} IS NOT NULL) AND api10 IS NULL"))
        elif "api10" in spec:
            expressions["api10"] = f"norm_api10({_q(spec['api10'])})"
            flags.append(("invalid_api", f"{_text(spec['api10'])} IS NOT NULL AND api10 IS NULL"))
        for name, raw in spec["ids"].items():
            flags.append(("invalid_" + name, f"{_text(raw)} IS NOT NULL AND {name} IS NULL"))
        for name, raw in spec["dates"].items():
            flags.append(("invalid_" + name, f"{_text(raw)} IS NOT NULL AND {name} IS NULL"))
        if "effective_start_date" in spec["dates"]:
            flags.append(("operator_interval_end_precedes_start", "effective_start_date IS NOT NULL AND effective_end_date IS NOT NULL AND effective_end_date<effective_start_date"))
        _register(conn, table, expressions["api10"], expressions["location_id"])
        aliases = ",".join(f"{value} AS {name}" for name, value in expressions.items())
        conn.execute(f"""WITH normalized AS MATERIALIZED (SELECT r.*, {aliases} FROM {_q(table)} r)
            INSERT OR IGNORE INTO harm_dad_activity_observations
            SELECT _raw_source_id,'{table}',_raw_row_number,'{spec['kind']}','{spec['grain']}',
                   {','.join(ACTIVITY_COLUMNS)},{_flags(flags)}
            FROM normalized""")


def _summaries(conn):
    for table, spec in SUMMARY_SPECS.items():
        county = _text(spec["county_name"]) if "county_name" in spec else "NULL"
        code = f"CASE WHEN norm_id({_q(spec['county_code'])}) IS NOT NULL AND CAST(norm_id({_q(spec['county_code'])}) AS INTEGER) BETWEEN 1 AND 999 THEN printf('%03d',CAST(norm_id({_q(spec['county_code'])}) AS INTEGER)) END" if "county_code" in spec else "NULL"
        municipality = _text(spec["municipality"]) if "municipality" in spec else "NULL"
        report_label = _text(spec["label"]) if "label" in spec else "NULL"
        period = "NULL"
        flags = []
        if "year" in spec:
            year = f"norm_number({_q(spec['year'])})"
            month = f"norm_number({_q(spec['month'])})"
            valid = f"{year} BETWEEN 1800 AND 2200 AND {year}=CAST({year} AS INTEGER) AND {month} BETWEEN 1 AND 12 AND {month}=CAST({month} AS INTEGER)"
            period = f"CASE WHEN {valid} THEN printf('%04d-%02d',CAST({year} AS INTEGER),CAST({month} AS INTEGER)) END"
            flags.append(("invalid_or_missing_report_period", "report_period IS NULL"))
        if "county_code" in spec:
            flags.append(("invalid_county_code", f"{_text(spec['county_code'])} IS NOT NULL AND county_code IS NULL"))
        for name, raw in spec["metrics"].items():
            flags.append(("invalid_metric_" + name, f"{_text(raw)} IS NOT NULL AND norm_number({_q(raw)}) IS NULL"))
        metrics = "json_object(" + ",".join(f"'{name}',norm_number({_q(raw)})" for name, raw in spec["metrics"].items()) + ")"
        conn.execute(f"""WITH normalized AS MATERIALIZED (
                SELECT r.*, {county} AS county_name, {code} AS county_code,
                       {municipality} AS municipality_raw, {period} AS report_period,
                       {report_label} AS report_label_raw
                FROM {_q(table)} r
            )
            INSERT OR IGNORE INTO harm_dad_county_summaries
            SELECT _raw_source_id,'{table}',_raw_row_number,'{spec['kind']}','{spec['grain']}',
                   county_name,county_code,municipality_raw,report_period,report_label_raw,NULL,
                   {metrics},'unverified',{_flags(flags)}
            FROM normalized""")


def harmonize_dashboard(conn):
    """Populate DAD observations/summaries and return table/per-source row counts.

    The function retains transaction ownership in the caller and is repeatable
    against immutable raw source versions. It does not modify Well_Status (core),
    source CSV inspection events or per-well production report tables.
    """
    if sqlite3.sqlite_version_info < (3, 35, 0):
        raise RuntimeError("Dashboard harmonization requires SQLite 3.35 or later")
    raw_tables = ["raw_dad_inspection_data"] + list(ACTIVITY_SPECS) + list(SUMMARY_SPECS)
    for table in raw_tables:
        if not _columns(conn, table):
            raise ValueError(f"Missing DAD raw table: {table}")
    conn.execute("SAVEPOINT harmonize_dashboard")
    try:
        _create(conn)
        _inspections(conn)
        _activities(conn)
        _summaries(conn)
        results = {}
        for output, tables in [("harm_dad_inspection_observations", ["raw_dad_inspection_data"]),
                               ("harm_dad_activity_observations", list(ACTIVITY_SPECS)),
                               ("harm_dad_county_summaries", list(SUMMARY_SPECS))]:
            total = conn.execute(f"SELECT COUNT(*) FROM {output}").fetchone()[0]
            expected = sum(conn.execute(f"SELECT COUNT(*) FROM {_q(table)}").fetchone()[0] for table in tables)
            if total != expected:
                raise ValueError(f"DAD row grain changed in {output}: {total} != {expected}")
            results[output] = total
            if output != "harm_dad_inspection_observations":
                actual = dict(conn.execute(f"SELECT raw_table,COUNT(*) FROM {output} GROUP BY raw_table"))
                for table in tables:
                    if actual.get(table, 0) != conn.execute(f"SELECT COUNT(*) FROM {_q(table)}").fetchone()[0]:
                        raise ValueError(f"DAD raw lineage row count differs: {table}")
        conn.execute("RELEASE harmonize_dashboard")
        return results
    except Exception:
        conn.execute("ROLLBACK TO harmonize_dashboard")
        conn.execute("RELEASE harmonize_dashboard")
        raise

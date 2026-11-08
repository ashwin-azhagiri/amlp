"""Harmonize source-row MIT and production observations without aggregating them.

``harmonize_measurements(conn)`` uses the raw tables described below and SQL
normalizers registered by the database builder. It does not commit the caller's
transaction. Every raw row becomes exactly one harmonized row with source/row
lineage; malformed scalar values become NULL and receive explicit quality flags.

Production grain remains source report row, including sidetrack and formation.
No revision winner, unit conversion, site attribution or ML split is selected.
SQLite 3.35+ is required for MATERIALIZED normalization CTEs (the project runtime
currently supplies 3.45). No third-party Python dependencies are used.
"""

import sqlite3


MIT_NUMBERS = {
    "casing_before": "Casing Before",
    "initial_tubing": "Initial Tubing",
    "final_tubing": "FinalTubing",
    "start_casing": "StartCasing",
    "casing_5_minutes": "Casing5Minutes",
    "casing_10_minutes": "Casing10Minutes",
    "final_casing": "FinalCasing",
    "loss_gain": "LossGain",
}

PRODUCTION_NUMBERS = {
    "days_produced": "DaysProduced",
    "oil_produced": "OilProduced",
    "gas_produced": "GasProduced",
    "water_produced": "WaterProduced",
    "gas_pressure_tubing": "GasPressureTubing",
    "gas_pressure_casing": "GasPressureCasing",
    "water_pressure_tubing": "WaterPressureTubing",
    "water_pressure_casing": "WaterPressureCasing",
    "flared_vented": "FlaredVented",
}


def _identifier(name):
    return '"' + name.replace('"', '""') + '"'


def _text(column):
    return f"NULLIF(TRIM(CAST({_identifier(column)} AS TEXT)), '')"


def _flag_expression(flags):
    """Return a deterministic semicolon-delimited list of quality codes."""
    return "RTRIM(" + " || ".join(
        f"CASE WHEN {condition} THEN '{code};' ELSE '' END"
        for code, condition in flags
    ) + ", ';')"


def _require_raw_columns(conn, table, columns):
    actual = {r[1].casefold() for r in conn.execute(f"PRAGMA table_info({_identifier(table)})")}
    missing = sorted(c for c in columns if c.casefold() not in actual)
    if missing:
        raise ValueError(f"{table} missing required columns: {', '.join(missing)}")


def _create_tables(conn):
    numeric_mit = ",\n".join(f"{name} REAL" for name in MIT_NUMBERS)
    numeric_production = ",\n".join(f"{name} REAL" for name in PRODUCTION_NUMBERS)
    statements = [
        f"""CREATE TABLE IF NOT EXISTS harm_mit_tests (
            source_id TEXT NOT NULL,
            raw_row_number INTEGER NOT NULL,
            api10 TEXT,
            document_number TEXT,
            test_date TEXT,
            received_date TEXT,
            submitted_date TEXT,
            approval_status_date TEXT,
            well_status_during_test_raw TEXT,
            form_approval_status_raw TEXT,
            test_type_raw TEXT,
            {numeric_mit},
            pressure_unit TEXT,
            loss_gain_unit TEXT,
            quality_flags TEXT NOT NULL,
            PRIMARY KEY (source_id, raw_row_number),
            FOREIGN KEY (source_id) REFERENCES meta_sources(source_id),
            FOREIGN KEY (source_id, raw_row_number)
                REFERENCES raw_mit(_raw_source_id, _raw_row_number),
            FOREIGN KEY (api10) REFERENCES harm_wells(api10)
        )""",
        f"""CREATE TABLE IF NOT EXISTS harm_production_reports (
            source_id TEXT NOT NULL,
            raw_row_number INTEGER NOT NULL,
            api10 TEXT,
            document_number TEXT,
            facility_id TEXT,
            api_sidetrack_raw TEXT,
            formation_code_raw TEXT,
            report_year INTEGER,
            report_month INTEGER,
            report_period TEXT,
            accepted_at TEXT,
            revision_flag_raw TEXT,
            well_status_raw TEXT,
            {numeric_production},
            production_units_status TEXT NOT NULL,
            pressure_unit TEXT,
            version_resolution TEXT NOT NULL,
            quality_flags TEXT NOT NULL,
            PRIMARY KEY (source_id, raw_row_number),
            FOREIGN KEY (source_id) REFERENCES meta_sources(source_id),
            FOREIGN KEY (source_id, raw_row_number)
                REFERENCES raw_production_reports(_raw_source_id, _raw_row_number),
            FOREIGN KEY (api10) REFERENCES harm_wells(api10),
            CHECK (report_year IS NULL OR report_year BETWEEN 1800 AND 2200),
            CHECK (report_month IS NULL OR report_month BETWEEN 1 AND 12)
        )""",
        "CREATE INDEX IF NOT EXISTS idx_harm_mit_api_date ON harm_mit_tests(api10, test_date)",
        "CREATE INDEX IF NOT EXISTS idx_harm_mit_document ON harm_mit_tests(document_number)",
        "CREATE INDEX IF NOT EXISTS idx_harm_production_api_period ON harm_production_reports(api10, report_period)",
        "CREATE INDEX IF NOT EXISTS idx_harm_production_accepted ON harm_production_reports(accepted_at)",
        """CREATE INDEX IF NOT EXISTS idx_harm_production_grain
            ON harm_production_reports(source_id, api10, report_period,
                                       api_sidetrack_raw, formation_code_raw)""",
        """CREATE VIEW IF NOT EXISTS harm_production_duplicate_keys AS
            SELECT source_id, api10, report_period, api_sidetrack_raw,
                   formation_code_raw, COUNT(*) AS source_record_count,
                   COUNT(DISTINCT document_number) AS distinct_document_count,
                   MIN(accepted_at) AS earliest_accepted_at,
                   MAX(accepted_at) AS latest_accepted_at
            FROM harm_production_reports
            WHERE api10 IS NOT NULL AND report_period IS NOT NULL
            GROUP BY source_id, api10, report_period, api_sidetrack_raw,
                     formation_code_raw
            HAVING COUNT(*) > 1""",
        """CREATE VIEW IF NOT EXISTS harm_production_overlapping_sources AS
            SELECT api10, report_period, api_sidetrack_raw, formation_code_raw,
                   COUNT(DISTINCT source_id) AS source_count,
                   COUNT(*) AS source_record_count
            FROM harm_production_reports
            WHERE api10 IS NOT NULL AND report_period IS NOT NULL
            GROUP BY api10, report_period, api_sidetrack_raw, formation_code_raw
            HAVING COUNT(DISTINCT source_id) > 1""",
    ]
    for statement in statements:
        conn.execute(statement)


def _insert_wells(conn, table):
    conn.execute(f"""INSERT OR IGNORE INTO harm_wells(api10)
        SELECT DISTINCT norm_api(ApiCountyCode, ApiSequenceNumber)
        FROM {_identifier(table)}
        WHERE norm_api(ApiCountyCode, ApiSequenceNumber) IS NOT NULL""")


def _harmonize_mit(conn):
    aliases = {
        "api10": "norm_api(ApiCountyCode, ApiSequenceNumber)",
        "document_number": _text("DocumentNumber"),
        "test_date": "norm_date(TestDate)",
        "received_date": "norm_date(ReceiveDate)",
        "submitted_date": "norm_date(SubmitDate)",
        "approval_status_date": "norm_date(StatusDate)",
        "well_status_during_test_raw": _text("WellTestStatus"),
        "form_approval_status_raw": _text("FormStatus"),
        "test_type_raw": _text("TestType"),
        **{name: f"norm_number({_identifier(raw)})" for name, raw in MIT_NUMBERS.items()},
    }
    flags = [("invalid_or_missing_api", "api10 IS NULL")]
    for column, raw in {"test_date": "TestDate", "received_date": "ReceiveDate",
                        "submitted_date": "SubmitDate", "approval_status_date": "StatusDate"}.items():
        flags.append((f"invalid_{column}", f"{_text(raw)} IS NOT NULL AND {column} IS NULL"))
    flags.append(("missing_test_date", f"{_text('TestDate')} IS NULL"))
    for column, raw in MIT_NUMBERS.items():
        flags.append((f"invalid_{column}", f"{_text(raw)} IS NOT NULL AND {column} IS NULL"))
    output = list(aliases)
    columns = ["source_id", "raw_row_number"] + output + ["pressure_unit", "loss_gain_unit", "quality_flags"]
    normalized = ",\n".join(f"{expression} AS {name}" for name, expression in aliases.items())
    conn.execute(f"""WITH normalized AS MATERIALIZED (
            SELECT r.*, {normalized} FROM raw_mit AS r
        )
        INSERT OR IGNORE INTO harm_mit_tests({', '.join(columns)})
        SELECT _raw_source_id, _raw_row_number, {', '.join(output)},
               NULL, NULL, {_flag_expression(flags)}
        FROM normalized""")


def _harmonize_production(conn):
    aliases = {
        "api10": "norm_api(ApiCountyCode, ApiSequenceNumber)",
        "document_number": _text("DocNum"),
        "facility_id": "norm_id(FacilityId)",
        "api_sidetrack_raw": _text("ApiSidetrack"),
        "formation_code_raw": _text("FormationCode"),
        "year_number": "norm_number(ReportYear)",
        "month_number": "norm_number(ReportMonth)",
        "accepted_at": "norm_datetime(AcceptedDate)",
        "revision_flag_raw": _text("Revised"),
        "well_status_raw": _text("WellStatus"),
        **{name: f"norm_number({_identifier(raw)})" for name, raw in PRODUCTION_NUMBERS.items()},
    }
    # Reject malformed/partial periods rather than using SQLite's permissive CAST alone.
    valid_year = "year_number BETWEEN 1800 AND 2200 AND year_number = CAST(year_number AS INTEGER)"
    valid_month = "month_number BETWEEN 1 AND 12 AND month_number = CAST(month_number AS INTEGER)"
    normalized = ",\n".join(f"{expression} AS {name}" for name, expression in aliases.items())
    flags = [
        ("invalid_or_missing_api", "api10 IS NULL"),
        ("invalid_or_missing_report_year", "report_year IS NULL"),
        ("invalid_or_missing_report_month", "report_month IS NULL"),
        ("invalid_accepted_at", f"{_text('AcceptedDate')} IS NOT NULL AND accepted_at IS NULL"),
        ("missing_accepted_at", f"{_text('AcceptedDate')} IS NULL"),
        ("invalid_facility_id", f"{_text('FacilityId')} IS NOT NULL AND facility_id IS NULL"),
        ("acceptance_precedes_report_month", "accepted_at IS NOT NULL AND report_period IS NOT NULL AND accepted_at < report_period || '-01'"),
    ]
    for column, raw in PRODUCTION_NUMBERS.items():
        flags.append((f"invalid_{column}", f"{_text(raw)} IS NOT NULL AND {column} IS NULL"))
    output = ["api10", "document_number", "facility_id", "api_sidetrack_raw", "formation_code_raw",
              "report_year", "report_month", "report_period", "accepted_at", "revision_flag_raw",
              "well_status_raw"] + list(PRODUCTION_NUMBERS)
    columns = ["source_id", "raw_row_number"] + output + ["production_units_status", "pressure_unit", "version_resolution", "quality_flags"]
    conn.execute(f"""WITH normalized AS MATERIALIZED (
            SELECT r.*, {normalized} FROM raw_production_reports AS r
        ), periods AS MATERIALIZED (
            SELECT normalized.*,
                   CASE WHEN {valid_year} THEN CAST(year_number AS INTEGER) END AS report_year,
                   CASE WHEN {valid_month} THEN CAST(month_number AS INTEGER) END AS report_month,
                   CASE WHEN {valid_year} AND {valid_month}
                        THEN printf('%04d-%02d', CAST(year_number AS INTEGER), CAST(month_number AS INTEGER)) END AS report_period
            FROM normalized
        )
        INSERT OR IGNORE INTO harm_production_reports({', '.join(columns)})
        SELECT _raw_source_id, _raw_row_number, {', '.join(output)},
               'unverified', NULL, 'unresolved', {_flag_expression(flags)}
        FROM periods""")


def harmonize_measurements(conn):
    """Populate typed row-preserving tables; return observation/diagnostic counts.

    The caller supplies ``meta_sources``, ``harm_wells`` and raw tables with a
    UNIQUE/PRIMARY KEY on ``(_raw_source_id, _raw_row_number)``. It registers
    ``norm_api``, ``norm_date``, ``norm_datetime``, ``norm_number`` and ``norm_id``.
    Existing observations are left untouched on repeat calls because raw source
    versions are immutable. The caller retains transaction ownership.
    """
    if sqlite3.sqlite_version_info < (3, 35, 0):
        raise RuntimeError("Measurement harmonization requires SQLite 3.35 or later")
    common = ["_raw_source_id", "_raw_row_number", "ApiCountyCode", "ApiSequenceNumber"]
    _require_raw_columns(conn, "raw_mit", common + ["DocumentNumber", "TestDate", "ReceiveDate", "SubmitDate", "StatusDate", "WellTestStatus", "FormStatus", "TestType"] + list(MIT_NUMBERS.values()))
    _require_raw_columns(conn, "raw_production_reports", common + ["DocNum", "FacilityId", "ApiSidetrack", "FormationCode", "ReportYear", "ReportMonth", "AcceptedDate", "Revised", "WellStatus"] + list(PRODUCTION_NUMBERS.values()))
    conn.execute("SAVEPOINT harmonize_measurements")
    try:
        _create_tables(conn)
        _insert_wells(conn, "raw_mit")
        _insert_wells(conn, "raw_production_reports")
        _harmonize_mit(conn)
        _harmonize_production(conn)
        results = {}
        for output, raw in [("harm_mit_tests", "raw_mit"), ("harm_production_reports", "raw_production_reports")]:
            count = conn.execute(f"SELECT COUNT(*) FROM {output}").fetchone()[0]
            expected = conn.execute(f"SELECT COUNT(*) FROM {raw}").fetchone()[0]
            if count != expected:
                raise ValueError(f"{output} changed source-row grain: {count} != {expected}")
            results[output] = count
        for view in ["harm_production_duplicate_keys", "harm_production_overlapping_sources"]:
            results[view] = conn.execute(f"SELECT COUNT(*) FROM {view}").fetchone()[0]
    except Exception:
        conn.execute("ROLLBACK TO harmonize_measurements")
        conn.execute("RELEASE harmonize_measurements")
        raise
    conn.execute("RELEASE harmonize_measurements")
    return results

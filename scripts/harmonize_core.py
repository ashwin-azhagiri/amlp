"""Harmonized site/well identities, snapshot labels and inspection relationships.

``harmonize_core(conn)`` expects registered norm_* SQL functions and a complete
raw layer. It creates derived tables inside a SAVEPOINT without committing its
caller. Raw rows remain untouched. Source-row observations are never filtered
by a modeling cutoff or collapsed across snapshots. quality_flags are
semicolon-delimited codes, matching harmonize_measurements.py.
"""


def quote(name):
    return '"' + name.replace('"', '""') + '"'


def text(expr):
    return f"NULLIF(TRIM({expr}), '')"


def flags(items):
    return "RTRIM(" + " || ".join(
        f"CASE WHEN {condition} THEN '{code};' ELSE '' END" for code, condition in items
    ) + ", ';')"


def rank(expr):
    return f"CASE LOWER(TRIM({expr})) WHEN 'low' THEN 'Low' WHEN 'med' THEN 'Medium' WHEN 'medium' THEN 'Medium' WHEN 'high' THEN 'High' END"


def status(expr):
    return f"""CASE LOWER(REPLACE(TRIM({expr}), ' ', '_'))
      WHEN 'in_progress' THEN 'In_Progress' WHEN 'planned' THEN 'Planned'
      WHEN 'completed' THEN 'Completed' WHEN 'federal' THEN 'Federal'
      WHEN 'plugged' THEN 'Plugged' WHEN 'unplugged' THEN 'Unplugged'
      ELSE {text(expr)} END"""


def columns(conn, table):
    return {row[1] for row in conn.execute(f"PRAGMA table_info({quote(table)})")}


def require(conn, table, names):
    actual = {c.casefold() for c in columns(conn, table)}
    missing = [name for name in names if name.casefold() not in actual]
    if missing:
        raise ValueError(f"{table} missing required columns: {', '.join(missing)}")


SCHEMA = [
    "CREATE TABLE harm_sites(location_id TEXT PRIMARY KEY NOT NULL)",
    "CREATE TABLE harm_wells(api10 TEXT PRIMARY KEY NOT NULL)",
    """CREATE TABLE harm_owp_assets(
      source_id TEXT NOT NULL REFERENCES meta_sources, raw_table TEXT NOT NULL,
      raw_row_number INTEGER NOT NULL, snapshot_id TEXT REFERENCES meta_snapshots,
      asset_type TEXT, asset_identifier TEXT, location_id TEXT REFERENCES harm_sites,
      api10 TEXT REFERENCES harm_wells, status_raw TEXT, priority_score REAL,
      priority_rank TEXT, quality_flags TEXT NOT NULL,
      PRIMARY KEY(source_id,raw_table,raw_row_number))""",
    """CREATE TABLE harm_site_snapshots(
      snapshot_id TEXT NOT NULL REFERENCES meta_snapshots,
      location_id TEXT NOT NULL REFERENCES harm_sites, statuses_json TEXT NOT NULL,
      total_wells INTEGER,remaining_wells INTEGER,basin TEXT,county TEXT,
      source_id TEXT NOT NULL REFERENCES meta_sources,raw_table TEXT NOT NULL,
      raw_row_numbers_json TEXT NOT NULL,quality_flags TEXT NOT NULL,
      PRIMARY KEY(snapshot_id,location_id))""",
    """CREATE TABLE harm_site_labels(
      snapshot_id TEXT NOT NULL REFERENCES meta_snapshots,
      location_id TEXT NOT NULL REFERENCES harm_sites,priority_score REAL,priority_rank TEXT,
      source_id TEXT NOT NULL REFERENCES meta_sources,raw_table TEXT NOT NULL,
      raw_row_numbers_json TEXT NOT NULL,quality_flags TEXT NOT NULL,
      PRIMARY KEY(snapshot_id,location_id))""",
    """CREATE TABLE harm_well_observations(
      observation_id INTEGER PRIMARY KEY,source_id TEXT NOT NULL REFERENCES meta_sources,
      raw_table TEXT NOT NULL,raw_row_number INTEGER NOT NULL,
      snapshot_id TEXT REFERENCES meta_snapshots,api10 TEXT REFERENCES harm_wells,
      facility_id TEXT,location_id TEXT REFERENCES harm_sites,spud_date TEXT,
      measured_depth REAL,vertical_depth REAL,ground_elevation REAL,
      well_class TEXT,well_status TEXT,status_date TEXT,county_code TEXT,county TEXT,
      well_name TEXT,quality_flags TEXT NOT NULL,
      UNIQUE(source_id,raw_table,raw_row_number))""",
    """CREATE TABLE harm_usgs_inventory(
      source_id TEXT NOT NULL REFERENCES meta_sources,raw_row_number INTEGER NOT NULL,
      state TEXT,primary_identifier_raw TEXT,secondary_identifier_raw TEXT,
      api10 TEXT REFERENCES harm_wells,location_id TEXT REFERENCES harm_sites,
      latitude REAL,longitude REAL,quality_flags TEXT NOT NULL,
      PRIMARY KEY(source_id,raw_row_number))""",
    """CREATE TABLE harm_inspections(
      inspection_id TEXT PRIMARY KEY NOT NULL,source_id TEXT NOT NULL REFERENCES meta_sources,
      doc_num TEXT,location_id TEXT REFERENCES harm_sites,inspection_date TEXT,
      operator_number TEXT,county TEXT,status_raw TEXT,raw_table TEXT NOT NULL,
      raw_row_numbers_json TEXT NOT NULL,quality_flags TEXT NOT NULL,
      UNIQUE(source_id,doc_num))""",
    """CREATE TABLE harm_inspection_wells(
      source_id TEXT NOT NULL REFERENCES meta_sources,raw_row_number INTEGER NOT NULL,
      inspection_id TEXT REFERENCES harm_inspections,doc_num TEXT,
      api10 TEXT REFERENCES harm_wells,inspection_date TEXT,facility_reference_raw TEXT,
      facility_status_raw TEXT,well_type_raw TEXT,inspection_status_raw TEXT,
      raw_table TEXT NOT NULL,quality_flags TEXT NOT NULL,
      PRIMARY KEY(source_id,raw_row_number))""",
    """CREATE TABLE harm_site_well_links(
      link_id INTEGER PRIMARY KEY,location_id TEXT NOT NULL REFERENCES harm_sites,
      api10 TEXT NOT NULL REFERENCES harm_wells,evidence_kind TEXT NOT NULL,
      source_id TEXT NOT NULL REFERENCES meta_sources,raw_table TEXT NOT NULL,
      raw_row_number INTEGER NOT NULL,event_date TEXT,snapshot_id TEXT REFERENCES meta_snapshots,
      inspection_id TEXT REFERENCES harm_inspections,quality_flags TEXT NOT NULL,
      UNIQUE(evidence_kind,source_id,raw_table,raw_row_number))""",
    """CREATE TABLE harm_inspection_children(
      source_id TEXT NOT NULL REFERENCES meta_sources,raw_table TEXT NOT NULL,
      raw_row_number INTEGER NOT NULL,record_kind TEXT NOT NULL,
      inspection_id TEXT REFERENCES harm_inspections,doc_num TEXT,
      location_id TEXT REFERENCES harm_sites,event_date TEXT,due_date TEXT,
      status_raw TEXT,bmp_status_raw TEXT,corrective_action_raw TEXT,
      description_raw TEXT,comments_raw TEXT,amount_raw TEXT,amount_kind TEXT,
      api10 TEXT REFERENCES harm_wells,event_date_basis TEXT NOT NULL,
      component_actions_json TEXT,component_due_dates_json TEXT,
      quality_flags TEXT NOT NULL,PRIMARY KEY(source_id,raw_table,raw_row_number))""",
]


def _registries(conn):
    site_queries = [
        "SELECT norm_id(SiteID) v FROM raw_ecmc_owp WHERE TRIM(TypeID)='Location ID' AND COALESCE(json_extract(_raw_metadata_json,'$.deleted'),0)=0",
        "SELECT norm_id(LocationID) v FROM raw_ecmc_owp_2019 WHERE COALESCE(json_extract(_raw_metadata_json,'$.deleted'),0)=0",
        "SELECT norm_id(Loc_ID) v FROM raw_ecmc_wells WHERE COALESCE(json_extract(_raw_metadata_json,'$.deleted'),0)=0",
        "SELECT norm_id(location_id) v FROM raw_annual_priority_tables",
        "SELECT norm_id(LocationId) v FROM raw_inspection_basicinfo",
        "SELECT norm_id(LocationId) v FROM raw_inspection_correctiveactions",
        "SELECT norm_id(SUBSTR(secondary_identifier,9)) v FROM raw_usgs_wells WHERE LOWER(TRIM(state))='colorado' AND secondary_identifier LIKE 'OWPSite:%'",
    ]
    well_queries = [
        "SELECT norm_api(API_County,API_Seq) v FROM raw_ecmc_wells WHERE COALESCE(json_extract(_raw_metadata_json,'$.deleted'),0)=0",
        "SELECT norm_api10(APInumber) v FROM raw_ecmc_owp WHERE COALESCE(json_extract(_raw_metadata_json,'$.deleted'),0)=0",
        'SELECT norm_api("API County Code","API Sequence Number") v FROM raw_dad_well_status',
        "SELECT norm_api(ApiCountyCode,ApiSeqNum) v FROM raw_inspection_wellinfo",
        "SELECT norm_api10(primary_identifier) v FROM raw_usgs_wells WHERE LOWER(TRIM(state))='colorado'",
    ]
    for query in site_queries:
        conn.execute(f"INSERT OR IGNORE INTO harm_sites SELECT DISTINCT v FROM ({query}) WHERE v IS NOT NULL")
    for query in well_queries:
        conn.execute(f"INSERT OR IGNORE INTO harm_wells SELECT DISTINCT v FROM ({query}) WHERE v IS NOT NULL")
    if columns(conn, "raw_inspection_wellnamestatuses"):
        require(conn, "raw_inspection_wellnamestatuses", ["CntyCode", "SeqCode"])
        conn.execute("""INSERT OR IGNORE INTO harm_wells SELECT DISTINCT norm_api(CntyCode,SeqCode)
          FROM raw_inspection_wellnamestatuses WHERE norm_api(CntyCode,SeqCode) IS NOT NULL""")


def _site_sources(conn):
    definitions = [
        ("raw_ecmc_owp", "SiteID", "OWPStatus", "CountWells", "CountUnplu", "BasinName", "NULL", "PrioritySc", "PriorityRk", "TRIM(TypeID)='Location ID'", True),
        ("raw_ecmc_owp_2019", "LocationID", "SiteStatus", "NULL", "ToBePluggd", "Basin", "County", "NULL", "PrtyRank", "1", False),
        ("raw_annual_priority_tables", "location_id", "site_status_at_snapshot", "NULL", "remaining_wells_to_plug", "basin", "county", "NULL", "official_rank", "1", False),
    ]
    for table, sid, stat, total, remain, basin, county, score, category, predicate, score_published in definitions:
        deleted = " AND COALESCE(json_extract(r._raw_metadata_json,'$.deleted'),0)=0" if "owp" in table else ""
        base = f"""WITH b AS MATERIALIZED (
          SELECT r._raw_source_id source_id,m.snapshot_id,r._raw_row_number rn,
            norm_id({sid}) location_id,{status(stat)} site_status,
            norm_number({total}) total_wells,norm_number({remain}) remaining_wells,
            {text(total)} total_raw,{text(remain)} remaining_raw,
            {text(basin)} basin,{text(county)} county,
            norm_number({score}) score,{rank(category)} priority_rank,
            {text(score)} score_raw,{text(category)} rank_raw
          FROM {quote(table)} r JOIN meta_sources m ON m.source_id=r._raw_source_id
          WHERE {predicate}{deleted}),
        g AS (
          SELECT source_id,snapshot_id,location_id,
            json_group_array(rn) rows_json,
            json_group_array(DISTINCT site_status) FILTER(WHERE site_status IS NOT NULL) statuses,
            COUNT(DISTINCT total_wells) n_total,MIN(total_wells) total_wells,
            COUNT(DISTINCT remaining_wells) n_remaining,MIN(remaining_wells) remaining_wells,
            COUNT(DISTINCT basin) n_basin,MIN(basin) basin,
            COUNT(DISTINCT county) n_county,MIN(county) county,
            COUNT(DISTINCT score) n_score,MIN(score) score,
            COUNT(DISTINCT priority_rank) n_rank,MIN(priority_rank) priority_rank,
            SUM(score_raw IS NOT NULL AND (score IS NULL OR score<0 OR score>100)) bad_score,
            SUM(rank_raw IS NOT NULL AND priority_rank IS NULL) bad_rank,
            SUM(total_raw IS NOT NULL AND (total_wells IS NULL OR total_wells<0 OR total_wells!=CAST(total_wells AS INTEGER))) bad_total,
            SUM(remaining_raw IS NOT NULL AND (remaining_wells IS NULL OR remaining_wells<0 OR remaining_wells!=CAST(remaining_wells AS INTEGER))) bad_remaining
          FROM b WHERE location_id IS NOT NULL GROUP BY source_id,snapshot_id,location_id)
        """
        snapshot_flags = flags([
            ("conflicting_total_wells", "n_total>1"), ("invalid_total_wells", "bad_total>0"),
            ("conflicting_remaining_wells", "n_remaining>1"), ("invalid_remaining_wells", "bad_remaining>0"),
            ("conflicting_basin", "n_basin>1"), ("conflicting_county", "n_county>1"),
        ])
        conn.execute(base + f"""INSERT INTO harm_site_snapshots
          SELECT snapshot_id,location_id,statuses,
          CASE WHEN n_total=1 AND NOT COALESCE(bad_total,0) THEN total_wells END,
          CASE WHEN n_remaining=1 AND NOT COALESCE(bad_remaining,0) THEN remaining_wells END,
          CASE WHEN n_basin=1 THEN basin END,CASE WHEN n_county=1 THEN county END,
          source_id,'{table}',rows_json,{snapshot_flags} FROM g""")
        label_flags = flags([
            ("conflicting_priority_score", "n_score>1"), ("invalid_priority_score", "bad_score>0"),
            ("conflicting_priority_rank", "n_rank>1"), ("invalid_priority_rank", "bad_rank>0"),
            ("missing_priority_rank", "n_rank=0"),
            ("missing_priority_score" if score_published else "score_not_published", "n_score=0"),
            ("score_category_disagreement", "n_score=1 AND n_rank=1 AND priority_rank != CASE WHEN score<45 THEN 'Low' WHEN score<65 THEN 'Medium' ELSE 'High' END"),
        ])
        conn.execute(base + f"""INSERT INTO harm_site_labels
          SELECT snapshot_id,location_id,
          CASE WHEN n_score=1 AND NOT COALESCE(bad_score,0) THEN score END,
          CASE WHEN n_rank=1 AND NOT COALESCE(bad_rank,0) THEN priority_rank END,
          source_id,'{table}',rows_json,{label_flags} FROM g""")


def _assets_and_wells(conn):
    for table, typ, sid, api, stat, score, category in [
        ("raw_ecmc_owp", "TRIM(TypeID)", "SiteID", "norm_api10(APInumber)", "OWPStatus", "norm_number(PrioritySc)", rank("PriorityRk")),
        ("raw_ecmc_owp_2019", "'Location ID'", "LocationID", "NULL", "SiteStatus", "NULL", rank("PrtyRank")),
    ]:
        quality = flags([("invalid_location_id", f"{typ}='Location ID' AND norm_id({sid}) IS NULL")])
        conn.execute(f"""INSERT INTO harm_owp_assets
          SELECT r._raw_source_id,'{table}',r._raw_row_number,m.snapshot_id,{typ},TRIM({sid}),
          CASE WHEN {typ}='Location ID' THEN norm_id({sid}) END,{api},{text(stat)},
          {score},{category},{quality}
          FROM {table} r JOIN meta_sources m ON m.source_id=r._raw_source_id
          WHERE COALESCE(json_extract(r._raw_metadata_json,'$.deleted'),0)=0""")
    quality = flags([("invalid_api", "norm_api(API_County,API_Seq) IS NULL"),
                     ("invalid_location_id", "NULLIF(TRIM(Loc_ID),'') IS NOT NULL AND norm_id(Loc_ID) IS NULL"),
                     ("invalid_facility_id", "NULLIF(TRIM(Facil_Id),'') IS NOT NULL AND norm_id(Facil_Id) IS NULL"),
                     ("invalid_spud_date", "NULLIF(TRIM(Spud_Date),'') IS NOT NULL AND norm_date(Spud_Date) IS NULL"),
                     ("invalid_status_date", "NULLIF(TRIM(Stat_Date),'') IS NOT NULL AND norm_date(Stat_Date) IS NULL"),
                     ("invalid_measured_depth", "NULLIF(TRIM(Max_MD),'') IS NOT NULL AND norm_number(Max_MD) IS NULL"),
                     ("invalid_vertical_depth", "NULLIF(TRIM(Max_TVD),'') IS NOT NULL AND norm_number(Max_TVD) IS NULL"),
                     ("invalid_ground_elevation", "NULLIF(TRIM(Ground_Ele),'') IS NOT NULL AND norm_number(Ground_Ele) IS NULL"),
                     ("nonpositive_measured_depth", "norm_number(Max_MD)<=0")])
    conn.execute(f"""INSERT INTO harm_well_observations
      (source_id,raw_table,raw_row_number,snapshot_id,api10,facility_id,location_id,
       spud_date,measured_depth,vertical_depth,ground_elevation,well_class,well_status,
       status_date,county_code,county,well_name,quality_flags)
      SELECT r._raw_source_id,'raw_ecmc_wells',r._raw_row_number,m.snapshot_id,
        norm_api(API_County,API_Seq),norm_id(Facil_Id),norm_id(Loc_ID),norm_date(Spud_Date),
        norm_number(Max_MD),norm_number(Max_TVD),norm_number(Ground_Ele),
        {text('Well_Class')},{text('Facil_Stat')},norm_date(Stat_Date),{text('API_County')},NULL,
        {text('Well_Name')},{quality}
      FROM raw_ecmc_wells r JOIN meta_sources m ON m.source_id=r._raw_source_id
      WHERE COALESCE(json_extract(r._raw_metadata_json,'$.deleted'),0)=0""")
    quality = flags([("invalid_api", 'norm_api("API County Code","API Sequence Number") IS NULL'),
                     ("invalid_facility_id", 'NULLIF(TRIM("Facility ID"),\'\') IS NOT NULL AND norm_id("Facility ID") IS NULL'),
                     ("invalid_status_date", "NULLIF(TRIM(Status_Date),'') IS NOT NULL AND norm_date(Status_Date) IS NULL"),
                     ("location_not_supplied", "1")])
    conn.execute(f"""INSERT INTO harm_well_observations
      (source_id,raw_table,raw_row_number,snapshot_id,api10,facility_id,location_id,
       spud_date,measured_depth,vertical_depth,ground_elevation,well_class,well_status,
       status_date,county_code,county,well_name,quality_flags)
      SELECT r._raw_source_id,'raw_dad_well_status',r._raw_row_number,m.snapshot_id,
       norm_api("API County Code","API Sequence Number"),norm_id("Facility ID"),NULL,
       NULL,NULL,NULL,NULL,{text('well_class')},{text('Status')},norm_date(Status_Date),
       {text('"API County Code"')},{text('County')},{text('"Well Name"')},{quality}
      FROM raw_dad_well_status r JOIN meta_sources m ON m.source_id=r._raw_source_id""")
    conn.execute("""INSERT INTO harm_site_well_links
      (location_id,api10,evidence_kind,source_id,raw_table,raw_row_number,event_date,
       snapshot_id,inspection_id,quality_flags)
      SELECT location_id,api10,'current_gis_location',source_id,raw_table,raw_row_number,
       NULL,snapshot_id,NULL,quality_flags FROM harm_well_observations
      WHERE raw_table='raw_ecmc_wells' AND location_id IS NOT NULL AND api10 IS NOT NULL""")
    conn.execute("""INSERT INTO harm_usgs_inventory
      SELECT _raw_source_id,_raw_row_number,TRIM(state),primary_identifier,secondary_identifier,
       CASE WHEN LOWER(TRIM(state))='colorado' THEN norm_api10(primary_identifier) END,
       CASE WHEN LOWER(TRIM(state))='colorado' AND secondary_identifier LIKE 'OWPSite:%'
            THEN norm_id(SUBSTR(secondary_identifier,9)) END,
       norm_number(latitude),norm_number(longitude),
       CASE WHEN LOWER(TRIM(state))!='colorado' THEN 'outside_colorado_registry_scope'
            WHEN norm_api10(primary_identifier) IS NULL THEN 'invalid_colorado_api' ELSE '' END
      FROM raw_usgs_wells""")


def _inspections(conn):
    quality = flags([
        ("invalid_document_number", "doc_num IS NULL"),
        ("conflicting_location_id", "n_locations>1"),
        ("missing_or_invalid_location_id", "missing_locations>0"),
        ("conflicting_inspection_date", "n_dates>1"),
        ("missing_or_invalid_inspection_date", "missing_dates>0"),
        ("conflicting_operator_number", "n_operators>1"),
        ("conflicting_county", "n_counties>1"),
        ("conflicting_status", "n_status>1"),
    ])
    conn.execute(f"""WITH b AS MATERIALIZED (
      SELECT _raw_source_id source_id,_raw_row_number rn,norm_id(DocNum) doc_num,
       _raw_source_id || ':' || COALESCE(norm_id(DocNum),'raw#' || _raw_row_number) inspection_id,
       norm_id(LocationId) location_id,norm_date(InspectionDate) inspection_date,
       norm_id(OpNum) operator_number,{text('County')} county,{text('Status')} status_raw
      FROM raw_inspection_basicinfo),
      g AS (SELECT source_id,inspection_id,MIN(doc_num) doc_num,json_group_array(rn) rows_json,
        COUNT(DISTINCT location_id) n_locations,MIN(location_id) location_id,
        SUM(location_id IS NULL) missing_locations,
        COUNT(DISTINCT inspection_date) n_dates,MIN(inspection_date) inspection_date,
        SUM(inspection_date IS NULL) missing_dates,
        COUNT(DISTINCT operator_number) n_operators,MIN(operator_number) operator_number,
        COUNT(DISTINCT county) n_counties,MIN(county) county,
        COUNT(DISTINCT status_raw) n_status,MIN(status_raw) status_raw
       FROM b GROUP BY source_id,inspection_id)
      INSERT INTO harm_inspections
      SELECT inspection_id,source_id,doc_num,
       CASE WHEN n_locations=1 AND missing_locations=0 THEN location_id END,
       CASE WHEN n_dates=1 AND missing_dates=0 THEN inspection_date END,
       CASE WHEN n_operators=1 THEN operator_number END,
       CASE WHEN n_counties=1 THEN county END,CASE WHEN n_status=1 THEN status_raw END,
       'raw_inspection_basicinfo',rows_json,{quality} FROM g""")
    quality = flags([
        ("invalid_document_number", "norm_id(w.DocNum) IS NULL"),
        ("parent_inspection_missing", "p.inspection_id IS NULL"),
        ("parent_location_unresolved", "p.inspection_id IS NOT NULL AND p.location_id IS NULL"),
        ("parent_date_unresolved", "p.inspection_id IS NOT NULL AND p.inspection_date IS NULL"),
        ("invalid_api", "norm_api(w.ApiCountyCode,w.ApiSeqNum) IS NULL"),
        ("missing_or_invalid_event_date", "norm_date(w.InspDate) IS NULL"),
        ("parent_date_disagreement", "norm_date(w.InspDate) IS NOT NULL AND p.inspection_date IS NOT NULL AND norm_date(w.InspDate)!=p.inspection_date"),
    ])
    conn.execute(f"""INSERT INTO harm_inspection_wells
      SELECT w._raw_source_id,w._raw_row_number,p.inspection_id,norm_id(w.DocNum),
        norm_api(w.ApiCountyCode,w.ApiSeqNum),norm_date(w.InspDate),w.Facility,
        w.FacilityStatus,w.Type,w.InspStatus,'raw_inspection_wellinfo',{quality}
      FROM raw_inspection_wellinfo w LEFT JOIN harm_inspections p
       ON p.source_id=w._raw_source_id AND p.doc_num=norm_id(w.DocNum)""")
    conn.execute("""INSERT INTO harm_site_well_links
      (location_id,api10,evidence_kind,source_id,raw_table,raw_row_number,event_date,
       snapshot_id,inspection_id,quality_flags)
      SELECT p.location_id,w.api10,'dated_inspection',w.source_id,w.raw_table,
       w.raw_row_number,w.inspection_date,m.snapshot_id,w.inspection_id,
       RTRIM(w.quality_flags || CASE WHEN p.quality_flags!='' THEN ';' || p.quality_flags ELSE '' END,';')
      FROM harm_inspection_wells w JOIN harm_inspections p ON p.inspection_id=w.inspection_id
      JOIN meta_sources m ON m.source_id=w.source_id
      WHERE p.location_id IS NOT NULL AND w.api10 IS NOT NULL""")
    child_tables = [row[0] for row in conn.execute("""SELECT name FROM sqlite_master
       WHERE type='table' AND name LIKE 'raw_inspection_%'
       AND name NOT IN ('raw_inspection_basicinfo','raw_inspection_wellinfo') ORDER BY name""")]
    for table in child_tables:
        available = columns(conn, table)
        def field(*names):
            return next(("r." + quote(name) for name in names if name in available), "NULL")
        if not (available & {"DocNum", "InspDoc"}):
            raise ValueError(f"{table} has no supported document-number field")
        doc = field("DocNum", "InspDoc")
        event = field("InspDate", "InspectionDate")
        event_basis = "'not_supplied'" if event == "NULL" else "'source_field:" + event[3:-1] + "'"
        own_location = field("LocationId")
        location = f"CASE WHEN {text(own_location)} IS NOT NULL THEN norm_id({own_location}) ELSE p.location_id END"
        action_names = [name for name in available if name.endswith("CorrAct")]
        due_names = [name for name in available if name.endswith("CorrDate")]
        action_names.sort()
        due_names.sort()
        action_fields = ["r." + quote(name) for name in action_names]
        due_fields = ["r." + quote(name) for name in due_names]
        action_presence = " + ".join(f"({text(f)} IS NOT NULL)" for f in action_fields) or "0"
        due_presence = " + ".join(f"({text(f)} IS NOT NULL)" for f in due_fields) or "0"
        action_value = "COALESCE(" + ",".join(
            f"CASE WHEN {text(f)} IS NOT NULL THEN {f} END" for f in action_fields
        ) + ",NULL)" if action_fields else "NULL"
        due_value = "COALESCE(" + ",".join(text(f) for f in due_fields) + ",NULL)" if due_fields else "NULL"
        action = f"CASE WHEN ({action_presence})=1 THEN {action_value} END"
        due = f"CASE WHEN ({due_presence})=1 THEN {due_value} END"
        actions_json = "json_object(" + ",".join("'" + name + "',r." + quote(name) for name in action_names) + ")" if len(action_names)>1 else "NULL"
        dues_json = "json_object(" + ",".join("'" + name + "',r." + quote(name) for name in due_names) + ")" if len(due_names)>1 else "NULL"
        child_api = "norm_api(r.CntyCode,r.SeqCode)" if {"CntyCode","SeqCode"} <= available else "NULL"
        amount = field("SpillAmount", "EstimatedSpillVolume")
        amount_kind = "'reported_spill_amount_text'" if "SpillAmount" in available else "'estimated_spill_volume_text'" if "EstimatedSpillVolume" in available else "NULL"
        quality = flags([
            ("invalid_document_number", f"norm_id({doc}) IS NULL"),
            ("parent_inspection_missing", "p.inspection_id IS NULL"),
            ("parent_location_unresolved", "p.inspection_id IS NOT NULL AND p.location_id IS NULL"),
            ("parent_date_unresolved", "p.inspection_id IS NOT NULL AND p.inspection_date IS NULL"),
            ("event_date_not_supplied" if event == "NULL" else "missing_or_invalid_event_date", f"norm_date({event}) IS NULL"),
            ("multiple_component_actions", f"({action_presence})>1"),
            ("multiple_component_due_dates", f"({due_presence})>1"),
            ("invalid_due_date", f"{text(due)} IS NOT NULL AND norm_date({due}) IS NULL"),
            ("invalid_explicit_location_id", f"{text(own_location)} IS NOT NULL AND norm_id({own_location}) IS NULL"),
            ("parent_location_disagreement", f"norm_id({own_location}) IS NOT NULL AND p.location_id IS NOT NULL AND norm_id({own_location})!=p.location_id"),
            ("parent_date_disagreement", f"norm_date({event}) IS NOT NULL AND p.inspection_date IS NOT NULL AND norm_date({event})!=p.inspection_date"),
        ])
        conn.execute(f"""INSERT INTO harm_inspection_children
          SELECT r._raw_source_id,'{table}',r._raw_row_number,'{table.removeprefix('raw_inspection_')}',
            p.inspection_id,norm_id({doc}),{location},norm_date({event}),norm_date({due}),
            {field('Status','InspStatus')},{field('BmpStatus')},{action},
            {field('Description','LocDetail','Location','Purpose')},
            {field('Comments','Comment','StormWaterComments')},{amount},{amount_kind},
            {child_api},{event_basis},{actions_json},{dues_json},{quality}
          FROM {quote(table)} r LEFT JOIN harm_inspections p
           ON p.source_id=r._raw_source_id AND p.doc_num=norm_id({doc})""")


def harmonize_core(conn):
    """Populate core harmonized tables in an atomic savepoint; return table counts."""
    required = {
        "raw_ecmc_owp": ["SiteID","TypeID","PrioritySc","PriorityRk","CountWells","CountUnplu","OWPStatus","BasinName","APInumber"],
        "raw_ecmc_owp_2019": ["LocationID","PrtyRank","ToBePluggd","SiteStatus","Basin","County"],
        "raw_ecmc_wells": ["API_County","API_Seq","Loc_ID","Facil_Id","Spud_Date","Max_MD","Max_TVD","Ground_Ele","Well_Class","Facil_Stat","Stat_Date","Well_Name"],
        "raw_annual_priority_tables": ["location_id","official_rank","remaining_wells_to_plug","site_status_at_snapshot","basin","county"],
        "raw_usgs_wells": ["state","primary_identifier","secondary_identifier","latitude","longitude"],
        "raw_dad_well_status": ["API County Code","API Sequence Number","Facility ID","well_class","Status","Status_Date","County","Well Name"],
        "raw_inspection_basicinfo": ["DocNum","LocationId","InspectionDate","OpNum","County","Status"],
        "raw_inspection_wellinfo": ["DocNum","ApiCountyCode","ApiSeqNum","InspDate","Facility","FacilityStatus","Type","InspStatus"],
        "raw_inspection_correctiveactions": ["DocNum","LocationId","InspDate"],
    }
    for table, names in required.items():
        require(conn, table, names + ["_raw_source_id","_raw_row_number","_raw_metadata_json"])
    if conn.execute("SELECT 1 FROM sqlite_master WHERE name='harm_sites'").fetchone():
        raise ValueError("Core harmonized tables already exist; rebuild derived layers in a new database")
    conn.execute("SAVEPOINT harmonize_core")
    try:
        for statement in SCHEMA:
            conn.execute(statement)
        _registries(conn)
        _site_sources(conn)
        _assets_and_wells(conn)
        _inspections(conn)
        for statement in [
            "CREATE INDEX idx_harm_inspections_site_date ON harm_inspections(location_id,inspection_date)",
            "CREATE INDEX idx_harm_child_parent ON harm_inspection_children(inspection_id)",
            "CREATE INDEX idx_harm_child_site_date ON harm_inspection_children(location_id,event_date)",
            "CREATE INDEX idx_harm_inspection_wells_api ON harm_inspection_wells(api10,inspection_date)",
            "CREATE INDEX idx_harm_links_site_api ON harm_site_well_links(location_id,api10,event_date)",
            "CREATE INDEX idx_harm_well_observations_api ON harm_well_observations(api10,snapshot_id)",
            "CREATE INDEX idx_harm_well_observations_site ON harm_well_observations(snapshot_id,location_id)",
            "CREATE INDEX idx_harm_labels_rank ON harm_site_labels(snapshot_id,priority_rank)",
            "CREATE VIEW harm_spill_records AS SELECT * FROM harm_inspection_children WHERE record_kind='spills'",
            "CREATE VIEW harm_environmental_records AS SELECT * FROM harm_inspection_children WHERE record_kind='environmental'",
        ]:
            conn.execute(statement)
        table_names = [s.split("(",1)[0].split()[2] for s in SCHEMA]
        counts = {name: conn.execute(f"SELECT COUNT(*) FROM {name}").fetchone()[0] for name in table_names}
        for raw, harm in [("raw_inspection_wellinfo","harm_inspection_wells"),("raw_usgs_wells","harm_usgs_inventory")]:
            if conn.execute(f"SELECT COUNT(*) FROM {raw}").fetchone()[0] != counts[harm]:
                raise ValueError(f"Native-grain row reconciliation failed: {raw}")
        raw_children = sum(conn.execute(f"SELECT COUNT(*) FROM {quote(row[0])}").fetchone()[0] for row in conn.execute("SELECT name FROM sqlite_master WHERE type='table' AND name LIKE 'raw_inspection_%' AND name NOT IN ('raw_inspection_basicinfo','raw_inspection_wellinfo')").fetchall())
        if raw_children != counts["harm_inspection_children"]:
            raise ValueError("Inspection child row reconciliation failed")
        conn.execute("RELEASE harmonize_core")
        return counts
    except BaseException:
        conn.execute("ROLLBACK TO harmonize_core")
        conn.execute("RELEASE harmonize_core")
        raise

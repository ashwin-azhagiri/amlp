"""Views over the harmonized layer: the open-site cohort that training/build_ml_dataset.py
starts from, and label distribution and score/category alignment checks."""


def create_research_views(conn):
    conn.execute("""CREATE VIEW research_current_open_sites AS
      SELECT s.snapshot_id,s.location_id,s.statuses_json,s.total_wells,
             s.remaining_wells,s.basin,s.county,l.priority_score,l.priority_rank,
             s.quality_flags AS site_quality_flags,l.quality_flags AS label_quality_flags
      FROM harm_site_snapshots s
      LEFT JOIN harm_site_labels l USING(snapshot_id,location_id)
      WHERE s.snapshot_id='gis_2026_11_08'
        AND EXISTS(SELECT 1 FROM json_each(s.statuses_json) WHERE value IN ('Planned','In_Progress'))
        AND NOT EXISTS(SELECT 1 FROM json_each(s.statuses_json) WHERE value IN ('Completed','Federal'))
    """)
    conn.execute("""CREATE VIEW research_current_open_ranked_sites AS
      SELECT * FROM research_current_open_sites
      WHERE priority_rank IN ('Low','Medium','High')
    """)
    conn.execute("""CREATE VIEW research_priority_distributions AS
      SELECT snapshot_id,'all_location_labels' AS population,priority_rank,count(*) AS site_count
      FROM harm_site_labels GROUP BY snapshot_id,priority_rank
      UNION ALL
      SELECT snapshot_id,'current_open_sites',priority_rank,count(*)
      FROM research_current_open_sites GROUP BY snapshot_id,priority_rank
    """)
    conn.execute("""CREATE VIEW research_score_rank_alignment AS
      SELECT snapshot_id,location_id,priority_score,priority_rank,
        CASE WHEN priority_score IS NULL OR priority_rank IS NULL THEN 'incomplete'
             WHEN priority_score<0 OR priority_score>100 THEN 'out_of_range'
             WHEN priority_rank=CASE WHEN priority_score<45 THEN 'Low'
                                    WHEN priority_score<65 THEN 'Medium' ELSE 'High' END
             THEN 'aligned' ELSE 'mismatch' END AS alignment
      FROM harm_site_labels
    """)


def protect_raw_tables(conn):
    """Raw snapshots can be appended, but existing rows cannot be rewritten."""
    names = [r[0] for r in conn.execute("SELECT DISTINCT table_name FROM meta_raw_tables")]
    for name in names:
        table = '"' + name.replace('"','""') + '"'
        insert_trigger = '"' + ("protect_" + name + "_existing_insert").replace('"','""') + '"'
        # REPLACE can bypass DELETE triggers when recursive_triggers is off.
        # Reject an existing raw key before its implicit delete can occur.
        conn.execute(f"CREATE TRIGGER IF NOT EXISTS {insert_trigger} BEFORE INSERT ON {table} "
                     f"WHEN EXISTS(SELECT 1 FROM {table} WHERE _raw_source_id=NEW._raw_source_id "
                     "AND _raw_row_number=NEW._raw_row_number) "
                     "BEGIN SELECT RAISE(ABORT,'Existing raw keys cannot be replaced'); END")
        for operation in ("UPDATE", "DELETE"):
            trigger = '"' + ("protect_" + name + "_" + operation.lower()).replace('"','""') + '"'
            conn.execute(f"CREATE TRIGGER IF NOT EXISTS {trigger} BEFORE {operation} ON {table} "
                         "BEGIN SELECT RAISE(ABORT,'Raw rows are append-only; ingest a new source snapshot'); END")

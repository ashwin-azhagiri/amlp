-- Run against data/amlp.sqlite. All queries are read-only.

-- Raw components and source row counts. Multiple snapshots may share a raw table.
SELECT table_name,source_id,source_component,row_count
FROM meta_raw_tables ORDER BY table_name,source_id;

-- Latest candidate open-site cohort, with score and class kept together.
SELECT priority_rank,count(*) AS sites,
       round(100.0*count(*)/sum(count(*)) OVER (),2) AS percent
FROM research_current_open_ranked_sites GROUP BY priority_rank;

-- A plugged/zero-remaining-well site is not necessarily closed or Low priority.
SELECT CASE WHEN remaining_wells>0 THEN 'wells_remaining' ELSE 'zero_remaining' END AS stage,
       priority_rank,count(*) AS sites
FROM research_current_open_ranked_sites GROUP BY stage,priority_rank;

-- Alignment is within each snapshot; do not compare a 2026 score to a 2025 label.
SELECT snapshot_id,alignment,count(*)
FROM research_score_rank_alignment GROUP BY snapshot_id,alignment;

-- Annual/current coverage using canonical site IDs, retaining missing sites.
SELECT CASE WHEN g.location_id IS NULL THEN 'missing_in_current_gis'
            WHEN g.priority_rank IS NULL THEN 'current_rank_missing'
            WHEN g.priority_rank=a.priority_rank THEN 'same_category'
            ELSE 'different_category' END AS comparison,count(*)
FROM harm_site_labels a LEFT JOIN harm_site_labels g
 ON g.location_id=a.location_id AND g.snapshot_id='gis_2026_11_08'
WHERE a.snapshot_id='annual_2025_07_01' GROUP BY comparison;

-- Reports retain revisions/formations/sidetracks; inspect duplicate keys before ML aggregation.
SELECT * FROM harm_production_duplicate_keys LIMIT 20;

-- ML layer status and frozen version registry.
SELECT * FROM meta_layer_contracts;
SELECT count(*) AS ml_dataset_versions FROM ml_dataset_registry;

-- Stored ML evaluation partitions; final test is never used for tuning.
SELECT role,cv_fold,count(*) AS sites FROM ml_splits GROUP BY role,cv_fold;

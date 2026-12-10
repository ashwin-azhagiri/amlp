import unittest
import json
import sqlite3
import tempfile
from pathlib import Path
from training.build_ml_dataset import build_dataset, band, component_groups, inspection_features, make_splits, summarize_wells

class DatasetTests(unittest.TestCase):
    def test_score_boundaries(self):
        self.assertEqual([band(s) for s in [44,45,64,65]],['Low','Medium','Medium','High'])

    def test_duplicate_wells_do_not_multiply_and_conflicts_missing(self):
        row={'api10':'a','spud_date':'2000-01-01','measured_depth':100.,'vertical_depth':120.,'well_class':'GW'}
        f,flags=summarize_wells([row,row])
        self.assertEqual(f['linked_well_count'],1)
        self.assertEqual(f['median_measured_depth'],100)
        self.assertIsNone(f['median_vertical_depth'])
        self.assertEqual(flags['vertical_exceeds_measured'],1)
        f,flags=summarize_wells([row,{**row,'measured_depth':200.}])
        self.assertIsNone(f['median_measured_depth'])
        self.assertEqual(flags['conflicting_measured_depth'],1)

    def test_date_cutoff_and_unknown_history(self):
        self.assertIsNone(inspection_features([])[0]['recent_inspection_count'])
        rows=[{'inspection_id':'a','inspection_date':'2026-11-08'}, {'inspection_id':'future','inspection_date':'2026-11-09'}]
        f,ids=inspection_features(rows)
        self.assertEqual(f,{'inspection_recency_days':0,'recent_inspection_count':1})
        self.assertEqual(ids,['a'])
        f,_=inspection_features([{'inspection_id':'old','inspection_date':'2020-01-01'}])
        self.assertEqual(f['recent_inspection_count'],0)

    def test_future_spud_and_missing_wells(self):
        f,flags=summarize_wells([{'api10':'a','spud_date':'2027-01-01','measured_depth':-2,'vertical_depth':None,'well_class':None}])
        self.assertIsNone(f['oldest_well_age']);self.assertIsNone(f['median_measured_depth'])
        self.assertEqual(flags['future_spud_date'],1)
        self.assertIsNone(summarize_wells([])[0]['linked_well_count'])

    def test_group_connectivity_and_split_isolation(self):
        sites=[str(i) for i in range(90)]
        api_sites={'a':{'0','1'},'b':{'1','2'}}
        groups=component_groups(sites,api_sites)
        self.assertEqual(groups[0:3],['0']*3)
        labels=['Low','Medium','High']*30
        splits=make_splits(sites,labels,groups)
        for g in set(groups):
            parts={(role,fold) for (role,fold,group) in splits if group==g}
            self.assertEqual(len(parts),1)
        self.assertEqual(splits,make_splits(sites,labels,groups))

    def test_native_registry_shape_and_cardinality_end_to_end(self):
        with tempfile.TemporaryDirectory() as temp:
            path=Path(temp)/'test.sqlite'
            c=sqlite3.connect(path)
            c.executescript("""
            CREATE TABLE ml_dataset_registry(dataset_version TEXT PRIMARY KEY,build_status TEXT,source_snapshot_ids_json TEXT,cohort_definition_json TEXT,feature_definition_json TEXT,target_definition_json TEXT,split_definition_json TEXT,created_at TEXT);
            CREATE TABLE harm_sites(location_id TEXT PRIMARY KEY);
            CREATE TABLE research_current_open_sites(location_id TEXT,priority_score REAL,priority_rank TEXT,remaining_wells INTEGER,total_wells INTEGER);
            CREATE TABLE harm_well_observations(snapshot_id TEXT,api10 TEXT,location_id TEXT);
            CREATE TABLE harm_site_well_links(snapshot_id TEXT,evidence_kind TEXT,api10 TEXT,location_id TEXT,inspection_id TEXT);
            CREATE TABLE harm_inspections(location_id TEXT,inspection_id TEXT,inspection_date TEXT);
            CREATE TABLE harm_site_labels(snapshot_id TEXT,location_id TEXT,source_id TEXT,raw_table TEXT,raw_row_numbers_json TEXT,PRIMARY KEY(snapshot_id,location_id));
            CREATE TABLE meta_pipeline_state(key TEXT PRIMARY KEY,value TEXT);
            INSERT INTO meta_pipeline_state VALUES('ml','not_built');
            """)
            labels=['Low']*758+['Medium']*983+['High']*509+[None]*13
            c.executemany('INSERT INTO harm_sites VALUES(?)',[(str(i),) for i in range(2263)])
            c.executemany('INSERT INTO research_current_open_sites VALUES(?,?,?,?,?)',[(str(i), {'Low':20,'Medium':50,'High':70}.get(rank),rank,0,0) for i,rank in enumerate(labels)])
            c.executemany('INSERT INTO harm_site_labels VALUES(?,?,?,?,?)',[('gis_2026_11_08',str(i),'source','raw_table','[1]') for i in range(2250)])
            c.commit();c.close()
            qa=build_dataset(path,output_dir=Path(temp)/'out')
            c=sqlite3.connect(path)
            self.assertEqual(c.execute('SELECT COUNT(*) FROM ml_features').fetchone()[0],2263)
            self.assertEqual(c.execute('SELECT COUNT(*) FROM ml_targets').fetchone()[0],2250)
            self.assertEqual(c.execute('SELECT COUNT(*) FROM ml_splits').fetchone()[0],2250)
            self.assertEqual(c.execute('SELECT build_status FROM ml_dataset_registry').fetchone()[0],'frozen')
            self.assertEqual(c.execute('PRAGMA foreign_key_check').fetchall(),[])
            self.assertEqual(qa['target_count'],2250)
            self.assertEqual(json.loads((Path(temp)/'out'/'qa.json').read_text())['features_count'],2263)
            with self.assertRaisesRegex(ValueError,'already exist'):
                build_dataset(path,output_dir=Path(temp)/'out')
            c.close()

if __name__=='__main__':unittest.main()

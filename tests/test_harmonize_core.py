"""Conflict, temporal-grain and relationship regression checks using raw fixtures."""

import json
import sqlite3
import sys
import unittest
from pathlib import Path

for _folder in ("data_build", "training", "webapp/server"):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / _folder))
from harmonize_core import harmonize_core
from harmonize_research_db import register_normalizers


FIELDS = {
    "raw_ecmc_owp": "SiteID TypeID PrioritySc PriorityRk CountWells CountUnplu OWPStatus BasinName APInumber".split(),
    "raw_ecmc_owp_2019": "LocationID PrtyRank ToBePluggd SiteStatus Basin County".split(),
    "raw_ecmc_wells": "API_County API_Seq Loc_ID Facil_Id Spud_Date Max_MD Max_TVD Ground_Ele Well_Class Facil_Stat Stat_Date Well_Name".split(),
    "raw_annual_priority_tables": "location_id official_rank remaining_wells_to_plug site_status_at_snapshot basin county".split(),
    "raw_usgs_wells": "state primary_identifier secondary_identifier latitude longitude".split(),
    "raw_dad_well_status": ["API County Code", "API Sequence Number", "Facility ID", "well_class", "Status", "Status_Date", "County", "Well Name"],
    "raw_inspection_basicinfo": "DocNum LocationId InspectionDate OpNum County Status".split(),
    "raw_inspection_wellinfo": "DocNum ApiCountyCode ApiSeqNum InspDate Facility FacilityStatus Type InspStatus".split(),
    "raw_inspection_correctiveactions": "DocNum LocationId InspDate CorrDate CorrAct Comments".split(),
    "raw_inspection_spills": "DocNum InspDate CorrDate CorrAct Description SpillAmount".split(),
    "raw_inspection_environmental": "DocNum InspDate CorrDate EstimatedSpillVolume".split(),
    "raw_inspection_reclamations": "DocNum InspectionDate CorrAct".split(),
    "raw_inspection_wellnamestatuses": "InspDoc CntyCode SeqCode".split(),
    "raw_inspection_tankberms": "DocNum InspDate BermCorrAct TankCorrAct BermCorrDate TankCorrDate".split(),
}


class HarmonizeCoreTest(unittest.TestCase):
    def setUp(self):
        self.conn = sqlite3.connect(":memory:")
        self.conn.execute("PRAGMA foreign_keys=ON")
        register_normalizers(self.conn)
        self.conn.execute("CREATE TABLE meta_snapshots(snapshot_id TEXT PRIMARY KEY,snapshot_date TEXT,date_basis TEXT,description TEXT)")
        self.conn.execute("CREATE TABLE meta_sources(source_id TEXT PRIMARY KEY,snapshot_id TEXT REFERENCES meta_snapshots)")
        self.conn.executemany("INSERT INTO meta_snapshots VALUES (?,NULL,'fixture','fixture')", [(s,) for s in ["g2","g1","g2019","annual","observations"]])
        self.conn.executemany("INSERT INTO meta_sources VALUES (?,?)", [("owp_current","g2"),("owp_old","g1"),("legacy","g2019"),("annual_source","annual"),("well_gis","g2"),("dad","observations"),("usgs","observations"),("inspection","observations")])
        for table, fields in FIELDS.items():
            cols = ",".join('"' + name + '" TEXT' for name in fields)
            self.conn.execute(f"CREATE TABLE {table}(_raw_source_id TEXT,_raw_row_number INTEGER,_raw_metadata_json TEXT,{cols},PRIMARY KEY(_raw_source_id,_raw_row_number))")
        self.populate()
        self.conn.commit()

    def tearDown(self):
        self.conn.close()

    def add(self, table, source, row, **values):
        metadata = values.pop("metadata", "{}")
        payload = [source,row,metadata] + [values.get(key) for key in FIELDS[table]]
        self.conn.execute(f"INSERT INTO {table} VALUES ({','.join('?' for _ in payload)})", payload)

    def populate(self):
        common = dict(SiteID="100",TypeID=" Location ID ",CountWells="2",CountUnplu="1",BasinName="Basin",APInumber="001-06072")
        self.add("raw_ecmc_owp","owp_current",1,**common,PrioritySc="65",PriorityRk="High",OWPStatus="Planned")
        self.add("raw_ecmc_owp","owp_current",2,**common,OWPStatus="Unplugged")
        self.add("raw_ecmc_owp","owp_old",1,**common,PrioritySc="45",PriorityRk="Medium",OWPStatus="Planned")
        for row, score, rank in [(3,"44","Low"),(4,"64","Medium")]:
            self.add("raw_ecmc_owp","owp_current",row,SiteID="101",TypeID="Location ID",PrioritySc=score,PriorityRk=rank,CountWells="1",CountUnplu="0",OWPStatus="Completed")
        self.add("raw_ecmc_owp","owp_current",5,SiteID="102",TypeID="Location ID",OWPStatus="Federal")
        self.add("raw_ecmc_owp","owp_current",6,SiteID="999",TypeID="Location ID",metadata='{"deleted":true}')
        self.add("raw_ecmc_owp","owp_current",7,SiteID="222",TypeID="Pit ID",OWPStatus="Planned")
        self.add("raw_ecmc_owp_2019","legacy",1,LocationID="100",PrtyRank="High",ToBePluggd="1",SiteStatus="In Progress",Basin="Basin",County="County")
        self.add("raw_annual_priority_tables","annual_source",1,location_id="100",official_rank="Medium",remaining_wells_to_plug="1",site_status_at_snapshot="In Progress",basin="Basin",county="County")
        self.add("raw_annual_priority_tables","annual_source",2,location_id="103",official_rank="High",remaining_wells_to_plug="0",site_status_at_snapshot="Planned")
        self.add("raw_ecmc_wells","well_gis",1,API_County="001",API_Seq="06072",Loc_ID="100",Facil_Id="555",Spud_Date="19400101",Max_MD="2000",Max_TVD="1900",Ground_Ele="5000",Well_Class="OW",Facil_Stat="PA",Stat_Date="20250101",Well_Name="Fixture")
        self.add("raw_ecmc_wells","well_gis",2,API_County="001",API_Seq="06074",Loc_ID="999",metadata='{"deleted":true}')
        self.add("raw_dad_well_status","dad",1,**{"API County Code":"001","API Sequence Number":"06072","Facility ID":"555","well_class":"OW","Status":"PA","Status_Date":"01/01/2025","County":"County","Well Name":"Fixture"})
        self.add("raw_usgs_wells","usgs",1,state="Colorado",primary_identifier="05001060720000",secondary_identifier="OWPSite:100",latitude="40",longitude="-105")
        self.add("raw_usgs_wells","usgs",2,state="Texas",primary_identifier="00199999",secondary_identifier="Other:100")
        for row in [1,2]:
            self.add("raw_inspection_basicinfo","inspection",row,DocNum="010",LocationId="100",InspectionDate="01/01/2020",OpNum="1",County="County",Status="S")
        self.add("raw_inspection_basicinfo","inspection",3,DocNum="20",LocationId="100",InspectionDate="01/01/2020")
        self.add("raw_inspection_basicinfo","inspection",4,DocNum="20",LocationId="101",InspectionDate="01/02/2020")
        self.add("raw_inspection_basicinfo","inspection",5,LocationId="103",InspectionDate="01/01/2021")
        self.add("raw_inspection_basicinfo","inspection",6,DocNum="30",LocationId="100",InspectionDate="invalid")
        for row, doc, seq, day, county in [(1,"10","6072","01/01/2020","1"),(2,"20","6072","01/01/2020","1"),(3,"999","6073","01/01/2020","1"),(4,"10","6072","01/01/2020","bad"),(5,"10","6072","02/01/2020","1")]:
            self.add("raw_inspection_wellinfo","inspection",row,DocNum=doc,ApiCountyCode=county,ApiSeqNum=seq,InspDate=day)
        self.add("raw_inspection_spills","inspection",1,DocNum="10",InspDate="01/01/2020",CorrDate="01/01/2021",SpillAmount="<= 1 bbl",Description="Fixture")
        self.add("raw_inspection_correctiveactions","inspection",1,DocNum="10",LocationId="101",InspDate="01/01/2020",CorrDate="01/01/2021",CorrAct="Fixture")
        self.add("raw_inspection_correctiveactions","inspection",2,DocNum="30",LocationId="100",InspDate="01/01/2020")
        self.add("raw_inspection_environmental","inspection",1,DocNum="999",InspDate="01/01/2011",EstimatedSpillVolume="5")

    def test_snapshots_scores_typed_assets_and_tombstones(self):
        counts = harmonize_core(self.conn)
        self.assertEqual(self.conn.execute("SELECT priority_score,priority_rank FROM harm_site_labels WHERE snapshot_id='g2' AND location_id='100'").fetchone(), (65,"High"))
        self.assertEqual(self.conn.execute("SELECT priority_score,priority_rank FROM harm_site_labels WHERE snapshot_id='g1' AND location_id='100'").fetchone(), (45,"Medium"))
        score, category, quality = self.conn.execute("SELECT priority_score,priority_rank,quality_flags FROM harm_site_labels WHERE snapshot_id='g2' AND location_id='101'").fetchone()
        self.assertIsNone(score)
        self.assertIsNone(category)
        self.assertIn("conflicting_priority_score", quality)
        self.assertEqual(self.conn.execute("SELECT priority_score FROM harm_site_labels WHERE snapshot_id='annual' AND location_id='100'").fetchone(), (None,))
        self.assertIsNotNone(self.conn.execute("SELECT 1 FROM harm_site_labels WHERE location_id='102'").fetchone())
        self.assertEqual(self.conn.execute("SELECT COUNT(*) FROM harm_sites WHERE location_id IN ('999','222')").fetchone()[0], 0)
        self.assertEqual(self.conn.execute("SELECT asset_type,location_id FROM harm_owp_assets WHERE asset_identifier='222'").fetchone(), ("Pit ID",None))
        self.assertEqual(counts["harm_usgs_inventory"],2)
        self.assertEqual(self.conn.execute("SELECT api10 FROM harm_usgs_inventory WHERE state='Texas'").fetchone(), (None,))
        self.assertEqual(self.conn.execute("PRAGMA foreign_key_check").fetchall(), [])

    def test_duplicate_parent_conflicts_orphans_and_raw_child_bounds(self):
        counts = harmonize_core(self.conn)
        parent = self.conn.execute("SELECT location_id,inspection_date,raw_row_numbers_json FROM harm_inspections WHERE doc_num='10'").fetchone()
        self.assertEqual(parent[:2],("100","2020-01-01"))
        self.assertEqual(json.loads(parent[2]),[1,2])
        conflict = self.conn.execute("SELECT location_id,inspection_date,quality_flags FROM harm_inspections WHERE doc_num='20'").fetchone()
        self.assertEqual(conflict[:2],(None,None))
        self.assertIn("conflicting_location_id", conflict[2])
        self.assertIn("conflicting_inspection_date", conflict[2])
        self.assertEqual(counts["harm_inspection_wells"],5)
        self.assertEqual(counts["harm_inspection_children"],4)
        self.assertEqual(counts["harm_site_well_links"],3)
        spill = self.conn.execute("SELECT amount_raw,event_date,due_date FROM harm_spill_records").fetchone()
        self.assertEqual(spill,("<= 1 bbl","2020-01-01","2021-01-01"))
        orphan = self.conn.execute("SELECT inspection_id,quality_flags FROM harm_inspection_children WHERE record_kind='environmental'").fetchone()
        self.assertIsNone(orphan[0])
        self.assertIn("parent_inspection_missing",orphan[1])
        explicit = self.conn.execute("SELECT location_id,quality_flags FROM harm_inspection_children WHERE record_kind='correctiveactions' AND raw_row_number=1").fetchone()
        self.assertEqual(explicit[0],"101")
        self.assertIn("parent_location_disagreement",explicit[1])
        self.assertEqual(self.conn.execute("SELECT location_id,facility_id FROM harm_well_observations WHERE raw_table='raw_dad_well_status'").fetchone(), (None,"555"))
        self.assertEqual(self.conn.execute("PRAGMA foreign_key_check").fetchall(), [])

    def test_savepoint_failure_preserves_raw_and_caller_transaction(self):
        self.conn.execute("UPDATE meta_sources SET snapshot_id='g2' WHERE source_id='annual_source'")
        before = self.conn.execute("SELECT COUNT(*) FROM raw_ecmc_owp").fetchone()[0]
        with self.assertRaises(sqlite3.IntegrityError):
            harmonize_core(self.conn)
        self.assertTrue(self.conn.in_transaction)
        self.assertIsNone(self.conn.execute("SELECT 1 FROM sqlite_master WHERE name='harm_sites'").fetchone())
        self.assertEqual(self.conn.execute("SELECT COUNT(*) FROM raw_ecmc_owp").fetchone()[0],before)

    def test_malformed_numeric_values_are_flagged_not_silently_cleaned(self):
        self.conn.execute("UPDATE raw_ecmc_wells SET Max_MD='invalid' WHERE _raw_row_number=1")
        self.conn.execute("UPDATE raw_ecmc_owp_2019 SET ToBePluggd='invalid'")
        harmonize_core(self.conn)
        value, quality = self.conn.execute("SELECT measured_depth,quality_flags FROM harm_well_observations WHERE raw_table='raw_ecmc_wells'").fetchone()
        self.assertIsNone(value)
        self.assertIn("invalid_measured_depth",quality)
        value, quality = self.conn.execute("SELECT remaining_wells,quality_flags FROM harm_site_snapshots WHERE snapshot_id='g2019'").fetchone()
        self.assertIsNone(value)
        self.assertIn("invalid_remaining_wells",quality)

    def test_actual_child_aliases_and_component_blank_fallback(self):
        self.add("raw_inspection_reclamations","inspection",1,DocNum="10",InspectionDate="01/02/2020",CorrAct="reclaim")
        self.add("raw_inspection_wellnamestatuses","inspection",1,InspDoc="10",CntyCode="1",SeqCode="6072")
        self.add("raw_inspection_tankberms","inspection",1,DocNum="10",InspDate="01/01/2020",
                 BermCorrAct="",TankCorrAct="repair tank",BermCorrDate="",TankCorrDate="01/01/2022")
        self.add("raw_inspection_tankberms","inspection",2,DocNum="10",InspDate="01/01/2020",
                 BermCorrAct="repair berm",TankCorrAct="repair tank",BermCorrDate="01/01/2021",TankCorrDate="01/01/2022")
        harmonize_core(self.conn)
        self.assertEqual(self.conn.execute("SELECT event_date,event_date_basis FROM harm_inspection_children WHERE record_kind='reclamations'").fetchone(),
                         ("2020-01-02","source_field:InspectionDate"))
        day,basis,api=self.conn.execute("SELECT event_date,event_date_basis,api10 FROM harm_inspection_children WHERE record_kind='wellnamestatuses'").fetchone()
        self.assertIsNone(day)
        self.assertEqual((basis,api),("not_supplied","0500106072"))
        action,due,components=self.conn.execute("SELECT corrective_action_raw,due_date,component_actions_json FROM harm_inspection_children WHERE record_kind='tankberms' AND raw_row_number=1").fetchone()
        self.assertEqual((action,due),("repair tank","2022-01-01"))
        self.assertEqual(json.loads(components)["BermCorrAct"],"")
        action,due,quality=self.conn.execute("SELECT corrective_action_raw,due_date,quality_flags FROM harm_inspection_children WHERE record_kind='tankberms' AND raw_row_number=2").fetchone()
        self.assertIsNone(action)
        self.assertIsNone(due)
        self.assertIn("multiple_component_actions",quality)


if __name__ == "__main__":
    unittest.main()

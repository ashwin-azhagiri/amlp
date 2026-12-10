import csv
import io
import unittest
from training.research.add_population_features import (assign_population_rows,county_for_point,fips,
    geometry_position,prepare_boundaries,read_population)


def square(x0,y0,x1,y1):
    return [[x0,y0],[x1,y0],[x1,y1],[x0,y1],[x0,y0]]


def boundary(key,coords,kind='Polygon'):
    return {'type':'Feature','properties':{'fips':key},'geometry':{'type':kind,'coordinates':coords}}


class PopulationTests(unittest.TestCase):
    def test_fips_preserves_zero_padding(self):
        self.assertEqual(fips('8','1'),'08001')
        self.assertEqual(fips('08','001'),'08001')
        with self.assertRaises(ValueError):fips('Colorado','001')

    def test_polygon_hole_and_boundary(self):
        geom={'type':'Polygon','coordinates':[square(0,0,10,10),square(3,3,5,5)]}
        self.assertEqual(geometry_position((2,2),geom),1)
        self.assertEqual(geometry_position((4,4),geom),0)
        self.assertEqual(geometry_position((3,4),geom),-1)
        self.assertEqual(geometry_position((0,2),geom),-1)

    def test_multipolygon(self):
        geom={'type':'MultiPolygon','coordinates':[[square(0,0,2,2)],[square(4,4,6,6)]]}
        self.assertEqual(geometry_position((5,5),geom),1)
        self.assertEqual(geometry_position((3,3),geom),0)

    def test_county_cardinality_and_agreement(self):
        bounds=prepare_boundaries({'features':[boundary('08001',[square(0,0,2,2)]),boundary('08003',[square(2,0,4,2)])]})
        pop={'08001':{'population':100,'raw_row_number':1},'08003':{'population':200,'raw_row_number':2}}
        rows=assign_population_rows(['a','b','c','d'],{'a':{(.5,.5),(1.5,1.5)},'b':{(1,1),(3,1)},'d':{(2,1)}},bounds,pop)
        self.assertEqual(len(rows),4)
        self.assertEqual(rows[0]['county_population_2025'],100)
        self.assertIsNone(rows[0]['county_population_density_per_km2'])
        self.assertIsNone(rows[1]['county_fips'])
        self.assertIn('site_points_cross_counties',rows[1]['quality_flags'])
        self.assertIsNone(rows[2]['county_fips'])
        self.assertIn('point_on_county_boundary',rows[3]['quality_flags'])

    def test_population_cohort_and_duplicate_rejection(self):
        fields=['SUMLEV','STATE','COUNTY','CTYNAME','POPESTIMATE2025']
        rows=[['040','08','000','Colorado','10000']]+[['050','08',str(i*2+1).zfill(3),'County '+str(i),'100'] for i in range(64)]
        def encode(values):
            out=io.StringIO();w=csv.writer(out);w.writerow(fields);w.writerows(values);return out.getvalue().encode('cp1252')
        names,raw,pop=read_population(encode(rows))
        self.assertEqual(len(raw),65)
        self.assertEqual(len(pop),64)
        self.assertEqual(pop['08001']['raw_row_number'],2)
        with self.assertRaisesRegex(ValueError,'Duplicate'):
            read_population(encode(rows+[rows[1]]))

if __name__=='__main__':unittest.main()

import unittest
from training.train_ml import select_category_path

class SelectionTests(unittest.TestCase):
    def test_recall_then_severe_errors_break_macro_f1_ties(self):
        def row(f1,recall,errors): return [{'macro_f1':f1,'high_recall':recall,'high_to_low':errors}]
        self.assertEqual(select_category_path({'classifier':row(.70,.8,1),'score_bands':row(.705,.5,5)}),'classifier')
        self.assertEqual(select_category_path({'classifier':row(.70,.8,1),'score_bands':row(.705,.8,5)}),'classifier')
        self.assertEqual(select_category_path({'classifier':row(.70,.8,1),'score_bands':row(.73,.5,5)}),'score_bands')

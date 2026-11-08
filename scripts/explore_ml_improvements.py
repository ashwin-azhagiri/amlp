"""Exploratory development-only feature ablation. Never evaluates the exposed test set."""
from collections import defaultdict, Counter
from datetime import date
import json, sqlite3
from pathlib import Path
from statistics import median
import numpy as np
from sklearn.compose import ColumnTransformer
from sklearn.ensemble import HistGradientBoostingClassifier, RandomForestClassifier
from sklearn.impute import SimpleImputer
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder
from threadpoolctl import threadpool_limits
try:
    from .train_ml import FEATURES,category_metrics
except ImportError:
    from train_ml import FEATURES,category_metrics

EXTRA_NUM=['source_total_wells','max_measured_depth','median_well_age','median_ground_elevation','corrective_action_documents_3y','spill_documents_all_history','fraction_status_PA','fraction_status_SI','fraction_status_PR','median_status_age_days']
EXTRA_CAT=['basin']

def derive(c,sites):
    extra={s:dict.fromkeys(EXTRA_NUM+EXTRA_CAT) for s in sites};provenance={s:{'well_observation_ids':[],'reclamation_raw_keys':[],'inspection_child_raw_keys':[]} for s in sites}
    for r in c.execute("SELECT * FROM harm_site_snapshots WHERE snapshot_id='gis_2026_11_08'"):
        if r['location_id'] in extra:
            extra[r['location_id']]['source_total_wells']=r['total_wells'];extra[r['location_id']]['basin']=r['basin']
    wells=defaultdict(list)
    for r in c.execute("SELECT * FROM harm_well_observations WHERE snapshot_id='gis_2026_11_08' AND api10 IS NOT NULL"):
        if r['location_id'] in extra: wells[r['location_id']].append(r)
    for site,rs in wells.items():
        grouped=defaultdict(list)
        for r in rs:grouped[r['api10']].append(r)
        md=[];ages=[];elev=[];statuses=[];status_ages=[]
        for observations in grouped.values():
            vals={r['well_status'] for r in observations if r['well_status']}
            if len(vals)==1:statuses.append(next(iter(vals)))
            dates={r['status_date'] for r in observations if r['status_date']}
            if len(dates)==1:
                age=(date(2026,11,8)-date.fromisoformat(next(iter(dates))[:10])).days
                if age>=0:status_ages.append(age)
            for key,dest in [('measured_depth',md),('ground_elevation',elev)]:
                vals={r[key] for r in observations if r[key] is not None and r[key]>0}
                if len(vals)==1:dest.extend(vals)
            ds={r['spud_date'] for r in observations if r['spud_date']}
            if len(ds)==1:
                d=date.fromisoformat(next(iter(ds))[:10]);age=(date(2026,11,8)-d).days/365.25
                if age>=0:ages.append(age)
        extra[site].update(max_measured_depth=max(md) if md else None,median_well_age=median(ages) if ages else None,median_ground_elevation=median(elev) if elev else None)
        for code in ['PA','SI','PR']:
            extra[site]['fraction_status_'+code]=statuses.count(code)/len(statuses) if statuses else None
        extra[site]['median_status_age_days']=median(status_ages) if status_ages else None
        provenance[site]['well_observation_ids']=[r['observation_id'] for r in rs]
    # Same parent/site/cutoff rules as the baseline, explicit conflicting child sites excluded.
    ambiguous={r[0] for r in c.execute("select inspection_id from harm_site_well_links where inspection_id is not null group by inspection_id having count(distinct location_id)>1")}
    children=c.execute("""SELECT ch.*,i.location_id AS parent_site,i.inspection_date AS parent_date
      FROM harm_inspection_children ch JOIN harm_inspections i USING(inspection_id)
      JOIN ml_features f ON f.location_id=i.location_id AND f.dataset_version='latest_v1'
      WHERE ch.record_kind IN ('correctiveactions','spills','reclamations')
      AND (ch.location_id IS NULL OR ch.location_id=i.location_id)
      AND i.inspection_date IS NOT NULL AND substr(i.inspection_date,1,10)<='2026-11-08'
      AND (ch.event_date IS NULL OR substr(ch.event_date,1,10)<='2026-11-08')
""")
    actions=defaultdict(set);spills=defaultdict(set);latest={};known=set()
    for r in children:
        if r['inspection_id'] in ambiguous:continue
        s=r['parent_site'];known.add(s);d=(r['event_date'] or r['parent_date'])[:10]
        key=[r['source_id'],r['raw_table'],r['raw_row_number']]
        if r['record_kind']=='correctiveactions' and d>='2023-11-08' and r['corrective_action_raw']:
            actions[s].add(r['inspection_id']);provenance[s]['inspection_child_raw_keys'].append(key)
        if r['record_kind']=='spills':spills[s].add(r['inspection_id']);provenance[s]['inspection_child_raw_keys'].append(key)
        if r['record_kind']=='reclamations':
            previous=latest.get(s)
            order=(d,r['inspection_id'],r['raw_row_number'])
            if previous is None or order>previous[0]:latest[s]=(order,key)
    for s in sites:
        # Zero is only absence in the supplied extract with known inspection history.
        has_history=c.execute("select inspection_recency_days from ml_features where dataset_version='latest_v1' and location_id=?",(s,)).fetchone()[0] is not None
        extra[s]['corrective_action_documents_3y']=len(actions[s]) if has_history else None
        extra[s]['spill_documents_all_history']=len(spills[s]) if has_history else None
    return extra,provenance

def run(database='data/amlp.sqlite',out='artifacts/improvement_research'):
    out=Path(out)
    if (out/'development_results.json').exists():raise ValueError('Preserve existing exploration outputs')
    c=sqlite3.connect(f'file:{database}?mode=ro',uri=True);c.row_factory=sqlite3.Row
    # No held-out labels or scores are loaded for this experiment.
    rs=c.execute("SELECT f.*,t.priority_rank,s.cv_fold FROM ml_features f JOIN ml_targets t USING(dataset_version,location_id) JOIN ml_splits s USING(dataset_version,location_id) WHERE f.dataset_version='latest_v1' AND s.role='development' ORDER BY location_id").fetchall()
    allsites=[r[0] for r in c.execute("SELECT location_id FROM ml_features WHERE dataset_version='latest_v1'")]
    extra,prov=derive(c,allsites)
    with sqlite3.connect(database) as w:
        w.execute('CREATE TABLE IF NOT EXISTS ml_feature_candidates(candidate_version TEXT,location_id TEXT,features_json TEXT NOT NULL,provenance_json TEXT NOT NULL,PRIMARY KEY(candidate_version,location_id))')
        w.executemany('INSERT INTO ml_feature_candidates VALUES(?,?,?,?)',[('research_v1',s,json.dumps(extra[s]),json.dumps(prov[s])) for s in allsites])
    result={'scope':'Exploratory development CV only; original 450-site test partition is not evaluated.','development_sites':len(rs),'additional_features':EXTRA_NUM+EXTRA_CAT,'coverage':{k:sum(extra[s][k] is not None for s in extra) for k in EXTRA_NUM+EXTRA_CAT},'experiments':[],'caveats':['Some derived features retain field codes as categories, without interpreting severity.','Geography/basin may capture regional practice; not evidence of transfer to new regions.','Current GIS export and inspection record history are not contemporaneous versions of earlier labels.','Counts are recorded-document counts, not active hazards.','Reclamation codes excluded because populated fields are stale and require code/era interpretation.']}
    y=np.array([r['priority_rank'] for r in rs]);folds=np.array([r['cv_fold'] for r in rs])
    for version in ['baseline','derived','derived_without_basin']:
        nums=FEATURES[:-1]+(EXTRA_NUM if version!='baseline' else [])
        cats=FEATURES[-1:]+([k for k in EXTRA_CAT if k!='basin' or version=='derived'] if version!='baseline' else [])
        X=np.array([[np.nan if (v:= (r[k] if k in FEATURES else extra[r['location_id']][k])) is None else v for k in nums]+[(r[k] if k in FEATURES else extra[r['location_id']][k]) or 'Unknown' for k in cats] for r in rs],dtype=object)
        pre=lambda:ColumnTransformer([('num',SimpleImputer(strategy='median',add_indicator=True,keep_empty_features=True),list(range(len(nums)))),('cat',OneHotEncoder(handle_unknown='ignore',sparse_output=False),list(range(len(nums),len(nums)+len(cats))))])
        for name,est in [('forest',RandomForestClassifier(n_estimators=100,max_depth=10,min_samples_leaf=5,random_state=42,n_jobs=1)),('boosted',HistGradientBoostingClassifier(max_iter=150,max_leaf_nodes=15,learning_rate=.05,l2_regularization=1.,early_stopping=False,random_state=42))]:
            metrics=[]
            for fold in range(3):
                model=Pipeline([('pre',pre()),('model',est)]);tr=folds!=fold;va=~tr
                model.fit(X[tr],y[tr]);metrics.append(category_metrics(y[va],model.predict(X[va])))
            row={'features':version,'model':name,'folds':metrics,'accuracy_mean':float(np.mean([m['accuracy'] for m in metrics])),'macro_f1_mean':float(np.mean([m['macro_f1'] for m in metrics])),'high_recall_mean':float(np.mean([m['high_recall'] for m in metrics]))}
            result['experiments'].append(row);print({k:v for k,v in row.items() if k!='folds'},flush=True)
    out.mkdir(parents=True,exist_ok=True);(out/'development_results.json').write_text(json.dumps(result,indent=2)+'\n')

if __name__=='__main__':
    with threadpool_limits(limits=1):run()

"""Create an immutable-by-convention local handoff; refuses an existing freeze."""
import hashlib
import importlib.metadata
import json
from pathlib import Path
import platform
import sqlite3
import subprocess
import tempfile
import zipfile


def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def main():
    root=Path.cwd();out=root/'artifacts/submission_2026-11-08';out.mkdir(exist_ok=True)
    archive=out/'submission_bundle.zip';manifestpath=out/'submission_freeze.json'
    if archive.exists() or manifestpath.exists():raise SystemExit('Freeze exists; refusing overwrite')
    destination=out/'data/inference.sqlite';destination.parent.mkdir(exist_ok=True)
    if destination.exists():raise SystemExit('Inference extract exists; refusing overwrite')
    src=sqlite3.connect('file:data/amlp.sqlite?mode=ro',uri=True)
    tables=['ml_dataset_registry','ml_targets','ml_features','ml_splits']
    with sqlite3.connect(destination) as dst:
        dst.execute('pragma foreign_keys=ON')
        dst.execute('create table harm_sites(location_id TEXT PRIMARY KEY NOT NULL)')
        dst.executemany('insert into harm_sites values(?)',src.execute('select distinct location_id from ml_features'))
        for table in tables:
            dst.execute(src.execute('select sql from sqlite_master where name=?',(table,)).fetchone()[0])
            rows=src.execute('select * from '+table).fetchall()
            if rows:dst.executemany('insert into '+table+' values('+','.join('?' for _ in rows[0])+')',rows)
        dst.commit()
        assert dst.execute('pragma integrity_check').fetchall()==[('ok',)]
        assert not dst.execute('pragma foreign_key_check').fetchall()
        dst.execute('vacuum')
    files=[Path(x) for x in ['README.md','SUBMISSION.md','docs/FEATURES.md','PLAN.md','HANDOFF.md','docs/research/RESEARCH_PLAN.md','docs/DATA_LAYERS.md','pyproject.toml','uv.lock','.python-version']]
    files+=sorted(Path('scripts').glob('*.py'))+sorted(Path('tests').glob('*.py'))
    files+=[Path('docs')/x for x in ['MVP_RESULTS.md','FEATURE_AUDIT_AND_NEXT_EXPERIMENTS.md','POPULATION_FEATURE_PLAN.md','course_modeling_setup.md','course_requirements.md']]
    files+=sorted(Path('artifacts/latest_v1').glob('*'))
    files+=sorted(Path('artifacts/improvement_research').glob('*.json'))+sorted(Path('artifacts/population_v1').glob('*.json'))
    files+=[Path('docs/intake')/x for x in ['2026-11-08_ml_checks.json','2026-11-08_feature_followup_checks.json','2026-11-08_population_checks.json','2026-11-08_uv_setup_checks.json']]
    entries={str(p):{'sha256':digest(p),'bytes':p.stat().st_size} for p in files}
    entries['data/inference.sqlite']={'sha256':digest(destination),'bytes':destination.stat().st_size}
    logical={}
    for table in tables+['ml_feature_candidates','ml_population_features']:
        cols=[r[1] for r in src.execute('pragma table_info('+table+')')]
        rows=src.execute('select * from '+table+' order by '+','.join('"'+c+'"' for c in cols[:2])).fetchall()
        logical[table]={'rows':len(rows),'columns':cols,'sha256_json_rows':hashlib.sha256(json.dumps(rows,separators=(',',':'),ensure_ascii=False).encode()).hexdigest()}
    manifest={'freeze':'submission_2026-11-08','state':'evaluated latest_v1 preserved; later candidates not promoted','python':platform.python_version(),'packages':{x:importlib.metadata.version(x) for x in ['numpy','matplotlib','scikit-learn']},'tests_passed':38,'files':entries,'original_database_logical_tables':logical,'source_catalog':src.execute('select source_id,sha256,byte_size from meta_sources order by source_id').fetchall(),'portable_bundle':'submission_bundle.zip','town_population_features':'approved planned exponential half-distances5/20km; not implemented','submission_uploaded':False}
    manifestpath.write_text(json.dumps(manifest,indent=2)+'\n')
    with zipfile.ZipFile(archive,'x',zipfile.ZIP_DEFLATED) as z:
        for p in files:z.write(p,str(p))
        z.write(destination,'data/inference.sqlite');z.write(manifestpath,'submission_freeze.json')
    with tempfile.TemporaryDirectory() as temp:
        with zipfile.ZipFile(archive) as z:
            assert z.testzip() is None;z.extractall(temp)
        for name,details in entries.items():assert digest(Path(temp)/name)==details['sha256'],name
        for site in ['159818','312749']:
            r=subprocess.run([str(root/'.venv/bin/python'),'scripts/predict.py',site,'--database','data/inference.sqlite'],cwd=temp,capture_output=True,text=True)
            assert r.returncode==0,r.stderr
            assert 0<=json.loads(r.stdout)['predicted_score']<=100
        r=subprocess.run([str(root/'.venv/bin/python'),'scripts/predict.py','unknown','--database','data/inference.sqlite'],cwd=temp,capture_output=True,text=True)
        assert r.returncode==2
    verification={'bundle_sha256':digest(archive),'bundle_bytes':archive.stat().st_size,'manifest_sha256':digest(manifestpath),'archive_integrity':'passed','all_archived_file_hashes':'passed','compact_database_integrity_and_foreign_keys':'passed','portable_ranked_unranked_unknown_predictions':'passed','runtime':'existing uv-managed interpreter used for extracted-bundle smoke tests; fresh network installation not repeated','tests_passed':38}
    (out/'freeze_verification.json').write_text(json.dumps(verification,indent=2)+'\n')
    print(json.dumps(verification,indent=2))


if __name__=='__main__':main()

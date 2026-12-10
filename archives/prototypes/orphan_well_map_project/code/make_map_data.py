"""
Prepare compact JSON for the orphan-well map.

  python make_map_data.py --features output/wells_features.csv \
      --counties counties.json --out output/
Optional: --labels sites_labels.csv (location_id, priority_rank) and
          --preds  site_predictions.csv (location_id, pred_rank, p_low, p_medium, p_high)
"""
import argparse, json
from pathlib import Path
import pandas as pd

STATUS_NAMES = {"SI": "Shut in", "PR": "Producing (status of record)", "TA": "Temporarily abandoned",
                "PA": "Plugged & abandoned (record)", "IJ": "Injecting", "AC": "Active",
                "DA": "Dry & abandoned", "WO": "Waiting on completion", "AL": "Abandoned location"}


def rnd(geom, nd=3):
    if isinstance(geom, list):
        if geom and isinstance(geom[0], (int, float)):
            return [round(geom[0], nd), round(geom[1], nd)]
        return [rnd(g, nd) for g in geom]
    return geom


def main(a):
    w = pd.read_csv(a.features, dtype={"api10": str, "location_id": "Int64"})
    if a.labels:
        lab = pd.read_csv(a.labels, dtype={"location_id": "Int64"})
        w = w.merge(lab[["location_id", "priority_rank"]], on="location_id", how="left")
    if a.preds:
        pr = pd.read_csv(a.preds, dtype={"location_id": "Int64"})
        w = w.merge(pr, on="location_id", how="left")

    def f(x, nd=1):
        return None if pd.isna(x) else round(float(x), nd)

    rows = []
    for r in w.itertuples():
        api = r.api10
        rows.append({
            "api": f"{api[:2]}-{api[2:5]}-{api[5:]}",
            "name": r.well_name if isinstance(r.well_name, str) else "",
            "lat": round(r.latitude, 5), "lon": round(r.longitude, 5),
            "county": (r.county or "").title() if isinstance(r.county, str) else "",
            "op": r.operator if isinstance(r.operator, str) else "",
            "st": r.ecmc_status if isinstance(r.ecmc_status, str) else "",
            "cls": r.well_class if isinstance(r.well_class, str) else "",
            "loc": None if pd.isna(r.location_id) else int(r.location_id),
            "nIns": int(r.n_inspections), "lastIns": f(r.years_since_last_insp),
            "yrsSt": f(r.years_in_status),
            "nCA": int(r.n_corrective_docs), "nEnv": int(r.n_environmental_docs),
            "nSp": int(r.n_spill_insp_docs), "nBr": int(r.n_bradenhead_docs),
            "nMit": int(r.n_mit), "nStorm": int(r.n_stormwater_docs),
            "kwLeak": int(r.kw_leak), "kwVent": int(r.kw_vent),
            "muni": bool(r.in_municipality),
            "url": f"https://ecmc.state.co.us/cogisdb/Facility/FacilityDetail?api={api[2:]}",
            **({"rank": r.priority_rank if isinstance(r.priority_rank, str) else None} if a.labels else {}),
            **({"pred": r.pred_rank if isinstance(r.pred_rank, str) else None,
                "pH": f(r.p_high, 2)} if a.preds else {}),
        })
    out = Path(a.out)
    (out / "map_wells.json").write_text(json.dumps(rows, separators=(",", ":")))

    gj = json.loads(Path(a.counties).read_text())
    feats = [{"type": "Feature", "properties": {"name": ft["properties"]["NAME"]},
              "geometry": {"type": ft["geometry"]["type"], "coordinates": rnd(ft["geometry"]["coordinates"])}}
             for ft in gj["features"] if ft["properties"].get("STATE") == "08"]
    nb = [{"type": "Feature", "properties": {},
           "geometry": {"type": ft["geometry"]["type"], "coordinates": rnd(ft["geometry"]["coordinates"], 2)}}
          for ft in gj["features"] if ft["properties"].get("STATE") in ("20", "31", "56", "49", "35", "40", "04")]
    (out / "nb_counties.json").write_text(json.dumps({"type": "FeatureCollection", "features": nb}, separators=(",", ":")))
    (out / "co_counties.json").write_text(json.dumps({"type": "FeatureCollection", "features": feats},
                                                     separators=(",", ":")))
    print(len(rows), "wells;", len(feats), "counties")


def make_sites(table="output/site_model_table.csv", preds="output/site_predictions.csv",
               out="output/map_sites.json"):
    """Site-level points: every ranked OWP site with coordinates, official rank and out-of-fold prediction."""
    t = pd.read_csv(table).merge(pd.read_csv(preds), on="location_id", how="left")
    work_file = Path("data/site_work_fy25.csv")
    work = {}
    if work_file.exists():
        wk = pd.read_csv(work_file)
        for lid, g in wk.groupby("location_id"):
            work[int(lid)] = [{"codes": c if isinstance(c, str) else "", "task": t, "proj": pj,
                               "com": cm if isinstance(cm, str) else ""}
                              for c, t, pj, cm in zip(g.work_codes, g.task_status, g.project, g.comments)]
    ap_file = Path(out).with_name("site_apis.csv")
    t["apis"] = t["location_id"].map(pd.read_csv(ap_file).set_index("location_id")["apis"]) if ap_file.exists() else ""
    t = t[t["lat"].notna() & t["lat"].between(36.9, 41.1) & t["lon"].between(-109.1, -102.0)]
    nz = lambda x, nd=1: None if pd.isna(x) else round(float(x), nd)
    rows = [{
        "api": f"Location {int(r.location_id)}", "loc": int(r.location_id),
        "name": str(r.operator).rsplit(" - ", 1)[0].title(), "op": str(r.operator),
        "lat": round(r.lat, 5), "lon": round(r.lon, 5), "county": r.county,
        "basin": r.basin, "remaining": int(r.remaining_wells_to_plug), "siteSt": r.site_status,
        "nIns": int(r.n_inspections), "lastIns": nz(r.years_since_last_insp),
        "nCA": int(r.n_corrective_docs), "nEnv": int(r.n_environmental_docs), "nSp": int(r.n_spill_docs),
        "nBr": int(r.n_bradenhead_docs), "nMit": int(r.n_mit), "nStorm": int(r.n_stormwater_docs),
        "kwLeak": int(r.kw_leak), "kwVent": int(r.kw_vent), "muni": bool(r.in_municipality),
        "kmCity": nz(r.km_to_nearest_city, 0), "nWells": int(r.n_wells_seen),
        "rank": r.priority_rank, "pred": r.pred_rank if isinstance(r.pred_rank, str) else None,
        "pL": nz(r.p_low, 2), "pM": nz(r.p_medium, 2), "pH": nz(r.p_high, 2), "url": None,
        "apis": r.apis.split(";") if isinstance(r.apis, str) else [],
        "work": work.get(int(r.location_id), []),
    } for r in t.itertuples()]
    Path(out).write_text(json.dumps(rows, separators=(",", ":")))
    print(len(rows), "sites")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--features", default="output/wells_features.csv")
    ap.add_argument("--counties", default="data/counties.json")
    ap.add_argument("--labels"); ap.add_argument("--preds")
    ap.add_argument("--out", default="output")
    a = ap.parse_args()
    main(a)
    if a.preds:
        make_sites(preds=a.preds, out=str(Path(a.out) / "map_sites.json"))

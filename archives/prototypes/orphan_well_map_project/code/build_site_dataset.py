"""
Build the site-level modeling table: one row per Location ID in Colorado's
Annual Orphaned Site List (Table 4, as of July 1, 2025), features from ECMC
records dated strictly before the snapshot.

Join path (verified):  Table 4 Location ID == BasicInfo.LocationId
                       -> inspection DocNum -> child tables (CorrectiveActions, Spills, ...)
                       -> WellInfo (DocNum -> API) -> Well_Status / MIT

  python build_site_dataset.py --data DIR --labels data/sites_labels.csv \
      --usgs-wells output/wells_features.csv --out output/site_model_table.csv
"""
import argparse, re
from pathlib import Path
import numpy as np
import pandas as pd

KEYWORDS = {
    "kw_leak": r"\bleak", "kw_vent": r"\bvent(?:ing|ed)?\b", "kw_bubbl": r"bubbl",
    "kw_odor": r"\bodor|\bsmell", "kw_stain": r"stain", "kw_pressure": r"pressure",
    "kw_equipment": r"equipment|tank|separator|flowline|pump ?jack",
    "kw_stormwater": r"storm ?water|erosion|bmp", "kw_weed": r"weed",
    "kw_wildlife": r"wildlife|livestock|cattle|vegetation",
}
# Population/urbanization proxy: distance to the nearest of these Colorado cities.
CITIES = {"Denver": (39.739, -104.990), "Colorado Springs": (38.834, -104.821),
          "Aurora": (39.729, -104.832), "Fort Collins": (40.585, -105.084),
          "Lakewood": (39.705, -105.081), "Thornton": (39.868, -104.972),
          "Greeley": (40.423, -104.709), "Pueblo": (38.254, -104.609),
          "Boulder": (40.015, -105.270), "Longmont": (40.167, -105.102),
          "Loveland": (40.398, -105.075), "Grand Junction": (39.064, -108.551),
          "Brighton": (39.985, -104.821), "Durango": (37.275, -107.880)}


def api10(c, s):
    c = pd.to_numeric(c, errors="coerce"); s = pd.to_numeric(s, errors="coerce")
    out = pd.Series(pd.NA, index=c.index, dtype="string"); m = c.notna() & s.notna()
    out[m] = "05" + c[m].astype(int).astype(str).str.zfill(3) + s[m].astype(int).astype(str).str.zfill(5)
    return out


def dt(x):
    return pd.to_datetime(x, errors="coerce", format="mixed")


def haversine_km(lat, lon, lat2, lon2):
    p = np.pi / 180
    a = np.sin((lat2 - lat) * p / 2) ** 2 + np.cos(lat * p) * np.cos(lat2 * p) * np.sin((lon2 - lon) * p / 2) ** 2
    return 12742 * np.arcsin(np.sqrt(a))


def main(a):
    data = Path(a.data)
    lab = pd.read_csv(a.labels)
    cutoff = pd.Timestamp(lab["snapshot_date"].iloc[0])
    print("Label snapshot / feature cutoff:", cutoff.date())
    L = set(lab["location_id"])

    # ---- inspections at each labeled location (pre-cutoff) ----
    bi = pd.read_csv(data / "BasicInfo.csv", dtype=str, usecols=["DocNum", "LocationId", "InspectionDate"])
    bi["location_id"] = pd.to_numeric(bi["LocationId"], errors="coerce")
    bi["date"] = dt(bi["InspectionDate"])
    bi = bi[bi["location_id"].isin(L) & (bi["date"] < cutoff)].drop_duplicates("DocNum")
    doc2loc = bi[["DocNum", "location_id"]]
    docs = set(doc2loc["DocNum"])
    g = bi.groupby("location_id")
    F = pd.DataFrame({"n_inspections": g["DocNum"].nunique(),
                      "first_insp": g["date"].min(), "last_insp": g["date"].max()})
    F["years_since_last_insp"] = (cutoff - F["last_insp"]).dt.days / 365.25
    F["years_since_first_insp"] = (cutoff - F["first_insp"]).dt.days / 365.25
    F["n_insp_last3y"] = bi[bi["date"] >= cutoff - pd.DateOffset(years=3)].groupby("location_id")["DocNum"].nunique()
    F = F.drop(columns=["first_insp", "last_insp"])

    # ---- child tables ----
    texts = []

    def child(name, cols, prefix, text_cols=(), extra=None):
        nonlocal F
        parts = [ch[ch["DocNum"].isin(docs)] for ch in
                 pd.read_csv(data / name, dtype=str, usecols=cols, chunksize=500_000)]
        df = pd.concat(parts).merge(doc2loc, on="DocNum")
        for c in text_cols:
            texts.append(df[["location_id", c]].rename(columns={c: "txt"}))
        F = F.join(df.groupby("location_id")["DocNum"].nunique().rename(f"n_{prefix}_docs"))
        if extra:
            extra(df)
        return df

    def ca_types(df):
        nonlocal F
        t = df["Type"].astype(str).str.strip().str.upper()
        top = t.value_counts().head(8).index
        ct = pd.crosstab(df["location_id"], t)[top]
        ct.columns = ["ca_" + re.sub(r"\W+", "_", c.lower()).strip("_") for c in ct.columns]
        F = F.join(ct)
        F = F.join(df.groupby("location_id").size().rename("n_corrective_items"))

    child("CorrectiveActions.csv", ["DocNum", "Type", "Comments"], "corrective", ["Comments"], ca_types)
    child("Environmental.csv", ["DocNum", "Comments"], "environmental", ["Comments"])
    child("Spills.csv", ["DocNum", "Description"], "spill", ["Description"])
    child("Bradenheads.csv", ["DocNum", "Comments"], "bradenhead", ["Comments"])
    child("StormWaters.csv", ["DocNum", "Comments"], "stormwater", ["Comments"])
    child("TankBerms.csv", ["DocNum", "TankComments"], "tankberm", ["TankComments"])
    child("Pits.csv", ["DocNum", "Comments"], "pit", ["Comments"])
    child("Complaints.csv", ["DocNum", "Comments"], "complaint", ["Comments"])
    child("WellIdles.csv", ["DocNum", "Comments"], "idle", ["Comments"])
    child("Reclamations.csv", ["DocNum"], "reclamation")
    child("Locations.csv", ["DocNum", "Comment"], "location_item", ["Comment"])

    txt = pd.concat(texts).dropna().groupby("location_id")["txt"].apply(lambda s: " ".join(s).lower())
    F = F.join(pd.DataFrame({k: txt.str.count(p) for k, p in KEYWORDS.items()}))

    # ---- wells at the site ----
    wi = pd.read_csv(data / "WellInfo.csv", dtype=str, usecols=["DocNum", "ApiCountyCode", "ApiSeqNum"])
    wi = wi[wi["DocNum"].isin(docs)]
    wi["api10"] = api10(wi["ApiCountyCode"], wi["ApiSeqNum"])
    loc_api = wi.merge(doc2loc, on="DocNum")[["location_id", "api10"]].dropna().drop_duplicates()
    F = F.join(loc_api.groupby("location_id")["api10"].nunique().rename("n_wells_seen"))

    ws = pd.read_excel(data / "dailyActivityDashboard.xlsx", sheet_name="Well_Status")
    ws["api10"] = api10(ws["API County Code"], ws["API Sequence Number"])
    ws = ws.drop_duplicates("api10")
    ws["status_date"] = dt(ws["Status_Date"])
    ws["muni"] = ~ws["Municipality"].astype(str).str.strip().str.upper().isin(["(N/A)", "N/A", "", "NAN"])
    lw = loc_api.merge(ws[["api10", "Status", "status_date", "well_class", "Lat", "Long", "muni"]], on="api10")
    lw["well_class"] = lw["well_class"].astype(str).str.strip()
    # status *as of cutoff* is unknown for statuses changed afterwards -> drop those (leakage guard)
    lw.loc[lw["status_date"] >= cutoff, ["Status"]] = "CHANGED_AFTER_CUTOFF"
    lw["years_in_status"] = ((cutoff - lw["status_date"]).dt.days / 365.25).where(lw["status_date"] < cutoff)
    for v in ["SI", "PR", "TA", "PA", "IJ", "AL"]:
        lw[f"wells_status_{v}"] = (lw["Status"] == v).astype(int)
    for v in ["GW", "OW", "DA", "ERIW", "DSPW", "CBM"]:
        lw[f"wells_class_{v}"] = (lw["well_class"] == v).astype(int)
    agg = {c: "sum" for c in lw.columns if c.startswith(("wells_status_", "wells_class_"))}
    agg.update({"years_in_status": "max", "Lat": "mean", "Long": "mean", "muni": "max"})
    F = F.join(lw.groupby("location_id").agg(agg).rename(columns={
        "years_in_status": "max_years_in_status", "Lat": "lat", "Long": "lon", "muni": "in_municipality"}))

    # coordinates fallback: DAD inspection_Data has Location ID + lat/long
    insp = pd.read_excel(data / "dailyActivityDashboard.xlsx", sheet_name="inspection_Data",
                         usecols=["Location ID", "lat", "long"])
    ic = insp.groupby("Location ID")[["lat", "long"]].mean()
    F = F.reindex(sorted(L))
    F.index.name = "location_id"
    F["lat"] = F["lat"].fillna(ic["lat"].reindex(F.index))
    F["lon"] = F["lon"].fillna(ic["long"].reindex(F.index))

    # ---- MIT ----
    mit = pd.read_excel(data / "MIT.xlsx", usecols=["ApiCountyCode", "ApiSequenceNumber", "TestDate",
                                                    "TestType", "LossGain"])
    mit["api10"] = api10(mit["ApiCountyCode"], mit["ApiSequenceNumber"])
    mit = mit[dt(mit["TestDate"]) < cutoff].merge(loc_api, on="api10")
    mit["LossGain"] = pd.to_numeric(mit["LossGain"], errors="coerce").abs()
    mg = mit.groupby("location_id")
    F = F.join(pd.DataFrame({"n_mit": mg.size(), "mit_max_lossgain": mg["LossGain"].max(),
                             "n_mit_repair": mit[mit["TestType"].str.contains("REPAIR", na=False)]
                             .groupby("location_id").size()}))

    # ---- urbanization proxy ----
    d = np.column_stack([haversine_km(F["lat"], F["lon"], la, lo) for la, lo in CITIES.values()])
    F["km_to_nearest_city"] = np.nanmin(d, axis=1)
    F.loc[F["lat"].isna(), "km_to_nearest_city"] = np.nan

    # ---- label-table fields known at ranking time (site_status excluded: may follow from rank) ----
    out = lab.set_index("location_id")[["priority_rank", "remaining_wells_to_plug", "basin", "county",
                                        "site_status", "operator"]].join(F)
    usgs = pd.read_csv(a.usgs_wells, usecols=["location_id"]).dropna()
    out["in_usgs_orphan_cohort"] = out.index.isin(set(usgs["location_id"].astype(int)))
    out["has_ecmc_records"] = out["n_inspections"].notna()
    zero = [c for c in out.columns if c.startswith(("n_", "kw_", "ca_", "wells_"))]
    out[zero] = out[zero].fillna(0)
    out["in_municipality"] = out["in_municipality"].fillna(False).astype(int)
    out.reset_index().to_csv(a.out, index=False)
    print(f"{len(out):,} labeled sites; {int(out['has_ecmc_records'].sum()):,} with pre-snapshot ECMC inspections; "
          f"{int(out['in_usgs_orphan_cohort'].sum()):,} in USGS orphan cohort; coords for {out['lat'].notna().sum():,}")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", default="data")
    ap.add_argument("--labels", default="data/sites_labels.csv")
    ap.add_argument("--usgs-wells", default="output/wells_features.csv")
    ap.add_argument("--out", default="output/site_model_table.csv")
    main(ap.parse_args())

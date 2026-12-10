"""
Build well-level and site-level feature tables for the Colorado orphan-well cohort.

Inputs (extracted from the handoff ZIPs into DATA_DIR):
  US_orphaned_wells_2026.csv, dailyActivityDashboard.xlsx, MIT.xlsx,
  WellInfo.csv, BasicInfo.csv, CorrectiveActions.csv, Environmental.csv,
  Spills.csv, Bradenheads.csv, StormWaters.csv, TankBerms.csv

Outputs (OUT_DIR):
  wells_features.csv   one row per orphan well (api10)
  sites_features.csv   one row per ECMC LocationId (aggregated from wells)

Leakage control: every dated record is filtered to < CUTOFF. Set CUTOFF to the
snapshot date of the Priority Rank list you train on (e.g. 2024-07-01 for the
FY2024 OWP annual report's Table 4).

Usage:
  python build_features.py --data DIR --usgs PATH --out DIR --cutoff 2024-07-01
"""
import argparse
import re
from pathlib import Path

import numpy as np
import pandas as pd

KEYWORDS = {
    "kw_leak": r"\bleak",
    "kw_vent": r"\bvent(?:ing|ed)?\b",
    "kw_bubbl": r"bubbl",
    "kw_odor": r"\bodor|\bsmell",
    "kw_stain": r"stain",
    "kw_pressure": r"pressure",
    "kw_equipment": r"equipment|tank|separator|flowline|pump ?jack",
    "kw_stormwater": r"storm ?water|erosion|bmp",
}


def api10(county, seq):
    c = pd.to_numeric(county, errors="coerce")
    s = pd.to_numeric(seq, errors="coerce")
    out = pd.Series(pd.NA, index=c.index, dtype="string")
    m = c.notna() & s.notna()
    out[m] = "05" + c[m].astype(int).astype(str).str.zfill(3) + s[m].astype(int).astype(str).str.zfill(5)
    return out


def dt(x):
    return pd.to_datetime(x, errors="coerce", format="mixed")


def main(data, usgs_path, out, cutoff):
    data, out = Path(data), Path(out)
    out.mkdir(parents=True, exist_ok=True)
    cutoff = pd.Timestamp(cutoff)

    # ---------------- USGS cohort ----------------
    usgs = pd.read_csv(usgs_path, dtype=str, low_memory=False)
    co = usgs[usgs["state"].str.upper() == "COLORADO"].copy()
    co["api10"] = co["primary_identifier"].str.replace(r"\D", "", regex=True).str[:10]
    co = co.drop_duplicates("api10")
    wells = co[["api10", "primary_identifier", "county", "well_name", "type", "status",
                "latitude", "longitude"]].rename(columns={
        "county": "usgs_county", "type": "usgs_type", "status": "usgs_status"})
    wells["latitude"] = pd.to_numeric(wells["latitude"], errors="coerce")
    wells["longitude"] = pd.to_numeric(wells["longitude"], errors="coerce")
    apis = set(wells["api10"])
    print(f"USGS Colorado orphan wells: {len(apis):,}")

    # ---------------- ECMC Well_Status ----------------
    xl = data / "dailyActivityDashboard.xlsx"
    ws = pd.read_excel(xl, sheet_name="Well_Status")
    ws["api10"] = api10(ws["API County Code"], ws["API Sequence Number"])
    ws = ws[ws["api10"].isin(apis)].drop_duplicates("api10")
    ws = ws.rename(columns={"Status": "ecmc_status", "Status_Date": "ecmc_status_date",
                            "well_class": "well_class", "Facility ID": "facility_id",
                            "Operator": "operator", "Municipality": "municipality",
                            "County": "county", "Lat": "ecmc_lat", "Long": "ecmc_lon"})
    ws["ecmc_status_date"] = dt(ws["ecmc_status_date"])
    wells = wells.merge(ws[["api10", "ecmc_status", "ecmc_status_date", "well_class",
                            "facility_id", "operator", "municipality", "county",
                            "ecmc_lat", "ecmc_lon"]], on="api10", how="left")
    wells["well_class"] = wells["well_class"].astype("string").str.strip()
    wells["in_municipality"] = wells["municipality"].notna() & (
        ~wells["municipality"].astype(str).str.strip().str.upper().isin(["UNINCORPORATED", "(N/A)", "N/A", ""]))
    wells["latitude"] = wells["latitude"].fillna(wells["ecmc_lat"])
    wells["longitude"] = wells["longitude"].fillna(wells["ecmc_lon"])
    # years the well has sat in its current status (as of cutoff)
    sd = wells["ecmc_status_date"].where(wells["ecmc_status_date"] < cutoff)
    wells["years_in_status"] = (cutoff - sd).dt.days / 365.25
    print(f"Matched to Well_Status: {wells['ecmc_status'].notna().sum():,}")

    # ---------------- Inspections ----------------
    wi = pd.read_csv(data / "WellInfo.csv", dtype=str,
                     usecols=["DocNum", "ApiCountyCode", "ApiSeqNum", "InspStatus", "InspDate"])
    wi["api10"] = api10(wi["ApiCountyCode"], wi["ApiSeqNum"])
    wi = wi[wi["api10"].isin(apis)].copy()
    wi["InspDate"] = dt(wi["InspDate"])
    wi_all = wi.copy()                       # undated-filtered copy for site mapping
    wi = wi[wi["InspDate"] < cutoff]
    doc2api = wi[["DocNum", "api10"]].drop_duplicates()
    docs = set(doc2api["DocNum"])

    g = wi.groupby("api10")
    insp = pd.DataFrame({
        "n_inspections": g["DocNum"].nunique(),
        "first_insp": g["InspDate"].min(),
        "last_insp": g["InspDate"].max(),
    })
    insp["years_since_last_insp"] = (cutoff - insp["last_insp"]).dt.days / 365.25
    insp["insp_span_years"] = (insp["last_insp"] - insp["first_insp"]).dt.days / 365.25
    insp["insp_per_year"] = insp["n_inspections"] / insp["insp_span_years"].clip(lower=1)
    insp["n_insp_last3y"] = wi[wi["InspDate"] >= cutoff - pd.DateOffset(years=3)] \
        .groupby("api10")["DocNum"].nunique()
    wells = wells.merge(insp.reset_index(), on="api10", how="left")

    # LocationId (site) for each well: most frequent LocationId across ALL its
    # inspection docs (site identity is static, so no leakage from using all dates).
    bi = pd.read_csv(data / "BasicInfo.csv", dtype=str, usecols=["DocNum", "LocationId"])
    loc = wi_all[["DocNum", "api10"]].merge(bi, on="DocNum", how="left").dropna(subset=["LocationId"])
    loc_mode = loc.groupby("api10")["LocationId"].agg(lambda s: s.value_counts().index[0])
    loc_n = loc.groupby("api10")["LocationId"].nunique()
    wells = wells.merge(loc_mode.rename("location_id").reset_index(), on="api10", how="left")
    wells = wells.merge(loc_n.rename("n_location_ids").reset_index(), on="api10", how="left")

    # ---------------- Child inspection tables ----------------
    text_parts = []

    def child(name, cols, prefix, text_cols=()):
        nonlocal wells
        frames = []
        for ch in pd.read_csv(data / name, dtype=str, usecols=cols, chunksize=500_000):
            frames.append(ch[ch["DocNum"].isin(docs)])
        df = pd.concat(frames)
        df = df.merge(doc2api, on="DocNum")
        for c in text_cols:
            text_parts.append(df[["api10", c]].rename(columns={c: "txt"}))
        agg = df.groupby("api10").agg(**{f"n_{prefix}": ("DocNum", "size"),
                                         f"n_{prefix}_docs": ("DocNum", "nunique")})
        wells = wells.merge(agg.reset_index(), on="api10", how="left")
        return df

    ca = child("CorrectiveActions.csv", ["DocNum", "Type", "Comments", "CorrAct"], "corrective",
               ["Comments", "CorrAct"])
    child("Environmental.csv", ["DocNum", "Type", "Comments"], "environmental", ["Comments"])
    child("Spills.csv", ["DocNum", "Description", "SpillAmount"], "spill_insp", ["Description"])
    child("Bradenheads.csv", ["DocNum", "Comments"], "bradenhead", ["Comments"])
    child("StormWaters.csv", ["DocNum", "Comments"], "stormwater", ["Comments"])
    child("TankBerms.csv", ["DocNum", "TankComments"], "tankberm", ["TankComments"])

    # corrective-action types (top types as counts)
    ca["Type"] = ca["Type"].astype(str).str.strip().str.upper()
    top_types = ca["Type"].value_counts().head(6).index
    ct = pd.crosstab(ca["api10"], ca["Type"])[top_types]
    ct.columns = ["ca_type_" + re.sub(r"\W+", "_", c.lower()).strip("_") for c in ct.columns]
    wells = wells.merge(ct.reset_index(), on="api10", how="left")

    # keyword flags from inspection narrative text
    txt = pd.concat(text_parts).dropna()
    txt = txt.groupby("api10")["txt"].apply(lambda s: " ".join(s).lower())
    kw = pd.DataFrame({k: txt.str.count(p) for k, p in KEYWORDS.items()})
    wells = wells.merge(kw.reset_index(), on="api10", how="left")

    # ---------------- MIT ----------------
    mit = pd.read_excel(data / "MIT.xlsx", usecols=["ApiCountyCode", "ApiSequenceNumber",
                                                    "TestDate", "TestType", "LossGain"])
    mit["api10"] = api10(mit["ApiCountyCode"], mit["ApiSequenceNumber"])
    mit["TestDate"] = dt(mit["TestDate"])
    mit = mit[mit["api10"].isin(apis) & (mit["TestDate"] < cutoff)]
    mit["LossGain"] = pd.to_numeric(mit["LossGain"], errors="coerce").abs()
    mg = mit.groupby("api10")
    m = pd.DataFrame({
        "n_mit": mg.size(),
        "mit_max_lossgain": mg["LossGain"].max(),
        "n_mit_repair_verif": mit[mit["TestType"].str.contains("REPAIR", na=False)].groupby("api10").size(),
        "years_since_last_mit": (cutoff - mg["TestDate"].max()).dt.days / 365.25,
    })
    wells = wells.merge(m.reset_index(), on="api10", how="left")

    # ---------------- DAD: NOAVs, reported spills, notifications ----------------
    noav = pd.read_excel(xl, sheet_name="NOAV", usecols=["API County Code", "API Sequence Number",
                                                         "NOAV Issue Date"])
    noav["api10"] = api10(noav["API County Code"], noav["API Sequence Number"])
    noav = noav[noav["api10"].isin(apis) & (dt(noav["NOAV Issue Date"]) < cutoff)]
    wells = wells.merge(noav.groupby("api10").size().rename("n_noav").reset_index(), on="api10", how="left")

    sp = pd.read_excel(xl, sheet_name="Spills", usecols=["API", "Facility ID", "Groundwater Impact",
                                                         "Surface Water Impact", "Incident Date"])
    sp = sp[dt(sp["Incident Date"]) < cutoff]
    a = sp["API"].astype(str).str.extract(r"(\d{3})-(\d{5})")
    sp["api10"] = ("05" + a[0] + a[1]).where(a[0].notna())
    sp = sp[sp["api10"].isin(apis)]
    yes = lambda s: s.astype(str).str.upper().str.startswith(("Y", "T"))
    spa = sp.assign(gw=yes(sp["Groundwater Impact"]), sw=yes(sp["Surface Water Impact"])) \
        .groupby("api10").agg(n_spill_reports=("api10", "size"), n_spill_gw_impact=("gw", "sum"),
                              n_spill_sw_impact=("sw", "sum"))
    wells = wells.merge(spa.reset_index(), on="api10", how="left")

    # ---------------- Fill & save ----------------
    count_cols = [c for c in wells.columns if c.startswith(("n_", "kw_", "ca_type_"))
                  and c != "n_location_ids"]
    wells[count_cols] = wells[count_cols].fillna(0)
    wells["has_inspection"] = wells["n_inspections"] > 0
    wells.to_csv(out / "wells_features.csv", index=False)
    print(f"Wells with inspections before {cutoff.date()}: {int(wells['has_inspection'].sum()):,}")
    print(f"Wells with a LocationId: {wells['location_id'].notna().sum():,} "
          f"-> {wells['location_id'].nunique():,} sites")

    # ---------------- Site-level aggregation ----------------
    s = wells.dropna(subset=["location_id"]).copy()
    for c in ["well_class", "ecmc_status"]:
        for v in s[c].dropna().value_counts().head(6).index:
            s[f"{c}_{v}"] = (s[c] == v).fillna(False).astype(int)
    onehots = [c for c in s.columns if c.startswith(("well_class_", "ecmc_status_"))
               and c != "ecmc_status_date"]
    agg = {c: "sum" for c in count_cols + onehots}
    agg.update({"api10": "nunique", "latitude": "mean", "longitude": "mean",
                "years_in_status": "max", "years_since_last_insp": "min",
                "insp_span_years": "max", "insp_per_year": "mean",
                "mit_max_lossgain": "max", "years_since_last_mit": "min",
                "in_municipality": "max", "county": "first", "operator": "first"})
    sites = s.groupby("location_id").agg(agg).rename(columns={"api10": "n_orphan_wells"})
    sites["apis"] = s.groupby("location_id")["api10"].apply(lambda x: ";".join(sorted(x)))
    sites.reset_index().to_csv(out / "sites_features.csv", index=False)
    print(f"Saved {len(wells):,} wells and {len(sites):,} sites to {out}")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", default="data")
    ap.add_argument("--usgs", default="data/US_orphaned_wells_2026.csv")
    ap.add_argument("--out", default="output")
    ap.add_argument("--cutoff", default="2024-07-01")
    a = ap.parse_args()
    main(a.data, a.usgs, a.out, a.cutoff)

"""Build the site-level dataset for the Colorado Orphan Well Explorer.

Reads the original project inputs (USGS 2026 orphaned-well CSV and the ECMC
downloads) and writes:

    data/sites.json  one record per orphaned site (ECMC Location ID)
    data/wells.csv   one row per orphaned well, with its site ID

Usage:
    python prepare_data.py path/to/original_inputs

Join logic
----------
* Colorado wells come from the USGS file (state == "Colorado").
* Each well's site is the number in USGS `secondary_identifier` ("OWPSite:NNNNNN"),
  which matches the ECMC inspection Location ID.
* API10 = first 10 digits of the USGS API, or "05" + 3-digit county + 5-digit
  sequence in ECMC tables.
* Inspection documents (DocNum) are linked to wells through WellInfo.csv; the
  child tables (corrective actions, spills, environmental, Bradenhead,
  stormwater, complaints) are linked through DocNum.

Counts are "number of inspection documents with at least one record in that
table". A record is not necessarily an adverse finding; read the text.
"""
import json
import re
import sys
import zipfile
from pathlib import Path

import pandas as pd

TEXT_LEN = 220          # characters kept from each event comment
EVENTS_PER_SITE = 6     # most recent event notes kept per site

EVENT_TABLES = {
    "Corrective action": ("CorrectiveActions.csv", ["Comments", "CorrAct"]),
    "Spill": ("Spills.csv", ["Description", "SpillLocation", "CorrAct"]),
    "Environmental": ("Environmental.csv", ["Description", "Comments", "CorrAct"]),
    "Bradenhead": ("Bradenheads.csv", ["Comments", "CorrAct"]),
    "Stormwater issue": ("StormWaters.csv", ["StormWaterComments", "Comments", "CorrAct"]),
    "Complaint": ("Complaints.csv", ["Comments"]),
}
COUNT_KEY = {
    "Corrective action": "corrective_actions",
    "Spill": "spills",
    "Environmental": "environmental",
    "Bradenhead": "bradenhead",
    "Stormwater issue": "stormwater_issues",
    "Complaint": "complaints",
}


def api10(county, seq):
    return "05" + county.astype(str).str.strip().str.zfill(3) + seq.astype(str).str.strip().str.zfill(5)


def clean(s):
    s = re.sub(r"\s+", " ", str(s)).strip()
    return s[:TEXT_LEN] + ("…" if len(s) > TEXT_LEN else "")


def txt(v):
    """String value or None (handles NaN)."""
    return None if pd.isna(v) or not str(v).strip() else str(v).strip()


def iso(d):
    return None if pd.isna(d) else pd.Timestamp(d).strftime("%Y-%m-%d")


def main(src: Path, out: Path):
    out.mkdir(parents=True, exist_ok=True)

    # ---- USGS wells -------------------------------------------------------
    u = pd.read_csv(src / "US_orphaned_wells_2026.csv", dtype=str, low_memory=False)
    w = u[u["state"] == "Colorado"].copy()
    w["api10"] = w["primary_identifier"].str[:10]
    w["site_id"] = w["secondary_identifier"].str.extract(r"OWPSite:(\d+)")[0]
    w["lat"] = w["latitude"].astype(float)
    w["lon"] = w["longitude"].astype(float)
    print(f"USGS Colorado wells: {len(w)}  sites: {w.site_id.nunique()}")

    # ---- ECMC well status (DAD export) ------------------------------------
    st = pd.read_excel(zipfile.ZipFile(src / "DAD_Export.zip").open("dailyActivityDashboard.xlsx"),
                       sheet_name="Well_Status", dtype=str)
    st["api10"] = api10(st["API County Code"], st["API Sequence Number"])
    # ECMC well name + number (the USGS name column has some Excel-mangled
    # values such as "1-Jan" for well "1-1", so ECMC is preferred).
    st["ecmc_name"] = (st["Well Name"].fillna("").str.strip() + " " + st["Well Number"].fillna("").str.strip()).str.strip()
    st = st.drop_duplicates("api10")[["api10", "Status", "Status_Date", "Operator", "well_class", "Scout Card", "ecmc_name"]]
    st.columns = ["api10", "ecmc_status", "status_date", "last_operator", "well_class", "scout_card", "ecmc_name"]
    w = w.merge(st, on="api10", how="left")
    w["well_name"] = w["ecmc_name"].where(w["ecmc_name"].fillna("").str.len() > 0, w["well_name"])
    print(f"Matched to ECMC well status: {w.ecmc_status.notna().sum()}")

    # ---- Inspections ------------------------------------------------------
    z = zipfile.ZipFile(src / "Inspections_csv.zip")
    rd = lambda f, cols: pd.read_csv(z.open(f), dtype=str, encoding="latin1", usecols=cols, low_memory=False)
    wi = rd("WellInfo.csv", ["DocNum", "ApiCountyCode", "ApiSeqNum", "InspDate", "InspStatus"])
    wi["api10"] = api10(wi["ApiCountyCode"], wi["ApiSeqNum"])
    wi = wi[wi.api10.isin(w.api10)].merge(w[["api10", "site_id"]], on="api10")
    wi["date"] = pd.to_datetime(wi["InspDate"], errors="coerce")
    docs = wi.drop_duplicates(["site_id", "DocNum"])[["site_id", "DocNum", "date"]]
    print(f"Wells with inspection history: {wi.api10.nunique()}  inspection documents: {wi.DocNum.nunique()}")

    bi = rd("BasicInfo.csv", ["DocNum", "LocationId", "FieldName"])
    bi = bi[bi.DocNum.isin(docs.DocNum)]
    field = (docs.merge(bi, on="DocNum").dropna(subset=["FieldName"])
             .groupby("site_id")["FieldName"].agg(lambda s: s.str.strip().mode().iat[0]))

    site_counts = {}
    events = []
    for label, (fname, cols) in EVENT_TABLES.items():
        extra = ["Status", "BmpStatus"] if fname == "StormWaters.csv" else []
        t = rd(fname, ["DocNum", "InspDate"] + cols + extra)
        if extra:
            # Keep only stormwater rows flagged unsatisfactory/violation, failed or
            # inadequate BMPs, or with a corrective action; most rows are routine passes.
            t = t[t.Status.isin(["U", "V"]) | t.BmpStatus.isin(["F", "I"]) | t.CorrAct.notna()]
        t = t.merge(docs[["site_id", "DocNum"]], on="DocNum")
        t["date"] = pd.to_datetime(t["InspDate"], errors="coerce")
        site_counts[COUNT_KEY[label]] = t.groupby("site_id")["DocNum"].nunique()
        t["text"] = t[cols].fillna("").astype(str).apply(
            lambda r: " | ".join(clean(v) for v in r if v.strip() and v.strip().lower() != "nan"), axis=1)
        t = t[t.text.str.len() > 0].drop_duplicates(["site_id", "DocNum", "text"])
        t["type"] = label
        events.append(t[["site_id", "date", "type", "text"]])
        print(f"  {label}: {t.site_id.nunique()} sites with text records")
    events = pd.concat(events).sort_values("date", ascending=False)

    # ---- MIT --------------------------------------------------------------
    mit = pd.read_excel(zipfile.ZipFile(src / "MIT.zip").open("MIT.xlsx"), dtype=str)
    mit["api10"] = api10(mit["ApiCountyCode"], mit["ApiSequenceNumber"])
    mit = mit[mit.api10.isin(w.api10)].merge(w[["api10", "site_id"]], on="api10")
    mit["date"] = pd.to_datetime(mit["TestDate"], errors="coerce")
    mit = mit.sort_values("date")
    mit_last = mit.groupby("site_id").last()
    print(f"Wells with MIT history: {mit.api10.nunique()}")

    # ---- Assemble one record per site ------------------------------------
    sites = []
    for sid, g in w.groupby("site_id"):
        d = docs[docs.site_id == sid]["date"]
        rec = {
            "id": sid,
            "lat": round(g.lat.mean(), 5),
            "lon": round(g.lon.mean(), 5),
            "county": g.county.iloc[0],
            "field": txt(field.get(sid)),
            "n_wells": len(g),
            "wells": [{
                "api10": r.api10, "name": txt(r.well_name), "type": txt(r.type),
                "ecmc_status": txt(r.ecmc_status), "status_date": iso(pd.to_datetime(r.status_date, errors="coerce")),
                "well_class": txt(r.well_class),
                "last_operator": txt(r.last_operator),
                "scout_card": txt(r.scout_card),
            } for r in g.itertuples()],
            "inspections": int(d.size),
            "first_inspection": iso(d.min()) if d.size else None,
            "last_inspection": iso(d.max()) if d.size else None,
            "mit_tests": int((mit.site_id == sid).sum()),
            "mit_last": None,
            "events": [],
            # Filled in later from ranks.csv / the model:
            "official_rank": None, "predicted_rank": None, "probs": None, "top_factors": None,
        }
        for k, s in site_counts.items():
            rec[k] = int(s.get(sid, 0))
        if sid in mit_last.index:
            m = mit_last.loc[sid]
            rec["mit_last"] = {"date": iso(m["date"]), "status": txt(m["WellTestStatus"]),
                               "test_type": txt(m["TestType"])}
        ev = events[events.site_id == sid].head(EVENTS_PER_SITE)
        rec["events"] = [{"date": iso(e.date), "type": e.type, "text": e.text} for e in ev.itertuples()]
        sites.append(rec)

    (out / "sites.json").write_text(json.dumps(sites, separators=(",", ":"), default=str))
    w[["site_id", "api10", "well_name", "county", "type", "lat", "lon", "ecmc_status", "status_date",
       "well_class", "last_operator", "scout_card"]].to_csv(out / "wells.csv", index=False)
    print(f"Wrote {len(sites)} sites to {out / 'sites.json'}")


if __name__ == "__main__":
    if len(sys.argv) < 2:
        sys.exit("Usage: python prepare_data.py path/to/original_inputs")
    main(Path(sys.argv[1]), Path(__file__).parent / "data")

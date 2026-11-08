"""Map each ranked Location ID to the well APIs seen at it in ECMC inspections (all dates).
Used only for map search (find a site by any of its wells' API numbers), not as a model feature.

  python site_apis.py --data DIR --labels data/sites_labels.csv --out output/site_apis.csv
"""
import argparse
import pandas as pd

ap = argparse.ArgumentParser()
ap.add_argument("--data", default="data"); ap.add_argument("--labels", default="data/sites_labels.csv")
ap.add_argument("--out", default="output/site_apis.csv")
a = ap.parse_args()
L = set(pd.read_csv(a.labels)["location_id"])
bi = pd.read_csv(f"{a.data}/BasicInfo.csv", dtype=str, usecols=["DocNum", "LocationId"])
bi["location_id"] = pd.to_numeric(bi["LocationId"], errors="coerce")
bi = bi[bi["location_id"].isin(L)]
wi = pd.read_csv(f"{a.data}/WellInfo.csv", dtype=str, usecols=["DocNum", "ApiCountyCode", "ApiSeqNum"])
wi = wi[wi["DocNum"].isin(set(bi["DocNum"]))]
c = pd.to_numeric(wi["ApiCountyCode"], errors="coerce"); s = pd.to_numeric(wi["ApiSeqNum"], errors="coerce")
wi = wi[c.notna() & s.notna()].copy()
wi["api"] = "05-" + c.dropna().astype(int).astype(str).str.zfill(3) + "-" + s.dropna().astype(int).astype(str).str.zfill(5)
m = wi.merge(bi[["DocNum", "location_id"]], on="DocNum")[["location_id", "api"]].drop_duplicates()
out = m.groupby("location_id")["api"].apply(lambda x: ";".join(sorted(x))).reset_index(name="apis")
out.to_csv(a.out, index=False)
print(f"{len(out):,} sites with APIs; {len(m):,} site-API pairs")

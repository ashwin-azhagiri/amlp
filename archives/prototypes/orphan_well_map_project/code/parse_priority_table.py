"""Parse Table 4 (Annual Orphaned Site List as of July 1, 2025) from the JBC FY2026-27
DNR staff briefing (pdftotext -layout output) into sites_labels.csv."""
import re, sys
import pandas as pd

txt = open(sys.argv[1]).read().splitlines()
RANKS = r"(Low|Medium|High)"
# Anchor on the right-hand columns (operator names sometimes wrap onto a second line).
row = re.compile(r"^\s*(\d+)\s+(\d{5,6})\s+(.*?)\s+(\d+)\s+(Planned|In Progress|Complete\w*)\s+(.+?)\s{2,}(.+?)\s+"
                 + RANKS + r"\s*$")
recs, bad = [], []
start = next(i for i, l in enumerate(txt) if "Annual Orphaned Site List as of" in l)
for l in txt[start:]:
    m = row.match(l)
    if m:
        recs.append(m.groups())
    elif re.match(r"^\s*\d+\s+\d{5,6}\s", l):
        bad.append(l)
df = pd.DataFrame(recs, columns=["count", "location_id", "operator", "remaining_wells_to_plug",
                                 "site_status", "basin", "county", "priority_rank"])
df = df.astype({"count": int, "location_id": int, "remaining_wells_to_plug": int})
df["snapshot_date"] = "2025-07-01"
df.drop_duplicates("location_id").to_csv(sys.argv[2], index=False)
print(len(df), "rows parsed;", df.location_id.nunique(), "unique; unparsed:", len(bad))
for b in bad[:10]: print("  BAD:", b)
print(df.priority_rank.value_counts().to_string()); print(df.site_status.value_counts().to_string())
print("count seq gaps:", sorted(set(range(1, df['count'].max()+1)) - set(df['count']))[:20], "max", df['count'].max())
print("remaining wells total:", df.remaining_wells_to_plug.sum())

"""
Parse Table 1 of the JBC FY2026-27 DNR briefing ("Annual Report of Orphaned Well Site
Work In Progress or Completed for Fiscal Year 2024-2025") from `pdftotext -layout` output.

Output: one row per task record and site ID, with work-type codes, task status, site
status, project name and the work comments.

  python parse_work_table.py briefing.txt data/site_work_fy25.csv
Work codes (as defined in the briefing):
  PLUG well plugging · OFFL off-location flowline abandonment · DCOM equipment decommissioning
  ESAM environmental sampling · EREM environmental remediation · RECL surface reclamation · OTHR other
"""
import re, sys
import pandas as pd

CODES = ["PLUG", "OFFL", "DCOM", "ESAM", "EREM", "RECL", "OTHR"]
ST = r"(In Progress|Completed?|Planned|Closed|On Hold|Not Started)"
TITLE = "Annual Report of Orphaned Well Site Work In Progress or Completed"
FIRST = re.compile(r"^(\s{0,10})([A-Z][A-Za-z .]+?)\s{2,}(\S.*?)\s{2,}" + ST + r"\s{2,}" + ST + r"(?:\s{2,}(\S.*))?$")

lines = open(sys.argv[1]).read().splitlines()
pos = [i for i, l in enumerate(lines) if TITLE in l]
end = next(i for i in range(pos[-1], len(lines)) if "NAT2-brf" in lines[i])   # footer of the last Table 1 page
records, cur, split_at = [], None, None
for l in lines[pos[0]:end]:
    if not l.strip() or TITLE in l or "NAT2-brf" in l or "Project and Task" in l or "Orphaned Site Work and Planning" in l:
        continue
    m = FIRST.match(l)
    if m:
        if cur: records.append(cur)
        cur = {"county": m.group(2).strip(), "project": m.group(3), "task_status": m.group(4),
               "site_status": m.group(5), "comments": m.group(6) or ""}
        split_at = m.start(4)          # anything starting left of the task-status column is project text
        continue
    if cur is None:
        continue
    for c in re.finditer(r"\S+(?: \S+)*", l):
        if c.start() < split_at - 3:
            cur["project"] += " " + c.group()
        else:
            cur["comments"] += " " + c.group()
if cur: records.append(cur)

rows = []
for r in records:
    proj = re.sub(r"\s+", " ", r["project"]).strip()
    name, _, rest = proj.partition(":")
    codes_part, _, ids_part = rest.partition(";")
    codes = [c for c in CODES if re.search(rf"\b{c}\b", codes_part)]
    site_ids = re.findall(r"\b(\d{6})\b", ids_part)
    apis = ["05-" + a for a in re.findall(r"\b(\d{3}-\s?\d{5})\b", ids_part)]
    for sid in site_ids or [None]:
        rows.append({"location_id": int(sid) if sid else None, "county": r["county"], "project": name.strip(),
                     "work_codes": ";".join(codes), "task_status": r["task_status"],
                     "site_status_fy25": r["site_status"], "apis": ";".join(a.replace(" ", "") for a in apis),
                     "comments": re.sub(r"\s+", " ", r["comments"]).strip()})
df = pd.DataFrame(rows)
df.to_csv(sys.argv[2], index=False)
print(f"{len(records)} task records -> {len(df)} rows; {df['location_id'].nunique()} sites; "
      f"{int(df['location_id'].isna().sum())} rows without a site ID")
print("task status:", df["task_status"].value_counts().to_dict())
print("site status:", df["site_status_fy25"].value_counts().to_dict())
print("codes:", {c: int(df["work_codes"].str.contains(c).sum()) for c in CODES})

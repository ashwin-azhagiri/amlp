"""Load the site records and merge in priority ranks / model output when available.

data/sites.json   built by prepare_data.py
data/ranks.csv    optional; see README.md for the columns
"""
import csv
import json
from pathlib import Path

DATA = Path(__file__).parent / "data"
RANKS = ("Low", "Medium", "High")


def _rank(v):
    v = (v or "").strip().capitalize()
    if v in ("Med",):
        v = "Medium"
    if v and v not in RANKS:
        raise ValueError(f"Unknown rank {v!r}; use Low, Medium or High")
    return v or None


def _factors(text):
    """'Spill history:+0.41; Recent MIT pass:-0.20' -> [{'name':..., 'value':...}]"""
    out = []
    for part in (text or "").split(";"):
        if ":" in part:
            name, val = part.rsplit(":", 1)
            try:
                out.append({"name": name.strip(), "value": float(val)})
            except ValueError:
                continue
    return out or None


def load_sites(data_dir: Path = DATA):
    sites = json.loads((data_dir / "sites.json").read_text())
    ranks_file = data_dir / "ranks.csv"
    if ranks_file.exists():
        by_id = {s["id"]: s for s in sites}
        unmatched = []
        with ranks_file.open(newline="", encoding="utf-8-sig") as f:
            for row in csv.DictReader(f):
                sid = str(row.get("location_id", "")).strip().split(".")[0]
                if not sid:
                    continue
                s = by_id.get(sid)
                if s is None:
                    unmatched.append(sid)
                    continue
                s["official_rank"] = _rank(row.get("official_rank"))
                s["rank_fiscal_year"] = (row.get("rank_fiscal_year") or "").strip() or None
                s["predicted_rank"] = _rank(row.get("predicted_rank"))
                p = [row.get("p_low"), row.get("p_medium"), row.get("p_high")]
                if all(x not in (None, "") for x in p):
                    s["probs"] = dict(zip(RANKS, map(float, p)))
                s["top_factors"] = _factors(row.get("top_factors"))
        if unmatched:
            print(f"ranks.csv: {len(unmatched)} Location IDs not found among orphaned sites, e.g. {unmatched[:5]}")
    return sites

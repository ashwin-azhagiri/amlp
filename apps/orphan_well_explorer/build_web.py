"""Build the shareable, single-file web map: web/orphan_well_explorer.html

    python build_web.py

Embeds data/sites.json (plus data/ranks.csv if present) and the county
outlines into web/template.html. Re-run after adding or changing ranks.csv.
"""
import datetime
import json
from pathlib import Path

from site_data import DATA, load_sites

HERE = Path(__file__).parent
LEAFLET_CSS = HERE / "web" / "leaflet-1.9.4.css"


def main():
    sites = load_sites()
    counties = (DATA / "co_counties.geojson").read_text()
    html = (HERE / "web" / "template.html").read_text()
    html = (html.replace("/*__LEAFLET_CSS__*/", LEAFLET_CSS.read_text())
                .replace("/*__SITES__*/", json.dumps(sites, separators=(",", ":")).replace("</", "<\\/"))
                .replace("/*__COUNTIES__*/", counties)
                .replace("/*__BUILT__*/", datetime.date.today().strftime("%B %-d, %Y")))
    out = HERE / "web" / "orphan_well_explorer.html"
    out.write_text(html)
    ranked = sum(1 for s in sites if s.get("official_rank"))
    print(f"Wrote {out} ({out.stat().st_size / 1e6:.1f} MB, {len(sites)} sites, {ranked} with official rank)")


if __name__ == "__main__":
    main()

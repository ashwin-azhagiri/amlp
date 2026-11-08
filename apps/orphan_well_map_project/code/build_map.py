"""Assemble the self-contained map page from the template + JSON data.

  python build_map.py --out output/orphan_well_map.html [--cutoff 2024-07-01] [--ranknote "..."]
Needs: code/map_template.html, output/map_wells.json, output/co_counties.json,
       leaflet.js / leaflet.css (npm pack leaflet@1.9.4).
"""
import argparse
from pathlib import Path

ap = argparse.ArgumentParser()
ap.add_argument("--template", default=str(Path(__file__).with_name("map_template.html")))
ap.add_argument("--wells", default="output/map_wells.json")
ap.add_argument("--sites", default="output/map_sites.json")
ap.add_argument("--counties", default="output/co_counties.json")
ap.add_argument("--leaflet", default="leaflet/dist")
ap.add_argument("--markercluster", default="leaflet.markercluster/dist")
ap.add_argument("--model", default="output/browser_model.json")
ap.add_argument("--example", default="data/example_new_site.json")
ap.add_argument("--cutoff", default="2025-07-01")
ap.add_argument("--ranknote", default="")
ap.add_argument("--out", default="output/orphan_well_map.html")
a = ap.parse_args()

html = Path(a.template).read_text()
lf = Path(a.leaflet)
for k, v in {
    "/*__LEAFLET_CSS__*/": (lf / "leaflet.css").read_text(),
    "/*__LEAFLET_JS__*/": (lf / "leaflet.js").read_text().replace("</script", "<\\/script"),
    "/*__MC_CSS__*/": (Path(a.markercluster) / "MarkerCluster.css").read_text(),
    "/*__MC_JS__*/": (Path(a.markercluster) / "leaflet.markercluster.js").read_text().replace("</script", "<\\/script"),
    "/*__WELLS__*/[]": Path(a.wells).read_text(),
    "/*__SITES__*/[]": Path(a.sites).read_text(),
    "/*__COUNTIES__*/{}": Path(a.counties).read_text(),
    '/*__NEIGHBORS__*/{"type":"FeatureCollection","features":[]}': Path(a.counties).with_name("nb_counties.json").read_text(),
    "/*__MODEL__*/null": Path(a.model).read_text(),
    "/*__EXAMPLE__*/{}": Path(a.example).read_text(),
    "__CUTOFF__": a.cutoff,
    "__RANKNOTE__": a.ranknote,
}.items():
    assert k in html, k
    html = html.replace(k, v)
Path(a.out).write_text(html)
print(f"wrote {a.out} ({len(html)/1e6:.2f} MB)")

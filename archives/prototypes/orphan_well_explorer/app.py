"""Colorado Orphan Well Explorer — Streamlit app.

    streamlit run app.py

Reads data/sites.json (built by prepare_data.py) and, when present,
data/ranks.csv with the official Priority Ranks and model output.
"""
import json
import sys
from pathlib import Path

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

sys.path.insert(0, str(Path(__file__).parent))
from site_data import DATA, load_sites  # noqa: E402

st.set_page_config(page_title="Colorado Orphan Well Explorer", page_icon="🗺️", layout="wide")

COLORS = {
    "High": "#d47945", "Medium": "#5d788f", "Low": "#6f8357", "none": "#a39b90",
    "most": "#7a3420", "higher": "#d47945", "other": "#5d788f", "agree": "#6f8357",
    "integrity": "#d47945", "corrective": "#5d788f",
}


@st.cache_data
def get_data():
    sites = load_sites()
    counties = json.loads((DATA / "co_counties.geojson").read_text())
    return sites, counties


sites, counties = get_data()
df = pd.DataFrame(sites)
has_ranks = df["official_rank"].notna().any() or df["predicted_rank"].notna().any()
has_pred = df["predicted_rank"].notna().any()


def evidence(s):
    if s.spills or s.bradenhead or s.environmental:
        return "integrity"
    return "corrective" if s.corrective_actions else "none"


def disagreement(s):
    if not s.official_rank or not s.predicted_rank:
        return "none"
    if s.official_rank == s.predicted_rank:
        return "agree"
    if s.official_rank == "High":
        return "most" if s.predicted_rank == "Low" else "higher"
    return "other"


MODES = {
    "Official rank": (lambda s: s.official_rank or "none",
                      {"High": "High", "Medium": "Medium", "Low": "Low", "none": "Not yet ranked"}),
    "Model rank": (lambda s: s.predicted_rank or "none",
                   {"High": "High", "Medium": "Medium", "Low": "Low", "none": "No prediction yet"}),
    "Official vs. model": (disagreement,
                           {"most": "High predicted as Low (most consequential)", "higher": "High predicted as Medium",
                            "other": "Other disagreement", "agree": "Model agrees", "none": "Not comparable yet"}),
    "Records on file": (evidence,
                        {"integrity": "Spill, Bradenhead or environmental record",
                         "corrective": "Corrective action only", "none": "None of these"}),
}
modes = [m for m in MODES if has_ranks or m == "Records on file"]
if not has_pred:
    modes = [m for m in modes if m not in ("Model rank", "Official vs. model")]

# ---------------- header ----------------
st.title("Colorado Orphan Well Explorer")
st.warning("**Decision support only.** Ranks shown here are preliminary and for staff review. "
           "They are not an order to plug a well or a final regulatory determination.")

# ---------------- filters ----------------
with st.sidebar:
    st.header("Filters")
    mode = st.selectbox("Color sites by", modes, index=0)
    rank_opts = ["All ranks"]
    if has_ranks:
        rank_opts += [f"Official: {r}" for r in ("High", "Medium", "Low")]
        if has_pred:
            rank_opts += [f"Model: {r}" for r in ("High", "Medium", "Low")]
    rank_f = st.selectbox("Rank", rank_opts, disabled=not has_ranks,
                          help=None if has_ranks else "Add data/ranks.csv to enable")
    county = st.selectbox("County", ["All counties"] + sorted(df.county.dropna().unique()))
    field = st.selectbox("Oil & gas field", ["All fields"] + sorted(df.field.dropna().unique()))
    st.caption("Only sites with records of")
    need = {k: st.checkbox(lbl) for k, lbl in
            [("spills", "Spills"), ("bradenhead", "Bradenhead"), ("environmental", "Environmental"), ("mit_tests", "MIT tests")]}
    query = st.text_input("Find a site", placeholder="Location ID, API or well name")

v = df.copy()
if rank_f.startswith("Official: "):
    v = v[v.official_rank == rank_f.split(": ")[1]]
elif rank_f.startswith("Model: "):
    v = v[v.predicted_rank == rank_f.split(": ")[1]]
if county != "All counties":
    v = v[v.county == county]
if field != "All fields":
    v = v[v.field == field]
for k, on in need.items():
    if on:
        v = v[v[k] > 0]

key_fn, labels = MODES[mode]
v = v.assign(cat=v.apply(key_fn, axis=1))
v["well_names"] = v.wells.apply(lambda ws: ", ".join(w["name"] or "" for w in ws))

# search
if query:
    q = query.strip().lower().replace("-", "")
    hit = df[(df.id == q)
             | df.wells.apply(lambda ws: any(w["api10"] == q[:10] for w in ws))
             | df.wells.apply(lambda ws: any(q in (w["name"] or "").lower().replace("-", "") for w in ws))]
    if len(hit):
        st.session_state["site"] = hit.iloc[0].id
    else:
        st.sidebar.info("No site matches that search.")

# ---------------- map ----------------
left, right = st.columns([3, 2], gap="medium")
with left:
    st.caption(f"{len(v):,} of {len(df):,} sites shown · larger dot = site with more wells")
    fig = go.Figure()
    for code, label in labels.items():
        g = v[v.cat == code]
        if g.empty:
            continue
        fig.add_trace(go.Scattermap(
            lat=g.lat, lon=g.lon, mode="markers", name=f"{label} ({len(g):,})",
            marker=dict(size=8 + 2 * (g.n_wells.clip(upper=4) - 1), color=COLORS[code], opacity=0.9),
            customdata=g[["id"]].values,
            hovertext="Site " + g.id + " · " + g.well_names.str.slice(0, 40) + " · " + g.county,
            hoverinfo="text",
        ))
    sel = st.session_state.get("site")
    if sel is not None and (df.id == sel).any():
        r = df[df.id == sel].iloc[0]
        fig.add_trace(go.Scattermap(lat=[r.lat], lon=[r.lon], mode="markers", name="Selected",
                                    marker=dict(size=20, color="rgba(0,0,0,0)"), hoverinfo="skip", showlegend=False))
        fig.add_trace(go.Scattermap(lat=[r.lat], lon=[r.lon], mode="markers", showlegend=False, hoverinfo="skip",
                                    marker=dict(size=18, color="#1f2a2f", opacity=0.35)))
    center = dict(lat=v.lat.mean(), lon=v.lon.mean()) if county != "All counties" and len(v) else dict(lat=39.0, lon=-105.55)
    fig.update_layout(
        map=dict(style="carto-positron", center=center, zoom=8 if county != "All counties" else 5.6,
                 layers=[dict(source=counties, type="line", color="#9c9284", line=dict(width=0.8))]),
        margin=dict(l=0, r=0, t=0, b=0), height=640,
        legend=dict(title=mode, yanchor="bottom", y=0.01, xanchor="left", x=0.01, bgcolor="rgba(255,255,255,0.9)"),
    )
    event = st.plotly_chart(fig, use_container_width=True, on_select="rerun", selection_mode="points", key="map")
    pts = (event or {}).get("selection", {}).get("points", []) if isinstance(event, dict) else event.selection.points
    if pts and pts[0].get("customdata"):
        st.session_state["site"] = pts[0]["customdata"][0]
    if mode == "Records on file":
        st.caption("Records on file counts records, not risk. A record can be routine documentation.")
    st.caption("Data: USGS Documented Orphaned Well Database 2026; ECMC well status, inspection and MIT downloads. "
               "Points are documented wells only; a site's location is the average of its wells.")

# ---------------- site panel ----------------
def pill(r):
    if not r:
        return ":gray[NOT YET]"
    return {"High": ":orange-background[**HIGH**]", "Medium": ":blue-background[**MEDIUM**]",
            "Low": ":green-background[**LOW**]"}[r]


with right:
    sel = st.session_state.get("site")
    s = df[df.id == sel].iloc[0] if sel is not None and (df.id == sel).any() else None
    if s is None:
        st.subheader("Orphaned sites in view")
        st.caption("Click a site on the map, or search in the sidebar.")
        c = st.columns(3)
        c[0].metric("Sites", f"{len(v):,}")
        c[1].metric("Wells", f"{int(v.n_wells.sum()):,}")
        c[2].metric("With inspections", f"{int((v.inspections > 0).sum()):,}")
        c = st.columns(3)
        c[0].metric("Spill records", f"{int((v.spills > 0).sum()):,}")
        c[1].metric("Bradenhead records", f"{int((v.bradenhead > 0).sum()):,}")
        c[2].metric("MIT tests", f"{int((v.mit_tests > 0).sum()):,}")
        st.markdown("**Most sites by county**")
        st.dataframe(v.county.value_counts().head(8).rename_axis("County").rename("Sites"), use_container_width=True)
        if not has_ranks:
            st.info("**Priority ranks not loaded yet.** Add Colorado's Low / Medium / High ranks and the model's "
                    "predictions to `data/ranks.csv` (see README) and the rank views turn on.")
    else:
        if st.button("← All sites in view"):
            st.session_state.pop("site", None)
            st.rerun()
        st.subheader(f"Site {s.id}")
        st.caption(f"{s.county} County" + (f" · {s.field} field" if isinstance(s.field, str) else "") +
                   f" · {s.n_wells} well{'s' if s.n_wells > 1 else ''}")

        st.markdown("##### Priority rank")
        c = st.columns(2)
        fy = s["rank_fiscal_year"] if "rank_fiscal_year" in s.index else None
        c[0].markdown(f"Official (staff){' · ' + fy if isinstance(fy, str) else ''}  \n{pill(s.official_rank)}")
        c[1].markdown(f"Model prediction  \n{pill(s.predicted_rank)}")
        if isinstance(s.probs, dict):
            st.markdown("##### Model confidence")
            p = s.probs
            fig = go.Figure([go.Bar(x=[p[r]], y=[""], orientation="h", name=r, marker_color=COLORS[r],
                                    text=f"{r} {p[r]:.0%}", textposition="inside", insidetextanchor="middle")
                             for r in ("High", "Medium", "Low")])
            fig.update_layout(barmode="stack", height=70, margin=dict(l=0, r=0, t=0, b=0), showlegend=False,
                              xaxis=dict(visible=False, range=[0, 1]), yaxis=dict(visible=False))
            st.plotly_chart(fig, use_container_width=True, config={"displayModeBar": False})
        if isinstance(s.top_factors, list) and s.top_factors:
            st.markdown(f"##### Why the model leans {s.predicted_rank or ''}")
            f = pd.DataFrame(s.top_factors)[::-1]
            fig = go.Figure(go.Bar(x=f.value, y=f.name, orientation="h",
                                   marker_color=[COLORS["High"] if x >= 0 else COLORS["Low"] for x in f.value]))
            fig.update_layout(height=40 + 28 * len(f), margin=dict(l=0, r=0, t=0, b=0),
                              xaxis=dict(zeroline=True, title="← toward lower priority · toward higher priority →"))
            st.plotly_chart(fig, use_container_width=True, config={"displayModeBar": False})
        if not s.official_rank and not s.predicted_rank:
            st.caption("No rank loaded for this site yet.")

        st.markdown("##### Wells at this site")
        wells = pd.DataFrame(s.wells)
        st.dataframe(
            wells[["api10", "name", "type", "ecmc_status", "status_date", "scout_card"]],
            column_config={"api10": "API10", "name": "Name", "type": "Type", "ecmc_status": "ECMC status",
                           "status_date": "Status date",
                           "scout_card": st.column_config.LinkColumn("ECMC record", display_text="Open")},
            hide_index=True, use_container_width=True)

        st.markdown("##### Regulatory history")
        mit = s.mit_last if isinstance(s.mit_last, dict) else None
        hist = pd.DataFrame([
            ("Inspections", s.inspections, f"{s.first_inspection} to {s.last_inspection}" if isinstance(s.first_inspection, str) else ""),
            ("Corrective actions", s.corrective_actions, ""),
            ("Spills", s.spills, ""),
            ("Environmental observations", s.environmental, ""),
            ("Bradenhead", s.bradenhead, ""),
            ("Stormwater issues", s.stormwater_issues, ""),
            ("Complaints", s.complaints, ""),
            ("MIT tests", s.mit_tests, f"last {mit['date']}: {mit['status']} ({mit['test_type']})" if mit else ""),
        ], columns=["Record type", "Count", "Dates"])
        st.dataframe(hist, hide_index=True, use_container_width=True)
        st.caption("Counts are inspection documents with at least one record of that type; MIT counts are tests. "
                   "A record is not necessarily a problem: read the notes.")

        st.markdown("##### Most recent inspection notes")
        if s.events:
            for e in s.events:
                st.markdown(f"**{e['type']}** · {e['date'] or ''}  \n{e['text']}")
        else:
            st.caption("No notes on file.")
        st.info("**Not in public data:** site visits, photos, landowner issues and project complexity. "
                "Staff consider these; this view cannot show them.")

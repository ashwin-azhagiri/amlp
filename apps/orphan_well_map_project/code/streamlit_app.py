"""Minimal Streamlit shell for the class demo.

  pip install streamlit pandas
  streamlit run streamlit_app.py   (run from the project root, after the pipeline)
"""
import json
from pathlib import Path
import pandas as pd
import streamlit as st
import streamlit.components.v1 as components

OUT = Path("output")
st.set_page_config(page_title="Colorado Orphan Well Priority", layout="wide")
st.title("Colorado orphaned-well Priority Rank: ML decision support")
tab_map, tab_model, tab_site, tab_ethics = st.tabs(["Map", "Model performance", "Site lookup", "Limitations"])

with tab_map:
    components.html((OUT / "orphan_well_map.html").read_text(), height=1150, scrolling=True)

res = json.loads((OUT / "model_results.json").read_text())
with tab_model:
    for r in res:
        st.subheader(r["dataset"])
        st.dataframe(pd.DataFrame({m: {k: f"{v[0]:.3f} ± {v[1]:.3f}" for k, v in d.items()}
                                   for m, d in r["cv_results"].items()}).T)
        cm = r["oof_confusion_matrix"]
        st.write(f"Best: **{r['best_model']}**, out-of-fold macro F1 {r['oof_macro_f1']:.3f}; "
                 f"staff-High predicted Low: {r['severe_high_as_low']} of {r['n_true_high']}")
        st.dataframe(pd.DataFrame(cm["matrix"], index=[f"true {c}" for c in cm["labels"]],
                                  columns=[f"pred {c}" for c in cm["labels"]]))
    g = OUT / "grouped_cv_results.json"
    if g.exists():
        st.subheader("Generalization to unseen operators (operator-grouped CV)")
        st.dataframe(pd.DataFrame(json.loads(g.read_text())).T)
    st.subheader("Permutation importance (macro F1 drop)")
    st.bar_chart(pd.read_csv(OUT / "permutation_importance.csv").head(15).set_index("feature")["importance"])

with tab_site:
    t = pd.read_csv(OUT / "site_model_table.csv").merge(pd.read_csv(OUT / "site_predictions.csv"), on="location_id")
    loc = st.selectbox("Location ID", t["location_id"].sort_values())
    row = t[t["location_id"] == loc].iloc[0]
    c1, c2, c3 = st.columns(3)
    c1.metric("Staff Priority Rank", row["priority_rank"]); c2.metric("Model prediction", row["pred_rank"])
    c3.metric("P(High)", f"{row['p_high']:.0%}")
    st.dataframe(row.drop(["priority_rank", "pred_rank"]).astype(str).rename("value"))

with tab_ethics:
    st.markdown("""
- The model learns Colorado's **historical staff ranking**; it does not measure environmental risk on its own.
- Staff also use site visits, photos, landowner issues and professional judgment, none of which is in the public data.
- Features use only records dated before the July 1, 2025 snapshot. OWP site status is excluded because it may follow from the rank.
- Random CV overstates performance on brand-new operators (see the grouped-CV table).
- Every output is decision support for human review, never an order to plug a well.
""")

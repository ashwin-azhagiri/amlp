"""Add three editable midterm slides using native OOXML; preserve source deck."""

import argparse
from copy import deepcopy
import hashlib
import json
from pathlib import Path
import re
import zipfile
import xml.etree.ElementTree as E
from PIL import Image, ImageDraw, ImageFont

BASE = Path("docs/presentations/Orphan_Well_Priority_Ranking_Deck_v5.pptx")
OUT = Path("docs/presentations/Orphan_Well_Priority_Ranking_Midterm.pptx")
PRE = Path("docs/presentations/midterm_previews")
A = "http://schemas.openxmlformats.org/drawingml/2006/main"
P = "http://schemas.openxmlformats.org/presentationml/2006/main"
R = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
REL = "http://schemas.openxmlformats.org/package/2006/relationships"
CT = "http://schemas.openxmlformats.org/package/2006/content-types"
for k, v in [("a", A), ("p", P), ("r", R)]:
    E.register_namespace(k, v)
NS = {"a": A, "p": P, "r": R}
BG = "F5F0E8"
INK = "1F2A2F"
MUTED = "6B7478"
ORANGE = "D47945"
LINE = "E1D8CD"
GREEN = "4E5D3C"
SCRIPTS = [
    "Since the proposal, we built a dataset of 2,250 ranked sites from the latest Colorado GIS snapshot. We predict staff priorities, not independent environmental risk. SQLite separates raw records, harmonized entities and ML tables. Our eight inputs summarize well counts, age, depths, class and inspection history. We normalized identifiers, deduplicated records and flagged invalid or missing values. Independent reconstruction found no mismatches. We held out 450 sites for testing. Within 1,800 development sites, three-fold validation trained on 1,200 and validated on 600. Preprocessing was fitted only on training data.",
    "We trained two simple models. A random forest predicts Low, Medium or High, learning nonlinear relationships without manually bucketing age or depth. A scaled sigmoid predicts a numerical score between zero and 100. It has no hidden layers and uses our NumPy homework's gradient-descent approach. Its loss is mean squared error plus regularization, penalizing large score errors more heavily. We compared four forest depth-and-leaf settings and three regression penalties on the same validation folds. We selected the classifier using macro F1 and High recall, and the regressor using average absolute score error.",
    "On the held-out test set, the forest achieved 64.9 percent accuracy versus 43.8 percent for the majority baseline. Macro F1 was 0.645 and High recall was 60.4 percent. The score model's average error was 8.83 points versus 11.38 for the median baseline. A separate development-only experiment added status, geography and action-history summaries and reached 71.7 percent accuracy with boosted trees. That is not a new test score, and our 75 percent goal remains unmet. County population is prepared but not trained; next we plan exponential population-proximity features. Our local prediction prototype works; GUI integration is still ahead.",
]


def rect(x, y, w, h, fill="FFFFFF", stroke=LINE, radius=True):
    return dict(kind="rect", x=x, y=y, w=w, h=h, fill=fill, stroke=stroke, radius=radius)


def text(x, y, w, h, t, size=16, color=INK, bold=False, align="left"):
    return dict(kind="text", x=x, y=y, w=w, h=h, text=t, size=size, color=color, bold=bold, align=align)


def common(number, title, sub, source):
    return [
        text(0.6, 0.38, 11.5, 0.6, title, 27, bold=True),
        text(0.6, 1.0, 11.7, 0.38, sub, 13, color=MUTED),
        text(12.2, 0.45, 0.53, 0.28, f"{number:02}", 11, color=ORANGE, bold=True, align="right"),
        rect(0.6, 6.92, 12.13, 0.012, LINE, LINE, False),
        text(0.6, 7.0, 12.13, 0.3, source, 9, color=MUTED),
    ]


def specification(i):
    if i == 0:
        s = common(
            7,
            "From raw reports to 2,250 labeled sites",
            "MIDTERM UPDATE  •  Current GIS snapshot: November 2026  •  One row per Location ID",
            "Evidence: latest_v1 feature dictionary / QA; independent raw-to-ML audit; stored split assignments.",
        )
        s += [
            rect(0.6, 1.65, 7.12, 4.95),
            rect(7.94, 1.65, 4.79, 4.95),
            text(0.87, 1.9, 6.6, 0.35, "DATA + CLEANING", 14, ORANGE, True),
        ]
        for x, label in [(0.88, "RAW"), (3.12, "HARMONIZED"), (5.36, "ML TABLES")]:
            s += [
                rect(x, 2.43, 2.05, 0.48, INK, INK),
                text(x + 0.05, 2.48, 1.95, 0.3, label, 12, "FFFFFF", True, "center"),
            ]
        s += [
            text(0.9, 3.15, 6.5, 0.35, "8 readable inputs", 20, bold=True),
            text(
                0.9,
                3.72,
                6.5,
                0.75,
                "Well counts • oldest age • median depths\nWell class • inspection recency + 3-year count",
                16,
            ),
            text(
                0.9,
                4.77,
                6.5,
                1.3,
                "API10 → site mapping; deduplicate before rollup\nInvalid / future values → missing; retain indicators\nScore + category are targets, never predictors",
                15,
            ),
            text(0.9, 6.14, 6.5, 0.28, "Low 758   /   Medium 983   /   High 509", 13, GREEN, True),
            text(8.22, 1.9, 4.22, 0.35, "TRAIN / VALIDATE / TEST", 14, ORANGE, True),
        ]
        s += [
            rect(8.22, 2.5, 3.37, 0.18, ORANGE, ORANGE, False),
            rect(11.59, 2.5, 0.84, 0.18, GREEN, GREEN, False),
            text(8.22, 2.92, 2.1, 0.5, "1,800", 28, ORANGE, True),
            text(10.52, 2.92, 1.92, 0.5, "450", 28, GREEN, True, "right"),
            text(8.22, 3.48, 2.5, 0.3, "80% development", 13),
            text(10.52, 3.48, 1.92, 0.3, "20% test", 13, align="right"),
            text(
                8.22,
                4.15,
                4.22,
                1.2,
                "3 folds: train 1,200 / validate 600\nRefit on 1,800 → final test on 450\nSeed 42 • stratified classes",
                15,
            ),
            text(8.22, 5.62, 4.22, 0.8, "Training-only preprocessing\n13 unranked sites kept separate", 14, MUTED),
        ]
    elif i == 1:
        s = common(
            8,
            "Two simple models, a small controlled search",
            "FUNCTION → LOSS → OPTIMIZATION  •  NumPy + scikit-learn  •  Shared features and splits",
            "Evidence: training/ml_models.py; train_ml.py; latest_v1 development-fold metrics and selected settings.",
        )
        s += [
            rect(0.6, 1.65, 5.95, 4.65),
            rect(6.78, 1.65, 5.95, 4.65),
            text(0.9, 1.94, 5.35, 0.35, "CATEGORY  /  RANDOM FOREST", 14, ORANGE, True),
            text(7.08, 1.94, 5.35, 0.35, "SCORE  /  SCALED SIGMOID", 14, ORANGE, True),
            text(0.9, 2.5, 5.35, 0.48, "Low  /  Medium  /  High", 24, bold=True),
            text(7.08, 2.5, 5.35, 0.48, "score = 100 × sigmoid(b + Xw)", 20, bold=True),
            text(
                0.9,
                3.25,
                5.35,
                1.3,
                "100 trees learn numeric thresholds\nCaptures nonlinear feature interactions\nGini criterion chooses tree splits",
                16,
            ),
            text(
                7.08,
                3.25,
                5.35,
                1.3,
                "MSE + L2 weight penalty\nGradient descent: rate 0.05; 5,000 epochs\nOne output unit; no hidden layers",
                16,
            ),
            text(
                0.9, 4.82, 5.35, 0.8, "4 settings: depth {5, 10} × leaf {5, 15}\nSelected: depth 10; minimum leaf 5", 15
            ),
            text(7.08, 4.82, 5.35, 0.8, "3 penalties: {0, 0.001, 0.01}\nSelected: 0.001 regularization", 15),
            text(0.9, 5.85, 5.35, 0.28, "Select: macro F1 + High recall", 14, GREEN, True),
            text(7.08, 5.85, 5.35, 0.28, "Select: MAE; report RMSE too", 14, GREEN, True),
            text(
                0.65,
                6.5,
                12.0,
                0.28,
                "21 development-fold fits + simple majority / median baselines. Final test never selects settings.",
                13,
                MUTED,
            ),
        ]
    else:
        s = common(
            9,
            "Results: useful signal, with clear room to improve",
            "HELD-OUT RESULTS  •  Development experiments and future features are reported separately",
            "Evidence: latest_v1/results.json; improvement_research/development_results.json; population_v1 QA; 38 passing tests.",
        )
        s += [
            rect(0.6, 1.65, 7.12, 4.95),
            rect(7.94, 1.65, 4.79, 4.95),
            text(0.9, 1.92, 6.5, 0.32, "ORIGINAL 450-SITE TEST", 14, ORANGE, True),
            text(0.9, 2.47, 3.1, 0.63, "64.9%", 34, ORANGE, True),
            text(4.1, 2.47, 3.1, 0.63, "8.83 pts", 34, GREEN, True),
            text(0.9, 3.18, 3.1, 0.75, "Classifier accuracy\nMajority baseline: 43.8%", 15),
            text(4.1, 3.18, 3.1, 0.75, "Score MAE\nMedian baseline: 11.38 pts", 15),
            text(0.9, 4.25, 6.5, 0.65, "Macro F1: 0.645   •   High recall: 60.4%", 18, bold=True),
            text(
                0.9,
                5.19,
                6.5,
                0.9,
                "Use direct classification for categories.\nScore-derived categories miss many High sites.",
                15,
            ),
            text(0.9, 6.16, 6.5, 0.26, "Current prototype: local prediction CLI", 13, GREEN, True),
            text(8.22, 1.92, 4.22, 0.32, "IMPROVEMENT + NEXT STEPS", 14, ORANGE, True),
            text(8.22, 2.47, 4.22, 0.63, "71.7%", 34, ORANGE, True),
            text(8.22, 3.18, 4.22, 0.75, "Derived features + boosted trees\nDevelopment CV only — not test", 15),
            text(
                8.22,
                4.22,
                4.22,
                1.2,
                "Added: status, elevation, action history\nCounty population: prepared, not trained\nNext: exponential population proximity",
                14,
            ),
            text(8.22, 5.75, 4.22, 0.65, "75% goal remains unmet.\nGUI / API integration still ahead.", 14, MUTED),
        ]
    return s


def font(size, bold=False):
    return ImageFont.truetype(
        "/usr/share/fonts/truetype/liberation2/LiberationSans-" + ("Bold" if bold else "Regular") + ".ttf",
        round(size * 120 / 72),
    )


def render(i):
    PRE.mkdir(exist_ok=True)
    im = Image.new("RGB", (1600, 900), "#" + BG)
    d = ImageDraw.Draw(im)
    for item in specification(i):
        x, y, w, h = [v * 120 for v in (item["x"], item["y"], item["w"], item["h"])]
        if item["kind"] == "rect":
            (d.rounded_rectangle if item["radius"] else d.rectangle)(
                (x, y, x + w, y + h),
                **({"radius": 7} if item["radius"] else {}),
                fill="#" + item["fill"],
                outline="#" + item["stroke"],
                width=1,
            )
        else:
            f = font(item["size"], item["bold"])
            lineh = item["size"] * 120 / 72 * 1.23
            lines = item["text"].split("\n")
            assert len(lines) * lineh <= h + 8, ("text height", item["text"])
            for j, line in enumerate(lines):
                width = d.textlength(line, font=f)
                assert width <= w + 1, ("text width", line, width, w)
                tx = (
                    x + (w - width) / 2
                    if item["align"] == "center"
                    else x + w - width
                    if item["align"] == "right"
                    else x
                )
                d.text((tx, y + j * lineh), line, font=f, fill="#" + item["color"], anchor="lt")
    path = PRE / f"midterm_slide_{i + 7:02}.png"
    im.save(path)
    print(path)


def sub(parent, ns, tag, **attrs):
    return E.SubElement(parent, "{" + ns + "}" + tag, {k: str(v) for k, v in attrs.items()})


def xmlslide(i):
    root = E.Element("{" + P + "}sld")
    cs = sub(root, P, "cSld")
    bg = sub(cs, P, "bg")
    bp = sub(bg, P, "bgPr")
    sub(sub(bp, A, "solidFill"), A, "srgbClr", val=BG)
    sub(bp, A, "effectLst")
    tree = sub(cs, P, "spTree")
    nv = sub(tree, P, "nvGrpSpPr")
    sub(nv, P, "cNvPr", id=1, name="")
    sub(nv, P, "cNvGrpSpPr")
    sub(nv, P, "nvPr")
    sub(tree, P, "grpSpPr")
    for idx, item in enumerate(specification(i), 2):
        sp = sub(tree, P, "sp")
        nv = sub(sp, P, "nvSpPr")
        sub(nv, P, "cNvPr", id=idx, name=f"Midterm {idx}")
        sub(nv, P, "cNvSpPr", **({"txBox": "1"} if item["kind"] == "text" else {}))
        sub(nv, P, "nvPr")
        pr = sub(sp, P, "spPr")
        xf = sub(pr, A, "xfrm")
        sub(xf, A, "off", x=round(item["x"] * 914400), y=round(item["y"] * 914400))
        sub(xf, A, "ext", cx=round(item["w"] * 914400), cy=round(item["h"] * 914400))
        geo = sub(pr, A, "prstGeom", prst="roundRect" if item.get("radius") else "rect")
        sub(geo, A, "avLst")
        if item["kind"] == "rect":
            sub(sub(pr, A, "solidFill"), A, "srgbClr", val=item["fill"])
            sub(sub(sub(pr, A, "ln", w=9525), A, "solidFill"), A, "srgbClr", val=item["stroke"])
        else:
            sub(pr, A, "noFill")
            sub(sub(pr, A, "ln"), A, "noFill")
            body = sub(sp, P, "txBody")
            sub(body, A, "bodyPr", wrap="square", lIns=0, tIns=0, rIns=0, bIns=0, anchor="t")
            sub(body, A, "lstStyle")
            for line in item["text"].split("\n"):
                p = sub(body, A, "p")
                pp = sub(p, A, "pPr", algn={"left": "l", "right": "r", "center": "ctr"}[item["align"]])
                sub(sub(pp, A, "lnSpc"), A, "spcPct", val=123000)
                sub(pp, A, "buNone")
                r = sub(p, A, "r")
                rp = sub(r, A, "rPr", lang="en-US", sz=round(item["size"] * 100), b=int(item["bold"]))
                sub(sub(rp, A, "solidFill"), A, "srgbClr", val=item["color"])
                sub(rp, A, "latin", typeface="Arial")
                sub(r, A, "t").text = line
                sub(p, A, "endParaRPr", sz=round(item["size"] * 100))
    sub(sub(root, P, "clrMapOvr"), A, "masterClrMapping")
    return E.tostring(root, encoding="utf-8", xml_declaration=True)


def assemble():
    with zipfile.ZipFile(BASE) as z:
        parts = {n: z.read(n) for n in z.namelist()}
    presentation = E.fromstring(parts["ppt/presentation.xml"])
    rels = E.fromstring(parts["ppt/_rels/presentation.xml.rels"])
    ct = E.fromstring(parts["[Content_Types].xml"])
    ids = presentation.find("p:sldIdLst", NS)
    existing = list(ids)
    next_r = max(int(x.attrib["Id"][3:]) for x in rels if x.attrib["Id"].startswith("rId")) + 1
    for i in range(3):
        sn = i + 16
        rid = f"rId{next_r + i}"
        parts[f"ppt/slides/slide{sn}.xml"] = xmlslide(i)
        sr = E.Element("{" + REL + "}Relationships")
        sub(sr, REL, "Relationship", Id="rId1", Type=R + "/slideLayout", Target="../slideLayouts/slideLayout1.xml")
        sub(sr, REL, "Relationship", Id="rId2", Type=R + "/notesSlide", Target=f"../notesSlides/notesSlide{sn}.xml")
        parts[f"ppt/slides/_rels/slide{sn}.xml.rels"] = E.tostring(sr, encoding="utf-8", xml_declaration=True)
        notes = E.fromstring(parts["ppt/notesSlides/notesSlide6.xml"])
        for sp in notes.findall(".//p:sp", NS):
            ph = sp.find(".//p:ph", NS)
            if ph is not None and ph.attrib.get("type") == "body":
                tb = sp.find("p:txBody", NS)
                for p in list(tb):
                    if p.tag == "{" + A + "}p":
                        tb.remove(p)
                p = sub(tb, A, "p")
                r = sub(p, A, "r")
                sub(r, A, "t").text = SCRIPTS[i]
            if ph is not None and ph.attrib.get("type") == "sldNum":
                for t in sp.findall(".//a:t", NS):
                    t.text = str(i + 7)
        parts[f"ppt/notesSlides/notesSlide{sn}.xml"] = E.tostring(notes, encoding="utf-8", xml_declaration=True)
        nr = E.Element("{" + REL + "}Relationships")
        sub(nr, REL, "Relationship", Id="rId1", Type=R + "/notesMaster", Target="../notesMasters/notesMaster1.xml")
        sub(nr, REL, "Relationship", Id="rId2", Type=R + "/slide", Target=f"../slides/slide{sn}.xml")
        parts[f"ppt/notesSlides/_rels/notesSlide{sn}.xml.rels"] = E.tostring(nr, encoding="utf-8", xml_declaration=True)
        sub(rels, REL, "Relationship", Id=rid, Type=R + "/slide", Target=f"slides/slide{sn}.xml")
        ids.insert(6 + i, E.Element("{" + P + "}sldId", {"id": str(400 + i), "{" + R + "}id": rid}))
        sub(
            ct,
            CT,
            "Override",
            PartName=f"/ppt/slides/slide{sn}.xml",
            ContentType="application/vnd.openxmlformats-officedocument.presentationml.slide+xml",
        )
        sub(
            ct,
            CT,
            "Override",
            PartName=f"/ppt/notesSlides/notesSlide{sn}.xml",
            ContentType="application/vnd.openxmlformats-officedocument.presentationml.notesSlide+xml",
        )
    # Keep the earlier proposal content, renumber its continuation after insertion.
    for sn in range(7, 15):
        path = f"ppt/slides/slide{sn}.xml"
        parts[path] = parts[path].replace(f"<a:t>{sn:02}</a:t>".encode(), f"<a:t>{sn + 3:02}</a:t>".encode(), 1)
    parts["ppt/presentation.xml"] = E.tostring(presentation, encoding="utf-8", xml_declaration=True)
    parts["ppt/_rels/presentation.xml.rels"] = E.tostring(rels, encoding="utf-8", xml_declaration=True)
    parts["[Content_Types].xml"] = E.tostring(ct, encoding="utf-8", xml_declaration=True)
    app = E.fromstring(parts["docProps/app.xml"])
    for t in app.iter():
        if t.tag.endswith("}Slides") or t.tag.endswith("}Notes"):
            t.text = "18"
    ep = "http://schemas.openxmlformats.org/officeDocument/2006/extended-properties"
    vt = "http://schemas.openxmlformats.org/officeDocument/2006/docPropsVTypes"
    vector = app.find("{" + ep + "}HeadingPairs/{" + vt + "}vector")
    variants = list(vector)
    for j, v in enumerate(variants[:-1]):
        if "".join(v.itertext()) == "Slide Titles":
            variants[j + 1].find("{" + vt + "}i4").text = "18"
    titles = app.find("{" + ep + "}TitlesOfParts/{" + vt + "}vector")
    for idx in range(3):
        titles.insert(10 + idx, E.Element("{" + vt + "}lpstr"))
        titles[10 + idx].text = ["Midterm data and split", "Midterm models and tuning", "Midterm results"][idx]
    titles.attrib["size"] = str(len(titles))
    parts["docProps/app.xml"] = E.tostring(app, encoding="utf-8", xml_declaration=True)
    with zipfile.ZipFile(OUT, "w", zipfile.ZIP_DEFLATED) as z:
        for n, content in parts.items():
            z.writestr(n, content)
    words = sum(len(re.findall(r"\b[\w’'-]+\b", s)) for s in SCRIPTS)
    script = (
        "# Midterm video script — data and modeling segment\n\nPresent **slides 7–9** immediately after the original proposal slide6.\nThe first six slides are historical proposal context; our new slides explain\nwhat changed. Later slides retain the proposal continuation for reference.\n\n"
        + f"Approximately **{words} words**: about {words / 140:.1f}–{words / 120:.1f} minutes at120–140words/minute.\nUse a short pause on each result; rehearse once with a timer. No live demo is\nnecessary for this segment. The same script is embedded in speaker notes.\n\n"
    )
    for i, s in enumerate(SCRIPTS):
        script += (
            f"## Slide {i + 7} — "
            + ["Data, cleaning and split", "Models, loss and tuning", "Results and next steps"][i]
            + f"\n\n{s}\n\n"
        )
    script += "## Recording cues\n\n- Show only slides7–9 for this segment; do not read every slide label.\n- Say “development-only” clearly before the71.7% result.\n- County population is prepared, not trained; exponential population is planned.\n- Current GUI/API integration is pending; the working artifact is a local CLI.\n"
    Path("docs/presentations/MIDTERM_SCRIPT.md").write_text(script)
    print(OUT, words, "words")


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--preview", type=int, choices=[7, 8, 9])
    p.add_argument("--assemble", action="store_true")
    a = p.parse_args()
    if a.preview:
        render(a.preview - 7)
    if a.assemble:
        assemble()

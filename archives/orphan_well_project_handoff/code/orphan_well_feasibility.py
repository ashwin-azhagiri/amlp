from pathlib import Path
from zipfile import ZipFile
from io import BytesIO
import pandas as pd

# -----------------------------------------------------------------------------
# 1) FILE LOCATIONS
# Put these four files in the same data/ folder, or change DATA_DIR below.
# -----------------------------------------------------------------------------
DATA_DIR = Path("data")

USGS_CSV = DATA_DIR / "US_orphaned_wells_2026.csv"
DAD_ZIP = DATA_DIR / "DAD_Export.zip"
MIT_ZIP = DATA_DIR / "MIT.zip"
INSPECTIONS_ZIP = DATA_DIR / "Inspections_csv.zip"

# -----------------------------------------------------------------------------
# 2) HELPERS
# -----------------------------------------------------------------------------
def read_excel_from_zip(zip_path, inner_name, **kwargs):
    """Read an Excel workbook stored inside a ZIP without extracting it."""
    with ZipFile(zip_path) as z:
        with z.open(inner_name) as f:
            return pd.read_excel(BytesIO(f.read()), **kwargs)


def read_csv_from_zip(zip_path, inner_name, **kwargs):
    """Read a CSV stored inside a ZIP without extracting it."""
    with ZipFile(zip_path) as z:
        with z.open(inner_name) as f:
            return pd.read_csv(f, **kwargs)


def make_ecmc_api10(df, county_col, seq_col):
    """
    ECMC stores Colorado's API as separate county + sequence fields.
    Build a 10-digit API key: 05 + 3-digit county + 5-digit sequence.
    Example: county=1, sequence=6072 -> 0500106072
    """
    county = pd.to_numeric(df[county_col], errors="coerce")
    seq = pd.to_numeric(df[seq_col], errors="coerce")

    api = pd.Series(pd.NA, index=df.index, dtype="string")
    mask = county.notna() & seq.notna()

    api.loc[mask] = (
        "05"
        + county.loc[mask].astype(int).astype(str).str.zfill(3)
        + seq.loc[mask].astype(int).astype(str).str.zfill(5)
    )
    return api


def normalize_usgs_api10(series):
    """
    USGS Colorado API identifiers are commonly 14 digits.
    The first 10 digits identify state + county + well sequence.
    """
    digits = series.astype("string").str.replace(r"\D", "", regex=True)
    return digits.str[:10]


def pct(n, total):
    return 100 * n / total if total else 0


# -----------------------------------------------------------------------------
# 3) LOAD THE DATA
# -----------------------------------------------------------------------------
print("Loading USGS orphan wells...")
usgs = pd.read_csv(
    USGS_CSV,
    dtype={"primary_identifier": "string"},
    low_memory=False,
)

print("Loading ECMC Well_Status from DAD_Export.zip...")
well_status = read_excel_from_zip(
    DAD_ZIP,
    "dailyActivityDashboard.xlsx",
    sheet_name="Well_Status",
)

print("Loading ECMC MIT data...")
mit = read_excel_from_zip(
    MIT_ZIP,
    "MIT.xlsx",
    usecols=[
        "ApiCountyCode",
        "ApiSequenceNumber",
        "TestDate",
        "WellTestStatus",
        "TestType",
        "LossGain",
    ],
)

print("Loading inspection tables...")
well_info = read_csv_from_zip(
    INSPECTIONS_ZIP,
    "WellInfo.csv",
    usecols=["DocNum", "ApiCountyCode", "ApiSeqNum", "InspDate"],
    dtype={"DocNum": "string"},
    low_memory=False,
)

corrective = read_csv_from_zip(
    INSPECTIONS_ZIP,
    "CorrectiveActions.csv",
    usecols=["DocNum", "CorrAct", "CorrDate", "InspDate"],
    dtype={"DocNum": "string"},
    low_memory=False,
)

environmental = read_csv_from_zip(
    INSPECTIONS_ZIP,
    "Environmental.csv",
    usecols=["DocNum", "InspDate"],
    dtype={"DocNum": "string"},
    low_memory=False,
)

spills = read_csv_from_zip(
    INSPECTIONS_ZIP,
    "Spills.csv",
    usecols=["DocNum", "InspDate"],
    dtype={"DocNum": "string"},
    low_memory=False,
)

bradenheads = read_csv_from_zip(
    INSPECTIONS_ZIP,
    "Bradenheads.csv",
    usecols=["DocNum", "InspDate"],
    dtype={"DocNum": "string"},
    low_memory=False,
)

# -----------------------------------------------------------------------------
# 4) NORMALIZE THE API KEY
# -----------------------------------------------------------------------------
colorado = usgs[usgs["state"].astype("string").str.upper() == "COLORADO"].copy()
colorado["api10"] = normalize_usgs_api10(colorado["primary_identifier"])

well_status["api10"] = make_ecmc_api10(
    well_status, "API County Code", "API Sequence Number"
)

well_info["api10"] = make_ecmc_api10(
    well_info, "ApiCountyCode", "ApiSeqNum"
)

mit["api10"] = make_ecmc_api10(
    mit, "ApiCountyCode", "ApiSequenceNumber"
)

orphan_apis = set(colorado["api10"].dropna().unique())
total_orphans = len(orphan_apis)

# -----------------------------------------------------------------------------
# 5) FEASIBILITY ANALYSIS
# -----------------------------------------------------------------------------
print("\n" + "=" * 72)
print("COLORADO ORPHAN-WELL DATA FEASIBILITY")
print("=" * 72)

print(f"Colorado orphan wells in USGS: {total_orphans:,}")

well_status_apis = set(well_status["api10"].dropna().unique())
ws_match_count = len(orphan_apis & well_status_apis)
print(
    f"Matched to ECMC Well_Status: {ws_match_count:,} "
    f"({pct(ws_match_count, total_orphans):.1f}%)"
)

# Inspection records belonging to Colorado orphan wells
orphan_well_info = well_info[well_info["api10"].isin(orphan_apis)].copy()
inspection_well_count = orphan_well_info["api10"].nunique()
inspection_record_count = len(orphan_well_info)
inspection_doc_count = orphan_well_info["DocNum"].nunique()

print(
    f"Orphan wells with inspection history: {inspection_well_count:,} "
    f"({pct(inspection_well_count, total_orphans):.1f}%)"
)
print(f"Inspection-related well records: {inspection_record_count:,}")
print(f"Unique inspection documents: {inspection_doc_count:,}")

# MIT records
orphan_mit = mit[mit["api10"].isin(orphan_apis)].copy()
print(
    f"Orphan wells with MIT history: {orphan_mit['api10'].nunique():,} "
    f"({pct(orphan_mit['api10'].nunique(), total_orphans):.1f}%)"
)
print(f"MIT records for orphan wells: {len(orphan_mit):,}")

# Map inspection Document Number -> orphan-well API
orphan_docs = set(orphan_well_info["DocNum"].dropna().unique())
doc_to_api = orphan_well_info[["DocNum", "api10"]].drop_duplicates()


def count_wells_in_child_table(df):
    """Count unique orphan wells linked to a child inspection table by DocNum."""
    child = df[df["DocNum"].isin(orphan_docs)][["DocNum"]].drop_duplicates()
    mapped = child.merge(doc_to_api, on="DocNum", how="left")
    return mapped["api10"].nunique(), len(df[df["DocNum"].isin(orphan_docs)])


corr_wells, corr_records = count_wells_in_child_table(corrective)
env_wells, env_records = count_wells_in_child_table(environmental)
spill_wells, spill_records = count_wells_in_child_table(spills)
brad_wells, brad_records = count_wells_in_child_table(bradenheads)

print(f"Wells appearing in corrective-action records: {corr_wells:,} ({pct(corr_wells, total_orphans):.1f}%)")
print(f"Wells appearing in environmental records: {env_wells:,} ({pct(env_wells, total_orphans):.1f}%)")
print(f"Wells appearing in spill records: {spill_wells:,} ({pct(spill_wells, total_orphans):.1f}%)")
print(f"Wells appearing in Bradenhead records: {brad_wells:,} ({pct(brad_wells, total_orphans):.1f}%)")

# -----------------------------------------------------------------------------
# 6) TEST A TEMPORAL TARGET USING JANUARY 1, 2023 AS THE CUTOFF
# -----------------------------------------------------------------------------
cutoff = pd.Timestamp("2023-01-01")
orphan_well_info["InspDate_dt"] = pd.to_datetime(
    orphan_well_info["InspDate"], errors="coerce"
)

# A well is eligible if we have at least one inspection before the cutoff.
eligible_apis = set(
    orphan_well_info.loc[
        orphan_well_info["InspDate_dt"] < cutoff, "api10"
    ].dropna().unique()
)


def future_event_wells(df, cutoff_date):
    """Return orphan APIs linked to records at/after the cutoff."""
    child = df[df["DocNum"].isin(orphan_docs)].copy()
    child["event_date"] = pd.to_datetime(child["InspDate"], errors="coerce")
    future_docs = set(
        child.loc[child["event_date"] >= cutoff_date, "DocNum"].dropna().unique()
    )
    mapped = doc_to_api[doc_to_api["DocNum"].isin(future_docs)]
    return set(mapped["api10"].dropna().unique())


future_corrective = future_event_wells(corrective, cutoff)
future_environmental = future_event_wells(environmental, cutoff)
future_spills = future_event_wells(spills, cutoff)
future_bradenheads = future_event_wells(bradenheads, cutoff)

# Composite concern = environmental OR spill OR Bradenhead event after cutoff.
future_composite = future_environmental | future_spills | future_bradenheads

corrective_positive = len(eligible_apis & future_corrective)
composite_positive = len(eligible_apis & future_composite)

print("\n" + "-" * 72)
print(f"TEMPORAL TARGET TEST — cutoff = {cutoff.date()}")
print("-" * 72)
print(f"Eligible wells with pre-cutoff inspection history: {len(eligible_apis):,}")
print(
    f"Future corrective-action positive wells: {corrective_positive:,} "
    f"({pct(corrective_positive, len(eligible_apis)):.1f}%)"
)
print(
    f"Future environmental/spill/Bradenhead composite positives: "
    f"{composite_positive:,} ({pct(composite_positive, len(eligible_apis)):.1f}%)"
)

# -----------------------------------------------------------------------------
# 7) SAVE A SIMPLE WELL-LEVEL FEASIBILITY TABLE
# -----------------------------------------------------------------------------
summary = colorado[[
    "api10",
    "primary_identifier",
    "secondary_identifier",
    "county",
    "well_name",
    "type",
    "status",
    "latitude",
    "longitude",
]].drop_duplicates("api10").copy()

summary["matched_well_status"] = summary["api10"].isin(well_status_apis)
summary["has_inspection_history"] = summary["api10"].isin(set(orphan_well_info["api10"]))
summary["has_mit_history"] = summary["api10"].isin(set(orphan_mit["api10"]))
summary["has_corrective_action"] = summary["api10"].isin(
    set(doc_to_api.loc[doc_to_api["DocNum"].isin(set(corrective["DocNum"])), "api10"])
)
summary["has_environmental_record"] = summary["api10"].isin(
    set(doc_to_api.loc[doc_to_api["DocNum"].isin(set(environmental["DocNum"])), "api10"])
)
summary["has_spill_record"] = summary["api10"].isin(
    set(doc_to_api.loc[doc_to_api["DocNum"].isin(set(spills["DocNum"])), "api10"])
)
summary["has_bradenhead_record"] = summary["api10"].isin(
    set(doc_to_api.loc[doc_to_api["DocNum"].isin(set(bradenheads["DocNum"])), "api10"])
)
summary["eligible_pre_2023"] = summary["api10"].isin(eligible_apis)
summary["future_corrective_after_2023"] = summary["api10"].isin(future_corrective)
summary["future_composite_concern_after_2023"] = summary["api10"].isin(future_composite)

OUTPUT_DIR = Path("output")
OUTPUT_DIR.mkdir(exist_ok=True)
output_file = OUTPUT_DIR / "colorado_orphan_well_feasibility.csv"
summary.to_csv(output_file, index=False)

print(f"\nSaved well-level feasibility table to: {output_file.resolve()}")

"""Site-level calculations shared by the database pipeline and the refresh of an uploaded GIS pair.

Each function takes plain rows, so the same rules apply whether the rows come from the
harmonized database tables or straight from a new pair of ECMC files.
"""
import math
from collections import defaultdict
from datetime import date
from statistics import median

STATUS_CODES = ("PA", "SI", "PR")


def well_values(observations, cutoff):
    """Summaries over a site's wells.

    `observations` are rows with api10, spud_date, measured_depth, ground_elevation,
    well_status and status_date. A field counts for a well only when all of that well's
    rows agree on it. Dates after the cutoff are ignored.
    """
    by_api = defaultdict(list)
    for row in observations:
        by_api[row["api10"]].append(row)
    depths, ages, elevations, statuses, status_ages = [], [], [], [], []
    for rows in by_api.values():
        status = {r["well_status"] for r in rows if r["well_status"]}
        if len(status) == 1:
            statuses.append(next(iter(status)))
        status_dates = {r["status_date"] for r in rows if r["status_date"]}
        if len(status_dates) == 1:
            days = (cutoff - date.fromisoformat(next(iter(status_dates))[:10])).days
            if days >= 0:
                status_ages.append(days)
        for key, values in (("measured_depth", depths), ("ground_elevation", elevations)):
            found = {r[key] for r in rows if r[key] is not None and r[key] > 0}
            if len(found) == 1:
                values.extend(found)
        spud = {r["spud_date"] for r in rows if r["spud_date"]}
        if len(spud) == 1:
            years = (cutoff - date.fromisoformat(next(iter(spud))[:10])).days / 365.25
            if years >= 0:
                ages.append(years)
    values = {
        "max_measured_depth": max(depths) if depths else None,
        "median_well_age": median(ages) if ages else None,
        "median_ground_elevation": median(elevations) if elevations else None,
        "median_status_age_days": median(status_ages) if status_ages else None,
    }
    for code in STATUS_CODES:
        values["fraction_status_" + code] = statuses.count(code) / len(statuses) if statuses else None
    return values


def inspection_documents(db, cutoff, recent_start):
    """Per site: inspections with a recent corrective action, inspections with a spill record, and row keys.

    Inspections linked to more than one site are left out. Dates are ISO strings.
    """
    ambiguous = {
        r[0]
        for r in db.execute(
            "SELECT inspection_id FROM harm_site_well_links WHERE inspection_id IS NOT NULL "
            "GROUP BY inspection_id HAVING COUNT(DISTINCT location_id)>1"
        )
    }
    rows = db.execute(
        """SELECT ch.inspection_id, ch.record_kind, ch.event_date, ch.corrective_action_raw,
                  ch.source_id, ch.raw_table, ch.raw_row_number,
                  i.location_id AS site, i.inspection_date AS parent_date
           FROM harm_inspection_children ch JOIN harm_inspections i USING(inspection_id)
           WHERE ch.record_kind IN ('correctiveactions','spills')
             AND (ch.location_id IS NULL OR ch.location_id=i.location_id)
             AND i.inspection_date IS NOT NULL AND substr(i.inspection_date,1,10)<=:cutoff
             AND (ch.event_date IS NULL OR substr(ch.event_date,1,10)<=:cutoff)""",
        {"cutoff": cutoff},
    )
    actions, spills, keys = defaultdict(set), defaultdict(set), defaultdict(list)
    for r in rows:
        if r["inspection_id"] in ambiguous:
            continue
        day = (r["event_date"] or r["parent_date"])[:10]
        key = [r["source_id"], r["raw_table"], r["raw_row_number"]]
        if r["record_kind"] == "correctiveactions" and day >= recent_start and r["corrective_action_raw"]:
            actions[r["site"]].add(r["inspection_id"])
            keys[r["site"]].append(key)
        if r["record_kind"] == "spills":
            spills[r["site"]].add(r["inspection_id"])
            keys[r["site"]].append(key)
    return actions, spills, keys


def site_point(points):
    """One point per site: highest latitude, ties broken by highest longitude."""
    return max(points, key=lambda p: (p[0], p[1])) if points else None


def owp_point_and_surface(rows):
    """The chosen (latitude, longitude) and surface owner from a site's program file rows.

    Rows carry Latitude, Longitude and Surface. Surface is None when rows disagree.
    """
    points, surfaces = set(), set()
    for row in rows:
        try:
            lat, lon = float(row["Latitude"]), float(row["Longitude"])
            if math.isfinite(lat) and math.isfinite(lon) and -90 <= lat <= 90 and -180 <= lon <= 180:
                points.add((lat, lon))
        except (TypeError, ValueError):
            pass
        surface = (row["Surface"] or "").strip()
        if surface:
            surfaces.add(surface)
    return site_point(points), (next(iter(surfaces)) if len(surfaces) == 1 else None), len(points)

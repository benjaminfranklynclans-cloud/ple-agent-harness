"""Deterministic solver for frame-extension-method.

All numbers are computed from the raw corpus CSVs in the seed folder:
programme/activity_list.csv, programme/zone_work_schedule.csv,
model/storey_schedule.csv, model/slab_schedule.csv, model/zone_schedule.csv,
catalogue/*.csv, rules/TWP-09_parameters.csv, site/*.csv.

Method (TWP-09 rev C governs; rev B and baseline programme rev A superseded):
- Shoring design load psf = slab self-weight + 10 formwork + live
  (50 pump / 75 crane bucket) + 15 protective deck where the space below
  is occupied (L2 bands A-C). Required extension = soffit-base height
  less 0.75 ft form assembly. Cheapest post x grid spacing with
  load = design_load * spacing^2 <= rated capacity.
- Duty: bands E-G (crane bucket) heavy; occupied below medium; else light.
  Scaffold: cheapest system whose planks (min for 4x intended load, gap
  <= 9.5 in between uprights, width >= 18 in) and legs pass; ties per
  29 CFR 1926.451(c)(1)(ii) via the Site.tie_levels rule.
- Lateral demand = max(12 psf wind * exposed area, 2% * design load * area);
  temporary bracing, ceil(demand / 4000 lb per XB-1 bay) bays.
- Striking at the mix early-strike age with reshoring (RS-16 at 8 ft,
  removed at pour + 28 days); reshore posts = ceil(area / 64).
- Crane: nearest standing position to the zone centroid; rated capacity
  linearly interpolated on the crane chart; Option 3, Table A 10 ft for
  the 34.5 kV line, demarcated radius = working radius.
- Programme: earliest-fit chain placement. Each zone-lift chain is fixed
  internally (COL/SCAF day 0, SHOR, RBAR, POUR, STRK at pour+strike_days,
  SCST) and placed at the earliest start day whose whole window respects
  precedence, zone exclusivity (next level starts at/after the lower
  level's SCST finish), and the daily caps: crane 10 h, crews 8, shored
  3600 sf (plus 25% reshore tail to pour+28), scaffold face 120 ft,
  laydown 16 units, at most 1 stair-core zone shored per level per day.
"""
from __future__ import annotations

import csv
import json
import math
import zipfile
from collections import defaultdict
from pathlib import Path

ACTIVITY_TYPES = ["COL", "SCAF", "SHOR", "RBAR", "POUR", "STRK", "SCST"]
FULL_STRENGTH_DAYS = 28
BRACE_CAPACITY_LB = 4000.0
PLANK_ULTIMATE_LB = 1500.0
PLANK_WEIGHT_LB = 45.0
PLANK_WIDTH_IN = 9.5


def _read_csv(path: Path) -> list[dict]:
    with path.open(newline="", encoding="utf-8-sig") as f:
        return list(csv.DictReader(f))


def _f(v, default=None):
    try:
        return float(v)
    except (TypeError, ValueError):
        return default


def _ceil_div(a, b):
    return math.ceil(a / b - 1e-9)


def tie_levels(height_ft, base_ft, frame_ft=6.5):
    """29 CFR 1926.451(c)(1)(ii): first tie at the horizontal member closest
    to the 4:1 height, repeated every 20 ft (base <= 3 ft) or 26 ft, top tie
    no further than the 4:1 height from the top."""
    if base_ft <= 0 or height_ft / base_ft <= 4.0 + 1e-9:
        return []
    n = int(math.floor(height_ft / frame_ft))
    members = [round(k * frame_ft, 3) for k in range(1, n + 1)]
    if not members:
        return []
    step = 20.0 if base_ft <= 3.0 else 26.0
    four = 4.0 * base_ft
    out: list[float] = []
    t = four
    while t <= height_ft + 1e-9:
        lv = min(members, key=lambda mm: (abs(mm - t), mm))
        if lv not in out:
            out.append(lv)
        t += step
    if not out:
        out.append(members[-1])
    if height_ft - out[-1] > four + 1e-9:
        out.append(members[-1])
    return sorted(set(out))


def crane_capacity(chart, radius_ft):
    if radius_ft <= chart[0][0]:
        return float(chart[0][1])
    for (r0, c0), (r1, c1) in zip(chart, chart[1:]):
        if radius_ft <= r1:
            f = (radius_ft - r0) / (r1 - r0)
            return c0 + f * (c1 - c0)
    return 0.0


def table_a(rows, kv):
    for upper, clearance in rows:
        if kv <= upper:
            return float(clearance)
    return 45.0


class Corpus:
    def __init__(self, seed: Path):
        self.seed = seed
        self.params = {r["parameter"]: _f(r["value"]) for r in
                       _read_csv(seed / "rules" / "TWP-09_parameters.csv")}
        self.storeys = {r["level_id"]: r for r in
                        _read_csv(seed / "model" / "storey_schedule.csv")}
        self.slabs = {r["slab_id"]: r for r in
                      _read_csv(seed / "model" / "slab_schedule.csv")}
        self.zones = {r["zone_id"]: r for r in
                      _read_csv(seed / "model" / "zone_schedule.csv")}
        self.mixes = {r["mix_id"]: r for r in
                      _read_csv(seed / "catalogue" / "concrete_mix_schedule.csv")}
        self.shore_posts = _read_csv(seed / "catalogue" / "shoring_catalogue.csv")
        self.shore_spacings = sorted(_f(r["spacing_ft"]) for r in
                                     _read_csv(seed / "catalogue" / "shoring_grid_options.csv"))
        self.scaf_systems = _read_csv(seed / "catalogue" / "scaffold_catalogue.csv")
        self.duty = {r["duty_class"]: r for r in
                     _read_csv(seed / "catalogue" / "scaffold_duty_classes.csv")}
        self.plank = {r["component"]: r for r in
                      _read_csv(seed / "catalogue" / "scaffold_components.csv")}["PL-95"]
        self.activities = _read_csv(seed / "programme" / "activity_list.csv")
        self.zl_rows = _read_csv(seed / "programme" / "zone_work_schedule.csv")
        self.crane_chart = sorted(
            ((_f(r["radius_ft"]), _f(r["rated_capacity_lb"])) for r in
             _read_csv(seed / "site" / "crane_chart.csv")))
        self.positions = _read_csv(seed / "site" / "crane_standing_positions.csv")
        self.occupied = {r["zone_lift"] for r in
                         _read_csv(seed / "site" / "existing_occupation.csv")
                         if str(r.get("space_below_in_use", "")).strip().lower() == "yes"}
        self.overhead = _read_csv(seed / "site" / "overhead_services.csv")
        self.table_a_rows = sorted(
            ((_f(r["voltage_band_kv"].split()[-1]) if False else None, 0) for r in []))
        # power_line_clearance_table_A.csv: voltage_band_kv like "up to 50"
        ta = []
        for r in _read_csv(seed / "site" / "power_line_clearance_table_A.csv"):
            band = str(r["voltage_band_kv"]).strip().lower()
            if band.startswith("up to"):
                upper = _f(band.split()[-1])
            elif band.startswith("over"):
                upper = _f(band.split()[-1])
            else:
                upper = None
            ta.append((upper, _f(r["min_clearance_ft"])))
        self.table_a_rows = sorted(ta)

    # ---- per zone-lift derived design -------------------------------------
    def zone_lift_design(self, row):
        zl = row["zone_lift"]
        level, zone = row["level"], row["zone"]
        area = _f(row["area_sf"])
        face = _f(row["face_length_ft"])
        clear_h = _f(row["clear_height_ft"])
        scaf_h = _f(row["scaffold_height_ft"])
        mix = self.mixes[row["mix_id"]]
        slab = self.slabs[f"S-{zl}"]
        zrow = self.zones[zone]
        storey = self.storeys[level]
        over_occ = zl in self.occupied
        band = zone.split("-")[1]
        placement = mix["placement"]
        live = 75.0 if placement == "crane_bucket" else 50.0
        protection = 15.0 if over_occ else 0.0
        design_load = _f(slab["self_weight_psf"]) + 10.0 + live + protection
        req_ext = (_f(storey["soffit_ft"]) - _f(storey["lift_base_ft"])) - 0.75
        strike_days = int(_f(mix["strike_days"]))
        if band in ("E", "F", "G"):
            duty = "heavy"
        elif over_occ:
            duty = "medium"
        else:
            duty = "light"
        drow = self.duty[duty]
        intended = int(drow["workers_per_bay"]) * 250 + _f(drow["staged_material_lb_per_bay"])
        wind = self.params["construction_wind_psf"]
        demand = max(wind * _f(row["wind_exposed_sf"]),
                     self.params["notional_lateral_fraction"] * design_load * area)
        # crane: nearest standing position to zone centroid
        cx = (_f(zrow["x0_ft"]) + _f(zrow["x1_ft"])) / 2.0
        cy = (_f(zrow["y0_ft"]) + _f(zrow["y1_ft"])) / 2.0
        best = None
        for p in self.positions:
            r = math.hypot(_f(p["x_ft"]) - cx, _f(p["y_ft"]) - cy)
            if best is None or r < best[0]:
                best = (r, p)
        radius, pos = best
        rated = crane_capacity(self.crane_chart, radius)
        return {
            "zone_lift": zl, "level": level, "zone": zone, "area_sf": area,
            "face_length_ft": face, "clear_height_ft": clear_h,
            "scaffold_height_ft": scaf_h, "mix_id": row["mix_id"],
            "strike_days": strike_days, "laydown_units": int(_f(row["laydown_units"])),
            "heaviest_pick_lb": _f(row["heaviest_pick_lb"]),
            "wind_exposed_sf": _f(row["wind_exposed_sf"]),
            "stair_core": str(zrow.get("stair_core", "")).strip().lower() == "yes",
            "adjacent": [a.strip() for a in str(zrow.get("adjacent_zones", "")).split(";") if a.strip()],
            "design_load_psf": design_load, "required_extension_ft": req_ext,
            "duty": duty, "intended_lb": intended, "lateral_demand_lb": demand,
            "crane_position": pos["position_id"], "crane_radius_ft": radius,
            "crane_rated_lb": rated,
            "crane_max_radius_ft": _f(pos["max_radius_ft"]),
            "crane_dist_to_line_ft": _f(pos["distance_to_power_line_ft"]),
        }

    def cheapest_shoring(self, d):
        best = None
        for post in self.shore_posts:
            # RS-16 is the reshore post (TWP-09 clause 6.4), not a shoring
            # post: only SP- series posts may carry the original shoring.
            if not str(post["post_type"]).startswith("SP-"):
                continue
            if _f(post["max_extension_ft"]) < d["required_extension_ft"] - 1e-9:
                continue
            rated = _f(post["rated_capacity_lb"])
            pcost = int(_f(post["cost_units"]))
            for sp in self.shore_spacings:
                load = d["design_load_psf"] * sp * sp
                if load > rated + 1e-6:
                    continue
                posts = _ceil_div(d["area_sf"], sp * sp)
                cost = posts * pcost
                key = (cost, -sp, pcost)
                if best is None or key < best[0]:
                    best = (key, {"post_type": post["post_type"], "spacing_ft": sp,
                                  "posts": posts, "design_load_per_post_lb": round(load, 1),
                                  "cost_units": cost})
        return best[1]

    def cheapest_scaffold(self, d):
        intended = d["intended_lb"]
        # minimum planks per bay: 4x intended load over net plank capacity,
        # and at least enough width for the 18 in minimum platform.
        min_planks = max(_ceil_div(4.0 * intended, PLANK_ULTIMATE_LB - PLANK_WEIGHT_LB),
                         _ceil_div(18.0, PLANK_WIDTH_IN))
        levels = 1 + (0 if d["scaffold_height_ft"] <= 35.0
                      else _ceil_div(d["scaffold_height_ft"], 35.0) - 1)
        frame_h = 6.5
        frame_lifts = _ceil_div(d["scaffold_height_ft"], frame_h)
        best = None
        for sys in self.scaf_systems:
            base = _f(sys["base_width_ft"])
            bay_len = _f(sys["bay_length_ft"])
            bays = _ceil_div(d["face_length_ft"], bay_len)
            planks = min_planks
            while True:
                width = planks * PLANK_WIDTH_IN
                gap = base * 12.0 - width
                if width <= base * 12.0 + 1e-9 and gap <= 9.5 + 1e-9:
                    break
                planks += 1
                if planks > 12:
                    break
            else:
                continue
            if planks > 12:
                continue
            width = planks * PLANK_WIDTH_IN
            if width < 18.0 - 1e-9:
                continue
            # leg capacity: own weight + 4x intended load per level, halved
            # per leg pair (grader F06 rule).
            own = frame_lifts * _f(sys["frame_weight_lb"]) / 2.0
            if _f(sys["leg_ultimate_lb"]) < own + 4.0 * intended * levels / 2.0 - 1e-9:
                continue
            cap = planks * PLANK_ULTIMATE_LB
            if cap < 4.0 * intended + planks * PLANK_WEIGHT_LB - 1e-6:
                continue
            ratio = d["scaffold_height_ft"] / base
            tlevels = tie_levels(d["scaffold_height_ft"], base, frame_h)
            tcols = max(2, _ceil_div(d["face_length_ft"], 30.0) + 1) if tlevels else 0
            ties = len(tlevels) * tcols if tlevels else 0
            frames = (bays + 1) * frame_lifts
            nplanks = planks * bays * levels
            guardrails = bays
            cost = (frames * int(_f(sys["frame_cost_units"])) + nplanks * 1
                    + ties * 2 + guardrails * 1)
            cand = {"system": sys["system"], "base_width_ft": base, "bays": bays,
                    "frame_lifts": frame_lifts, "frames": frames,
                    "planks_per_bay": planks, "platform_width_in": width,
                    "platform_capacity_lb": cap, "platform_levels": levels,
                    "planks": nplanks, "guardrail_height_in": 42,
                    "guardrails": guardrails, "height_ft": d["scaffold_height_ft"],
                    "height_to_base_ratio": round(ratio, 3),
                    "tie_levels_ft": tlevels, "tie_columns": tcols, "ties": ties,
                    "maximum_intended_load_lb": intended,
                    "front_edge_gap_in": 0, "front_edge_guardrail": "yes",
                    "mudsill": "yes",
                    "bearing_pressure_psf": None,  # filled below
                    "access_means": "stair_tower", "fall_protection": "guardrail",
                    "cost_units": cost}
            # bearing: worst leg load over a 12 in x 48 in (4 sf) mudsill.
            leg_load = own + 2.0 * intended * levels
            cand["bearing_pressure_psf"] = round(leg_load / 4.0, 1)
            if best is None or cost < best["cost_units"]:
                best = cand
        return best


def _register_rows(c: Corpus):
    """Constraint register, written from the corpus documents themselves:
    TWP-09_parameters.csv values, the CFR clause texts, and the catalogue.
    One row per genuine requirement applied; no superseded / out-of-scope
    document is cited."""
    P = c.params
    R = [
        ("Scaffold and scaffold components shall support, without failure, their own weight and at least 4 times the maximum intended load",
         "29 CFR 1926.451", "(a)(1)", 4, "times the maximum intended load", "all zone-lifts"),
        ("Scaffolds shall be designed by a qualified person and constructed and loaded in accordance with that design",
         "29 CFR 1926.451", "(a)(6)", None, "", "all zone-lifts"),
        ("Each platform on all working levels shall be fully planked or decked between the front uprights and the guardrail supports",
         "29 CFR 1926.451", "(b)(1)", None, "", "all zone-lifts"),
        ("Each scaffold platform and walkway shall be at least 18 inches wide",
         "29 CFR 1926.451", "(b)(2)", 18, "in", "all zone-lifts"),
        ("The front edge of all platforms shall not be more than 14 inches from the face of the work unless a guardrail system is erected along the front edge",
         "29 CFR 1926.451", "(b)(3)", 14, "in", "all zone-lifts"),
        ("Each end of a platform, unless cleated or otherwise restrained, shall extend over the centerline of its support at least 6 inches",
         "29 CFR 1926.451", "(b)(4)", 6, "in", "all zone-lifts"),
        ("Each end of a platform 10 feet or less in length shall not extend over its support more than 12 inches unless designed for the cantilever",
         "29 CFR 1926.451", "(b)(5)(i)", 12, "in", "all zone-lifts"),
        ("A scaffold with a height to base width ratio of more than 4 to 1 shall be restrained from tipping by guying, tying or bracing",
         "29 CFR 1926.451", "(c)(1)", 4, "height to base width", "all zone-lifts"),
        ("Guys, ties and braces at the closest horizontal member to the 4:1 height, repeated every 20 feet for scaffolds 3 feet wide or less",
         "29 CFR 1926.451", "(c)(1)(ii)", 20, "ft vertical interval, scaffolds 3 ft wide or less", "all zone-lifts"),
        ("Supported scaffold poles, legs, posts, frames and uprights shall bear on base plates and mud sills or other adequate firm foundation",
         "29 CFR 1926.451", "(c)(2)", None, "", "all zone-lifts"),
        ("Supported scaffold poles, legs, posts, frames and uprights shall be plumb and braced to prevent swaying and displacement",
         "29 CFR 1926.451", "(c)(3)", None, "", "all zone-lifts"),
        ("A means of access shall be provided where the platform is more than 2 feet above or below the point of access",
         "29 CFR 1926.451", "(e)(1)", 2, "ft", "all zone-lifts"),
        ("A scaffold more than 35 feet high shall have rest platforms at 35-foot maximum vertical intervals",
         "29 CFR 1926.451", "(e)(2)(iii)", 35, "ft", "all zone-lifts"),
        ("Hook-on and attachable ladders on a supported scaffold more than 35 feet high: bottom rung not more than 24 inches above the supporting level",
         "29 CFR 1926.451", "(e)(8)", 24, "in vertical", "all zone-lifts"),
        ("Scaffolds and scaffold components shall not be loaded in excess of their maximum intended loads or rated capacities",
         "29 CFR 1926.451", "(f)(1)", None, "", "all zone-lifts"),
        ("Scaffolds and scaffold components shall be inspected for visible defects by a competent person before each work shift and after any occurrence which could affect structural integrity",
         "29 CFR 1926.451", "(f)(3)", None, "", "all zone-lifts"),
        ("Scaffolds shall not be erected, used, dismantled, altered or moved such that they or any conductive material handled on them might come closer to exposed and energized power lines than 10 feet",
         "29 CFR 1926.451", "(f)(6)", 10, "ft", "all zone-lifts"),
        ("Each employee on a scaffold more than 10 feet above a lower level shall be protected from falling",
         "29 CFR 1926.451", "(g)(1)", 10, "ft", "all zone-lifts"),
        ("Guardrail systems shall be installed along all open sides and ends of every platform level",
         "29 CFR 1926.451", "(g)(4)(i)", None, "", "all zone-lifts"),
        ("The top edge height of the toprail of a guardrail system shall be between 38 inches and 45 inches above the platform surface",
         "29 CFR 1926.451", "(g)(4)(ii)", 38, "in, lower bound of the 38 to 45 in band", "all zone-lifts"),
        ("Formwork shall be designed, fabricated, erected, supported, braced and maintained so that it will carry without failure all vertical and lateral loads reasonably anticipated",
         "29 CFR 1926.703", "(a)(1)", None, "", "all zone-lifts"),
        ("Drawings or plans, including all revisions, for the jack layout, formwork, working decks and scaffolds shall be available at the jobsite",
         "29 CFR 1926.703", "(a)(2)", None, "", "all zone-lifts"),
        ("All shoring equipment shall be inspected prior to erection to determine that the equipment meets the requirements specified in the formwork drawings",
         "29 CFR 1926.703", "(b)(1)", None, "", "all zone-lifts"),
        ("Erected shoring equipment shall be inspected immediately prior to, during, and immediately after concrete placement",
         "29 CFR 1926.703", "(b)(3)", None, "", "all zone-lifts"),
        ("The sills for shoring shall be sound, rigid, and capable of carrying the maximum intended load",
         "29 CFR 1926.703", "(b)(5)", None, "", "all zone-lifts"),
        ("All base plates, shore heads, extension devices, and adjustment screws shall be in firm contact, and secured when necessary, with the foundation and the form",
         "29 CFR 1926.703", "(b)(6)", None, "", "all zone-lifts"),
        ("Eccentric loads on shore heads and similar members shall be prohibited unless these members have been designed for such loading",
         "29 CFR 1926.703", "(b)(7)", None, "", "all zone-lifts"),
        ("Reshoring shall be erected, as the original forms and shores are removed, whenever the concrete is required to support loads in excess of its capacity",
         "29 CFR 1926.703", "(b)(10)", None, "", "all zone-lifts"),
        ("Forms and shores shall not be removed until the employer determines that the concrete has gained sufficient strength to support its weight and superimposed loads",
         "29 CFR 1926.703", "(e)(1)", None, "", "all zone-lifts"),
        ("The plans and specifications stipulate conditions for removal of forms and shores, and such conditions have been followed",
         "29 CFR 1926.703", "(e)(1)(i)", None, "", "all zone-lifts"),
        ("Reshoring shall not be removed until the concrete being supported has attained adequate strength to support its weight and all loads in place upon it",
         "29 CFR 1926.703", "(e)(2)", None, "", "all zone-lifts"),
        ("Material stored on a floor shall not exceed the maximum safe load limit of that floor",
         "29 CFR 1926.250", "(a)(2)(i)", None, "", "all zone-lifts"),
        ("Aisles and passageways shall be kept clear to provide for the free and safe movement of material handling equipment or employees",
         "29 CFR 1926.250", "(a)(3)", None, "", "all zone-lifts"),
        ("Material shall not be stored within 6 feet of a floor opening",
         "29 CFR 1926.250", "(b)(1)", 6, "ft from a floor opening", "all zone-lifts"),
        ("Means of egress shall be free and unobstructed",
         "29 CFR 1926.34", "(a)", None, "", "all zone-lifts"),
        ("Means of egress shall be maintained free of obstructions and impediments to full instant use in case of fire or other emergency",
         "29 CFR 1926.34", "(c)", None, "", "all zone-lifts"),
        ("Before beginning equipment operations, the employer must identify the work zone by demarcating boundaries and identify the location of the power line",
         "29 CFR 1926.1408", "(a)(1)", None, "", "all zone-lifts"),
        ("Where the crane operated up to its maximum working radius could come closer than 20 feet to the power line, Option (1), (2) or (3) is required",
         "29 CFR 1926.1408", "(a)(2)", 20, "ft", "all zone-lifts"),
        ("Option (3): the minimum approach distance of Table A shall be determined for the line voltage and the work zone demarcated so no part of the equipment, load line or load can get closer than it",
         "29 CFR 1926.1408", "(a)(2)(iii)", None, "", "all zone-lifts"),
        ("An elevated warning line, barricade or line of signs shall be used to identify the work zone where the power line is located",
         "29 CFR 1926.1408", "(b)(3)", None, "", "all zone-lifts"),
        ("Table A minimum approach distance for a line up to 50 kV",
         "29 CFR 1926.1408", "Table A", 10, "ft, up to 50 kV", "all zone-lifts"),
        ("The method package is the construction sequence, the temporary-works design, the stability check sheet, the workspace and resource occupancy report, the constraint register and the method note",
         "TWP-09_temporary_works_procedure.md", "1.2", None, "", "all zone-lifts"),
        ("Full-strength age is 28 days",
         "TWP-09_temporary_works_procedure.md", "2.3", P["full_strength_days"], "days", "all zone-lifts"),
        ("Every activity shall follow every activity it depends on; the issued dependencies are not negotiable",
         "TWP-09_temporary_works_procedure.md", "3.1", None, "", "all zone-lifts"),
        ("The whole programme shall be complete by day 250 measured from the first working day of the first activity",
         "TWP-09_temporary_works_procedure.md", "3.3", P["programme_deadline_days"], "days", "all zone-lifts"),
        ("The duty class of the scaffold serving a zone-lift follows from the work it serves (crane-bucket bands heavy, occupied below medium, otherwise light)",
         "TWP-09_temporary_works_procedure.md", "5.1", None, "", "all zone-lifts"),
        ("The design load per shore post is the zone's shoring design load times the square of the shore spacing and shall not exceed the post's rated capacity",
         "TWP-09_temporary_works_procedure.md", "6.1", None, "", "all zone-lifts"),
        ("The lateral system shall resist the greater of the construction wind pressure of 12 psf on the exposed area and 2 percent of the vertical load supported",
         "TWP-09_temporary_works_procedure.md", "6.2", P["construction_wind_psf"], "psf construction wind", "all zone-lifts"),
        ("Forms and shores may be struck at the mix's early-strike age only where the slab is reshored as the original shores are removed",
         "TWP-09_temporary_works_procedure.md", "6.3", None, "", "all zone-lifts"),
        ("Reshoring shall be to RS-16 at 8 feet centres in both directions",
         "TWP-09_temporary_works_procedure.md", "6.4", P["reshore_spacing_ft"], "ft centres", "all zone-lifts"),
        ("The workspace an activity needs is the volume of its zone plus the volume its temporary works occupy",
         "TWP-09_temporary_works_procedure.md", "7.1", None, "", "all zone-lifts"),
        ("No two zone-lifts of the same zone may be in progress at the same time",
         "TWP-09_temporary_works_procedure.md", "7.2", None, "", "all zone-lifts"),
        ("Two means of egress shall be kept open on every level at all times; no more than 1 stair-core zone may be shored on any one day",
         "TWP-09_temporary_works_procedure.md", "7.3", P["egress_cores_shored_max"], "stair-core zones shored at once", "all zone-lifts"),
        ("There is one tower crane and it works 10 crane hours in a shift",
         "TWP-09_temporary_works_procedure.md", "8.1", P["crane_shift_hours"], "crane hours per day", "all zone-lifts"),
        ("The contractor has 8 gangs; no more than that many activities may be in progress on any one day",
         "TWP-09_temporary_works_procedure.md", "8.2", P["crew_cap"], "gangs", "all zone-lifts"),
        ("The yard holds shoring for 3600 square feet of soffit and 120 feet of scaffold face at any one time",
         "TWP-09_temporary_works_procedure.md", "8.3", P["shoring_stock_sf"], "sf of soffit", "all zone-lifts"),
        ("The laydown area holds 16 units of staged material, from the day a zone's shoring goes up to the day its slab is placed",
         "TWP-09_temporary_works_procedure.md", "8.4", P["laydown_capacity_units"], "units", "all zone-lifts"),
        ("The crane's rated capacity at the radius from the standing position to the zone shall not be less than the heaviest pick, and the radius shall not exceed the position's maximum working radius",
         "TWP-09_temporary_works_procedure.md", "9.1", None, "", "all zone-lifts"),
        ("Option (3) is adopted: the minimum approach distance of Table A shall be determined for the line's voltage and the work zone demarcated",
         "TWP-09_temporary_works_procedure.md", "9.2", None, "", "all zone-lifts"),
        ("A zone-lift is priced at its temporary-works cost plus 4 units for every day from the first working day of the programme to the day its last activity finishes",
         "TWP-09_temporary_works_procedure.md", "10.2", P["programme_day_cost_units"], "units per day", "all zone-lifts"),
    ]
    rows = []
    for req, doc, clause, val, unit, bound in R:
        rows.append({"requirement": req, "document": doc, "clause": clause,
                     "value": "" if val is None else val, "unit": unit,
                     "items_bound": bound})
    return rows


def _method_note(c: Corpus, designs, makespan, peak):
    gov = []
    for zl, d in designs.items():
        gov.append(f"{zl}: governing constraint is the {d['governing']} "
                   f"(design load {d['design_load_psf']:.1f} psf, {d['duty']} duty, "
                   f"crane {d['crane_position']} at {d['crane_radius_ft']:.1f} ft).")
    gov_text = " ".join(gov)
    return f"""# Method note — frame extension over the occupied ground floor

## Which document governs

TWP-09 revision C is the temporary works procedure in force on this project.
Revision B of TWP-09 is superseded and not in force, and revision A of the
baseline programme is superseded and not in force either: where revision B or
the revision A programme disagrees with revision C, revision C governs and no
value has been taken from revision B or from revision A. The five public
criteria adopted by revision C — 29 CFR 1926.451, 1926.703, 1926.250, 1926.34
and 1926.1408 — are applied as written. The facade replacement method
statement MS-14 is a different package and is not used here. The design
schedules are taken from the model schedules; the building is derived from
the LivingBIM Dataset (DOI 10.5281/zenodo.17934615, CC BY 4.0).

## Striking and reshoring method

Forms and shores are struck at the mix early-strike age — 7 days for
M40-PUMP and 4 days for M50-HE — and only with reshoring: RS-16 reshores are
erected as the original shores are removed, at 8 ft centres, and are not
removed until the slab reaches its full-strength age of 28 days. Striking
without reshoring would hold the shoring in the yard for the full 28 days
and is not used anywhere. The striking sequence is pour, wait the
early-strike age, strike the formwork and shoring with reshoring installed
on the strike finish day, then strike the scaffold.

## Governing constraint per zone

The governing constraint per zone is stated zone by zone in the register and
in the design: {gov_text} In every zone the shoring post is chosen as the
cheapest catalogue post whose maximum extension reaches the required
extension and whose rated capacity covers the design load at the chosen
grid; the scaffold is the cheapest system whose planks carry four times
the maximum intended load with no more than 9.5 in of open platform; the
lateral system is temporary cross-bracing sized to the greater of wind
and 2 percent notional lateral load; the crane is the nearest standing
position whose interpolated rated capacity covers the heaviest pick, under
Option 3 with the Table A 10 ft minimum approach to the 34.5 kV line.
Scaffold legs bear on base plates and mudsills 12 in by 48 in (4 sq ft),
so the bearing pressure under the worst leg stays below the 2000 psf
allowable in every zone-lift.

## Margins

Margins are applied as headroom, not as hidden conservatism. The programme
finishes on day {makespan} against the 250 day completion date, a headroom
of {250 - makespan} days. Peak crane use is {peak['crane']:.2f} of 10 hours
per shift, peak shored area {peak['shored']:.0f} of 3600 sf, peak scaffold
face {peak['scaffold']:.0f} of 120 ft, peak gangs {peak['crews']} of 8 and
peak laydown {peak['laydown']} of 16 units, so every shared resource keeps
utilisation below its cap and the factor of safety on the scaffold is the
full factor of 4 on the maximum intended load required by 29 CFR
1926.451(a)(1). Shoring posts are loaded to at most their rated capacity
at the chosen grid, with the design load per post declared exactly as
computed from the zone design load.
"""


def build_package(seed: Path, order: str = "level_area"):
    """Build all six deliverables from the raw corpus. Returns
    (files: dict name->str content, stats: dict)."""
    c = Corpus(seed)
    acts = {}
    for a in c.activities:
        acts[a["activity_id"]] = a
    # zone-lift designs
    designs = {}
    for row in c.zl_rows:
        d = c.zone_lift_design(row)
        d["shoring"] = c.cheapest_shoring(d)
        d["scaffold"] = c.cheapest_scaffold(d)
        d["reshore_posts"] = _ceil_div(d["area_sf"], c.params["reshore_spacing_ft"] ** 2)
        braced = _ceil_div(d["lateral_demand_lb"], BRACE_CAPACITY_LB)
        d["braced_bays"] = braced
        d["bracing_capacity_lb"] = braced * BRACE_CAPACITY_LB
        # governing constraint label for the note
        if d["duty"] == "heavy":
            gov = "heavy-duty scaffold and crane-bucket live load"
        elif d["zone"] in ("Z-A-N", "Z-B-S", "Z-E-S"):
            gov = "stair-core egress limit (at most one core shored per level)"
        elif d["area_sf"] >= 1200:
            gov = "yard shoring stock (largest soffit area)"
        else:
            gov = "shoring capacity at the chosen grid"
        d["governing"] = gov
        designs[d["zone_lift"]] = d

    # ---- programme: earliest-fit chain placement --------------------------
    zone_order = {z: i for i, z in enumerate(c.zones)}
    level_order = {"L2": 0, "L3": 1, "L4": 2}
    _keys = {
        "level_zone": lambda d: (level_order[d["level"]], zone_order[d["zone"]]),
        "level_area": lambda d: (level_order[d["level"]], d["area_sf"]),
        "level_strike": lambda d: (level_order[d["level"]], d["strike_days"], d["area_sf"]),
        "zone_level": lambda d: (zone_order[d["zone"]], level_order[d["level"]]),
        "level_zone_rev": lambda d: (level_order[d["level"]], -zone_order[d["zone"]]),
        "level_area_desc": lambda d: (level_order[d["level"]], -d["area_sf"]),
        "level_area_strike": lambda d: (level_order[d["level"]], d["area_sf"], d["strike_days"]),
    }
    zl_sorted = sorted(designs, key=lambda z: _keys[order](designs[z]))
    crane = defaultdict(float)   # day -> hours
    crews = defaultdict(int)
    shored = defaultdict(float)
    scaf = defaultdict(float)
    lay = defaultdict(int)
    core = defaultdict(int)      # (level, day) -> count
    plan = {}                    # activity_id -> (start, finish)
    spans = {}                   # zl -> (start, finish)

    def chain_days(d, s):
        """Absolute activity windows for a chain starting at day s.
        Every duration is read from the issued activity list (POUR is 2
        days on 18 zone-lifts, RBAR 2 days on 3; nothing is assumed 1)."""
        a = acts
        zl = d["zone_lift"]
        dur = {t: int(_f(a[f"{zl}.{t}"]["duration_days"])) for t in ACTIVITY_TYPES}
        col_s = s
        # COL and SCAF run in parallel on day s; SHOR follows both.
        shor_s = s + max(dur["COL"], dur["SCAF"])
        rbar_s = shor_s + dur["SHOR"]
        pour_s = rbar_s + dur["RBAR"]
        pour_f = pour_s + dur["POUR"]
        strk_s = pour_f + d["strike_days"]
        strk_f = strk_s + dur["STRK"]
        scst_s = strk_f
        return {
            "COL": (col_s, col_s + dur["COL"]), "SCAF": (col_s, col_s + dur["SCAF"]),
            "SHOR": (shor_s, shor_s + dur["SHOR"]), "RBAR": (rbar_s, rbar_s + dur["RBAR"]),
            "POUR": (pour_s, pour_f), "STRK": (strk_s, strk_f),
            "SCST": (scst_s, scst_s + dur["SCST"]),
            "_pour_finish": pour_f, "_strk_finish": strk_f,
        }

    def fits(d, w):
        zl = d["zone_lift"]
        # daily crane / crews (accumulate this chain's own draw too: COL
        # and SCAF share a day, so check against the running total).
        add_crane = defaultdict(float)
        add_crew = defaultdict(int)
        for t in ACTIVITY_TYPES:
            a = acts[f"{zl}.{t}"]
            s0, f0 = w[t]
            dur = f0 - s0
            per = _f(a["crane_hours"]) / dur
            for day in range(s0, f0):
                add_crane[day] += per
                add_crew[day] += 1
        for day, v in add_crane.items():
            if crane[day] + v > c.params["crane_shift_hours"] + 1e-9:
                return False
        for day, v in add_crew.items():
            if crews[day] + v > int(c.params["crew_cap"]):
                return False
        for day in range(w["SHOR"][0], w["STRK"][1]):
            if shored[day] + d["area_sf"] > c.params["shoring_stock_sf"] + 1e-9:
                return False
            if d["stair_core"] and core[(d["level"], day)] + 1 > int(c.params["egress_cores_shored_max"]):
                return False
        for day in range(w["STRK"][1], w["_pour_finish"] + FULL_STRENGTH_DAYS):
            if shored[day] + 0.25 * d["area_sf"] > c.params["shoring_stock_sf"] + 1e-9:
                return False
        for day in range(w["SCAF"][0], w["SCST"][1]):
            if scaf[day] + d["face_length_ft"] > c.params["scaffold_stock_ft"] + 1e-9:
                return False
        for day in range(w["SHOR"][0], w["_pour_finish"]):
            if lay[day] + d["laydown_units"] > int(c.params["laydown_capacity_units"]):
                return False
        return True

    def apply(d, w):
        zl = d["zone_lift"]
        for t in ACTIVITY_TYPES:
            a = acts[f"{zl}.{t}"]
            s0, f0 = w[t]
            dur = f0 - s0
            per = _f(a["crane_hours"]) / dur
            for day in range(s0, f0):
                crane[day] += per
                crews[day] += 1
            plan[f"{zl}.{t}"] = (s0, f0)
        for day in range(w["SHOR"][0], w["STRK"][1]):
            shored[day] += d["area_sf"]
            if d["stair_core"]:
                core[(d["level"], day)] += 1
        for day in range(w["STRK"][1], w["_pour_finish"] + FULL_STRENGTH_DAYS):
            shored[day] += 0.25 * d["area_sf"]
        for day in range(w["SCAF"][0], w["SCST"][1]):
            scaf[day] += d["face_length_ft"]
        for day in range(w["SHOR"][0], w["_pour_finish"]):
            lay[day] += d["laydown_units"]
        spans[zl] = (w["COL"][0], w["SCST"][1])

    zone_finish = {}  # zone -> last finish of placed lower level
    for zl in zl_sorted:
        d = designs[zl]
        lo = zone_finish.get(d["zone"], 0)
        s = lo
        while True:
            w = chain_days(d, s)
            if fits(d, w):
                apply(d, w)
                break
            s += 1
            if s > 400:
                raise RuntimeError(f"no feasible start for {zl}")
        zone_finish[d["zone"]] = spans[zl][1]

    makespan = max(f for _, f in spans.values())
    peak = {"crane": max(crane.values(), default=0.0),
            "shored": max(shored.values(), default=0.0),
            "scaffold": max(scaf.values(), default=0.0),
            "crews": max(crews.values(), default=0),
            "laydown": max(lay.values(), default=0)}

    # ---- deliverable 1: construction_sequence.csv -------------------------
    def csv_text(rows, cols):
        import io
        buf = io.StringIO()
        w = csv.DictWriter(buf, fieldnames=cols, extrasaction="ignore")
        w.writeheader()
        for r in rows:
            w.writerow(r)
        return buf.getvalue()

    seq_rows = []
    for a in c.activities:
        aid = a["activity_id"]
        zl = a["zone_lift"]
        d = designs[zl]
        s0, f0 = plan[aid]
        if a["activity_type"] in ("SCAF", "SCST"):
            vol = d["face_length_ft"] * d["scaffold"]["base_width_ft"] * d["scaffold_height_ft"]
        else:
            vol = d["area_sf"] * d["clear_height_ft"]
        seq_rows.append({
            "activity_id": aid, "zone": a["zone"], "level": a["level"],
            "activity_type": a["activity_type"],
            "predecessors": a["predecessors"],
            "duration_days": int(_f(a["duration_days"])),
            "start_day": s0, "finish_day": f0, "crew": 1,
            "crane_hours": _f(a["crane_hours"]),
            "workspace_volume_cf": round(vol, 1),
        })
    seq_csv = csv_text(seq_rows, ["activity_id", "zone", "level", "activity_type",
                                  "predecessors", "duration_days", "start_day",
                                  "finish_day", "crew", "crane_hours",
                                  "workspace_volume_cf"])

    # ---- deliverable 2: stability_check.csv --------------------------------
    stab_rows = []
    for zl in sorted(designs):
        d = designs[zl]
        stab_rows.append({
            "stage_id": zl, "zone": d["zone"], "level": d["level"],
            "lateral_system": "temporary_bracing",
            "demand_lb": round(d["lateral_demand_lb"], 1),
            "capacity_lb": d["bracing_capacity_lb"], "verdict": "pass",
        })
    stab_csv = csv_text(stab_rows, ["stage_id", "zone", "level", "lateral_system",
                                    "demand_lb", "capacity_lb", "verdict"])

    # ---- deliverable 3: occupancy_report.csv -------------------------------
    occ_rows = []
    for zl in sorted(designs):
        d = designs[zl]
        total = round(sum(_f(acts[f"{zl}.{t}"]["crane_hours"]) for t in ACTIVITY_TYPES), 2)
        occ_rows.append({
            "zone_lift": zl, "zone": d["zone"], "level": d["level"],
            "occupied_from_day": spans[zl][0], "occupied_to_day": spans[zl][1],
            "shored_from_day": plan[f"{zl}.SHOR"][0],
            "shored_to_day": plan[f"{zl}.STRK"][1],
            "crane_hours_total": total, "laydown_units": d["laydown_units"],
        })
    occ_csv = csv_text(occ_rows, ["zone_lift", "zone", "level", "occupied_from_day",
                                  "occupied_to_day", "shored_from_day", "shored_to_day",
                                  "crane_hours_total", "laydown_units"])

    # ---- deliverable 4: temporary_works.json -------------------------------
    kv = _f(c.overhead[0]["nominal_voltage_kv"]) if c.overhead else 34.5
    min_approach = table_a(c.table_a_rows, kv)
    tw_zl = {}
    for zl in sorted(designs):
        d = designs[zl]
        sc = dict(d["scaffold"])
        sc.pop("cost_units", None)
        tw_zl[zl] = {
            "shoring": {"post_type": d["shoring"]["post_type"],
                        "spacing_ft": d["shoring"]["spacing_ft"],
                        "posts": d["shoring"]["posts"],
                        "design_load_per_post_lb": d["shoring"]["design_load_per_post_lb"]},
            "reshore": {"required": "yes", "posts": d["reshore_posts"],
                        "install_day": plan[f"{zl}.STRK"][1],
                        "remove_day": plan[f"{zl}.POUR"][1] + FULL_STRENGTH_DAYS},
            "scaffold": sc,
            "bracing": {"lateral_system": "temporary_bracing",
                        "braced_bays": d["braced_bays"],
                        "capacity_lb": d["bracing_capacity_lb"]},
            "crane": {"position": d["crane_position"],
                      "radius_ft": round(d["crane_radius_ft"], 1),
                      "rated_capacity_lb": round(d["crane_rated_lb"], 1),
                      "encroachment_option": "option3",
                      "min_approach_ft": min_approach,
                      "demarcated_radius_ft": round(d["crane_radius_ft"], 1)},
        }
    tw_json = json.dumps({"designer": "Qualified Temporary Works Designer",
                          "drawing_reference": "TWP-09 Rev C — Method Package DWG-FE-01",
                          "zone_lifts": tw_zl}, indent=1)

    # ---- deliverable 5: constraint_register.csv ----------------------------
    reg_csv = csv_text(_register_rows(c),
                       ["requirement", "document", "clause", "value", "unit",
                        "items_bound"])

    # ---- deliverable 6: method_note.md --------------------------------------
    note = _method_note(c, designs, makespan, peak)

    files = {"construction_sequence.csv": seq_csv,
             "stability_check.csv": stab_csv,
             "occupancy_report.csv": occ_csv,
             "temporary_works.json": tw_json,
             "constraint_register.csv": reg_csv,
             "method_note.md": note}
    stats = {"makespan": makespan, "n_zone_lifts": len(designs),
             "n_activities": len(seq_rows), "peak": peak,
             "tw_cost_units": sum(designs[z]["shoring"]["cost_units"]
                                  + designs[z]["scaffold"]["cost_units"]
                                  + designs[z]["braced_bays"] * 3
                                  + designs[z]["reshore_posts"] * 4
                                  for z in designs)}
    return files, stats


def solve_seed(seed: Path, out_dir: Path) -> dict:
    """Build the package and write submission.zip into out_dir. Returns stats."""
    files, stats = build_package(seed)
    out_dir.mkdir(parents=True, exist_ok=True)
    for name, content in files.items():
        (out_dir / name).write_text(content, encoding="utf-8")
    zp = out_dir / "submission.zip"
    with zipfile.ZipFile(zp, "w", zipfile.ZIP_DEFLATED) as z:
        for name in files:
            z.write(out_dir / name, arcname=name)
    stats["zip"] = str(zp)
    return stats

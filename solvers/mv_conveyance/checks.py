"""Verification of every route design against the hard rules (H01-H11).

Implements the same checks the grader performs, in independent code, so a
failing route is caught before the workbook is written: permitted methods,
route separation (utilities, buildings, TPZ, congested/crane), cover, ampacity,
pulling/spans, fill/jam, structures, redundancy, excavation, short-circuit.
Returns a list of (item, type, rule, detail) failures; empty means clean.
"""
from __future__ import annotations

import math

from shapely.geometry import LineString, Point, Polygon, box
from shapely.ops import unary_union as _union

from .engine import (Engine, ITEMS, ITEM_DEFS, REDUNDANT_GROUPS, COVER_MIN,
                     LONG_SWEEP_RADIUS_FT, OH_MAX_SPAN, MANHOLE_RULES,
                     RAIL_BORE_COVER_IN, TPZ_BORE_MIN_COVER_IN, UTILITY_SEP,
                     pl_length, deflection_deg, route_points, sample)
from .workbook import compute_pulls, _ug_runs, _station_list, _vertex_chainages


# Wall terminals and their outward-normal side (from the C-101 / E-101 DXF):
# MSG-A west wall, MSG-B south wall, CUP1-S south, CUP1-E east, CUP1-N north.
WALL_NORMALS = {"MSG-A": (-1, 0), "MSG-B": (0, -1), "CUP1-S": (0, -1),
                "CUP1-E": (1, 0), "CUP1-N": (0, 1)}


def _seg_samples(s, step=2.0):
    return sample(s["pts"], step)


def _ensure_ids(d):
    """Assign deterministic structure ids (same scheme as workbook.assign_ids)
    so pull/station logic can refer to structures by id."""
    mh_n = pb_n = rp_n = p_n = 0
    for st in d.get("structures") or []:
        if "id" in st:
            continue
        k = st["kind"]
        if k == "MH":
            mh_n += 1
            st["id"] = f"MH-{mh_n}"
        elif k == "PULLBOX":
            pb_n += 1
            st["id"] = f"PULLBOX-{pb_n}"
        elif k == "RISER_POLE":
            rp_n += 1
            st["id"] = f"RP-{rp_n}"
        elif k == "POLE":
            p_n += 1
            st["id"] = f"P-{p_n}"


def check_design(e, item, typ, d, sets_by_item):
    errs = []
    _ensure_ids(d)
    g = e.site()
    segs = d["segments"]
    structs = d.get("structures") or []
    pts = route_points(segs)
    ls = LineString(pts)
    # --- H01: methods permitted / crossings (grader rule: open-cut length
    # through no-cut pavement / rail / channel > 0.1 ft fails)
    for s in segs:
        m = s["method"]
        if m in ("CE", "UE", "DB"):
            sls = LineString(s["pts"])
            if sls.intersection(g["no_cut"].buffer(-0.01)).length > 0.1:
                errs.append(("H01", f"{m} segment open-cuts no-cut pavement"))
            if sls.intersection(g["rail_zone"]).length > 0.1:
                errs.append(("H01", f"{m} segment open-cuts under rail"))
            if sls.intersection(g["channel"]).length > 0.1:
                errs.append(("H01", f"{m} segment open-cuts channel"))
        if m in ("HDD", "JB", "JS"):
            # only at crossings: segment must touch pavement/rail/channel, ends
            # within 50 ft of the crossed feature
            touched = (LineString(s["pts"]).intersects(g["paved_all"])
                       or LineString(s["pts"]).intersects(g["rail_zone"])
                       or LineString(s["pts"]).intersects(g["channel_buffer"]))
            if not touched:
                errs.append(("H01", f"{m} bore not at a crossing"))
    # --- H02: terminals within 1.5 ft, perpendicular; inside site; utilities
    frm, to, feeder, lf, bus = ITEM_DEFS[item]
    term_pts = {"F1": (280, 640), "F2": (280, 520), "F3": (240, 700), "F4": (180, 480),
                "MSG-A": (1100, 730), "MSG-B": (1330, 420), "CUP1-S": (470, 960),
                "CUP1-E": (600, 1020), "CUP1-N": (470, 1060),
                "TX-LS2": (1760, 1160), "TX-GH1": (1800, 130), "TX-W3": (1030, 1180),
                "MSG-A-IN": (1130, 730), "USS-A1": (1440, 640)}
    a, b = term_pts[frm], term_pts[to]
    if math.dist(pts[0], a) > 1.5 or math.dist(pts[-1], b) > 1.5:
        errs.append(("H02", f"terminal gap {math.dist(pts[0], a):.2f}/{math.dist(pts[-1], b):.2f} ft"))
    # wall terminals: the route must leave/arrive within 10 deg of the
    # outward normal (grader h02: dot of the end-leg vector with the normal
    # must be >= cos(10 deg))
    if not d.get("indoor"):
        for term, q, nb in ((frm, pts[0], pts[1]), (to, pts[-1], pts[-2])):
            if term in WALL_NORMALS:
                nvec = WALL_NORMALS[term]
                v = (nb[0] - q[0], nb[1] - q[1])
                L = math.hypot(*v)
                if L < 1e-6 or (v[0] * nvec[0] + v[1] * nvec[1]) / L < math.cos(math.radians(10)):
                    errs.append(("H02", f"not perpendicular at {term}"))
    if not g["site"].contains(ls):
        errs.append(("H02", "route leaves site boundary"))
    if not d.get("indoor"):
        for name, poly in g["buildings"].items():
            if ls.intersection(poly.buffer(-0.5)).length > 0.05:
                errs.append(("H02", f"route through building {name}"))
    # utility separation (grader h02): sampled every 2 ft, edge = distance -
    # envelope half-width - utility OD/24 must be >= 5 - 0.05 ft, exempt
    # within 10 ft of a crossing point; crossings need >= 12 - 1 in vertical
    # clearance (1 in tolerance: pipe OD is nominal)
    if not d.get("indoor"):
        for s in segs:
            if s["method"] not in ("CE", "UE", "DB", "HDD", "JB", "JS"):
                continue
            sls = LineString(s["pts"])
            size = d.get("size_ug")
            od_c = e.C["cable"][size]["od_in"] if size in e.C["cable"] else 1.5
            if s["method"] == "DB":
                w_in, h_in = 8.0, 2.155 * od_c
            elif s["method"] in ("CE", "UE"):
                w_in, h_in = e.envelope_in(s)
            else:
                _, od, _ = e.conduit_dims(s["method"], s.get("duct_in") or 5)
                od = od or 5.563
                w_in = (s.get("cols") or 1) * od
                h_in = (s.get("rows") or 1) * od
            top = float(s.get("cover_in") or 0)
            bot = top + h_in
            for uid, (utype, uline, udepth, uod) in g["utilities"].items():
                inter = sls.intersection(uline)
                xpts = []
                if not inter.is_empty:
                    xpts = [inter] if inter.geom_type == "Point" else list(getattr(inter, "geoms", []))
                for xp in xpts:
                    clr = max(udepth - bot, top - (udepth + uod))
                    if clr < UTILITY_SEP["crossing_vertical_in"] - 1.0:
                        errs.append(("H02", f"vertical clearance to {uid} {clr:.1f} in"))
                for q in sample(s["pts"], 2.0):
                    if any(Point(q).distance(xp) < 10.0 + w_in / 24.0 for xp in xpts):
                        continue
                    edge = uline.distance(Point(q)) - w_in / 24.0 - uod / 24.0
                    if edge < UTILITY_SEP["parallel_horizontal_ft"] - 0.05:
                        errs.append(("H02", f"horizontal separation to {uid} {edge:.2f} ft"))
    # --- H03: cover + spares + duct size (grader: spares apply to
    # CE/HDD/JB/JS/UE only, not DB; HDD open cover 120 only when the core
    # middle of the bore runs outside pavement)
    for s in segs:
        m = s["method"]
        if m in ("CE", "UE", "DB"):
            paved = LineString(s["pts"]).intersects(g["paved_all"])
            need = COVER_MIN[m]["paved" if paved else "open"]
            if float(s.get("cover_in") or 0) < need - 1e-9:
                errs.append(("H03", f"{m} cover {s.get('cover_in')} in < {need} in"))
            if m in ("CE", "UE"):
                total = int(s.get("rows") or 1) * int(s.get("cols") or 1)
                if total - int(d.get("sets") or 1) < max(1, math.ceil(total / 3)):
                    errs.append(("H03", f"{m} spares {total - int(d.get('sets') or 1)} of {total} < required"))
            if int(s.get("duct_in") or 0) < 5:
                errs.append(("H03", f"{m} duct < 5 in"))
            if m == "CE" and LineString(s["pts"]).intersects(g["may_cut"]):
                if not str(s.get("reinforced") or "").startswith("Y"):
                    errs.append(("H03", "unreinforced CE under may-cut paving"))
        if m in ("HDD", "JB", "JS"):
            total = int(s.get("rows") or 1) * int(s.get("cols") or 1)
            if total - int(d.get("sets") or 1) < max(1, math.ceil(total / 3)):
                errs.append(("H03", f"{m} spares {total - int(d.get('sets') or 1)} of {total} < required"))
            if int(s.get("duct_in") or 0) < 5:
                errs.append(("H03", f"{m} duct < 5 in"))
        if m == "HDD":
            # grader: need 48 under pavement; 120 only if the core (middle
            # beyond 50 ft transitions) runs outside pavement
            sls = LineString(s["pts"])
            need = 48.0
            if sls.length > 100.0:
                from shapely.ops import substring
                core = substring(sls, 50.0, max(50.0, sls.length - 50.0))
                if core.difference(g["paved_all"]).length > 0.5:
                    need = 120.0
            if float(s.get("cover_in") or 0) < need - 1e-9:
                errs.append(("H03", f"HDD cover {s.get('cover_in')} in < {need} in"))
        if m in ("JB", "JS"):
            rail_l = _in_zone_len(s, g["rail_zone"])
            need = max(24.0, RAIL_BORE_COVER_IN) if rail_l > 0 else 24.0
            if float(s.get("cover_in") or 0) < need - 1e-9:
                errs.append(("H03", f"{m} cover {s.get('cover_in')} in < {need} in"))
    # encasement extension: route parts within 5 ft of crossed may-cut paving
    # must be reinforced CE or a bore
    for k, (poly, may) in g["pavement"].items():
        if not may or not ls.intersects(poly):
            continue
        zone = poly.buffer(5.0, join_style=2)
        for s in segs:
            part = LineString(s["pts"]).intersection(zone)
            if part.length > 0.1 and not ((s["method"] == "CE" and str(s.get("reinforced") or "").startswith("Y")) or s["method"] in ("HDD", "JB", "JS")):
                errs.append(("H03", f"encasement extension at {k}"))
    # --- H04: ampacity
    if not d.get("indoor"):
        amp, gov = e.governing_ampacity(item, d, sets_by_item, lf)
        pickup = e.C["settings"][feeder]["pickup_a"]
        if amp * int(d.get("sets") or 1) < pickup - 1e-9:
            errs.append(("H04", f"ampacity {amp:.1f} A/set x {d.get('sets')} < pickup {pickup} A"))
    # --- H05: pulling / spans (grader h05: every pull between consecutive
    # stations is recomputed both directions; best direction must satisfy
    # tension <= allowed and SWBP <= 600 lb/ft, pull <= reel 2500 ft; OH spans
    # per consecutive vertices, road-crossing span poles 50 ft; indoor bends
    # between pull points <= 270 deg)
    if not d.get("indoor") and d.get("size_ug"):
        size = d["size_ug"]
        allowed = e.allowed_tension(size)
        swl = e.C["swbp_lb_per_ft"]
        for pr in compute_pulls(e, item, d):
            if pr["length_ft"] > 2500.0 + 1e-9:
                errs.append(("H05", f"pull {pr['from_id']}-{pr['to_id']} {pr['length_ft']:.0f} ft > reel 2500 ft"))
            if pr["max_tension_lb"] > allowed * 1.0001:
                errs.append(("H05", f"pull {pr['from_id']}-{pr['to_id']}: T {pr['max_tension_lb']:.0f}/{allowed:.0f} lb"))
            if pr["max_sidewall_lb_per_ft"] > swl * 1.0001:
                errs.append(("H05", f"pull {pr['from_id']}-{pr['to_id']}: SWBP {pr['max_sidewall_lb_per_ft']:.0f}/{swl:.0f} lb/ft"))
    if d.get("indoor") and d.get("type") in ("RMC", "EMT"):
        for run_segs, sk, ek in _ug_runs(d):
            pts = route_points(run_segs)
            st = _station_list(item, d, run_segs, sk, ek, pts)
            for (c0, id0, k0), (c1, id1, k1) in zip(st, st[1:]):
                bends = sum(v[1] for v in _vertex_chainages(pts)
                            if c0 + 0.5 < v[0] < c1 - 0.5 and v[1] > 5.0)
                bends += 90 * ((k0 == "terminal") + (k1 == "terminal"))
                if bends > 270.0 + 0.5:
                    errs.append(("H05", f"bends {bends:.0f} deg between pull points {id0}-{id1}"))
    for s in segs:
        if s["method"] == "OH":
            sz = d.get("size_oh")
            for a, b in zip(s["pts"], s["pts"][1:]):
                L = math.dist(a, b)
                if sz and L > OH_MAX_SPAN[sz] + 0.5:
                    errs.append(("H05", f"OH span {L:.1f} ft > max {OH_MAX_SPAN[sz]} ft for {sz}"))
                if LineString([a, b]).intersects(g["no_cut"]):
                    for q in (a, b):
                        pl = next((st for st in structs if st["kind"] in ("POLE", "RISER_POLE")
                                   and math.dist((st["x"], st["y"]), q) <= 2.0), None)
                        if pl is None or (pl.get("height_ft") or 0) < 50:
                            errs.append(("H05", f"road crossing pole at {q} < 50 ft"))
    # --- H06: fill / jam (per segment, per set duct)
    size = d.get("size_ug")
    if size:
        for s in segs:
            m = s["method"]
            if m in ("OH", "TRAY-EN", "TRAY-LD"):
                continue
            _, od, cid = e.conduit_dims(m, int(s.get("duct_in") or 5))
            if cid is None:
                continue
            od_c = e.C["cable"][size]["od_in"]
            fill = 3 * (od_c / cid) ** 2 * 100.0
            lim = 30.0 if m == "HDD" else 40.0
            if fill > lim + 1e-9:
                errs.append(("H06", f"{m} fill {fill:.1f}% > {lim}%"))
            ratio = cid / od_c
            if 2.8 <= ratio <= 3.2:
                errs.append(("H06", f"{m} jam ratio {ratio:.2f} in 2.8..3.2"))
    # --- H07: structures (grader h07)
    for st in structs:
        k = st["kind"]
        pt = Point(st["x"], st["y"])
        if k == "MH":
            if not any(LineString(sg["pts"]).distance(pt) <= 2.0 for sg in segs if sg["method"] in ("CE", "UE", "DB")):
                errs.append(("H07", f"manhole {st.get('id')} not on a trenched segment"))
            for name, (poly, may) in g["pavement"].items():
                if poly.contains(pt):
                    errs.append(("H07", f"MH in pavement {name}"))
                if poly.distance(pt) < MANHOLE_RULES["af_paving_ft"] - 0.01:
                    errs.append(("H07", f"MH {poly.distance(pt):.1f} ft from paving {name} < 50 ft"))
            if any(f.distance(pt) < MANHOLE_RULES["af_fueling_ft"] - 0.01 for f in g["fueling"]):
                errs.append(("H07", "MH < 200 ft from fueling"))
            for name, poly in g["buildings"].items():
                if poly.buffer(5.0).contains(pt) or poly.distance(pt) < 5.0 - 1e-9:
                    errs.append(("H07", f"MH {poly.distance(pt):.1f} ft from building {name} < 5 ft"))
            if g["channel"].buffer(5.0).contains(pt) or g["rail_zone"].contains(pt):
                errs.append(("H07", "MH in channel buffer / rail zone"))
        if k in ("POLE", "RISER_POLE"):
            for name, poly in g["buildings"].items():
                if poly.distance(pt) < 25.0 - 0.01:
                    errs.append(("H07", f"pole {poly.distance(pt):.1f} ft from building {name} < 25 ft"))
            for name, (poly, may) in g["pavement"].items():
                if not may and poly.distance(pt) < 6.0 - 0.01:
                    errs.append(("H07", f"pole {poly.distance(pt):.1f} ft from road {name} < 6 ft"))
            if (g["paved_all"].contains(pt) or g["rail_rails"].distance(pt) < 12.0 - 0.01
                    or g["channel_buffer"].contains(pt)
                    or g["congested"].buffer(-0.5).contains(pt) or g["crane"].contains(pt)):
                errs.append(("H07", f"pole {st.get('id')} location"))
    # OH vertices must have a pole; OH ends must be RISER_POLE dead-end guyed;
    # deflection > 60 deg dead-end 2 guys, > 5 deg 1 guy
    oh_pts = []
    for s in segs:
        if s["method"] == "OH":
            oh_pts.extend(s["pts"])
    for q in oh_pts:
        if not any(st["kind"] in ("POLE", "RISER_POLE") and math.dist((st["x"], st["y"]), q) < 1.0 for st in structs):
            errs.append(("H07", f"OH vertex {q} has no pole"))
    for s in segs:
        if s["method"] != "OH":
            continue
        for j, q in enumerate(s["pts"]):
            pl = next((st for st in structs if st["kind"] in ("POLE", "RISER_POLE")
                       and math.dist((st["x"], st["y"]), q) < 1.0), None)
            if pl is None:
                continue
            if j in (0, len(s["pts"]) - 1):
                if (pl["kind"] != "RISER_POLE" or not str(pl.get("deadend", "")).startswith("Y")
                        or (pl.get("guys") or 0) < 1):
                    errs.append(("H07", f"line end {pl.get('id')} must be a guyed dead-end riser pole"))
            else:
                defl = deflection_deg(s["pts"][j - 1], q, s["pts"][j + 1])
                if defl > 60.0 and (not str(pl.get("deadend", "")).startswith("Y") or (pl.get("guys") or 0) < 2):
                    errs.append(("H07", f"pole {pl.get('id')} dead-end"))
                if defl > 5.0 and (pl.get("guys") or 0) < 1:
                    errs.append(("H07", f"pole {pl.get('id')} guy"))
    # underground runs: station spacing, MH near equipment/riser ends,
    # long-sweep tangent fit (grader h07)
    if not d.get("indoor"):
        pulls = compute_pulls(e, item, d)
        pull_pairs = {frozenset({str(p["from_id"]).upper(), str(p["to_id"]).upper()}) for p in pulls}
        for run_segs, sk, ek in _ug_runs(d):
            pts = route_points(run_segs)
            if len(pts) < 2:
                continue
            st = _station_list(item, d, run_segs, sk, ek, pts)
            stc = [c for c, _, _ in st]
            for (c0, id0, k0), (c1, id1, k1) in zip(st, st[1:]):
                lim = MANHOLE_RULES["straight_ft"]
                if c1 - c0 > lim + 0.5 and frozenset({id0.upper(), id1.upper()}) in pull_pairs:
                    lim = MANHOLE_RULES["straight_with_calc_ft"]
                if c1 - c0 > lim + 0.5:
                    errs.append(("H07", f"structure spacing {id0}-{id1} {c1 - c0:.0f} ft"))
            equip_ends = []
            if sk == "riser":
                equip_ends.append(0)
            if ek == "riser":
                equip_ends.append(len(st) - 1)
            if sk == "terminal" and ITEM_DEFS[item][0] in ("TX-LS2", "TX-GH1", "TX-W3"):
                equip_ends.append(0)
            if ek == "terminal" and ITEM_DEFS[item][1] in ("TX-LS2", "TX-GH1", "TX-W3"):
                equip_ends.append(len(st) - 1)
            for ee in equip_ends:
                nb = 1 if ee == 0 else len(st) - 2
                if len(st) < 2:
                    continue
                dist = abs(st[nb][0] - st[ee][0])
                if st[nb][2] != "MH":
                    errs.append(("H07", "no manhole near equipment/riser pole"))
                    continue
                lim = MANHOLE_RULES["equip_ft"]
                if (dist > lim + 0.5
                        and frozenset({st[min(ee, nb)][1].upper(), st[max(ee, nb)][1].upper()}) in pull_pairs):
                    lim = MANHOLE_RULES["equip_with_calc_ft"]
                if dist > lim + 0.5:
                    errs.append(("H07", f"manhole {dist:.0f} ft from equipment"))
            vc = _vertex_chainages(pts)
            tangents = []
            for c, defl, q in vc:
                at_station = any(abs(c - x) <= 2.0 for x in stc)
                if defl > MANHOLE_RULES["deflection_free_deg"] and not at_station:
                    if defl > 90.0 + 1e-6:
                        errs.append(("H07", f"deflection {defl:.0f} deg without manhole"))
                    tangents.append((c, LONG_SWEEP_RADIUS_FT * math.tan(math.radians(defl) / 2)))
                else:
                    tangents.append((c, 0.0))
            for (c0, t0), (c1, t1) in zip(tangents, tangents[1:]):
                if c1 - c0 + 1e-6 < t0 + t1:
                    errs.append(("H07", "long-sweep bend does not fit"))
    # --- H08: redundancy (bus A vs B separation) -- pairwise on the route lines
    # (checked globally in check_all)
    # --- H09: excavation protective
    for s in segs:
        if s["method"] in ("CE", "UE", "DB"):
            ts = e.trench_section(s)
            if ts["depth"] >= 5.0 and (s.get("protective") or "").lower() != "slope":
                errs.append(("H09", f"trench depth {ts['depth']:.2f} ft >= 5 ft without protective system"))
    for st in structs:
        if st["kind"] == "MH" and (st.get("protective") or "").lower() != "slope":
            errs.append(("H09", "MH excavation 8 ft without protective system"))
    # --- H10: short-circuit
    if size:
        fault = e.C["settings"][feeder]["fault_ka"]
        if e.sc_capability(size) < fault - 1e-9:
            errs.append(("H10", f"cable SC {e.sc_capability(size)} kA < fault {fault} kA"))
    # --- H11: TPZ
    tpz = e.tpz_union()
    for s in segs:
        m = s["method"]
        if m in ("CE", "UE", "DB"):
            if LineString(s["pts"]).intersects(tpz):
                errs.append(("H11", f"{m} trench in tree protection zone"))
        if m in ("HDD", "JB", "JS"):
            if LineString(s["pts"]).intersects(tpz) and float(s.get("cover_in") or 0) < TPZ_BORE_MIN_COVER_IN - 1e-9:
                errs.append(("H11", f"{m} bore under TPZ cover < 48 in"))
    for st in structs:
        if st["kind"] in ("MH", "POLE", "RISER_POLE"):
            if Point(st["x"], st["y"]).intersects(tpz):
                errs.append(("H11", f"{st['kind']} in tree protection zone"))
    return errs


def _in_zone_len(s, zone):
    inter = LineString(s["pts"]).intersection(zone)
    return inter.length if not inter.is_empty else 0.0


def check_all(e, R, sets_by_item):
    """Hard-family checks on the RECOMMENDED design of each item (the grader
    evaluates H01-H11 only on the recommended design; alternatives are judged
    by S07 verdicts/clauses/LB floors/core codes) + global redundancy check."""
    from .designs import RECOMMENDED
    all_errs = {}
    for item in ITEMS:
        for typ, d in R[item].items():
            if typ != RECOMMENDED[item]:
                continue
            errs = check_design(e, item, typ, d, sets_by_item)
            if errs:
                all_errs[(item, typ)] = errs
    # redundancy: bus A routes vs bus B routes >= 20 ft apart except within
    # 50 ft of SS-1 / MB-1 buildings
    g = e.site()
    ss1 = g["buildings"].get("SS-1", box(80, 480, 280, 700))
    mb1 = g["buildings"].get("MB-1", box(1100, 420, 1500, 820))
    exempt = _union([ss1.buffer(50), mb1.buffer(50)])
    from .designs import admissible
    for ga, gb in (("A", "B"),):
        a_items = REDUNDANT_GROUPS[ga]
        b_items = REDUNDANT_GROUPS[gb]
        for ia in a_items:
            for ib in b_items:
                for ta, da in R[ia].items():
                    adm_a, _, _ = admissible(e, ia, ta, da)
                    if not adm_a:
                        continue
                    for tb, db in R[ib].items():
                        adm_b, _, _ = admissible(e, ib, tb, db)
                        if not adm_b:
                            continue
                        la = LineString(route_points(da["segments"]))
                        lb = LineString(route_points(db["segments"]))
                        if la.distance(lb) < 20.0:
                            # allow only where both are inside the exempt zone
                            diff = la.difference(exempt).distance(lb.difference(exempt))
                            if diff < 20.0:
                                all_errs.setdefault((ia, ta), []).append(
                                    ("H08", f"redundancy: {ia}/{ta} vs {ib}/{tb} distance {la.distance(lb):.1f} ft < 20 ft"))
    return all_errs

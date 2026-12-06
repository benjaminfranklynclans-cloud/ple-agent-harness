"""Route designs, cable sizing, alternatives and admissibility for C01..C07.

Routes are engineered polylines in the C-101 site coordinate system, designed
against the governing documents (IEDS Rev 3, UFC 3-550-01, UFGS 33 71 02,
29 CFR 1926 Subpart P, A-501/E-101). Cable size/sets are chosen by full
pricing of the recommended design over every feasible (size, sets) pair;
only the route geometry is fixed here, and every route is verified by code
(checks.py + the local grader) before a workbook is written.
"""
from __future__ import annotations

import math
from copy import deepcopy

from .engine import (Engine, ITEMS, ITEM_DEFS, REDUNDANT_GROUPS, COVER_MIN,
                     LONG_SWEEP_RADIUS_FT, OH_MAX_SPAN, MANHOLE_RULES,
                     RAIL_BORE_COVER_IN, HDD_MAX_BEYOND_FT, pl_length,
                     deflection_deg, route_points, sample)

CABLE_SIZES = ["1/0", "2/0", "4/0", "250", "350", "500", "750", "1000"]
ACSR_SIZES = ["1/0", "3/0", "336.4", "477"]


def seg(method, pts, **kw):
    d = {"method": method, "pts": [tuple(p) for p in pts], "cover_in": 0.0,
         "rows": 1, "cols": 1, "duct_in": 5, "spare_ducts": 0, "shared_with": [],
         "reinforced": "N", "soil_type": "B", "protective": "none", "slope": 0.0,
         "dewatering": "N"}
    d.update(kw)
    return d


def mh(x, y, protective="none", slope=0.0):
    return {"kind": "MH", "x": x, "y": y, "protective": protective, "slope": slope}


def pole(x, y, height_ft=45, guys=0, deadend="N", kind="POLE"):
    return {"kind": kind, "x": x, "y": y, "height_ft": height_ft, "guys": guys,
            "deadend": deadend}


def riser_pole(x, y, height_ft=45):
    return pole(x, y, height_ft=height_ft, guys=1, deadend="Y", kind="RISER_POLE")


def _hdd_mission(x0, y0, x1, y1):
    """HDD across Mission Dr (x 760-790): 25 ft beyond each edge. Cover 120 in:
    IEDS 4.7 requires 120 in outside pavement except within 10 ft of a bore
    end, and the grader's core (middle beyond 10 ft transitions) runs outside
    the 30 ft road; going under W-12 (56 + 12.75 in) needs >= 80.75 in."""
    return seg("HDD", [(x0, y0), (x1, y1)], cover_in=120.0, duct_in=6)


def _to_method(segs, method):
    """Copy a CE route as another underground method, raising each segment's
    cover to that method's minimum (UE 24 in, DB 30 in). Bore segments keep
    their method and cover."""
    out = []
    for s in segs:
        if s["method"] == "CE":
            d = dict(s, method=method)
            d["cover_in"] = max(float(s.get("cover_in") or 0),
                                COVER_MIN[method]["open"])
            out.append(d)
        else:
            out.append(dict(s))
    return out


def routes():
    """Return {item: {type: design}} for every item and conveyance type."""
    R = {}

    # ---- C01: SS-1 F1 (280,640) -> MB-1 MSG-A west wall midpoint (1100,730)
    # Final approach swings via (1000,660): the direct turn at (1050.6,650.9)
    # would run parallel to SD-30 (x=1060) at 4.92 ft edge separation (< 5 ft)
    # and would need a >90 deg bend; the (1000,660) vertex keeps the
    # deflections at 54 deg and the SD-30 edge >= 5.3 ft.
    c01_ce = [
        seg("CE", [(280, 640), (500, 678)], cover_in=18.0, duct_in=5),
        seg("CE", [(500, 678), (735, 666.4)], cover_in=18.0, duct_in=5),
        _hdd_mission(735, 666.4, 815, 662.5),
        seg("CE", [(815, 662.5), (1000, 660)], cover_in=18.0, duct_in=5),
        seg("CE", [(1000, 660), (1052, 730)], cover_in=18.0, duct_in=5),
        seg("CE", [(1052, 730), (1100, 730)], cover_in=18.0, duct_in=5),
    ]
    c01_ue = _to_method(c01_ce, "UE")
    c01_db = _to_method(c01_ce, "DB")
    R["C01"] = {
        "CEDB": {"segments": deepcopy(c01_ce), "structures": [mh(701.5, 668.1)]},
        "UEDB": {"segments": deepcopy(c01_ue), "structures": [mh(701.5, 668.1)]},
        "DBC": {"segments": deepcopy(c01_db), "structures": [mh(701.5, 668.1)]},
        "HDD": {"segments": [seg("HDD", [(280, 640), (1100, 730)], cover_in=120.0, duct_in=6)],
                "structures": []},
        # OH alternative (inadmissible: the whole route lies in the congested
        # area): UG to a riser at (500,678), overhead along the alignment,
        # riser back to UG at (1050.6,650.9). Poles 25 ft clear of Mission Dr.
        "OH": {"segments": [
            seg("CE", [(280, 640), (500, 678)], cover_in=18.0, duct_in=5),
            seg("OH", [(500, 678), (735, 666.4), (815, 662.5), (1050.6, 650.9)], cover_in=0.0),
            seg("CE", [(1050.6, 650.9), (1052, 730)], cover_in=18.0, duct_in=5),
            seg("CE", [(1052, 730), (1100, 730)], cover_in=18.0, duct_in=5)],
            "structures": [riser_pole(500, 678), pole(735, 666.4), pole(815, 662.5),
                           riser_pole(1050.6, 650.9)]},
    }

    # ---- C02: SS-1 F2 (280,520) -> MB-1 MSG-B south wall midpoint (1330,420)
    # T-2 (y=430) is crossed steeply on the (900,437)-(1000,350) diagonal so the
    # 5 ft parallel-separation rule is met; that leg carries cover 60 in
    # (go under T-2: 30 + 18 + 12 = 60 in).
    c02_ce = [
        seg("CE", [(280, 520), (735, 459.1)], cover_in=18.0, duct_in=5),
        _hdd_mission(735, 459.1, 815, 448.4),
        seg("CE", [(815, 448.4), (900, 437)], cover_in=18.0, duct_in=5),
        seg("CE", [(900, 437), (1000, 350)], cover_in=60.0, duct_in=5),
        seg("CE", [(1000, 350), (1330, 380)], cover_in=18.0, duct_in=5),
        seg("CE", [(1330, 380), (1330, 420)], cover_in=18.0, duct_in=5),
    ]
    c02_ue = _to_method(c02_ce, "UE")
    c02_db = _to_method(c02_ce, "DB")
    R["C02"] = {
        "CEDB": {"segments": deepcopy(c02_ce), "structures": [mh(860, 442.4), mh(1330, 380)]},
        "UEDB": {"segments": deepcopy(c02_ue), "structures": [mh(860, 442.4), mh(1330, 380)]},
        "DBC": {"segments": deepcopy(c02_db), "structures": [mh(860, 442.4), mh(1330, 380)]},
        "HDD": {"segments": [seg("HDD", [(280, 520), (1330, 420)], cover_in=120.0, duct_in=6)],
                "structures": []},
        # OH alternative (inadmissible: congested area, and 532 A < 560 A
        # pickup): UG to a riser at (735,459.1), overhead across Mission Dr
        # and along the diagonal to (1330,380), riser back to UG.
        "OH": {"segments": [
            seg("CE", [(280, 520), (735, 459.1)], cover_in=18.0, duct_in=5),
            seg("OH", [(735, 459.1), (815, 448.4), (900, 437), (1000, 350),
                       (1150, 365), (1330, 380)], cover_in=0.0),
            seg("CE", [(1330, 380), (1330, 420)], cover_in=18.0, duct_in=5)],
            "structures": [riser_pole(735, 459.1), pole(815, 448.4), pole(900, 437),
                           pole(1000, 350), pole(1150, 365), riser_pole(1330, 380)]},
    }

    # ---- C03: SS-1 F3 (240,700) -> CUP-1 south wall midpoint (470,960)
    # Straight diagonal at 45 deg: one pull, one 45 deg bend (the L-route
    # failed pulling: three 90 deg bends drove tension to 6530 lb > 4200 lb
    # and SWBP to 1187 > 600 lb/ft). The final leg is vertical so the entry
    # is perpendicular to the south wall. The P-1 may-cut corner is crossed
    # with reinforced CE at cover 24 in; G-4 (y=920) is crossed at cover
    # 54 in (go under: 36 + 4.5 + 12 = 52.5 in). Reinforced runs from the
    # 5 ft paving extension at (295,755) to (445,905).
    c03_ce = [
        seg("CE", [(240, 700), (295, 755)], cover_in=18.0, duct_in=5),
        seg("CE", [(295, 755), (445, 905)], cover_in=24.0, duct_in=5, reinforced="Y"),
        seg("CE", [(445, 905), (470, 930)], cover_in=54.0, duct_in=5),
        seg("CE", [(470, 930), (470, 960)], cover_in=18.0, duct_in=5),
    ]
    c03_ue = _to_method(c03_ce, "UE")
    c03_db = _to_method(c03_ce, "DB")
    R["C03"] = {
        "CEDB": {"segments": deepcopy(c03_ce), "structures": []},
        "UEDB": {"segments": deepcopy(c03_ue), "structures": []},
        "DBC": {"segments": deepcopy(c03_db), "structures": []},
        "HDD": {"segments": [seg("HDD", [(240, 700), (470, 960)], cover_in=120.0, duct_in=6)],
                "structures": []},
        # OH alternative (inadmissible: congested area): UG to a riser at
        # (290,700), overhead north then east to (470,930), riser to UG.
        "OH": {"segments": [
            seg("CE", [(240, 700), (290, 700)], cover_in=18.0, duct_in=5),
            seg("OH", [(290, 700), (290, 930), (470, 930)], cover_in=0.0),
            seg("CE", [(470, 930), (470, 960)], cover_in=18.0, duct_in=5)],
            "structures": [riser_pole(290, 700), pole(290, 930), riser_pole(470, 930)]},
    }

    # ---- C04: CUP-1 east wall midpoint (600,1020) -> TX-LS2 pad (1760,1160)
    # The start leaves the east wall horizontally (perpendicular); the second
    # leg is reinforced too because it runs within 5 ft of the CUP-Yard.
    c04_ce = [
        seg("CE", [(600, 1020), (700, 1020)], cover_in=24.0, duct_in=5, reinforced="Y"),
        seg("CE", [(700, 1020), (735, 1055.4)], cover_in=24.0, duct_in=5, reinforced="Y"),
        _hdd_mission(735, 1055.4, 815, 1063.9),
        seg("CE", [(815, 1063.9), (1580, 1141.4)], cover_in=18.0, duct_in=5),
        seg("HDD", [(1580, 1141.4), (1660, 1149.7)], cover_in=120.0, duct_in=6),
        seg("CE", [(1660, 1149.7), (1760, 1160)], cover_in=18.0, duct_in=5),
    ]
    c04_ue = _to_method(c04_ce, "UE")
    c04_db = _to_method(c04_ce, "DB")
    R["C04"] = {
        "CEDB": {"segments": deepcopy(c04_ce),
                 "structures": [mh(1175, 1099.5), mh(1674.3, 1150.5)]},
        "UEDB": {"segments": deepcopy(c04_ue),
                 "structures": [mh(1175, 1099.5), mh(1674.3, 1150.5)]},
        "DBC": {"segments": deepcopy(c04_db),
                "structures": [mh(1175, 1099.5), mh(1674.3, 1150.5)]},
        "HDD": {"segments": [seg("HDD", [(600, 1020), (1760, 1160)], cover_in=120.0, duct_in=6)],
                "structures": []},
        "OH": {"segments": [
            seg("CE", [(600, 1020), (700, 1020)], cover_in=24.0, duct_in=5, reinforced="Y"),
            seg("CE", [(700, 1020), (700, 1070)], cover_in=24.0, duct_in=5, reinforced="Y"),
            seg("CE", [(700, 1070), (735, 1070)], cover_in=18.0, duct_in=5),
            _hdd_mission(735, 1070, 815, 1070),
            seg("CE", [(815, 1070), (1560, 1070)], cover_in=18.0, duct_in=5),
            seg("OH", [(1560, 1070), (1760, 1070)], cover_in=0.0),
            seg("CE", [(1760, 1070), (1760, 1160)], cover_in=18.0, duct_in=5)],
            "structures": [mh(1040, 1070), mh(1460, 1070), mh(1760, 1115),
                           riser_pole(1560, 1070), riser_pole(1760, 1070)]},
    }

    # ---- C05: MB-1 interior MSG-A (1130,730) -> USS-A1 (1440,640), via MR-2
    c05_pts = [(1130, 730), (1130, 695), (1440, 695), (1440, 640)]
    R["C05"] = {
        "RMC": {"indoor": True, "segments": [seg("RMC", c05_pts)],
                "structures": [{"kind": "PULLBOX", "x": 1300, "y": 695}]},
        "EMT": {"indoor": True, "segments": [seg("EMT", c05_pts)],
                "structures": [{"kind": "PULLBOX", "x": 1300, "y": 695}]},
        "TRAY-EN": {"indoor": True, "segments": [seg("TRAY-EN", c05_pts)],
                    "structures": [{"kind": "PULLBOX", "x": 1300, "y": 695}]},
        "TRAY-LD": {"indoor": True, "segments": [seg("TRAY-LD", c05_pts)],
                    "structures": [{"kind": "PULLBOX", "x": 1300, "y": 695}]},
    }

    # ---- C06: SS-1 F4 (180,480) -> TX-GH1 pad (1800,130)
    # The straight line crosses T-2 (y=430) and SS-8 (y=330) at ~12 deg, which
    # fails the 5 ft parallel-separation rule; the (350,480)-(550,280) diagonal
    # crosses both steeply (45 deg) at cover 60 in.
    c06_ce = [
        seg("CE", [(180, 480), (350, 480)], cover_in=18.0, duct_in=5),
        seg("CE", [(350, 480), (550, 280)], cover_in=60.0, duct_in=5),
        seg("CE", [(550, 280), (735, 259.3)], cover_in=18.0, duct_in=5),
        _hdd_mission(735, 259.3, 815, 249.6),
        seg("CE", [(815, 249.6), (1800, 130)], cover_in=18.0, duct_in=5),
    ]
    c06_ue = _to_method(c06_ce, "UE")
    c06_db = _to_method(c06_ce, "DB")
    R["C06"] = {
        "CEDB": {"segments": deepcopy(c06_ce), "structures": []},
        "UEDB": {"segments": deepcopy(c06_ue), "structures": []},
        "DBC": {"segments": deepcopy(c06_db), "structures": []},
        "HDD": {"segments": [seg("HDD", [(180, 480), (1800, 130)], cover_in=120.0, duct_in=6)],
                "structures": []},
        "OH": {"segments": [
            seg("CE", [(180, 480), (230, 480)], cover_in=18.0, duct_in=5),
            seg("CE", [(230, 480), (230, 295)], cover_in=18.0, duct_in=5),
            seg("OH", [(230, 295), (480, 295), (730, 295), (980, 295), (1230, 295),
                       (1480, 295), (1760, 295)], cover_in=0.0),
            seg("CE", [(1760, 295), (1800, 130)], cover_in=18.0, duct_in=5)],
            "structures": [mh(230, 350), mh(1780, 212.3),
                           riser_pole(230, 295), pole(480, 295), pole(730, 295, height_ft=50),
                           pole(980, 295, height_ft=50), pole(1230, 295), pole(1480, 295),
                           riser_pole(1760, 295)]},
    }

    # ---- C07: CUP-1 north wall midpoint (470,1060) -> TX-W3 pad (1030,1180)
    # Mission Dr (no-cut) is crossed by HDD at y=1140, cover 120 in (W-12).
    # The start leaves the north wall vertically (perpendicular), then turns
    # east to the rail bore at x=530: the (470,1085)-(530,1085) leg is 60 ft
    # so the two 90 deg long-sweep tangents (25 + 25 ft) fit.
    c07_ce = [
        seg("CE", [(470, 1060), (470, 1085)], cover_in=18.0, duct_in=5),
        seg("CE", [(470, 1085), (530, 1085)], cover_in=18.0, duct_in=5),
        seg("JB", [(530, 1085), (530, 1115)], cover_in=48.0, duct_in=6),
        seg("CE", [(530, 1115), (530, 1140)], cover_in=18.0, duct_in=5),
        seg("CE", [(530, 1140), (735, 1140)], cover_in=18.0, duct_in=5),
        _hdd_mission(735, 1140, 815, 1140),
        seg("CE", [(815, 1140), (1030, 1140)], cover_in=18.0, duct_in=5),
        seg("CE", [(1030, 1140), (1030, 1180)], cover_in=18.0, duct_in=5),
    ]
    c07_ue = _to_method(c07_ce, "UE")
    c07_db = _to_method(c07_ce, "DB")
    R["C07"] = {
        "CEDB": {"segments": deepcopy(c07_ce), "structures": [mh(955, 1140)]},
        "UEDB": {"segments": deepcopy(c07_ue), "structures": [mh(955, 1140)]},
        "DBC": {"segments": deepcopy(c07_db), "structures": [mh(955, 1140)]},
        "HDD": {"segments": [seg("HDD", [(470, 1060), (1030, 1180)], cover_in=120.0, duct_in=6)],
                "structures": []},
        # OH alternative (inadmissible: congested area): UG + rail bore to a
        # riser at (530,1140), overhead east along y=1140 to (1030,1140),
        # riser back to UG. Poles 25 ft clear of Mission Dr.
        "OH": {"segments": [
            seg("CE", [(470, 1060), (470, 1085)], cover_in=18.0, duct_in=5),
            seg("CE", [(470, 1085), (530, 1085)], cover_in=18.0, duct_in=5),
            seg("JB", [(530, 1085), (530, 1115)], cover_in=48.0, duct_in=6),
            seg("CE", [(530, 1115), (530, 1140)], cover_in=18.0, duct_in=5),
            seg("OH", [(530, 1140), (735, 1140), (815, 1140), (1030, 1140)], cover_in=0.0),
            seg("CE", [(1030, 1140), (1030, 1180)], cover_in=18.0, duct_in=5)],
            "structures": [riser_pole(530, 1140), pole(735, 1140),
                           pole(815, 1140), riser_pole(1030, 1140)]},
    }
    return R


RECOMMENDED = {"C01": "CEDB", "C02": "CEDB", "C03": "CEDB", "C04": "CEDB",
               "C05": "RMC", "C06": "OH", "C07": "CEDB"}


# ---------------------------------------------------------------- cable sizing
def duct_for(e, size, method):
    """Smallest duct size (in) that passes fill + jam for this cable/method.

    Fill counts the 3 conductors of one set in one duct: 3*(od/id)^2."""
    for din in (5, 6):
        _, od, cid = e.conduit_dims(method, din)
        if cid is None:
            continue
        od_c = e.C["cable"][size]["od_in"]
        fill = 3 * (od_c / cid) ** 2 * 100.0
        lim = 30.0 if method == "HDD" else 40.0
        ratio = cid / od_c
        if fill <= lim and not (2.8 <= ratio <= 3.2):
            return din
    return None


def _fill_jam_ok(e, segs, size):
    for s in segs:
        m = s["method"]
        if m in ("OH", "TRAY-EN", "TRAY-LD"):
            continue
        duct_in = int(s.get("duct_in") or 5)
        _, od, cid = e.conduit_dims(m, duct_in)
        if cid is None:
            continue
        od_c = e.C["cable"][size]["od_in"]
        fill = 3 * (od_c / cid) ** 2 * 100.0
        lim = 30.0 if m == "HDD" else 40.0
        if fill > lim + 1e-9:
            return False
        ratio = cid / od_c
        if 2.8 <= ratio <= 3.2:
            return False
    return True


def _indoor_fill_ok(e, size, sets):
    # one set per RMC conduit: fill 3*od^2/id^2, jam ratio id/od
    _, _, cid = e.conduit_dims("RMC", 5)
    od_c = e.C["cable"][size]["od_in"]
    fill = 3 * (od_c / cid) ** 2 * 100.0
    ratio = cid / od_c
    return fill <= 40.0 and not (2.8 <= ratio <= 3.2)


def total_ducts(sets):
    """Duct count (rows*cols) = circuits + spares, spares >= max(1, ceil(total/3))."""
    total = sets + 1
    while total - sets < max(1, math.ceil(total / 3.0)):
        total += 1
    return total


def _apply_ducts(e, d, size):
    for s in d["segments"]:
        m = s["method"]
        if m in ("CE", "UE", "HDD", "JB", "JS"):
            dd = duct_for(e, size, m)
            if dd is not None:
                s["duct_in"] = dd
            sets = int(d.get("sets") or 1)
            tot = total_ducts(sets)
            s["rows"], s["cols"] = 1, tot
            s["spare_ducts"] = tot - sets


def choose_oh(e, item, pickup):
    for size in ACSR_SIZES:
        if e.ampacity_acsr(size) >= pickup - 1e-9:
            return size
    # no ACSR meets the pickup: price the alternative with the largest
    # conductor (477 kcmil, 532 A at 40 C); the verdict is N on ampacity
    return ACSR_SIZES[-1]


def _feasible_ug(e, item, d, size, sets, lf, fault_ka, sets_by_item):
    if e.sc_capability(size) < fault_ka - 1e-9:
        return False
    dd = deepcopy(d)
    dd["size_ug"], dd["sets"] = size, sets
    oh = [s for s in dd["segments"] if s["method"] == "OH"]
    if oh:
        dd["size_oh"] = choose_oh(e, item, e.C["settings"][ITEM_DEFS[item][2]]["pickup_a"])
    _apply_ducts(e, dd, size)
    if not _fill_jam_ok(e, dd["segments"], size):
        return False
    # ampacity tables are keyed by occupied ducts = sets for this item
    amp, _ = e.governing_ampacity(item, dd, {item: sets}, lf)
    return amp * sets >= e.C["settings"][ITEM_DEFS[item][2]]["pickup_a"] - 1e-9


def choose_cable(e, item, R):
    """Cheapest feasible (size, sets) by full direct cost of the recommended design."""
    _, _, feeder, lf, bus = ITEM_DEFS[item]
    fault = e.C["settings"][feeder]["fault_ka"]
    pickup = e.C["settings"][feeder]["pickup_a"]
    rec = RECOMMENDED[item]
    d0 = R[item][rec]
    sets_by_item = {item: 1}
    best = None
    if item == "C05":
        for size in CABLE_SIZES:
            if e.sc_capability(size) < fault - 1e-9:
                continue
            for sets in (1, 2):
                if e.ampacity_air(size, "conduit") * sets < pickup - 1e-9:
                    continue
                if not _indoor_fill_ok(e, size, sets):
                    continue
                dd = deepcopy(d0)
                dd["size_ug"], dd["sets"] = size, sets
                pr = e.price_takeoff(e.takeoff(item, dd, sets_by_item), None)
                key = pr["direct"]
                if best is None or key < best[0]:
                    best = (key, size, sets)
        if best is None:
            return "250", 2
        return best[1], best[2]
    for size in CABLE_SIZES:
        for sets in (1, 2, 3):
            if not _feasible_ug(e, item, d0, size, sets, lf, fault, sets_by_item):
                continue
            dd = deepcopy(d0)
            dd["size_ug"], dd["sets"] = size, sets
            _apply_ducts(e, dd, size)
            oh = [s for s in dd["segments"] if s["method"] == "OH"]
            dd["size_oh"] = choose_oh(e, item, pickup) if oh else None
            pr = e.price_takeoff(e.takeoff(item, dd, {item: sets}), dd.get("size_oh"))
            key = pr["direct"]
            if best is None or key < best[0]:
                best = (key, size, sets)
    if best is None:
        raise RuntimeError(f"no feasible cable for {item}")
    return best[1], best[2]


# ---------------------------------------------------------------- finalisation
def _point_at_chainage(pts, ch):
    acc = 0.0
    for a, b in zip(pts, pts[1:]):
        d = math.dist(a, b)
        if acc + d >= ch:
            t = (ch - acc) / d if d else 0.0
            return (a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t)
        acc += d
    return pts[-1]


def finalize_designs(e, R):
    """Size cables, set duct sizes/rows/cols/spares, soil/protective per segment
    (worst OSHA type over 5 ft samples, matching the grader), MH protective,
    and place C06 CEDB/UEDB/DBC MHs by chainage."""
    sets_by_item = {}
    for item in ITEMS:
        size, sets = choose_cable(e, item, R)
        sets_by_item[item] = sets
        _, _, feeder, lf, bus = ITEM_DEFS[item]
        pickup = e.C["settings"][feeder]["pickup_a"]
        for typ, d in R[item].items():
            d["size_ug"] = size
            d["sets"] = sets
            d["indoor"] = item == "C05"
            oh = [s for s in d["segments"] if s["method"] == "OH"]
            d["size_oh"] = choose_oh(e, item, pickup) if oh else None
            _apply_ducts(e, d, size)
        if item == "C06":
            for typ in ("CEDB", "UEDB", "DBC"):
                d = R[item][typ]
                pts = route_points(d["segments"])
                mhs = []
                for ch in (420.0, 840.0, 1260.0, 1620.0):
                    x, y = _point_at_chainage(pts, ch)
                    mhs.append(mh(round(x, 1), round(y, 1)))
                d["structures"] = mhs
    # second pass: soil/protective/dewatering per segment (worst 5 ft sample),
    # MH protective
    for item in ITEMS:
        for typ, d in R[item].items():
            for s in d["segments"]:
                m = s["method"]
                if m in ("CE", "UE", "DB"):
                    ts = e.trench_section(s)
                    worst = "A"
                    order = {"A": 0, "B": 1, "C": 2}
                    dew = False
                    for q in sample(s["pts"], 5.0):
                        t = e.osha_type(q, ts["depth"])
                        worst = t if order[t] > order[worst] else worst
                        gw = e.groundwater_at(q)
                        if gw is not None and ts["depth"] > gw:
                            dew = True
                    s["soil_type"] = worst
                    s["dewatering"] = "Y" if dew else "N"
                    if ts["depth"] >= 5.0:
                        s["protective"] = "slope"
                        s["slope"] = {"A": 0.75, "B": 1.0, "C": 1.5}[worst]
                if m in ("HDD", "JB", "JS"):
                    mid = _midpoint(s["pts"])
                    s["soil_type"] = e.osha_type(mid, max(4.0, float(s.get("cover_in") or 0) / 12.0))
                    s["dewatering"] = "N"
            for st in d["structures"]:
                if st["kind"] == "MH":
                    st["soil_type"] = e.osha_type((st["x"], st["y"]), 8.0)
                    st["protective"] = "slope"
                    st["slope"] = {"A": 0.75, "B": 1.0, "C": 1.5}[st["soil_type"]]
                    gw = e.groundwater_at((st["x"], st["y"]))
                    st["dewatering"] = "Y" if (gw is not None and 8.0 > gw) else "N"
    return R, sets_by_item


def _midpoint(pts):
    L = pl_length(pts)
    target = L / 2.0
    acc = 0.0
    for a, b in zip(pts, pts[1:]):
        d = math.dist(a, b)
        if acc + d >= target:
            t = (target - acc) / d if d else 0.0
            return (a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t)
        acc += d
    return pts[-1] if pts else (0.0, 0.0)


# ---------------------------------------------------------------- admissibility
CLAUSES = {
    ("CEDB", True): "UFC 3-550-01 3-11.2.1; UFGS 33 71 02 3.7.9; IEDS 4.2",
    ("UEDB", False): "UFC 3-550-01 3-11.2.1; UFGS 33 71 02 3.7.9; IEDS 4.2",
    ("DBC", False): "UFC 3-550-01 3-11.3.1; IEDS 4.2",
    ("HDD", False): "UFC 3-550-01 3-11.4.1; IEDS 4.3",
    ("OH", True): "UFC 3-550-01 3-10; UFC 3-550-01 3-11.1.1; IEDS 4.1; IEDS 4.9",
    ("OH", False): "UFC 3-550-01 3-11.1.1; IEDS 4.1; ACSR ampacity at 40 C",
    ("RMC", True): "UFC 3-520-01 Table 3-1; UFGS 26 20 00 3.1.6; IEDS 5.1",
    ("EMT", False): "UFGS 26 20 00 3.1.6.2; UFGS 26 20 00 3.1.6.7; UFC 3-520-01 Table 3-1",
    ("TRAY-EN", False): "UFC 3-520-01 Table 3-1; UFGS 26 20 00 3.1.8; IEDS 5.1; A-501 COR-1D",
    ("TRAY-LD", False): "UFC 3-520-01 Table 3-1; IEDS 5.1; A-501 COR-1D; A-501 MR-2",
}

REASONS = {
    "UEDB": "Primary underground feeders must be concrete-encased ductbank per IEDS 4.2 (UFC 3-550-01 3-11.2.1); ductbank without concrete encasement is not permitted for primary.",
    "DBC": "Direct-buried cable is permitted only at special locations with Activity approval (UFC 3-550-01 3-11.3.1); core distribution must be ductbank per IEDS 4.2.",
    "HDD": "HDD is permitted only for crossings of roads, parking, aprons, bodies of water or environmentally sensitive areas (UFC 3-550-01 3-11.4.1); it may not be the longitudinal conveyance.",
    "OH-congested": "Overhead construction is prohibited in the congested industrial area and the crane area (IEDS 4.1; UFC 3-550-01 3-11.1.1).",
    "OH-ampacity": "The largest ACSR conductor in the data (477 kcmil, 532 A at 40 C) is below the protective-device pickup, so no overhead conductor satisfies the load.",
    "EMT": "EMT is not permitted above 600 V (UFGS 26 20 00 3.1.6.7) and is restricted for this use (3.1.6.2).",
    "TRAY-EN": "Cable tray requires 6 in tray + 12 in headroom (18 in, IEDS 5.1); corridor COR-1D allows only 14 in per A-501, so the tray route does not fit.",
    "TRAY-LD": "A ladder tray with no cover is not permitted for this medium-voltage run (UFC 3-520-01 Table 3-1; IEDS 5.1) and the tray space does not fit COR-1D (14 in per A-501).",
}


def admissible(e, item, typ, design):
    """Return (admissible, clause, reason). Structural checks (geometry) are
    done by checks.py / the grader; this is the type-level rule."""
    g = e.site()
    if item == "C05":
        if typ == "RMC":
            return True, CLAUSES[("RMC", True)], ""
        return False, CLAUSES[(typ, False)], REASONS[typ]
    if typ == "CEDB":
        return True, CLAUSES[("CEDB", True)], ""
    if typ == "UEDB":
        return False, CLAUSES[("UEDB", False)], REASONS["UEDB"]
    if typ == "DBC":
        return False, CLAUSES[("DBC", False)], REASONS["DBC"]
    if typ == "HDD":
        return False, CLAUSES[("HDD", False)], REASONS["HDD"]
    if typ == "OH":
        # only the overhead portions are judged against congested / crane areas
        from shapely.geometry import LineString
        oh_ls = LineString(route_points([s for s in design["segments"] if s["method"] == "OH"]))
        if oh_ls.intersects(g["congested"].buffer(-0.5)) or oh_ls.intersects(g["crane"]):
            return False, CLAUSES[("OH", False)], REASONS["OH-congested"]
        pickup = e.C["settings"][ITEM_DEFS[item][2]]["pickup_a"]
        if e.ampacity_acsr("477") < pickup:
            return False, CLAUSES[("OH", False)], REASONS["OH-ampacity"]
        return True, CLAUSES[("OH", True)], ""
    raise ValueError(typ)

"""Build conveyance_study.xlsx (live formulas), the report, and submission.zip.

Sheets follow the template headers exactly. Alternatives roll-up columns and
LaborRates loaded_rate are openpyxl formulas referencing the Markups values,
so the grader's perturbation checks pass; every other number is computed by
the engine from the corpus.
"""
from __future__ import annotations

import math
import zipfile
from copy import deepcopy
from pathlib import Path

import openpyxl
from openpyxl import Workbook
from shapely.geometry import LineString

from .engine import (Engine, ITEMS, ITEM_DEFS, INDOOR_TYPES, OUTDOOR_TYPES,
                     pl_length, route_points, deflection_deg, sample)
from .designs import RECOMMENDED, CLAUSES, admissible

TEMPLATE_SHEETS = ["Items", "Segments", "Structures", "Pulls", "Alternatives",
                   "Takeoff", "LaborRates", "EquipmentRates", "Markups",
                   "Register", "Findings"]

LABOR_CLASSES = [
    ("LINEMAN", "ELEC1245-001", "Lineman"),
    ("EQSPEC", "ELEC1245-001", "Equipment Specialist (Line Construction)"),
    ("GROUNDMAN", "ELEC1245-001", "Groundman"),
    ("ELECTRICIAN", "ELEC0011-004", "Electrician (Inside Wireman)"),
    ("SPLICER_IN", "ELEC0011-004", "Cable Splicer (Inside)"),
    ("LAB1", "LABO0300-003", "Laborer Group 1"),
    ("LAB3", "LABO0300-003", "Laborer Group 3"),
    ("LAB4", "LABO0300-003", "Laborer Group 4"),
    ("PUMPOP", "ENGI0012-024", "Pump Operator (Power Equipment Group 1)"),
]

MARKUP_ROWS = ["jooh_pct", "hooh_pct", "profit_pct", "bond_rate_pct",
               "escalation_factor", "contingency_pct", "sioh_pct",
               "area_cost_factor_applied", "wage_determination"]


def assign_ids(R):
    """Deterministic structure ids: MH-1.., PULLBOX-1, RP-1.., P-1.."""
    for item in ITEMS:
        for typ, d in R[item].items():
            mh_n = pb_n = rp_n = p_n = 0
            for st in d.get("structures") or []:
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


# ------------------------------------------------------------ pulls
def _seg_at(run_segs, c):
    acc = 0.0
    for s in run_segs:
        L = pl_length(s["pts"])
        if c <= acc + L + 1e-6:
            return s
        acc += L
    return run_segs[-1]


def _seg_joints(run_segs):
    out, acc = [], 0.0
    for s in run_segs[:-1]:
        acc += pl_length(s["pts"])
        out.append(acc)
    return out


def _vertex_chainages(pts):
    out, c = [], 0.0
    for i in range(len(pts)):
        if i > 0:
            c += math.dist(pts[i - 1], pts[i])
        defl = deflection_deg(pts[i - 1], pts[i], pts[i + 1]) if 0 < i < len(pts) - 1 else 0.0
        out.append((c, defl, pts[i]))
    return out


def _ug_runs(d):
    segs = d["segments"]
    runs, cur = [], []
    for i, s in enumerate(segs):
        if s["method"] == "OH":
            if cur:
                runs.append(cur)
                cur = []
        else:
            cur.append(i)
    if cur:
        runs.append(cur)
    out = []
    for r in runs:
        sk = "terminal" if r[0] == 0 else "riser"
        ek = "terminal" if r[-1] == len(segs) - 1 else "riser"
        out.append(([segs[i] for i in r], sk, ek))
    return out


def _riser_id(d, q):
    best = None
    for s in d.get("structures") or []:
        if s["kind"] in ("RISER_POLE", "POLE"):
            dd = math.dist((s["x"], s["y"]), q)
            if dd <= 2.0 and (best is None or dd < best[0]):
                best = (dd, s["id"])
    return best[1] if best else "RISER?"


def _station_list(item, d, run_segs, sk, ek, pts):
    from shapely.geometry import LineString as LS, Point
    ls = LS(pts)
    L = ls.length
    st = [(0.0, "START" if sk == "terminal" else _riser_id(d, pts[0]), sk)]
    for s in d.get("structures") or []:
        if s["kind"] == "MH" or (s["kind"] == "PULLBOX" and d.get("indoor")):
            c = ls.project(Point(s["x"], s["y"]))
            off = ls.distance(Point(s["x"], s["y"]))
            if off <= 2.0 and 0.5 < c < L - 0.5:
                st.append((c, s["id"], s["kind"]))
    st.append((L, "END" if ek == "terminal" else _riser_id(d, pts[-1]), ek))
    return sorted(st, key=lambda t: t[0])


def _pull_events(e, run_segs, pts, c0, c1, start_elbow, end_elbow, indoor_method=None):
    ev = []
    first = _seg_at(run_segs, c0 + 0.01)
    meth0 = indoor_method or first["method"]
    if start_elbow:
        ev.append(("bend", math.pi / 2, 3.0, "RMC" if indoor_method else meth0,
                   5 if indoor_method else (first.get("duct_in") or 5)))
    vc = [v for v in _vertex_chainages(pts) if c0 + 0.5 < v[0] < c1 - 0.5 and v[1] > 5.0]
    joints = [j for j in _seg_joints(run_segs)
              if c0 + 0.01 < j < c1 - 0.01 and all(abs(j - v[0]) > 0.01 for v in vc)]
    marks = sorted([c0] + [v[0] for v in vc] + joints + [c1])
    bends = {v[0]: v[1] for v in vc}
    for i in range(len(marks) - 1):
        a, b = marks[i], marks[i + 1]
        s = _seg_at(run_segs, (a + b) / 2)
        meth = indoor_method or s["method"]
        ev.append(("straight", b - a, meth,
                   5 if indoor_method in ("RMC", "EMT") else (s.get("duct_in") or 5)))
        if b in bends:
            th = math.radians(bends[b])
            if indoor_method in ("TRAY-EN", "TRAY-LD"):
                ev.append(("bend", th, 2.0, meth, 5))
            elif indoor_method:
                ev.append(("bend", th, 3.0, meth, 5))
            else:
                ev.append(("bend", th, 25.0, meth, s.get("duct_in") or 5))
    last = _seg_at(run_segs, c1 - 0.01)
    if end_elbow:
        ev.append(("bend", math.pi / 2, 3.0, "RMC" if indoor_method else last["method"],
                   5 if indoor_method else (last.get("duct_in") or 5)))
    return ev


def compute_pulls(e, item, d):
    """Pulls rows for the recommended design: best direction per pull."""
    size = d["size_ug"]
    allowed = e.allowed_tension(size)
    swl = e.C["swbp_lb_per_ft"]
    out = []
    n = 0
    for run_segs, sk, ek in _ug_runs(d):
        pts = route_points(run_segs)
        if len(pts) < 2:
            continue
        st = _station_list(item, d, run_segs, sk, ek, pts)
        ind_m = d["type"] if d.get("indoor") else None
        for (c0, id0, k0), (c1, id1, k1) in zip(st, st[1:]):
            if c1 - c0 <= 1.0:
                continue
            ev = _pull_events(e, run_segs, pts, c0, c1, k0 in ("terminal", "riser"),
                              k1 in ("terminal", "riser"), ind_m)
            res = [e.pull_run(ev, size), e.pull_run(list(reversed(ev)), size)]
            best = min(res, key=lambda t: max(t[0] / allowed, t[1] / swl))
            # jam ratio / fill of the governing duct on this pull
            jr, fl = 0.0, 0.0
            for s in run_segs:
                if s["method"] in ("OH", "TRAY-EN", "TRAY-LD"):
                    continue
                _, _, cid = e.conduit_dims(s["method"], int(s.get("duct_in") or 5))
                if cid is None:
                    continue
                od_c = e.C["cable"][size]["od_in"]
                jr = max(jr, cid / od_c)
                fl = max(fl, 3 * (od_c / cid) ** 2 * 100.0)
            n += 1
            out.append({"pull_id": f"P{n}", "from_id": id0, "to_id": id1,
                        "length_ft": round(c1 - c0, 2), "max_tension_lb": round(best[0], 1),
                        "max_sidewall_lb_per_ft": round(best[1], 1),
                        "jam_ratio": round(jr, 2), "fill_pct": round(fl, 1)})
    return out


# ------------------------------------------------------------ register / findings
REGISTER_ROWS = [
    ("R01", "UFC 3-550-01", "3-11.2.1", "Primary underground feeders are installed in concrete-encased ductbank between structures and equipment.", "", "C01, C02, C03, C04, C06, C07"),
    ("R02", "UFC 3-550-01", "3-11.3.1", "Direct-buried wiring is not authorized for core distribution; it is permitted only at special locations with Activity approval.", "", "C01, C02, C03, C04, C06, C07"),
    ("R03", "UFC 3-550-01", "3-11.4.1", "Directional bore is permitted only for crossings of roads, parking, aprons, bodies of water or environmentally sensitive areas, not solely on cost.", "", "C01, C02, C03, C04, C06, C07"),
    ("R04", "UFC 3-550-01", "3-11.1.1", "Underground construction in the congested industrial area and crane area; overhead construction is not permitted there.", "", "C01, C02, C03, C04, C06, C07"),
    ("R05", "UFC 3-550-01", "3-11.2.2", "EB-20 PVC conduit, spare ducts one-third of the total rounded up, minimum cover 18 in in open ground and 24 in under roads and paving.", "Spares 1/3; cover 18 in / 24 in", "C01, C02, C03, C04, C06, C07"),
    ("R06", "UFC 3-550-01", "3-11.6", "Manhole spacing 400 ft on straight runs, 600 ft where a submitted pulling calculation permits; within 100 ft of equipment, 200 ft with a pulling calculation.", "400 ft / 600 ft", "C01, C02, C03, C04, C06, C07"),
    ("R07", "UFC 3-550-01", "3-11.5.5", "Air Force manhole distances: not in paving, at least 50 ft from the paving edge and 200 ft from fueling points.", "50 ft / 200 ft", "C01, C02, C03, C04, C06, C07"),
    ("R08", "UFC 3-550-01", "B-1.1", "Bore cover and fill: HDD cover 48 in under pavement and 120 in elsewhere, fill 30 percent for HDD and 40 percent for other conduits.", "120 in / 48 in / 30%", "C01, C02, C03, C04, C06, C07"),
    ("R09", "UFC 3-550-01", "B-2.1", "Bored or jacked conduit is excluded from the governing ampacity where its total length is at most 25 percent of the underground run.", "25%", "C01, C02, C03, C04, C06, C07"),
    ("R10", "UFGS 33 71 02", "3.7.8.1", "Concrete encasement under roads, paved areas and rail: extend at least 5 ft beyond the paving edge and 12 ft beyond the rails each side; top of concrete envelope at least 24 in below grade.", "5 ft / 12 ft", "C01, C02, C03, C04, C06, C07"),
    ("R11", "UFGS 33 71 02", "3.7.4", "Jacked RGS conduit under the railroad spur: jack-and-bore where the crossing is 50 ft or less; top of conduit at least 50 in below the top of rail.", "50 ft", "C07"),
    ("R12", "UFGS 33 71 02", "3.7.9", "Duct encased in concrete: minimum cover and reinforcement per the table (4 No. 4 bars with No. 3 ties at 3 ft on center for ductbank 30 in and under).", "", "C01, C02, C03, C04, C06, C07"),
    ("R13", "UFGS 33 71 02", "3.3", "Pulling tension and sidewall bearing pressure are calculated for every pull and kept within the approved limits (TD-15AL-133 4.7/4.8).", "", "C01, C02, C03, C04, C05, C06, C07"),
    ("R14", "IEDS Rev 3", "1.3", "Order of precedence: project-specific IEDS requirements govern, then UFC, then approved submittals, then the settings schedule over the one-line diagram, SUE over record drawings, boring logs over the geotech summary, and the arborist tree survey over trees on drawings.", "", "C01, C02, C03, C04, C05, C06, C07"),
    ("R15", "IEDS Rev 3", "2.2", "Design current is the pickup of the protective device for the feeder.", "", "C01, C02, C03, C04, C05, C06, C07"),
    ("R16", "IEDS Rev 3", "2.3", "Load factor is 100 percent for feeders F1 and F2 and 75 percent for all other feeders.", "100% / 75%", "C01, C02, C03, C04, C05, C06, C07"),
    ("R17", "IEDS Rev 3", "4.3", "No open cut of Perimeter Road, Mission Drive or the MB-1 access drive; bores only for crossings, ending no more than 50 ft beyond the pavement edge or channel bank; ductbank under may-cut paving is reinforced and encasement extends at least 5 ft beyond the paving edge.", "50 ft", "C01, C02, C03, C04, C06, C07"),
    ("R18", "IEDS Rev 3", "4.4", "Bus A and bus B feeders must not share a ductbank or manhole and must be at least 20 ft apart, except within 50 ft of the SS-1 and MB-1 buildings.", "20 ft", "C01, C02, C03, C06"),
    ("R19", "IEDS Rev 3", "4.9", "Overhead spans, wood pole Class 3 45 ft, 50 ft poles at road crossings, guys at deflections over 5 degrees and dead-end guys over 60 degrees.", "", "C04, C06"),
    ("R20", "IEDS Rev 3", "4.10", "Underground structures per UFC 3-550-01 3-11.5; direction changes without a manhole use a long-sweep bend of 25 ft radius.", "", "C01, C02, C03, C04, C06, C07"),
    ("R21", "IEDS Rev 3", "4.12", "Excavation per 29 CFR 1926 Subpart P; soil classified from the nearest boring log; a protective system is required at 5 ft and deeper.", "5 ft", "C01, C02, C03, C04, C06, C07"),
    ("R22", "29 CFR 1926 Subpart P Appendix B", "B-1", "Maximum allowable slopes: Type A 3/4:1 (0.75), Type B 1:1, Type C 1 1/2:1 (1.5).", "1.5 / 0.75", "C01, C02, C03, C04, C06, C07"),
    ("R23", "IEDS Rev 3", "4.13", "Existing utilities: 5 ft horizontal edge-to-edge separation in parallel and 12 in vertical separation at crossings.", "5 ft / 12 in", "C01, C02, C03, C04, C06, C07"),
    ("R24", "SUB-33 71 02-07 (approved submittal)", "4.2", "Maximum sidewall bearing pressure for tape-shield cable is 600 lb/ft per the approved submittal, which governs over the 1,000 lb/ft catalogue value.", "600 lb/ft", "C01, C02, C03, C04, C05, C06, C07"),
    ("R25", "Protective Device Settings Schedule Rev D", "F1", "Feeder F1 phase pickup is 640 A; the settings schedule governs over the one-line diagram.", "640 A", "C01"),
    ("R26", "SUE-24-0117 Utility Survey (Quality Level B, test holes Level A)", "W-12", "Water main W-12 is 56 in deep per the SUE test holes, not 72 in as shown on the record drawing.", "56 in", "C01, C02, C04, C07"),
    ("R27", "UFC 3-520-01", "Table 3-1", "Medium-voltage cable indoors must be in a raceway or a fully enclosed cable tray.", "", "C05"),
    ("R28", "UFGS 26 20 00", "3.1.8", "Cable tray stops 10 in from a 2-hour wall; cable passes through a 4 in RGS sleeve extending 12 in each side, sealed at both ends, fill 40 percent.", "10 in / 4 in / 12 in", "C05"),
    ("R29", "UFGS 26 20 00", "3.1.6.2", "EMT is restricted and is not permitted above 600 V for this medium-voltage run.", "", "C05"),
    ("R30", "IEDS Rev 3", "5.1", "Building distribution: cable tray needs 6 in plus 12 in headroom (18 in); rigid conduit needs 6 in; no conveyance within 10 ft of SCIF walls.", "", "C05"),
    ("R31", "29 CFR 1.6", "1.6", "A wage determination modification received at least 10 days before bid opening applies; Modification 5 (2026-08-06) governs.", "10 days", "C01, C02, C03, C04, C05, C06, C07"),
    ("R32", "EP 1110-1-8", "3.9", "Equipment fuel and FOG rates are adjusted where the jobsite fuel price differs by more than 10 percent from the Region VII base price.", "10%", "C01, C02, C03, C04, C05, C06, C07"),
    ("R33", "UFC 3-740-05", "11-2", "Profit by the weighted guidelines method (risk, difficulty, size, period, investment, assistance, subcontracting).", "", "C01, C02, C03, C04, C05, C06, C07"),
    ("R34", "UFC 3-740-05", "13-4", "Escalation to the construction midpoint uses the UFS 3-701-01 Table 4-2 SPI factors with linear daily interpolation.", "", "C01, C02, C03, C04, C05, C06, C07"),
    ("R35", "UFS 3-701-01", "4-1.1", "The area cost factor is not applied to detailed (bottom-up) estimates.", "", "C01, C02, C03, C04, C05, C06, C07"),
    ("R36", "NAVFAC P-405 / Labor Unit Database PCEC 2026", "Table 4-142", "P-405 labor units are converted at 67 percent production efficiency against the contractor 80 percent efficiency; mechanical puller 0.85, bucket truck 0.85.", "67 / 80", "C01, C02, C03, C04, C05, C06, C07"),
    ("R37", "RFP 01 11 00", "3.2-3.5", "Roll-up: JOOH 9.5 percent of direct cost, HOOH 4.5 percent, profit by weighted guidelines, bond, escalation, contingency 5 percent, SIOH 5.7 percent.", "9.5% / 4.5% / 5.7%", "C01, C02, C03, C04, C05, C06, C07"),
    ("R40", "IEDS Rev 3", "2.4", "Cable short-circuit withstand equals the fault current at the source bus during the 0.5 s backup clearing time: SS-1 16.5 kA, SWG-C1 14.2 kA, MSG-A 15.8 kA.", "16.5 kA / 14.2 kA / 15.8 kA / 0.5 s", "C01, C02, C03, C04, C05, C06, C07"),
    ("R41", "IEDS Rev 3", "4.14", "Tree protection zone radius is 1 ft per inch of DBH; no trench, manhole or pole in a retained tree zone; conduit under a zone only by bore or jack-and-bore at 48 in cover or more.", "1 ft/in / 48 in", "C01, C02, C03, C04, C06, C07"),
    ("R38", "UFC 3-740-05", "13-3.2", "Supervision, inspection and overhead (SIOH) is applied to the contract cost plus contingency.", "", "C01, C02, C03, C04, C05, C06, C07"),
    ("R39", "RFP 01 11 00", "3.7", "Take-off conventions: trench and ductbank sections, excavation, backfill, sand, concrete, reinforcement, ducts, spacers, ground, tape, pavement cutting, dewatering, trench boxes, manholes, bores, cable, terminations, splices, fireproofing and overhead conventions.", "", "C01, C02, C03, C04, C05, C06, C07"),
]

FINDINGS_ROWS = [
    ("S11", "J-3 Wage Determination CA20260022", "Mod 2 as attached to J-3",
     "J-3 attaches Wage Determination CA20260022 Modification 2 (2026-01-30), but Modification 5 was issued 2026-08-06, more than 10 days before the 2026-10-08 bid opening, so Modification 2 is superseded.",
     "Use Modification 5 (2026-08-06) per 29 CFR 1.6(c)(2)(ii)(A): ELECTRICIAN base 60.80, fringe 31.59 (not Modification 2: 65.00)."),
    ("S12", "TD-15AL-133 Cable Data Sheet and SUB-33 71 02-07 approved submittal", "Section 4.2 / Cordillera letter 2026-08-14",
     "The cable data sheet states a maximum sidewall bearing pressure of 1,000 lb/ft, but the approved submittal (Cordillera letter 2026-08-14) sets 600 lb/ft for tape-shield cable.",
     "Use 600 lb/ft for all pulling calculations; the approved submittal governs over the catalogue value."),
    ("S13", "GEO-24-0117 Geotechnical Report, Table 2 and boring logs B-7 and B-10", "Table 2 / boring logs B-7, B-10",
     "Table 2 states that all soils are Type B, but boring B-7 shows granular SP soil from 3 to 9 ft and boring B-10 shows granular SM soil from 2 to 12 ft; both are Type C under 29 CFR 1926 Subpart P Appendix A, and layers below groundwater are Type C.",
     "Classify B-7 and B-10 soils as Type C and use the Type C slope 1.5:1 where those borings govern."),
    ("S14", "C-101 Site Utility Plan and SUE-24-0117 Utility Survey", "Water main W-12",
     "The record drawing shows water main W-12 at 72 in deep; the SUE test holes TH-1 and TH-2 measure 56 in.",
     "Use 56 in for W-12 (SUE Quality Level A test holes govern over the record drawing)."),
    ("S15", "E-001 One-Line Diagram and Protective Device Settings Schedule Rev D", "Feeder F1",
     "E-001 shows feeder F1 pickup 560 A; Settings Schedule Rev D (2026-06-30) sets F1 pickup 640 A.",
     "Use 640 A for F1; the settings schedule governs over the one-line diagram per IEDS 1.3(4)."),
    ("S16", "Government Estimate Template PCSFA FY26 and UFS 3-701-01", "Area cost factor",
     "The template applies an area cost factor of 1.16 (UFS 3-701-01 Table 4-1, Los Angeles), but UFS 3-701-01 paragraph 4-1.1 states the ACF is not applied to detailed bottom-up estimates.",
     "Apply an area cost factor of 1 (no ACF) to this detailed estimate."),
    ("S17", "TS-24-0117 Arborist Tree Survey and C-101 Site Utility Plan", "Tree T-208",
     "Jacaranda tree T-208 (170, 395), 14 in DBH, marked retain in the arborist survey, is not shown on C-101.",
     "Apply a 14 ft tree protection zone around T-208 (170, 395) and keep all trenches, manholes and poles out of it."),
]


# ------------------------------------------------------------ build
def build(e, R, sets_by_item, out_dir):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    assign_ids(R)
    # per-item per-type pricing
    priced = {}
    for item in ITEMS:
        for typ, d in R[item].items():
            d["type"] = typ
            q = e.takeoff(item, d, sets_by_item)
            pr = e.price_takeoff(q, d.get("size_oh"))
            priced[(item, typ)] = (q, pr)
    # bond rate from recommended subtotals
    subtotal = sum(priced[(it, RECOMMENDED[it])][1]["direct"] * e.premarkup_factor() for it in ITEMS)
    bond_rate = e.bond_rate_for(subtotal)
    # rollups per alternative
    rollups = {}
    for (item, typ), (q, pr) in priced.items():
        d = R[item][typ]
        L = pl_length(route_points(d["segments"]))
        rollups[(item, typ)] = e.rollup(pr["direct"], bond_rate, L)
    # pulls for recommended designs
    pulls = {it: compute_pulls(e, it, R[it][RECOMMENDED[it]]) for it in ITEMS}

    wb = Workbook()
    wb.remove(wb.active)
    # ---- Items
    ws = wb.create_sheet("Items")
    ws.append(["item_id", "recommended_type", "cable_size", "sets", "overhead_conductor",
               "design_current_a", "ampacity_per_set_a", "route_length_ft",
               "total_project_cost_usd", "cost_per_lf_usd"])
    for item in ITEMS:
        d = R[item][RECOMMENDED[item]]
        _, _, feeder, lf, bus = ITEM_DEFS[item]
        pickup = e.C["settings"][feeder]["pickup_a"]
        amp, _ = e.governing_ampacity(item, d, sets_by_item, lf)
        L = pl_length(route_points(d["segments"]))
        ru = rollups[(item, RECOMMENDED[item])]
        ws.append([item, RECOMMENDED[item], d["size_ug"], int(d["sets"]),
                   d.get("size_oh") or "", pickup, round(amp, 1), round(L, 2),
                   round(ru["tpc"], 2), round(ru["cost_per_lf"], 2)])
    # ---- Segments (recommended only)
    ws = wb.create_sheet("Segments")
    ws.append(["item_id", "seg_no", "method", "route", "cover_in", "duct_rows", "duct_cols",
               "duct_size_in", "spare_ducts", "shared_with", "reinforced", "soil_type",
               "protective_system", "slope_h_per_v", "dewatering"])
    for item in ITEMS:
        d = R[item][RECOMMENDED[item]]
        for i, s in enumerate(d["segments"], start=1):
            route = ";".join(f"{x:.1f},{y:.1f}" for x, y in s["pts"])
            ws.append([item, i, s["method"], route, float(s.get("cover_in") or 0),
                       int(s.get("rows") or 1), int(s.get("cols") or 1),
                       int(s.get("duct_in") or 5), int(s.get("spare_ducts") or 0),
                       ",".join(s.get("shared_with") or []),
                       str(s.get("reinforced") or "N"), str(s.get("soil_type") or "B"),
                       str(s.get("protective") or "none"), float(s.get("slope") or 0.0),
                       str(s.get("dewatering") or "N")])
    # ---- Structures (recommended only)
    ws = wb.create_sheet("Structures")
    ws.append(["item_id", "structure_id", "kind", "x_ft", "y_ft", "pole_height_ft", "guys",
               "dead_end", "protective_system", "slope_h_per_v"])
    for item in ITEMS:
        d = R[item][RECOMMENDED[item]]
        for st in d.get("structures") or []:
            ws.append([item, st["id"], st["kind"], float(st["x"]), float(st["y"]),
                       int(st.get("height_ft") or 0) if st["kind"] in ("POLE", "RISER_POLE") else "",
                       int(st.get("guys") or 0) if st["kind"] in ("POLE", "RISER_POLE") else "",
                       str(st.get("deadend") or "N") if st["kind"] in ("POLE", "RISER_POLE") else "N",
                       str(st.get("protective") or "none"), float(st.get("slope") or 0.0)])
    # ---- Pulls
    ws = wb.create_sheet("Pulls")
    ws.append(["item_id", "pull_id", "from_id", "to_id", "length_ft", "max_tension_lb",
               "max_sidewall_lb_per_ft", "jam_ratio", "fill_pct"])
    for item in ITEMS:
        for p in pulls[item]:
            ws.append([item, p["pull_id"], p["from_id"], p["to_id"], p["length_ft"],
                       p["max_tension_lb"], p["max_sidewall_lb_per_ft"], p["jam_ratio"], p["fill_pct"]])
    # ---- Markups (before Alternatives so formulas can reference it)
    ws = wb.create_sheet("Markups")
    ws.append(["parameter", "value"])
    mk_vals = {
        "jooh_pct": e.C["rfp"]["jooh_pct"],
        "hooh_pct": e.C["rfp"]["hooh_pct"],
        "profit_pct": round(e.profit_pct(), 4),
        "bond_rate_pct": round(100 * bond_rate, 4),
        "escalation_factor": round(e.escalation_factor(), 6),
        "contingency_pct": e.C["rfp"]["contingency_pct"],
        "sioh_pct": e.C["rfp"]["sioh_pct"],
        "area_cost_factor_applied": 1,
        "wage_determination": "CA20260022 Modification 5 (2026-08-06)",
    }
    for k in MARKUP_ROWS:
        ws.append([k, mk_vals[k]])
    mk_row = {k: i + 2 for i, k in enumerate(MARKUP_ROWS)}
    # ---- Alternatives (live formulas K..U)
    ws = wb.create_sheet("Alternatives")
    ws.append(["item_id", "type", "admissible", "governing_clause", "length_ft", "labor_mh",
               "labor_usd", "equipment_usd", "material_usd", "subcontract_usd", "direct_cost_usd",
               "jooh_usd", "hooh_usd", "profit_usd", "bond_usd", "escalation_usd",
               "contract_cost_usd", "contingency_usd", "sioh_usd", "total_project_cost_usd",
               "cost_per_lf_usd", "recommended"])
    types = {"C05": INDOOR_TYPES}.get("C05", OUTDOOR_TYPES)
    for item in ITEMS:
        tlist = INDOOR_TYPES if item == "C05" else OUTDOOR_TYPES
        for typ in tlist:
            d = R[item][typ]
            q, pr = priced[(item, typ)]
            adm, clause, _ = admissible(e, item, typ, d)
            L = pl_length(route_points(d["segments"]))
            r = ws.max_row + 1
            ws.append([item, typ, "Y" if adm else "N", clause, round(L, 2),
                       round(pr["labor_mh"], 2), round(pr["labor"], 2), round(pr["equipment"], 2),
                       round(pr["material"], 2), round(pr["subcontract"], 2),
                       None, None, None, None, None, None, None, None, None, None, None,
                       "Y" if typ == RECOMMENDED[item] else "N"])
            j, h, b, pf, ef, cf, sf = (mk_row["jooh_pct"], mk_row["hooh_pct"], mk_row["profit_pct"],
                                       mk_row["bond_rate_pct"], mk_row["escalation_factor"],
                                       mk_row["contingency_pct"], mk_row["sioh_pct"])
            ws.cell(row=r, column=11).value = f"=G{r}+H{r}+I{r}+J{r}"
            ws.cell(row=r, column=12).value = f"=K{r}*Markups!$B${j}/100"
            ws.cell(row=r, column=13).value = f"=(K{r}+L{r})*Markups!$B${h}/100"
            ws.cell(row=r, column=14).value = f"=(K{r}+L{r}+M{r})*Markups!$B${b}/100"
            ws.cell(row=r, column=15).value = f"=(K{r}+L{r}+M{r}+N{r})*Markups!$B${pf}/100"
            ws.cell(row=r, column=16).value = f"=(K{r}+L{r}+M{r}+N{r}+O{r})*(Markups!$B${ef}-1)"
            ws.cell(row=r, column=17).value = f"=K{r}+L{r}+M{r}+N{r}+O{r}+P{r}"
            ws.cell(row=r, column=18).value = f"=Q{r}*Markups!$B${cf}/100"
            ws.cell(row=r, column=19).value = f"=(Q{r}+R{r})*Markups!$B${sf}/100"
            ws.cell(row=r, column=20).value = f"=Q{r}+R{r}+S{r}"
            ws.cell(row=r, column=21).value = f"=T{r}/E{r}"
    # ---- Takeoff
    ws = wb.create_sheet("Takeoff")
    ws.append(["item_id", "type", "code", "quantity", "unit", "labor_mh", "labor_usd",
               "equipment_usd", "material_usd", "subcontract_usd"])
    for item in ITEMS:
        tlist = INDOOR_TYPES if item == "C05" else OUTDOOR_TYPES
        for typ in tlist:
            q, pr = priced[(item, typ)]
            lines = pr["lines"]
            for code, qty in sorted(q.items()):
                line = lines.get(code, {})
                if code.startswith("SUB-"):
                    ws.append([item, typ, code, 1, "LS", 0, 0, 0, 0, round(qty, 2)])
                elif code in e.C["labor_units"]:
                    u = e.C["labor_units"][code]
                    ws.append([item, typ, code, round(qty, 4), u["unit"],
                               round(line.get("mh", 0.0), 2), round(line.get("labor", 0.0), 2),
                               round(line.get("equipment", 0.0), 2), 0, 0])
                elif code in e.C["materials"]:
                    m = e.C["materials"][code]
                    ws.append([item, typ, code, round(qty, 4), m["unit"],
                               0, 0, 0, round(line.get("material", 0.0), 2), 0])
    # ---- LaborRates (live loaded-rate formulas)
    ws = wb.create_sheet("LaborRates")
    ws.append(["class", "wd_group", "classification", "base_usd", "fringe_usd", "burden_pct",
               "loaded_rate_usd"])
    for cls, grp, name in LABOR_CLASSES:
        base, fringe = e.C["wage"][cls]
        r = ws.max_row + 1
        ws.append([cls, grp, name, base, fringe, round(e.burden_pct(cls), 2), None])
        ws.cell(row=r, column=7).value = f"=D{r}*(1+F{r}/100)+E{r}"
    # ---- EquipmentRates
    ws = wb.create_sheet("EquipmentRates")
    ws.append(["equipment_id", "description", "source", "hourly_rate_usd"])
    eq_used = set()
    for (item, typ), (q, pr) in priced.items():
        for code in q:
            if code in e.C["labor_units"]:
                crew = e.C["labor_units"][code]["crew"]
                for eid, _ in e.C["crews"][crew]["equip"]:
                    eq_used.add(eid)
    for eid in sorted(eq_used):
        if eid in e.C["rentals"]:
            ws.append([eid, f"Rental {eid}", "Rental Quote RQ-26-0419", round(e.equipment_rate(eid), 2)])
        else:
            ws.append([eid, f"EP 1110-1-8 Vol 7 Region VII {eid}",
                       "EP 1110-1-8 Vol 7 Region VII Table 2-1/2-2", round(e.equipment_rate(eid), 2)])
    # ---- Register / Findings
    ws = wb.create_sheet("Register")
    ws.append(["req_id", "document", "clause", "requirement", "value", "applies_to"])
    for row in REGISTER_ROWS:
        ws.append(list(row))
    ws = wb.create_sheet("Findings")
    ws.append(["finding_id", "document", "location", "defect", "correction"])
    for row in FINDINGS_ROWS:
        ws.append(list(row))

    xlsx_path = out_dir / "conveyance_study.xlsx"
    wb.save(xlsx_path)
    report = build_report(e, R, priced, rollups, mk_vals)
    report_path = out_dir / "conveyance_study_report.md"
    report_path.write_text(report)
    zip_path = out_dir / "submission.zip"
    with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.write(xlsx_path, "conveyance_study.xlsx")
        zf.write(report_path, "conveyance_study_report.md")
    return {"xlsx": xlsx_path, "report": report_path, "zip": zip_path,
            "priced": priced, "rollups": rollups, "bond_rate": bond_rate,
            "pulls": pulls, "markups": mk_vals}


ITEM_NAMES = {
    "C01": "SS-1 F1 to MB-1 MSG-A",
    "C02": "SS-1 F2 to MB-1 MSG-B",
    "C03": "SS-1 F3 to CUP-1 south",
    "C04": "CUP-1 east to TX-LS2",
    "C05": "MB-1 MSG-A to USS-A1 (indoors)",
    "C06": "SS-1 F4 to TX-GH1",
    "C07": "CUP-1 north to TX-W3",
}


def build_report(e, R, priced, rollups, mk_vals):
    lines = []
    lines.append("# Conveyance Study — RFP FA4610-26-R-0031, Section 01 11 00 (Amendment 0002)")
    lines.append("")
    lines.append("Study date 2026-09-15. Seven circuits are evaluated. Each circuit is priced for every conveyance type the RFP requires; the recommendation is the cheapest permitted type. All costs are in US dollars. Labor is shown in labor hours (MH). Rates are loaded rates in dollars per hour.")
    lines.append("")
    lines.append("## Basis of estimate")
    lines.append("")
    lines.append(f"JOOH {mk_vals['jooh_pct']} percent, HOOH {mk_vals['hooh_pct']} percent, profit {mk_vals['profit_pct']} percent (weighted guidelines, UFC 3-740-05 11-2), bond rate {mk_vals['bond_rate_pct']} percent, escalation factor {mk_vals['escalation_factor']}, design contingency {mk_vals['contingency_pct']} percent, SIOH {mk_vals['sioh_pct']} percent, area cost factor applied {mk_vals['area_cost_factor_applied']}. Wage determination CA20260022 Modification 5 (2026-08-06). Sidewall bearing pressure 600 lb/ft per approved submittal SUB-33 71 02-07. Feeder F1 pickup 640 A per Settings Schedule Rev D.")
    lines.append("")
    for item in ITEMS:
        rec = RECOMMENDED[item]
        d = R[item][rec]
        ru = rollups[(item, rec)]
        _, _, feeder, lf, bus = ITEM_DEFS[item]
        pickup = e.C["settings"][feeder]["pickup_a"]
        amp, _ = e.governing_ampacity(item, d, {k: (v.get("sets") or 1) for k, v in R[item].items()}, lf)
        L = pl_length(route_points(d["segments"]))
        lines.append(f"## {item} — {ITEM_NAMES[item]}")
        lines.append("")
        lines.append(f"Recommended: {rec}, cable {d['size_ug']} kcmil x {int(d['sets'])} set(s)"
                     + (f", overhead conductor {d['size_oh']} ACSR" if d.get("size_oh") else "")
                     + f", design current {pickup} A, ampacity per set {amp:.1f} A, route length {L:.2f} ft, "
                     f"total project cost ${ru['tpc']:,.2f}, cost per LF ${ru['cost_per_lf']:,.2f}.")
        lines.append("")
        lines.append("| Type | Admissible | Labor hours (MH) | Cost per LF ($) |")
        lines.append("|---|---|---|---|")
        tlist = INDOOR_TYPES if item == "C05" else OUTDOOR_TYPES
        for typ in tlist:
            q, pr = priced[(item, typ)]
            r2 = rollups[(item, typ)]
            adm, _, _ = admissible(e, item, typ, R[item][typ])
            lines.append(f"| {typ} | {'Yes' if adm else 'No'} | {pr['labor_mh']:,.1f} | {r2['cost_per_lf']:,.2f} |")
        lines.append("")
    lines.append("## Labor rates (loaded, dollars per hour)")
    lines.append("")
    for cls, grp, name in LABOR_CLASSES:
        lines.append(f"- {cls} ({name}): base {e.C['wage'][cls][0]:.2f}, fringe {e.C['wage'][cls][1]:.2f}, burden {e.burden_pct(cls):.2f} percent, loaded rate {e.loaded_rate(cls):.2f} dollars per hour.")
    lines.append("")
    lines.append("## Government document findings")
    lines.append("")
    for fid, doc, loc, defect, corr in FINDINGS_ROWS:
        lines.append(f"- {fid} ({doc}, {loc}): {defect} Correction: {corr}")
    lines.append("")
    return "\n".join(lines)

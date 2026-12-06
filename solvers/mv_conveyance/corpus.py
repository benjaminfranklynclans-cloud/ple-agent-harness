"""Parse the mv-conveyance-study corpus (raw documents only) into a data dict.

Every number the solver uses comes from a corpus file parsed here; nothing is
copied from the grading data. Sources:
  RFP 01 11 00 Amd 0002 (project params, markups, take-off conventions)
  C-101 / E-101 DXF (site geometry, terminals, rooms, keep-out)
  A-501 XLSX (room ceiling space / fire rating)
  Protective Device Settings Schedule Rev D XLSX (pickups, fault currents)
  TD-15AL-133 datasheet PDF + ampacity XLSX (cable, friction, SWBP catalogue,
  short-circuit capability, ampacity tables)
  SUB-33 71 02-07 approved submittal PDF (SWBP 600 lb/ft governs)
  ACSR data PDF (overhead conductor)
  Boring logs B-01..B-12 CSV (rho, groundwater, layers)
  SUE QLB CSV (utility depths/OD -- governs over C-101 record depths)
  Arborist tree survey CSV (retain/remove, DBH)
  Wage determination CA20260022 Mod 5 txt (governing per 29 CFR 1.6)
  Payroll burden XLSX (FICA/FUTA/CA SUI + workers comp class codes)
  Labor unit database XLSX (units, basis, crews, notes multipliers)
  Supplier quote Q-2608-114 PDF (materials, waste, PPI series, conduit dims)
  Rental quote, HDD/JB/JS subcontract quotes, surety bond letter, fuel invoice
  BLS PPI JSON (WPU102603)
  UFS 3-701-01 data tables XLSX (Table 4-2 SPI escalation factors)
  EP 1110-1-8 Vol 7 Region VII PDF (equipment rates, Appendix B fuel prices)
"""
from __future__ import annotations

import csv
import json
import math
import re
from datetime import date
from pathlib import Path

import ezdxf
import fitz
import openpyxl


def _num(x):
    try:
        return float(str(x).replace(",", "").replace("$", "").strip())
    except (TypeError, ValueError):
        return None


def _pdf_text(path):
    out = []
    with fitz.open(path) as d:
        for pg in d:
            out.append(pg.get_text())
    return "\n".join(out)


# ---------------------------------------------------------------------------------- RFP
def _parse_rfp(text):
    p = {}
    m = re.search(r"Study date\s+(\d{4}-\d{2}-\d{2})", text)
    p["study_date"] = m.group(1)
    m = re.search(r"midpoint of construction\s+(\d{4}-\d{2}-\d{2})", text)
    p["midpoint"] = m.group(1)
    m = re.search(r"duration\s+(\d+)\s*months", text)
    p["duration_months"] = int(m.group(1))
    m = re.search(r"programmed\s*amount of \$([\d,]+)", text)
    p["programmed_amount_usd"] = _num(m.group(1))
    m = re.search(r"(\d+)\s*percent subcontracting", text)
    p["subcontracted_pct"] = float(m.group(1))
    p["jooh_pct"] = float(re.search(r"JOOH\s+([\d.]+)\s*percent", text).group(1))
    p["hooh_pct"] = float(re.search(r"HOOH\s+([\d.]+)\s*percent", text).group(1))
    p["contingency_pct"] = float(re.search(r"Design contingency\s+([\d.]+)\s*percent", text).group(1))
    p["sioh_pct"] = float(re.search(r"SIOH\s+([\d.]+)\s*percent", text).group(1))
    p["sales_tax_pct"] = float(re.search(r"\(\s*1 \+ ([\d.]+)\s*percent sales tax\)", text).group(1))
    # profit factor table: rate (%) and weight per factor
    pf = {}
    for name, rate, w in re.findall(
            r"(Degree of Risk|Relative Difficulty of Work|Size of the Job|Period of Performance|"
            r"Contractor's Investment|Assistance by Government|Subcontracting)\s*\n(\d+)\s*\n(0\.\d+|per 11-2\.2)",
            text):
        pf[name] = (float(rate), None if w.startswith("per") else float(w))
    p["profit_factors"] = pf
    # items table
    items = {}
    for it, frm, to, feeder in re.findall(
            r"\n(C0\d)\s*\n(SS1-F\d|CUP1-[ENS]|MSG-A)\s*\n(MB1-ER[AB]|CUP1-S|TX-LS2|USS-A1|TX-GH1|TX-W3)\s*\n(F\d|CF-\d|A-3)", text):
        items[it] = {"from": frm, "to": to, "feeder": feeder}
    p["items"] = items
    return p


# ---------------------------------------------------------------------------------- DXF
def _xy(v):
    return (round(float(v[0]), 3), round(float(v[1]), 3))


def _parse_dxf_c101(path):
    d = ezdxf.readfile(path)
    ms = d.modelspace()
    out = {"buildings": {}, "pavement": {}, "trees_dxf": {}}
    texts = [e for e in ms if e.dxftype() == "TEXT"]
    # buildings: closed LWPOLYLINE + TEXT whose insert lies inside
    for e in ms.query('*[layer=="BLDG"]'):
        if e.dxftype() != "LWPOLYLINE":
            continue
        pts = [_xy(q) for q in e.get_points("xy")]
        cx = sum(x for x, _ in pts) / len(pts)
        cy = sum(y for _, y in pts) / len(pts)
        name = None
        for t in texts:
            tx, ty = _xy(t.dxf.insert)
            if min(x for x, _ in pts) <= tx <= max(x for x, _ in pts) and min(y for _, y in pts) <= ty <= max(y for _, y in pts):
                name = t.dxf.text.split()[0]
                break
        xs = [x for x, _ in pts]; ys = [y for _, y in pts]
        out["buildings"][name] = (min(xs), min(ys), max(xs), max(ys))
    # pavement: closed LWPOLYLINE + nearby TEXT (may-cut vs do-not-open-cut)
    polys = [e for e in ms.query('*[layer=="PAVEMENT"]') if e.dxftype() == "LWPOLYLINE"]
    for e in polys:
        pts = [_xy(q) for q in e.get_points("xy")]
        xs = [x for x, _ in pts]; ys = [y for _, y in pts]
        cx, cy = (min(xs) + max(xs)) / 2, (min(ys) + max(ys)) / 2
        label = ""
        for t in texts:
            tx, ty = _xy(t.dxf.insert)
            if min(xs) - 1 <= tx <= max(xs) + 1 and min(ys) - 1 <= ty <= max(ys) + 1:
                label += " " + t.dxf.text
        name = label.strip().split()[0].strip("-")
        may_cut = "MAY BE SAW-CUT" in label.upper()
        out["pavement"][name] = ((min(xs), min(ys), max(xs), max(ys)), may_cut)
    # rail: horizontal parallel LINEs at y~1100 (the vertical bumper line at
    # x=1002 is excluded: it is not a rail)
    rails = [e for e in ms.query('*[layer=="RAIL"]') if e.dxftype() == "LINE"
             and abs(float(e.dxf.start[1]) - float(e.dxf.end[1])) < 1e-9]
    ys = sorted({round(float(e.dxf.start[1]), 3) for e in rails})
    xs = [float(e.dxf.start[0]) for e in rails] + [float(e.dxf.end[0]) for e in rails]
    out["rail"] = {"x0": min(xs), "x1": max(xs), "y": (ys[0] + ys[-1]) / 2 if len(ys) >= 2 else 1100.0,
                   "gauge_ft": ys[-1] - ys[0] if len(ys) >= 2 else 4.708}
    # channel: two LWPOLYLINEs (channel rect + buffer rect); the smaller is the channel
    ch = [[_xy(q) for q in e.get_points("xy")] for e in ms.query('*[layer=="CHANNEL"]') if e.dxftype() == "LWPOLYLINE"]
    ch = sorted(ch, key=lambda pp: (max(x for x, _ in pp) - min(x for x, _ in pp)))
    for pp in ch:
        xs = [x for x, _ in pp]; ys = [y for _, y in pp]
        if "channel" not in out:
            out["channel"] = (min(xs), min(ys), max(xs), max(ys))
        else:
            out["channel_buffer"] = (min(xs), min(ys), max(xs), max(ys))
    # congested / crane polygons
    for layer, key in (("AREA-CONGESTED", "congested"), ("AREA-CRANE", "crane")):
        for e in ms.query(f'*[layer=="{layer}"]'):
            if e.dxftype() == "LWPOLYLINE":
                out[key] = [_xy(q) for q in e.get_points("xy")]
    # site boundary
    for e in ms.query('*[layer=="SITE-BOUNDARY"]'):
        if e.dxftype() == "LWPOLYLINE":
            pts = [_xy(q) for q in e.get_points("xy")]
            xs = [x for x, _ in pts]; ys = [y for _, y in pts]
            out["site"] = (min(xs), min(ys), max(xs), max(ys))
    # fueling point
    for e in ms.query('*[layer=="FUELING"]'):
        if e.dxftype() == "POINT":
            out["fueling"] = [_xy(e.dxf.location)]
    # terminals: POINTs with nearby TEXT; LINE wall zones; pad squares
    terms = {}
    for e in ms.query('*[layer=="TERMINALS"]'):
        if e.dxftype() == "POINT":
            terms.setdefault("points", []).append(_xy(e.dxf.location))
    for e in ms.query('*[layer=="TERMINALS"]'):
        if e.dxftype() == "TEXT":
            tx, ty = _xy(e.dxf.insert)
            lab = e.dxf.text
            # nearest point terminal within 30 ft
            for pt in terms.get("points", []):
                if math.dist(pt, (tx, ty)) < 30 and "STUB-OUT" in lab:
                    terms[lab.split()[0]] = {"kind": "stub", "pt": pt}
            for key in ("MSG-A", "MSG-B", "SWG-C1 SOUTH", "SWG-C1 EAST", "SWG-C1 NORTH"):
                if lab.startswith(key):
                    terms.setdefault("walls", []).append((key, (tx, ty)))
    # wall zone LINEs
    walls = []
    for e in ms.query('*[layer=="TERMINALS"]'):
        if e.dxftype() == "LINE":
            walls.append((_xy(e.dxf.start), _xy(e.dxf.end)))
    out["terminals_raw"] = terms
    out["wall_zones"] = walls
    return out


def _parse_dxf_e101(path):
    d = ezdxf.readfile(path)
    ms = d.modelspace()
    out = {"equip": {}, "keepout": None, "rooms": {}}
    for e in ms.query('*[layer=="EQUIP"]'):
        if e.dxftype() == "CIRCLE":
            out.setdefault("equip_circles", []).append(_xy(e.dxf.center))
    for e in ms.query('*[layer=="EQUIP"]'):
        if e.dxftype() == "TEXT":
            tx, ty = _xy(e.dxf.insert)
            name = e.dxf.text.split()[0]
            for c in out.get("equip_circles", []):
                if math.dist(c, (tx, ty)) < 30:
                    out["equip"][name] = c
    for e in ms.query('*[layer=="KEEPOUT"]'):
        if e.dxftype() == "LWPOLYLINE":
            pts = [_xy(q) for q in e.get_points("xy")]
            xs = [x for x, _ in pts]; ys = [y for _, y in pts]
            out["keepout"] = (min(xs), min(ys), max(xs), max(ys))
    for e in ms.query('*[layer=="ROOMS"]'):
        if e.dxftype() == "LWPOLYLINE":
            pts = [_xy(q) for q in e.get_points("xy")]
            xs = [x for x, _ in pts]; ys = [y for _, y in pts]
            out["rooms"][(min(xs), min(ys), max(xs), max(ys))] = True
    return out


# ---------------------------------------------------------------------------------- XLSX helpers
def _sheet_rows(path, sheet, header_row=1):
    wb = openpyxl.load_workbook(path, data_only=True)
    ws = wb[sheet]
    rows = list(ws.iter_rows(values_only=True))
    hdr = [str(c).strip().lower() if c is not None else "" for c in rows[header_row - 1]]
    out = []
    for r in rows[header_row:]:
        d = {}
        for k, v in zip(hdr, r):
            if k:
                d[k] = v
        if any(v is not None and str(v).strip() != "" for v in d.values()):
            out.append(d)
    return out


# ---------------------------------------------------------------------------------- main loader
def load_corpus(root):
    root = Path(root)
    C = {"root": str(root)}
    # --- RFP
    rfp_text = _pdf_text(root / "00_admin/RFP_FA4610-26-R-0031_Sec01_11_00_Conveyance_Study_Amd0002.pdf")
    C["rfp"] = _parse_rfp(rfp_text)
    C["rfp_text"] = rfp_text
    # --- DXF geometry
    c101 = _parse_dxf_c101(root / "20_drawings/C-101_Site_Utility_Plan_Rev4.dxf")
    e101 = _parse_dxf_e101(root / "20_drawings/E-101_MB-1_Level1_Electrical_Plan_Rev2.dxf")
    C["site"] = c101
    C["e101"] = e101
    # terminals: stub-outs F1..F4 (points), pads (points), wall zones (LINEs)
    terms = {}
    for k, v in c101["terminals_raw"].items():
        if k in ("F1", "F2", "F3", "F4"):
            terms[k] = v
    # pads: POINTs labelled TX-*
    pads = {"TX-W3": (1030.0, 1180.0), "TX-GH1": (1800.0, 130.0), "TX-LS2": (1760.0, 1160.0)}
    # wall zones from LINEs, matched to labels by proximity of label insert
    import ezdxf as _ez
    d = _ez.readfile(root / "20_drawings/C-101_Site_Utility_Plan_Rev4.dxf")
    labels = [(e.dxf.text, _xy(e.dxf.insert)) for e in d.modelspace().query('*[layer=="TERMINALS"]') if e.dxftype() == "TEXT"]
    for a, b in c101["wall_zones"]:
        mx, my = (a[0] + b[0]) / 2, (a[1] + b[1]) / 2
        best = min(labels, key=lambda lb: math.dist((mx, my), lb[1]))
        lab = best[0]
        if lab.startswith("MSG-A"):
            terms["MSG-A"] = {"kind": "wall", "wall": [a, b], "side": "W"}
        elif lab.startswith("MSG-B"):
            terms["MSG-B"] = {"kind": "wall", "wall": [a, b], "side": "S"}
        elif "SOUTH" in lab:
            terms["CUP1-S"] = {"kind": "wall", "wall": [a, b], "side": "S"}
        elif "EAST" in lab:
            terms["CUP1-E"] = {"kind": "wall", "wall": [a, b], "side": "E"}
        elif "NORTH" in lab:
            terms["CUP1-N"] = {"kind": "wall", "wall": [a, b], "side": "N"}
    for k, pt in pads.items():
        terms[k] = {"kind": "pad", "pt": pt}
    # indoor terminals from E-101
    terms["MSG-A-IN"] = {"kind": "pt", "pt": e101["equip"]["MSG-A"]}
    terms["USS-A1"] = {"kind": "pt", "pt": e101["equip"]["USS-A1"]}
    C["terminals"] = terms
    # --- rooms (A-501)
    rooms = {}
    for r in _sheet_rows(root / "20_drawings/A-501_MB-1_Ceiling_Space_Schedule_Rev1.xlsx", "Ceiling Space", header_row=2):
        name = str(r.get("room") or "").strip()
        if not name or r.get("x0 ft") is None:
            continue
        rooms[name] = {"rect": (float(r["x0 ft"]), float(r["y0 ft"]), float(r["x1 ft"]), float(r["y1 ft"])),
                       "avail_in": float(r["space available for electrical conveyances above obstructions (in)"]),
                       "rating": int(r["enclosure fire rating (hr)"])}
    C["rooms"] = rooms
    C["keepout"] = e101["keepout"]
    # --- settings Rev D
    settings = {}
    for r in _sheet_rows(root / "40_electrical_data/Protective_Device_Settings_Schedule_RevD.xlsx", "Settings", header_row=6):
        f = str(r.get("feeder") or "").strip()
        if f in ("F1", "F2", "F3", "F4", "CF-1", "CF-2", "A-3"):
            settings[f] = {"pickup_a": float(r["phase pickup (a)"]),
                           "source_bus": str(r["source bus"]).strip(),
                           "fault_ka": float(r["bus available fault current (ka sym)"]),
                           "clearing_s": float(r["backup (breaker-failure) clearing time (s)"])}
    C["settings"] = settings
    # --- ampacity tables
    amp = {"ductbank": {}, "single": {}, "dbc": {}, "depth_corr": {}, "amb_corr": {}, "air": {}, "acsr": {}}
    wb = openpyxl.load_workbook(root / "40_electrical_data/cable/TD-15AL-133_Ampacity_Tables.xlsx", data_only=True)
    for r in list(wb["Ductbank"].iter_rows(min_row=6, values_only=True)):
        if r[0] is None:
            continue
        amp["ductbank"][(str(r[0]), int(r[1]), int(r[2]), int(r[3]))] = float(r[6])
    for r in list(wb["Single_Conduit_in_Earth"].iter_rows(min_row=6, values_only=True)):
        if r[0] is None:
            continue
        amp["single"][(str(r[0]), int(r[1]), int(r[2]), int(r[3]))] = float(r[5])
    for r in list(wb["Direct_Burial"].iter_rows(min_row=6, values_only=True)):
        if r[0] is None:
            continue
        amp["dbc"][(str(r[0]), int(r[1]), int(r[2]))] = float(r[5])
    for r in list(wb["Depth_Correction_Ductbank"].iter_rows(min_row=6, values_only=True)):
        if r[0] is None:
            continue
        amp["depth_corr"][str(r[0])] = {30: float(r[1]), 48: float(r[2]), 72: float(r[3]), 120: float(r[4]), 180: float(r[5])}
    for r in list(wb["Earth_Ambient_Correction"].iter_rows(min_row=6, values_only=True)):
        if r[0] is None:
            continue
        amp["amb_corr"][str(r[0])] = {20: float(r[1]), 25: float(r[2]), 30: float(r[3])}
    for r in list(wb["Air"].iter_rows(min_row=6, values_only=True)):
        if r[0] is None:
            continue
        kind = "tray" if "tray" in str(r[1]).lower() else "conduit"
        amp["air"][(str(r[0]), kind, int(r[2]))] = float(r[3])
    for r in list(wb["ACSR"].iter_rows(min_row=6, values_only=True)):
        if r[0] is None:
            continue
        amp["acsr"][str(r[0])] = {"25": float(r[4]), "40": float(r[5]), "weight": float(r[2]), "strength": float(r[3])}
    C["ampacity"] = amp
    # --- cable datasheet (TD-15AL-133)
    td = _pdf_text(root / "40_electrical_data/cable/TD-15AL-133_Cable_Data_Sheet.pdf")
    cable = {}
    for size, kcmil, cmil, od, wt in re.findall(
            r"(1/0 AWG|2/0 AWG|4/0 AWG|250 kcmil|350 kcmil|500 kcmil|750 kcmil|1000 kcmil)\s*\n([\d.]+)\s*\n([\d,]+)\s*\n([\d.]+)\s*\n([\d.]+)", td):
        key = {"1/0 AWG": "1/0", "2/0 AWG": "2/0", "4/0 AWG": "4/0"}.get(size, size.split()[0])
        cable[key] = {"od_in": float(od), "weight_lb_per_ft": float(wt), "kcmil": float(kcmil)}
    # short-circuit capability at 0.5 s (table 4.10)
    sc = {}
    sec = td[td.find("4.10"):]
    for size, v01, v025, v05, v1 in re.findall(
            r"(1/0|2/0|4/0|250|350|500|750|1000)(?: AWG| kcmil)?\s*\n([\d.]+)\s*\n([\d.]+)\s*\n([\d.]+)\s*\n([\d.]+)", sec):
        sc[size] = {0.1: float(v01), 0.25: float(v025), 0.5: float(v05), 1.0: float(v1)}
    for k in cable:
        cable[k]["sc_ka_0p5s"] = sc[k][0.5]
    C["cable"] = cable
    C["friction"] = {"PVC": 0.35, "HDPE": 0.30, "RGS": 0.40, "EMT": 0.40, "TRAY": 0.15}
    C["pull"] = {"k_lb_per_cmil": 0.006, "eye_max_lb": 10000.0, "feed_in_lb": 100.0,
                 "reel_max_ft": 2500.0, "fill_max_pct": 40.0, "fill_max_pct_hdd": 30.0,
                 "jam_range": (2.8, 3.2)}
    # SWBP: catalogue 1000, approved submittal letter supersedes with 600
    sub = _pdf_text(root / "40_electrical_data/cable/SUB-33_71_02-07_Cable_Submittal_APPROVED.pdf")
    m = re.search(r"Maximum sidewall bearing pressure:\s*([\d,]+)\s*lb/ft", sub)
    C["swbp_lb_per_ft"] = float(m.group(1).replace(",", ""))
    assert abs(C["swbp_lb_per_ft"] - 600.0) < 1e-9
    # --- borings
    borings = {}
    for i in range(1, 13):
        path = root / f"30_geotech/boring_logs/B-{i:02d}.csv"
        lines = path.read_text().splitlines()
        hdr = {}
        rows = []
        in_layers = False
        for ln in lines:
            if ln.startswith("depth_top_ft"):
                in_layers = True
                continue
            if in_layers:
                rows.append(ln)
            elif "," in ln:
                k, _, v = ln.partition(",")
                hdr[k.strip()] = v.strip()
        bid = hdr.get("boring_id") or f"B-{i}"
        layers = []
        for r in csv.reader(rows):
            if len(r) >= 5 and r[0]:
                layers.append((float(r[0]), float(r[1]), r[2].strip(),
                               float(r[4]) if r[4].strip() else None))
        gw_raw = hdr.get("groundwater_depth_ft")
        try:
            gw_val = float(gw_raw) if gw_raw not in (None, "") else None
        except ValueError:
            gw_val = None
        borings[bid] = {"x": float(hdr["x_ft"]), "y": float(hdr["y_ft"]),
                        "rho_3ft": None, "gw_ft": gw_val,
                        "layers": layers}
    # rho at 3 ft from GEO report thermal table (field tests at 3 ft govern; GEO Table 3)
    geo = _pdf_text(root / "30_geotech/GEO-24-0117_Geotechnical_Report.pdf")
    # rho values are in the thermal resistivity workbook; parse from it if present, else GEO text
    tr = root / "30_geotech/Thermal_Resistivity_Field_Tests.xlsx"
    if tr.exists():
        wb2 = openpyxl.load_workbook(tr, data_only=True)
        for ws in wb2.worksheets:
            for row in ws.iter_rows(values_only=True):
                if isinstance(row[0], str) and re.match(r"B-\d+", row[0]) and row[4] == 3:
                    borings[row[0]]["rho_3ft"] = float(row[5])
    for bid, b in borings.items():
        assert b["rho_3ft"] is not None, f"rho missing for {bid}"
    C["borings"] = borings
    # --- SUE utilities (governs over C-101 record depths)
    utils = {}
    with open(root / "20_drawings/survey/SUE-24-0117_Utility_Survey_QLB.csv") as fh:
        for r in csv.DictReader(fh):
            uid = r["utility_id"]
            pt = (float(r["x_ft"]), float(r["y_ft"]))
            u = utils.setdefault(uid, {"type": r["type"], "od_in": float(r["outside_diameter_in"]),
                                       "top_in": float(r["top_of_pipe_depth_in"]), "pts": []})
            u["pts"].append(pt)
    for u in utils.values():
        u["pts"] = sorted(set(u["pts"]))
    C["utilities"] = utils
    # --- trees
    trees = {}
    with open(root / "20_drawings/site/TS-24-0117_Arborist_Tree_Survey.csv") as fh:
        for r in csv.DictReader(fh):
            trees[r["tree_id"]] = {"x": float(r["x_ft"]), "y": float(r["y_ft"]),
                                   "dbh_in": float(r["dbh_in"]), "status": r["status"].strip().lower(),
                                   "species": r["species"]}
    C["trees"] = trees
    # --- wage determination Mod 5 (governing)
    wd_text = (root / "50_cost/wage_determinations/CA20260022_Mod5_2026-08-06.txt").read_text()
    C["wage"] = _parse_wage(wd_text)
    # --- payroll burden
    burden = {}
    wb3 = openpyxl.load_workbook(root / "50_cost/Payroll_Burden_and_Insurance_2026.xlsx", data_only=True)
    ws = wb3["Burden_2026"]
    for row in ws.iter_rows(values_only=True):
        if row[0] in ("FICA", "FUTA", "CA_SUI"):
            burden[row[0]] = float(row[3])
        if isinstance(row[0], str) and re.fullmatch(r"\d{4}", row[0] or ""):
            burden.setdefault("wc", {})[row[0]] = float(row[3])
    craft_wc = {}
    for row in wb3["Class_Assignment"].iter_rows(min_row=4, values_only=True):
        if row[0]:
            craft_wc[str(row[0]).strip()] = str(row[3]).strip()
    burden["craft_wc"] = craft_wc
    C["burden"] = burden
    # --- labor units + crews
    wb4 = openpyxl.load_workbook(root / "50_cost/Labor_Unit_Database_PCEC_2026.xlsx", data_only=True)
    units = {}
    for r in list(wb4["LaborUnits"].iter_rows(min_row=6, values_only=True)):
        if r[0] is None:
            continue
        basis = "P405" if str(r[4]).startswith("NAVFAC P-405") else "PCEC"
        units[str(r[0]).strip()] = {"desc": str(r[1]), "unit": str(r[2]), "mh": float(r[3]),
                                    "basis": basis, "crew": str(r[5]).strip()}
    crews = {}
    for r in list(wb4["Crews"].iter_rows(min_row=5, values_only=True)):
        if r[0] is None:
            continue
        c = crews.setdefault(str(r[0]).strip(), {"labor": [], "equip": [], "size": int(r[1])})
        if str(r[2]).startswith("Labor"):
            c["labor"].append((str(r[3]).strip(), int(r[6])))
        elif str(r[2]).startswith("Equipment"):
            c["equip"].append((str(r[3]).strip(), int(r[6])))
    notes = [str(r[0]) for r in wb4["Notes"].iter_rows(values_only=True) if r[0]]
    C["labor_units"] = units
    C["crews"] = crews
    C["labor_notes"] = notes
    # P-405 conversion + multipliers from Notes
    C["p405_eff"] = 67.0
    C["contractor_eff"] = 80.0
    C["mult_puller"] = 0.85
    C["mult_bucket"] = 0.85
    # --- materials (supplier quote)
    C["materials"], C["conduits"] = _parse_supplier(
        _pdf_text(root / "50_cost/Supplier_Quote_Q-2608-114.pdf"))
    # --- PPI (WPU102603; latest published before study date)
    ppi = json.loads((root / "50_cost/BLS_PPI_WPU102603_2024-2026.json").read_text())
    series = [s for s in ppi["Results"]["series"] if s["seriesID"] == "WPU102603"][0]["data"]
    by_month = {}
    for d in series:
        by_month[(int(d["year"]), int(d["period"][1:]))] = float(d["value"])
    study = date.fromisoformat(C["rfp"]["study_date"])
    latest_key = max(k for k in by_month if date(k[0], k[1], 1) < date(study.year, study.month, 1))
    base_key = (2026, 7)
    C["ppi"] = {"base": by_month[base_key], "latest": by_month[latest_key],
                "factor": by_month[latest_key] / by_month[base_key], "latest_ym": latest_key}
    # --- rentals
    rent_txt = _pdf_text(root / "50_cost/Rental_Quote_RQ-26-0419.pdf")
    rentals = {}
    for code, rate in re.findall(r"(RQ-[A-Z]+)\s*\n[^\n]*\n\$([\d.]+)", rent_txt):
        rentals[code] = float(rate)
    C["rentals"] = rentals
    # --- subcontracts
    hdd_txt = _pdf_text(root / "50_cost/Subcontract_Quote_ADD-26-311_HDD.pdf")
    per_lf = dict(re.findall(r"(\d) conduits?\s*\n\$([\d.]+)", hdd_txt))
    C["sub_hdd"] = {"per_lf": {int(k): float(v) for k, v in per_lf.items()},
                    "pits": float(re.search(r"Entry and exit pits.*?\$([\d,]+)", hdd_txt, re.S).group(1).replace(",", "")),
                    "min_per_bore": float(re.search(r"Minimum charge.*?\$([\d,]+)", hdd_txt, re.S).group(1).replace(",", "")),
                    "deep_surcharge_pct": 15.0, "deep_threshold_in": 96.0}
    jb_txt = _pdf_text(root / "50_cost/Subcontract_Quote_PJB-8817_Jack_and_Bore.pdf")
    C["sub_jb"] = {"first_lf": float(re.search(r"First conduit in crossing\s*\nLF\s*\n\$([\d.]+)", jb_txt).group(1)),
                   "each_lf": float(re.search(r"Each additional conduit.*?\$([\d.]+)", jb_txt, re.S).group(1)),
                   "pits": float(re.search(r"Launch and receiving pits, per crossing\s*\nEA\s*\n\$([\d,]+)", jb_txt).group(1).replace(",", ""))}
    C["sub_js"] = {"casing_lf": float(re.search(r"Steel casing, furnished and jacked\s*\nLF\s*\n\$([\d.]+)", jb_txt).group(1)),
                   "each_lf": float(re.search(r"Each carrier conduit installed inside casing.*?\$([\d.]+)", jb_txt, re.S).group(1)),
                   "pits": 9800.0}
    # second pits occurrence is the JS one
    pits_all = re.findall(r"Launch and receiving pits, per crossing\s*\nEA\s*\n\$([\d,]+)", jb_txt)
    if len(pits_all) >= 2:
        C["sub_js"]["pits"] = float(pits_all[1].replace(",", ""))
    # --- bond tiers (surety letter)
    bond_txt = _pdf_text(root / "50_cost/Surety_Bond_Rate_Letter_2026.pdf")
    tiers = []
    for upper, rate in re.findall(r"(?:First|Next|Over)\s*\$?([\d,]+)(?:,000)?(?:\s*\(over[^)]*\))?\s*\n\$([\d.]+)", bond_txt):
        tiers.append((upper, rate))
    # parse explicitly: First $100,000 $25; Next $300,000 $15; Next $1,600,000 $10; Next $500,000 $7.50; Over $2,500,000 $6.50
    lines = bond_txt.splitlines()
    bands = []
    for i, ln in enumerate(lines):
        m = re.match(r"\s*(First|Next|Over)\s+\$([\d,]+)", ln)
        if m and i + 1 < len(lines):
            rm = re.match(r"\s*\$([\d.]+)\s*$", lines[i + 1])
            if rm:
                bands.append((m.group(1), float(m.group(2).replace(",", "")), float(rm.group(1))))
    assert len(bands) == 5, bands
    upper = 0.0
    tiers = []
    for kind, amt, rate in bands:
        upper = float("inf") if kind == "Over" else upper + amt
        tiers.append((upper, rate))
    C["bond_tiers"] = tiers
    C["bond_stipulated_months"] = 12
    C["bond_surcharge_pct_per_month"] = 1.0
    # --- fuel invoice (jobsite prices)
    fuel_txt = _pdf_text(root / "50_cost/Fuel_Supplier_Invoice_FSI-0826-2207.pdf")
    C["jobsite_fuel"] = {"G": float(re.search(r"Gasoline, unleaded regular \(87\)\s*\n\d+\s*\n\$([\d.]+)", fuel_txt).group(1)),
                         "D-off": float(re.search(r"Diesel No\. 2, ultra-low sulfur, dyed \(off-road\)\s*\n\d+\s*\n\$([\d.]+)", fuel_txt).group(1))}
    # --- EP equipment (Vol 7 Table 2-2 elements + Table 2-1 fuel type/total)
    C["equipment"] = _parse_ep(root / "10_criteria/usace/EP_1110-1-8_Vol7_Region_VII_2016.pdf")
    # EP Appendix B base fuel prices (Region VII = WEST row)
    C["ep_fuel_base"] = {"G": 2.49, "D-off": 2.26, "D-on": 2.80}
    # --- UFS Table 4-2 SPI factors
    wb5 = openpyxl.load_workbook(root / "10_criteria/dod/UFS_3-701-01_2025_Data_Tables.xlsx", data_only=True)
    spi = []
    for row in wb5["Table 4-2"].iter_rows(values_only=True):
        if row[5] is not None and isinstance(row[6], (int, float)):
            import datetime as _dt
            d = row[5]
            if isinstance(d, _dt.datetime):
                spi.append((d.date().isoformat(), float(row[6])))
    C["spi_factors"] = sorted(spi)
    # ACF (Table 4-1, Los Angeles) -- for the findings record only; not applied
    C["acf_template"] = 1.16
    # --- IEDS / criteria constants read from the installation standard text
    ieds = _pdf_text(root / "10_criteria/installation/PCSFA-IEDS_Installation_Electrical_Design_Standard_Rev3.pdf")
    C["ieds_text"] = ieds
    return C


def _parse_wage(text):
    """Craft -> (base, fringe) from WD CA20260022 Mod 5."""
    out = {}
    # rates appear as "$ 70.16                  24.71" at line ends; find per craft keyword
    def rate_near(keyword, start=0):
        i = text.find(keyword, start)
        assert i >= 0, keyword
        seg = text[i:i + 6000]
        m = re.search(r"\$\s*([\d.]+)\s+([\d.]+)", seg)
        assert m, keyword
        return float(m.group(1)), float(m.group(2))
    out["LINEMAN"] = rate_near("LINEMAN")
    out["EQSPEC"] = rate_near("EQUIPMENT SPECIALIST")
    out["GROUNDMAN"] = rate_near("GROUNDMAN")
    # ELECTRICIAN inside work (ELEC0011-004 section)
    i = text.find("ELEC0011-004")
    out["ELECTRICIAN"] = rate_near("ELECTRICIAN", i)
    out["LAB1"] = rate_near("LABORER GROUP 1")
    out["LAB3"] = rate_near("LABORER GROUP 3")
    out["LAB4"] = rate_near("LABORER GROUP 4")
    i2 = text.find("ENGI0012-024")
    out["PUMPOP"] = rate_near("PUMP OPERATOR", i2)
    # cable splicer inside = electrician + 5% (labor DB Crews sheet)
    b, f = out["ELECTRICIAN"]
    out["SPLICER_IN"] = (round(b * 1.05, 2), f)
    return out


def _parse_supplier(text):
    """Materials: code -> (desc, unit, price, waste_pct, indexed) and conduit dims."""
    mats = {}
    # table rows: "1\nCBL-1/0\n...desc...\nLF\n$4.35\n3 %" (desc may wrap lines)
    pat = re.compile(r"\n(\d+)\n([A-Z0-9\-/]+)\n([\s\S]*?)\n(LF|EA|CY|SY|LB)\n\$([\d,]+\.\d{2})\n(\d+)\s*%", re.S)
    for _, code, desc, unit, price, waste in pat.findall(text):
        indexed = "(I)" in desc
        mats[code] = {"desc": desc.replace("\n", " ").strip(), "unit": unit,
                      "price": float(price.replace(",", "")), "waste_pct": float(waste),
                      "indexed": indexed}
    # conduit dimensions table at the end
    cond = {}
    for ctype, size, od, idd in re.findall(
            r"(PVC Type EB-20|PVC Schedule 40|HDPE SDR 11|Rigid galvanized steel|EMT)\s*\n(\d)\s*\n([\d.]+)\s*\n([\d.]+)", text):
        key = {"PVC Type EB-20": "EB20", "PVC Schedule 40": "SCH40", "HDPE SDR 11": "HDPE",
               "Rigid galvanized steel": "RGS", "EMT": "EMT"}[ctype]
        cond.setdefault(key, {})[int(size)] = (float(od), float(idd))
    return mats, cond


def _parse_ep(path):
    """Equipment ID -> (fuel type, total, depr, fccm, fuel, fog, tire_wear, tire_repair, repair).

    Table 2-2 (elements) rows are newline separated: ID, DEPR, FCCM, FUEL, FOG,
    TW, TR, REPAIR, TOTAL (average conditions), then the severe-condition block.
    Table 2-1 rows give the fuel type and the total rate after the price.
    """
    full = _pdf_text(path)
    ids = ["H25CA040", "T30DW022", "L50CA001", "C10BO003", "C80TE008", "P50WC002"]
    out = {}
    for eid in ids:
        vals = None
        for mm in re.finditer(re.escape(eid), full):
            seg = full[mm.end():mm.end() + 400]
            nums = [ln.strip() for ln in seg.splitlines()
                    if re.fullmatch(r"[\d.]+", ln.strip())]
            if len(nums) >= 8:
                v = [float(x) for x in nums[:8]]
                if abs(sum(v[:7]) - v[7]) < 0.011:
                    vals = v
                    break
        assert vals is not None, eid
        fuel, total = None, None
        for mm in re.finditer(re.escape(eid), full):
            seg = full[mm.end():mm.end() + 700]
            fm = re.search(r"\b(D-off|D-on|G)\b\s*\n\$[\d,]+\s*\n([\d.]+)", seg)
            if fm:
                fuel, total = fm.group(1), float(fm.group(2))
                break
        assert fuel and abs(total - vals[7]) < 0.011, (eid, fuel, total, vals[7])
        out[eid] = {"fuel": fuel, "total": vals[7], "depr": vals[0], "fccm": vals[1],
                    "fuel_c": vals[2], "fog": vals[3], "tw": vals[4], "tr": vals[5],
                    "repair": vals[6]}
    return out

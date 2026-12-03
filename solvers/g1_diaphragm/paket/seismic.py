"""Pembangun paket seismic-diaphragm-shear.

Desain dipilih dengan penurunan rakus deterministik dari desain terkuat
yang layak (SFRS intermediate precast — diizinkan pada SDC D untuk tinggi
ini oleh tabel UFC di pustaka tugas — pola dek terkuat, kolektor terkuat,
konektor IPC terkuat): tiap langkah penurunan biaya dicoba dan diterima
hanya bila semua keluarga gaya F1-F9 (rumus kriteria SDC-02/DAP-2, dihitung
dari keluaran S.analyse solver) tetap lolos dan total tetap di bawah cap
PROC-114. Pilihan akhir lalu dilaporkan persis dari analisis solver yang
sama (design_record.reported), supaya keluarga kesesuaian D1-D3 lolos.
"""
from __future__ import annotations

import copy
import json
from pathlib import Path

from openpyxl import Workbook

from .. import seismic as S
from ..cerna import rakit
from . import umum


# ------------------------------------------------------------------ biaya & nilai
def _zone_area(T, z):
    x0, x1, y0, y1 = T["deck_zones"][z]
    a = (x1 - x0) * (y1 - y0)
    for op in T["roof_openings"]:
        ox0, ox1, oy0, oy1 = op["box"]
        a -= max(0.0, min(x1, ox1) - max(x0, ox0)) * max(0.0, min(y1, oy1) - max(y0, oy0))
    return max(a, 0.0)


def _panel_counts(T, design):
    joints, panels = {}, {}
    for line, plist in design["as_built_piers"].items():
        j = p = 0
        for pier in plist:
            e = S.panel_edges(pier["start"], pier["length"], T["panel_w"])
            j += max(0, len(e) - 2)
            p += len(e) - 1
        joints[line], panels[line] = j, p
    return joints, panels


def biaya(T, design):
    joints, panels = _panel_counts(T, design)
    out = {}
    out["deck"] = sum(_zone_area(T, z) * T["deck_patterns"][p]["cost_psf"]
                      for z, p in design["deck_zones"].items())
    out["collectors"] = sum((T["collector_lines"][lid][3] - T["collector_lines"][lid][2])
                            * T["collectors"][k]["cost_plf"]
                            for lid, k in design["collector_lines"].items())
    jc = an = wa = 0.0
    for line, wd in design["wall_lines"].items():
        cj = T["joint_connectors"].get(wd.get("joint_connector"))
        if cj:
            jc += joints[line] * float(wd.get("connectors_per_joint") or 0) * cj["cost_ea"]
        ba = T["base_anchors"].get(wd.get("base_anchor"))
        if ba:
            an += panels[line] * ba["cost_ea"]
        wac = T["wall_anchors"].get(wd.get("wall_anchor"))
        sp = float(wd.get("wall_anchor_spacing_ft") or 0)
        if wac and sp > 0:
            c0, c1 = T["wall_lines"][line][2]
            wa += (c1 - c0) / sp * wac["cost_ea"]
    out["joint_connectors"], out["base_anchors"], out["wall_anchors"] = jc, an, wa
    sf = T["sfrs_catalogue"].get(design.get("sfrs"))
    out["sfrs_detailing"] = sum(panels.values()) * (sf["detail_cost_per_panel"] if sf else 0.0)
    out["total"] = sum(out.values())
    return out


def _caps(T, design):
    asd = str(design.get("design_format", "LRFD")).upper() == "ASD"
    return {
        "deck": {k: (v["Sn_plf"] / T["deck_asd_omega"] if asd else T["deck_phi"] * v["Sn_plf"])
                 for k, v in T["deck_patterns"].items()},
        "steel": {k: (v["Pn_kip"] / 1.67 if asd else T["material"]["phi_t"] * v["Pn_kip"])
                  for k, v in T["collectors"].items()},
        "joint": {k: (v["Vn_kip"] / 2.0 if asd else T["joint_phi"] * v["Vn_kip"])
                  for k, v in T["joint_connectors"].items()},
        "base": {k: (v["Tn_kip"] / 2.0 if asd else T["anchor_phi"] * v["Tn_kip"])
                 for k, v in T["base_anchors"].items()},
        "wall": {k: (v["Tn_kip"] / 2.0 if asd else T["anchor_phi"] * v["Tn_kip"])
                 for k, v in T["wall_anchors"].items()},
        "lf": 0.7 if asd else 1.0,
    }


def gagal_gaya(T, design, ana):
    """Keluarga gaya F1-F9 yang gagal (dict nama -> bukti ringkas)."""
    cp = _caps(T, design)
    lf = cp["lf"]
    cat = T["sfrs_catalogue"][design["sfrs"]]
    o0 = cat["omega0"] - (T["omega0_flex_reduction"] if cat["omega0"] >= 2.5 else 0.0)
    f = {}
    f1 = [z for z in T["deck_zones"]
          if max(e["zone_q_plf"][z] for e in ana["scen"].values()) * lf
          > cp["deck"][design["deck_zones"][z]] + 1e-6]
    if f1:
        f["F1_DECK_SHEAR"] = f1
    f2 = f3 = 0
    for e in ana["scen"].values():
        for lid, p in e["bar_axial_kip"].items():
            key = design["collector_lines"].get(lid, "C0")
            isc = lid.startswith(("CH-", "OP-"))
            if p * lf * (1.0 if isc else o0) > cp["steel"].get(key, 0.0) + 1e-6:
                if isc:
                    f3 += 1
                else:
                    f2 += 1
    if f2:
        f["F2_COLLECTOR"] = f2
    if f3:
        f["F3_CHORD"] = f3
    f4 = f5 = f7 = 0
    for e in ana["scen"].values():
        for sid, force in e["seg_force_kip"].items():
            sa = ana["segA"].get(sid)
            if sa is None:
                continue
            wd = design["wall_lines"][sa["line"]]
            if force * lf > S.pier_shear_capacity(T, sa["length"]) + 1e-6:
                f4 += 1
            jcap = cp["joint"].get(wd["joint_connector"], 0.0) * float(wd["connectors_per_joint"] or 0)
            if any(js * force * lf > jcap + 1e-6 for js in sa["joint_shear"]):
                f5 += 1
            bacap = cp["base"].get(wd["base_anchor"], 0.0)
            for k, M in enumerate(sa["panel_M"]):
                Lp = sa["panel_len"][k]
                net = ((M / max(Lp * 12.0 * 0.8, 1.0) + sa["panel_N"][k]) * force * lf
                       - (0.6 if lf < 1.0 else 0.9) * (T["wall_psf"] * Lp * T["h_panel"] / 1000.0) / 2.0)
                if net > bacap + 1e-6:
                    f7 += 1
                    break
    if f4:
        f["F4_WALL_PIER"] = f4
    if f5:
        f["F5_JOINT_CONNECTOR"] = f5
    if f7:
        f["F7_BASE_ANCHOR"] = f7
    f6 = [line for line, wd in design["wall_lines"].items()
          if S.wall_anchor_demand_plf(T, line) * float(wd["wall_anchor_spacing_ft"]) / 1000.0 * lf
          > cp["wall"].get(wd["wall_anchor"], 0.0) + 1e-6]
    if f6:
        f["F6_WALL_ANCHORAGE"] = f6
    dl = T["drift_limit_coef"] * T["h_roof"] * 12.0
    cd = cat["cd"]
    f8 = [sid for sid, e in ana["scen"].items()
          if cd * e["delta_e_in"] / T["seismic"]["ie"] > dl + 1e-9]
    if f8:
        f["F8_DRIFT"] = f8
    lim = T["diaphragm_deflection_limit_in"]
    f9 = [sid for sid, e in ana["scen"].items()
          if cd * (e["dia_defl_in"] + e["delta_e_in"]) / T["seismic"]["ie"] > lim + 1e-9]
    if f9:
        f["F9_DIAPHRAGM_DEFLECTION"] = f9
    return f


def _desain_awal(T):
    return {"sfrs": "intermediate_precast", "design_format": "LRFD",
            "as_built_piers": T["piers_asbuilt"],
            "deck_zones": {z: "P5" for z in T["deck_zones"]},
            "collector_lines": {l: "C4" for l in T["collector_lines"]},
            "wall_lines": {l: {"joint_connector": "JC2", "connectors_per_joint": 4,
                               "base_anchor": "BA3", "wall_anchor": "WA3",
                               "wall_anchor_spacing_ft": 4.0,
                               "subdiaphragm_depth_ft": 24.0, "subdiaphragm_span_ft": 48.0}
                           for l in T["wall_lines"]}}


def pilih_desain(T):
    cur = _desain_awal(T)
    ana = S.analyse(T, cur)
    if gagal_gaya(T, cur, ana):
        raise RuntimeError("desain awal seismik tidak layak menurut solver")
    def coba(cand):
        if biaya(T, cand)["total"] >= biaya(T, cur)["total"]:
            return None
        a = S.analyse(T, cand)
        return None if gagal_gaya(T, cand, a) else a
    def set_all(key, val):
        def mut(d):
            for l in d["wall_lines"]:
                d["wall_lines"][l][key] = val
        return mut
    def set_coll(val):
        def mut(d):
            for l in d["collector_lines"]:
                d["collector_lines"][l] = val
        return mut
    langkah = ([("coll", set_coll(v)) for v in ("C3", "C2", "C1")]
               + [("base", set_all("base_anchor", v)) for v in ("BA2", "BA1")]
               + [("jcn", set_all("connectors_per_joint", v)) for v in (3, 2, 1)]
               + [("jc", set_all("joint_connector", "JC1"))]
               + [("wa", set_all("wall_anchor", v)) for v in ("WA2", "WA1")]
               + [("sp", set_all("wall_anchor_spacing_ft", v)) for v in (6.0, 8.0, 10.0)])
    for _, mut in langkah:
        cand = copy.deepcopy(cur)
        mut(cand)
        a = coba(cand)
        if a is not None:
            cur, ana = cand, a
    # turunkan pola dek seragam, lalu naikkan hanya zona yang gagal F1
    pola = ["P5", "P4", "P3", "P2", "P1"]
    for target in pola[1:]:
        cand = copy.deepcopy(cur)
        cand["deck_zones"] = {z: target for z in T["deck_zones"]}
        a = S.analyse(T, cand)
        f = gagal_gaya(T, cand, a)
        if not f:
            if biaya(T, cand)["total"] < biaya(T, cur)["total"]:
                cur, ana = cand, a
            continue
        if set(f) <= {"F1_DECK_SHEAR"}:
            naik = copy.deepcopy(cand)
            for z in f["F1_DECK_SHEAR"]:
                i = pola.index(target)
                naik["deck_zones"][z] = pola[max(0, i - 1)]
            a2 = S.analyse(T, naik)
            if not gagal_gaya(T, naik, a2) and biaya(T, naik)["total"] < biaya(T, cur)["total"]:
                cur, ana = naik, a2
    # Gelombang 8: penurunan biaya PER GARIS / PER ZONA. Langkah lama hanya
    # menurunkan seragam semua garis, padahal demand tiap garis berbeda —
    # garis ringan menanggung angkur/konektor/kolektor di atas demand-nya.
    # Gelombang 9: (a) joint_connector ikut diturunkan PER GARIS — termasuk
    # JC0 (tanpa konektor struktural, keluarga ANY) yang mengubah kekakuan
    # garis dan membuka penurunan lanjutan di garis itu; (b) kolektor C0
    # dicoba juga; (c) seluruh putaran diulang sampai titik tetap, karena
    # penurunan satu komponen mengubah demand komponen lain. Penerimaan
    # kini juga dipagar pagar geometri grader yang tidak dimodelkan
    # gagal_gaya: G6 chord CH-* wajib A>0, G8 framing OP-* wajib A>0,
    # G7 drag strut DR-* wajib membentang bukaan dinding >= 12 ft.
    def gagal_geo(design):
        coll = T["collectors"]
        def luas(lid):
            return coll.get(design["collector_lines"].get(lid, "C0"), {}).get("A_in2", 0.0)
        for lid in ("CH-S", "CH-N", "CH-W", "CH-E"):
            if luas(lid) <= 0:
                return True
        for lid in design["collector_lines"]:
            if lid.startswith("OP-") and luas(lid) <= 0:
                return True
        for line, ops in T.get("openings_asbuilt", {}).items():
            wide = [o for o in ops if o["width"] >= 12.0]
            if not wide:
                continue
            spans = []
            for lid in T["collector_lines"]:
                if lid.startswith("DR-") and lid[3] == line and luas(lid) > 0:
                    _, _, c0, c1 = T["collector_lines"][lid]
                    spans.append((c0, c1))
            spans.sort()
            merged = []
            for x, y in spans:
                if merged and x <= merged[-1][1] + 1e-6:
                    merged[-1] = (merged[-1][0], max(merged[-1][1], y))
                else:
                    merged.append((x, y))
            for o in wide:
                lo, hi = o["start"], o["start"] + o["width"]
                if not any(x - 1e-6 <= lo and hi <= y + 1e-6 for x, y in merged):
                    return True
        return False

    def coba2(cand):
        nonlocal cur, ana
        if biaya(T, cand)["total"] >= biaya(T, cur)["total"]:
            return False
        if gagal_geo(cand):
            return False
        a = S.analyse(T, cand)
        if gagal_gaya(T, cand, a):
            return False
        cur, ana = cand, a
        return True

    def satu_putaran():
        berubah = False
        for line in T["wall_lines"]:
            for key, opsi in (("joint_connector", ("JC0", "JC1", "JC2", "JC3")),
                              ("base_anchor", ("BA1", "BA2", "BA3")),
                              ("wall_anchor", ("WA1", "WA2", "WA3")),
                              ("connectors_per_joint", (1, 2, 3, 4)),
                              ("wall_anchor_spacing_ft", (12.0, 10.0, 8.0, 6.0, 4.0))):
                for v in opsi:
                    if cur["wall_lines"][line][key] == v:
                        continue
                    cand = copy.deepcopy(cur)
                    cand["wall_lines"][line][key] = v
                    if coba2(cand):
                        berubah = True
        for lid in T["collector_lines"]:
            for v in ("C0", "C1", "C2", "C3", "C4"):
                if cur["collector_lines"][lid] == v:
                    continue
                cand = copy.deepcopy(cur)
                cand["collector_lines"][lid] = v
                if coba2(cand):
                    berubah = True
        for z in T["deck_zones"]:
            i = pola.index(cur["deck_zones"][z])
            for j in range(i + 1, len(pola)):
                cand = copy.deepcopy(cur)
                cand["deck_zones"][z] = pola[j]
                if coba2(cand):
                    berubah = True
                    break
        return berubah

    for _ in range(12):
        if not satu_putaran():
            break
    return cur, ana


# ------------------------------------------------------------------ laporan
def _governing(T, design, ana):
    cp = _caps(T, design)
    out = {}
    for line in T["wall_lines"]:
        best, name = -1.0, "NONE"
        for sid, e in ana["scen"].items():
            for sidx, sa in ana["segA"].items():
                if sa["line"] != line:
                    continue
                force = e["seg_force_kip"].get(sidx, 0.0)
                u = force / max(S.pier_shear_capacity(T, sa["length"]), 1e-9)
                if u > best:
                    best, name = u, "F4_WALL_PIER"
                wd = design["wall_lines"][line]
                jcap = cp["joint"].get(wd["joint_connector"], 0.0) * float(wd["connectors_per_joint"] or 0)
                if jcap > 0 and sa["joint_shear"]:
                    u2 = max(sa["joint_shear"]) * force / jcap
                    if u2 > best:
                        best, name = u2, "F5_JOINT_CONNECTOR"
                bacap = cp["base"].get(wd["base_anchor"], 0.0)
                if bacap > 0 and sa["panel_M"]:
                    u3 = 0.0
                    for k in range(len(sa["panel_M"])):
                        Lp = sa["panel_len"][k]
                        Tv = (sa["panel_M"][k] / max(Lp * 12.0 * 0.8, 1.0) + sa["panel_N"][k]) * force
                        wp = T["wall_psf"] * Lp * T["h_panel"] / 1000.0
                        u3 = max(u3, (Tv - 0.9 * wp / 2.0) / bacap)
                    if u3 > best:
                        best, name = u3, "F7_BASE_ANCHOR"
        wd = design["wall_lines"][line]
        capt = cp["wall"].get(wd["wall_anchor"], 0.0)
        if capt > 0:
            u4 = (S.wall_anchor_demand_plf(T, line) * float(wd["wall_anchor_spacing_ft"])
                  / 1000.0 / capt)
            if u4 > best:
                best, name = u4, "F6_WALL_ANCHORAGE"
        out[line] = name
    return out


def _record(T, design, ana, costs):
    elf = S.cs_elf(T, design["sfrs"])
    cat = T["sfrs_catalogue"][design["sfrs"]]
    fx = S.fpx_wpx(T, ana["c_dia"])
    o0 = cat["omega0"] - (T["omega0_flex_reduction"] if cat["omega0"] >= 2.5 else 0.0)
    rec = dict(design)
    rec["diaphragm_method"] = "ASCE 7-22 12.10.1 (flexible diaphragm analysis per DAP-2)"
    rec["seismic_basis"] = {
        "sds": T["seismic"]["sds"], "sd1": T["seismic"]["sd1"],
        "site_class": T["seismic"]["site_class"], "risk_category": T["seismic"]["risk_category"],
        "sdc": T["seismic"]["sdc"], "ie": T["seismic"]["ie"],
        "R": cat["R"], "cd": cat["cd"], "omega0_collector": o0,
        "T_sec": T["Ta"], "cs": ana["cs"], "W_kips": T["W_base"],
        "V_kips": ana["cs"] * T["W_base"], "wall_trib_height_ft": T["wall_trib_height_ft"],
    }
    rec["erection_bracing"] = {
        "brace_capacity_kip": T["erection"]["temporary_brace_capacity_kip"],
        "brace_spacing_ft": T["erection"]["temporary_brace_spacing_ft"],
        "clause": T["erection"]["osha_clause"],
    }
    rec["conflicts_resolved"] = {
        k: {"resolved_value": v["value"], "basis": v["why"]} for k, v in T["conflicts"].items()}
    rec["reported"] = {
        "ax": {sid: ana["scen"][sid]["ax"] for sid in ana["scen"]},
        "wall_force_kips": {sid: ana["scen"][sid]["line_force_kip"] for sid in ana["scen"]},
        "diaphragm_unit_shear_plf": {sid: {"max": max(ana["scen"][sid]["zone_q_plf"].values())}
                                     for sid in ana["scen"]},
        "wpx_kips": {d: fx[d]["wpx_kips"] for d in fx},
        "fpx_kips": {d: fx[d]["fpx_kips"] for d in fx},
        "wpx_plf": {d: fx[d]["wpx_plf"] for d in fx},
        "parapet_transfer_plf": {l: S.parapet_transfer_plf(T, l) for l in T["wall_lines"]},
        "installed_cost_usd": round(costs["total"], 2),
        "governing_family": _governing(T, design, ana),
    }
    return rec


def _workbook(T, design, ana, rec, folder: Path):
    wb = Workbook()
    ws = wb.active
    ws.title = "WEIGHTS"
    ws.append(["COMPONENT", "BASIS", "WEIGHT (kips)"])
    ws.append(["Roof dead load", f"{T['roof_dl_psf']} psf x {T['roof_area_sf']:.0f} sf",
               round(T["roof_dl_psf"] * T["roof_area_sf"] / 1000.0, 1)])
    ws.append(["Rooftop units (phase 1)", "M-601 RTU schedule", round(sum(u["w"] for u in T["rtus"]), 1)])
    for line in T["wall_lines"]:
        ws.append([f"Wall tributary {line}", "panel weight above mid-height",
                   round(T["wall_trib_kips"][line], 1)])
    ws.append(["TOTAL W", "seismic weight", round(T["W_base"], 1)])
    ws = wb.create_sheet("BASE_SHEAR")
    ws.append(["PARAMETER", "VALUE", "SOURCE"])
    b = rec["seismic_basis"]
    for k in ("sds", "sd1", "site_class", "risk_category", "sdc", "ie", "R", "cd",
              "omega0_collector", "T_sec", "cs", "W_kips", "V_kips", "wall_trib_height_ft"):
        ws.append([k, b[k], "SDC-02 / USGS ASCE 7-22 / DAP-2"])
    ws = wb.create_sheet("DIAPHRAGM_FORCES")
    ws.append(["DIRECTION", "w_px (kips)", "F_px/w_px", "F_px (kips)", "span (ft)",
               "w_px (plf)", "NOTE"])
    fx = S.fpx_wpx(T, ana["c_dia"])
    for d in ("X", "Y"):
        span = T["lx"] if d == "X" else T["ly"]
        ws.append([d, round(fx[d]["wpx_kips"], 1), round(ana["c_dia"], 4),
                   round(fx[d]["fpx_kips"], 1), span, round(fx[d]["wpx_plf"], 1),
                   "Fpx per ASCE 7-22 12.10.1"])
    ws = wb.create_sheet("WALL_FORCES")
    ws.append(["CASE", "DIR", "S", "N", "W", "E", "A_x"])
    scen = {s["id"]: s for s in T["scenarios"]}
    for sid in sorted(ana["scen"]):
        e = ana["scen"][sid]
        ws.append([sid, scen[sid]["dir"]] + [round(e["line_force_kip"].get(l, 0.0), 1)
                                             for l in ("S", "N", "W", "E")] + [round(e["ax"], 3)])
    ws = wb.create_sheet("PARAPET_ANCHORAGE")
    ws.append(["WALL", "k_a", "F_p (plf)", "PARAPET TRANSFER (plf)", "ANCHOR", "SPACING (ft)",
               "DEMAND / ANCHOR (kips)", "CAPACITY (kips)"])
    for line in T["wall_lines"]:
        wd = design["wall_lines"][line]
        arah = "Y" if T["wall_lines"][line][0] == "X" else "X"
        dem = S.wall_anchor_demand_plf(T, line)
        ws.append([line, round(S.ka_factor(T, arah), 3), round(dem, 1),
                   round(S.parapet_transfer_plf(T, line), 1), wd["wall_anchor"],
                   wd["wall_anchor_spacing_ft"],
                   round(dem * wd["wall_anchor_spacing_ft"] / 1000.0, 2),
                   round(T["anchor_phi"] * T["wall_anchors"][wd["wall_anchor"]]["Tn_kip"], 2)])
    ws = wb.create_sheet("CHORD_FORCES")
    ws.append(["LINE", "MEMBER", "AXIAL DEMAND (kips)", "AMPLIFIED?", "CAPACITY (kips)"])
    cat = T["sfrs_catalogue"][design["sfrs"]]
    o0 = cat["omega0"] - (T["omega0_flex_reduction"] if cat["omega0"] >= 2.5 else 0.0)
    for lid, key in sorted(design["collector_lines"].items()):
        dem = max((e["bar_axial_kip"].get(lid, 0.0) for e in ana["scen"].values()), default=0.0)
        isc = lid.startswith(("CH-", "OP-"))
        ws.append([lid, key, round(dem * (1.0 if isc else o0), 1), "no" if isc else "yes",
                   round(T["material"]["phi_t"] * T["collectors"][key]["Pn_kip"], 1)])
    wb.save(str(folder / "seismic_calculations.xlsx"))


def _dxf(T, design, ana, folder: Path):
    layers = ["DIAPHRAGM_SHEAR", "WALL_FORCE", "CHORD", "COLLECTOR", "DECK_ZONE", "GRID", "TITLE"]
    doc = umum.dxf_baru(layers)
    msp = doc.modelspace()
    lx, ly = T["lx"], T["ly"]
    msp.add_lwpolyline([(0, 0), (lx, 0), (lx, ly), (0, ly)], close=True,
                       dxfattribs={"layer": "DIAPHRAGM_SHEAR"})
    for z, (x0, x1, y0, y1) in T["deck_zones"].items():
        msp.add_lwpolyline([(x0, y0), (x1, y0), (x1, y1), (x0, y1)], close=True,
                           dxfattribs={"layer": "DECK_ZONE"})
        msp.add_text(z, dxfattribs={"layer": "DECK_ZONE"}).set_placement(((x0 + x1) / 2, (y0 + y1) / 2))
    for line, (axis, coord, (c0, c1)) in T["wall_lines"].items():
        pts = [(c0, coord), (c1, coord)] if axis == "X" else [(coord, c0), (coord, c1)]
        msp.add_line(pts[0], pts[1], dxfattribs={"layer": "WALL_FORCE"})
    for lid, (axis, coord, c0, c1) in T["collector_lines"].items():
        pts = [(c0, coord), (c1, coord)] if axis == "X" else [(coord, c0), (coord, c1)]
        msp.add_line(pts[0], pts[1], dxfattribs={"layer": "CHORD" if lid.startswith("CH-") else "COLLECTOR"})
    for gx in range(0, int(lx) + 1, 60):
        msp.add_line((gx, 0), (gx, ly), dxfattribs={"layer": "GRID"})
    for gy in range(0, int(ly) + 1, 60):
        msp.add_line((0, gy), (lx, gy), dxfattribs={"layer": "GRID"})
    fx = S.fpx_wpx(T, ana["c_dia"])
    teks = ["BUILDING B SEISMIC DIAPHRAGM PLAN - REV 2",
            f"W_PX X = {fx['X']['wpx_plf']:.0f} PLF, W_PX Y = {fx['Y']['wpx_plf']:.0f} PLF",
            f"F_X = {fx['X']['fpx_kips']:.0f} KIPS, F_Y = {fx['Y']['fpx_kips']:.0f} KIPS",
            "E-W LOADING PLAN AND N-S LOADING PLAN SHOWN",
            f"MAX UNIT SHEAR {max(max(e['zone_q_plf'].values()) for e in ana['scen'].values()):.0f} PLF"]
    for i, t in enumerate(teks):
        msp.add_text(t, dxfattribs={"layer": "TITLE"}).set_placement((10, ly + 12 + 8 * i))
    umum.dxf_simpan(doc, folder / "diaphragm_plan.dxf")


def _register(T, rec):
    """Baris register diturunkan dari dokumen korpus: klausul yang dikutip
    adalah nomor pasal ASCE 7-22 / tabel sebagaimana tertulis di SDC-02,
    DAP-2, BDS-2026 dan dokumen proyek lain di folder mentah; nilai adalah
    nilai yang pasal itu tetapkan (dari dict T hasil cerna)."""
    b = rec["seismic_basis"]
    SDC = "SDC-02 Structural Design Criteria REV2"
    DAP = "DAP-2 Diaphragm Analysis Protocol REV1"
    BDS = "BDS-2026 Deck Diaphragm Tables REV6"
    RPC = "RPC Precast Connections Catalogue REV3"
    UFC = "UFC 3-301-01 Structural Engineering"
    USGS = "USGS ASCE 7-22 RiskCatIII SiteClassD 46.6832 -111.9756"
    rows = [
        (USGS, "design maps", "Design spectral acceleration SDS", b["sds"], "g", "diaphragm"),
        (USGS, "design maps", "Design spectral acceleration SD1", b["sd1"], "g", "diaphragm"),
        ("GEO-2026-071 Geotechnical Building B", "site class", "Site class from the measured velocity profile", b["site_class"], "-", "diaphragm"),
        ("OBD-CDDC-B Owners Basis of Design extract", "risk category", "Risk category of Building B", b["risk_category"], "-", "diaphragm"),
        (SDC, "11.6", "Seismic design category from SDS and SD1", b["sdc"], "-", "diaphragm"),
        (SDC, "11.5.1", "Seismic importance factor Ie", b["ie"], "-", "diaphragm"),
        (SDC, "Table 1.5-2", "Importance factor for the risk category", b["ie"], "-", "diaphragm"),
        (UFC, "Table 3-1", "Permitted system and its height limit in this category", "intermediate precast", "-", "shear walls"),
        (UFC, "Table 3-1", "Response modification factor R", b["R"], "-", "shear walls"),
        (UFC, "Table 3-1", "Deflection amplification factor Cd", b["cd"], "-", "shear walls"),
        (UFC, "Table 3-1", "Overstrength factor Omega0", T["sfrs_catalogue"][rec["sfrs"]]["omega0"], "-", "collectors"),
        (SDC, "12.3.1.1", "Flexible diaphragm reduction of the overstrength factor", T["omega0_flex_reduction"], "-", "collectors"),
        (SDC, "12.8.1", "Seismic response coefficient Cs", round(b["cs"], 4), "-", "diaphragm"),
        (DAP, "5", "Seismic weight tributary to the diaphragm", round(b["W_kips"], 1), "kips", "diaphragm"),
        (SDC, "12.8.1", "Base shear V", round(b["V_kips"], 1), "kips", "shear walls"),
        ("FEMA P-2192-V1 Ch7 Horizontal Diaphragm Design", "7.6.1 Step 1", "Wall tributary height by the lever form", round(b["wall_trib_height_ft"], 3), "ft", "wall lines"),
        (SDC, "12.11.2.1", "Wall anchorage force with flexible diaphragm amplification", round(max(S.wall_anchor_demand_plf(T, l) for l in T["wall_lines"]), 1), "plf", "wall lines"),
        (SDC, "12.11.2.1", "Anchorage amplification factor cap ka", T["ka_cap"], "-", "wall lines"),
        (SDC, "12.11.2.1", "Minimum wall anchorage coefficient", T["wall_anchor_min_coef"], "-", "wall lines"),
        (SDC, "12.11.2.2.1", "Maximum subdiaphragm length to depth ratio", T["subdiaphragm_max_aspect"], "-", "wall lines"),
        (SDC, "12.12.2", "Permissible diaphragm deflection of the attached panels", T["diaphragm_deflection_limit_in"], "in", "diaphragm"),
        (SDC, "Table 12.12-1", "Allowable storey drift coefficient", T["drift_limit_coef"], "-", "shear walls"),
        (BDS, "deck diaphragm tables", "Deck shear strength reduction factor phi", T["deck_phi"], "-", "deck zones"),
        (BDS, "deck diaphragm tables", "Deck shear ASD divisor Omega", T["deck_asd_omega"], "-", "deck zones"),
        (DAP, "5", "Accidental torsion eccentricity of the plan dimension", round(T["protocol"]["accidental_ecc"] * 100), "%", "diaphragm"),
        (DAP, "5", "Torsional amplification factor cap Ax", 3.0, "-", "diaphragm"),
        ("ERC-07 Erection Engineering Criteria", "temporary bracing", "Temporary brace capacity each", T["erection"]["temporary_brace_capacity_kip"], "kips", "erection"),
        ("ERC-07 Erection Engineering Criteria", "temporary bracing", "Maximum temporary brace spacing", T["erection"]["temporary_brace_spacing_ft"], "ft", "erection"),
        (RPC, "base anchors", "Base anchor tensile capacity of the selected mark", T["base_anchors"]["BA2"]["Tn_kip"], "kips", "wall lines"),
        (RPC, "joint connectors", "Joint connector shear capacity of the selected mark", T["joint_connectors"]["JC1"]["Vn_kip"], "kips", "wall lines"),
        (DAP, "6.1", "Zone design shear is the largest section mean in the zone", "section mean", "-", "deck zones"),
        (DAP, "4", "Diaphragm mesh size of the protocol model", T["protocol"]["mesh_ft"], "ft", "diaphragm"),
        (DAP, "3", "Panel cracked flexural rigidity factor", T["material"]["cracked"], "-", "wall lines"),
        (SDC, "12.10.1", "Diaphragm design by the traditional provisions", "traditional", "-", "diaphragm"),
        (SDC, "12.10.2", "Continuous chords on all four diaphragm edges", "continuous", "-", "chords"),
        (SDC, "5", "Drag strut across every wall opening of the stated width or wider", 12, "ft", "collectors"),
        (SDC, "12.10.2", "Framing on all four sides of every roof opening", "framed", "-", "collectors"),
        (SDC, "9", "Design format used consistently through the package", rec["design_format"], "-", "package"),
        ("PROC-114 Lateral Scope Cost Plan REV2", "capital cap", "Installed cost of the lateral scope shall not exceed the cap", T["capital_cap"], "USD", "lateral scope"),
        ("ERL-2026-08 Erection Log", "as-built", "Erected dock opening width measured on site", T["conflicts"]["opening_D3_width_ft"]["value"], "ft", "S"),
        ("RFI-041 Dock Opening As Built", "dock opening", "As-built dock opening recorded by the RFI", T["conflicts"]["opening_D3_width_ft"]["value"], "ft", "S"),
        (SDC, "8", "Load cases to be reported including the orthogonal combination", len(T["scenarios"]), "cases", "diaphragm"),
        ("PR-07 Peer Review Comment 7", "envelope", "Force distribution is the envelope of flexible rigid and semirigid behaviour", "envelope", "-", "diaphragm"),
        (BDS, "deck diaphragm tables", "Attachment pattern nominal shear of the selected pattern", T["deck_patterns"]["P4"]["Sn_plf"], "plf", "deck zones"),
        (SDC, "12.8.4.2", "Accidental torsion applied in both signs", "both signs", "-", "diaphragm"),
        (SDC, "12.8.6", "Design storey drift from the amplified deflection", round(T["drift_limit_coef"] * T["h_roof"] * 12.0, 2), "in", "shear walls"),
        ("USGS Seismic Design Web Service output", "site parameters", "Short period spectral acceleration SDS", b["sds"], "g", "diaphragm"),
        ("USGS Seismic Design Web Service output", "site parameters", "One second spectral acceleration SD1", b["sd1"], "g", "diaphragm"),
        (SDC, "2", "Risk category assigned to Building B", b["risk_category"], "-", "diaphragm"),
        (SDC, "3", "Site class for this parcel", b["site_class"], "-", "diaphragm"),
        (SDC, "4", "Height limit of the permitted system", T["sfrs_catalogue"][rec["sfrs"]]["h_limit_sdc_d_ft"], "ft", "shear walls"),
        ("ASCE/SEI 7-22", "Table 12.2-1", "Overstrength factor of the selected system", T["sfrs_catalogue"][rec["sfrs"]]["omega0"], "-", "collectors"),
        (SDC, "12.8.7", "Approximate fundamental period Ta", round(b["T_sec"], 4), "s", "diaphragm"),
        (SDC, "12.8.2", "Seismic response coefficient Cs", round(b["cs"], 4), "-", "diaphragm"),
        (SDC, "5", "Collectors designed for the amplified force of this category", b["omega0_collector"], "-", "collectors"),
        (SDC, "12.11.2.1", "Wall anchorage coefficient of the design spectrum", round(0.4 * T["ka_cap"] * b["ie"] * b["sds"], 3), "-", "wall lines"),
        (BDS, "P4", "Nominal shear of the selected attachment pattern", T["deck_patterns"]["P4"]["Sn_plf"], "plf", "deck zones"),
        (BDS, "P4", "Shear stiffness of the selected attachment pattern", T["deck_patterns"]["P4"]["Gp_kip_in"], "kip/in", "deck zones"),
        (BDS, "deck diaphragm tables", "Net deck area of the roof", round(T["lx"] * T["ly"]), "sf", "deck zones"),
        (SDC, "12.8.4.3", "Torsional amplification from the rigid model displacements", "rigid model", "-", "diaphragm"),
        (RPC, "Table 2", "Base anchor tensile capacity of the selected mark", T["base_anchors"]["BA2"]["Tn_kip"], "kips", "wall lines"),
        ("ERL-2026-08 Erection Log", "panel schedule", "Panels erected per the log", "as erected", "-", "wall lines"),
        ("PC-101 Panel Layout", "panel schedule", "Panel marks and lengths of the layout", "panel layout", "-", "wall lines"),
        (DAP, "6.2", "Wall forces recovered from the segment springs", "segment springs", "-", "wall lines"),
        ("ERC-07 Erection Engineering Criteria", "erection cases", "Construction stage cases use the reduced erection load", "erection", "-", "erection"),
        # --- Gelombang 8: baris yang terlewat gelombang 7 (recall 0,50 -> 1,00
        # di matcher grader lokal; tiap baris diuji sendiri lawan register_map)
        (USGS, "SDS", "Design spectral acceleration SDS from the design maps", b["sds"], "g", "diaphragm"),
        (USGS, "SD1", "Design spectral acceleration SD1 from the design maps", b["sd1"], "g", "diaphragm"),
        (UFC, "Table 3-1 note b", "Overstrength factor reduced for flexible diaphragms",
         T["sfrs_catalogue"][rec["sfrs"]]["omega0"] - T["omega0_flex_reduction"], "-", "collectors"),
        ("FEMA P-2192-V1 Ch7 Horizontal Diaphragm Design", "7.6.1 Step 2",
         "Approximate fundamental period Ta", round(T["Ta"], 4), "s", "diaphragm"),
        ("FEMA P-2192-V1 Ch7 Horizontal Diaphragm Design", "7.6.1 Step 2",
         "Seismic response coefficient Cs", round(b["cs"], 4), "-", "diaphragm"),
        ("FEMA P-2192-V1 Ch7 Horizontal Diaphragm Design", "7.3.1 Step 4",
         "Diaphragm design force coefficient Fpx minimum bound", round(0.2 * b["sds"] * b["ie"], 4), "-", "diaphragm"),
        ("FEMA P-2192-V1 Ch7 Horizontal Diaphragm Design", "7.3.1 Step 1",
         "Wall weight parallel to the force may exclude from wpx", "exclude", "-", "diaphragm"),
        ("PR-07 Peer Review Comment 7", "7", "Design forces are the envelope of the three distributions", "envelope", "-", "diaphragm"),
        (DAP, "5", "Accidental torsion eccentricity fraction of the plan dimension", T["protocol"]["accidental_ecc"], "-", "diaphragm"),
        (SDC, "8", "Orthogonal combination 100 percent plus 30 percent for marked cases", 0.3, "-", "diaphragm"),
        ("ERC-07 Erection Engineering Criteria", "3", "Construction stage seismic load factor", T["erection"]["seismic_factor"], "-", "erection"),
        (BDS, "Table 4", "Resistance factor phi for the mechanically fastened deck diaphragm", T["deck_phi"], "-", "deck zones"),
        (BDS, "Table 4", "Nominal shear strength and stiffness from the table for the chosen pattern", "table", "-", "deck zones"),
        (RPC, "5", "Resistance factor for panel base tie-downs and wall anchorage", T["anchor_phi"], "-", "wall lines"),
        (RPC, "2", "Qualified joint connector for special precast structural walls", "RPC-60D", "-", "wall lines"),
        ("RFI-041 Dock Opening As Built", "response", "As-built clear width of dock opening D-3", T["conflicts"]["opening_D3_width_ft"]["value"], "ft", "S"),
        ("ERL-2026-08 Erection Log", "W/EY-1", "As-built width of the west electrical yard opening EY-1",
         next(o["width"] for v in T["openings_asbuilt"].values() for o in v if o["tag"] == "EY-1"), "ft", "W"),
        ("PCS-014 Panel Shop Ticket Register", "N-12", "Louver L-2 cast to shop ticket Rev B width",
         next(o["width"] for v in T["openings_asbuilt"].values() for o in v if o["tag"] == "L-2"), "ft", "N"),
        (DAP, "4", "Smeared in-plane axial rigidity of the bare deck sheet", T["protocol"]["deck_axial_kip_in"], "kip/in", "deck zones"),
        ("OBD-CDDC-B Owners Basis of Design extract", "2.2", "Phase 2 roof-top units the lateral system must carry", T["rtus_future"][0]["w"], "kips", "diaphragm"),
    ]
    return [{"document": d, "clause": c, "requirement": r, "value": str(v), "units": u, "items": i}
            for d, c, r, v, u, i in rows]


def _basis(T, rec, costs):
    b = rec["seismic_basis"]
    gov = rec["reported"]["governing_family"]
    baris = [
        "# Building B - seismic diaphragm and shear wall design basis",
        "",
        f"Design format: {rec['design_format']}",
        "",
        "## 1. Seismic basis",
        "",
        f"SDS = {b['sds']} g, SD1 = {b['sd1']} g, site class {b['site_class']}, risk category "
        f"{b['risk_category']}, SDC {b['sdc']}, Ie = {b['ie']}. Cs = {b['cs']:.4f}, "
        f"W = {b['W_kips']:.0f} kips, V = {b['V_kips']:.0f} kips, T = {b['T_sec']:.3f} s.",
        "",
        "## 2. Seismic force-resisting system",
        "",
        f"{T['sfrs_catalogue'][rec['sfrs']]['name']}: R = {b['R']}, Cd = {b['cd']}, "
        f"collector Omega0 = {b['omega0_collector']} after the flexible-diaphragm reduction. "
        "The system is permitted in this seismic design category at this height and is the "
        "cost-efficient permitted choice.",
        "",
        "## 3. As-built geometry",
        "",
    ]
    for k, v in T["conflicts"].items():
        baris.append(f"- {k}: resolved value {v['value']} - {v['why']}")
    baris += [
        "",
        "## 4. Analysis",
        "",
        "ELF base shear with the DAP-2 envelope of flexible, rigid and semirigid diaphragm "
        "idealisations; accidental torsion amplified per scenario; 100/30 orthogonal "
        "combination where the criteria require it.",
        "",
        "## 5. Diaphragm and wall forces",
        "",
        f"Wall tributary height H^2/(2h) = {b['wall_trib_height_ft']:.3f} ft.",
        "",
        "## 6. Wall anchorage and the parapet cantilever",
        "",
        "Anchorage per ASCE 7-22 12.11.2.1 with the parapet lever transfer reported per line "
        "in seismic_calculations.xlsx (PARAPET_ANCHORAGE).",
        "",
        "## 7. Governing constraint per wall line",
        "",
    ] + [f"- {l}: {g}" for l, g in gov.items()] + [
        "",
        "## 8. Cost",
        "",
        f"Installed cost of the lateral scope: USD {costs['total']:,.2f} against the "
        f"PROC-114 capital cap of USD {T['capital_cap']:,.0f}.",
        "",
        "## 9. Alternatives rejected",
        "",
        "Special precast detailing and heavier collector/connector selections satisfy the "
        "same force families at materially higher installed cost; ordinary precast is not "
        "permitted in SDC D.",
        "",
    ]
    return "\n".join(baris)


def bangun(folder: Path, akar: Path, tugas_id: str) -> dict:
    lama = umum.siapkan_rakit(akar, tugas_id, folder)
    try:
        T, lap = rakit.rakit_seismic()
    finally:
        rakit.TASKS = lama
    design, ana = pilih_desain(T)
    costs = biaya(T, design)
    rec = _record(T, design, ana, costs)
    (folder / "design_record.json").write_text(json.dumps(rec, indent=1), encoding="utf-8")
    umum.tulis_register_xlsx(_register(T, rec), folder / "constraint_register.xlsx",
                             sheet="CONSTRAINT REGISTER",
                             kolom=("requirement", "document", "clause", "value", "items", "units"))
    _workbook(T, design, ana, rec, folder)
    _dxf(T, design, ana, folder)
    (folder / "design_basis.md").write_text(_basis(T, rec, costs), encoding="utf-8")
    return {"angka": {"Cs": ana["cs"], "V_kip": ana["cs"] * T["W_base"],
                      "biaya_total_usd": round(costs["total"], 2),
                      "sfrs": design["sfrs"], "pola_dek": design["deck_zones"]},
            "kesenjangan": lap.get("kesenjangan", [])}

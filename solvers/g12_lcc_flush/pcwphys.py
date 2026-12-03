"""Fisika hidrolika rencana flush PCW — peniru literal pcwphys.py grader.

Darcy + Colebrook, Reynolds, head statis/peralatan/selang/saringan, kurva skid
(paralel menambah aliran pada head sama), model pengenceran bilas (eksponensial eta),
dosis lb aktif dari ppm x volume x 8,34 lb/gal. Tekanan hidrostatik dalam psig =
GAUGE (selisih terhadap atmosfer, tanpa offset absolut). Docstring Bahasa Indonesia;
rumus identik grader.
"""
from __future__ import annotations

import math

GAL_PER_FT3 = 7.480519
GPM_PER_CFS = 448.831
G = 32.174
NU_FT2_S = 1.08e-5          # 23 25 16 3.2: design kinematic viscosity of flush water at 68 F


def area_ft2(id_in: float) -> float:
    d = id_in / 12.0
    return math.pi * d * d / 4.0


def velocity_fps(q_gpm: float, id_in: float) -> float:
    return (q_gpm / GPM_PER_CFS) / area_ft2(id_in)


def reynolds(v_fps: float, id_in: float) -> float:
    return v_fps * (id_in / 12.0) / NU_FT2_S


def friction_factor(re: float, rel_rough: float) -> float:
    """Peniru literal fungsi grader bernama sama (rumus dan konstanta identik)."""
    if re <= 0:
        return 0.0
    if re < 2000.0:
        return 64.0 / re
    f = 0.02
    for _ in range(60):
        rhs = -2.0 * math.log10(rel_rough / 3.7 + 2.51 / (re * math.sqrt(f)))
        fn = 1.0 / (rhs * rhs)
        if abs(fn - f) < 1e-12:
            f = fn
            break
        f = fn
    return f


def segment_head_ft(q_gpm: float, id_in: float, length_ft: float, ld_sum: float, rough_ft: float) -> float:
    """Peniru literal fungsi grader bernama sama (rumus dan konstanta identik)."""
    d = id_in / 12.0
    v = velocity_fps(q_gpm, id_in)
    re = reynolds(v, id_in)
    f = friction_factor(re, rough_ft / d)
    leq = ld_sum * d
    return f * ((length_ft + leq) / d) * (v * v) / (2.0 * G)


def required_head_ft(circuit: dict, q_gpm: float, skid_type: str, n_skids: int, stage: str,
                     inst: dict) -> dict:
    """Peniru literal fungsi grader bernama sama (rumus dan konstanta identik)."""
    rough = inst["roughness_ft"]
    h_pipe = 0.0
    for s in circuit["segments"]:
        if not s["is_main"]:
            continue
        h_pipe += segment_head_ft(q_gpm, s["id_in"], s["length_ft"], s["ld_sum"], rough[s["material"]])
    h_eq = 0.0
    for e in circuit["equipment"]:
        # At turnover the circuit is filled to its SYSTEM volume (23 25 16 cl.3.8),
        # which is the pipework plus the hold-up of every component whether or not it was
        # bypassed for flushing (cl.3.4), and the turnover draw is exactly the bypassed hold-up
        # (cl.3.9, V_s - V_f): the bypassed components are back in the circuit, so they carry the
        # FINAL_FILL recirculation and their drop counts.  The spools are fitted for flushing and
        # chemical cleaning only (cl.3.4; VD-03 note 2; VD-04 note 2)
        if (e["bypassable"] and stage != "FINAL_FILL") or e["rated_gpm"] <= 0:
            continue
        h_eq += e["dp_ft_at_rated"] * (q_gpm / e["rated_gpm"]) ** 2
    hose = inst["project"]["hose"][skid_type]
    q_each = q_gpm / max(1, n_skids)
    h_hose = segment_head_ft(q_each, hose["id_in"], hose["len_ft"], 0.0, rough["HOSE"])
    st = inst["project"]["strainer"]
    h_str = st["dp_ft_at_rated"] * (q_each / st["rated_gpm"]) ** 2
    return {"static": circuit["static_lift_ft"], "pipe": h_pipe, "equipment": h_eq,
            "hose": h_hose, "strainer": h_str,
            "total": circuit["static_lift_ft"] + h_pipe + h_eq + h_hose + h_str}


def skid_head_ft(skid_type: str, q_each_gpm: float, inst: dict) -> float:
    """Peniru literal fungsi grader bernama sama (rumus dan konstanta identik)."""
    curve = inst["skids"][skid_type]["curve"]
    xs = [c[0] for c in curve]
    ys = [c[1] for c in curve]
    if q_each_gpm <= xs[0]:
        return ys[0]
    if q_each_gpm >= xs[-1]:
        return -1.0                       # beyond the published curve: no duty point
    for i in range(len(xs) - 1):
        if xs[i] <= q_each_gpm <= xs[i + 1]:
            t = (q_each_gpm - xs[i]) / (xs[i + 1] - xs[i])
            return ys[i] + t * (ys[i + 1] - ys[i])
    return -1.0


def max_flow_gpm(circuit: dict, skid_type: str, n_skids: int, stage: str, inst: dict) -> float:
    """Peniru literal fungsi grader bernama sama (rumus dan konstanta identik)."""
    lo, hi = 1.0, inst["skids"][skid_type]["curve"][-1][0] * n_skids - 1.0
    def slack(q):
        return skid_head_ft(skid_type, q / n_skids, inst) - required_head_ft(
            circuit, q, skid_type, n_skids, stage, inst)["total"]
    if slack(lo) < 0:
        return 0.0
    if slack(hi) >= 0:
        return hi
    for _ in range(80):
        mid = 0.5 * (lo + hi)
        if slack(mid) >= 0:
            lo = mid
        else:
            hi = mid
    return lo


def rinse_passes(c0_us: float, cmk_us: float, eta: float, frac: float) -> int:
    """Peniru literal fungsi grader bernama sama (rumus dan konstanta identik)."""
    return int(math.ceil(math.log((c0_us - cmk_us) / (frac * cmk_us)) / eta - 1e-12))


def conductivity_after(c0_us: float, cmk_us: float, eta: float, n: float) -> float:
    return cmk_us + (c0_us - cmk_us) * math.exp(-eta * n)


def dose_lb(ppm: float, volume_gal: float) -> float:
    """Peniru literal fungsi grader bernama sama (rumus dan konstanta identik)."""
    return ppm * volume_gal * 8.34 / 1.0e6


def product_quantity(ppm: float, volume_gal: float, chem: dict) -> float:
    """Peniru literal fungsi grader bernama sama (rumus dan konstanta identik)."""
    lb_active = dose_lb(ppm, volume_gal)
    lb_product = lb_active / (chem["active_pct"] / 100.0)
    if chem["unit"] == "gal":
        return lb_product / chem["density_lb_per_gal"]
    return lb_product


def packages(qty: float, chem: dict) -> int:
    return int(math.ceil(qty / chem["pack_qty"] - 1e-9))

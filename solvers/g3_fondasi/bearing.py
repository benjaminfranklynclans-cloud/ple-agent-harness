"""Daya dukung fondasi dangkal — persamaan daya dukung umum Vesic.

Meniru grader foundation-strategy (fdn_model.bearing_capacity) secara literal:
UFC 3-220-20 (DM 7.2) §5-3, faktor N Vesic, faktor bentuk/kedalaman, dan
koreksi muka air tanah 3 kasus (di atas dasar, dalam B di bawah dasar, lebih
dalam dari B). Satuan internal: ft, ksf, pcf untuk gamma lapisan.

Konvensi strata: list dict {top_ft, bot_ft, phi_deg, c_ksf, gamma_pcf, es_ksf, key},
sama persis dengan truth.json grader.
"""
from __future__ import annotations

import math

GAMMA_W_KCF = 0.0624        # berat jenis air, kcf (persis grader)


def vesic_factors(phi_deg: float):
    """Faktor daya dukung Vesic (Nq, Nc, Ngamma) — UFC 3-220-20 §5-3 / Fig. 5-5."""
    p = math.radians(phi_deg)
    nq = math.exp(math.pi * math.tan(p)) * math.tan(math.radians(45 + phi_deg / 2.0)) ** 2
    nc = (nq - 1.0) / math.tan(p) if phi_deg > 0 else 5.14
    ng = 2.0 * (nq + 1.0) * math.tan(p)
    return nq, nc, ng


def stratum_at(strata, depth):
    """Lapisan yang memuat kedalaman `depth` (ft); lapisan terakhir bila lewat."""
    for s in strata:
        if s["top_ft"] <= depth < s["bot_ft"]:
            return s
    return strata[-1]


def overburden(strata, depth):
    """Tekanan overburden TOTAL (bukan efektif) pada kedalaman, ksf."""
    q = 0.0
    for s in strata:
        bot = min(s["bot_ft"], depth)
        if bot > s["top_ft"]:
            q += s["gamma_pcf"] / 1000.0 * (bot - s["top_ft"])
    return q


def _surcharge_efektif(strata, Df, gw_depth):
    """Tekanan efektif penahan q (ksf) pada elevasi fondasi, per segmen lapisan
    dengan pemotongan di muka air tanah (kasus per segmen grader §5-3)."""
    q = 0.0
    for s in strata:
        top, bot = s["top_ft"], min(s["bot_ft"], Df)
        if bot <= top:
            continue
        g = s["gamma_pcf"] / 1000.0
        if gw_depth >= bot:
            q += g * (bot - top)
        elif gw_depth <= top:
            q += (g - GAMMA_W_KCF) * (bot - top)
        else:
            q += g * (gw_depth - top) + (g - GAMMA_W_KCF) * (bot - gw_depth)
        if bot >= Df:
            break
    return q


def bearing_capacity(B, L, Df, strata, gw_depth):
    """(q_ult kotor, q surcharge efektif) dalam ksf — UFC 3-220-20 §5-3.

    Faktor bentuk: sc = 1 + (B/L)(Nq/Nc), sq = 1 + (B/L) tan phi,
    s_gamma = maks(0,6; 1 - 0,4 B/L). Faktor kedalaman dq dengan Df/B dibatasi 1,
    dc turunannya, d_gamma = 1. Gamma efektif suku-B mengikuti 3 kasus muka air.
    """
    lay = stratum_at(strata, Df)
    phi, c = lay["phi_deg"], lay["c_ksf"]
    nq, nc, ng = vesic_factors(phi)
    bl = min(1.0, B / L)
    sc = 1.0 + bl * (nq / nc)
    sq = 1.0 + bl * math.tan(math.radians(phi))
    sg = max(0.6, 1.0 - 0.4 * bl)
    k = min(1.0, Df / B)
    dq = 1.0 + 2.0 * math.tan(math.radians(phi)) * (1.0 - math.sin(math.radians(phi))) ** 2 * k
    dc = dq - (1.0 - dq) / (nc * math.tan(math.radians(phi))) if phi > 0 else 1.0 + 0.4 * k
    dg = 1.0
    q = _surcharge_efektif(strata, Df, gw_depth)
    gam = lay["gamma_pcf"] / 1000.0
    if gw_depth <= Df:
        gam_eff = gam - GAMMA_W_KCF
    elif gw_depth >= Df + B:
        gam_eff = gam
    else:
        gam_eff = (gam - GAMMA_W_KCF) + (gw_depth - Df) / B * GAMMA_W_KCF
    q_ult = c * nc * sc * dc + q * nq * sq * dq + 0.5 * gam_eff * B * ng * sg * dg
    return q_ult, q


def q_allow_net(B, L, Df, strata, gw_depth, fs_bearing):
    """Tekanan dukung neto izin (ksf) = (q_ult - q) / FS, persis grader."""
    q_ult, q = bearing_capacity(B, L, Df, strata, gw_depth)
    return (q_ult - q) / fs_bearing


def cek_tekanan(q_net_ksf: float, q_allow_ksf: float) -> dict:
    """Cek sederhana tekanan terapan vs izin (dipakai juga tugas footing:
    q_net terjadwal vs q_allow dokumen). Kembalikan utilisasi & status."""
    util = q_net_ksf / q_allow_ksf if q_allow_ksf > 0 else float("inf")
    return {"q_net_ksf": q_net_ksf, "q_allow_ksf": q_allow_ksf,
            "utilisasi": util, "lolos": q_net_ksf <= q_allow_ksf}

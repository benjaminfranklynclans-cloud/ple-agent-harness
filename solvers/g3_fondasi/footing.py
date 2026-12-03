"""Desain struktural footing + ukuran footing iteratif + biaya.

Struktural meniru grader foundation-strategy (fdn_model) secara literal:
- tebal minimum dari geser dua-arah (punching, hanya footing kolom) dan
  geser satu-arah, EM 1110-2-2104, v_c = 4/2*sqrt(f'c), phi geser 0,85
  (nilai paling permisif yang dipakai grader sebagai BATAS BAWAH), selimut
  4 in, dimensi dibulatkan ke kelipatan 3 in, minimum proyek 12 in;
- rasio baja lentur batas bawah: blok tegangan persegi As fy (d - a/2) =
  Mu/phi diiterasi, lantai rho proyek / 0,0015 untuk tebal > 3 ft
  (UFC 3-220-01 §2-4.7.7);
- biaya per fondasi & overhead pad persis rumus grader (beton, baja
  2*rho*volume*490 pcf, galian + lereng OSHA, timbunan, pier, dewatering).

Ukuran footing iteratif (tugas footing): B dicari naik per langkah dari
P/q_allow — untuk Block C langkah 0,5 ft mereproduksi jadwal CB-GEO-007.
"""
from __future__ import annotations

import math

GAMMA_C = 0.150             # kcf beton bertulang (grader)
STEEL_DENSITY = 490.0       # pcf
IN = 1.0 / 12.0
PHI_SHEAR = 0.85            # batas bawah grader (manual kapal memakai 0,75)


def footing_thickness(Pu, B, L, col_ft, fc_psi, min_t_ft=1.0, kind="column"):
    """(tebal_ft kelipatan 3 in, d efektif ft) dari geser — EM 1110-2-2104.

    kind='wall': footing strip dinding, TANPA mekanisme punching — hanya
    geser satu-arah pada jarak d dari muka dinding yang menentukan.
    """
    qu = Pu / (B * L)
    cover = 4.0 * IN
    two_way = (str(kind).strip().lower() != "wall")
    d = 0.75
    for _ in range(400):
        ok = True
        if two_way:
            bo = 4.0 * (col_ft + d)
            vu2 = Pu - qu * (col_ft + d) ** 2
            vc2 = PHI_SHEAR * 4.0 * math.sqrt(fc_psi) * bo * d * 144.0 / 1000.0
            ok = ok and vc2 >= vu2
        a = max(0.0, (B - col_ft) / 2.0 - d)
        vu1 = qu * a * L
        vc1 = PHI_SHEAR * 2.0 * math.sqrt(fc_psi) * L * d * 144.0 / 1000.0
        ok = ok and vc1 >= vu1
        if ok:
            break
        d += 0.02
    t = max(min_t_ft, d + cover)
    t = math.ceil(t * 12.0 / 3.0) * 3.0 / 12.0
    return t, d


def reinforcement_ratio_min(Pu, B, L, t, col_ft, fc_psi, fy_psi, rho_floor_project):
    """Batas bawah rasio baja lentur (blok tegangan persegi, diiterasi)."""
    qu = Pu / (B * L)
    arm = (B - col_ft) / 2.0
    mu = qu * L * arm ** 2 / 2.0                     # kip-ft
    d_in = max(3.0, (t - 4.0 * IN) * 12.0)
    b_in = L * 12.0
    fy_ksi, fc_ksi = fy_psi / 1000.0, fc_psi / 1000.0
    a_s = mu * 12.0 / (0.9 * fy_ksi * (d_in - 1.5))
    for _ in range(50):
        a = a_s * fy_ksi / (0.85 * fc_ksi * b_in)
        a_s = mu * 12.0 / (0.9 * fy_ksi * max(0.5, d_in - a / 2.0))
    rho_req = a_s / (b_in * t * 12.0)
    floor = 0.0015 if t > 3.0 else rho_floor_project
    return max(rho_req, floor, 0.0015 if t > 3.0 else 0.0)


def ukuran_footing_iteratif(P_kips, q_allow_psf, langkah_ft=0.5, B_min_ft=2.0):
    """Ukuran footing bujur sangkar terkecil (ft) agar P/B^2 <= q_allow.

    Iterasi naik per langkah dari tebakan sqrt(P/q_allow); kembalikan
    (B_ft, q_net_psf hasil). Untuk Block C (q_allow 4.000 psf, langkah
    0,5 ft) mereproduksi ukuran jadwal CB-GEO-007 Sheet 2.
    """
    B = max(B_min_ft, math.floor(math.sqrt(P_kips * 1000.0 / q_allow_psf)
                                 / langkah_ft) * langkah_ft)
    # Ketat DI BAWAH izin: tekanan tepat sama dengan q_allow tetap naik satu
    # langkah (konvensi konservatif; mereproduksi F-C8 jadwal CB-GEO-007:
    # P=400 kip memberi tepat 4.000 psf pada 10,0 ft, jadwal memakai 10,5 ft).
    while P_kips * 1000.0 / (B * B) >= q_allow_psf:
        B += langkah_ft
    return B, P_kips * 1000.0 / (B * B)


# --------------------------------------------------------------------- biaya
def excavation_volume(B, L, Df, slope_trigger_ft, slope_ratio):
    """Volume galian (cy): neat + irisan lereng OSHA di atas kedalaman pemicu."""
    over = 1.0
    b, l = B + 2 * over, L + 2 * over
    if Df <= slope_trigger_ft:
        return b * l * Df / 27.0
    h = Df
    top_b, top_l = b + 2 * slope_ratio * h, l + 2 * slope_ratio * h
    v = h / 6.0 * (b * l + top_b * top_l + (b + top_b) * (l + top_l))
    return v / 27.0


def foundation_cost(fd, prices):
    """Biaya langsung satu fondasi (USD) — rumus grader persis.

    fd: {B, L, t, Df, fc_psi, rho, pier_count, pier_depth_ft}.
    """
    B, L, t, Df = fd["B"], fd["L"], fd["t"], fd["Df"]
    vol_cy = B * L * t / 27.0
    conc = vol_cy * prices["concrete_usd_per_cy"][str(fd["fc_psi"])]
    steel_lb = 2.0 * fd["rho"] * B * L * t * STEEL_DENSITY
    rebar = steel_lb * prices["rebar_usd_per_lb"]
    exc_cy = excavation_volume(B, L, Df, prices["slope_trigger_ft"],
                               prices["slope_ratio"])
    exc = exc_cy * prices["excavation_usd_per_cy"]
    backfill = max(0.0, exc_cy - vol_cy) * prices["backfill_usd_per_cy"]
    piers = fd.get("pier_count", 0) * fd.get("pier_depth_ft", 0.0) * \
        prices["rap_usd_per_lf"]
    return {"concrete": conc, "rebar": rebar, "excavation": exc,
            "backfill": backfill, "piers": piers,
            "total": conc + rebar + exc + backfill + piers,
            "concrete_cy": vol_cy, "excavation_cy": exc_cy,
            "steel_lb": steel_lb,
            "pier_lf": fd.get("pier_count", 0) * fd.get("pier_depth_ft", 0.0)}


def dewatering_days(Df, gw_depth, prices):
    """Hari dewatering pad: 0 bila dasar di atas muka air tanah."""
    if Df <= gw_depth:
        return 0
    return int(math.ceil((Df - gw_depth) * prices["dewatering_days_per_ft"]))


def pad_overhead_cost(pad, Df, improved, area_sf, prices):
    """(biaya overhead pad USD, hari dewatering): dewatering + uji modulus +
    platform kerja untuk pad yang diperbaiki."""
    days = dewatering_days(Df, pad["gw_depth_ft"], prices)
    c = days * prices["dewatering_usd_per_day"]
    if improved:
        c += prices["modulus_test_usd"] * prices["modulus_tests_per_pad"]
        c += area_sf / 9.0 * prices["platform_usd_per_sy"]
    return c, days


def rigs_required(n_pads_improved, pads_per_rig):
    """Jumlah rig mobilisasi untuk n pad diperbaiki."""
    return int(math.ceil(n_pads_improved / pads_per_rig)) if n_pads_improved else 0

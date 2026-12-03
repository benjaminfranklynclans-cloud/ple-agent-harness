"""Aturan penentuan ukuran proyek — cermin LITERAL rules.py grader.

Sumber aturan (dokumen terkirim, disebut di docstring grader): UFC 3-501-01 (batas VD,
arus VD per kelas, Neher-McGrath, service = bus utama, fire-pump), UFC 3-520-01
(kolom terminasi 60/75 C, Cu di bawah #4, min #12/20 A, lantai ambient 25 C),
EDS-26 (allowance terminasi 8 ft/ujung, EGC 250.122 + rasio VD, fill 40% & jam ratio,
cap SKU 5 ukuran >#1, maks 6 set, set paralel min 1/0).
Jebakan: design_current (untuk ampacity) != vd_load (untuk VD); suhu atap/tray 46 C;
rho tanah yang dipakai = backfill, bukan native.
"""
from __future__ import annotations

import math

from . import nm_model as M

FEEDER_CLASSES = {"SERVICE", "FEEDER", "XFMR_PRI", "XFMR_SEC"}
BRANCH_FOR_VD = {"MOTOR", "ACEQ", "VFD", "ELEV", "LIGHT", "RECEP", "APPL"}
VD_FEEDER_LIMIT = 3.0
VD_BRANCH_LIMIT = 3.0
VD_TOTAL_LIMIT = 5.0
FIRE_PUMP_RUN_LIMIT = 5.0
FIRE_PUMP_START_LIMIT = 15.0
SKU_CAP = 5
TERMINATION_ALLOWANCE_FT = 8.0
MIN_AMBIENT_C = 25.0
VD_TOL_PCT = 0.02          # toleransi VD grader: 0.02 titik-persen
MAX_SETS = 6


def route_length_ft(plan_ft: float, rise_ft: float) -> float:
    """Panjang rute = denah ortogonal + semua rise vertikal + allowance 8 ft di TIAP ujung."""
    return plan_ft + rise_ft + 2.0 * TERMINATION_ALLOWANCE_FT


def i_ampacity(c: dict, eq: dict, xfmr=None) -> float:
    """Arus desain yang WAJIB ditanggung ampacity terkoreksi (design_current_a)."""
    cls = c["cls"]
    if cls == "SERVICE":
        return float(eq[c["to"]]["bus_a"])          # bus utama, BUKAN rating OCPD
    if cls == "FEEDER":
        return max(float(c["ocpd_a"]), 1.25 * float(c["connected_a"]))
    if cls in ("XFMR_PRI", "XFMR_SEC"):
        return 1.25 * float(c["connected_a"])
    if cls in ("MOTOR", "ACEQ", "VFD", "ELEV", "FIREPUMP"):
        return 1.25 * float(c["connected_a"])
    return float(c["ocpd_a"])


def i_voltage_drop(c: dict, eq: dict) -> float:
    """Arus beban untuk hitung VD (vd_load_a) — BERBEDA dari i_ampacity."""
    cls = c["cls"]
    if cls in ("SERVICE", "FEEDER"):
        return float(c["ocpd_a"])
    if cls == "XFMR_SEC":
        return float(c["connected_a"])
    if cls == "XFMR_PRI":
        return 1.06 * float(c["connected_a"])
    if cls in ("MOTOR", "ACEQ", "VFD", "ELEV", "FIREPUMP"):
        return float(c["connected_a"])
    if cls == "RECEP":
        return 0.80 * float(c["ocpd_a"])
    return float(c["connected_a"])


def termination_limit_c(c: dict, eq: dict) -> int:
    """Batas kolom suhu terminasi: UFC 60 C bila OCPD<=100 A else 75 C, direndahkan lug alat."""
    ufc = 60 if float(c["ocpd_a"]) <= 100.0 else 75
    lugs = [eq[t]["lug_c"] for t in (c["from"], c["to"]) if t in eq]
    return int(min([ufc] + lugs))


def min_size_ok(size: str, material: str) -> bool:
    cm = M.awg_cmil(size)
    if cm < M.awg_cmil("12"):
        return False
    if material.upper() != "CU" and cm < M.awg_cmil("4"):
        return False
    return True


EGC_TABLE = [(20, "12"), (60, "10"), (100, "8"), (200, "6"), (300, "4"), (400, "3"),
             (500, "2"), (600, "1"), (800, "1/0"), (1000, "2/0"), (1200, "3/0"),
             (1600, "4/0")]


def egc_base(ocpd_a: float) -> str:
    for lim, size in EGC_TABLE:
        if ocpd_a <= lim + 1e-9:
            return size
    return EGC_TABLE[-1][1]


def egc_required(ocpd_a: float, phase_size: str, phase_min_size: str) -> str:
    """EGC dinaikkan se-rasio circular-mil bila fasa diperbesar demi VD."""
    base = egc_base(ocpd_a)
    ratio = M.awg_cmil(phase_size) / M.awg_cmil(phase_min_size)
    if ratio <= 1.0 + 1e-9:
        return base
    need = M.awg_cmil(base) * ratio
    for s in M.SIZES:
        if M.awg_cmil(s) >= need - 1e-6:
            return s
    return M.SIZES[-1]


CONDUIT_ID = {0.75: 0.824, 1.0: 1.049, 1.25: 1.380, 1.5: 1.610, 2.0: 2.067, 2.5: 2.469,
              3.0: 3.068, 3.5: 3.548, 4.0: 4.026, 5.0: 5.047, 6.0: 6.065}
TRADE_SIZES = sorted(CONDUIT_ID)


def n_conductors(c: dict) -> int:
    """3-fasa = 3 CCC; 1-fasa proyek ini 208 V line-line 2-kawat = 2 CCC (bukan 1)."""
    return 3 if int(c["phases"]) == 3 else 2


def published_amp(a: float) -> float:
    return float(int(round(a)))


def published_k_ambient(k: float) -> float:
    return round(k, 2)


def published_k_group(k: float) -> float:
    return round(k, 3)


def conduit_for(n_cond: int, od_in: float, egc_od_in: float, size: str | None = None) -> float:
    """Trade size proyek: mulai dari trade acuan ukuran itu, naik bila fill 40% dilanggar
    atau masuk pita jam-ratio 2.8-3.2 (khusus 3 konduktor)."""
    area = n_cond * math.pi / 4 * od_in ** 2 + math.pi / 4 * egc_od_in ** 2
    start = M.TRADE_FOR_SIZE.get(size, TRADE_SIZES[0]) if size else TRADE_SIZES[0]
    for t in TRADE_SIZES:
        if t < start - 1e-9:
            continue
        cid = CONDUIT_ID[t]
        if area > 0.40 * math.pi / 4 * cid ** 2:
            continue
        if n_cond == 3 and 2.8 <= cid / od_in <= 3.2:
            continue
        return t
    return TRADE_SIZES[-1]

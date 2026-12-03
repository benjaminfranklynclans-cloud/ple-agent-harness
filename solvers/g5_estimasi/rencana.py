"""Data rencana (plans) yang sudah terbaca dari berkas tugas — G5.

Semua angka di sini disalin PERSIS dari berkas nyata dan diberi asal lembarnya,
supaya mesin tidak menebak:

- STRUKTUR_C8: Structure Schedule Sheet C-8 (DSR_Ph3_Improvement_Plans_C1-C9),
  Line A S-1..S-14: tipe, station, rim, invert out. Kedalaman manhole =
  rim - invert out (ft, Decimal dari string).
- REACH_HGL: Pipe Schedule DSR_Ph3_StormDrain_HGL.xlsx (panjang reach LF dan
  diameter inci), R1..R14; R14 = Line B S-14 -> S-15, 240 LF, 60 inci.
- OUTLET_C9: Sheet C-9 — invert di muka headwall 2,851.00 ft, invert stub
  eksisting 2,850.75 ft, kemiringan pipa 30" RCP 0.25%.

Aturan satuan kontrak yang dipakai mesin (dari instruction + jadwal):
- Manhole 60" (item 2.36) dihargai sampai kedalaman <= 10 ft; kelebihan
  kedalaman di atas langit-langit 10 ft dihargai terpisah per VF (item 2.38).
- Semua manhole di C-8 berdiameter 5 ft = 60 inci (Design Notes C-8:
  "All manholes are 5-foot inside diameter"), jadi tidak ada manhole 48"
  (item 2.35) yang sah di Section 2.
- Curb inlet di C-8 adalah Type G per SD-305 (Design Notes C-8); jadwal
  terbit hanya memuat Type A / Type B / combination -> item 2.30 DITANDAI,
  nilai yang sudah dibawa tetap di subtotal.
- Ramp akses pemeliharaan basin (C-6 & C-9): lebar 15 ft, permukaan 6" aggregate
  base TANPA asphalt; item jadwal 2.47 adalah 4" AC over 6" AB -> tidak ada
  item yang cocok -> DITANDAI, tanpa nilai ditambahkan.
"""
from __future__ import annotations

from decimal import Decimal

from .uang import D

# (id, tipe persis di C-8, station, rim_ft, invert_out_ft)
STRUKTUR_C8 = [
    ("S-1",  "manhole",                 "0+00.00",  "2879.10", "2872.10"),
    ("S-2",  "curb inlet + manhole",    "2+13.58",  "2878.60", "2870.83"),
    ("S-3",  "curb inlet",              "3+96.65",  "2878.05", "2869.74"),
    ("S-4",  "curb inlet + manhole",    "6+10.23",  "2877.42", "2868.47"),
    ("S-5",  "curb inlet",              "8+69.58",  "2876.78", "2866.93"),
    ("S-6",  "curb inlet + manhole",    "11+28.93", "2876.10", "2865.39"),
    ("S-7",  "junction manhole",        "13+12.00", "2875.60", "2864.31"),
    ("S-8",  "curb inlet + manhole",    "15+56.09", "2874.94", "2862.86"),
    ("S-9",  "curb inlet",              "17+62.04", "2874.40", "2861.63"),
    ("S-10", "junction manhole",        "19+75.62", "2873.85", "2860.36"),
    ("S-11", "junction manhole",        "21+09.11", "2873.60", "2859.57"),
    ("S-12", "curb inlet + manhole",    "23+03.62", "2873.10", "2858.42"),
    ("S-13", "curb inlet",              "25+01.95", "2872.55", "2857.24"),
    ("S-14", "junction manhole",        "26+49.65", "2872.10", "2856.36"),
]

# Langit-langit kedalaman yang termasuk harga item 2.36 (ft) — jebakan utama:
# kedalaman DI ATAS 10 ft bukan gratis; ia pindah ke item 2.38 per VF.
LANGIT_LANGIT_KEDALAMAN_236_FT = D("10")

DIAMETER_MANHOLE_C8_IN = 60  # 5 ft inside diameter, Design Notes Sheet C-8


def manhole_c8() -> list[dict]:
    """Daftar struktur C-8 yang bertipe manhole (mengandung kata 'manhole').

    Hasil terbaca: 10 struktur — S-1, S-2, S-4, S-6, S-7, S-8, S-10, S-11,
    S-12, S-14. S-3/S-5/S-9/S-13 curb inlet murni, bukan manhole.
    """
    out = []
    for sid, tipe, sta, rim, inv_out in STRUKTUR_C8:
        if "manhole" in tipe:
            out.append({
                "id": sid, "tipe": tipe, "station": sta,
                "rim_ft": D(rim), "invert_out_ft": D(inv_out),
                "kedalaman_ft": D(rim) - D(inv_out),
            })
    return out


def kelebihan_kedalaman_vf() -> Decimal:
    """Total VF di atas langit-langit 10 ft untuk item 2.38.

    Per manhole: max(0, kedalaman - 10). Terbaca: S-6 0.71, S-7 1.29,
    S-8 2.08, S-10 3.49, S-11 4.03, S-12 4.68, S-14 5.74 -> total 22.02 VF.
    """
    total = Decimal("0")
    for m in manhole_c8():
        lebih = m["kedalaman_ft"] - LANGIT_LANGIT_KEDALAMAN_236_FT
        if lebih > 0:
            total += lebih
    return total


# (reach, dari, ke, panjang_LF persis, diameter_in) — HGL Pipe Schedule.
REACH_HGL = [
    ("R1", "S-1", "S-2", "213.58", 36), ("R2", "S-2", "S-3", "183.07", 36),
    ("R3", "S-3", "S-4", "213.58", 36), ("R4", "S-4", "S-5", "259.35", 36),
    ("R5", "S-5", "S-6", "259.35", 48), ("R6", "S-6", "S-7", "183.07", 48),
    ("R7", "S-7", "S-8", "244.09", 48), ("R8", "S-8", "S-9", "205.95", 60),
    ("R9", "S-9", "S-10", "213.58", 60), ("R10", "S-10", "S-11", "133.49", 60),
    ("R11", "S-11", "S-12", "194.51", 60), ("R12", "S-12", "S-13", "198.33", 60),
    ("R13", "S-13", "S-14", "147.70", 60), ("R14", "S-14", "S-15", "240", 60),
]


def panjang_pipa_per_diameter() -> dict[int, Decimal]:
    """Total panjang persis (belum ceiling) per diameter inci, dari HGL.

    Terbaca: 36" = 869.58 LF; 48" = 686.51 LF; 60" = 1,333.56 LF
    (Line A 1,093.56 + Line B R14 240). Ceiling diterapkan mesin pada total
    per diameter ini — BUKAN per reach (per reach akan memberi 60" = 1,336 LF
    dan merusak subtotal).
    """
    tot: dict[int, Decimal] = {}
    for _r, _a, _b, panjang, dia in REACH_HGL:
        tot[dia] = tot.get(dia, Decimal("0")) + D(panjang)
    return tot


# Sheet C-9, Detail Outlet Control: 30" RCP, invert muka headwall 2,851.00 ft,
# invert stub eksisting 2,850.75 ft (juga C-6), slope 0.25%.
OUTLET_C9 = {
    "diameter_in": 30,
    "invert_headwall_ft": D("2851.00"),
    "invert_stub_ft": D("2850.75"),
    "slope": D("0.0025"),  # 0.25% sebagai pecahan, bukan persen
}


def panjang_outlet_c9_lf() -> Decimal:
    """Panjang pipa outlet 30" dari beda invert / slope: 0.25 / 0.0025 = 100 LF."""
    return (OUTLET_C9["invert_headwall_ft"] - OUTLET_C9["invert_stub_ft"]) / OUTLET_C9["slope"]


# Item yang DITANDAI (flag): ada di plans, tidak ada padanan di jadwal terbit.
# Keduanya TANPA nilai baru — nilai yang sudah dibawa (bila ada) tetap.
FLAG_TANPA_PADANAN = [
    {"item_acuan": "2.30", "lembar": "C-8",
     "uraian": "Curb inlet Type G per SD-305; jadwal hanya Type A/Type B/"
               "combination -> ditandai, $58,200 yang dibawa tetap."},
    {"item_acuan": None, "lembar": "C-6, C-9",
     "uraian": "Ramp akses pemeliharaan basin 15 ft, permukaan 6-inch aggregate "
               "base saja; item 2.47 jadwal adalah 4-inch AC over 6-inch AB -> "
               "tidak ada padanan, tidak ada nilai ditambahkan."},
]

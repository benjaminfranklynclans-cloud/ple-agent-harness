"""Satuan eksplisit (Pint) untuk solver G11.

Konvensi ketat:
- SEMUA geometri di dalam solver adalah float milimeter (mm), dinyatakan
  lewat besaran Pint pada setiap perbatasan modul: konstanta masuk sebagai
  ``Quantity`` bersatuan, lalu dilepas ke float mm hanya lewat :func:`ke_mm`.
- Matriks penempatan IFC memakai meter; konversi mm->m hanya lewat
  :func:`mm_ke_m` (dipakai pembangkit solution.py, bukan hitungan solver).
- Besaran tak bersatuan (rasio, jumlah) tetap float polos.
"""
from __future__ import annotations

import pint

ureg = pint.UnitRegistry()
Q = ureg.Quantity

# --- konstanta aturan (dari dcgen/specs.py grader, dikutip dengan sumbernya) ---
CLEAR_HEIGHT = Q(2600.0, "mm")            # TIA-942 5.3.4.3: tinggi bersih minimum
SPRINKLER_CLEARANCE = Q(460.0, "mm")      # TIA-942 5.3.4.3: bebas di bawah deflektor
SPRINKLER_ZONE = Q(450.0, "mm")           # NFPA 13: zona pengembangan pola semprot
OFFSET_MAX = Q(610.0, "mm")               # NFPA 13 10.2.7.2.1.3: batas offset 3x
WIDE_LIMIT = Q(1200.0, "mm")              # NFPA 13 9.5.5.3.1: lebar butuh kepala di bawah
SEPARATION = Q(300.0, "mm")               # TIA-942 7.3.1: tray vs busway, >=1 sumbu
STACK_HEADROOM = Q(300.0, "mm")           # TIA-569-B via TIA-942 7.3.2: antar tingkat
DEDICATED = Q(1800.0, "mm")               # NEC 110.26(E)(1)(a): ruang khusus di atas PDU
TRAY_BELOW_TILE = Q(20.0, "mm")           # TIA-942-B 8.6.2: tray di bawah ubin lantai
SERVICE_REACH = Q(2500.0, "mm")           # dasar desain gerbang konektivitas grader
SERVICE_COVERAGE = 0.8                    # pecahan panjang baris wajib terlayani (tak bersatuan)
CLASH_TOL = Q(2.0, "mm")                  # gerbang clash grader: interpenetrasi > 2 mm = gagal
JOINT_TOL = Q(250.0, "mm")                # toleransi sambungan jaringan grader
DEFLECTOR_BELOW_CEILING = Q(25.4, "mm")   # NFPA 13 10.2.6.1: deflektor di bawah plafon
PANEL_THICKNESS = Q(35.0, "mm")           # tebal panel lantai akses (dcgen route.py)
INSULATION = Q(25.4, "mm")                # ASHRAE 90.1: insulasi pipa CHW (sudah di OD efektif)


def ke_mm(q) -> float:
    """Lepaskan besaran Pint ke float mm. Satu-satunya jalan melepas satuan."""
    return float(Q(q).to("mm").magnitude)


def mm_ke_m(nilai_mm: float) -> float:
    """Konversi mm -> m lewat Pint (untuk matriks penempatan IFC)."""
    return float(Q(float(nilai_mm), "mm").to("m").magnitude)

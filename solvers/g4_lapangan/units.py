"""Pembungkus satuan Pint untuk mesin G4 (penerimaan lapangan sipil).

Satu-satunya pintu konversi satuan. Inti hitung berjalan dalam satuan kanonik
proyek (ft, pcf, psf, lb/ft, cfs) sebagai float; besaran yang masuk/keluar
lewat modul ini. Jebakan yang dijaga:
- psf vs ksf (faktor 1000) — konversi hanya lewat `tekanan`.
- ft desimal vs ft-in: 0,71 ft BUKAN 0 ft 71 in; konversi in<->ft lewat Pint.
- acre-ft <-> ft3 = 43.560 (lewat Pint, bukan faktor tangan).
"""
from __future__ import annotations

import pint

ureg = pint.UnitRegistry()
Q_ = ureg.Quantity

GAMMA_W_PCF = 62.4  # berat jenis air yang dipakai dokumen proyek (persis, bukan 62.43)


def to_unit(value, from_unit: str, to: str) -> float:
    """Konversi satu besaran lewat Pint; kembalikan magnitud dalam satuan `to`."""
    return float(Q_(float(value), from_unit).to(to).magnitude)


def tekanan(value, from_unit: str = "psf", to: str = "ksf") -> float:
    """Konversi tekanan psf<->ksf lewat Pint (jaga faktor 1000)."""
    return to_unit(value, from_unit, to)


def panjang_ft(value, from_unit: str = "inch") -> float:
    """Panjang apa pun ke ft lewat Pint (mis. D50 12 in -> 1,0 ft)."""
    return to_unit(value, from_unit, "foot")


def volume_acre_ft(value_ft3: float) -> float:
    """Volume ft3 -> acre-ft lewat Pint."""
    return to_unit(value_ft3, "foot**3", "acre * foot")

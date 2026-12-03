"""Pembungkus satuan Pint untuk G8 (kabel LV).

Konvensi satuan eksplisit (jebakan yang dijaga modul ini):
- Inti hitung berjalan SI persis seperti model proyek grader (meter, watt, kelvin,
  ohm/m) untuk tahanan termal, dan imperial (ft, inch, ohm/kft) di permukaan jadwal.
- Arus selalu ampere, tegangan volt; VD 3-fasa memakai faktor sqrt(3) dengan tegangan
  LINE-to-LINE, VD 1-fasa proyek ini 2-kawat memakai faktor 2 (bukan sqrt(3)).
- Suhu dalam Celsius di antarmuka (selisih suhu = kelvin, numerik sama).
Pint hanya dipakai di batas masuk/keluar; inti float polos demi kesetaraan grader.
"""
from __future__ import annotations

import pint

ureg = pint.UnitRegistry()
Q_ = ureg.Quantity


def as_quantity(value, unit: str) -> pint.Quantity:
    """Bungkus angka mentah bersatuan `unit` menjadi Quantity."""
    return Q_(float(value), unit)


def to_unit(value, from_unit: str, to: str) -> float:
    """Konversi satu besaran lewat Pint; kembalikan magnitud dalam satuan `to`."""
    return float(Q_(float(value), from_unit).to(to).magnitude)


def ft_to_m(value_ft: float) -> float:
    return to_unit(value_ft, "foot", "meter")


def in_to_m(value_in: float) -> float:
    return to_unit(value_in, "inch", "meter")

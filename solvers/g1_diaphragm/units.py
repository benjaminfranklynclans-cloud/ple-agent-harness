"""Pembungkus satuan Pint untuk mesin G1.

Fungsi: satu-satunya pintu masuk/keluar besaran bersatuan. Inti FE berjalan dalam
satuan kanonik imperial grader (kip, ft, in) sebagai float polos demi kecepatan;
setiap besaran yang masuk dari luar dan yang keluar sebagai hasil WAJIB lewat
modul ini sehingga tidak ada konversi "di kepala".

Masuk: angka + satuan asal (mis. mph, psf, mm). Keluar: pint.Quantity.
"""
from __future__ import annotations

import pint

ureg = pint.UnitRegistry()
Q_ = ureg.Quantity

# Satuan kanonik internal (sama dengan grader): kip, ft, in, psf, plf, kip/in.
CANON = {"force": "kip", "length": "foot", "pressure": "psf"}


def as_quantity(value, unit: str) -> pint.Quantity:
    """Bungkus angka mentah bersatuan `unit` menjadi Quantity."""
    return Q_(float(value), unit)


def to_unit(value, from_unit: str, to: str) -> float:
    """Konversi satu besaran lewat Pint; kembalikan magnitud dalam satuan `to`."""
    return float(Q_(float(value), from_unit).to(to).magnitude)


def check_dimension(q: pint.Quantity, dim: str) -> pint.Quantity:
    """Pastikan dimensi besaran cocok (force/length/pressure); gagal keras bila tidak."""
    dims = {"force": "[mass] * [length] / [time] ** 2",
            "length": "[length]",
            "pressure": "[mass] / [length] / [time] ** 2"}
    if str(q.dimensionality) != dims[dim]:
        raise ValueError(f"dimensi {q!r} bukan {dim}")
    return q

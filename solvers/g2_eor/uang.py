"""Primitif uang eksak untuk mesin G2 (pola sama dengan g5_estimasi/uang.py).

Semua nilai uang adalah decimal.Decimal yang dibangun dari string/int —
tidak pernah dari float biner. Luas tinta (in2) juga Decimal, dibangun dari
bilangan bulat titik PDF (rect anotasi) agar perkalian tarif tinta eksak.
"""
from __future__ import annotations

from decimal import ROUND_HALF_UP, Decimal

SEN = Decimal("0.01")


def D(x) -> Decimal:
    """Bangun Decimal secara aman: dari str/int/Decimal; float lewat str()."""
    if isinstance(x, Decimal):
        return x
    if isinstance(x, float):
        return Decimal(str(x))
    return Decimal(x)


def ke_sen(x: Decimal) -> Decimal:
    """Bulatkan nilai uang ke sen (2 desimal, half-up)."""
    return D(x).quantize(SEN, rounding=ROUND_HALF_UP)


def fmt(x) -> str:
    """Format uang gaya berkas tugas: $57,659.67."""
    return f"${D(x):,.2f}"

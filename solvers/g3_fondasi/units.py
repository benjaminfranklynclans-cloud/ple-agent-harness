"""Pembungkus satuan Pint untuk mesin G3 — satu-satunya pintu besaran bersatuan.

Fungsi: inti hitung berjalan dalam satuan kanonik grader (kip, ft, ksf,
settlement inci) sebagai float polos. Setiap besaran dari luar WAJIB masuk
lewat modul ini. Jebakan yang dijaga eksplisit:
- psf vs ksf: beda faktor 1000 (tegangan puncak pier grader dilaporkan psf,
  tekanan dukung ksf — tertukar = salah 1000x);
- ft vs in: beda faktor 12 (geometri submission dalam inci, hitung dalam ft);
- tsf vs psf: 1 tsf = 2000 psf (dipakai lembar Schmertmann CB-GEO-007).
"""
from __future__ import annotations

import pint

ureg = pint.UnitRegistry()
Q_ = ureg.Quantity

# Pint bawaan tidak mengenal satuan tekanan imperial geoteknik; definisikan
# eksplisit supaya jebakan psf/ksf/tsf tertangani mesin, bukan di kepala.
for _def in ("psf = pound_force / square_foot",
             "ksf = 1000 * psf",
             "tsf = 2000 * psf"):
    try:
        ureg.define(_def)
    except Exception:               # sudah terdefinisi di registry lain
        pass

CANON = {"force": "kip", "length": "foot", "pressure": "ksf"}


def as_quantity(value, unit: str) -> pint.Quantity:
    """Bungkus angka mentah bersatuan `unit` menjadi Quantity."""
    return Q_(float(value), unit)


def to_unit(value, from_unit: str, to: str) -> float:
    """Konversi satu besaran lewat Pint; kembalikan magnitud dalam satuan `to`."""
    return float(Q_(float(value), from_unit).to(to).magnitude)


def psf_to_ksf(v_psf: float) -> float:
    """psf -> ksf (bagi 1000, lewat Pint supaya tidak tertukar arah)."""
    return to_unit(v_psf, "psf", "ksf")


def ksf_to_psf(v_ksf: float) -> float:
    """ksf -> psf (kali 1000)."""
    return to_unit(v_ksf, "ksf", "psf")


def ft_to_in(v_ft: float) -> float:
    """ft -> in (kali 12)."""
    return to_unit(v_ft, "foot", "inch")


def in_to_ft(v_in: float) -> float:
    """in -> ft (bagi 12)."""
    return to_unit(v_in, "inch", "foot")


def check_dimension(q: pint.Quantity, dim: str) -> pint.Quantity:
    """Pastikan dimensi besaran cocok (force/length/pressure); gagal keras bila tidak."""
    dims = {"force": "[mass] * [length] / [time] ** 2",
            "length": "[length]",
            "pressure": "[mass] / [length] / [time] ** 2"}
    if str(q.dimensionality) != dims[dim]:
        raise ValueError(f"dimensi {q!r} bukan {dim}")
    return q

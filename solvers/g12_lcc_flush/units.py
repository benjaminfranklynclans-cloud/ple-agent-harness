"""Pembungkus satuan Pint untuk mesin G12 (LCC menara pendingin + rencana flush PCW).

Fungsi: satu-satunya pintu masuk/keluar besaran bersatuan. Inti hitung berjalan
dalam satuan kanonik grader sebagai float polos (CT: °F/gpm/BTU/h di antarmuka,
°C/Pa di dalam korelasi; PCW: gpm, ft, gal, psig), dan setiap besaran yang masuk
dari luar atau keluar sebagai hasil WAJIB lewat modul ini.

Jebakan yang dijaga di sini:
- Selisih suhu TIDAK dioffset: 10 °F selisih = 10 delta_°F = 5,556 delta_°C,
  BUKAN konversi suhu absolut (yang menambah 32). Pakai `selisih_suhu`.
- psig adalah tekanan GAUGE (selisih terhadap atmosfer): konversinya ke Pa sama
  seperti psi biasa, tanpa tambahan tekanan atmosfer. Pakai `tekanan_gauge`.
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


def selisih_suhu(value, from_unit: str = "degF", to_unit: str = "degC") -> float:
    """Konversi SELISIH suhu (delta) tanpa offset — jebakan utama proyek ini.

    Contoh: selisih 18 °F -> 10 °C. Pint: delta_degF ke delta_degC.
    """
    src = {"degF": "delta_degF", "degC": "delta_degC", "K": "delta_degK"}[from_unit]
    dst = {"degF": "delta_degF", "degC": "delta_degC", "K": "delta_degK"}[to_unit]
    return float(Q_(float(value), src).to(dst).magnitude)


def suhu_absolut(value, from_unit: str = "degF", to_unit: str = "degC") -> float:
    """Konversi suhu absolut (dengan offset 32 untuk °F) lewat Pint."""
    return float(Q_(float(value), from_unit).to(to_unit).magnitude)


def tekanan_gauge(value_psig: float, to_unit: str = "Pa") -> float:
    """Tekanan gauge (psig) ke satuan lain TANPA menambah tekanan atmosfer.

    psig adalah selisih terhadap atmosfer, jadi 150 psig = 150 psi selisih
    = 1.034.214 Pa selisih. Pint tidak membedakan psig/psi untuk selisih ini.
    """
    return float(Q_(float(value_psig), "psi").to(to_unit).magnitude)


def debit_gpm(value, from_unit: str = "gallon/minute") -> float:
    """Normalisasi debit apa pun ke gpm (satuan kanonik kedua tugas)."""
    return float(Q_(float(value), from_unit).to("gallon/minute").magnitude)

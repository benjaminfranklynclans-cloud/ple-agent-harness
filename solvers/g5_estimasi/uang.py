"""Primitif uang eksak untuk mesin G5.

Fungsi: satu-satunya pintu aritmetika uang. Semua nilai uang adalah
decimal.Decimal yang dibangun dari string/angka bulat — TIDAK PERNAH dari
float biner (float hanya boleh untuk besaran fisik non-uang seperti elevasi
dan station, dan itupun langsung dikonversi lewat str()).

Konvensi dokumen kontrak (CC Unit Cost Schedule):
- Sec. 12.02: harga satuan dibawa ke sen persis seperti terbit; total biaya
  ke dolar; angka bond akhir dibulatkan KE ATAS ke $1.000 berikutnya.
- Panjang pipa dibulatkan ke atas ke foot utuh berikutnya (ceiling), diterapkan
  pada TOTAL per kelompok diameter, bukan per reach (lihat rencana.py).
"""
from __future__ import annotations

from decimal import ROUND_CEILING, ROUND_HALF_UP, Decimal

SEN = Decimal("0.01")
DOLAR = Decimal("1")


def D(x) -> Decimal:
    """Bangun Decimal secara aman: dari str/int/Decimal; float lewat str()."""
    if isinstance(x, Decimal):
        return x
    if isinstance(x, float):
        return Decimal(str(x))
    return Decimal(x)


def ke_sen(x: Decimal) -> Decimal:
    """Bulatkan nilai uang ke sen (2 desimal, half-up) — konvensi Sec. 12.02."""
    return D(x).quantize(SEN, rounding=ROUND_HALF_UP)


def ekstensi(kuantitas, harga_satuan) -> Decimal:
    """Extended cost satu baris = kuantitas x harga satuan, eksak ke sen."""
    return ke_sen(D(kuantitas) * D(harga_satuan))


def ceiling_foot(panjang) -> int:
    """Ceiling panjang pipa ke foot utuh berikutnya (instruksi tugas).

    Nilai yang sudah bulat persis TIDAK naik (240.00 -> 240).
    """
    return int(D(panjang).to_integral_value(rounding=ROUND_CEILING))


def ceiling_ratusan_ribu_bond(total) -> Decimal:
    """Bulatkan total bond KE ATAS ke kelipatan $1.000 berikutnya (Sec. 12.02).

    Nama fungsi memakai 'bond' agar tidak tertukar dengan ceiling panjang.
    Total yang sudah kelipatan $1.000 persis tidak naik.
    """
    t = D(total)
    ribu = (t / Decimal(1000)).to_integral_value(rounding=ROUND_CEILING)
    return ribu * Decimal(1000)


def station_ke_foot(station: str) -> Decimal:
    """Ubah station '26+49.65' menjadi foot Decimal 2649.65 (eksak, dari string)."""
    if "+" not in station:
        return D(station)
    ratus, sisa = station.split("+")
    return D(ratus) * 100 + D(sisa)


def fmt(x) -> str:
    """Format uang gaya berkas tugas: $1,303,717.70."""
    return f"${D(x):,.2f}"

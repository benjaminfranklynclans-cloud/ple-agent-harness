"""Pipa takeoff: folder seed -> deliverable BOM (5 berkas) tanpa manual.

Gelombang 8: sensus memakai tahap lanjutan (posisi -> registrasi A-102
-> kondisi per perangkat + keynote OCR + addendum + dedupe match-line)
dari `lanjutan.sensus_lanjutan`.  Bila tahap itu gagal total, pipa
jatuh kembali ke sensus gelombang 7 (sensus_penuh, cadangan DRY-STUD)
supaya deliverable tetap terbit dengan kesenjangan tercatat.
"""
from __future__ import annotations

from pathlib import Path

from .. import bom as bom_mod
from .. import katalog as kat
from .sensus_penuh import sensus_folder


def bangun_bom_dari_folder(folder_seed, out_dir) -> dict:
    seed = Path(folder_seed)
    drawings = seed / "drawings"
    jadwal = kat.baca_jadwal_e002(next(drawings.glob("E-002*.md")))
    katalog = kat.baca_katalog(seed / "product_data/device_catalogue_2026.md")
    harga = kat.baca_harga(seed / "product_data/price_list_2026Q2.md")
    klausul = kat.baca_klausul_manual(seed / "criteria/takeoff_criteria_manual.md")
    try:
        from .lanjutan import sensus_lanjutan
        laporan = sensus_lanjutan(seed)
    except Exception as e:  # jatuh kembali: deliverable tetap terbit
        laporan = sensus_folder(seed)
        laporan["kesenjangan"] = list(laporan["kesenjangan"]) + [
            f"tahap lanjutan gelombang 8 gagal ({type(e).__name__}: {e}) "
            "— hasil sensus gelombang 7 dipakai"]
    hasil = bom_mod.tulis_deliverable(
        Path(out_dir), laporan["pasangan"], laporan["lokasi"], jadwal,
        katalog, harga, klausul,
        unresolved=laporan.get("unresolved", []),
        tinggi=kat.baca_tinggi_e002(next(drawings.glob("E-002*.md"))))
    return {"laporan_sensus": laporan, "bom": hasil,
            "total": hasil["total"],
            "jumlah_perangkat": sum(laporan["pasangan"].values())}

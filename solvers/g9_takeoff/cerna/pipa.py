"""Pipa takeoff: folder seed -> deliverable BOM (5 berkas) tanpa manual.

sensus_folder (PNG mentah) -> bom.tulis_deliverable dengan jadwal E-002,
katalog, harga, dan klausul manual yang dibaca katalog.py dari folder
yang sama.  Mengembalikan laporan sensus + hasil BOM supaya pemanggil
(adapter/test) bisa melaporkan total dan kesenjangan apa adanya.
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
    laporan = sensus_folder(seed)
    hasil = bom_mod.tulis_deliverable(
        Path(out_dir), laporan["pasangan"], laporan["lokasi"], jadwal,
        katalog, harga, klausul, unresolved=[])
    return {"laporan_sensus": laporan, "bom": hasil,
            "total": hasil["total"],
            "jumlah_perangkat": sum(laporan["pasangan"].values())}

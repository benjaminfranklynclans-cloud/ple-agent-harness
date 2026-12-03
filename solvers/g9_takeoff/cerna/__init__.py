"""Cerna mentah G9 takeoff: folder seed -> sensus pasangan -> BOM.

Jalur folder->BOM TANPA langkah manual dan TANPA data grader:
legenda E-001 (template glyph) + denah PNG (komponen tinta + NCC krop)
+ jadwal E-002 (aturan kondisi preseden) + katalog/harga (mesin bom.py).

Kesenjangan yang TIDAK ditutup jalur ini dinyatakan eksplisit di
``KESENJANGAN`` dan di keluaran ``sensus_folder()['kesenjangan']``:
pemisahan kondisi dinding dari A-102, perangkat keynote, dedupe
match-line antar lembar, dan glyph tak terdaftar di legenda.
"""
from .sensus_penuh import (KESENJANGAN, LEMBAR_DENAH, kondisi_preseden_e002,
                           sensus_folder)

__all__ = ["sensus_folder", "kondisi_preseden_e002", "LEMBAR_DENAH",
           "KESENJANGAN"]

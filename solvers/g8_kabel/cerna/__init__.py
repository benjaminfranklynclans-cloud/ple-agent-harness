"""Lapisan cerna G8: berkas environment tugas lv-cable-sizing -> dict truth.

Modul: pdf (teks PDF dua jalur pypdf->pdfplumber), jadwal (XLSX jadwal +
CSV harga/iklim), dxf (rute denah, riser, seksi duct bank, G-001), rakit
(perakit dict berbentuk truth solver + laporan sumber/konflik/kesenjangan).
Masukan HANYA dari folder tugas sendiri; tests/ grader tidak pernah dibaca.
"""
from .rakit import bangun_truth

__all__ = ["bangun_truth"]

"""Parser masukan G4 dari berkas mentah tugas (pola cerna gelombang 3).

PDF dua jalur: pypdf dulu, pdfplumber sebagai cadangan bila teks kosong.
XLSX lewat openpyxl. Parser mengekstrak ANGKA MASUKAN dari dokumen sumber
(laporan lab, laporan lapangan, submittal, rencana, studi) — tidak pernah
menanam angka acuan/grader sebagai masukan; acuan hanya hidup di berkas tes.

JATAH MODEL: parser tidak menilai dokumen mana yang berlaku; ia mengekstrak
semua kandidat beserta label sumbernya, dan modul hitung menerapkan gerbang
izin aturan (kesesuaian material/metode) secara eksplisit.
"""
from __future__ import annotations

import re
from pathlib import Path


def teks_pdf(path) -> str:
    """Teks PDF dua jalur: pypdf -> pdfplumber bila hasil kosong/pendek."""
    path = str(path)
    teks = ""
    try:
        from pypdf import PdfReader
        teks = "\n".join((p.extract_text() or "") for p in PdfReader(path).pages)
    except Exception:
        teks = ""
    if len(teks.strip()) < 200:
        try:
            import pdfplumber
            with pdfplumber.open(path) as pdf:
                teks2 = "\n".join((p.extract_text() or "") for p in pdf.pages)
            if len(teks2) > len(teks):
                teks = teks2
        except Exception:
            pass
    return teks


def cari_pola(teks: str, pola: str, grup: int = 1, default=None):
    """Ambil float pertama yang cocok dengan regex `pola` (koma ribuan dibuang)."""
    m = re.search(pola, teks)
    if not m:
        return default
    return float(m.group(grup).replace(",", ""))


def baca_xlsx(path):
    """Baca workbook XLSX -> dict {nama_sheet: list baris tuple}."""
    import openpyxl
    wb = openpyxl.load_workbook(str(path), data_only=True)
    return {ws.title: [tuple(r) for r in ws.iter_rows(values_only=True)]
            for ws in wb}


def cari_folder_tugas(root, id_tugas: str) -> Path:
    """Folder environment/files sebuah tugas di cermin tasks-dev lokal."""
    return Path(root) / "tasks-dev" / "tasks" / id_tugas / "environment" / "files"

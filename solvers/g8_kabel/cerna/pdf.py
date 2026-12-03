"""Ekstraksi teks PDF dua jalur (pola gelombang 3).

Jalur 1: pypdf (cepat, cukup untuk PDF terbitan proyek yang berteks asli).
Jalur 2: pdfplumber, dipakai bila jalur 1 kosong/terlalu pendek (PDF hasil
pindai-tata atau tabel rapat). Keduanya hanya MEMBACA berkas tugas; tidak ada
nilai yang diambil dari tests/ grader.
"""
from __future__ import annotations

import re
from pathlib import Path


def pdf_teks(path: Path) -> str:
    """Teks seluruh halaman PDF; jalur 2 hanya bila jalur 1 gagal total."""
    path = Path(path)
    teks = ""
    try:
        from pypdf import PdfReader
        r = PdfReader(str(path))
        teks = "\n".join((pg.extract_text() or "") for pg in r.pages)
    except Exception:
        teks = ""
    if len(teks.strip()) < 40:
        try:
            import pdfplumber
            with pdfplumber.open(str(path)) as pdf:
                teks = "\n".join((pg.extract_text() or "") for pg in pdf.pages)
        except Exception:
            pass
    return teks


def rata(teks: str) -> str:
    """Rapatkan whitespace: teks PDF mematahkan frasa di tengah baris."""
    return re.sub(r"\s+", " ", teks)


def cari(teks: str, pola: str, nama: str, grup=1) -> str:
    m = re.search(pola, rata(teks), re.I | re.S)
    if not m:
        raise ValueError(f"tak ketemu di dokumen: {nama} ({pola!r})")
    return re.sub(r"\s+", " ", m.group(grup)).strip()


def cari_angka(teks: str, pola: str, nama: str, grup=1) -> float:
    return float(cari(teks, pola, nama, grup).replace(",", ""))

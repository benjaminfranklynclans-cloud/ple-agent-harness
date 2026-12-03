"""Pembantu baca berkas environment: DOCX, XLSX, PDF (teks), DXF, CSV.

Semua fungsi hanya membaca folder seed tugas (environment/filesystem/<seed>)
yang diberikan pemanggil. Tidak ada jalur tests/ di sini.
"""
from __future__ import annotations

import re
import subprocess
from pathlib import Path


def cari(akar_seed: Path, pola: str) -> Path:
    """Satu berkas pertama (urut nama) yang cocok pola glob di bawah seed."""
    hits = sorted(Path(akar_seed).rglob(pola))
    if not hits:
        raise FileNotFoundError(f"{pola} tidak ditemukan di {akar_seed}")
    return hits[0]


def cari_semua(akar_seed: Path, pola: str) -> list[Path]:
    return sorted(Path(akar_seed).rglob(pola))


# --------------------------------------------------------------------- DOCX
def docx_dokumen(path: Path):
    import docx
    return docx.Document(str(path))


def docx_teks(path: Path) -> str:
    d = docx_dokumen(path)
    bagian = [p.text for p in d.paragraphs if p.text.strip()]
    for t in d.tables:
        for r in t.rows:
            bagian.append(" | ".join(c.text.strip() for c in r.cells))
    return "\n".join(bagian)


def docx_tabel(path: Path) -> list[list[list[str]]]:
    """Semua tabel DOCX sebagai list tabel -> baris -> sel (teks mentah)."""
    d = docx_dokumen(path)
    return [[[c.text.strip() for c in r.cells] for r in t.rows] for t in d.tables]


# --------------------------------------------------------------------- XLSX
def xlsx_sheets(path: Path) -> dict[str, list[list]]:
    import openpyxl
    wb = openpyxl.load_workbook(str(path), data_only=True)
    out = {}
    for ws in wb.worksheets:
        out[ws.title] = [[c for c in row] for row in ws.iter_rows(values_only=True)]
    return out


# ---------------------------------------------------------------------- PDF
def pdf_teks(path: Path) -> str:
    """Teks PDF: pdftotext (poppler, cepat) bila ada, else pdfplumber."""
    try:
        r = subprocess.run(["pdftotext", "-layout", str(path), "-"],
                           capture_output=True, timeout=120)
        if r.returncode == 0 and r.stdout.strip():
            return r.stdout.decode("utf-8", "replace")
    except Exception:
        pass
    import pdfplumber
    with pdfplumber.open(str(path)) as pdf:
        return "\n".join((p.extract_text() or "") for p in pdf.pages)


def pdf_teks_halaman(path: Path, pola: str) -> str:
    """Teks hanya dari halaman yang memuat pola (hemat untuk PDF standar besar)."""
    import pdfplumber
    out = []
    rx = re.compile(pola, re.I)
    with pdfplumber.open(str(path)) as pdf:
        for p in pdf.pages:
            t = p.extract_text() or ""
            if rx.search(t):
                out.append(t)
    return "\n".join(out)


# -------------------------------------------------------------------- angka
def angka(s, default=None):
    """Angka pertama dari teks (toleran koma ribuan dan akhiran satuan)."""
    if s is None:
        return default
    if isinstance(s, (int, float)):
        return float(s)
    m = re.search(r"-?\d[\d,]*\.?\d*", str(s))
    return float(m.group(0).replace(",", "")) if m else default


def angka_pola(teks: str, pola: str, default=None, grup: int = 1):
    m = re.search(pola, teks, re.I | re.S)
    return angka(m.group(grup), default) if m else default

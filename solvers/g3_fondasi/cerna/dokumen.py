"""Pembaca berkas mentah tugas G3 (pola gelombang 3, meniru g1_diaphragm/cerna).

Jalur baca:
- PDF dua jalur: pypdf dulu; bila teks kosong/terlalu pendek, pdfplumber.
- XLSX: openpyxl (data_only). CSV: modul csv. DOCX: python-docx
  (paragraf + tabel digabung jadi baris teks "a | b | c").
- DXF: ezdxf (entitas TEXT dipakai untuk stasiun/kolom grid).

Gerbang dokumen: berkas bernama SUPERSEDED/CANCELLED tidak pernah dipakai
sebagai sumber nilai berlaku (fungsi `berlaku` menyaringnya); pemilih berkas
memilih revisi tertinggi yang berlaku.
"""
from __future__ import annotations

import csv
import re
from pathlib import Path

DIBUANG = ("SUPERSEDED", "CANCELLED", "CANCELED")


def berlaku(path: Path) -> bool:
    """True bila nama berkas tidak menandai dokumen gugur."""
    nama = path.name.upper()
    return not any(k in nama for k in DIBUANG)


def teks_pdf(path: Path) -> str:
    """Teks PDF dua jalur: pypdf -> pdfplumber bila hasil pypdf miskin."""
    teks = ""
    try:
        from pypdf import PdfReader
        r = PdfReader(str(path))
        teks = "\n".join((p.extract_text() or "") for p in r.pages)
    except Exception:
        teks = ""
    if len(teks.strip()) < 200:
        try:
            import pdfplumber
            with pdfplumber.open(str(path)) as pdf:
                teks2 = "\n".join((p.extract_text() or "") for p in pdf.pages)
            if len(teks2.strip()) > len(teks.strip()):
                teks = teks2
        except Exception:
            pass
    return teks


def teks_docx(path: Path) -> str:
    import docx
    d = docx.Document(str(path))
    baris = [p.text for p in d.paragraphs]
    for t in d.tables:
        for row in t.rows:
            baris.append(" | ".join(c.text for c in row.cells))
    return "\n".join(baris)


def baca_xlsx(path: Path) -> dict[str, list[tuple]]:
    """Semua sheet -> list baris tuple (sel kosong dibuang dari kanan tidak)."""
    import openpyxl
    wb = openpyxl.load_workbook(str(path), data_only=True)
    out = {}
    for ws in wb.worksheets:
        out[ws.title] = [tuple(r) for r in ws.iter_rows(values_only=True)]
    return out


def baca_csv(path: Path) -> list[dict]:
    """CSV dengan baris komentar diawali '#' dilewati."""
    baris = [ln for ln in path.read_text(errors="replace").splitlines()
             if not ln.lstrip().startswith(("#", '"#'))]
    return list(csv.DictReader(baris))


def cari(akar: Path, pola_nama: str) -> Path | None:
    """Cari berkas pertama (urut nama) yang namanya cocok pola (regex,
    case-insensitive) di bawah akar, hanya yang berlaku."""
    hits = [p for p in akar.rglob("*")
            if p.is_file() and re.search(pola_nama, p.name, re.I)
            and berlaku(p)]
    return sorted(hits)[0] if hits else None


def angka(pola: str, teks: str, grup: int = 1, cast=float):
    """Ambil angka pertama yang cocok regex dari teks; None bila tak ada."""
    m = re.search(pola, teks)
    if not m:
        return None
    return cast(m.group(grup).replace(",", ""))

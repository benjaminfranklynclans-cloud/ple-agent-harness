"""Pembaca dokumen naratif (PDF & DOCX) + gerbang dokumen berlaku.

Fungsi: mengekstrak teks dari PDF dengan pola dua jalur — jalur cepat pypdf
dulu; bila halaman mengandung tabel yang harus dibaca per sel, jalur kedua
pdfplumber dipakai untuk halaman itu. DOCX dibaca dari word/document.xml.
Gerbang dokumen: berkas di folder arsip (90_archive / archive) atau bernama
SUPERSEDED tidak berlaku dan tidak boleh menjadi sumber nilai desain.

Masuk: path berkas. Keluar: teks polos (str) atau tabel (list of list).
"""
from __future__ import annotations

import re
import zipfile
from pathlib import Path


def dokumen_berlaku(path) -> bool:
    """True bila berkas BUKAN arsip/superseded (gerbang dokumen gelombang 3)."""
    p = Path(path)
    parts = {x.lower() for x in p.parts}
    if "90_archive" in parts or "archive" in parts:
        return False
    if "SUPERSEDED" in p.name.upper():
        return False
    return True


def pdf_teks(path) -> str:
    """Teks seluruh halaman PDF lewat pypdf (jalur pertama)."""
    from pypdf import PdfReader
    r = PdfReader(str(path))
    return "\n".join((pg.extract_text() or "") for pg in r.pages)


def pdf_tabel(path, halaman: int | None = None) -> list:
    """Tabel PDF lewat pdfplumber (jalur kedua, untuk halaman bertabel).

    Mengembalikan list tabel; tiap tabel list baris; tiap baris list sel str.
    """
    import pdfplumber
    out = []
    with pdfplumber.open(str(path)) as pdf:
        pages = pdf.pages if halaman is None else [pdf.pages[halaman]]
        for pg in pages:
            for t in pg.extract_tables() or []:
                out.append([[("" if c is None else str(c)).strip() for c in row]
                            for row in t])
    return out


def docx_teks(path) -> str:
    """Teks DOCX: strip XML word/document.xml menjadi teks spasi-tunggal."""
    z = zipfile.ZipFile(str(path))
    xml = z.read("word/document.xml").decode("utf-8", "ignore")
    txt = re.sub(r"<[^>]+>", " ", xml)
    return re.sub(r"\s+", " ", txt).strip()


def angka_setelah(teks: str, pola: str, grup: int = 1) -> float:
    """Ambil angka pertama sesudah pola regex; gagal keras bila tak ketemu."""
    m = re.search(pola, re.sub(r"\s+", " ", teks), re.I | re.S)
    if not m:
        raise ValueError(f"pola tak ketemu: {pola!r}")
    return float(m.group(grup).replace(",", "").rstrip("."))


def semua_angka(teks: str, pola: str) -> list[float]:
    """Semua angka yang ditangkap pola regex (grup 1) dalam teks."""
    return [float(m.group(1).replace(",", "").rstrip("."))
            for m in re.finditer(pola, teks, re.I | re.S)]

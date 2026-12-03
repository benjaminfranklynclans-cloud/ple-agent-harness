"""Cerna dokumen paket review DER dari berkas mentah (C8).

Pembaca teks polos untuk .docx (python-docx, termasuk tabel), .pdf
(pdfplumber, fallback pypdf) dan .xlsx (openpyxl, sel non-kosong per
baris).  Tidak ada angka yang ditanam di sini: semua nilai yang dipakai
mesin periksa ditarik dari berkas tugas saat jalan.
"""
from __future__ import annotations

from pathlib import Path


def teks_docx(jalur: str | Path) -> str:
    """Teks penuh DOCX: paragraf + sel tabel, urutan berkas."""
    from docx import Document

    dok = Document(str(jalur))
    bagian = [p.text for p in dok.paragraphs if p.text.strip()]
    for tabel in dok.tables:
        for baris in tabel.rows:
            bagian.append(" | ".join(s.text for s in baris.cells))
    return "\n".join(bagian)


def teks_pdf(jalur: str | Path) -> str:
    """Teks penuh PDF; pdfplumber dulu, pypdf sebagai jalur kedua."""
    try:
        import pdfplumber

        with pdfplumber.open(str(jalur)) as pdf:
            return "\n".join((h.extract_text() or "") for h in pdf.pages)
    except Exception:
        from pypdf import PdfReader

        return "\n".join((h.extract_text() or "")
                         for h in PdfReader(str(jalur)).pages)


def teks_xlsx(jalur: str | Path) -> str:
    """Teks XLSX: tiap baris = sel non-kosong digabung ' | '."""
    import openpyxl

    wb = openpyxl.load_workbook(jalur, read_only=True, data_only=True)
    keluar = []
    for nama in wb.sheetnames:
        for baris in wb[nama].iter_rows(values_only=True):
            sel = [str(s) for s in baris if s is not None]
            if sel:
                keluar.append(" | ".join(sel))
    wb.close()
    return "\n".join(keluar)


def teks_berkas(jalur: str | Path) -> str:
    """Dispatch menurut ekstensi; format lain -> ValueError."""
    akhir = Path(jalur).suffix.lower()
    if akhir == ".docx":
        return teks_docx(jalur)
    if akhir == ".pdf":
        return teks_pdf(jalur)
    if akhir == ".xlsx":
        return teks_xlsx(jalur)
    raise ValueError(f"format tidak didukung mesin cerna G10: {akhir}")


def baris_peta_hosting(jalur_peta: str | Path, feeder: str) -> dict | None:
    """Baris feeder pada ekspor peta hosting-capacity -> dict mentah.

    Mengembalikan nilai PERSIS seperti tercetak (kapasitas dalam MW,
    apa adanya) — mesin periksa yang memutuskan angka ini terlarang
    dipakai di screen mana pun; parser tidak mengonversi/memakai.
    """
    import openpyxl

    wb = openpyxl.load_workbook(jalur_peta, read_only=True, data_only=True)
    hasil = None
    for nama in wb.sheetnames:
        for baris in wb[nama].iter_rows(values_only=True):
            if baris and baris[0] == feeder and isinstance(baris[3], (int, float)):
                hasil = {"feeder": baris[0], "gardu": baris[1],
                         "tegangan": baris[2],
                         "kapasitas_terbit_mw": float(baris[3]),
                         "jenis": baris[4], "tanggal_studi_tercetak": baris[5]}
    wb.close()
    return hasil

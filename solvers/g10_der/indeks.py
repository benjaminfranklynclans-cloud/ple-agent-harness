"""(a) Indeks bukti atas korpus tugas G10.

Ekstrak teks semua berkas .pdf (pdfplumber, fallback PyMuPDF), .docx
(python-docx, paragraf + tabel) dan .xlsx (openpyxl) di bawah folder
korpus, lalu jawab pertanyaan "apakah rekaman memuat X tentang feeder /
aplikasi Y" dengan sitasi berkas + cuplikan. Ketiadaan hanya dinyatakan
sesudah seluruh korpus terindeks (fail-closed: berkas yang gagal dibaca
dicatat dan membuat status indeks TIDAK LENGKAP, bukan dianggap kosong).
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path


def teks_pdf(jalur: Path) -> str:
    try:
        import pdfplumber
        with pdfplumber.open(str(jalur)) as pdf:
            return "\n".join((h.extract_text() or "") for h in pdf.pages)
    except Exception:
        import pymupdf
        return "\n".join(h.get_text() for h in pymupdf.open(str(jalur)))


def teks_docx(jalur: Path) -> str:
    from docx import Document
    dok = Document(str(jalur))
    bagian = [p.text for p in dok.paragraphs if p.text.strip()]
    for tabel in dok.tables:
        for baris in tabel.rows:
            bagian.append(" | ".join(s.text for s in baris.cells))
    return "\n".join(bagian)


def teks_xlsx(jalur: Path) -> str:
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


_PEMBACA = {".pdf": teks_pdf, ".docx": teks_docx, ".xlsx": teks_xlsx}


@dataclass
class HasilCari:
    pola: str
    ketemu: list = field(default_factory=list)  # [(berkas_rel, cuplikan)]

    @property
    def ada(self) -> bool:
        return bool(self.ketemu)

    @property
    def berkas(self) -> list:
        return sorted({b for b, _ in self.ketemu})


@dataclass
class IndeksRekaman:
    akar: Path
    dokumen: dict = field(default_factory=dict)   # rel -> teks
    gagal: list = field(default_factory=list)     # berkas tak terbaca

    @classmethod
    def bangun(cls, akar: str | Path, lewati_pola: tuple = ("AMI_Interval",)):
        """Indeks semua dokumen korpus; ekspor AMI dilewati (data interval
        ditangani layar angka, bukan pencarian teks)."""
        akar = Path(akar)
        idx = cls(akar=akar)
        for p in sorted(akar.rglob("*")):
            if p.suffix.lower() not in _PEMBACA:
                continue
            if any(lp in p.name for lp in lewati_pola):
                continue
            rel = str(p.relative_to(akar))
            try:
                # normalisasi spasi: frasa yang terpotong ganti baris di
                # ekstraksi PDF/DOCX tetap bisa dicari sebagai satu frasa
                idx.dokumen[rel] = " ".join(
                    _PEMBACA[p.suffix.lower()](p).split())
            except Exception as e:  # fail-closed: catat, jangan diam
                idx.gagal.append(f"{rel}: {e}")
        return idx

    @property
    def lengkap(self) -> bool:
        return not self.gagal

    def teks(self, rel: str) -> str:
        return self.dokumen.get(rel, "")

    def cari(self, pola: str, dalam: list | None = None,
             kecuali: list | None = None, konteks: int = 110) -> HasilCari:
        """Cari regex (case-insensitive) di subset berkas; kembalikan sitasi."""
        rx = re.compile(pola, re.I)
        hasil = HasilCari(pola=pola)
        for rel, teks in self.dokumen.items():
            if dalam and not any(rel.startswith(d) or d in rel for d in dalam):
                continue
            if kecuali and any(k in rel for k in kecuali):
                continue
            for m in rx.finditer(teks):
                cuplikan = teks[max(0, m.start() - konteks):m.start() + konteks]
                hasil.ketemu.append((rel, " ".join(cuplikan.split())))
                break  # satu sitasi per berkas cukup untuk bukti keberadaan
        return hasil

    def cari_bersama(self, pola_a: str, pola_b: str, jendela: int = 400,
                     kecuali: list | None = None) -> HasilCari:
        """Kedua pola muncul berdekatan (<= jendela karakter) dalam satu berkas."""
        hasil = HasilCari(pola=f"{pola_a} ~ {pola_b}")
        ra, rb = re.compile(pola_a, re.I), re.compile(pola_b, re.I)
        for rel, teks in self.dokumen.items():
            if kecuali and any(k in rel for k in kecuali):
                continue
            for m in ra.finditer(teks):
                seg = teks[max(0, m.start() - jendela):m.start() + jendela]
                if rb.search(seg):
                    hasil.ketemu.append(
                        (rel, " ".join(seg[max(0, len(seg)//2 - 110):
                                           len(seg)//2 + 110].split())))
                    break
        return hasil

    def berkas_bernama(self, pola_nama: str) -> list:
        rx = re.compile(pola_nama, re.I)
        return [rel for rel in self.dokumen if rx.search(Path(rel).name)]

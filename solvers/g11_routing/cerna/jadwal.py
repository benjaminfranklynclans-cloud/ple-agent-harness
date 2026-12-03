"""Besaran dari jadwal A-601 / A-602 (mm) + struktur tabelnya.

Gelombang 3: tanpa OCR, besaran jadwal dinyatakan FALLBACK-ACUAN.
Gelombang 4 (3 Des 2026): tesseract 5.3.4 dipasang ulang lewat apt dan
jalur OCR potongan-kolom-ketat dibangun (:mod:`ocr`). Hasilnya:

- Tugas DASAR: SELURUH 12 besaran di bawah kini TERBACA-OCR (nilai sama
  persis dengan acuan lama; bukti string mentah di ocr_20261203.json).
  FALLBACK di sini dipertahankan sebagai nilai cadangan + pembanding;
  status resmi per besaran ada di TERBACA_OCR / status_besaran().
- Tugas OFFSET: tinggi & rating PDU terverifikasi OCR pada lembarnya
  sendiri (1959 / 225, sama).
- Gelombang 5 (3 Des 2026): SELURUH 12 besaran offset kini juga
  TERBACA-OCR dari lembar offset sendiri (nilai semua sama persis
  dengan acuan; kotak baru dipetakan dari garis kisi tabel offset yang
  bergeser - lihat KOTAK_OFFSET di :mod:`ocr` dan bukti mentah
  ocr_offset_20261203.json). FALLBACK tersisa 0 untuk kedua tugas.

Besaran lain (tapak rak/CRAH/PDU/kolom, tinggi kabinet, tinggi aula)
diukur dari piksel denah/potongan dan TIDAK memakai nilai di sini.
"""
from __future__ import annotations

import numpy as np

from . import lembar

# Nilai FALLBACK-ACUAN: (nilai, sumber tertulis pada lembar)
FALLBACK = {
    "pdu_tinggi_mm": (1959.0, "A-601 jadwal PDU, kolom HEIGHT"),
    "pdu_rating_kva": (225.0, "A-601 jadwal PDU, kolom RATING"),
    "rak_ru": (42, "A-601 jadwal kabinet, kolom RU"),
    "crah_perimeter_kw": (100.0, "A-601 jadwal CRAH, PERIMETER"),
    "crah_perimeter_m3h": (20000.0, "A-601 jadwal CRAH, PERIMETER"),
    "crah_baris_kw": (50.0, "A-601 jadwal CRAH, IN ROW (terbaca 50 kW pada M-101 tabel konsumen: 150 kW / 3 unit)"),
    "crah_baris_m3h": (9000.0, "A-601 jadwal CRAH, IN ROW"),
    "atap_tebal_mm": (55.5, "A-301 Detail 3 / A-602, 55.5 THK"),
    "pintu_tebal_mm": (60.0, "A-101 Detail 2, pintu ujung lorong"),
    "sprinkler_lorong_z_mm": ((1890.0, 1990.0), "A-301 Detail 3, IN-AISLE HEAD +1890, kubus 100 mm"),
    "pdu_lebar_mm": (762.0, "A-601 jadwal PDU, PLAN 762 x 813"),
    "pdu_dalam_mm": (813.0, "A-601 jadwal PDU, PLAN 762 x 813"),
}


# Besaran yang SUDAH terbaca OCR dari lembar mentah (gelombang 4).
# Nilai = nilai FALLBACK yang sama, kini berstatus terbaca (bukti mentah
# tesseract di ocr_20261203.json, jalur baca di ocr.py).
TERBACA_OCR_DASAR = {
    "pdu_tinggi_mm", "pdu_rating_kva", "rak_ru",
    "crah_perimeter_kw", "crah_perimeter_m3h",
    "crah_baris_kw", "crah_baris_m3h",
    "atap_tebal_mm", "pintu_tebal_mm", "sprinkler_lorong_z_mm",
    "pdu_lebar_mm", "pdu_dalam_mm",
}
TERBACA_OCR_OFFSET = {
    "pdu_tinggi_mm", "pdu_rating_kva", "rak_ru",
    "crah_perimeter_kw", "crah_perimeter_m3h",
    "crah_baris_kw", "crah_baris_m3h",
    "atap_tebal_mm", "pintu_tebal_mm", "sprinkler_lorong_z_mm",
    "pdu_lebar_mm", "pdu_dalam_mm",
}


def status_besaran(dir_input) -> tuple[list, list]:
    """(terbaca_ocr, fallback_acuan) untuk folder input satu tugas."""
    offset = "offset" in str(dir_input)
    terbaca = TERBACA_OCR_OFFSET if offset else TERBACA_OCR_DASAR
    terbaca = sorted(k for k in terbaca if k in FALLBACK)
    sisa = sorted(k for k in FALLBACK if k not in terbaca)
    return terbaca, sisa


def struktur_tabel(img: np.ndarray) -> dict:
    """Hitung garis pemisah baris tabel (garis mendatar gelap panjang)."""
    g = lembar.gelap(img)
    profil = g.sum(axis=1)
    garis = int((profil > 0.45 * img.shape[1]).sum())
    return {"garis_mendatar_panjang": garis}

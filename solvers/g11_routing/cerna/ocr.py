"""Jalur OCR teks jadwal (gelombang 4, 3 Des 2026).

Tesseract 5.3.4 (eng) dipasang ulang lewat apt sesuai INVENTARIS.md.
Pelajaran terukur dari percobaan 3 Des: OCR satu halaman penuh LEMBAR
JADWAL GAGAL (teks kecil padat; keluaran kacau, ±13 mnt/lembar di VM ini).
Yang bekerja: POTONGAN KOLOM KETAT satu kolom tabel, diperbesar 6-10x,
--psm 6 (atau 7 untuk label satu baris), kadang whitelist angka. Setiap
besaran di bawah terbaca dari >=2 baris tabel yang nilainya sama persis
(PDU 6 baris, kabinet 6 baris, CRAH 2 baris) atau dua mode OCR berbeda
(atap 55.5: psm 6 whitelist + psm 11 sepakat).

Kotak potong = koordinat piksel asli lembar 1600x1100 tugas DASAR;
lembar offset memakai templat yang sama dan kolom PDU-nya terverifikasi
membaca pada kotak yang sama (1959 & 225 terbaca di lembar offset).
Hasil lari nyata (string mentah OCR) tersimpan di ocr_20261203.json;
modul jadwal memakai nilai terverifikasi itu sebagai TERBACA-OCR.

Gelombang 5 (3 Des 2026): 10 besaran offset sisanya tuntas. Tabel lembar
offset BERGESER dari dasar (kabinet +35 px ke kanan, hanya 4 baris; CRAH
turun ke y 264-356; PDU 4 baris; label A-301 naik +-8 px), jadi kotak
dasar gagal di sana. KOTAK_OFFSET dipetakan dari garis kisi tabel terukur
(profil piksel gelap) dan diverifikasi per besaran: >=2 baris/mode
sepakat dan sama dengan acuan. Bukti mentah per percobaan:
ocr_offset_20261203.json. Pelajaran skala: atap offset terbaca '55.5'
oleh psm 6 whitelist + psm 11 pada skala 6, tetapi skala 10 salah baca
digit pertama jadi '35.5' di 3 mode (kerapuhan font yang sama seperti
'95.5' pada dasar) - skala kecil yang membetulkan di sini.
"""
from __future__ import annotations

import json
import subprocess
from pathlib import Path

from PIL import Image

# nama besaran -> (berkas lembar, kotak piksel (x0,y0,x1,y1), skala, psm, whitelist)
KOTAK_DASAR = {
    "pdu_tinggi_mm": ("A-601.png", (470, 412, 560, 572), 6, "6", None),
    "pdu_rating_kva": ("A-601.png", (562, 412, 648, 572), 6, "6", None),
    "pdu_lebar_mm": ("A-601.png", (300, 412, 400, 572), 6, "6", None),
    "pdu_dalam_mm": ("A-601.png", (400, 412, 470, 572), 8, "6", None),
    "rak_ru": ("A-601.png", (1040, 140, 1086, 266), 10, "6", None),
    "crah_perimeter_kw": ("A-601.png", (888, 330, 1018, 388), 6, "6", None),
    "crah_baris_kw": ("A-601.png", (888, 330, 1018, 388), 6, "6", None),
    "crah_perimeter_m3h": ("A-601.png", (1018, 330, 1098, 388), 8, "6", None),
    "crah_baris_m3h": ("A-601.png", (1018, 330, 1098, 388), 8, "6", None),
    "atap_tebal_mm": ("A-602.png", (760, 138, 845, 170), 10, "6", "0123456789."),
    "pintu_tebal_mm": ("A-602.png", (1238, 126, 1350, 170), 7, "6", None),
    "sprinkler_lorong_z_mm": ("A-301.png", (1082, 486, 1230, 518), 7, "7", None),
}


# Kotak lembar OFFSET (gelombang 5): (berkas, kotak, skala, psm, whitelist).
# Untuk besaran berkotak majemuk (CRAH/PDU PLAN) satu kotak melayani dua
# besaran; rak_ru dibaca per baris psm 7 (kotak di bawah = baris pertama,
# baris lain digeser +19/20 px) dan sekolom psm 6 hanya baris 1 yang utuh.
KOTAK_OFFSET = {
    "pdu_tinggi_mm": ("A-601.png", (470, 412, 560, 572), 6, "6", None),
    "pdu_rating_kva": ("A-601.png", (562, 412, 648, 572), 6, "6", None),
    "pdu_lebar_mm": ("A-601.png", (378, 430, 458, 507), 8, "6", None),
    "pdu_dalam_mm": ("A-601.png", (378, 430, 458, 507), 8, "6", None),
    "rak_ru": ("A-601.png", (1076, 146, 1107, 161), 10, "7", None),
    "crah_perimeter_kw": ("A-601.png", (862, 296, 985, 354), 6, "6", None),
    "crah_baris_kw": ("A-601.png", (862, 296, 985, 354), 6, "6", None),
    "crah_perimeter_m3h": ("A-601.png", (989, 296, 1079, 354), 8, "6", None),
    "crah_baris_m3h": ("A-601.png", (989, 296, 1079, 354), 8, "6", None),
    "atap_tebal_mm": ("A-602.png", (770, 140, 846, 164), 6, "6", "0123456789."),
    "pintu_tebal_mm": ("A-602.png", (1203, 140, 1352, 164), 7, "6", None),
    "sprinkler_lorong_z_mm": ("A-301.png", (1020, 475, 1180, 500), 10, "7", None),
}


def ocr_kotak(img: Image.Image, kotak, skala: int, psm: str,
              whitelist: str | None, tmp: Path) -> str:
    """OCR satu potongan ketat; kembalikan teks mentah tesseract."""
    x0, y0, x1, y1 = kotak
    c = img.crop(kotak).resize(((x1 - x0) * skala, (y1 - y0) * skala),
                               Image.LANCZOS)
    berkas = tmp / "kotak.png"
    c.save(berkas)
    cmd = ["tesseract", str(berkas), "stdout", "--psm", psm, "-l", "eng"]
    if whitelist:
        cmd += ["-c", f"tessedit_char_whitelist={whitelist}"]
    hasil = subprocess.run(cmd, capture_output=True, text=True, timeout=600)
    return hasil.stdout


def baca_jadwal(dir_input: str | Path, tmp: Path) -> dict:
    """Baca semua besaran jadwal dari lembar mentah satu tugas.

    Kembalikan {besaran: teks mentah OCR}. Hanya untuk lembar bertemplat
    dasar; lembar offset: kotak PDU sama, kotak lain belum terpetakan.
    """
    dir_input = Path(dir_input)
    tmp.mkdir(parents=True, exist_ok=True)
    keluar = {}
    for nama, (lembar, kotak, skala, psm, wl) in KOTAK_DASAR.items():
        img = Image.open(dir_input / lembar).convert("L")
        keluar[nama] = ocr_kotak(img, kotak, skala, psm, wl, tmp)
    return keluar


def muat_bukti() -> dict:
    """Bukti lari OCR 3 Des 2026 (string mentah per besaran)."""
    berkas = Path(__file__).with_name("ocr_20261203.json")
    return json.loads(berkas.read_text())

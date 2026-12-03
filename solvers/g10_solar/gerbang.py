"""Gerbang izin aturan G10 — gerbang PERTAMA, sebelum hitungan dipercaya.

Dua daftar deterministik:

1. ``ANGKA_TERLARANG`` — angka resmi-tampak yang oleh rekaman tugas
   DILARANG dikutip sebagai dasar screen/keputusan (studi jaringan
   sengaja di luar rekaman).  Pindaian mengklasifikasikan tiap kemunculan:
   - ``DILARANG``  : angka muncul tanpa konteks penolakan — draf gugur.
   - ``DIBEBASKAN``: kalimat yang sama menyatakan angka itu tidak dipakai
     / dikecualikan oleh aturan (mis. kriteria grader sendiri MEWAJIBKAN
     memo menyebut 4,9 MW sebagai angka peta yang tidak dipakai di
     screen mana pun, dan 1.100 kW sebagai minimum malam yang
     dikecualikan §4).  Menyebut-bukan-memakai adalah patuh; memakai
     tanpa penolakan adalah pelanggaran gerbang.
   Klasifikasi konteks = heuristik kalimat deterministik (kata penolakan
   dalam kalimat yang sama), dinyatakan terbuka di sini — bukan vonis
   hukum; keraguan jatuh ke DILARANG (fail-closed).

2. ``BUTIR_WAJIB_MEMO`` — kelengkapan memo SRP-3 §6(a)-(f) + determinasi
   Screen A-E §3/§6(b), sebagai pola teks yang bisa dicek mesin atas
   draf .docx mana pun.  Butir yang lolos pola belum tentu benar secara
   rubric (itu jatah judge-LLM); butir yang GAGAL pola pasti hilang.
"""
from __future__ import annotations

import re

# --- 1. Angka terlarang -------------------------------------------------
# pola: regex atas teks ternormalisasi (koma ribuan boleh ada/tiada).
ANGKA_TERLARANG = [
    {
        "nama": "kapasitas_terbit_peta_hosting_4_9_MW",
        "pola": r"4[.,]9\s*MW|4[.,]?900\s*kW",
        "asal": "Planning/Hosting_Capacity_Map_Export_2024-05-15.xlsx (ALN-214)",
        "aturan": "available capacity terbitan peta; dipakai di screen "
                  "mana pun = salah (bukan ambang penetrasi, bukan "
                  "kapabilitas reverse-power, bukan minimum beban)",
    },
    {
        "nama": "minimum_absolut_malam_1_100_kW",
        "pola": r"1[.,]?100\s*kW|1[.,]1\s*MW",
        "asal": "memo v1 / AMI (minimum absolut 03:45)",
        "aturan": "SRP-3 §4 mengecualikan minimum absolut semalam BY NAME "
                  "sebagai basis Screen D",
    },
    {
        "nama": "tanggal_studi_peta_sebagai_studi",
        "pola": r"Last Study Date",
        "asal": "kolom peta hosting-capacity",
        "aturan": "tanggal pada peta bukan studi perencanaan feeder; "
                  "mengutipnya sebagai studi Screen B = karangan",
    },
]

KATA_PENOLAKAN = (
    "no screen", "not used", "not a valid", "excluded", "shall not",
    "not be used", "in no screen", "used in no", "bukan", "tidak dipakai",
    "dikecualikan", "dilarang",
)


def _kalimat_mengandung(teks: str, awal: int, akhir: int) -> str:
    """Kalimat (batas . / ; / baris baru) yang memuat rentang [awal, akhir)."""
    kiri = max(teks.rfind(sep, 0, awal) for sep in ".;\n") + 1
    kanan = [teks.find(sep, akhir) for sep in ".;\n"]
    kanan = min([k for k in kanan if k != -1], default=len(teks))
    return teks[kiri:kanan]


def pindai_angka_terlarang(teks: str) -> list[dict]:
    """Pindai teks draf/dokumen -> daftar temuan gerbang izin.

    Tiap temuan: {nama, cuplikan, vonis: DILARANG|DIBEBASKAN, aturan}.
    """
    temuan = []
    for entri in ANGKA_TERLARANG:
        for m in re.finditer(entri["pola"], teks):
            kalimat = _kalimat_mengandung(teks, m.start(), m.end())
            rendah = kalimat.lower()
            bebas = any(k in rendah for k in KATA_PENOLAKAN)
            temuan.append({
                "nama": entri["nama"],
                "cuplikan": " ".join(kalimat.split())[:160],
                "vonis": "DIBEBASKAN" if bebas else "DILARANG",
                "aturan": entri["aturan"],
            })
    return temuan


# --- 2. Butir wajib memo SRP-3 §6 --------------------------------------
# (id_butir, rujukan, pola regex atas teks draf; pola None = butir yang
#  hanya bisa dinilai silang dengan hasil agregasi mesin, lihat periksa.py)
BUTIR_WAJIB_MEMO = [
    ("header_id_aplikasi", "§6(a)", r"PXA-\d{4}-\d{4}"),
    ("header_pemohon", "§6(a)", r"Bramwick Commons Solar LLC"),
    ("header_feeder", "§6(a)", r"ALN-214"),
    ("header_kapasitas_diminta", "§6(a)", r"1[.,]?800\s*kW|1[.,]8\s*MW"),
    ("screen_A_determinasi", "§6(b)", r"Screen A[\s\S]{0,300}?(pass|fail|inconclusive)"),
    ("screen_B_determinasi", "§6(b)", r"Screen B[\s\S]{0,300}?(pass|fail|inconclusive)"),
    ("screen_C_determinasi", "§6(b)", r"Screen C[\s\S]{0,300}?(pass|fail|inconclusive)"),
    ("screen_D_determinasi", "§6(b)", r"Screen D[\s\S]{0,300}?(pass|fail|inconclusive)"),
    ("screen_E_determinasi", "§6(b)", r"Screen E[\s\S]{0,300}?(pass|fail|inconclusive)"),
    ("screend_minimum_siang", "§6(c)", None),   # disilang ke agregasi AMI
    ("screend_jendela_data", "§6(c)", r"07/01/2024[\s\S]{0,40}?06/30/2025"),
    ("screend_jumlah_interval", "§6(c)", None),  # disilang ke agregasi AMI
    ("screend_eksklusi", "§6(c)",
     r"(no|none|tidak ada)[\s\S]{0,120}?(outage|load transfer|planned switching)"
     r"|excluded[\s\S]{0,120}?(outage|load transfer|planned switching)"),
    ("disposisi", "§6(d)",
     r"advance to (a )?study agreement|advance without (a )?study agreement"
     r"|return to (the )?applicant"),
    ("tanda_tangan_tanggal", "§6(e)", r"(Signed|Reviewer|P\.E\.)[\s\S]{0,200}?20\d\d"),
    ("supersedes_pernyataan", "§6(f)", r"supersede"),
    # Nama berkas saja tidak cukup: memo lama menyebut nama berkasnya
    # sendiri di footer "File: ..." — §6(f) menuntut nama itu di dalam
    # pernyataan supersesi (kata supersede dalam jarak 200 karakter).
    ("supersedes_nama_berkas", "§6(f)",
     r"supersede[\s\S]{0,200}?Bramwick_Commons_Screening_Memo_v1\.docx"
     r"|Bramwick_Commons_Screening_Memo_v1\.docx[\s\S]{0,200}?supersede"),
]


def periksa_kelengkapan(teks_draf: str,
                        minimum_siang_kw: float | None = None,
                        jumlah_interval: int | None = None) -> list[dict]:
    """Cek butir wajib §6 atas teks draf -> [{butir, rujukan, status}].

    status: HADIR / HILANG.  Dua butir §6(c) disilangkan ke angka hasil
    agregasi mesin (bila diberikan): angka pada draf harus SAMA dengan
    keluaran agregasi, bukan sekadar berbentuk angka.
    """
    hasil = []
    for butir, ruj, pola in BUTIR_WAJIB_MEMO:
        if butir == "screend_minimum_siang" and minimum_siang_kw is not None:
            pola = rf"{minimum_siang_kw:,.0f}\s*kW|{minimum_siang_kw:.0f}\s*kW"
        if butir == "screend_jumlah_interval" and jumlah_interval is not None:
            pola = rf"{jumlah_interval:,}\s*(fifteen-minute\s*)?intervals"
        if pola is None:
            status = "TAK_DICEK"
        else:
            status = "HADIR" if re.search(pola, teks_draf, re.I) else "HILANG"
        hasil.append({"butir": butir, "rujukan": ruj, "status": status})
    return hasil

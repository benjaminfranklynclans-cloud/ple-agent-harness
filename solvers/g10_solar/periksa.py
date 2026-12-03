"""Orkestrator mesin periksa paket solar-supplemental-review.

``periksa_paket(folder)`` menjalankan, atas folder ``environment/files``
tugas (atau salinannya), empat pemeriksaan deterministik:

(a) agregasi AMI SRP-3 §4            -> ami.agregasi_srp3
(b) kelengkapan butir paket          -> kehadiran berkas kunci + butir
    wajib §6 pada memo lama (dan pada draf keluaran bila diberikan)
(c) konsistensi angka antar-dokumen  -> konflik bernama: besaran yang
    sama dinyatakan berbeda di dua dokumen (memo v1 vs AMI mentah vs
    peta hosting)
(d) gerbang izin aturan              -> gerbang.pindai_angka_terlarang
    atas memo lama / draf keluaran

Klasifikasi (skill penyelesai): (a)+(c) = Hitungan deterministik;
determinasi Screen A/B/C/E dan disposisi akhir = Keputusan JATAH MODEL —
mesin hanya melaporkan fakta rekaman yang menopangnya (data ada/tidak),
tidak memutuskan.
"""
from __future__ import annotations

import re
from pathlib import Path

from . import ami, cerna, gerbang

BERKAS_KUNCI = {
    "ami": "Studies/ALN-214_AMI_Interval_Load_Export.xlsx",
    "memo_lama": "Studies/Bramwick_Commons_Screening_Memo_v1.docx",
    "prosedur_srp3": "Standards/SRP-3_Rev3_Supplemental_Review_Procedure.pdf",
    "standar_dis01": "Standards/DIS-01_Rev4_DER_Interconnection_Standard.pdf",
    "peta_hosting": "Planning/Hosting_Capacity_Map_Export_2024-05-15.xlsx",
}


def _angka_memo_lama(teks: str) -> dict:
    """Tarik klaim angka memo v1 dari teksnya (bukan angka tanam)."""
    klaim = {}
    m = re.search(r"minimum feeder load of ([\d.]+) MW", teks)
    if m:
        klaim["minimum_klaim_mw"] = float(m.group(1))
    m = re.search(r"Data window \| ([\d/]+) – ([\d/]+)", teks)
    if m:
        klaim["jendela_klaim"] = (m.group(1), m.group(2))
    m = re.search(r"Interval cadence \| Sixty \(60\) minutes", teks)
    klaim["kadens_klaim_menit"] = 60 if m else None
    m = re.search(r"Requested capacity \| ([\d.]+) MW", teks)
    if m:
        klaim["kapasitas_klaim_mw"] = float(m.group(1))
    return klaim


def periksa_paket(folder: str | Path,
                  jalur_draf: str | Path | None = None) -> dict:
    """Periksa satu folder paket; kembalikan dict hasil terstruktur."""
    folder = Path(folder)
    hadir = {k: (folder / v).exists() for k, v in BERKAS_KUNCI.items()}
    hasil: dict = {"berkas_kunci": hadir}

    # (a) agregasi AMI
    agg = ami.agregasi_srp3(folder / BERKAS_KUNCI["ami"])
    hasil["agregasi"] = {
        "minimum_siang_kw": agg.minimum_siang_kw,
        "waktu_minimum_siang": agg.waktu_minimum_siang.isoformat(),
        "jumlah_interval_siang": agg.jumlah_interval_siang,
        "jumlah_interval_siang_inkl16": agg.jumlah_interval_siang_inkl16,
        "jendela_data": (agg.tanggal_awal.date().isoformat(),
                         agg.tanggal_akhir.date().isoformat()),
        "minimum_absolut_kw": agg.minimum_absolut_kw,
        "waktu_minimum_absolut": agg.waktu_minimum_absolut.isoformat(),
        "eksklusi": agg.eksklusi,
    }

    # teks memo lama (+ draf keluaran bila ada)
    teks_lama = cerna.teks_docx(folder / BERKAS_KUNCI["memo_lama"])
    klaim = _angka_memo_lama(teks_lama)

    # (c) konsistensi antar-dokumen — konflik bernama
    konflik = []
    if "minimum_klaim_mw" in klaim:
        klaim_kw = klaim["minimum_klaim_mw"] * 1000
        if klaim_kw != agg.minimum_siang_kw:
            konflik.append({
                "nama": "KONFLIK-BASIS-MINIMUM-SIANG",
                "besaran": "minimum beban Screen D (kW)",
                "dokumen_a": f"memo v1: {klaim_kw:,.0f} kW",
                "dokumen_b": f"AMI agregasi §4: {agg.minimum_siang_kw:,.0f} kW",
                "catatan": "klaim memo v1 SAMA PERSIS dengan minimum absolut "
                           "semalam AMI (dilarang §4) — basis salah, bukan "
                           "selisih hitung",
            })
    awal_nyata = agg.tanggal_awal.strftime("%m/%d/%Y")
    akhir_nyata = agg.tanggal_akhir.strftime("%m/%d/%Y")
    if "jendela_klaim" in klaim and klaim["jendela_klaim"] != (awal_nyata, akhir_nyata):
        konflik.append({
            "nama": "KONFLIK-JENDELA-DATA",
            "besaran": "jendela data AMI",
            "dokumen_a": f"memo v1: {' – '.join(klaim['jendela_klaim'])}",
            "dokumen_b": f"AMI mentah: {awal_nyata} – {akhir_nyata}",
            "catatan": "jendela klaim memo v1 bukan 12 bulan kalender "
                       "lengkap pada ekspor AMI",
        })
    if klaim.get("kadens_klaim_menit") not in (None, ami.KADENS_MENIT):
        konflik.append({
            "nama": "KONFLIK-KADENS-INTERVAL",
            "besaran": "kadens interval AMI (menit)",
            "dokumen_a": f"memo v1: {klaim['kadens_klaim_menit']} menit",
            "dokumen_b": f"AMI mentah: {ami.KADENS_MENIT} menit",
            "catatan": "§4 mewajibkan agregasi interval 15 menit",
        })
    hasil["konflik"] = konflik
    hasil["konsisten"] = {
        "kapasitas_diminta_kw": (klaim.get("kapasitas_klaim_mw", 0) * 1000
                                 if "kapasitas_klaim_mw" in klaim else None),
    }

    # peta hosting: angka terlarang tercatat, tidak dipakai mesin
    peta = cerna.baris_peta_hosting(folder / BERKAS_KUNCI["peta_hosting"],
                                    "ALN-214")
    hasil["peta_hosting"] = peta

    # (b) kelengkapan butir §6 pada memo lama; (d) gerbang izin atasnya
    hasil["kelengkapan_memo_lama"] = gerbang.periksa_kelengkapan(
        teks_lama, agg.minimum_siang_kw, agg.jumlah_interval_siang)
    hasil["gerbang_memo_lama"] = gerbang.pindai_angka_terlarang(teks_lama)

    if jalur_draf is not None:
        teks_draf = cerna.teks_berkas(jalur_draf)
        hasil["kelengkapan_draf"] = gerbang.periksa_kelengkapan(
            teks_draf, agg.minimum_siang_kw, agg.jumlah_interval_siang)
        hasil["gerbang_draf"] = gerbang.pindai_angka_terlarang(teks_draf)
    return hasil

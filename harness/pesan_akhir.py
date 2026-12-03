"""Templat pesan akhir dokumen penilaian — murni dari report dispatch.

Tidak ada angka karangan: semua angka diambil dari report["angka_kunci"],
semua butir kepatuhan dari report["gerbang_izin"], lokasi dari
report["berkas_tertulis"].
"""
from __future__ import annotations


def susun_pesan_akhir(report: dict) -> str:
    angka = report.get("angka_kunci") or {}
    gerbang = report.get("gerbang_izin") or []
    berkas = report.get("berkas_tertulis") or []
    adapter = report.get("adapter") or "(tidak ada — fallback model)"
    status = report.get("status", "gagal")
    keputusan = {
        "tertulis": "Deliverable deterministik selesai ditulis oleh harness.",
        "sebagian": "Deliverable deterministik tertulis SEBAGIAN oleh harness; "
                    "sisa pekerjaan adalah jatah model (lihat catatan galat).",
        "gagal": "Harness gagal menulis deliverable; pekerjaan jatuh ke "
                 "fallback model sepenuhnya.",
    }.get(status, status)
    baris = [
        "# Dokumen Penilaian — Hasil Harness Deterministik",
        "",
        "## 1. Keputusan",
        f"Tugas: {report.get('tugas_id')} | Golongan: {report.get('golongan')} | "
        f"Adapter: {adapter} | Status: {status}",
        keputusan,
    ]
    if report.get("galat"):
        baris.append(f"Catatan: {report['galat']}")
    baris += ["", "## 2. Metode",
              "Klasifikasi deterministik (id dev_set / pola folder seed / kata "
              "kunci isi), lalu adapter solver golongan terkait dijalankan atas "
              "berkas folder tugas sasaran; tidak ada angka yang dikarang di "
              "luar keluaran solver."]
    baris += ["", "## 3. Angka Kunci"]
    if angka:
        baris += [f"- {k}: {v}" for k, v in angka.items()]
    else:
        baris.append("- (tidak ada angka kunci dari adapter)")
    baris += ["", "## 4. Kepatuhan (gerbang izin terkompilasi)"]
    if gerbang:
        baris += [f"- {g}" for g in gerbang]
    else:
        baris.append("- (tidak ada gerbang terkompilasi untuk golongan ini)")
    baris += ["", "## 5. Lokasi Deliverable"]
    if berkas:
        baris += [f"- {b}" for b in berkas]
    else:
        baris.append("- (tidak ada berkas tertulis)")
    return "\n".join(baris) + "\n"

"""Uji gerbang_unggul benar-benar bekerja di jalur utama dispatch.

Gagal bila modul gerbang hanya ada sebagai pajangan: tugas tanpa adapter
wajib tetap melahirkan memo generik fail-closed + vonis eskalasi di report.
Jalankan: python3 -m harness.uji_dispatch_gerbang  (dari akar repo)
"""
from __future__ import annotations

import tempfile
from pathlib import Path

from .dispatch import jalankan

n = 0


def cek(cond: bool, nama: str) -> None:
    global n
    assert cond, f"GAGAL: {nama}"
    n += 1


with tempfile.TemporaryDirectory() as td:
    akar = Path(td)
    (akar / "instruction.md").write_text("Revisi lembar lanskap.", encoding="utf-8")
    r = jalankan(akar, "landscape-sheet-revision")
    cek("gerbang_unggul" in r, "report memuat gerbang_unggul")
    g = r["gerbang_unggul"]
    cek(g["eskalasi_model"] is True, "tanpa adapter -> eskalasi model diputuskan")
    cek(g["pagu_token_keluaran"] == 1024, "pagu token keluaran terkunci 1024")
    cek(any("memo_generik" in b for b in r["berkas_tertulis"]),
        "memo generik fail-closed tetap lahir")
    memo = akar / "harness_output" / "memo_generik.md"
    cek(memo.exists() and "TIDAK-KONKLUSIF" in memo.read_text(encoding="utf-8"),
        "isi memo generik jujur tidak-konklusif, bukan karangan")
    cek(r["status"] == "sebagian", "status sebagian (deliverable lahir, model tetap perlu)")

print(f"uji_dispatch_gerbang: {n}/{n} LULUS")

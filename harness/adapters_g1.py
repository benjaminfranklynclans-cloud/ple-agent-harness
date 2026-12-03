"""Adapter G1 BARU gelombang 7-D: PAKET PERSIS diafragma.

Berkas BARU (adapters.py/peta.py TIDAK diubah). Daftarkan dengan
memasukkan ADAPTERS_G1 ke dispatch di titik integrasi berikutnya;
peta.py masih menunjuk adapter_g1 lama — perubahan peta adalah
keputusan integrasi koordinator, dicatat di catatan gelombang 7-D.

adapter_g1_baru(ctx) memakai pembangun paket persis
solvers.g1_diaphragm.paket.bangun_paket: submission.zip berisi seluruh
deliverable yang dituntut grader tiap tugas (jadwal xlsx multi-sheet,
DXF, register, calculations.pdf untuk angin, design_basis.md), bukan
lagi zip angka kepala adapter lama. Status "tertulis" bila zip lengkap
(anggota persis per tugas terverifikasi dari zip itu sendiri); angka
kunci + kesenjangan konfigurasi diambil dari laporan_paket.json yang
ditulis pembangun paket di samping zip.
"""
from __future__ import annotations

import json
import zipfile
from pathlib import Path

from .adapters import GERBANG

ANGGOTA_WAJIB = {
    "wind-diaphragm-shear": {
        "lateral_schedule.xlsx", "diaphragm_plan.dxf",
        "constraint_register.xlsx", "calculations.pdf", "design_basis.md",
    },
    "seismic-diaphragm-shear": {
        "design_record.json", "constraint_register.xlsx",
        "seismic_calculations.xlsx", "diaphragm_plan.dxf", "design_basis.md",
    },
    "roof-deck-design": {
        "deck_design.xlsx", "roof_deck_plan.dxf",
        "constraint_register.xlsx", "design_basis.md",
    },
}


def adapter_g1_baru(ctx) -> dict:
    from solvers.g1_diaphragm.paket import bangun_paket

    akar, tmp, tid = ctx["akar"], ctx["tmp"], ctx["tugas_id"]
    if tid not in ANGGOTA_WAJIB:
        raise ValueError(f"adapter_g1_baru: tugas bukan G1 diafragma: {tid}")
    folder = Path(tmp) / "paket"
    zp = bangun_paket(tid, Path(akar), folder)
    with zipfile.ZipFile(zp) as z:
        anggota = set(z.namelist())
    kurang = ANGGOTA_WAJIB[tid] - anggota
    lap_path = folder / "laporan_paket.json"
    lap = json.loads(lap_path.read_text(encoding="utf-8")) if lap_path.exists() else {}
    angka = dict(lap.get("angka") or {})
    if lap.get("kesenjangan"):
        angka["kesenjangan_konfigurasi"] = lap["kesenjangan"]
    rt = ctx["info"]["deliverable"][0]
    if kurang:
        return {"berkas": [(rt, zp)], "angka_kunci": angka,
                "gerbang_izin": GERBANG["G1"], "status": "sebagian",
                "galat": f"anggota zip kurang: {sorted(kurang)}"}
    return {"berkas": [(rt, zp)], "angka_kunci": angka,
            "gerbang_izin": GERBANG["G1"], "status": "tertulis",
            "galat": None}


ADAPTERS_G1 = {
    "wind-diaphragm-shear": adapter_g1_baru,
    "seismic-diaphragm-shear": adapter_g1_baru,
    "roof-deck-design": adapter_g1_baru,
}

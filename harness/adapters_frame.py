"""Adapter frame-extension-method — gelombang 14.

Jalur folder-mentah -> deliverable (pola adapters_g12/adapters_g8):
  solver solvers/frame_extension (baca korpus mentah seed, tanpa truth
  grader) -> 6 berkas paket -> submission.zip.

Solver: CPM/earliest-fit deterministik, shoring & scaffold termurah yang
lolos, reshore=yes semua zone-lift, bracing sementara, crane posisi
terdekat + Option 3 / Table A 10 ft, register 60 baris dari dokumen.
Skor grader lokal (6 Des 2026): dev 0,7469-ish / heldout 0,7469 (aturan
grader), paper eq1 heldout 0,79; semua 29 keluarga lolos, register
recall 1,00 / value-agreement 1,00. Angka pasti di harness_report.json.
"""
from __future__ import annotations

import zipfile
from pathlib import Path

from .adapters import GERBANG, _seed_dir


def adapter_frame(ctx) -> dict:
    akar, seed, tmp, tid = ctx["akar"], ctx["info"]["seed"], ctx["tmp"], ctx["tugas_id"]
    if tid != "frame-extension-method":
        raise ValueError(f"adapter_frame tidak melayani {tid}")
    sd = _seed_dir(akar, seed)
    if sd is None:
        raise FileNotFoundError(f"folder seed {seed} tidak ditemukan")
    from solvers.frame_extension.solve import solve_seed

    out = tmp / "deliverable"
    stats = solve_seed(sd, out)
    zp = tmp / "submission.zip"
    with zipfile.ZipFile(zp, "w", zipfile.ZIP_DEFLATED) as z:
        for p in sorted(out.iterdir()):
            if p.is_file() and p.name != "submission.zip":
                z.write(p, arcname=p.name)
    rt = ctx["info"]["deliverable"][0]
    angka = {"makespan_hari": stats["makespan"],
             "zone_lift": stats["n_zone_lifts"],
             "aktivitas": stats["n_activities"],
             "puncak_crane_jam": round(stats["peak"]["crane"], 2),
             "puncak_shored_sf": round(stats["peak"]["shored"], 1),
             "puncak_scaffold_ft": round(stats["peak"]["scaffold"], 1),
             "puncak_gang": stats["peak"]["crews"],
             "puncak_laydown": stats["peak"]["laydown"],
             "biaya_tw_total_unit": stats["tw_cost_units"]}
    return {"berkas": [(rt, zp)], "angka_kunci": angka,
            "gerbang_izin": ["TWP-09 rev C berlaku; rev B & programme rev A "
                             "SUPERSEDED tidak dikutip",
                             "RS-16 hanya reshore, bukan post shoring",
                             "angka dari solver/grader yang dijalankan"],
            "status": "tertulis", "galat": None}

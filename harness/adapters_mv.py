"""Adapter MV (mv-conveyance-study) — gelombang 14 bagian MV.

Menjalankan solver deterministik solvers/mv_conveyance/solve.py atas korpus
mentah tugas sendiri (RFP Amd 0002, IEDS Rev 3, C-101/E-101 DXF, boring logs,
SUE, tree survey, wage determination Mod 5, quotes) dan mengembalikan
submission.zip berisi conveyance_study.xlsx + conveyance_study_report.md.

Pola mengikuti adapters_g8: adapter hanya menjalankan solver + menyalin
deliverable ke runtime path peta; semua angka berasal dari solver.
"""
from __future__ import annotations

import re
import subprocess
import sys
from pathlib import Path

from .adapters import GERBANG, _seed_dir

# Solver hidup di <work>/solvers (bukan repo/solvers): adapter ini ada di
# repo/harness/, jadi akar kerja = parents[2].
WORK = Path(__file__).resolve().parents[2]
REPO = Path(__file__).resolve().parents[1]
_TPC_RE = re.compile(r"^(C0\d) (\w+) .*TPC=\$([\d,]+\.\d\d) \$([\d,]+\.\d\d)/LF$")


def adapter_mv(ctx) -> dict:
    akar, seed, tmp = ctx["akar"], ctx["info"]["seed"], ctx["tmp"]
    sd = _seed_dir(akar, seed)
    if sd is None:
        raise FileNotFoundError(f"folder seed {seed} tidak ditemukan")
    out = tmp / "mv"
    out.mkdir(parents=True, exist_ok=True)
    import os
    env = dict(os.environ)
    env["PYTHONPATH"] = str(WORK) + (os.pathsep + env["PYTHONPATH"] if env.get("PYTHONPATH") else "")
    proc = subprocess.run(
        [sys.executable, "-m", "solvers.mv_conveyance.solve",
         "--out", str(out), "--corpus", str(sd)],
        cwd=str(WORK), env=env, capture_output=True, text=True, timeout=600)
    if proc.returncode != 0:
        raise RuntimeError(
            f"solver mv_conveyance gagal (rc={proc.returncode}):\n{proc.stdout[-2000:]}\n{proc.stderr[-2000:]}")
    zp = out / "submission.zip"
    if not zp.is_file():
        raise FileNotFoundError(f"solver tidak menulis {zp}")
    angka = {}
    for line in proc.stdout.splitlines():
        m = _TPC_RE.match(line.strip())
        if m:
            angka[f"{m.group(1)}_type"] = m.group(2)
            angka[f"{m.group(1)}_tpc_usd"] = float(m.group(3).replace(",", ""))
            angka[f"{m.group(1)}_cost_per_lf_usd"] = float(m.group(4).replace(",", ""))
    for key in ("bond_rate_pct", "profit_pct", "escalation"):
        m = re.search(rf"{key}\s+([0-9.]+)", proc.stdout)
        if m:
            angka[key] = float(m.group(1))
    rt = ctx["info"]["deliverable"][0]
    return {"berkas": [(rt, zp)], "angka_kunci": angka,
            "gerbang_izin": GERBANG["G8"], "status": "tertulis", "galat": None}

"""Objektif PCW (cooling-water-flush-plan) — replika fungsi skor grader asli.

Bedah putaran 2 (8 Des 2026) atas grader tugas:
  tasks-dev/tasks/cooling-water-flush-plan/tests/corrino/
  mechanical_task5_pcw_flush_mop/grading/verification/grader.py

Rumus skor (grader.py baris pertama docstring + _grade_circuit agregat):
  per sirkuit:  score = 0.10 * p^2 + 0.60 * G * O + 0.30 * A * O
    p = fraksi 24 keluarga (H01..H20 + S21..S24) yang lolos
    G = 1 bila semua 20 keluarga HARD lolos, else 0
    A = 1 bila semua 24 keluarga lolos, else 0
    O = min(1, cost_bound_usd[cid] / cost_recomputed_usd[cid])   (hanya bila G=1;
        O = 0 bila register kehilangan ikatan hard)
  skor tugas = rata-rata score sirkuit pada split yang dinilai.
  Split (grading/data/splits.json + instance.json "splits"):
    dev     = [C1, C2]
    heldout = [C3, C4, C5, C6, C7, C8]
  Bila semua keluarga lolos (p=1, G=A=1): score = 0.10 + 0.90 * O persis.

cost_recomputed BUKAN angka laporan solver: grader menghitung ulang dari
keputusan yang diajukan (aliran, passes, rute, jadwal) lewat model majunya:
  recompute_cost = recompute_circuit (volume per tahap: HYDRO vf;
    INITIAL_FLUSH nf*vf; CHEM_CLEAN vf; DRAIN_RINSE air (nr-cascade)*vf,
    buang (nr-1)*vf-donated; PASSIVATE/HOLD 0; FINAL_FILL RETAIN vs-vf)
  + water_cost (meteran sampai alokasi harian — amendemen water_by_day
    menimpa — sisanya truk; dicampur lalu dibagi proporsional ke sirkuit)
  + sewer $9,4/kgal / haul $168/kgal atas volume buang per rute
  + recompute_chem_cost (charge wajib sirkuit pada ppm minimum pita yang
    dideklarasikan, basis volume SISTEM, paket utuh; produk per peran dari
    korpus — tidak membaca basis/kuantitas deklarasi)
  + resource_ledger: skid ditagih per (unit, hari kalender 24 jam) yang
    disentuh jadwal, kru per (kru, shift 12 jam) yang disentuh; tiap
    periode dibagi ke sirkuit menurut jam pegang/jam hadir
    (pumping_hours: CHEM_CLEAN max(24 jam, vf/q) — lantai keras;
    tahap lain volume/(q*60) + recirc).
  Batas (bound.json): cost_bound_usd per sirkuit dari LP dual grader.

Modul ini mengimpor grader ASLI langsung (bukan meniru ulang) supaya angka
yang dipakai pencarian lokal identik dengan angka penilaian.
"""
from __future__ import annotations

import importlib.util
import json
import os
import sys
from pathlib import Path

_GRADER_DIR = (Path(__file__).resolve().parents[2]
               / "tasks-dev" / "tasks" / "cooling-water-flush-plan" / "tests"
               / "corrino" / "mechanical_task5_pcw_flush_mop" / "grading"
               / "verification")


def muat_grader(grader_dir: Path | None = None):
    """Impor modul grader asli dari folder verification tugas."""
    d = Path(grader_dir) if grader_dir else _GRADER_DIR
    if str(d) not in sys.path:
        sys.path.insert(0, str(d))
    import grader  # noqa: WPS433 (impor dinamis memang disengaja)
    return grader


def muat_data(grader_dir: Path | None = None):
    """(instance sesudah amendemen, bound) dari grading/data grader."""
    g = muat_grader(grader_dir)
    gd = (Path(grader_dir) if grader_dir else _GRADER_DIR).parent / "data"
    inst = g.apply_amendments(json.loads((gd / "instance.json").read_text()))
    bound = json.loads((gd / "bound.json").read_text())
    return inst, bound


def nilai_zip(zip_path, split: str | None = "dev", grader_dir=None) -> dict:
    """Skor grader ASLI atas berkas zip kandidat untuk satu split.

    split="dev" menilai sirkuit dev; split lain/None menilai heldout
    (persis semantik run_grade.py: MECH_PCW_FLUSH_SPLIT=dev -> dev)."""
    g = muat_grader(grader_dir)
    return g.grade(Path(zip_path), "dev" if split == "dev" else None)


def biaya_dan_skor(rows_flush, rows_chem, rows_accept, rows_sched,
                   resources: dict, mop: str, grader_dir=None) -> dict:
    """Recompute grader atas baris-baris paket (hasil parse_csv grader).

    Kembali {per_sirkuit: {cid: {cost, bound, O, skor_proxy}}, total_usd,
    profile, ledger} — skor_proxy = 0.10 + 0.90*O, sah hanya bila paket
    lolos semua keluarga (verifikasi akhir tetap grade() penuh)."""
    g = muat_grader(grader_dir)
    inst, bound = muat_data(grader_dir)
    plan = g.Plan(rows_flush, rows_chem, rows_accept, rows_sched,
                  resources, mop, inst)
    costs = g.recompute_cost(plan, inst)
    per = {}
    for cid in inst["order"]:
        act = costs["circuits"][cid]["cost"]["total_usd"]
        b = bound["circuits"][cid]["cost_bound_usd"]
        o = min(1.0, b / max(act, 1.0))
        per[cid] = {"cost_usd": act, "cost_bound_usd": b, "O": o,
                    "skor_proxy": 0.10 + 0.90 * o}
    return {"per_sirkuit": per, "total_usd": costs["total_usd"],
            "profile": costs["profile"], "ledger": costs["ledger"]}


def skor_proxy_split(hasil: dict, split: str, inst: dict) -> float:
    """Rata-rata skor_proxy sirkuit pada split ('dev' / 'heldout')."""
    cids = inst["splits"][split]
    return sum(hasil["per_sirkuit"][c]["skor_proxy"] for c in cids) / len(cids)

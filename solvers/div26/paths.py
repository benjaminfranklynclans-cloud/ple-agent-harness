"""Penemuan jalur masukan Div26 (master .SEC + kode grader asli).

Semua jalur bisa ditimpa lewat argumen fungsi atau variabel lingkungan;
bawaan dicari dengan menelusuri leluhur berkas ini sampai ketemu
``tasks-dev/tasks/division-26-specifications`` — jadi modul bekerja baik dari
``repo/solvers/div26/`` maupun dari cermin ``solvers/div26/``.
"""
from __future__ import annotations

import os
from pathlib import Path

TASK_REL = Path("tasks-dev/tasks/division-26-specifications")
SEC_REL = Path(
    "environment/filesystem/final_batch4__electrical_task8_electrical_specs__blind"
    "/20_guide_specifications/UFGS_Division_26_SpecsIntact"
)
GRADING_REL = Path("tests/corrino/electrical_task8_electrical_specs")


def find_task_root(explicit: str | Path | None = None) -> Path:
    """Kembalikan direktori tugas division-26-specifications."""
    if explicit:
        p = Path(explicit)
        if (p / "environment").exists() or (p / "tests").exists():
            return p
        raise FileNotFoundError(f"task root tidak ditemukan: {explicit}")
    env = os.environ.get("DIV26_TASK_ROOT")
    if env:
        return find_task_root(env)
    for parent in Path(__file__).resolve().parents:
        cand = parent / TASK_REL
        if (cand / "environment").exists() and (cand / "tests").exists():
            return cand
    raise FileNotFoundError(
        "task root division-26-specifications tidak ditemukan; "
        "set DIV26_TASK_ROOT atau teruskan argumen eksplisit"
    )


def default_sec_dir(task_root: str | Path | None = None) -> Path:
    return find_task_root(task_root) / SEC_REL


def default_grading_root(task_root: str | Path | None = None) -> Path:
    return find_task_root(task_root) / GRADING_REL


def default_workbook() -> Path | None:
    """Workbook gelombang 15 (Register 17/17) bila ada di lokasi kerja.

    Workbook BUKAN bagian repo (dihasilkan pipa gelombang 15); pemanggil
    wajib memasok jalurnya. Bawaan ini hanya kemudahan lokal.
    """
    env = os.environ.get("DIV26_WORKBOOK")
    if env:
        return Path(env)
    cand = (
        Path.home() / "workspace/agent-harness-ple/hitung/g19-porting/wb/design_basis.xlsx"
    )
    return cand if cand.exists() else None

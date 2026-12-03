"""Penunjuk berkas masukan NYATA ketiga tugas G13 (snapshot firma CFDME).

Snapshot fire-solve-convergence dan les-mesh-resolution identik byte-per-byte
(terverifikasi diff bersih di profil tugas) — digest dibaca sekali dari snapshot
fire-solve. Snapshot fire-test-validation-memo adalah subset firma yang sama
dengan folder bernama `filesystem/` (bukan `files/`).
"""
from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]          # agent-harness-ple/
TASKS = ROOT / "tasks-dev" / "tasks"

FS_SOLVE = TASKS / "fire-solve-convergence" / "environment" / "files"
FS_VALIDASI = (TASKS / "fire-test-validation-memo" / "environment"
               / "filesystem")
PROYEK = "Projects/CFDME-2025-041_Ocotillo_WUI"

BERKAS = {
    # fire-test-validation-memo
    "laporan_uji_pdf": FS_VALIDASI / PROYEK / "Validation/RedButte_E119_test_report_20250924.pdf",
    "hasil_sim_csv": FS_VALIDASI / PROYEK / "Validation/E119_companion_sim_results.csv",
    "data_bianca_csv": FS_VALIDASI / PROYEK / "Validation/burn_data_original_vs_revised.csv",
    "prosedur_validasi_pdf": FS_VALIDASI / "Firm/QA/CFDME_Validation_Procedure_rev2.pdf",
    # fire-solve-convergence
    "log_attempt3": FS_SOLVE / PROYEK / "Case/logs/log.solve_20251009_attempt3.txt",
    "controldict_terkirim": FS_VALIDASI / PROYEK / "Case/system/controlDict",
    "controldict_acuan": FS_SOLVE / "Firm/Standards/Reference_Cases/fireFoam_transient_controlDict.txt",
    "studi_3grid": FS_SOLVE / PROYEK / "Case/verification/three_grid_study_outputs.txt",
    "standar_modeling_pdf": FS_SOLVE / "Firm/Standards/CFDME_Modeling_Standards_Fire_rev4.pdf",
    # les-mesh-resolution memakai studi_3grid yang sama (snapshot identik)
}


def teks_pdf(path: Path) -> str:
    """Ekstrak teks PDF dengan pdfplumber (jalur C8); gagal = pengecualian keras."""
    import pdfplumber

    with pdfplumber.open(path) as pdf:
        return "\n".join((p.extract_text() or "") for p in pdf.pages)

"""Builder deterministik spesifikasi Div26 (UFGS) — gelombang 19.

Render master .SEC (TAI-aware, ENG) -> terapkan tabel keputusan per section
(DATA di ``keputusan/``) -> bangun .docx -> nilai dengan grader asli.

Pemakaian cepat (dari root repo)::

    from solvers.div26 import bangun_docx, grade_docx

    docx = bangun_docx("26 05 73")          # Path("26 05 73.docx")
    rec = grade_docx(docx, "26 05 73", "design_basis.xlsx")  # in-memory, grader asli

Section baru: tambah ``keputusan/<section>.py`` (lihat ``keputusan/26_05_73.py``
sebagai contoh + ``mesin_keputusan.py`` untuk skema operasi), lalu panggil
``bangun_docx("<section>")`` — renderer/builder/grade tidak berubah.
"""
from .bangun_docx import bangun_docx, build_docx, build_paras, build_submission_zip
from .bracket import find_brackets, has_bracket_or_blank, strip_brackets
from .grade_loop import grade_docx, grade_paras, load_grading, run_grade_zip
from .mesin_keputusan import KeputusanError, apply_keputusan, load_keputusan
from .render_sec import SECTIONS, render

__all__ = [
    "SECTIONS", "render", "strip_brackets", "find_brackets", "has_bracket_or_blank",
    "KeputusanError", "apply_keputusan", "load_keputusan",
    "bangun_docx", "build_docx", "build_paras", "build_submission_zip",
    "grade_docx", "grade_paras", "load_grading", "run_grade_zip",
]

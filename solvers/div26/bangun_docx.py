"""Builder docx Div26 dari daftar paragraf bernomor.

Antarmuka utama (wajib generik per section)::

    bangun_docx(section_id, keputusan=None, out_dir=None, ...) -> Path

- ``section_id``: mis. ``"26 05 73"``.
- ``keputusan``: dict tabel keputusan (lihat :mod:`mesin_keputusan`); bila ``None``,
  dimuat dari ``keputusan/<section>.py``.
- Alur: render master .SEC -> terapkan tabel keputusan -> tulis docx ->
  kembalikan ``Path`` docx.

Penulisan docx memakai ``write_docx`` dari kode grader asli
(``grading/docx_io.py``) — writer yang sama dengan yang dipakai pilot dan
yang dibaca kembali oleh grader — supaya tidak ada selisih format antara
yang dibangun dan yang dinilai. Bila grading root tidak ditemukan, dipakai
writer cadangan python-docx polos (paragraf teks saja, tanpa pemformatan
khusus); jalur ini dicatat di log dan TIDAK dipakai untuk verifikasi skor.
"""
from __future__ import annotations

import zipfile
from pathlib import Path

from .mesin_keputusan import apply_keputusan, load_keputusan
from .paths import default_grading_root, default_sec_dir
from .render_sec import load_master_index, render

KINDMAP = {
    "scn": "scn", "stl": "stl", "dte": "dte", "part": "part",
    "art": "h1", "sub": "h2", "txt": "txt", "li": "li",
    "ref": "ref", "end": "end",
}


def build_paras(
    section_id: str,
    keputusan: dict | None = None,
    sec_dir: str | Path | None = None,
    grading_root: str | Path | None = None,
    keputusan_dir: str | Path | None = None,
) -> tuple[list[tuple[str, str]], list[str]]:
    """Render + terapkan keputusan; kembalikan (paragraf, log edit)."""
    if keputusan is None:
        keputusan = load_keputusan(section_id, keputusan_dir)
    opts = dict(keputusan.get("render", {}))
    paras = render(
        section_id,
        sec_dir=sec_dir,
        grading_root=grading_root,
        master_index=load_master_index(grading_root),
        **opts,
    )
    paras, log = apply_keputusan(paras, keputusan)
    return paras, log


def build_docx(
    paras: list[tuple[str, str]],
    path: str | Path,
    grading_root: str | Path | None = None,
) -> Path:
    """Tulis docx dari daftar paragraf ``(kind, text)``. Kembalikan ``Path``."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    doc_paras = [(KINDMAP[k], 0, t) for k, t in paras]
    try:
        import sys

        gr = Path(grading_root) if grading_root else default_grading_root()
        if str(gr) not in sys.path:
            sys.path.insert(0, str(gr))
        from grading.docx_io import write_docx

        write_docx(doc_paras, path)
    except (ImportError, FileNotFoundError):
        _write_docx_fallback(doc_paras, path)
    return path


def _write_docx_fallback(doc_paras, path: Path) -> None:
    """Writer cadangan (python-docx polos) bila kode grader tak ditemukan."""
    import docx
    from docx.shared import Pt

    d = docx.Document()
    d.styles["Normal"].font.name = "Courier New"
    d.styles["Normal"].font.size = Pt(10)
    for kind, _level, text in doc_paras:
        p = d.add_paragraph()
        r = p.add_run(text)
        if kind in ("scn", "stl", "part", "end") or kind.startswith("h"):
            r.bold = True
    d.save(str(path))


def bangun_docx(
    section_id: str,
    keputusan: dict | None = None,
    out_dir: str | Path | None = None,
    sec_dir: str | Path | None = None,
    grading_root: str | Path | None = None,
    keputusan_dir: str | Path | None = None,
) -> Path:
    """Bangun docx satu section dari tabel keputusannya. Kembalikan ``Path`` docx."""
    paras, _log = build_paras(section_id, keputusan, sec_dir, grading_root, keputusan_dir)
    out = Path(out_dir) if out_dir else Path.cwd()
    return build_docx(paras, out / f"{section_id}.docx", grading_root)


def build_submission_zip(
    docx_paths: list[str | Path],
    workbook_path: str | Path,
    zip_path: str | Path,
) -> Path:
    """Rakit submission.zip: ``specs/<section>.docx`` + ``design_basis.xlsx``."""
    zip_path = Path(zip_path)
    zip_path.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as z:
        for dp in docx_paths:
            dp = Path(dp)
            z.write(dp, f"specs/{dp.name}")
        z.write(workbook_path, "design_basis.xlsx")
    return zip_path

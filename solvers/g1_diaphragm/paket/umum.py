"""Alat umum pembangun paket G1: jembatan rakit, zip, DXF, register."""
from __future__ import annotations

import zipfile
from pathlib import Path

from ..cerna import rakit


def siapkan_rakit(akar_tugas: Path, tugas_id: str, tmp: Path):
    """Arahkan rakit.TASKS supaya folder_mentah menunjuk akar yang diberikan.

    akar_tugas boleh: (a) folder tugas (…/tasks/<id>), (b) folder blind
    (…/environment/filesystem/<…blind>), (c) folder tasks/ itu sendiri.
    Mengembalikan nilai rakit.TASKS lama untuk dipulihkan pemanggil.
    """
    lama = rakit.TASKS
    akar = Path(akar_tugas)
    if (akar / "environment" / "filesystem").is_dir():
        # akar adalah folder tugas itu sendiri. Nama akar BEBAS (di
        # staging presolve namanya acak dari mkdtemp) — akar.parent TIDAK
        # bisa dipakai (bug gelombang 8: rakit mencari
        # <parent>/<tugas_id>/environment/... yang tidak ada, dispatch
        # G1 gagal "folder blind: []"). Bangun struktur bayangan bersymlink
        # <tmp>/tasks/<tugas_id> -> akar, sama seperti cabang folder blind.
        bayang = Path(tmp) / "tasks"
        bayang.mkdir(parents=True, exist_ok=True)
        taut = bayang / tugas_id
        if not taut.exists():
            taut.symlink_to(akar, target_is_directory=True)
        rakit.TASKS = bayang
    elif (akar / tugas_id / "environment" / "filesystem").is_dir():
        rakit.TASKS = akar
    else:  # folder blind langsung: buat struktur bayangan bersymlink
        bayang = Path(tmp) / "tasks" / tugas_id / "environment" / "filesystem"
        bayang.mkdir(parents=True, exist_ok=True)
        taut = bayang / akar.name
        if not taut.exists():
            taut.symlink_to(akar, target_is_directory=True)
        rakit.TASKS = Path(tmp) / "tasks"
    return lama


def folder_blind(akar_tugas: Path, tugas_id: str) -> Path:
    akar = Path(akar_tugas)
    if (akar / "project").is_dir():
        return akar
    base = akar / "environment" / "filesystem"
    if not base.is_dir():
        base = akar / tugas_id / "environment" / "filesystem"
    hits = [p for p in base.glob("*blind") if p.is_dir()]
    if len(hits) != 1:
        raise FileNotFoundError(f"folder blind {tugas_id}: {hits}")
    return hits[0]


def zip_paket(folder: Path, tujuan: Path) -> Path:
    with zipfile.ZipFile(tujuan, "w", zipfile.ZIP_DEFLATED) as z:
        for p in sorted(Path(folder).iterdir()):
            if p.is_file() and p.name not in (tujuan.name, "laporan_paket.json"):
                z.write(p, arcname=p.name)
    return tujuan


def dxf_baru(layers: list[str]):
    import ezdxf
    doc = ezdxf.new("R2010")
    for lay in layers:
        if lay not in doc.layers:
            doc.layers.add(lay)
    return doc


def dxf_simpan(doc, path) -> None:
    doc.saveas(str(path))


def tulis_register_xlsx(rows: list[dict], path, sheet: str = "Register",
                        kolom: tuple = ("document", "clause", "requirement", "value",
                                        "units", "items")) -> None:
    """rows: dict dengan kunci kolom; kolom yang tidak dipakai tugas diabaikan."""
    from openpyxl import Workbook
    wb = Workbook()
    ws = wb.active
    ws.title = sheet
    ws.append(list(kolom))
    for r in rows:
        ws.append([r.get(k, "") for k in kolom])
    wb.save(str(path))

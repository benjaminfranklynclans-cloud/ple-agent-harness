"""Pembangun PAKET PERSIS golongan G1 (gelombang 7-D).

bangun_paket(tugas_id, akar_tugas, folder_keluaran) -> dict:
merakit submission.zip persis format grader untuk wind-diaphragm-shear,
seismic-diaphragm-shear, dan roof-deck-design dari rantai cerna -> solver
yang ada. akar_tugas boleh folder tugas tasks-dev, folder tasks/, atau
folder blind tugas itu sendiri. Semua angka dari solver; konfigurasi
grader (split/bound) TIDAK dibaca — desain diturunkan dari katalog dan
kriteria di berkas environment tugas sendiri lewat pencarian solver.
"""
from __future__ import annotations

from pathlib import Path

from . import roof as _roof
from . import seismic as _seismic
from . import umum as _umum
from . import wind as _wind

_PEMBANGUN = {
    "wind-diaphragm-shear": _wind.bangun,
    "seismic-diaphragm-shear": _seismic.bangun,
    "roof-deck-design": _roof.bangun,
}


def bangun_paket(tugas_id: str, akar_tugas, folder_keluaran) -> Path:
    """Bangun submission.zip untuk tugas_id; kembalikan path zip-nya."""
    if tugas_id not in _PEMBANGUN:
        raise ValueError(f"tugas bukan G1 diafragma: {tugas_id}")
    folder = Path(folder_keluaran)
    folder.mkdir(parents=True, exist_ok=True)
    hasil = _PEMBANGUN[tugas_id](folder, Path(akar_tugas), tugas_id)
    zp = _umum.zip_paket(folder, folder / "submission.zip")
    # laporan sisi (bukan anggota zip): angka kunci + kesenjangan konfigurasi
    import json
    (folder / "laporan_paket.json").write_text(
        json.dumps({"tugas": tugas_id, **hasil}, indent=1, default=str), encoding="utf-8")
    return zp

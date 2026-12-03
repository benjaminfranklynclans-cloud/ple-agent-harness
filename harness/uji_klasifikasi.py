"""Uji klasifikasi atas 29 folder tasks-dev — bisa dijalankan ulang.

  PYTHONPATH=<repo> <venv>/bin/python -m harness.uji_klasifikasi <tasks-dev/tasks>

Tiga mode per tugas: (a) id — folder = folder tugas; (b) folder — folder =
folder seed di environment (bila ada) + instruction kosong; (c) isi —
instruction nyata, folder generik, berkas kosong.
Target: mode id 29/29; mode folder & isi dilaporkan apa adanya.
"""
from __future__ import annotations

import sys
from pathlib import Path

from .klasifikasi import ID_GOLONGAN, klasifikasikan


def main() -> int:
    akar = Path(sys.argv[1])
    n_id = n_folder = n_isi = 0
    punya_seed = 0
    gagal = []
    for tid, gol_want in ID_GOLONGAN.items():
        tdir = akar / tid
        instr = (tdir / "instruction.md").read_text(errors="replace")
        berkas = [str(p.relative_to(tdir)) for p in tdir.rglob("*") if p.is_file()]
        k = klasifikasikan(instr, berkas, str(tdir))
        ok = k["golongan"] == gol_want and k["tugas_id"] == tid and k["cara"] == "id"
        n_id += ok
        if not ok:
            gagal.append((tid, "id", k))
        # mode folder: folder seed
        seeds = [p for p in (tdir / "environment").rglob("*__*") if p.is_dir()] \
            if (tdir / "environment").is_dir() else []
        if seeds:
            punya_seed += 1
            k2 = klasifikasikan("", [], str(seeds[0]))
            ok2 = k2["golongan"] == gol_want
            n_folder += ok2
            if not ok2:
                gagal.append((tid, "folder", k2))
        # mode isi
        k3 = klasifikasikan(instr, [], "/tmp/tugas-generik")
        ok3 = k3["golongan"] == gol_want
        n_isi += ok3
        if not ok3:
            gagal.append((tid, "isi", k3))
    print(f"mode id    : {n_id}/29")
    print(f"mode folder: {n_folder}/{punya_seed} (tugas ber-seed __)")
    print(f"mode isi   : {n_isi}/29")
    for tid, mode, k in gagal:
        print(f"  GAGAL {mode} {tid}: dapat {k['golongan']} ({k['alasan']})")
    return 0 if n_id == 29 else 1


if __name__ == "__main__":
    raise SystemExit(main())

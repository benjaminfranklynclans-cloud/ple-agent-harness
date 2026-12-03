"""CLI solver G6: folder tugas -> model.ifc + laporan marjin internal.

Pemakaian:
  python -m g6_ifc.jalankan <folder_tugas> <berkas_keluaran.ifc>

folder_tugas berisi agent_view.json dan docs/ifc_contract.md.
Mencetak ringkasan marjin pemeriksa internal sebagai JSON (angka dari
kode, satuan SI dinyatakan di nama kunci).
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

from . import masukan, tata_letak, tulis_ifc


def main(argv: list[str]) -> int:
    folder = Path(argv[1])
    tujuan = Path(argv[2])
    m = masukan.baca(folder)
    tl = tata_letak.bangun(m)
    cek = tata_letak.periksa(tl, m)
    tulis_ifc.tulis(tl, m, tujuan)
    print(json.dumps({"keluaran": str(tujuan), "cek_internal": cek}, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))

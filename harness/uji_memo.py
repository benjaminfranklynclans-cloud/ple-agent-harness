"""Uji generator memo .docx rubric (gelombang 16).

Menjalankan keenam pembangun memo lawan dataset dev, lalu menegaskan:
(1) berkas .docx terbaca ulang lewat python-docx (round-trip),
(2) kelengkapan lawan daftar periksa rubric = 100% bobot,
(3) nama berkas persis seperti criteria.json output_dependencies.

Jalan:  PYTHONPATH=<akar-agent>:<akar-agent>/repo \
         <akar-agent>/venv-solver/bin/python repo/harness/uji_memo.py
Keluar 0 bila semua lolos.
"""
import sys
import tempfile
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
AKAR = REPO.parent
for p in (str(AKAR), str(REPO)):
    if p not in sys.path:
        sys.path.insert(0, p)

from harness import memo_docx  # noqa: E402


def main() -> int:
    tugas_dev = AKAR / "tasks-dev" / "tasks"
    gagal = 0
    with tempfile.TemporaryDirectory(prefix="uji-memo-") as tmp:
        for tugas_id in memo_docx.PEMBANGUN:
            akar_tugas = tugas_dev / tugas_id
            keluar = Path(tmp) / tugas_id
            keluar.mkdir(parents=True, exist_ok=True)
            try:
                path, angka = memo_docx.bangun(
                    tugas_id, akar_tugas,
                    keluar / memo_docx.NAMA_MEMO[tugas_id])
            except Exception as exc:  # noqa: BLE001
                print(f"FAIL {tugas_id}: bangun gagal: {exc!r}")
                gagal += 1
                continue
            nama_harap = memo_docx.NAMA_MEMO[tugas_id]
            ok_nama = path.name == nama_harap
            teks = memo_docx.teks_docx(path)
            hasil = memo_docx.periksa_kelengkapan(tugas_id, path)
            ok = ok_nama and len(teks) > 1000 and hasil["persen_bobot"] == 100.0
            status = "OK  " if ok else "FAIL"
            print(f"{status} {tugas_id}: {path.name} "
                  f"round-trip {len(teks)} karakter, "
                  f"kelengkapan {hasil['kriteria_lolos']}/"
                  f"{hasil['kriteria_total']} kriteria, "
                  f"{hasil['persen_bobot']:.1f}% bobot")
            if not ok_nama:
                print(f"     nama berkas salah: {path.name} != {nama_harap}")
                gagal += 1
            if hasil["persen_bobot"] != 100.0:
                for r in hasil["rincian"]:
                    if not r["lolos"]:
                        print(f"     kriteria {r['index']} hilang: "
                              f"{r['frasa_hilang']}")
                gagal += 1
    print("SEMUA LULUS" if gagal == 0 else f"{gagal} KEGAGALAN")
    return 1 if gagal else 0


if __name__ == "__main__":
    raise SystemExit(main())

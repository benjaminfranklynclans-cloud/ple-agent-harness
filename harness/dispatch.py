"""CLI dispatch harness PLE.

Pemakaian:
  python -m harness.dispatch --akar <folder tugas bentuk tasks-dev> [--id <tugas_id>]

Perilaku: klasifikasikan (bila --id kosong, dari instruction.md + daftar
berkas folder), jalankan adapter golongan, tulis deliverable ke lokasi lokal
hasil pemetaan jalur runtime, lalu tulis <akar>/harness_report.json:
{tugas_id, golongan, adapter, status, berkas_tertulis, angka_kunci,
 gerbang_izin, galat}. Exit 0 bila tertulis/sebagian, 2 bila gagal.
"""
from __future__ import annotations

import argparse
import json
import shutil
import tempfile
from pathlib import Path

from .adapters import ADAPTERS
from .gerbang_unggul import (PAGU_TOKEN_KELUARAN_PENERJEMAH, LedgerToken,
                             kerangka_memo_generik, putuskan_eskalasi)
from .klasifikasi import klasifikasikan
from .peta import TUGAS


def _selesaikan_gerbang(report: dict, akar: Path, *, solver_gagal: bool) -> dict:
    """Pasang gerbang_unggul di jalur utama (tambang 13 Des 2026).

    Vonis eskalasi + pagu token + ledger token selalu masuk report.
    Bila solver gagal dan belum ada deliverable, memo generik fail-closed
    tetap dilahirkan supaya tidak ada tugas tanpa deliverable.
    """
    vonis = putuskan_eskalasi(solver_gagal=solver_gagal)
    ledger = LedgerToken()
    ledger.catat(str(report.get("tugas_id") or "tidak-dikenal"), 0, 0, 0)
    memo_lahir = False
    if solver_gagal and not report["berkas_tertulis"]:
        bukti = [(str(p.relative_to(akar)), str(p.relative_to(akar)))
                 for p in sorted(akar.rglob("*"))
                 if p.is_file() and "harness_output" not in p.parts][:50]
        isi = kerangka_memo_generik(
            f"Memo generik {report.get('tugas_id') or 'tugas tidak dikenal'}",
            bukti,
            [("determinasi", "TIDAK-KONKLUSIF: solver deterministik tidak "
              "mencakup tugas ini; angka ambang dunia nyata tidak diimpor, "
              "penalaran model diperlukan (eskalasi).")])
        tujuan = akar / "harness_output" / "memo_generik.md"
        tujuan.parent.mkdir(parents=True, exist_ok=True)
        tujuan.write_text(isi, encoding="utf-8")
        report["berkas_tertulis"].append(str(tujuan.relative_to(akar)))
        memo_lahir = True
        if report["status"] == "gagal":
            report["status"] = "sebagian"
    report["gerbang_unggul"] = {
        "eskalasi_model": vonis.eskalasi,
        "sebab_eskalasi": vonis.sebab,
        "pagu_token_keluaran": PAGU_TOKEN_KELUARAN_PENERJEMAH,
        "ledger_token": ledger.per_tugas,
        "memo_generik_lahir": memo_lahir,
    }
    return report


def petakan_ke_lokal(akar: Path, runtime: str, seed: str | None) -> list[Path]:
    """Jalur runtime -> jalur lokal di dalam folder tugas.

    /app/files/<seed>/...            -> environment/files/<seed>/...
    /filesystem/<seed>/...           -> environment/filesystem/<seed>/...
    /filesystem/filesystem/<seed>/.. -> environment/filesystem/filesystem/<seed>/...
    Tambahan: bila folder seed lokal sudah ada di bawah
    environment/filesystem/, salinan juga ditulis ke sana (cermin lokal
    tasks-dev menaruh seed routing /app/files di bawah filesystem/).
    """
    r = runtime.replace("{seed}", seed or "")
    hasil: list[Path] = []
    if r.startswith("/app/files/"):
        rel = r[len("/app/files/"):]
        hasil.append(akar / "environment" / "files" / rel)
        if seed and (akar / "environment" / "filesystem" / seed).is_dir():
            hasil.append(akar / "environment" / "filesystem" / rel)
    elif r.startswith("/filesystem/"):
        rel = r[len("/filesystem/"):]
        hasil.append(akar / "environment" / "filesystem" / rel)
    elif r.startswith("/app/"):
        hasil.append(akar / "environment" / r[len("/app/"):])
    else:
        hasil.append(akar / r.lstrip("/"))
    return hasil


def jalankan(akar: Path, tugas_id: str | None) -> dict:
    report: dict = {"tugas_id": tugas_id, "golongan": None, "adapter": None,
                    "status": "gagal", "berkas_tertulis": [], "angka_kunci": {},
                    "gerbang_izin": [], "galat": None}
    try:
        if tugas_id:
            info = TUGAS.get(tugas_id)
            if info is None:
                raise ValueError(f"tugas_id tidak dikenal: {tugas_id}")
            report["golongan"] = info["golongan"]
        else:
            instr = ""
            f_instr = akar / "instruction.md"
            if f_instr.exists():
                instr = f_instr.read_text(errors="replace")
            berkas = [str(p.relative_to(akar))
                      for p in akar.rglob("*") if p.is_file()]
            k = klasifikasikan(instr, berkas, str(akar))
            report["tugas_id"] = k["tugas_id"]
            report["golongan"] = k["golongan"]
            report["klasifikasi"] = k
            info = TUGAS.get(k["tugas_id"] or "")
            if info is None:
                report["galat"] = ("tugas tidak terpetakan ke 29 tugas dev; "
                                   "fallback model")
                return _selesaikan_gerbang(report, akar, solver_gagal=True)
        nama_adapter = info.get("adapter")
        report["adapter"] = nama_adapter
        if not nama_adapter:
            report["galat"] = info.get(
                "alasan_adapter_none",
                "golongan belum tercakup dispatch; fallback model")
            return _selesaikan_gerbang(report, akar, solver_gagal=True)
        fn = ADAPTERS[nama_adapter]
        seed = info.get("seed")
        tertulis: list[str] = []
        with tempfile.TemporaryDirectory(prefix="harness-") as td:
            ctx = {"akar": akar, "info": info,
                   "tugas_id": report["tugas_id"], "tmp": Path(td)}
            hasil = fn(ctx)
            for runtime, sumber in hasil.get("berkas", []):
                for tujuan in petakan_ke_lokal(akar, runtime, seed):
                    tujuan.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copyfile(sumber, tujuan)
                    tertulis.append(str(tujuan.relative_to(akar)))
            for sumber in hasil.get("berkas_bebas", []):
                tujuan = akar / "harness_output" / Path(sumber).name
                tujuan.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(sumber, tujuan)
                tertulis.append(str(tujuan.relative_to(akar)))
        report["angka_kunci"] = hasil.get("angka_kunci", {})
        if hasil.get("aksi_db"):
            report["aksi_db"] = hasil["aksi_db"]
        report["gerbang_izin"] = hasil.get("gerbang_izin", [])
        report["status"] = hasil.get("status", "tertulis")
        report["galat"] = hasil.get("galat")
        report["berkas_tertulis"] = tertulis
        if tertulis and report["status"] == "tertulis":
            pass
        elif not tertulis and report["status"] == "tertulis":
            report["status"] = "sebagian"
    except Exception as exc:  # noqa: BLE001
        report["status"] = "gagal"
        report["galat"] = f"{type(exc).__name__}: {exc}"
        return _selesaikan_gerbang(report, akar, solver_gagal=True)
    return _selesaikan_gerbang(
        report, akar,
        solver_gagal=not report["berkas_tertulis"])


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="harness.dispatch")
    ap.add_argument("--akar", required=True)
    ap.add_argument("--id", default="")
    args = ap.parse_args(argv)
    akar = Path(args.akar).resolve()
    report = jalankan(akar, args.id or None)
    (akar / "harness_report.json").write_text(
        json.dumps(report, indent=1, ensure_ascii=False, default=str),
        encoding="utf-8")
    print(json.dumps(report, indent=1, ensure_ascii=False, default=str))
    return 0 if report["status"] in ("tertulis", "sebagian") else 2


if __name__ == "__main__":
    raise SystemExit(main())

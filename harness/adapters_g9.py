"""Adapter G9 gelombang 7-C: takeoff + Division-26 otomatis.

Berkas BARU (adapters.py/peta.py tidak diubah).  Daftarkan dengan
memasukkan ADAPTERS_G9 ke dispatch di titik integrasi berikutnya;
peta.py masih menunjuk adapter lama/None — perubahan peta adalah
keputusan integrasi koordinator, dicatat di catatan gelombang 7-C.

- adapter_g9(ctx): data-hall-device-takeoff -> submission.zip berisi
  5 berkas deliverable BOM dari pipa cerna mentah
  (solvers.g9_takeoff.cerna.pipa.bangun_bom_dari_folder).  Status
  "sebagian": sensus PNG deterministik + kondisi preseden E-002 jalan
  folder->BOM tanpa langkah manual, tetapi pemisahan kondisi dinding
  A-102, perangkat keynote, dan dedupe match-line belum tertutup
  (kesenjangan eksplisit di angka_kunci + galat).
- adapter_div26_baru(ctx): division-26-specifications -> submission.zip
  berisi design_basis.xlsx dari pipa otomatis
  (solvers.g9_takeoff.div26.pipa.bangun_workbook_otomatis) + 6 badan .docx
  section UFGS dari tabel keputusan repo (solvers.div26.bangun_docx,
  keputusan/ gelombang 19 — 26 05 73, 26 20 00, 26 24 13, 26 32 15,
  26 36 23, 26 51 00), di-zip sebagai specs/<section>.docx +
  design_basis.xlsx (7 berkas, via build_submission_zip).  Menggantikan
  adapter_div26 lama yang raise RuntimeError di tengah.
"""
from __future__ import annotations

import zipfile
from pathlib import Path

from .adapters import GERBANG, _seed_dir


def _zip_folder(tmp: Path, nama: str, folder: Path) -> Path:
    zp = tmp / nama
    with zipfile.ZipFile(zp, "w", zipfile.ZIP_DEFLATED) as z:
        for p in sorted(folder.iterdir()):
            if p.is_file():
                z.write(p, arcname=p.name)
    return zp


def adapter_g9(ctx) -> dict:
    from solvers.g9_takeoff.cerna.pipa import bangun_bom_dari_folder
    akar, seed, tmp = ctx["akar"], ctx["info"]["seed"], ctx["tmp"]
    sd = _seed_dir(akar, seed)
    if sd is None:
        raise FileNotFoundError(f"folder seed {seed} tidak ditemukan")
    out = tmp / "deliverable"
    r = bangun_bom_dari_folder(sd, out)
    zp = _zip_folder(tmp, "submission.zip", out)
    angka = {
        "total_bom_usd": round(r["total"], 2),
        "jumlah_perangkat_tersensus": r["jumlah_perangkat"],
        "jumlah_pasangan": len(r["laporan_sensus"]["pasangan"]),
        "mark_dinding_cadangan_dry_stud": r["laporan_sensus"]["mark_dinding"],
        "kesenjangan": r["laporan_sensus"]["kesenjangan"],
    }
    rt = ctx["info"]["deliverable"][0]
    return {"berkas": [(rt, zp)], "angka_kunci": angka,
            "gerbang_izin": GERBANG["G9"], "status": "sebagian",
            "galat": "sensus gelombang 18 jalan folder->BOM: split dinding "
                     "A-102 penuh, keynote 46/46 (OCR, butuh tesseract di "
                     "PATH) + dedupe match-line + ADD-02 tersensus, grid "
                     "bay locations.csv terisi, glyph ZZ terdeteksi sebagai "
                     "unresolved (bukan R7) — sisa celah terukur: 8 perangkat "
                     "tak terdeteksi NCC, 13 salah kondisi enlarged "
                     "(toleransi qty = 0)"}


DIV26_SECTIONS = ("26 05 73", "26 20 00", "26 24 13",
                  "26 32 15", "26 36 23", "26 51 00")


def adapter_div26_baru(ctx) -> dict:
    from solvers.div26.bangun_docx import bangun_docx, build_submission_zip
    from solvers.g9_takeoff.div26.pipa import bangun_workbook_otomatis
    akar, seed, tmp = ctx["akar"], ctx["info"]["seed"], ctx["tmp"]
    sd = _seed_dir(akar, seed)
    if sd is None:
        raise FileNotFoundError(f"folder seed {seed} tidak ditemukan")
    xlsx = tmp / "design_basis.xlsx"
    r = bangun_workbook_otomatis(sd, xlsx)
    docx_dir = tmp / "docx"
    docx_paths = [bangun_docx(sec, out_dir=docx_dir)
                  for sec in DIV26_SECTIONS]
    zp = build_submission_zip(docx_paths, xlsx, tmp / "submission.zip")
    angka = {
        "jumlah_feeder": r["jumlah_feeder"],
        "jumlah_ruang": r["jumlah_ruang"],
        "jumlah_bus_sc": r["jumlah_bus_sc"],
        "jumlah_section": r["jumlah_section"],
        "jumlah_docx": len(docx_paths),
        "docx_section": list(DIV26_SECTIONS),
        "jumlah_langkah_step": r["jumlah_langkah_step"],
        "step_layak": r["step_layak"],
        "jumlah_baris_register": r["jumlah_baris_register"],
        "jumlah_baris_findings": r["jumlah_baris_findings"],
        "fault_ka_msb": r["fault_ka"].get("MSB"),
        "temuan": r["temuan"],
    }
    rt = ctx["info"]["deliverable"][0]
    return {"berkas": [(rt, zp)], "angka_kunci": angka,
            "gerbang_izin": GERBANG["G8"], "status": "tertulis",
            "galat": "submission.zip 7 berkas: 6 docx specs dari tabel "
                     "keputusan repo (gelombang 19) + design_basis.xlsx "
                     "otomatis penuh dari pipa (Register 17, Findings 10 "
                     "termasuk V2-F02/V2-F03 fotometrik). Redesain fotometrik gelombang 20 "
                     "di pipa (REDESAIN_QTY): 26 51 00 = 0,9973 grader asli (102: 29,66 fc; "
                     "116: 30,41 fc; LPD 0,26589; PHOTO_DESIGN + LPD_BUDGET lolos); "
                     "5 section lain 1,0 per grader asli."}


ADAPTERS_G9 = {
    "adapter_g9": adapter_g9,
    "adapter_div26_baru": adapter_div26_baru,
}

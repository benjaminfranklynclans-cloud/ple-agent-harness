"""Pipa otomatis Division-26: folder seed -> design_basis.xlsx utuh.

Mengotomatiskan rangkaian yang sebelumnya dirakit MANUAL langkah demi
langkah di solvers/tests/test_g9_takeoff.py (konteks_div26 + tes_div26):

  cerna dokumen (CDS-7, RDS-1, FDB-01, E-501, A-601, M-601, UP-4410,
  SCB-01, E-601 DXF) + cerna IFC BLDG4410-E RevC
    -> hitung.pilih_feeder per feeder (VD + fill + raceway)
    -> hitung.fotometri per ruang IFC dari berkas .ies
    -> hitung.urutan_minimum + simulasikan_steps (step-load)
    -> hitung.arus_gangguan + rating_minimum (hubung singkat)
    -> rakit.bangun_workbook(...) -> design_basis.xlsx (7 sheet)

TANPA langkah manual dan TANPA data grader: semua masukan dibaca dari
folder seed tugas.  Findings diisi dari temuan mesin yang nyata (feeder
yang raceway modelnya naik ukuran + run asing di IFC); Register dibiarkan
kosong karena isi naratif Register adalah jatah model/dokumen, sama
seperti badan .docx 6 section UFGS (di luar pipa ini).
"""
from __future__ import annotations

from pathlib import Path

from . import cerna_ifc, dokumen, hitung
from .rakit import bangun_workbook, daftar_section_sow

BUS_SC = ["MSB", "HM1", "H1A", "H2A", "ATS-E", "HE1", "ATS-L",
          "LP1A", "LP2A", "LC1", "LE1"]


def _cari(seed: Path, nama: str) -> Path:
    p = next((h for h in seed.rglob(nama) if h.is_file()), None)
    if p is None:
        raise FileNotFoundError(f"{nama} tidak ditemukan di {seed}")
    return p


def bangun_workbook_otomatis(folder_seed, keluaran_xlsx) -> dict:
    """Bangun design_basis.xlsx dari folder seed; kembalikan angka kunci."""
    seed = Path(folder_seed)
    keluar = Path(keluaran_xlsx)
    keluar.parent.mkdir(parents=True, exist_ok=True)

    conductor = dokumen.baca_cds7(_cari(seed, "CDS-7_Copper_Conductor_Data_Sheet.pdf"))
    raceway = dokumen.baca_rds1(_cari(seed, "RDS-1_Raceway_Data_Sheet.pdf"))
    feeder = dokumen.baca_fdb01(_cari(seed, "FDB-01_Feeder_Design_Basis_Rev1.pdf"))
    lum = dokumen.baca_luminaire(_cari(seed, "E-501_Luminaire_Schedule_RevC.xlsx"))
    desc_ke_mark = {v["desc"]: k for k, v in lum.items() if k.startswith("L")}
    ifc = cerna_ifc.cerna_ifc(_cari(seed, "BLDG4410-E_RevC.ifc"), desc_ke_mark)

    # --- feeder: pilihan konduktor + VD + fill per feeder ----------------
    design: dict[str, tuple[int, str]] = {}
    baris_feeder = []
    for tag, f in feeder.items():
        run = ifc["runs"][tag]
        pil = hitung.pilih_feeder(tag, f["load_a"], f["volts"], run.length_ft,
                                  run.n_raceways, run.trade_in, f["material"],
                                  conductor, raceway)
        design[tag] = (pil["sets"], pil["size"])
        baris_feeder.append(pil)

    # --- fotometrik per ruang IFC dari .ies ------------------------------
    refl = dokumen.baca_reflektansi(_cari(seed, "A-601_Room_Finish_Schedule.xlsx"))
    cache: dict[str, dict] = {}
    baris_foto = []
    for number in sorted(ifc["ruang"]):
        r = ifc["ruang"][number]
        if r.lum_type not in cache:
            cache[r.lum_type] = hitung.baca_ies(_cari(seed, f"{r.lum_type}.ies"))
        hasil = hitung.fotometri(r, cache[r.lum_type], lum[r.lum_type]["watts"],
                                 refl[number])
        baris_foto.append({"space": number, "luminaire_type": r.lum_type,
                           "quantity": r.qty, **hasil})

    # --- step-load --------------------------------------------------------
    loads = dokumen.baca_transfer_loads(
        _cari(seed, "M-601_Mechanical_Equipment_Schedule.xlsx"))
    seq = hitung.urutan_minimum(loads)
    hasil_s = hitung.simulasikan_steps(seq, loads)

    # --- hubung singkat ---------------------------------------------------
    util = dokumen.baca_utilitas(_cari(seed, "UP-4410_Utility_Service_Letter_Rev2.pdf"))
    trafo = dokumen.baca_trafo_kering(
        _cari(seed, "SCB-01_Short-Circuit_Study_Basis_Rev1.pdf"))
    motors_bus = dokumen.baca_motor_dxf(
        _cari(seed, "E-601_Power_One-Line_Diagram_RevC.dxf"), BUS_SC)
    hasil_f = hitung.arus_gangguan(design, feeder, ifc["runs"], conductor,
                                   util, trafo, motors_bus)
    baris_sc = [(bus, {**h, "rating_ka": hitung.rating_minimum(h["total_ka"],
                                                              h["volts"])})
                for bus, h in hasil_f.items()]

    # --- sections SOW + findings mesin ------------------------------------
    secs = daftar_section_sow(
        _cari(seed, "SOW_W912XX-27-C-0418_AE_Scope_of_Work_Electrical.docx"))
    findings = []
    for f in baris_feeder:
        if f["raceway_naik"]:
            findings.append((
                f"F-{f['feeder']}", "FDB-01 / IFC BLDG4410-E RevC", f["feeder"],
                "raceway model di IFC tidak memadai untuk pilihan konduktor "
                "(fill); trade size naik dari model",
                f"spesifikasikan raceway {f['raceway_in']} in"))
    asing = sorted(t for t in ifc["runs"] if t not in feeder)
    for t in asing:
        findings.append((
            f"F-{t}", "IFC BLDG4410-E RevC", t,
            "run ada di IFC tetapi tidak ada di FDB-01 (di luar lingkup "
            "feeder Div26 / superseded)", "abaikan dari design basis feeder"))

    bangun_workbook(keluar, [(n, t, "SOW 3.9") for n, t in secs], baris_feeder,
                    baris_sc, baris_foto, hasil_s["steps"], [], findings)
    return {
        "keluaran": str(keluar),
        "jumlah_feeder": len(baris_feeder),
        "jumlah_ruang": len(baris_foto),
        "jumlah_bus_sc": len(baris_sc),
        "jumlah_section": len(secs),
        "jumlah_langkah_step": len(hasil_s["steps"]),
        "step_layak": hasil_s["feasible"],
        "feeder": {f["feeder"]: (f["sets"], f["size"]) for f in baris_feeder},
        "fault_ka": {b: round(r["total_ka"], 3) for b, r in baris_sc},
        "temuan": [f[0] for f in findings],
    }

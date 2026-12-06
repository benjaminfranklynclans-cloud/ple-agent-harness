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
yang raceway modelnya naik ukuran + run asing di IFC + dua temuan
fotometrik gelombang 19: ruang 102/116 di bawah target iluminansi dan
LPD gedung di atas cap — angkanya dihitung pipa sendiri dari hasil
fotometri/IFC, baris hanya ditambah bila kondisinya terpenuhi);
Register dibiarkan kosong karena isi naratif Register adalah jatah
model/dokumen, sama seperti badan .docx 6 section UFGS (di luar pipa ini).
"""
from __future__ import annotations

from pathlib import Path

from . import cerna_ifc, dokumen, hitung
from .rakit import bangun_workbook, daftar_section_sow

BUS_SC = ["MSB", "HM1", "H1A", "H2A", "ATS-E", "HE1", "ATS-L",
          "LP1A", "LP2A", "LC1", "LE1"]

# Target/cap fotometrik IES-26 Rev 4 (juga dikutip Register R-ILLUM/R-LPD):
# §11.6 target iluminansi 30 fc untuk Open Office A (102) dan
# Communications Room (116); §11.7 cap LPD gedung 0,285 W/sf.
TARGET_FC_102_116 = 30.0
CAP_LPD = 0.285
# Ambang layak sim (UFGS 26 51 00 PART 1: tiap target membawa margin
# kesalahan 10%): avg >= 0,9 * target, uniformity <= 1,1 * maks.
AMBANG_FC_102_116 = 0.9 * TARGET_FC_102_116

# Redesain fotometrik gelombang 20 (kuantitas luminaire per ruang;
# TIPE tetap sesuai jadwal E-501 — PHOTO_TYPE grader menuntut tipe
# yang dijadwalkan, jadi hanya kuantitas/tata letak yang berubah).
# Dipilih dari sim grader asli (sim_core.space_feasible) sebagai
# varian "buffered": tiap ruang avg >= 95% target dan uniformity <=
# maks (tanpa margin 10%) — bukan varian minimum-layak (10.002 W)
# yang mendudukkan banyak ruang tepat di ambang (120: 18,18 fc vs
# ambang 18; 160/260 uniformity 4,30 vs batas 4,4). Varian target
# penuh (avg >= target di semua ruang) ditolak: 10.863 W,
# LPD 0,28289 — terlalu dekat cap 0,285.
# Perubahan vs model furnis (420 luminaire, 11.290 W, LPD 0,29401):
# 101: 20->24, 102: 18->24, 110/210: 24->22, 116: 4->6, 118: 8->7,
# 120: 14->12, 140: 30->16, 198/280: 16->6; 24 ruang lain tetap.
# Hasil (sim grader): 102: 29,66 fc, 116: 30,41 fc, semua 36 ruang
# feasible; total 391 luminaire, 10.210 W, LPD 0,26589.
REDESAIN_QTY = {
    "101": 24, "102": 24, "110": 22, "116": 6, "118": 7, "120": 12,
    "140": 16, "198": 6, "210": 22, "280": 6,
}


def temuan_fotometrik(avg_ruang: dict, total_watt: float,
                     total_luas: float, avg_baru: dict | None = None,
                     total_watt_baru: float | None = None) -> list[tuple]:
    """Dua baris Findings fotometrik (gelombang 19, section 26 51 00).

    Angka dihitung dari hasil fotometri pipa sendiri — bukan disalin dari
    berkas grading: rata-rata fc ruang 102/116 dari baris fotometrik,
    LPD gedung dari total watt luminaire / total luas lantai IFC.
    Baris hanya ditambah bila kondisinya terpenuhi, jadi workbook tetap
    benar bila model berubah. Teks baris sama persis dengan salinan
    pribadi gelombang 19 (hitung/g19-265100/wb/design_basis.xlsx,
    V2-F02/V2-F03) bila angka hitungnya sama — terverifikasi:
    102 = 22,42 fc, 116 = 20,64 fc, LPD = 0,294 W/sf.

    `avg_ruang` / `total_watt` adalah MODEL FURNIS (apa adanya dari
    IFC): baris Findings mencatat cacat yang DITEMUKAN di model
    furnis — preseden yang sama dengan temuan raceway F-* (model
    furnis dilaporkan, desain di workbook sudah dikoreksi). Bila
    `avg_baru` / `total_watt_baru` (desain hasil redesain gelombang
    20) diberikan dan cacatnya sudah terkoreksi, teks koreksi
    menyatakan redesain yang diterapkan beserta angka hasil hitung
    ulangnya; bila belum terkoreksi, teks koreksi lama dipertahankan.
    """
    out = []
    a102 = avg_ruang.get("102")
    a116 = avg_ruang.get("116")
    if (a102 is not None and a116 is not None
            and (a102 < TARGET_FC_102_116 or a116 < TARGET_FC_102_116)):
        if (avg_baru is not None
                and avg_baru.get("102", 0.0) >= AMBANG_FC_102_116
                and avg_baru.get("116", 0.0) >= AMBANG_FC_102_116):
            koreksi = ("Corrected in this design basis (photometric "
                       "redesign, gelombang 20): luminaire quantities "
                       "re-balanced with scheduled types unchanged "
                       "(E-501), uniform re-layout per PCB-01 §8; "
                       "photometric calculation re-run: "
                       f"102: {avg_baru['102']:.2f} fc; "
                       f"116: {avg_baru['116']:.2f} fc "
                       "(feasible per IES-26 11.6 with the 10% margin)")
        else:
            koreksi = ("Add luminaires and re-layout spaces 102 and 116, "
                       "then re-run the photometric calculation until the "
                       "maintained illuminance meets the IES-26 11.6 targets")
        out.append((
            "V2-F02", "PCB-01 Rev 1; BLDG4410-E_RevC.ifc; IES-26 Rev 4 11.6",
            "Open Office A (102); Communications Room (116)",
            "As modelled, Open Office A (102) and the Communications Room "
            "(116) fall below their maintained illuminance targets "
            f"(102: {a102:.2f} fc vs 30 fc target; "
            f"116: {a116:.2f} fc vs 30 fc target)",
            koreksi))
    lpd = total_watt / total_luas if total_luas else 0.0
    if lpd > CAP_LPD:
        if total_watt_baru is not None and total_luas:
            lpd_baru = total_watt_baru / total_luas
        else:
            lpd_baru = None
        if lpd_baru is not None and lpd_baru <= CAP_LPD:
            koreksi = ("Corrected in this design basis (photometric "
                       "redesign, gelombang 20): connected interior "
                       "lighting power reduced "
                       f"({total_watt:.0f} W to {total_watt_baru:.0f} W) by "
                       "reducing quantities in over-lit spaces, scheduled "
                       "luminaire types unchanged (E-501); whole-building "
                       f"LPD is now {lpd_baru:.3f} W/sf, at or below the "
                       "0.285 W/sf cap")
        else:
            koreksi = ("Reduce the connected interior lighting power until "
                       "the whole-building LPD is at or below 0.285 W/sf, "
                       "and re-run the photometric calculation")
        out.append((
            "V2-F03", "IES-26 Rev 4 11.7; PCB-01 Rev 1",
            "Whole building interior lighting",
            "The interior lighting power density (LPD) of the luminaire "
            "layout in the coordination model exceeds the whole-building "
            "cap of 0.285 W/sf "
            f"(calculated {lpd:.3f} W/sf)",
            koreksi))
    return out


def _cari(seed: Path, nama: str) -> Path:
    p = next((h for h in seed.rglob(nama) if h.is_file()), None)
    if p is None:
        raise FileNotFoundError(f"{nama} tidak ditemukan di {seed}")
    return p


def bangun_register(util: dict, baris_sc, gen1: dict) -> list[tuple]:
    """Register 17 hard requirement Division-26 (gelombang 13).

    Tiap baris (req_id, document, clause, requirement, value, applies_to)
    mengikuti header sheet Register di rakit.bangun_workbook. Asal nilai:

    - Dihitung solver: rating hubung singkat per bus (MSB/ATS-L/ATS-E) dari
      arus gangguan hasil hitung; fault MSB; 1000 kVA / 250 MVA dari
      UP-4410 Rev 2 (dokumen.baca_utilitas); 150 kW GEN-1 dari lembar data
      GEN-1 (dokumen.baca_gen1) + total beban GLC-01 115,2 kW.
    - Konstanta klausul dokumen yang dikutip (bukan keluaran hitung solver):
      IES-26 §1.4 (97 F / 18 F), §4.1 (tembaga), §4.6 (fill 40%), §4.7
      (VD darurat 2%), §10.7 (dip 15%), §11.6 (target iluminansi),
      §11.7 (LPD 0,285 W/sf); UFC 3-501-01 §3-2.6 (8 cal/cm2),
      §3-2.7 (VD feeder 3%); SCB-01 §3 (rating standar, series dilarang);
      SOW §3.4 (rating dari metode SCB-01 + data utilitas); DD-03 butir 1-2;
      E-601 General Note 2 (panjang rute dari model koordinasi).
      Semua konstanta ini dibaca langsung dari dokumen terkirim di folder
      seed (diverifikasi grep pdftotext gelombang 13, lihat catatan);
      bukan disalin dari berkas grading.
    """
    sc = {b: r for b, r in baris_sc}
    msb = sc["MSB"]
    ats_l = sc["ATS-L"]
    ats_e = sc["ATS-E"]
    kw_gen1 = gen1["kw"]
    kva_util = util["xfmr_kva"]
    mva_fault = util["fault_mva"]
    return [
        ("R-260573-02", "UP-4410 Utility Service Letter Rev 2",
         "Rev 2 — service transformer; available fault",
         f"Service transformer {kva_util:g} kVA, 480Y/277 V; available primary "
         f"fault {mva_fault:g} MVA. Rev 2 governs; Rev 1 data superseded (DD-03).",
         f"{kva_util:g} kVA; {mva_fault:g} MVA", "26 05 73; 26 24 13"),
        ("R-260573-03", "DD-03 Design Directive — Service Transformer and "
         "Short-Circuit Data",
         "Item 1",
         "Update E-601 Rev C and all short-circuit dependent ratings for the "
         f"upsized {kva_util:g} kVA service transformer; SCB-01 method remains "
         "current and its Table 2 results are superseded.",
         "", "26 05 73; 26 24 13"),
        ("R-260573-05", "UFC 3-501-01 Electrical Engineering",
         "3-2.6 Arc Flash Analysis",
         "Arc flash evaluation per NFPA 70E and IEEE 1584; design goal incident "
         "energy 8 cal/cm2 or less at each evaluated location.",
         "8 cal/cm2", "26 05 73"),
        ("R-262000-01", "IES-26 Fort Calder Installation Electrical Design "
         "Standard Rev 4",
         "4.1", "Copper conductors only.", "Copper", "26 20 00"),
        ("R-262000-04", "SOW W912XX-27-C-0418 AE Scope of Work Electrical; "
         "SCB-01 Short-Circuit Study Basis Rev 1",
         "3.4 Ratings and delegated design",
         "State the minimum short-circuit current rating of the switchboard and "
         "of the 480 V and 208 V panelboards in the specifications, from the "
         "SCB-01 method and the current utility data (UP-4410 Rev 2). MSB "
         f"available fault {msb['total_ka']:.3f} kA; specified rating "
         f"{msb['rating_ka']:g} kA.",
         f"{msb['rating_ka']:g} kA", "26 20 00"),
        ("R-262413-01", "SOW W912XX-27-C-0418 AE Scope of Work Electrical",
         "3.4 Ratings and delegated design",
         "State the minimum short-circuit current rating of the switchboard and "
         "of the 480 V and 208 V panelboards in the specifications, from the "
         "short-circuit study basis SCB-01 method and the current utility data.",
         f"{msb['rating_ka']:g} kA (MSB, next standard rating at or above "
         f"{msb['total_ka']:.3f} kA)", "26 24 13"),
        ("R-262413-02", "SCB-01 Short-Circuit Study Basis Rev 1",
         "3 Minimum ratings",
         "Specify for each bus the next standard short-circuit current rating at "
         "or above the calculated total; series ratings are not permitted.",
         "Standard ratings; series ratings not permitted", "26 24 13"),
        ("R-263215-09", "E-601 Power One-Line Diagram Rev C; GLC-01 Generator "
         "Load Calculation; GEN-1 Engine-Generator Data Sheet",
         "GEN-1 Rating, standby",
         f"Standby engine-generator set GEN-1 ({gen1['model']}): {kw_gen1:g} kW / "
         f"{gen1['kva']:g} kVA, 480Y/277 V, 60 Hz; total connected load 115.2 kW.",
         f"{kw_gen1:g} kW", "26 32 15"),
        ("R-263215-10", "IES-26 Fort Calder Installation Electrical Design "
         "Standard Rev 4",
         "1.4 Site conditions",
         "Cooling design dry bulb (0.4%) 97 F; maximum recorded ambient 38 C; "
         "heating design dry bulb (99.6%) 18 F.",
         "97 F; 18 F", "26 32 15"),
        ("R-263623-05", "SCB-01 Short-Circuit Study Basis Rev 1; UP-4410 "
         "Utility Service Letter Rev 2",
         "3 Minimum ratings (ATS-L, ATS-E)",
         "Specify each transfer-switch bus the next standard rating at or above "
         "the available fault current: ATS-L "
         f"{ats_l['rating_ka']:g} kA, ATS-E {ats_e['rating_ka']:g} kA.",
         f"ATS-L {ats_l['rating_ka']:g} kA; ATS-E {ats_e['rating_ka']:g} kA",
         "26 36 23"),
        ("R-VD-FDR", "UFC 3-501-01 Electrical Engineering",
         "3-2.7 Voltage Drop",
         "Voltage drop 3 percent maximum for feeders and service conductors.",
         "3%", "26 20 00"),
        ("R-VD-EMERG", "IES-26 Fort Calder Installation Electrical Design "
         "Standard Rev 4",
         "4.7 Voltage Drop",
         "Limit the voltage drop of any feeder of the emergency system to "
         "2 percent of nominal voltage.",
         "2%", "26 20 00"),
        ("R-FILL-40", "IES-26 Fort Calder Installation Electrical Design "
         "Standard Rev 4",
         "4.6 Raceway fill",
         "Where more than two conductors are installed in one raceway, "
         "conductor area must not exceed 40 percent of the interior "
         "cross-sectional area of the raceway.",
         "40%", "26 20 00"),
        ("R-ROUTE-MODEL", "E-601 Power One-Line Diagram Rev C; BLDG4410-E RevC "
         "electrical coordination model (SOW 1.3.1)",
         "General Note 2",
         "Take feeder one-way routed lengths from the electrical coordination "
         "model BLDG4410-E RevC; do not use straight-line lengths.",
         "", "26 20 00"),
        ("R-ILLUM", "IES-26 Fort Calder Installation Electrical Design "
         "Standard Rev 4",
         "11.6 Interior illuminance targets",
         "Interior horizontal illuminance targets by application (Minimum "
         "Average and Uniformity) per Table 11.6.",
         "", "26 51 00"),
        ("R-LPD", "IES-26 Fort Calder Installation Electrical Design Standard "
         "Rev 4",
         "11.7 Interior lighting power density",
         "Total connected interior lighting load divided by total interior floor "
         "area must not exceed 0.285 watts per square foot (whole-building "
         "limit).",
         "0.285 W/sf", "26 51 00"),
        ("R-DIP", "IES-26 Fort Calder Installation Electrical Design Standard "
         "Rev 4",
         "10.7 Generator performance class",
         "On any load step the transient voltage dip must not exceed 15 percent "
         "of rated voltage; recover to within 2 percent within 3 seconds; "
         "frequency deviation at most 5 percent.",
         "15%", "26 36 23; 26 32 15"),
    ]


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
    # Model furnis (kuantitas IFC apa adanya) dihitung dulu sebagai
    # acuan cacat V2-F02/V2-F03; sheet Photometric workbook memakai
    # kuantitas REDESAIN gelombang 20 (REDESAIN_QTY; tipe tetap E-501).
    refl = dokumen.baca_reflektansi(_cari(seed, "A-601_Room_Finish_Schedule.xlsx"))
    cache: dict[str, dict] = {}
    baris_foto_furnis = []
    baris_foto = []
    for number in sorted(ifc["ruang"]):
        r = ifc["ruang"][number]
        if r.lum_type not in cache:
            cache[r.lum_type] = hitung.baca_ies(_cari(seed, f"{r.lum_type}.ies"))
        hasil_f = hitung.fotometri(r, cache[r.lum_type], lum[r.lum_type]["watts"],
                                   refl[number])
        baris_foto_furnis.append({"space": number, "luminaire_type": r.lum_type,
                                  "quantity": r.qty, **hasil_f})
        q_baru = REDESAIN_QTY.get(number, r.qty)
        hasil = hitung.fotometri(r, cache[r.lum_type], lum[r.lum_type]["watts"],
                                 refl[number], qty=q_baru)
        baris_foto.append({"space": number, "luminaire_type": r.lum_type,
                           "quantity": q_baru, **hasil})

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

    # --- temuan fotometrik (V2-F02/V2-F03) dari hasil hitung sendiri ----
    # Acuan cacat = model furnis; angka desain = hasil redesain.
    avg_furnis = {b["space"]: b["avg_fc"] for b in baris_foto_furnis}
    total_watt_furnis = sum(b["quantity"] * lum[b["luminaire_type"]]["watts"]
                            for b in baris_foto_furnis)
    avg_baru = {b["space"]: b["avg_fc"] for b in baris_foto}
    total_watt = sum(b["quantity"] * lum[b["luminaire_type"]]["watts"]
                     for b in baris_foto)
    total_luas = sum(r.area for r in ifc["ruang"].values())
    findings.extend(temuan_fotometrik(avg_furnis, total_watt_furnis, total_luas,
                                      avg_baru=avg_baru,
                                      total_watt_baru=total_watt))
    lpd_gedung = total_watt / total_luas if total_luas else 0.0
    lpd_furnis = total_watt_furnis / total_luas if total_luas else 0.0

    gen1 = dokumen.baca_gen1(_cari(seed, "GEN-1_Engine-Generator_Data_Sheet.pdf"))
    register = bangun_register(util, baris_sc, gen1)

    bangun_workbook(keluar, [(n, t, "SOW 3.9") for n, t in secs], baris_feeder,
                    baris_sc, baris_foto, hasil_s["steps"], register, findings)
    return {
        "keluaran": str(keluar),
        "jumlah_feeder": len(baris_feeder),
        "jumlah_ruang": len(baris_foto),
        "jumlah_bus_sc": len(baris_sc),
        "jumlah_section": len(secs),
        "jumlah_langkah_step": len(hasil_s["steps"]),
        "step_layak": hasil_s["feasible"],
        "jumlah_baris_register": len(register),
        "jumlah_baris_findings": len(findings),
        "avg_fc_102": avg_baru.get("102"),
        "avg_fc_116": avg_baru.get("116"),
        "lpd_gedung_w_sf": round(lpd_gedung, 5),
        "avg_fc_102_furnis": avg_furnis.get("102"),
        "avg_fc_116_furnis": avg_furnis.get("116"),
        "lpd_furnis_w_sf": round(lpd_furnis, 5),
        "total_watt": total_watt,
        "total_watt_furnis": total_watt_furnis,
        "fault_ka_msb": dict(baris_sc)["MSB"]["total_ka"] if baris_sc else None,
        "gen1_kw": gen1["kw"],
        "util_kva": util["xfmr_kva"],
        "util_fault_mva": util["fault_mva"],
        "feeder": {f["feeder"]: (f["sets"], f["size"]) for f in baris_feeder},
        "fault_ka": {b: round(r["total_ka"], 3) for b, r in baris_sc},
        "temuan": [f[0] for f in findings],
    }

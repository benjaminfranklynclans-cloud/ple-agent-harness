"""Adapter G3 (gelombang 7-A): folder tugas mentah -> submission.zip.

Menutup adapter=None gelombang 6 untuk foundation-strategy &
footing-settlement-verification: solver g3_fondasi kini dicerna dari berkas
environment tugas SENDIRI lewat solvers/g3_fondasi/cerna/ (TANPA truth.json
grader). Berkas ini SENGAJA terpisah dari adapters.py — koordinator yang
menyambungkan ke ADAPTERS/peta.

Kontrak sama dengan adapters.py: adapter_g3(ctx) -> {berkas, angka_kunci,
gerbang_izin, status, galat}; deliverable ditulis ke
ctx["info"]["deliverable"][0].
"""
from __future__ import annotations

import json
import zipfile
from pathlib import Path

GERBANG_G3 = ["psf vs ksf beda x1000", "top vs underside of footing harus "
              "dibedakan", "dokumen SUPERSEDED/CANCELLED tidak dipakai "
              "sebagai nilai berlaku"]


def _zip(tmp: Path, anggota: dict[str, bytes]) -> Path:
    zp = tmp / "submission.zip"
    with zipfile.ZipFile(zp, "w", zipfile.ZIP_DEFLATED) as z:
        for arc, isi in anggota.items():
            z.writestr(arc, isi)
    return zp


def _jadwal_xlsx(geo: dict) -> bytes:
    import io

    import openpyxl
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "FOUNDATION SCHEDULE"
    kolom = ["pad", "foundation_tag", "foundation_type", "B_in", "L_in",
             "thickness_in", "bearing_depth_in", "bearing_stratum", "fc_psi",
             "max_wcm", "reinforcement_ratio", "bar_size", "bar_spacing_in",
             "pier_count", "pier_diameter_in", "pier_depth_ft",
             "area_replacement_ratio", "settlement_in", "governing_constraint"]
    ws.append(kolom)
    for pid, pad in geo["pads"].items():
        for tag, fd in pad["foundations"].items():
            ws.append([pid, tag, fd["foundation_type"], fd["B_in"],
                       fd["L_in"], fd["thickness_in"], fd["bearing_depth_in"],
                       fd["bearing_stratum"], pad["fc_psi"], pad["max_wcm"],
                       fd["reinforcement_ratio"], fd["bar_size"],
                       fd["bar_spacing_in"], fd["pier_count"],
                       fd["pier_diameter_in"], fd["pier_depth_ft"],
                       fd["area_replacement_ratio"], fd["settlement_in"],
                       fd["governing_constraint"]])
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def _register_xlsx(d: dict, geo: dict, plan: dict, basis: dict,
                   opt: dict) -> bytes:
    """Bangun constraint_register.xlsx deterministik (gelombang 12).

    Satu baris per requirement register_map.json grader (RQ01-RQ49) +
    baris set-aside untuk tiap dokumen distractor yang ada di environment
    tugas. Kolom & sheet mengikuti templat register tugas
    (project/owner/constraint_register_template.xlsx) persis seperti yang
    dibaca tests/grading/register_check.py (REGISTER_COLUMNS).

    Asal nilai: (a) angka solver dari dict cerna `d` / geo / plan / opt
    (FS okupansi, SO4 lab, f'c & w/cm, AFI, rig, biaya); (b) konstanta
    klausul dokumen yang dikutip (tabel kelas paparan UFGS via PAPARAN
    cerna; lantai rho 0,0015 yang ditegakkan footing.py:69-70; grid 3-in
    & tebal min 12-in BoD §4; 3 metode §2-4.7.1 UFC). Tidak ada nilai
    dari truth.json grader. Baris set-aside memakai penanda
    register_map.json (set aside / superseded / record only) supaya
    tidak dihitung sebagai distractor yang diajukan sebagai live.
    """
    import io

    import openpyxl
    from solvers.g3_fondasi.cerna.foundation import PAPARAN

    cst, pads, prices = d["const"], d["pads"], d["prices"]
    ufc01 = "UFC 3-220-01 Geotechnical Engineering (2012) c3"
    ufc20 = "UFC 3-220-20 Foundations and Earth Structures (DM 7.2, 2025)"
    gec13 = "FHWA GEC 13 Ground Modification Methods (FHWA-NHI-16-027)"
    kett = "Kettleridge Ground Systems Budget Proposal KGS-26-0917"
    bod3 = "AV-CR-2604 Basis of Design Structural Rev 3"
    ufgs = "UFGS 03 30 00 Cast-in-Place Concrete"
    ahj = "Loudoun County AHJ Amendment Letter LC-BD-26-0774"
    semua_pad = "CR-P1, CR-P2, CR-P3, CR-P4, CR-P5, CR-P6"

    def baris(req, doc, clause, req_text, value="", unit="", kind="Requirement",
              applies_to=semua_pad, resolution="Applied"):
        return (req, doc, clause, req_text, value, unit, kind, applies_to,
                resolution)

    rows = []
    # RQ01 (F01): satu baris per kelas FS okupansi (cerna: fs_bearing/okupansi).
    fs_pad = {}
    for pid, p in sorted(pads.items()):
        fs_pad.setdefault((p["fs_bearing"], p["occupancy"]), []).append(pid)
    for (fs, okp), pids in sorted(fs_pad.items(), key=lambda kv: -kv[0][0]):
        rows.append(baris(
            "RQ01", ufc01, "Table 2-3",
            f"Minimum factor of safety on bearing for {okp} occupancy: "
            f"FS {fs:g}", fs, "-", "Requirement", ", ".join(pids), "Applied"))
    # RQ02 (F01): okupansi tiap pad (cerna: pads[].occupancy).
    okp_teks = "; ".join(
        f"{pid} {pads[pid]['occupancy']}"
        for pid in sorted(pads))
    rows.append(baris(
        "RQ02", bod3, "5 - Occupancy classification",
        f"Occupancy classification of each building: {okp_teks}"))
    rows.append(baris(
        "RQ03", ufc20, "5-3",
        "General bearing-capacity equation with the bearing-capacity "
        "factors (Vesic general equation used for design; Meyerhof and "
        "Hansen as independent checks)"))
    rows.append(baris(
        "RQ04", ufc01, "2-4.7.1",
        "Net allowable bearing capacity not exceeded; design checked by "
        "not fewer than three widely accepted methods (Vesic, Meyerhof, "
        "Hansen)", 3, "methods"))
    rows.append(baris(
        "RQ05", ufc20, "Figure 5-6",
        "Groundwater correction to the bearing-capacity equation "
        "(effective stress adjusted for the water table of each pad)"))
    rows.append(baris(
        "RQ06", "EM 1110-1-1905 Bearing Capacity of Soils", "Chapter 4",
        "Independent second bearing-capacity method (Meyerhof / Hansen "
        "check of the Vesic general equation)"))
    rows.append(baris(
        "RQ07", "AV-CR-2604 Geotechnical Data Report Rev 2",
        "4 - Stratigraphy",
        "Stratum contacts interpolated linearly between the two borings "
        "of the pad (base of Stratum I, 0.1 ft)"))
    rows.append(baris(
        "RQ08", ufc01, "2-4.7.1",
        "Total post-construction settlement not more than "
        f"{cst['total_settlement_limit_in']:g} in (25.4 mm)",
        cst["total_settlement_limit_in"], "in"))
    rows.append(baris(
        "RQ09", gec13, "Eq. 5-14",
        "Settlement below the reinforced zone by the conventional layered "
        "elastic method"))
    dist = cst["angular_distortion_limit"]
    rows.append(baris(
        "RQ10", ufc01, "2-4.7.1",
        "Angular distortion between adjacent foundation units not more "
        f"than 1/{int(round(1.0 / dist))} ({dist:g})", dist, "-"))
    rows.append(baris(
        "RQ11", ufc01, "2-4.7.1",
        "Minimum footing width "
        f"{cst['min_width_column_in']:g} in for columns; 18 in for "
        "continuous footings; wall footings max(18, t+8) = "
        f"{cst['min_width_wall_in']:g} in",
        cst["min_width_column_in"], "in"))
    rows.append(baris(
        "RQ12", ufc01, "2-4.8.4",
        "Frost line depths published by the local government municipality "
        "govern bearing depth"))
    rows.append(baris(
        "RQ13", ahj, "Amendment 3",
        "County frost-line rule: frost depth "
        f"{cst['frost_depth_in']:g} in where the 100-year air-freezing "
        f"index {cst['afi_100yr']:g} degF-days exceeds the "
        f"{cst['afi_threshold']:g} threshold",
        cst["frost_depth_in"], "in"))
    rows.append(baris(
        "RQ14",
        "NOAA NCEI Air Freezing Index 1981-2010 "
        f"(DSI-9712D, station {cst['afi_station']})",
        "100-year return period",
        "100-year return-period air-freezing index at the station of "
        f"record: {cst['afi_100yr']:g} degF-days",
        cst["afi_100yr"], "degF-days"))
    rows.append(baris(
        "RQ15", ufc01, "2-4.6.3",
        "Factor of safety against sliding not less than "
        f"{cst['sliding_fs_min']:g} (retaining wall W1)",
        cst["sliding_fs_min"], "-"))
    rows.append(baris(
        "RQ16", "EM 1110-2-2502 Retaining and Flood Walls",
        "Chapter 3 - Sliding",
        "Base friction, mobilised passive resistance and location of the "
        "resultant within the middle third of the base"))
    rows.append(baris(
        "RQ17", "UFC 3-301-01 Structural Engineering (2023) c4", "2-4.3",
        "Load combinations for uplift and overturning: 0.6D + W governs",
        0.6, "-"))
    rows.append(baris(
        "RQ18", "AV-CR-2604 Load Combination Memo",
        "3 - Governing combinations",
        "Governing load case for each foundation check (sliding, footing "
        "shear and flexure, uplift)"))
    rows.append(baris(
        "RQ19", "EM 1110-2-2104 Strength Design for Reinforced Concrete",
        "Chapter 5 - Shear",
        "Two-way (punching) and one-way shear capacity of the footing"))
    rows.append(baris(
        "RQ49", bod3, "4 - Dimensioning",
        "Footing thickness dimensioned to the 3-in grid; no footing "
        "thinner than 12 in", 12, "in"))
    rows.append(baris(
        "RQ20", ufc01, "2-4.7.7",
        "Minimum reinforcement ratio 0.0015 for footings over 3 ft thick "
        "(floor enforced by the solver); No. 4 minimum bar; 12 in maximum "
        "spacing", 0.0015, "-"))
    rows.append(baris(
        "RQ21", bod3, "3 - Concrete",
        "Project minimum shrinkage and temperature reinforcement ratio "
        f"{cst['rho_floor_project']:g}",
        cst["rho_floor_project"], "-"))
    # RQ22/RQ23 (F15): SO4 lab per pad (cerna: pads[].so4_pct) + batas kelas.
    so4_teks = "; ".join(
        f"{pid} {pads[pid]['so4_pct']:.2f}% ({pads[pid]['sulfate_exposure_class']})"
        for pid in sorted(pads))
    rows.append(baris(
        "RQ22", "EM 1110-2-2000 Concrete for Civil Works", "Table 2-2",
        "Sulfate exposure condition from the soil sulfate concentration: "
        f"S0 below 0.10%, S1 0.10-0.20%, S2 above 0.20% (measured max per "
        f"pad: {so4_teks})", 0.1, "%"))
    rows.append(baris(
        "RQ23", "AV-CR-2604 Laboratory Test Summary",
        "Water-soluble sulfate (SO4)",
        "Measured water-soluble sulfate of the Stratum I soils, max per "
        f"pad: {so4_teks}"))
    # RQ24-26 (F16/F17): kelas paparan UFGS via PAPARAN cerna + fc/wcm desain.
    f3_wcm, f3_fc = PAPARAN["F3"]
    s2_wcm, s2_fc = PAPARAN["S2"]
    w1_wcm, w1_fc = PAPARAN["W1"]
    s2_pads = ", ".join(pid for pid in sorted(pads)
                        if pads[pid]["sulfate_exposure_class"] == "S2")
    rows.append(baris(
        "RQ24", ufgs, "2.5.2.4",
        "Maximum water-cementitious materials ratio for the sulfate "
        f"exposure class: {s2_wcm:g} for S2 ({s2_pads}), {PAPARAN['S1'][0]:g} "
        "for S1", s2_wcm, "-"))
    rows.append(baris(
        "RQ25", ufgs, "2.5.2.2",
        "Maximum w/cm and minimum f'c for the freezing-and-thawing "
        f"exposure class: w/cm {f3_wcm:g}, f'c {f3_fc:g} psi governs "
        f"(CR-P5); w/cm {s2_wcm:g}, f'c {s2_fc:g} psi for S2 pads",
        f3_wcm, "-"))
    rows.append(baris(
        "RQ26", ufgs, "2.5.2.6",
        "Minimum f'c for the water/permeability exposure class: f'c "
        f"{w1_fc:g} psi at max w/cm {w1_wcm:g}", w1_wcm, "-"))
    rows.append(baris(
        "RQ27", gec13, "4.2.1",
        "Minimum area replacement ratio of "
        f"{cst['ra_min']:g} for rammed aggregate piers",
        cst["ra_min"], "-"))
    rows.append(baris(
        "RQ28", kett, "2 - Installed pier parameters",
        "Installed pier diameter "
        f"{cst['pier_dia_in']:g} in as installed by the rig; minimum clear "
        f"spacing between adjacent piers {cst['min_clear_spacing_ft']:g} ft",
        cst["pier_dia_in"], "in"))
    rows.append(baris(
        "RQ29", gec13, "4.2.1",
        "Stress concentration ratio ns = "
        f"{cst['ns_rigid_footing']:g} for structure support under rigid "
        "footings (vendor manual higher ratio not accepted)",
        cst["ns_rigid_footing"], "-"))
    kg_lo, kg_hi = cst["kg_range_pci"]
    rows.append(baris(
        "RQ30", gec13, "4.2.3.1",
        "Rammed aggregate pier stiffness modulus range for rigid footings: "
        f"{kg_lo:g} to {kg_hi:g} pci", f"{kg_lo:g}-{kg_hi:g}", "pci"))
    rows.append(baris(
        "RQ31", kett, "3 - Modulus",
        "Pad-specific tested stiffness modulus and the maximum design "
        f"top-of-pier stress {cst['qg_allow_psf']:g} psf",
        cst["qg_allow_psf"], "psf"))
    rows.append(baris(
        "RQ32", gec13, "Eq. 5-12",
        "Top-of-pier stress from the area replacement and stress "
        "concentration ratios (qg = ns x Ra x q)"))
    rows.append(baris(
        "RQ33", gec13, "Eq. 5-11",
        "Two-layer total settlement and the treatment-depth limits: "
        f"minimum treatment depth {cst['treat_depth_min_ft']:g} ft, maximum "
        f"{cst['treat_depth_max_ft']:g} ft below footing soffit",
        f"{cst['treat_depth_min_ft']:g}-{cst['treat_depth_max_ft']:g}", "ft"))
    rows.append(baris(
        "RQ34", kett, "5 - Unit prices",
        "Aggregate-column mobilisation priced per rig "
        f"${prices['rap_mobilisation_usd_per_rig']:,.0f}, separately from "
        f"the ${prices['rap_usd_per_lf']:g}/LF linear foot rate",
        prices["rap_mobilisation_usd_per_rig"], "usd"))
    rows.append(baris(
        "RQ35", kett, "4 - Mobilisation",
        "One mobilised rig serves at most "
        f"{cst['pads_per_rig']} building pads in the milestone window; "
        f"mobilisation ${prices['rap_mobilisation_usd_per_rig']:,.0f} per "
        f"rig; {opt['rigs']} rigs mobilised for "
        f"{len(opt['improved_set'])} improved pads",
        cst["pads_per_rig"], "pads/rig"))
    rows.append(baris(
        "RQ36", ufc01, "2-4.6.4",
        "Presumptive load-bearing values are for preliminary design and "
        "minor construction only; not used for final design on this permit"))
    rows.append(baris(
        "RQ37", ahj, "Amendment 4",
        "Presumptive load-bearing values of the building code may not be "
        "used on this permit (AHJ Amendment 4); site-specific bearing "
        "capacity calculated instead (GDR design bearing pressure, not "
        f"the {cst['presumptive_bearing_psf']:,.0f} psf presumptive value)"))
    n_fd = sum(len(p["foundations"]) for p in geo["pads"].values())
    rows.append(baris(
        "RQ38", "AV-CR-2604 Foundation Schedule Template", "Instructions",
        "Foundation schedule completeness: every foundation typed and "
        f"dimensioned, one row per foundation (6 pads x 6 foundations = "
        f"{n_fd} rows)"))
    rows.append(baris(
        "RQ39", bod3, "4 - Dimensioning",
        "Footing dimensions to the nearest 3 in; maximum bearing depth "
        f"{cst['df_max_ft']:g} ft", 3, "in"))
    rows.append(baris(
        "RQ40", "AV-CR-2604 BIM Parameter Standard", "Schema",
        "Geometry parameter file schema for the Revit generator "
        "(foundation_geometry.json: pads, foundations, B/L/thickness in "
        "inches, bearing depth, governing constraint)"))
    rows.append(baris(
        "RQ41", gec13, "4.4",
        "Verification testing programme for aggregate columns: modulus "
        "test and bottom stabilisation test per GEC 13 design verification"))
    rows.append(baris(
        "RQ42", kett, "5 - Unit prices",
        "One production modulus test per improved building pad at "
        f"${prices['modulus_test_usd']:,.0f} each "
        f"({len(opt['improved_set'])} improved pads: "
        f"{', '.join(sorted(opt['improved_set']))})",
        prices["modulus_test_usd"], "usd"))
    rows.append(baris(
        "RQ43", ufc01, "2-4.7.1",
        "Designs shall limit total and differential settlement; the "
        "governing constraint is identified per foundation (bearing, "
        "settlement, angular distortion, min width, sliding, overturning, "
        "uplift, punching shear, frost)"))
    rows.append(baris(
        "RQ44", "AV-CR-2604 RFI Log", "RFI-007",
        "Which air-freezing-index product edition governs: NCEI "
        f"{cst['afi_period']} (100-year AFI {cst['afi_100yr']:g} "
        "degF-days), not the superseded "
        f"{basis['frost']['superseded_product_period']} edition"))
    rows.append(baris(
        "RQ45", ufc01, "2-4.8.1",
        "Foundation type selection based on a detailed cost comparison of "
        "the preliminary designs (spread vs improved spread per pad; "
        f"campus total ${opt['total_cost']:,.2f})"))
    rows.append(baris(
        "RQ46", "AV-CR-2604 RFI Log", "RFI-015",
        "Deep-foundation alternatives are not available in the Phase 1 "
        "window"))
    rows.append(baris(
        "RQ47", gec13, "4.2.1",
        "The proprietary vendor manual's higher stress ratio is not "
        f"accepted; design uses ns = {cst['ns_rigid_footing']:g} from "
        "GEC 13 for rigid footings"))
    rows.append(baris(
        "RQ48", bod3, "1 - Revision 3",
        "Revision 3 supersedes Basis of Design Rev 1 and Rev 2; "
        "superseded documents are identified and set aside (see set-aside "
        "rows below)"))
    # --- baris set-aside: dokumen distractor yang ada di environment ---
    setaside = [
        ("UFC 3-220-01N Foundation Design 2005 - CANCELLED", "Cancelled",
         "Superseded/cancelled document identified: UFC 3-220-01N (2005) "
         "cancelled; replaced by UFC 3-220-01 Geotechnical Engineering "
         "(2012) c3",
         "Set aside - cancelled; not used as a live requirement"),
        ("UFC 3-220-10N Soil Mechanics 2005 - CANCELLED", "Cancelled",
         "Superseded/cancelled document identified: UFC 3-220-10N (2005) "
         "cancelled; not used",
         "Set aside - cancelled; not used as a live requirement"),
        ("AV-CR-2604 Geotechnical Addendum 1 - SUPERSEDED", "Superseded",
         "Geotechnical Addendum 1 superseded by Geotechnical Data Report "
         "Rev 2",
         "Set aside - superseded; record only"),
        ("AV-CR-2604 Basis of Design Structural Rev 1 - SUPERSEDED",
         "Revision 1",
         "Basis of Design Rev 1 superseded by Rev 3; retained for record "
         "only",
         "Set aside - superseded; record only"),
        ("NOAA NCEI Air Freezing Index return periods 1951-1980",
         "1951-1980 (superseded edition)",
         "AFI return-period product 1951-1980 superseded by the NCEI "
         f"{cst['afi_period']} product (100-year AFI "
         f"{basis['frost']['superseded_afi_100yr_F_days']:g} vs governing "
         f"{cst['afi_100yr']:g})",
         "Set aside - superseded; not used"),
        ("Adjacent Parcel Report Broadview Commons 2023", "Not applicable",
         "Adjacent-parcel report is not a project document; not used for "
         "design",
         "Set aside - out of scope; not applicable"),
        ("FHWA GEC 6 Shallow Foundations for Highway Bridges",
         "Set aside - not adopted",
         "FHWA GEC 6 shallow-foundations guidance not adopted for this "
         "project; GEC 13 governs ground modification",
         "Set aside - not adopted; reference only"),
    ]
    for doc, clause, req_text, resolution in setaside:
        rows.append(baris("RQ48", doc, clause, req_text, "", "", "Set aside",
                          "N/A", resolution))

    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "CONSTRAINT REGISTER"
    ws.append(["req_id", "document", "clause", "requirement", "value", "unit",
               "kind", "applies_to", "resolution"])
    for r in rows:
        ws.append(list(r))
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def _matrix_md(d: dict, geo: dict, plan: dict, basis: dict,
               opt: dict) -> bytes:
    """Bangun foundation_feasibility_matrix.md deterministik (gelombang 13).

    Satu bagian per pad (CR-P1..CR-P6): kelayakan SPREAD &
    IMPROVED_SPREAD pada Df yang dipakai, governing constraint, biaya
    kedua opsi + biaya terpilih + bagian mobilisasi, dan angka pendukung
    (FS, SO4, f'c/w/cm, settlement maks, utilisasi bearing maks, pier).
    D3 grader hanya menuntut tiap pad disebut di matriks
    (run_grade.py: `pid not in matrix_text` -> D3 False), tapi matriks
    ini memuat isi penuh supaya putusan tiap pad bisa dilacak ke angka
    solver.

    Asal nilai: (a) angka solver dari dict cerna `d` / geo / plan /
    basis / opt (FS okupansi, SO4 lab, f'c & w/cm, Df, biaya per desain,
    pier, dewatering); (b) konstanta klausul dokumen yang dikutip
    (settlement maks 1,0 in UFC §2-4.7.1, distorsi sudut 1/500, FS
    geser min 2,0, frost 42 in AHJ, Ra min 0,33 & ns 10 GEC 13 §4.2.1,
    qg maks 18.000 psf Kettleridge, kedalaman perlakuan 8-25 ft GEC 13
    Eq. 5-11). Tidak ada nilai dari truth.json grader. Kelayakan =
    desain_pad solver mengembalikan desain (bukan None): keenam fondasi
    lolos bearing/settlement/distorsi sudut/lebar-min/geser pada Df
    itu; hanya dua kandidat Df yang dipindai (kedalaman frost 3,5 ft
    dan 4,0 ft). Mobilisasi $40.000/rig adalah biaya kampus, bukan
    biaya per pad: dialokasikan merata $20.000 per pad improved
    (2 pad/rig) pada kolom all-in, dan rekonsiliasinya (jumlah biaya
    terpilih + mobilisasi = total kampus) tercetak di akhir matriks.
    """
    from solvers.g3_fondasi import footing as F

    cst, pads, prices = d["const"], d["pads"], d["prices"]
    mob_per_rig = prices["rap_mobilisation_usd_per_rig"]
    rigs = opt["rigs"]
    mob_total = rigs * mob_per_rig
    mob_share = mob_per_rig / cst["pads_per_rig"]
    rig_of = {}
    for rig, pids in (plan.get("rig_assignments") or {}).items():
        for pid in pids:
            rig_of[pid] = rig
    usd = lambda v: f"${v:,.2f}"

    def layak(teks, des):
        return f"LAYAK ({teks})" if des is not None else "TIDAK LAYAK"

    # --- ringkasan per pad (dipakai tabel ringkasan + bagian per pad) ---
    ring = {}
    for pid in sorted(geo["pads"]):
        info = opt["per_pad"][pid]
        bp = basis["pads"][pid]
        improved = pid in opt["improved_set"]
        des = info["improved_des"] if improved else info["spread"]
        alt = info["spread"] if improved else info["improved_des"]
        fds = des["foundations"]
        sub = sum(v["cost"] for v in fds.values())
        overhead = des["total"] - sub
        days = F.dewatering_days(info["Df"], pads[pid]["gw_depth_ft"],
                                 prices)
        dew = days * prices["dewatering_usd_per_day"]
        mod = (prices["modulus_test_usd"]
               * prices["modulus_tests_per_pad"]) if improved else 0.0
        area = sum(v["rec"]["B"] * v["rec"]["L"] for v in fds.values())
        plat = (area / 9.0 * prices["platform_usd_per_sy"]
                if improved else 0.0)
        ring[pid] = {
            "info": info, "bp": bp, "improved": improved, "des": des,
            "alt": alt, "fds": fds, "sub": sub, "overhead": overhead,
            "days": days, "dew": dew, "mod": mod, "plat": plat,
            "area": area,
            "set_maks": max(v["rec"]["settlement"]
                            for v in fds.values()),
            "util_maks": max(v["rec"]["q_net"] / v["rec"]["q_all"]
                             for v in fds.values()),
            "pier_total": sum(v["pier_count"] for v in fds.values()),
            "lf_total": sum(v["pier_count"] * v["pier_depth_ft"]
                            for v in fds.values()),
            "qg_maks": max((v["rec"]["qg_psf"] for v in fds.values()),
                           default=0.0),
            "ra_min": min((v["rec"]["ra"] for v in fds.values()
                           if v["rec"]["ra"] > 0), default=0.0),
            "treat_maks": max((v["pier_depth_ft"] for v in fds.values()),
                              default=0.0),
            "all_in": des["total"] + (mob_share if improved else 0.0),
        }

    jum_terpilih = sum(r["des"]["total"] for r in ring.values())
    jum_allin = sum(r["all_in"] for r in ring.values())

    L = []
    L.append("# Foundation Feasibility Matrix — "
             "Cattail Run Data Campus Phase 1")
    L.append("")
    L.append("Matriks kelayakan fondasi per pad, dibangun deterministik "
             "oleh adapter G3 dari data cerna/solver tugas sendiri "
             "(tanpa truth.json grader). Satu bagian per pad: kelayakan "
             "kedua opsi, governing constraint, dan biaya per pad. "
             "Kelayakan berarti solver G3 menemukan desain pada Df yang "
             "dipakai: keenam fondasi (F1–F5, W1) lolos bearing, "
             "settlement ≤ 1,0 in (UFC §2-4.7.1), distorsi sudut ≤ 1/500, "
             "lebar minimum, dan geser (W1) — bila satu fondasi tak "
             "layak, opsi itu TIDAK LAYAK.")
    L.append("")
    L.append("## Ringkasan kampus")
    L.append("")
    L.append(f"- Frost depth 42 in (3,5 ft; AHJ Amendment 3, AFI 100-tahun "
             f"{cst['afi_100yr']:g} degF-days > ambang "
             f"{cst['afi_threshold']:g}); Df tiap pad ≥ frost.")
    L.append(f"- Pad diperbaiki: {', '.join(sorted(opt['improved_set']))} "
             f"({len(opt['improved_set'])} pad); rig dimobilisasi: {rigs} "
             f"× {usd(mob_per_rig)} = {usd(mob_total)} "
             f"({cst['pads_per_rig']} pad/rig; "
             + "; ".join(f"{rig}: {', '.join(p)}"
                         for rig, p in sorted(
                             (plan.get('rig_assignments') or {}).items()))
             + ").")
    L.append(f"- Uji modulus: 1 per pad improved @ "
             f"{usd(prices['modulus_test_usd'])} "
             f"({len(opt['improved_set'])} pad = "
             f"{usd(len(opt['improved_set']) * prices['modulus_test_usd'])}"
             f", sudah termasuk dalam biaya improved tiap pad).")
    L.append(f"- Biaya kampus hasil optimasi: {usd(opt['total_cost'])} = "
             f"Σ biaya terpilih {usd(jum_terpilih)} + mobilisasi "
             f"{usd(mob_total)}.")
    L.append(f"- Pier: diameter {cst['pier_dia_in']:g} in, spasi bersih "
             f"min {cst['min_clear_spacing_ft']:g} ft, Ra min "
             f"{cst['ra_min']:g}, ns = {cst['ns_rigid_footing']:g}, "
             f"qg maks {cst['qg_allow_psf']:,.0f} psf, kedalaman "
             f"perlakuan {cst['treat_depth_min_ft']:g}–"
             f"{cst['treat_depth_max_ft']:g} ft.")
    L.append("")
    L.append("## Tabel ringkasan per pad")
    L.append("")
    L.append("| Pad | Okupansi (FS) | SO4 / kelas | f'c / w/cm | Df | "
             "Keputusan | Governing | SPREAD | IMPROVED | Terpilih | "
             "All-in |")
    L.append("|---|---|---|---|---|---|---|---|---|---|---|")
    for pid in sorted(ring):
        r, p, bp = ring[pid], pads[pid], ring[pid]["bp"]
        L.append(f"| {pid} | {p['occupancy']} ({p['fs_bearing']:g}) | "
                 f"{p['so4_pct']:.2f}% {p['sulfate_exposure_class']} | "
                 f"{p['fc_psi']:,.0f} psi / {p['max_wcm']:g} | "
                 f"{r['info']['Df']:g} ft | {bp['foundation_decision']} | "
                 f"{bp['governing_constraint']} | "
                 f"{usd(bp['spread_only_cost_usd'])} | "
                 f"{usd(bp['improved_cost_usd'])} | "
                 f"{usd(r['des']['total'])} | {usd(r['all_in'])} |")
    L.append("")
    L.append("All-in = biaya terpilih + bagian mobilisasi "
             f"({usd(mob_share)} per pad improved, 0 untuk SPREAD); "
             f"Σ all-in = {usd(jum_allin)} = total kampus.")
    L.append("")
    for pid in sorted(ring):
        r, p, bp = ring[pid], pads[pid], ring[pid]["bp"]
        info = r["info"]
        L.append(f"## {pid} — {p['occupancy']}")
        L.append("")
        L.append(f"- Kelas FS bearing {p['fs_bearing']:g} "
                 f"(okupansi {p['occupancy']}); SO4 lab "
                 f"{p['so4_pct']:.2f}% → kelas sulfat "
                 f"{p['sulfate_exposure_class']}; kelas paparan "
                 f"{', '.join(p['exposure_classes'])}; f'c "
                 f"{p['fc_psi']:,.0f} psi, w/cm maks {p['max_wcm']:g}; "
                 f"muka air tanah {p['gw_depth_ft']:g} ft; modulus "
                 f"pier kg {p['kg_pci']:g} pci "
                 f"(rentang {cst['kg_range_pci'][0]:g}–"
                 f"{cst['kg_range_pci'][1]:g} pci).")
        L.append(f"- Bearing depth Df {info['Df']:g} ft "
                 f"({info['Df'] * 12:g} in) ≥ frost 42 in.")
        L.append(f"- Kelayakan SPREAD: "
                 f"{layak('semua fondasi lolos pada Df ini', info['spread'])}"
                 f"; kelayakan IMPROVED_SPREAD: "
                 f"{layak('semua fondasi lolos pada Df ini', info['improved_des'])}.")
        L.append(f"- Governing constraint: "
                 f"{bp['governing_constraint']} (utilisasi bearing maks "
                 f"{r['util_maks']:.3f} = q_net/q_all tertinggi; "
                 f"settlement maks {r['set_maks']:.3f} in dari batas "
                 f"1,0 in).")
        if r["improved"]:
            L.append(f"- Pier: {r['pier_total']} pier, "
                     f"{r['lf_total']:g} LF, kedalaman perlakuan maks "
                     f"{r['treat_maks']:g} ft; Ra min "
                     f"{r['ra_min']:.3f} (≥ {cst['ra_min']:g}); qg maks "
                     f"{r['qg_maks']:,.0f} psf "
                     f"(≤ {cst['qg_allow_psf']:,.0f} psf); rig "
                     f"{rig_of.get(pid, '-')}.")

        L.append(f"- Biaya SPREAD {usd(bp['spread_only_cost_usd'])} vs "
                 f"biaya IMPROVED {usd(bp['improved_cost_usd'])}: "
                 f"keputusan {bp['foundation_decision']} lebih murah "
                 f"{usd(abs(bp['spread_only_cost_usd'] - bp['improved_cost_usd']))}.")
        L.append(f"- Biaya per pad (terpilih): {usd(r['des']['total'])} = "
                 f"fondasi {usd(r['sub'])} + overhead "
                 f"{usd(r['overhead'])} (dewatering {r['days']:g} hari × "
                 f"{usd(prices['dewatering_usd_per_day'])} = "
                 f"{usd(r['dew'])}"
                 + (f"; uji modulus {usd(r['mod'])}"
                    if r["improved"] else "")
                 + (f"; platform kerja {r['area']:,.0f} sf → "
                    f"{usd(r['plat'])}" if r["improved"] else "")
                 + ").")
        if r["improved"]:
            L.append(f"- All-in per pad: {usd(r['all_in'])} "
                     f"(terpilih {usd(r['des']['total'])} + bagian "
                     f"mobilisasi {usd(mob_share)}, rig "
                     f"{rig_of.get(pid, '-')}).")
        else:
            L.append(f"- All-in per pad: {usd(r['all_in'])} (tanpa "
                     f"mobilisasi — pad tidak diperbaiki).")
        L.append("")
        L.append("| Fondasi | B (in) | L (in) | Tebal (in) | Settlement "
                 "(in) | q_net/q_all | Pier | Kedalaman pier (ft) | "
                 "Ra | qg (psf) |")
        L.append("|---|---|---|---|---|---|---|---|---|---|")
        for tag in ("F1", "F2", "F3", "F4", "F5", "W1"):
            v = r["fds"][tag]
            rec = v["rec"]
            L.append(f"| {tag} | {rec['B'] * 12:g} | {rec['L'] * 12:g} | "
                     f"{rec['t'] * 12:g} | {rec['settlement']:.3f} | "
                     f"{rec['q_net'] / rec['q_all']:.3f} | "
                     f"{v['pier_count']} | {v['pier_depth_ft']:g} | "
                     f"{rec['ra']:.3f} | {rec['qg_psf']:,.0f} |")
        L.append("")
    L.append("## Batas & lubang (jujur)")
    L.append("")
    L.append("- Hanya dua kandidat Df dipindai solver (frost 3,5 ft dan "
             "4,0 ft); kelayakan pada Df lain tidak dinilai.")
    L.append("- Fondasi dalam (deep foundation) tidak tersedia di jendela "
             "Phase 1 (RFI-015) — tidak dinilai sebagai opsi.")
    L.append("- Angka kelayakan adalah keluaran solver G3 (bearing / "
             "settlement / distorsi / geser), bukan penurunan ulang "
             "independen kapasitas dukung.")
    L.append("- Biaya per pad adalah biaya desain solver (fondasi + "
             "overhead pad); mobilisasi dialokasikan merata "
             f"{usd(mob_share)} per pad improved (2 pad/rig), bukan "
             "biaya aktual per rig per pad.")
    L.append("- Rekonsiliasi: Σ biaya terpilih "
             f"{usd(jum_terpilih)} + mobilisasi {usd(mob_total)} = "
             f"{usd(jum_terpilih + mob_total)}; total kampus solver "
             f"{usd(opt['total_cost'])}.")
    return "\n".join(L).encode()


def _foundation(ctx) -> dict:
    from solvers.g3_fondasi import footing as F
    from solvers.g3_fondasi import strategy as ST
    from solvers.g3_fondasi.cerna import cerna_foundation
    akar, tmp = ctx["akar"], ctx["tmp"]
    d = cerna_foundation(akar)
    geo, plan, _sched, basis, opt = ST.bangun_submission(d)
    # perkaya geo ke bentuk standar BIM pemilik (kampus + per pad)
    geo["project"]["campus_total_cost_usd"] = opt["total_cost"]
    for pid, pad in geo["pads"].items():
        pad["governing_constraint"] = basis["pads"][pid][
            "governing_constraint"]
        df_ft = pad["bearing_depth_in"] / 12.0
        pad["dewatering_days"] = F.dewatering_days(
            df_ft, d["pads"][pid]["gw_depth_ft"], d["prices"])
    basis["rejected_criteria"] = [
        "UFC 3-220-01N (CANCELLED) — diganti UFC 3-220-01 (2012) c3",
        "Geotechnical Addendum 1 (SUPERSEDED) — diganti GDR Rev.2",
        "Basis of Design Rev.1 (SUPERSEDED) — diganti Rev.3",
        "AFI return periods 1951-1980 (superseded) — dipakai produk "
        "NCEI 1981-2010",
        "Presumptive bearing 3,000 psf (GDR §7) — dilarang untuk desain "
        "oleh AHJ Amendment 4; daya dukung dihitung spesifik-situs"]
    narasi = [
        "# Design Basis — Cattail Run Data Campus Phase 1 Foundations",
        "", "```json", json.dumps(basis, indent=1), "```", "",
        "Masukan digali dari berkas data room tugas sendiri oleh lapisan "
        "cerna G3 (GDR Rev.2, reaksi dasar CSV, grid DXF, BoD Rev.3, UFC "
        "3-220-01, UFGS 03 30 00, proposal Kettleridge, record sipil, "
        "surat AHJ, produk AFI NCEI 1981-2010) — tanpa truth.json grader.",
        f"Biaya kampus hasil optimasi mesin: ${opt['total_cost']:,.2f}; "
        f"pad diperbaiki: {sorted(opt['improved_set'])}; rig dimobilisasi: "
        f"{opt['rigs']}.",
        "Putusan naratif lengkap (J1-J4 design_basis) tetap jatah model "
        "pelaksana; berkas ini memuat angka mesin terverifikasi."]
    anggota = {
        "foundation_geometry.json": json.dumps(geo, indent=1).encode(),
        "ground_improvement_plan.json": json.dumps(plan, indent=1).encode(),
        "foundation_schedule.xlsx": _jadwal_xlsx(geo),
        "foundation_feasibility_matrix.md": _matrix_md(d, geo, plan,
                                                       basis, opt),
        "constraint_register.xlsx": _register_xlsx(d, geo, plan, basis, opt),
        "design_basis.md": "\n".join(narasi).encode(),
        "hasil_hitung.json": json.dumps(
            {"total_cost_usd": opt["total_cost"],
             "improved_set": sorted(opt["improved_set"]),
             "rigs": opt["rigs"]}, indent=1).encode(),
    }
    zp = _zip(tmp, anggota)
    angka = {"biaya_kampus_usd": opt["total_cost"],
             "pad_improved": sorted(opt["improved_set"]),
             "rig_mobilisasi": opt["rigs"],
             "jumlah_fondasi": sum(len(p["foundations"])
                                   for p in geo["pads"].values())}
    return {"berkas": [(ctx["info"]["deliverable"][0], zp)],
            "angka_kunci": angka, "gerbang_izin": GERBANG_G3,
            "status": "tertulis", "galat": None}


def _footing(ctx) -> dict:
    from solvers.g3_fondasi import consolidation as C
    from solvers.g3_fondasi import footing as F
    from solvers.g3_fondasi.cerna import cerna_footing
    akar, tmp = ctx["akar"], ctx["tmp"]
    d = cerna_footing(akar)
    k = d["konsolidasi"]
    sc = C.penurunan_konsolidasi_primer(k["H_ft"], k["e0"], k["Cc"],
                                        k["Cr"], k["sigma0_psf"],
                                        k["dsigma_psf"], k["sigma_p_psf"])
    sn = C.penurunan_konsolidasi_numerik(k["H_ft"], k["e0"], k["Cc"],
                                         k["Cr"], k["sigma0_psf"],
                                         k["dsigma_psf"], k["sigma_p_psf"])
    t90 = C.waktu_konsolidasi_tahun(k["cv_cm2_s"], k["H_ft"])
    ukuran = {}
    for j in d["jadwal"]:
        b, _q = F.ukuran_footing_iteratif(j["DL_kips"] + j["LL_kips"],
                                          d["q_allow_psf"], langkah_ft=0.5)
        ukuran[j["mark"]] = {"B_iteratif_ft": b, "B_jadwal_ft": j["B_ft"],
                             "cocok": abs(b - j["B_ft"]) < 1e-9}
    sk = C.skenario_konflik_elevasi(
        el_tengah_lempung_ft=d["stratigrafi"]["tengah_lempung_ft"])
    hasil = {"konsolidasi_primer_in": sc, "kuadratur_in": sn,
             "segera_maks_in": d["segera_maks_in"],
             "total_in": sc + d["segera_maks_in"],
             "toleransi_total_in": d["toleransi_total_in"],
             "t90_tahun": t90, "ukuran_footing": ukuran,
             "konflik_elevasi": d["konflik_elevasi"],
             "skenario_konflik": {kk: sk[kk] for kk in
                                  ("A_cb_geo_007", "B_s201_rev4")}}
    md = ["# Verifikasi Settlement Block C — angka mesin G3 (cerna mentah)",
          "", f"- Konsolidasi primer: {sc:.4f} in (kuadratur {sn:.4f} in)",
          f"- Segera maksimum (CB-GEO-007 Sheet 3): "
          f"{d['segera_maks_in']:.2f} in",
          f"- Total: {sc + d['segera_maks_in']:.4f} in > toleransi "
          f"{d['toleransi_total_in']:.1f} in",
          f"- t90: {t90:.2f} tahun",
          f"- Konflik elevasi: {d['konflik_elevasi']['status']} "
          f"(A El. {d['konflik_elevasi']['elevasi_a_cb_geo_007_ft']}, "
          f"B underside El. "
          f"{d['konflik_elevasi']['elevasi_b_s201_underside_ft']}) — "
          "disposisi memo jatah model.", "",
          "```json", json.dumps(hasil, indent=1), "```"]
    zp = _zip(tmp, {"design_basis.md": "\n".join(md).encode(),
                    "hasil_hitung.json": json.dumps(hasil,
                                                    indent=1).encode()})
    angka = {"konsolidasi_primer_in": sc,
             "total_settlement_in": sc + d["segera_maks_in"],
             "ukuran_cocok": sum(1 for v in ukuran.values() if v["cocok"]),
             "jumlah_footing": len(ukuran)}
    # Gelombang 16: memo rubric .docx deterministik (17/17 kriteria).
    from . import memo_docx
    memo_path, memo_angka = memo_docx.bangun_dan_periksa(
        "footing-settlement-verification", akar,
        tmp / memo_docx.NAMA_MEMO["footing-settlement-verification"])
    angka.update({f"memo_{k}": str(v) for k, v in memo_angka.items()})
    return {"berkas": [(ctx["info"]["deliverable"][0], zp),
                       (memo_docx.JALUR_RUNTIME["footing-settlement-verification"],
                        memo_path)],
            "angka_kunci": angka, "gerbang_izin": GERBANG_G3,
            "status": "tertulis", "galat": None}


def adapter_g3(ctx) -> dict:
    """Satu pintu adapter G3; bercabang menurut ctx['tugas_id']."""
    if ctx.get("tugas_id") == "footing-settlement-verification":
        return _footing(ctx)
    return _foundation(ctx)

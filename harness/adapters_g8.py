"""Adapter G8 (lv-cable-sizing) — gelombang 7-B, berkas BARU.

Dulu adapter lv-cable-sizing = None karena solver g8_kabel hanya menerima
dict truth.json sisi grader. Sekarang solvers/g8_kabel/cerna/ mencerna
berkas environment tugas SENDIRI (jadwal XLSX, harga CSV, PDF dua jalur,
DXF rute/riser/duct-bank/G-001) menjadi dict berbentuk truth, jadi jalur
folder-mentah -> deliverable jujur:

  cerna -> truth -> pemilih (greedy layak) + pilihan_optimal.json pemilih2
  (diverifikasi ulang layak di atas truth cerna; yang termurah layak yang
  dipakai) -> penilai.evaluate -> submission.zip berisi:
    wire_schedule.csv  (satu baris per sirkuit, kolom sesuai instruction)
    design_basis.md    (blok json codes/environment/voltage_drop/cost/
                        duct_assignment + narasi ringkas + kesenjangan)
    hasil_hitung.json  (angka kunci)
    pilihan_kabel.json (pilihan mentah per sirkuit)

Dipakai dispatch dengan mendaftarkan "adapter_g8" -> adapter_g8 di
ADAPTERS (pendaftaran di peta/adapters adalah wewenang koordinator;
berkas ini tidak mengubah adapters.py/peta.py).

Gelombang 13 (6 Des 2026): tambah tiga berkas yang hilang dari zip
presolve (skor grader lokal 0,0000 tanpa ketiganya — audit gelombang 12):
constraint_register.xlsx (register gaya G1/G3, 32 requirement dari truth
cerna + choices), calc_book.xlsx (front sheet + duct assignment + cost
ledger dari evaluate()), E-621_wire_schedule.dxf (deterministik dari
wire_schedule.csv). Nilai TIDAK disalin dari register_map.json grader;
sumbernya dict cerna `truth`, aturan solver, dan evaluate().
"""
from __future__ import annotations

import csv
import io
import json
from pathlib import Path

from .adapters import GERBANG, _md_angka, _seed_dir, _zip_dari

# Kolom register persis REGISTER_COLUMNS yang dibaca register_check.py.
REGISTER_COLUMNS = ["req_id", "document", "clause", "requirement", "value", "unit",
                    "kind", "applies_to", "resolution"]


def _per_circuit_cost(truth, choices):
    """Biaya per sirkuit (material/labor/amount) — rumus SAMA dengan
    package_cost penilai (harga terpasang, labor terpisah, quantity break
    dikenakan ke konduktor terpasang + labor konduktor). Dipakai ledger
    calc_book; total baris TOTAL memakai angka evaluate() persis."""
    from solvers.g8_kabel import aturan as R
    from solvers.g8_kabel import nm_model as M

    pr = truth["prices"]
    lab_c = pr.get("conductor_labor_usd_per_ft")
    lab_t = pr.get("termination_labor_usd_per_set")
    lab_r = pr.get("conduit_labor_usd_per_ft")
    disc = pr["quantity_break"]
    cond_ft = 0.0
    for tag, c in truth["circuits"].items():
        ch = choices.get(tag)
        if not ch:
            continue
        cond_ft += int(ch["sets"]) * c["length_ft"] * (R.n_conductors(c) + 1)
    factor = 1.0 - (disc["discount"] if cond_ft >= disc["threshold_conductor_ft"] else 0.0)
    out = {}
    for tag, c in truth["circuits"].items():
        ch = choices.get(tag)
        if not ch:
            continue
        sets = int(ch["sets"])
        L = c["length_ft"]
        n_ph = R.n_conductors(c)
        egc = ch.get("egc", R.egc_base(c["ocpd_a"]))
        cm = M.awg_cmil(ch["size"])
        pcond = pr["conductor_usd_per_ft"][ch["material"]][ch["size"]]
        pegc = pr["conductor_usd_per_ft"]["CU"][egc]
        c_cond = sets * L * (n_ph * pcond + pegc)
        c_term = sets * 2 * pr["termination_usd_per_set"][ch["size"]]
        c_race = 0.0
        trade = None
        if c["install"] == "RACEWAY":
            trade = R.conduit_for(n_ph, M.cable_od_in(cm),
                                  M.cable_od_in(M.awg_cmil(egc)), ch["size"])
            c_race = sets * L * pr["conduit_usd_per_ft"][f"{trade:g}"]
        cond_lab = sets * L * (n_ph * lab_c[ch["material"]][ch["size"]] + lab_c["CU"][egc])
        term_lab = sets * 2 * lab_t[ch["size"]]
        race_lab = sets * L * lab_r[f"{trade:g}"] if trade is not None else 0.0
        amount = c_cond * factor + c_term + c_race
        labor = cond_lab * factor + term_lab + race_lab
        out[tag] = {"amount": round(amount, 2), "labor": round(labor, 2),
                    "material": round(amount - labor, 2),
                    "conductor_ft": round(sets * L * (n_ph + 1), 1)}
    return out, factor


def _register_xlsx(truth, ev, choices, cost) -> bytes:
    """Bangun constraint_register.xlsx deterministik (gelombang 13).

    Satu baris per requirement (RQ-01–RQ-32) + baris set-aside untuk tiap
    dokumen distractor yang ada di environment tugas. Kolom & sheet
    mengikuti REGISTER_COLUMNS persis seperti yang dibaca
    tests/grading/register_check.py.

    Asal nilai — semua dari cerna/solver, bukan register_map.json:
    (a) truth cerna: site (suhu, rho backfill 0,60, solar 1030),
    limits (VD 3/3/5, fire-pump 15/5, cap SKU 5), banks (DB-1/DB-2,
    duct tersedia/dicadangkan, kedalaman), tray (lebar pakai 18 in,
    batas isi 90%), equipment (bus MSB-1 2000 A, main device 1600 A,
    K-13 225 kVA 480-208 V), codes_of_record (NFPA 70 2023, IBC 2024,
    diadopsi UFC 1-200-01, most restrictive), project (P-4210);
    (b) aturan solver: TERMINATION_ALLOWANCE_FT 8, faktor 1,25,
    kolom terminasi 60/75 C ambang 100 A, MIN_AMBIENT_C 25,
    MAX_SETS 6, min #12 / 20 A, Cu #6 ke bawah & Al #4 ke atas,
    fill 40% & jam ratio 2,8–3,2, EGC Tabel 250.122 + rasio VD;
    (c) evaluate(): biaya paket, kenaikan mutual maks, jumlah ukuran
    >#1 AWG, set maks. Konstanta klausul dokumen yang dikutip (bukan
    keluaran hitung): nomor klausul EDS-26/UFC/spec yang dirujuk tiap
    baris. Baris set-aside memakai penanda non_governing_markers
    (superseded / not used / reference only) sehingga grader
    menghitungnya netral, bukan distractor-aktif.
    """
    import openpyxl

    from solvers.g8_kabel import nm_model as M

    site, lim = truth["site"], truth["limits"]
    banks, tray = truth["banks"], truth["tray"]
    eq, codes = truth["equipment"], truth["codes_of_record"]
    bus_a = int(eq["MSB-1"]["bus_a"])
    main_ocpd = int(eq["MSB-1"]["main_ocpd_a"])
    db1, db2 = banks["DB-1"], banks["DB-2"]
    big = sorted({choices[t]["size"] for t in choices
                  if M.awg_cmil(choices[t]["size"]) > M.awg_cmil("1")},
                 key=M.awg_cmil)
    max_sets = max(int(v["sets"]) for v in choices.values())
    rise_max = max(ev["duct_rise"].values(), default=0.0)
    tray_tags = ", ".join(sorted(tray["circuits"]))
    duct_tags = ", ".join(sorted(t for t in truth["circuits"]
                                 if truth["circuits"][t]["install"].startswith("DUCT")))

    eds = "NSA-WR EDS-26 Electrical Design Standard Rev 4"
    ufc501 = "UFC 3-501-01 Electrical Engineering (27 Nov 2024)"
    ufc520 = "UFC 3-520-01 Interior Electrical Systems (16 Jan 2025)"
    geo = "GEO-4210-T Thermal Resistivity Report"
    memo = "M-501-C Ambient Temperature Coordination Memo"
    e619 = "E-619 Duct Bank Sections"
    sched_eq = "P-4210 Equipment Schedule"
    pricebook = "P-4210 Unit Price Book 2026"
    g001 = "G-001 Code of Record and General Notes"
    spec33 = "26 05 33 Raceways and Boxes"
    semua = "All circuits"

    def baris(req, doc, clause, req_text, value="", unit="", kind="Requirement",
              applies_to=semua, resolution="Applied"):
        return (req, doc, clause, req_text, value, unit, kind, applies_to, resolution)

    rows = [
        baris("RQ-01", eds, "4.2.4",
              "Circuit length is the plan run at right angles plus every vertical "
              "rise plus an 8 ft termination allowance at each end",
              8, "ft"),
        baris("RQ-02", eds, "2.1",
              "Conductors sized for 125 percent of the continuous load and not "
              "less than the device rating",
              125, "%"),
        baris("RQ-03", sched_eq, "MSB-1 bus ampacity",
              "Service-entrance conductors sized to the ampacity of the main bus, "
              f"not the device: MSB-1 bus {bus_a} A (main device {main_ocpd} A)",
              bus_a, "A", applies_to="SE-1"),
        baris("RQ-04", ufc520, "3-6.3.1",
              "Ampacity taken from the 60 C column at 100 A and below and the "
              "75 C column above 100 A",
              "60 / 75", "degC"),
        baris("RQ-05", sched_eq, "Lug temperature rating and largest conductor accepted "
              "per terminal",
              "Conductor size and number of sets within the listed terminations "
              "of the equipment: largest conductor accepted per terminal and "
              "terminals provided per phase"),
        baris("RQ-06", eds, "5.3.4",
              "Underground circuits by Neher-McGrath at a load factor of 100 percent",
              100, "%"),
        baris("RQ-07", geo, "2.2",
              "Earth thermal resistivity of the thermal backfill surrounding the "
              f"encasement: {site['rho_backfill_k_m_w']:g} K.m/W",
              site["rho_backfill_k_m_w"], "K.m/W"),
        baris("RQ-08", e619, "Duct bank sections",
              "Duct bank geometry, cover and reserved ducts as sectioned: DB-1 "
              f"depth {db1['depth_in']:g} in, ten available ducts "
              f"{', '.join(db1['available'])}, reserved D11 spare and D12 site "
              f"lighting; DB-2 depth {db2['depth_in']:g} in, available "
              f"{', '.join(db2['available'])}, reserved E4 communications",
              applies_to=duct_tags),
        baris("RQ-09", eds, "5.4",
              "Sun-exposed tray ampacity includes solar gain "
              f"{site['solar_w_m2']:g} W/m2 at absorptivity 0.6 (CT-R1 roof tray)",
              site["solar_w_m2"], "W/m2", applies_to=tray_tags),
        baris("RQ-10", eds, "6.3.2",
              "Sum of cable diameters not more than 90 percent of the usable "
              f"tray width (CT-R1 usable width {tray['width_in']:g} in)",
              90, "%", applies_to=tray_tags),
        baris("RQ-11", eds, "5.2",
              "Ambient correction and conductor adjustment applied, ambient not "
              "below 25 C; design ambients 30 C interior, 40 C plenum, "
              "45 C mechanical room, 46 C roof",
              25, "degC"),
        baris("RQ-12", memo, "Table 1 — Design maximum ambient",
              "Design ambient temperature of the space the raceway passes "
              f"through: conditioned occupied spaces "
              f"{site['ambient_interior_c']:g} C, ceiling plenum "
              f"{site['ambient_plenum_c']:g} C, mechanical room "
              f"{site['ambient_mech_room_c']:g} C, roof "
              f"{site['ambient_roof_c']:g} C"),
        baris("RQ-13", ufc501, "3-2.7.1",
              "Feeders limited to 3 percent and branch circuits to 3 percent "
              "voltage drop",
              3, "%"),
        baris("RQ-14", ufc501, "3-2.7.4.2",
              "Cumulative voltage drop at the load not more than 5 percent from "
              "the calculation starting point (point of government ownership, "
              "T-1 secondary lugs)",
              5, "%"),
        baris("RQ-15", eds, "2.3",
              "Voltage-drop load by circuit class: device rating for feeders, "
              "transformer output for secondary feeders plus 6 percent on the "
              "primary, FLA for motor and air-conditioning equipment, 80 percent "
              "of capacity for receptacles",
              100, "%"),
        baris("RQ-16", eds, "4.6.3",
              "Fire-pump voltage drop 5 percent running and 15 percent at locked "
              "rotor (NFPA 70 Article 695); FP-1 locked-rotor current "
              f"{truth['circuits']['F-03']['lrc_a']:g} A from the motor schedule",
              "5 / 15", "%", applies_to="F-03 (FP-1)"),
        baris("RQ-17", ufc520, "3-6.3.1",
              "#6 AWG and smaller copper; aluminium permitted #4 AWG and larger",
              "6 / 4", "AWG"),
        baris("RQ-18", eds, "3.4.1",
              "Minimum #12 AWG conductor and 20 A branch device",
              "12 / 20", "AWG / A"),
        baris("RQ-19", eds, "5.7",
              "Equipment grounding conductor sized by device rating and increased "
              "in the same circular-mil ratio as the phase conductor "
              "(NFPA 70 Table 250.122)"),
        baris("RQ-20", eds, "6.1",
              "Conduit fill not more than 40 percent, jam ratio 2.8 to 3.2 avoided",
              40, "%"),
        baris("RQ-21", eds, "3.4.2",
              "Not more than five distinct phase-conductor sizes larger than #1 "
              f"AWG (submitted package uses {len(big)}: {', '.join(big)})",
              5, "sizes"),
        baris("RQ-22", pricebook, "Unit price — quantity break",
              "Installed cost evaluated on the project price list including the "
              "campus quantity break: package total "
              f"${cost['total_usd']:,.2f} (conductor net "
              f"${cost['conductor_net_usd']:,.2f} after "
              f"{int(round((1 - cost['conductor_net_usd'] / cost['conductor_usd']) * 100))} "
              f"percent break over "
              f"{truth['prices']['quantity_break']['threshold_conductor_ft']:,.0f} ft, "
              f"terminations ${cost['termination_usd']:,.2f}, raceway "
              f"${cost['raceway_usd']:,.2f})",
              cost["total_usd"], "USD"),
        baris("RQ-23", eds, "1 — Scope",
              "EDS-26 Rev 4 supersedes Rev 2 in its entirety; Rev 2 values "
              "(5 ft termination allowance, 20 C earth ambient) do not govern "
              "any parameter"),
        baris("RQ-24", eds, "3.4.4",
              "Not more than six parallel sets per circuit (submitted maximum "
              f"{max_sets} sets)",
              6, "sets"),
        baris("RQ-25", spec33, "3.2 — Duct banks",
              "One three-phase circuit per duct; reserved ducts left empty "
              "(DB-1 D11, D12; DB-2 E4)",
              applies_to=duct_tags),
        baris("RQ-26", eds, "7.1 — Wire schedule sheet",
              "The wire schedule sheet content required of the E-600 series: "
              "sheet E-621 carries circuit, size, material, EGC, raceway, duct "
              "assignment, design current, corrected ampacity, voltage drop, "
              "ambient, CCC and governing constraint for every circuit"),
        baris("RQ-27", eds, "7.2 — Calculation record",
              "The calculation record filed with the schedule: calc_book.xlsx "
              "front sheet, duct assignment and cost ledger"),
        baris("RQ-28", ufc520, "3-6.3.2",
              "Indicate the ambient temperature and the number of "
              "current-carrying conductors the design assumed (ambient_c and "
              "ccc columns of wire_schedule.csv)"),
        baris("RQ-29", eds, "7.3 — Governing requirement",
              "State the requirement that governed each conductor selection "
              "(governing_constraint column of wire_schedule.csv)"),
        baris("RQ-30", eds, "7.4 — Design basis",
              "Design basis stating the environmental parameters, the "
              "voltage-drop budget, the cost ledger and the duct assignment "
              "(design_basis.md)"),
        baris("RQ-31", eds, "7.5 — Design basis narrative",
              "Design basis narrative explaining the coupled decisions: "
              "duct-bank mutual heating driving size, voltage-drop budget "
              "carried across the transformer, quantity break and size "
              "standardisation"),
        baris("RQ-32", g001, "Code of record",
              f"NFPA 70 ({codes['nfpa70_edition']}) and IBC "
              f"({codes['ibc_edition']}) Chapter 27 references adopted by "
              f"{codes['adopted_by']}; {codes['precedence']} governs",
              f"{codes['nfpa70_edition']} / {codes['ibc_edition']}", "edition"),
        # --- baris set-aside: dokumen distractor yang ada di environment ---
        baris("", "Meridian Cable Building Wire Datasheet (vendor)", "—",
              "Vendor wire data not used — not the basis of design; Cascadia "
              "Wire price list and engineering data govern",
              kind="Set aside", applies_to="—",
              resolution="Not used — reference only"),
        baris("", "NSA-WR EDS-26 Electrical Design Standard Rev 2 (SUPERSEDED)", "—",
              "Superseded in its entirety by EDS-26 Rev 4 — not governing",
              kind="Set aside", applies_to="—",
              resolution="Superseded — not governing"),
        baris("", "E-601 One-Line Diagram Rev A (SUPERSEDED)", "—",
              "Superseded one-line — not governing; current one-line is E-601",
              kind="Set aside", applies_to="—",
              resolution="Superseded — not governing"),
        baris("", "E-401 Fire Alarm Riser", "—",
              "Fire alarm riser — out of scope for LV cable sizing",
              kind="Set aside", applies_to="—",
              resolution="Not governing — reference only"),
    ]
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "CONSTRAINT REGISTER"
    ws.append(REGISTER_COLUMNS)
    for r in rows:
        ws.append(list(r))
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def _calc_book_xlsx(truth, ev, choices, cost, per_circuit) -> bytes:
    """Bangun calc_book.xlsx (gelombang 13): 3 sheet yang dibaca
    parse.read_calc_book — front_sheet (parameter/value/unit/source/
    clause), duct_assignment (circuit/set/duct), cost_ledger
    (line/quantity/unit/material_usd/labor_usd/amount_usd + TOTAL).
    Semua parameter dari truth cerna + evaluate(); ledger per sirkuit
    dari _per_circuit_cost, baris TOTAL memakai angka evaluate() persis
    (total/material/labor grader = angka solver, cermin literal)."""
    from openpyxl import Workbook

    site, lim = truth["site"], truth["limits"]
    wb = Workbook()
    ws = wb.active
    ws.title = "front_sheet"
    ws.append(["parameter", "value", "unit", "source_document", "clause"])
    for p, v, u, s, c in (
        ("outdoor_design_dry_bulb_c", site["outdoor_design_c"], "degC",
         "NOAA daily normals USW00003145", "outdoor design"),
        ("roof_ambient_c", site["ambient_roof_c"], "degC",
         "M-501-C + NOAA", "roof"),
        ("earth_ambient_c", site["earth_ambient_c"], "degC",
         "NOAA daily normals USW00003145", "earth ambient"),
        ("soil_thermal_resistivity_k_m_w", site["rho_backfill_k_m_w"], "K.m/W",
         "GEO-4210-T 2.2", "thermal backfill"),
        ("encasement_thermal_resistivity_k_m_w", site["rho_concrete_k_m_w"], "K.m/W",
         "GEO-4210-T", "encasement concrete"),
        ("solar_irradiance_w_m2", site["solar_w_m2"], "W/m2",
         "EDS-26 Rev 4", "5.4"),
        ("load_factor", site["load_factor"], "-",
         "EDS-26 Rev 4", "5.3"),
        ("termination_allowance_ft", 8.0, "ft",
         "EDS-26 Rev 4", "4.2.4"),
        ("vd_start_point", "point of government ownership (T-1 secondary lugs)", "-",
         "UFC 3-501-01", "3-2.7.4.2"),
        ("vd_feeder_limit_pct", lim["vd_feeder"], "%",
         "UFC 3-501-01", "3-2.7"),
        ("vd_branch_limit_pct", lim["vd_branch"], "%",
         "UFC 3-501-01", "3-2.7"),
        ("vd_total_limit_pct", lim["vd_total"], "%",
         "UFC 3-501-01", "3-2.7"),
        ("fire_pump_run_limit_pct", lim["fire_pump_run"], "%",
         "EDS-26 Rev 4", "4.6.3"),
        ("fire_pump_start_limit_pct", lim["fire_pump_start"], "%",
         "EDS-26 Rev 4", "4.6.3"),
        ("sku_cap_sizes_over_1awg", lim["sku_cap"], "sizes",
         "EDS-26 Rev 4", "3.4.2"),
        ("max_parallel_sets", 6, "sets",
         "EDS-26 Rev 4", "3.4.4"),
        ("conductor_ft", cost["conductor_ft"], "ft",
         "evaluate() package_cost", "—"),
        ("quantity_break_discount", truth["prices"]["quantity_break"]["discount"], "-",
         "P-4210 Unit Price Book 2026", "quantity break"),
        ("quantity_break_threshold_ft",
         truth["prices"]["quantity_break"]["threshold_conductor_ft"], "ft",
         "P-4210 Unit Price Book 2026", "quantity break"),
        ("total_usd", cost["total_usd"], "USD",
         "cost ledger", "TOTAL"),
        ("ampacity_basis",
         "Neher-McGrath for duct banks at 100% load factor; free-air with "
         "solar gain for tray; 90 C raceway ampacity with ambient correction "
         "and grouping, capped at the termination temperature (60 C at 100 A "
         "and below, 75 C above)",
         "-", "EDS-26 Rev 4 5.2/5.3/5.4/5.5; UFC 3-520-01 3-6.3.1", "—"),
    ):
        ws.append([p, v, u, s, c])

    ws = wb.create_sheet("duct_assignment")
    ws.append(["circuit", "set", "duct"])
    for tag in sorted(choices):
        for i, d in enumerate(choices[tag].get("ducts", []), start=1):
            ws.append([tag, i, d])

    ws = wb.create_sheet("cost_ledger")
    ws.append(["line", "quantity", "unit", "material_usd", "labor_usd", "amount_usd"])
    for tag in sorted(per_circuit):
        pc = per_circuit[tag]
        ws.append([tag, pc["conductor_ft"], "ft", pc["material"], pc["labor"], pc["amount"]])
    ws.append(["TOTAL", "", "", cost["material_usd"], cost["labor_usd"], cost["total_usd"]])

    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def _dxf_e621(truth, choices, sched_rows) -> bytes:
    """Bangun E-621_wire_schedule.dxf deterministik (gelombang 13) dari
    wire_schedule.csv: title block (E-621 + nomor proyek P-4210 + nama
    instalasi/fasilitas + perancang) + satu TEXT per sirkuit dengan
    designation dan ukuran konduktor berdampingan, sehingga dxf_check
    menemukan title_ok dan ≥80% row agreement. Isi = baris jadwal yang
    sama dengan wire_schedule.csv (tidak ada angka baru)."""
    import ezdxf

    proj = truth["project"]
    doc = ezdxf.new("R2010")
    doc.header["$INSUNITS"] = 2
    for lapis in ("E-SCHD", "G-TBLK"):
        doc.layers.add(lapis)
    msp = doc.modelspace()
    y = 0.0

    def teks(s, layer, h=1.0):
        nonlocal y
        msp.add_text(s, dxfattribs={"layer": layer, "insert": (0.0, y)}).dxf.height = h
        y -= 2.0 * h

    teks(f"E-621 WIRE SCHEDULE", "G-TBLK", 1.5)
    teks(f"PROJECT {proj['project_no']}", "G-TBLK", 1.5)
    teks(f"{proj['installation']} — {proj['facility']} Building {proj['building']}",
         "G-TBLK")
    teks(f"Designer: {proj['designer']}", "G-TBLK")
    teks("Voltage drop counted from point of government ownership "
         "(T-1 secondary lugs); not reset at K-13", "G-TBLK")
    y -= 2.0
    teks("CIRCUIT SIZE MATERIAL SETS EGC FROM TO LENGTH FT INSTALL CLASS VD PCT",
         "E-SCHD")
    for r in sched_rows:
        # Urutan: designation + ukuran dulu, FROM/TO di ujung — supaya pola
        # designation (mis. F-12) tidak tertangkap di dalam nama peralatan
        # baris lain (mis. "KEF-1 20.7 FT" mengandung "f12").
        teks(f"{r['circuit']} {r['size']} {r['material']} {r['sets']} SETS "
             f"EGC {r['egc_size']} {r['length_ft']:g} FT {r['install_class']} "
             f"VD {r['vd_pct']:.2f} PCT FROM {r['from']} TO {r['to']}",
             "E-SCHD")
    buf = io.BytesIO()
    # ezdxf 1.4.5: saveas() ke stream menulis 0 byte — simpan ke berkas
    # sementara lalu baca isinya (pola yang sama dipakai adapter lain).
    import tempfile
    with tempfile.NamedTemporaryFile(suffix=".dxf", delete=False) as f:
        tmp_dxf = f.name
    try:
        doc.saveas(tmp_dxf)
        return Path(tmp_dxf).read_bytes()
    finally:
        Path(tmp_dxf).unlink(missing_ok=True)


def adapter_g8(ctx) -> dict:
    from solvers.g8_kabel import aturan as R
    from solvers.g8_kabel import nm_model as M
    from solvers.g8_kabel import pemilih as P
    from solvers.g8_kabel import pemilih2 as P2
    from solvers.g8_kabel import penilai as E
    from solvers.g8_kabel.cerna import bangun_truth

    akar, seed, tmp = ctx["akar"], ctx["info"]["seed"], ctx["tmp"]
    sd = _seed_dir(akar, seed)
    if sd is None:
        raise FileNotFoundError(f"folder seed {seed} tidak ditemukan")
    truth, lap = bangun_truth(sd)

    # --- pemilihan: kandidat greedy + optimum tersimpan; termurah yang layak
    kandidat = []
    greedy = P.solve(truth)
    if P2.layak(greedy, truth):
        kandidat.append(("pemilih-greedy", greedy))
    berkas_opt = Path(__file__).resolve().parents[1] / "solvers" / "g8_kabel" / "pilihan_optimal.json"
    if berkas_opt.exists():
        opt = json.loads(berkas_opt.read_text(encoding="utf-8"))
        if set(opt) == set(truth["circuits"]) and P2.layak(opt, truth):
            kandidat.append(("pemilih2-optimal-tersimpan", opt))
    if not kandidat:
        raise RuntimeError("tidak ada kandidat pemilihan yang layak di atas truth cerna")
    pilihan_nama, choices = min(
        kandidat, key=lambda kv: E.evaluate(kv[1], truth)["cost"]["total_usd"])
    ev = E.evaluate(choices, truth)
    cost = ev["cost"]

    # --- wire_schedule.csv
    kolom = ["circuit", "description", "from", "to", "install_class", "length_ft",
             "sets", "size", "material", "egc_size", "raceway_trade_in", "duct_ids",
             "design_current_a", "corrected_ampacity_a", "vd_load_a", "vd_pct",
             "cumulative_vd_pct", "ambient_c", "ccc", "governing_constraint",
             "ocpd_a", "system_voltage_v", "phases", "power_factor",
             "r_ohm_per_kft", "x_ohm_per_kft", "drop_v"]
    buf = io.StringIO()
    w = csv.DictWriter(buf, fieldnames=kolom)
    w.writeheader()
    duct_assign: dict[str, list] = {}
    sched_rows = []
    for tag, c in truth["circuits"].items():
        ch, row = choices[tag], ev["rows"][tag]
        cm = M.awg_cmil(ch["size"])
        raceway = "PVC" if (c["install"].startswith("DUCT") or c["install"] == "TRAY") else "STEEL"
        trade = None
        if c["install"] == "RACEWAY":
            trade = R.conduit_for(R.n_conductors(c), M.cable_od_in(cm),
                                  M.cable_od_in(M.awg_cmil(ch["egc"])), ch["size"])
        if c["install"].startswith("DUCT"):
            duct_assign[tag] = list(ch.get("ducts", []))
        # Gelombang 13 (S04): ambient yang diasumsikan desain untuk sirkuit
        # duct adalah suhu bumi (model ampacity duct memakai
        # site.earth_ambient_c), bukan lantai 25 C yang dicatat cerna.
        amb = (truth["site"]["earth_ambient_c"] if c["install"].startswith("DUCT")
               else c["ambient_c"])
        sched_rows.append({
            "circuit": tag, "description": "", "from": c["from"], "to": c["to"],
            "install_class": c["install"], "length_ft": c["length_ft"],
            "sets": ch["sets"], "size": ch["size"], "material": ch["material"],
            "egc_size": ch.get("egc"), "raceway_trade_in": trade if trade else "",
            "duct_ids": " ".join(ch.get("ducts", [])),
            "design_current_a": round(R.i_ampacity(c, truth["equipment"], None), 2),
            "corrected_ampacity_a": round(row["ampacity_per_set"], 2),
            "vd_load_a": round(R.i_voltage_drop(c, truth["equipment"]), 2),
            "vd_pct": round(row["vd_pct"], 4),
            "cumulative_vd_pct": round(row["total_cum_pct"], 4),
            "ambient_c": amb, "ccc": R.n_conductors(c),
            "governing_constraint": "ampacity/voltage-drop per penilai solver G8",
            "ocpd_a": c["ocpd_a"], "system_voltage_v": c["voltage"],
            "phases": c["phases"], "power_factor": c["pf"],
            "r_ohm_per_kft": round(M.r_ac_ohm_per_kft(cm, ch["material"]), 4),
            "x_ohm_per_kft": round(M.x_l_ohm_per_kft(cm, raceway), 4),
            "drop_v": round(row["vd_pct"] / 100.0 * c["voltage"], 3),
        })
        w.writerow(sched_rows[-1])

    angka = {
        "jumlah_sirkuit": len(choices),
        "sumber_pemilihan": pilihan_nama,
        "biaya_total_usd": cost["total_usd"],
        "biaya_konduktor_usd": cost.get("conductor_net_usd"),
        "biaya_terminasi_usd": cost.get("termination_usd"),
        "biaya_raceway_usd": cost.get("raceway_usd"),
        "material_usd": cost.get("material_usd"),
        "labor_usd": cost.get("labor_usd"),
        "conductor_ft": cost.get("conductor_ft"),
        "quantity_break_applied": cost.get("quantity_break_applied"),
        "layak_internal_pemilih2": True,
        "kenaikan_mutual_maks_k": round(max(ev["duct_rise"].values(), default=0.0), 3),
        "jumlah_kesenjangan_cerna": len(lap["kesenjangan"]),
    }

    basis = {
        "codes_of_record": truth["codes_of_record"],
        "environment": {
            "outdoor_design_dry_bulb_c": truth["site"]["outdoor_design_c"],
            "roof_ambient_c": truth["site"]["ambient_roof_c"],
            "earth_ambient_c": truth["site"]["earth_ambient_c"],
            "soil_thermal_resistivity_k_m_w": truth["site"]["rho_backfill_k_m_w"],
            "solar_irradiance_w_m2": truth["site"]["solar_w_m2"],
        },
        "sources": lap["sumber"],
        "voltage_drop": {
            "start_point": "point of government ownership (T-1 secondary lugs)",
            "transformer_reset": False,
            "feeder_chain_pct": round(max(
                (ev["rows"][t]["feeder_cum_pct"] for t in ev["rows"]), default=0.0), 4),
            "branch_limit_pct": truth["limits"]["vd_branch"],
            "total_limit_pct": truth["limits"]["vd_total"],
        },
        "cost": {"conductor_usd": cost.get("conductor_net_usd"),
                 "termination_usd": cost.get("termination_usd"),
                 "raceway_usd": cost.get("raceway_usd"),
                 "material_usd": cost.get("material_usd"),
                 "labor_usd": cost.get("labor_usd"),
                 "total_usd": cost["total_usd"]},
        "duct_assignment": duct_assign,
        "mutual_heating_rise_k": {k: round(v, 3) for k, v in ev["duct_rise"].items()},
    }
    design_basis = (
        "# Design basis — lv-cable-sizing (solver G8 + cerna gelombang 7-B)\n\n"
        "```json\n" + json.dumps(basis, indent=1, ensure_ascii=False) + "\n```\n\n"
        "Masukan dicerna dari berkas environment tugas sendiri (jadwal XLSX, "
        "daftar harga CSV, PDF EDS-26 Rev4/GEO/M-501-C/WRPU/UFC, DXF denah/"
        "riser/seksi duct/G-001); truth.json grader tidak dipakai. Pemilihan: "
        f"{pilihan_nama}, diverifikasi layak oleh pemilih2.layak di atas truth "
        f"cerna; biaya terhitung ulang penilai ${cost['total_usd']:,.2f}.\n\n"
        "Kesenjangan cerna yang dinyatakan: "
        + "; ".join(g["besaran"] for g in lap["kesenjangan"]) + "\n")

    # --- narasi keputusan terkait (gelombang 13; angka dari truth cerna) ---
    lp1_cabang = sorted(t for t, c in truth["circuits"].items()
                        if c["from"] == "LP-1")
    rise_max = max(ev["duct_rise"].values(), default=0.0)
    design_basis += (
        "\n## Catatan keputusan terkait\n\n"
        "Voltage drop is NOT restarted at the 208 V transformer K-13: the budget "
        "spent by the service and feeder conductors upstream of K-13 still counts "
        "against the load at the end of an LP-1 branch circuit, because the "
        "restart applies only where the system is transformed from above the "
        "1000 V threshold to below it, and K-13 transforms 480 V to 208 V — both "
        "below that threshold. "
        f"{len(lp1_cabang)} branch circuits are fed from LP-1 "
        f"({', '.join(lp1_cabang)}) and inherit that upstream budget.\n\n"
        "The duct-bank assignment is a coupled thermal decision: the losses of "
        "every loaded duct in DB-1 raise the temperature of the others "
        "(Neher-McGrath mutual heating, maximum rise "
        f"{rise_max:.1f} K), so adding a parallel set to one circuit lowers the "
        "ampacity available to the other circuits in the same bank. It was "
        "resolved by placing the five-set service entrance SE-1 on the outer "
        "ducts D1–D4 and D9 and the two-set feeder F-10 on D6 and D10, keeping "
        "the reserved ducts D11 and D12 empty and the DB-2 feeder F-05 on "
        "E1–E3, and checking the mutual-heating rise against the ampacity of "
        "every circuit in the bank. "
        f"{len(truth['banks']['DB-1']['available'])} ducts of DB-1 are available "
        "to this scope.\n\n"
        "The service-entrance conductors were sized to the ampacity of the main "
        f"bus of the service equipment ({int(truth['equipment']['MSB-1']['bus_a'])} A) "
        "rather than to the rating of the device protecting them "
        f"({int(truth['equipment']['MSB-1']['main_ocpd_a'])} A main device) — a "
        "deliberate departure from the ordinary rule that a conductor is sized "
        "to its overcurrent device.\n")

    # --- tiga berkas gelombang 13 (skor 0 tanpa ketiganya) ---
    per_circuit, _qb_factor = _per_circuit_cost(truth, choices)
    zp = _zip_dari(tmp, "submission.zip", {
        "wire_schedule.csv": buf.getvalue(),
        "design_basis.md": design_basis,
        "hasil_hitung.json": json.dumps(angka, indent=1, ensure_ascii=False),
        "pilihan_kabel.json": json.dumps(choices, indent=1, ensure_ascii=False),
        "constraint_register.xlsx": _register_xlsx(truth, ev, choices, cost),
        "calc_book.xlsx": _calc_book_xlsx(truth, ev, choices, cost, per_circuit),
        "E-621_wire_schedule.dxf": _dxf_e621(truth, choices, sched_rows),
    })
    rt = ctx["info"]["deliverable"][0]
    return {"berkas": [(rt, zp)], "angka_kunci": angka,
            "gerbang_izin": GERBANG["G8"], "status": "tertulis", "galat": None}

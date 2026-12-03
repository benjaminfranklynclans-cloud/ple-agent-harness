"""Perakit dict truth G8 dari berkas tugas lv-cable-sizing SENDIRI.

bangun_truth(seed_dir) -> (truth, laporan). seed_dir boleh folder seed
(electrical__lv_cable_sizing__blind, berisi project/) atau akar tugas
bentuk tasks-dev (environment/filesystem/<seed>/). TIDAK membaca tests/
sama sekali; dict keluaran berbentuk persis yang dimakan nm_model /
penilai / pemilih / pemilih2 (kunci sama dengan truth.json grader).

Pemetaan kelas & aturan turunan (semua dari dokumen proyek):
- cls: teks kelas jadwal beban -> kode solver (UFC 3-501-01 3-2.7.4.3).
- install: "Raceway, interior" -> RACEWAY; "Duct bank DB-x" -> DUCT:DB-x;
  "Cable tray CT-R1..." -> TRAY.
- plan_ft: panjang ortogonal polyline E-RTE-<TAG> di denah sheet-nya;
  rise_ft: riser E-618; length_ft = plan + rise + 2x8 ft (EDS-26 4.2.4).
- parent: sirkuit feeder/service yang `to`-nya == `from` sirkuit ini
  (rantai one-line E-601/jadwal): LP-1<-F-07, MCC-1<-F-01, DP-3<-F-05,
  DP-2<-F-02, K-13<-F-06, MSB-1<-SE-1.
- ambient_c: memo M-501-C — 45 C untuk sirkuit ruang mekanik/pompa
  (ke/dari MCC-1 dan F-03 ke FP-1), 40 C plenum untuk raceway lain,
  46 C tray atap; sirkuit duct dicatat 25 C (lantai UFC 3-520-01 3-6.3.2;
  model duct memakai suhu bumi site, bukan ambient_c sirkuit).
- lrc_a: hanya fire-pump (F-03) dari jadwal motor — satu-satunya kelas
  yang arus locked-rotornya dipakai aturan VD start (EDS-26 4.6.3).
- site: GEO-4210-T (rho backfill 0,60 dipakai — trench ter-backfill penuh;
  rho native 0,95 dicatat sebagai nilai yang ditolak), M-501-C (suhu ruang),
  NOAA (EDS-26 5.3.2/5.4), EDS-26 (solar 1030, load factor 100%).
- limits: VD 3/3/5 dari UFC 3-501-01 3-2.7 (dipindai di PDF kriteria);
  fire-pump 15/5 & cap SKU 5 dari EDS-26 Rev4 4.6.3 & 3.4.2.

laporan = {"sumber": {...}, "konflik": [...], "kesenjangan": [...]}.
Kesenjangan eksplisit (besaran yang HANYA ada di sisi grader, tidak
dibangun di sini): splits dev/heldout, judge_targets, gold/bound/naive
(optimum.json), banks.*.route_ft (E-619: panjang trench hanya perkiraan
galian; model tidak memakainya), project.sheet_series.
"""
from __future__ import annotations

import re
from pathlib import Path

from . import dxf, jadwal
from .pdf import cari_angka, pdf_teks, rata

KELAS = {
    "Service entrance": "SERVICE",
    "Feeder": "FEEDER",
    "Fire pump feeder": "FIREPUMP",
    "Air-conditioning equipment feeder": "ACEQ",
    "Transformer primary feeder": "XFMR_PRI",
    "Transformer secondary feeder": "XFMR_SEC",
    "Adjustable-speed drive feeder": "VFD",
    "Elevator feeder": "ELEV",
    "Motor feeder": "MOTOR",
    "Lighting branch circuit": "LIGHT",
    "Receptacle branch circuit": "RECEP",
    "Hard-wired appliance branch circuit": "APPL",
}
FEEDER_CLASSES = {"SERVICE", "FEEDER", "XFMR_PRI", "XFMR_SEC"}


def _seed_dir(akar: Path) -> Path:
    akar = Path(akar)
    if (akar / "project").is_dir():
        return akar
    hits = [p for p in (akar / "environment").rglob("project")
            if p.is_dir() and p.parent.name.endswith("__blind")]
    if len(hits) != 1:
        raise FileNotFoundError(f"folder project tugas tidak unik/ditemukan di {akar}: {hits}")
    return hits[0].parent


def _install(teks: str) -> str:
    t = teks.strip()
    if t.lower().startswith("duct bank"):
        return "DUCT:" + t.split()[-1]
    if t.lower().startswith("cable tray"):
        return "TRAY"
    return "RACEWAY"


def bangun_truth(akar) -> tuple[dict, dict]:
    seed = _seed_dir(Path(akar))
    P = seed / "project"
    lap: dict = {"sumber": {}, "konflik": [], "kesenjangan": []}
    S = lap["sumber"]

    # ---- dokumen teks (PDF dua jalur) -------------------------------------
    eds = pdf_teks(P / "owner/NSA-WR_EDS-26_electrical_design_standard_rev4.pdf")
    geo = pdf_teks(P / "site/GEO-4210-T_thermal_resistivity_report.pdf")
    memo = pdf_teks(P / "site/M-501-C_ambient_temperature_coordination_memo.pdf")
    wrpu = pdf_teks(P / "site/WRPU_service_availability_letter.pdf")
    spec33 = pdf_teks(P / "specs/26_05_33_raceways_and_boxes.pdf")
    ufc = pdf_teks(P / "criteria/UFC_3-501-01_Electrical_Engineering_2024-11-27.pdf")
    S["dokumen_pdf"] = ["EDS-26 Rev4 (bukan Rev2 SUPERSEDED)", "GEO-4210-T", "M-501-C",
                        "WRPU-2026-0412", "26 05 33", "UFC 3-501-01"]

    # ---- jadwal-jadwal -----------------------------------------------------
    beban = jadwal.baca_connected_load(P / "schedules/P-4210_connected_load_schedule.xlsx")
    alat = jadwal.baca_equipment(P / "schedules/P-4210_equipment_schedule.xlsx")
    motor = jadwal.baca_motor(P / "schedules/P-4210_motor_schedule.xlsx")
    prices, sizes = jadwal.baca_harga_kabel(P / "vendor/Cascadia_Wire_price_list_2026.csv")
    conduit_usd, conduit_lab = jadwal.baca_buku_harga(
        P / "procurement/P-4210_unit_price_book_2026.xlsx")
    prices["conduit_usd_per_ft"] = conduit_usd
    prices["conduit_labor_usd_per_ft"] = conduit_lab
    iklim = jadwal.baca_noaa(P / "site/NOAA_daily_normals_1991-2020_USW00003145.csv")
    S["circuits.*"] = "schedules/P-4210_connected_load_schedule.xlsx + drawings (rute/rise)"
    S["prices"] = "vendor/Cascadia_Wire_price_list_2026.csv + procurement/P-4210_unit_price_book_2026.xlsx"

    # ---- geometri DXF ------------------------------------------------------
    D = P / "drawings"
    denah = [D / n for n in ("E-611_level_1_power_plan.dxf", "E-612_level_2_power_plan.dxf",
                             "E-613_roof_power_plan.dxf", "E-615_site_electrical_plan.dxf",
                             "E-616_building_4212_power_plan.dxf")]
    plan = dxf.panjang_rute(denah)
    rise = dxf.rise_riser(D / "E-618_riser_diagram.dxf")
    banks = dxf.bank_duct(D / "E-619_duct_bank_sections.dxf")
    judul = next(t for t in dxf._teks(D / "E-611_level_1_power_plan.dxf")
                 if "Consolidated" in t)
    codes, project = dxf.kode_dan_proyek(D / "G-001_code_of_record_and_general_notes.dxf", judul)
    project["climate_station"] = iklim["station"]
    S["codes_of_record"] = "drawings/G-001 (DXF)"
    S["banks"] = "drawings/E-619_duct_bank_sections.dxf (DXF)"

    # ---- equipment ----------------------------------------------------------
    equipment: dict = {}
    for r in alat:
        nama = str(r["designation"])
        desc = str(r["description"])
        e: dict = {"desc": desc,
                   "lug_c": int(r["listed lug temperature rating (C)"]),
                   "max_lug_size": str(r["largest conductor accepted per terminal"]),
                   "max_sets": int(r["terminals provided per phase"])}
        if r.get("bus ampacity (A)") is not None:
            e["bus_a"] = int(r["bus ampacity (A)"])
        if r.get("main overcurrent device (A)") is not None:
            e["main_ocpd_a"] = int(r["main overcurrent device (A)"])
        # kva/sec_v hanya untuk alat yang SENDIRI trafo (segmen desc sebelum
        # koma pertama) — DP-3 hanya memuat seksi trafo, bukan trafo itu sendiri.
        m_kva = re.search(r"(\d+)\s*kVA", desc.split(",")[0])
        if m_kva and "transformer" in desc.split(",")[0]:
            e["kva"] = int(m_kva.group(1))
            if "480Y/277" in desc:
                e["sec_v"] = 480
            else:
                m_sec = re.search(r"[-](\d+)Y?/\d+V", desc)
                if m_sec:
                    e["sec_v"] = int(m_sec.group(1))
        equipment[nama] = e
    if "T-1" in equipment:  # impedansi dari surat utilitas WRPU
        equipment["T-1"]["z_pct"] = cari_angka(wrpu, r"impedance\s+([\d.]+)\s*percent", "z T-1")
    S["equipment"] = "schedules/P-4210_equipment_schedule.xlsx (+ WRPU untuk z T-1)"

    # ---- circuits -----------------------------------------------------------
    circuits: dict = {}
    for r in beban:
        tag = str(r["circuit"])
        cls = KELAS[str(r["circuit class (UFC 3-501-01 3-2.7.4.3)"]).strip()]
        inst = _install(str(r["installation"]))
        frm, to = str(r["from"]), str(r["to"])
        if inst == "TRAY":
            amb = 46.0
        elif inst.startswith("DUCT"):
            amb = 25
        elif frm == "MCC-1" or to in ("MCC-1", "FP-1"):
            amb = 45
        else:
            amb = 40
        circuits[tag] = {
            "ambient_c": amb, "cls": cls,
            "connected_a": float(r["connected load (A)"]),
            "from": frm, "install": inst,
            "length_ft": float(plan[tag] + rise[tag] + 16),
            "lrc_a": motor.get(tag) if cls == "FIREPUMP" else None,
            "ocpd_a": int(r["overcurrent device (A)"]),
            "parent": None,  # diisi di bawah dari rantai one-line
            "pf": float(r["power factor"]), "phases": int(r["phases"]),
            "plan_ft": float(plan[tag]), "rise_ft": int(rise[tag]),
            "sheet": str(r["routed on sheet"]), "tag": tag, "to": to,
            "voltage": int(r["system voltage (V)"]),
        }
    # parent: pemilik `to` di antara sirkuit feeder/service
    pemilik = {}
    for tag, c in circuits.items():
        if c["cls"] in FEEDER_CLASSES:
            pemilik.setdefault(c["to"], tag)
    for tag, c in circuits.items():
        if tag != "SE-1":
            c["parent"] = pemilik.get(c["from"])
    for bank_id, b in banks.items():
        b["circuits"] = [t for t, c in circuits.items()
                         if c["install"] == f"DUCT:{bank_id}"]
        # urutan catatan proyek: service lebih dulu pada DB-1
        b["circuits"].sort(key=lambda t: (circuits[t]["cls"] != "SERVICE", t))

    # ---- site ---------------------------------------------------------------
    rho_backfill = cari_angka(geo, r"resistivity is stable.*?([\d.]+)\s*K\.m/W", "rho backfill")
    rho_conc = cari_angka(geo, r"encasement concrete.*?([\d.]+)\s*K\.m/W", "rho concrete")
    rho_native = cari_angka(geo, r"DESIGN thermal resistivity of the NATIVE soil is\s+([\d.]+)", "rho native")
    site = {
        "ambient_interior_c": cari_angka(memo, r"Conditioned occupied spaces.*?(\d+)\s+branch", "suhu interior"),
        "ambient_mech_room_c": cari_angka(memo, r"Mechanical room 121.*?(\d+)\s+every circuit", "suhu mech"),
        "ambient_plenum_c": cari_angka(memo, r"Ceiling cavity.*?(\d+)\s+branch and feeder", "suhu plenum"),
        "ambient_roof_c": float(iklim["outdoor_design_c"] + 4),
        "earth_ambient_c": iklim["earth_ambient_c"],
        "load_factor": 1.0,  # EDS-26 5.3: load factor 100 persen untuk duct bank
        "outdoor_design_c": iklim["outdoor_design_c"],
        "rho_backfill_k_m_w": rho_backfill,
        "rho_concrete_k_m_w": rho_conc,
        "rho_soil_native_k_m_w": rho_native,
        "solar_w_m2": cari_angka(eds, r"alpha_s = 0\.6, S =\s*([\d.]+)", "solar"),
    }
    S["site"] = "site/GEO-4210-T + M-501-C + NOAA + owner/EDS-26 Rev4"
    lap["konflik"].append({
        "besaran": "rho tanah untuk suku bumi/pemanasan mutual",
        "dipakai": rho_backfill, "ditolak": rho_native,
        "resolusi": "GEO-4210-T 2.2: kedua bank ter-encasement dan dikelilingi "
                    "thermal backfill selebar trench; rho_e model = backfill 0,60, "
                    "bukan native 0,95 (nilai native tetap dicatat di site)."})

    # ---- tray ---------------------------------------------------------------
    tray = {"ambient_c": site["ambient_roof_c"],
            "circuits": [t for t, c in circuits.items() if c["install"] == "TRAY"],
            "fill_limit": 0.9,  # EDS-26 6.3.2: 90 persen lebar pakai
            "id": "CT-R1",
            "sun_exposed": True,
            "width_in": cari_angka(spec33, r"cable tray CT-R1.*?(\d+)\s*inch usable width", "lebar tray")}
    S["tray"] = "specs/26_05_33 (lebar) + EDS-26 6.3.2 (batas isi) + jadwal (anggota)"

    # ---- limits ---------------------------------------------------------------
    m_vd = re.search(r"must be limited to\s+([\d.]+)% voltage drop and branch circuits "
                     r"must be limited to\s+([\d.]+)%.*?no greater than\s+([\d.]+)% total",
                     rata(ufc))
    if not m_vd:
        raise ValueError("batas VD UFC 3-501-01 3-2.7 tidak ketemu")
    m_fp = re.search(r"not more than\s+(\d+)\s*percent below.*?not more than\s+(\d+)\s*percent below",
                     rata(eds))
    limits = {"fire_pump_run": float(m_fp.group(2)), "fire_pump_start": float(m_fp.group(1)),
              "sku_cap": 5,  # EDS-26 3.4.2: "not more than FIVE distinct ... sizes"
              "vd_branch": float(m_vd.group(2)), "vd_feeder": float(m_vd.group(1)),
              "vd_total": float(m_vd.group(3))}
    S["limits"] = "criteria/UFC_3-501-01 3-2.7 + owner/EDS-26 Rev4 4.6.3 & 3.4.2"

    truth = {"banks": banks, "circuits": circuits, "codes_of_record": codes,
             "equipment": equipment, "limits": limits, "prices": prices,
             "project": project, "site": site, "sizes": sizes, "tray": tray}
    lap["kesenjangan"] = [
        {"besaran": "splits (dev/heldout) & judge_targets",
         "sebab": "pembagian penilaian sisi grader; tidak ada di berkas tugas dan "
                  "tidak dipakai solver — tidak dibangun."},
        {"besaran": "gold_cost_usd / bound_usd / naive_baseline_usd (optimum.json)",
         "sebab": "angka acuan penilaian sisi grader; biaya dihitung solver dari "
                  "prices hasil cerna, bukan disalin."},
        {"besaran": "banks.*.route_ft",
         "sebab": "E-619 menyatakan panjang trench hanya perkiraan kuantitas galian "
                  "dan panjang sirkuit diukur dari denah; model termal tidak memakai "
                  "route_ft bank. Diisi None."},
        {"besaran": "project.sheet_series",
         "sebab": "EDS-26 7.1 hanya menyebut seri E-600; rentang lembar persis tidak "
                  "tertulis di berkas tugas. Tidak diisi (tidak dipakai solver)."},
        {"besaran": "circuits.*.ambient_c untuk sirkuit duct (=25)",
         "sebab": "bukan suhu ruang: nilai tercatat adalah lantai 25 C UFC 3-520-01; "
                  "model duct memakai site.earth_ambient_c. Tidak memengaruhi hitungan."},
    ]
    return truth, lap

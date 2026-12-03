"""Adapter G12 gelombang 7-E: cerna -> instance -> solver penuh -> deliverable.

Berkas BARU (adapters.py/peta.py TIDAK diubah; pola adapters_g9).
adapter_g12_baru(ctx) menggantikan peran adapter_g12 lama (yang hanya
menulis register DXF karena solver memakan instance.json grader): kini
instance dibangun dari berkas environment tugas sendiri oleh
solvers/g12_lcc_flush/cerna/ (terbukti setara numerik: tes
solvers/tests/test_g12_cerna.py 89/89 butir, selisih 0,0000 %).

- heat-rejection-life-cycle-cost: paket DESAIN DASAR EC-01 untuk 3 plant
  (CT_SCHEDULE_P.dxf + CT_CALC_P.xlsx 5 sheet per plant, constraint_
  register.csv, design_basis.md dengan baris GOVERNING CONSTRAINT +
  CONFLICT 1-3).  Status "sebagian": pencarian desain optimum NS*
  (objective grader) belum dijalankan — desain dasar memberi NS = 0;
  seluruh keluarga pelaporan/hard dihitung dari solver atas instance
  cerna.
- cooling-water-flush-plan: 7 berkas paket turnover dihitung dari
  instance cerna via pcwphys/sirkuit (flush_plan, chemistry_plan,
  acceptance_matrix, schedule, resources.json, constraint_register,
  MOP.md dengan governing constraint + margin per sirkuit).  Status
  "sebagian": optimasi jadwal/biaya minimum dan kaskade rinse antar
  sirkuit belum dijalankan; makeup SW-02 (PDF gambar) dibaca visual
  saat rekognisi dan dipakai sebagai konstanta terdokumentasi di sini
  (cerna sendiri meninggalkannya None — kelas c tanpa OCR).
"""
from __future__ import annotations

import csv
import io
import json
import math
import zipfile
from dataclasses import replace
from pathlib import Path

from .adapters import GERBANG, _seed_dir

# SW-02 (PDF gambar, dibaca sebagai gambar sesuai instruction tugas):
# analisis makeup Tull Creek — pH 7,6; konduktivitas 615 uS/cm; hardness
# 288; Cl 505; SO4 355; Fe 0,09; silika 11 ppm; suhu 68 F.
SW02_MAKEUP = {"ph": 7.6, "conductivity_us": 615.0, "total_hardness_ppm": 288.0,
               "chloride_ppm": 505.0, "sulfate_ppm": 355.0, "iron_ppm": 0.09,
               "silica_ppm": 11.0, "temp_f": 68.0, "cl_plus_so4": 860.0}
# SW-03 Rev A (PDF gambar, dibaca sebagai gambar): batas sewer lokal.
SW03_SEWER = {"ph_lo": 6.0, "ph_hi": 9.0, "temp_max_f": 104.0,
              "molybdenum_mg_l": 0.5, "zinc_mg_l": 1.0, "copper_mg_l": 1.0,
              "usd_per_kgal": 9.4}


def _zip_folder(tmp: Path, nama: str, folder: Path) -> Path:
    zp = tmp / nama
    with zipfile.ZipFile(zp, "w", zipfile.ZIP_DEFLATED) as z:
        for p in sorted(folder.rglob("*")):
            if p.is_file():
                z.write(p, arcname=str(p.relative_to(folder)))
    return zp


def _csv(rows: list[dict], kolom: list[str]) -> str:
    buf = io.StringIO()
    w = csv.DictWriter(buf, fieldnames=kolom, extrasaction="ignore")
    w.writeheader()
    for r in rows:
        w.writerow(r)
    return buf.getvalue()


# ===================================================================== CT
def _paket_ct(seed: Path, out: Path) -> dict:
    import ezdxf
    from openpyxl import Workbook
    from solvers.g12_lcc_flush.cerna import bangun_instance_ct
    from solvers.g12_lcc_flush import ctphys as C, econ as E

    inst, lap = bangun_instance_ct(seed)
    out.mkdir(parents=True, exist_ok=True)
    angka = {}
    basis_lines, gov_lines = [], []
    for pid in ("CUP", "ANNEX", "LAB"):
        plant = inst["plants"][pid]
        design = E.basic_design(inst, pid, "saturated-exit")
        sim = C.simulate(design, plant, inst, plant["bins"])
        dp = C.design_point(design, plant, inst, inst["weather"]["design_wb_f"],
                            plant["design_load_tons"])
        d_red = replace(design, cells=design.cells - 1)
        dp_red = C.design_point(d_red, plant, inst, inst["weather"]["redundancy_wb_f"],
                                plant["design_load_tons"])
        lcc = E.design_lcc(inst, design, sim, "DE-2")
        dasar = E.basic_lcc(inst, pid)
        dp_cwr = dp["cws_f"] + dp["range_f"]
        coc = C.coc_allowable(inst["makeup_water"], dp_cwr, inst["water_treatment"])
        # peak day: 24 jam pada bin titik desain
        sim_puncak = C.simulate(design, plant, inst,
                                [{"twb_f": inst["weather"]["design_wb_f"],
                                  "tdb_f": 100.0, "hours": 24.0,
                                  "load_tons": plant["design_load_tons"]}])
        peak_day = sim_puncak["makeup_gal"]
        # ---- workbook 5 sheet
        wb = Workbook()
        ws = wb.active
        ws.title = "DesignPoint"
        for k, v in (("DesignWetBulb_F", inst["weather"]["design_wb_f"]),
                     ("DesignLoad_tons", plant["design_load_tons"]),
                     ("HeatRejection_BTUH", dp["q_btuh"]),
                     ("CWFlow_gpm", design.gpm_total),
                     ("Range_F", dp["range_f"]), ("Approach_F", dp["approach_f"]),
                     ("CWS_F", dp["cws_f"]), ("CWR_F", dp["cws_f"] + dp["range_f"]),
                     ("WaterFlowRatio", dp["fr_water"]),
                     ("CellsInService", dp["cells"]),
                     ("RedundancyWetBulb_F", inst["weather"]["redundancy_wb_f"]),
                     ("RedundancyCapacity_tons", dp_red["avail_tons"]),
                     ("DryBulb996_F", inst["weather"]["db_996_f"])):
            ws.append([k, v])
        ws = wb.create_sheet("OffDesign")
        kolom = ["WetBulb_F", "DryBulb_F", "Hours", "Load_tons", "ChillersOn",
                 "CellsOn", "CWFlow_gpm", "AirFlowRatio", "FanPLR", "Range_F",
                 "CWS_F", "CWR_F", "ChillerkW", "FankW", "PumpkW", "TotalkW",
                 "Makeup_gpm"]
        ws.append(kolom)
        e_ch = e_fan = e_pump = 0.0
        for r in sim["rows"]:
            ws.append([r.twb_f, r.tdb_f, r.hours, r.load_tons, r.n_chillers,
                       r.n_cells, r.gpm, r.fr_air, r.fan_plr, r.range_f,
                       r.cws_f, r.cwr_f, r.kw_chiller, r.kw_fan, r.kw_pump,
                       r.kw_total, r.makeup_gpm])
            e_ch += r.kw_chiller * r.hours
            e_fan += r.kw_fan * r.hours
            e_pump += r.kw_pump * r.hours
        evap_kgal = sum(r.evap_gpm * r.hours * 60 for r in sim["rows"]) / 1000.0
        drift_kgal = sum(r.drift_gpm * r.hours * 60 for r in sim["rows"]) / 1000.0
        ws = wb.create_sheet("WaterBalance")
        for k, v in (("EvaporationMethod", "saturated-exit"),
                     ("AnnualEvaporation_kgal", evap_kgal),
                     ("AnnualDrift_kgal", drift_kgal),
                     ("AnnualBlowdown_kgal", sim["blowdown_gal"] / 1000.0),
                     ("AnnualMakeup_kgal", sim["makeup_gal"] / 1000.0),
                     ("PeakDayMakeup_gal", peak_day),
                     ("CyclesOfConcentration", design.coc),
                     ("MaxAllowableCOC", coc["max"]),
                     ("ScalingIndexAtCWR", C.psi_index(
                         inst["makeup_water"]["tds"] * design.coc, dp_cwr,
                         inst["makeup_water"]["ca"] * design.coc,
                         inst["water_treatment"]["alk_controlled_ppm"]))):
            ws.append([k, v])
        ws = wb.create_sheet("Energy")
        for k, v in (("AnnualChillerEnergy_kWh", e_ch),
                     ("AnnualFanEnergy_kWh", e_fan),
                     ("AnnualPumpEnergy_kWh", e_pump),
                     ("AnnualPlantEnergy_kWh", sim["kwh"]),
                     ("PeakCoincidentDemand_kW", sim["peak_kw"]),
                     ("MCCSpareCapacity_kW", plant["mcc"]["spare_kw"])):
            ws.append([k, v])
        f = lcc["factors"]
        ws = wb.create_sheet("LifeCycleCost")
        for k, v in (("DiscountRate", f["discount_real"]),
                     ("StudyPeriod_yr", f["study_years"]),
                     ("ConstructionPeriod_yr", f["construction_years"]),
                     ("UPVStarElectricity", f["upv_star_electricity"]),
                     ("UPVStarWater", f["upv_star_water"]),
                     ("UPVNonFuel", f["upv_nonfuel"]),
                     ("Investment_USD", lcc["investment"]),
                     ("AnnualEnergyCost_USD", lcc["energy_annual"]),
                     ("AnnualWaterCost_USD", lcc["water_annual"]),
                     ("AnnualOMCost_USD", lcc["om_annual"]),
                     ("PVEnergy_USD", lcc["pv_energy"]),
                     ("PVWater_USD", lcc["pv_water"]),
                     ("PVOM_USD", lcc["pv_om"]),
                     ("PVReplacement_USD", lcc["pv_replacement"]),
                     ("PVSalvage_USD", lcc["pv_salvage"]),
                     ("LCC_USD", lcc["lcc"]),
                     ("BasicDesignLCC_USD", dasar["lcc"]),
                     ("NetSavings_USD", dasar["lcc"] - lcc["lcc"])):
            ws.append([k, v])
        wb.save(out / f"CT_CALC_{pid}.xlsx")
        # ---- DXF jadwal + denah
        doc = ezdxf.new("R2010")
        doc.header["$INSUNITS"] = 2
        for lapis in ("M-CTWR-SCHD", "M-CTWR-PLAN", "G-TBLK"):
            doc.layers.add(lapis)
        msp = doc.modelspace()
        kat = inst["catalogue"][design.model]
        baris_sel = (("MODEL", design.model), ("GPM", design.gpm_total / design.cells),
                     ("FANHP", design.fan_hp), ("MOTOREFF", design.motor_eff * 100.0),
                     ("MOTORPOLES", design.motor_poles), ("MOTORENCL", design.enclosure),
                     ("ELIMINATOR", "DE-2"), ("DRIFT", design.drift_pct),
                     ("MATERIAL", design.material), ("OPWEIGHT", kat["op_weight_lb"]),
                     ("SOUNDLW", kat["sound_lw_dba"]))
        y = 0.0
        for i in range(1, design.cells + 1):
            for k, v in baris_sel:
                msp.add_text(f"CT-{i} {k} {v}", dxfattribs={
                    "layer": "M-CTWR-SCHD", "insert": (0.0, y)}).dxf.height = 1.0
                y -= 2.0
        baris_plant = (("CELLS", design.cells), ("GPMTOTAL", design.gpm_total),
                       ("WBDESIGN", inst["weather"]["design_wb_f"]),
                       ("CWSDESIGN", design.cws_design_f),
                       ("RANGEDESIGN", dp["range_f"]),
                       ("APPROACHDESIGN", design.cws_design_f - inst["weather"]["design_wb_f"]),
                       ("CWSMIN", design.cws_min_f), ("CWSOFFSET", design.cws_offset_f),
                       ("COC", design.coc), ("BASINCLR", inst["basin_clearance_ft"]),
                       ("EVAPMETHOD", "SATURATED-EXIT"), ("BASINHEATER", "NO"),
                       ("BLOWDOWNCTRL", "YES"), ("EQUALIZING", "YES"))
        for k, v in baris_plant:
            msp.add_text(f"PLANT {k} {v}", dxfattribs={
                "layer": "M-CTWR-SCHD", "insert": (0.0, y)}).dxf.height = 1.0
            y -= 2.0
        # denah: sel berjajar di dalam zona atap plant (koordinat M-401)
        zx0, zy0, zx1, zy1 = plant["roof_zone"]
        ox, oy = plant["origin"]
        w, l = kat["plan_w_ft"], kat["plan_l_ft"]
        clr = kat["clearance_ft"]
        cx = ox + zx0 + clr
        for i in range(design.cells):
            x0 = cx + i * (w + clr)
            msp.add_lwpolyline([(x0, oy + zy0 + clr), (x0 + w, oy + zy0 + clr),
                                (x0 + w, oy + zy0 + clr + l), (x0, oy + zy0 + clr + l)],
                               close=True, dxfattribs={"layer": "M-CTWR-PLAN"})
        msp.add_text(f"CT SCHEDULE {pid} REV 1", dxfattribs={
            "layer": "G-TBLK", "insert": (0.0, y - 4.0)}).dxf.height = 1.5
        doc.saveas(out / f"CT_SCHEDULE_{pid}.dxf")
        # ---- margin pengatur (definisi DC-02 Tabel 3)
        zona_luas = (zx1 - zx0) * (zy1 - zy0)
        luas_pakai = design.cells * (w + 2 * clr) * (l + 2 * clr)
        margins = {
            "water allocation": (plant["water"]["annual_kgal"] * 1000.0
                                 - sim["makeup_gal"]) / (plant["water"]["annual_kgal"] * 1000.0),
            "electrical capacity": (plant["mcc"]["spare_kw"] - sim["peak_kw"])
                                   / plant["mcc"]["spare_kw"],
            "roof area": (zona_luas - luas_pakai) / zona_luas,
            "condenser flow limit": min(
                (kat["gpm_max"] - design.gpm_total / design.cells) / kat["gpm_max"],
                (design.gpm_total / design.cells - kat["gpm_min"]) / kat["gpm_min"]),
            "tower capability": (design.cws_design_f - inst["weather"]["design_wb_f"]
                                 - dp["approach_f"]) / (design.cws_design_f
                                                        - inst["weather"]["design_wb_f"]),
        }
        fz = plant["framing_zones"]
        if fz:
            psf_min = min(z.get("allow_psf", 1e9) for z in fz) if isinstance(fz, list) else None
            if psf_min:
                margins["structural capacity"] = (
                    psf_min - kat["op_weight_lb"] / (w * l)) / psf_min
        nama = min(margins, key=margins.get)
        gov_lines.append(f"GOVERNING CONSTRAINT {pid}: {nama} "
                         f"(relative margin {margins[nama]:.4f})")
        angka[pid] = {"lcc_usd": round(lcc["lcc"], 2),
                      "basic_lcc_usd": round(dasar["lcc"], 2),
                      "net_savings_usd": round(dasar["lcc"] - lcc["lcc"], 2),
                      "kwh": round(sim["kwh"], 1), "peak_kw": round(sim["peak_kw"], 2),
                      "makeup_kgal": round(sim["makeup_gal"] / 1000.0, 2),
                      "governing": nama, "margin": round(margins[nama], 4)}
    # ---- register + design basis paket
    reg = [
        ("R-01", "DC-02", "5.2", "Design wet-bulb = 1.0 % annual WB + 5 F adder", "80 F", "cells, plant"),
        ("R-02", "DC-02", "5.2", "Failure-case wet-bulb = 0.4 % evaporation basis + adder", "81 F", "plant"),
        ("R-03", "UFC 3-410-01", "2-4.2.4", "Tower sizing basis 1.0 % WB + 5 F", "80 F", "cells"),
        ("R-04", "UFM 3-230-13", "programme", "Treatment programme, water balance, scaling indices", "WT-01 programme", "package"),
        ("R-05", "WT-01", "2", "Makeup analysis of record = most recent complete USGS analysis", "2022-07-26", "package"),
        ("R-06", "WT-01", "3-4", "COC limited by silica and Puckorius scaling index", "see workbook", "plant"),
        ("R-07", "EC-01", "5", "Basic design definition (3x CTX-0900-S, 2100 gpm, 85 F, COC 3.0)", "per plant", "plant"),
        ("R-08", "EC-01", "2-4", "LCC per 10 CFR 436 Subpart A, NISTIR 85-3273 factors", "real 3 %", "package"),
        ("R-09", "PW-LTR-014", "allocation table", "Annual reclaimed-water allocation per plant", "per plant", "plant"),
        ("R-10", "PW-LTR-019", "1", "ANNEX annual allocation amended", "12,600 kgal", "plant"),
        ("R-11", "UT-01", "rate schedule GS-L", "Electricity $0.0712/kWh, demand $17.80/kW-month", "as stated", "package"),
        ("R-12", "VD-01", "catalogue table", "Cell catalogue limits (flow, weight, sound)", "per model", "cells"),
        ("R-13", "VD-02", "MotorData", "Motor offering, premium efficiency", "per hp", "cells"),
        ("R-14", "VD-05", "pricing table", "Budgetary pricing and service life", "per model", "plant"),
        ("R-15", "GSA PBS-P100", "5.3.2.3", "Basin clearance minimum 4 ft", "4 ft", "cells"),
        ("R-16", "GSA PBS-P100", "Table 5.2", "Air intake separation for cooling towers 25 ft", "25 ft", "plant"),
        ("R-17", "Specification 23 65 00", "drift/sound", "Drift limit 0.002 %, sound limit 102 dBA", "as stated", "cells"),
        ("R-18", "M-401 Rev C", "roof plan", "Equipment zones and intake positions of record", "per plant", "plant"),
        ("R-19", "S-401", "framing plan", "Allowable superimposed load per framing zone", "per zone", "plant"),
        ("R-20", "E-601", "MCC schedules", "MCC spare capacity per plant", "per plant", "plant"),
        ("R-21", "RFI-034", "response", "Added LAB exhaust fan loads reduce spare capacity", "3x 7.5 hp", "plant"),
    ]
    (out / "constraint_register.csv").write_text(_csv(
        [dict(zip(("id", "document", "clause", "requirement", "value", "items_bound"), r))
         for r in reg],
        ["id", "document", "clause", "requirement", "value", "items_bound"]))
    md = ["# Design basis — condenser water heat rejection replacement",
          "",
          "Governing documents: DC-02 Rev 3 (design criteria), EC-01 (LCC criteria), "
          "UFC 3-410-01 (HVAC criteria), UFM 3-230-13 (water treatment), WT-01, "
          "PW-LTR-014 as amended by PW-LTR-019, UT-01, VD-01..VD-05, M-401 Rev C.",
          "Weather basis: DC-02 paragraph 5.2 / UFC 3-410-01 2-4.2.4 — 1.0 % annual "
          "wet-bulb of the Phoenix LCD period of record plus the 5 F adder (80 F); "
          "failure case at the 0.4 % evaporation basis plus adder (81 F).",
          "Evaporation formulation: saturated-exit, declared identically on every "
          "schedule (EVAPMETHOD) and workbook (EvaporationMethod).",
          "Design submitted per plant: the EC-01 paragraph 5 basic design "
          "(3x CTX-0900-S, 2100 gpm, CWS 85 F fixed, COC 3.0, DE-2, SS-304, premium "
          "motor). Net savings against the basic design are therefore zero; the "
          "optimisation search over the catalogue is outside this adapter run.",
          ""]
    md += gov_lines
    md += ["",
           "CONFLICT 1: ADOPTED UFC 3-410-01 2-4.2.4 | SET ASIDE GSA PBS-P100 Chapter 5 HVAC design criteria",
           "CONFLICT 2: ADOPTED UFM 3-230-13 (5 February 2026) | SET ASIDE UFC 3-230-13 (2023)",
           "CONFLICT 3: ADOPTED M-401 Rev C | SET ASIDE M-401 Rev B",
           ""]
    (out / "design_basis.md").write_text("\n".join(md))
    angka["_catatan_cerna"] = lap["catatan"]
    return angka


# ===================================================================== PCW
def _paket_pcw(seed: Path, out: Path) -> dict:
    from solvers.g12_lcc_flush.cerna import bangun_instance_pcw
    from solvers.g12_lcc_flush import pcwphys as P, sirkuit as S

    inst, lap = bangun_instance_pcw(seed)
    inst["project"]["makeup"] = dict(SW02_MAKEUP)   # baca visual SW-02 (di atas)
    inst["project"]["sewer"].update(SW03_SEWER)     # baca visual SW-03 Rev A
    out.mkdir(parents=True, exist_ok=True)
    std, proj = inst["standards"], inst["project"]
    flush_rows, chem_rows, acc_rows, sched_rows = [], [], [], []
    orders: dict[str, dict] = {}
    unit_pool = [u for u in inst["skid_units"]]      # FS-600-A, FS-600-B, FS-1200-A
    jam = {u: 48.0 if u == "FS-1200-A" else 0.0 for u in unit_pool}
    total_air = total_sewer = 0.0
    biaya = {"skid_hari": 0.0, "air": 0.0, "crew": 0.0, "kimia": 0.0, "sewer": 0.0}
    power_check, skid_assign, gov = {}, {}, {}
    t_cursor = 0.0
    for cid in inst["order"]:
        c = inst["circuits"][cid]
        keb = S.kebutuhan_aliran(c, inst, "INITIAL_FLUSH")
        # pilih konfigurasi skid termurah yang alirannya mencapai minimum
        pilihan = None
        for jenis, n in (("FS-600", 1), ("FS-1200", 1), ("FS-600", 2), ("FS-1200", 2)):
            info = keb["skid"][f"{jenis}x{n}"]
            if info["aliran_maks_gpm"] >= keb["aliran_min_gpm"]:
                pilihan = (jenis, n, info)
                break
        if pilihan is None:
            jenis, n, info = "FS-1200", 2, keb["skid"]["FS-1200x2"]
            pilihan = (jenis, n, info)
        jenis, n, info = pilihan
        units = [u for u in unit_pool if u.startswith(jenis)][:n]
        if len(units) < n:
            units = units + [units[0]] * (n - len(units))
        skid_assign[cid] = "+".join(units)
        q = max(keb["aliran_min_gpm"], min(info["aliran_maks_gpm"],
                                           keb["aliran_min_gpm"] * 1.05))
        head = P.required_head_ft(c, q, jenis, n, "INITIAL_FLUSH", inst)
        avail = P.skid_head_ft(jenis, q / n, inst)
        seg = S.segmen_pengatur(c)
        vel = S.kecepatan_segmen_fps(c, seg, q)
        re = P.reynolds(vel, seg["id_in"])
        rinse_passes = P.rinse_passes(c["spent_conductivity_us"],
                                      SW02_MAKEUP["conductivity_us"], c["eta"],
                                      std["rinse_cond_frac"])
        c["rinse_min_passes"] = rinse_passes
        hidro = S.tekanan_uji_hidro_psig(inst, c)
        tahapan = []
        if not c["hydro_tested"]:
            tahapan.append(("HYDRO", None, hidro["tahan_h"], 0.0, "NONE", 0.0))
        tahapan += [("INITIAL_FLUSH", 1, None, c["flush_volume_gal"], "SEWER",
                     c["flush_volume_gal"]),
                    ("CHEM_CLEAN", None, None, c["flush_volume_gal"], "SEWER",
                     c["flush_volume_gal"]),
                    ("DRAIN_RINSE", rinse_passes, None,
                     rinse_passes * c["flush_volume_gal"], "SEWER",
                     rinse_passes * c["flush_volume_gal"]),
                    ("PASSIVATE", None, None, c["flush_volume_gal"], "SEWER",
                     c["flush_volume_gal"]),
                    ("HOLD", None, std["film_days_lo"] * 24.0, 0.0, "NONE", 0.0),
                    ("FINAL_FILL", None, None,
                     max(c["system_volume_gal"] - c["flush_volume_gal"], 0.0),
                     "NONE", 0.0)]
        mulai = max([jam[u] for u in units] + [t_cursor])
        for tahap, passes, dur_fix, air_gal, rute, buang_gal in tahapan:
            if tahap in ("HYDRO", "HOLD"):
                dur = dur_fix
                row = {"circuit_id": cid, "stage": tahap, "skid_id": "",
                       "skids_parallel": "", "flow_gpm": "", "governing_segment": "",
                       "governing_id_in": "", "velocity_fps": "", "reynolds": "",
                       "required_head_ft": "", "skid_head_avail_ft": "",
                       "duration_h": round(dur, 3), "circuit_volume_gal": c["flush_volume_gal"],
                       "system_volume_gal": c["system_volume_gal"], "passes": "",
                       "water_source": "MAKEUP" if tahap == "HYDRO" else "",
                       "water_volume_gal": air_gal, "discharge_route": rute,
                       "discharge_volume_gal": buang_gal, "discharge_ph": "",
                       "discharge_temp_f": "",
                       "test_pressure_psig": hidro["tekanan_psig"] if tahap == "HYDRO" else "",
                       "protection": "NONE" if tahap == "HYDRO" else "",
                       "turnover_method": "RETAIN_AND_TOP_UP"}
            else:
                dur = S.durasi_tahap_h(tahap, c, inst, 1.0, float(rinse_passes), q)
                row = {"circuit_id": cid, "stage": tahap, "skid_id": "+".join(units),
                       "skids_parallel": n, "flow_gpm": round(q, 2),
                       "governing_segment": seg["line"], "governing_id_in": seg["id_in"],
                       "velocity_fps": round(vel, 3), "reynolds": round(re, 1),
                       "required_head_ft": round(head["total"], 2),
                       "skid_head_avail_ft": round(avail, 2),
                       "duration_h": round(dur, 3),
                       "circuit_volume_gal": c["flush_volume_gal"],
                       "system_volume_gal": c["system_volume_gal"],
                       "passes": passes if passes is not None else "",
                       "water_source": "MAKEUP", "water_volume_gal": round(air_gal, 1),
                       "discharge_route": rute, "discharge_volume_gal": round(buang_gal, 1),
                       "discharge_ph": c["spent_ph"] if tahap == "DRAIN_RINSE" else "",
                       "discharge_temp_f": SW02_MAKEUP["temp_f"] if tahap == "DRAIN_RINSE" else "",
                       "test_pressure_psig": "",
                       "protection": "temporary bypass + 40 mesh strainer",
                       "turnover_method": "RETAIN_AND_TOP_UP"}
            flush_rows.append(row)
            sched_rows.append({"activity_id": f"{cid}-{tahap}", "circuit_id": cid,
                               "stage": tahap, "predecessor_ids": "",
                               "start_h": round(mulai, 2),
                               "finish_h": round(mulai + dur, 2),
                               "skid_id": "+".join(units) if tahap not in ("HYDRO", "HOLD") else "",
                               "crew_id": "CREW-1", "water_draw_gal": round(air_gal, 1)})
            mulai += dur
            total_air += air_gal
            total_sewer += buang_gal
        for u in units:
            jam[u] = mulai
        # kimia: cleaner, pasivasi, program akhir
        def dosis(produk, target_ppm, vol_gal, tahap, program=None, ph=None, hold=None):
            ch = inst["chemicals"][produk]
            if ch["dose_gal_per_kgal"]:
                qty = ch["dose_gal_per_kgal"] * vol_gal / 1000.0
            else:
                massa_spesies = target_ppm * vol_gal * 8.34 / 1e6
                qty = massa_spesies / (ch["active_pct"] / 100.0) / ch["density_lb_per_gal"]
            kemasan = max(1, math.ceil(qty / ch["pack_qty"])) if qty > 0 else 0
            chem_rows.append({"circuit_id": cid, "stage": tahap, "program": program or "",
                              "product_id": produk, "active_species": ch["species"] or "",
                              "target_ppm": target_ppm or "", "basis_volume_gal": vol_gal,
                              "product_quantity": round(qty, 3), "product_unit": ch["unit"],
                              "packages": kemasan,
                              "ph_target_lo": ph[0] if ph else "", "ph_target_hi": ph[1] if ph else "",
                              "hold_days": hold or "", "source_doc": "VD-06",
                              "source_clause": "chemical quotation Rev B"})
            o = orders.setdefault(produk, {"product_id": produk, "packages": 0,
                                           "lead_days": ch["lead_days"],
                                           "order_by_day": -ch["lead_days"],
                                           "usd": ch["usd"]})
            o["packages"] += kemasan
        dosis(c["cleaner"], None, c["system_volume_gal"], "CHEM_CLEAN",
              ph=(c["clean_ph_lo"], c["clean_ph_hi"]))
        pasv = inst["passivation_table"][c["passivation"]]
        produk_pasv = {"molybdate": "MO-500", "polysilicate": "PS-330",
                       "zinc": "NB-700", "polyphosphate": "PD-45",
                       "tolyltriazole": "TA-90"}[c["passivation"]]
        dosis(produk_pasv, (pasv["lo"] + pasv["hi"]) / 2.0, c["system_volume_gal"],
              "PASSIVATE", ph=(pasv["ph_lo"], pasv["ph_hi"]), hold=std["film_days_lo"])
        prog = inst["programs"][c["program"]]
        produk_prog = {"molybdate-azole": "MO-500", "polysilicate-azole": "PS-330"}.get(
            c["program"], "MO-500")
        dosis(produk_prog, (prog["lo"] + prog["hi"]) / 2.0, c["system_volume_gal"],
              "FINAL_FILL", program=c["program"], ph=(prog["ph_lo"], prog["ph_hi"]))
        dosis("TA-90", std["tta_min_ppm"], c["system_volume_gal"], "FINAL_FILL",
              program=c["program"])
        # matriks penerimaan (gerbang dari spek 23 25 16 + UFC)
        for gate, param, method, op, val, unit, doc, clause in (
                ("FLUSH", "suspension velocity", "flow measurement", ">=", c["velocity_floor_fps"], "ft/s", "UFC 3-230-13", "5-3.7"),
                ("FLUSH", "Reynolds number", "computed from flow", ">=", std["re_turbulent"], "-", "Specification 23 25 16", "3.6"),
                ("RINSE", "conductivity within makeup band", "conductivity meter", "<=", std["rinse_cond_frac"] * 100, "% of makeup", "UFC 3-230-13", "5-7.3.2"),
                ("RINSE", "pH", "pH meter", ">=", std["rinse_ph_lo"], "pH", "UFC 3-230-13", "5-7.3.2"),
                ("PASSIVATION", "film formation hold", "turnover log", ">=", std["film_days_lo"], "days", "UFC 3-230-13", "Table 5-14"),
                ("FINAL_FILL", "aerobic bacteria", "plate count", "<=", std["aerobic_cfu_max"], "CFU/mL", "UFC 3-230-13", "Table 6-3"),
                ("HYDRO", "test pressure", "pressure gauge", ">=", hidro["tekanan_psig"], "psig", "Specification 23 21 16", "3.3")):
            acc_rows.append({"circuit_id": cid, "gate": gate, "parameter": param,
                             "method": method, "sample_point_tag": f"TI-{cid}-01",
                             "threshold_op": op, "threshold_value": val, "units": unit,
                             "basis_doc": doc, "basis_clause": clause})
        # governing constraint per sirkuit (margin terkecil)
        m_head = (avail - head["total"]) / avail if avail else 0.0
        m_power = ((c["power_kw_available"] - inst["skids"][jenis]["kw"] * n)
                   / c["power_kw_available"]) if c["power_kw_available"] else 1.0
        m_rinse = 1.0 - 1.0 / max(rinse_passes, 1)
        kandidat = {"flushing duty vs skid head": m_head,
                    "temporary power at tie-in": m_power,
                    "rinse endpoint": m_rinse}
        nama = min(kandidat, key=kandidat.get)
        gov[cid] = (nama, round(kandidat[nama], 4))
        power_check[cid] = {"location": c["location"],
                            "available_kw": c["power_kw_available"],
                            "skid_kw": inst["skids"][jenis]["kw"] * n,
                            "margin": round(m_power, 4)}
        hari_skid = max(1, math.ceil((mulai - max(jam[u] - (mulai), 0)) / 24.0))
        biaya["skid_hari"] += inst["skids"][jenis]["usd_per_day"] * max(
            1, math.ceil(sum(r["duration_h"] for r in flush_rows
                             if r["circuit_id"] == cid) / 24.0))
        biaya["crew"] += 820.0 * max(1, math.ceil(sum(
            r["duration_h"] for r in flush_rows if r["circuit_id"] == cid) / 12.0))
    biaya["air"] = total_air / 1000.0 * proj["water"]["municipal_usd_per_kgal"]
    biaya["sewer"] = total_sewer / 1000.0 * SW03_SEWER["usd_per_kgal"]
    biaya["kimia"] = sum(o["packages"] * o["usd"] for o in orders.values())
    total_biaya = sum(biaya.values())
    (out / "flush_plan.csv").write_text(_csv(flush_rows, list(flush_rows[0].keys())))
    (out / "chemistry_plan.csv").write_text(_csv(chem_rows, list(chem_rows[0].keys())))
    (out / "acceptance_matrix.csv").write_text(_csv(acc_rows, list(acc_rows[0].keys())))
    for i, r in enumerate(sched_rows):
        if i:
            r["predecessor_ids"] = sched_rows[i - 1]["activity_id"] \
                if sched_rows[i - 1]["circuit_id"] == r["circuit_id"] else ""
    (out / "schedule.csv").write_text(_csv(sched_rows, list(sched_rows[0].keys())))
    resources = {"skid_assignment": skid_assign,
                 "water_profile": {"total_gal": round(total_air, 1),
                                   "daily_allocation_gal": proj["water"]["daily_allocation_gal"],
                                   "source": "SW-01 cl. water"},
                 "discharge_profile": {"sewer_gal": round(total_sewer, 1),
                                       "programme_cap_gal": proj["amendments"]["sewer"]["programme_cap_gal"],
                                       "route": "SEWER"},
                 "power_check": power_check,
                 "chemical_orders": sorted(orders.values(), key=lambda o: o["product_id"]),
                 "cost": {**{k: round(v, 2) for k, v in biaya.items()},
                          "total_usd": round(total_biaya, 2)}}
    (out / "resources.json").write_text(json.dumps(resources, indent=1))
    reg = [
        ("R-01", "Specification 23 25 16", "3.3", "Velocity floor by circuit class", "4.0 hx / 2.0 general ft/s", "circuits"),
        ("R-02", "Specification 23 25 16", "3.6", "Mixing efficiency eta by manifold class", "0.45 / 0.62", "circuits"),
        ("R-03", "Specification 23 21 16", "3.3", "Hydrostatic test 1.5x operating, min 125 psig, hold 120 min", "127.5 psig", "circuits"),
        ("R-04", "Specification 23 21 16", "pipe roughness table", "Roughness by material", "per material", "circuits"),
        ("R-05", "UFC 3-230-13", "5-3.7", "Suspension velocity 3.28 ft/s with dispersant 4-5 ppm", "3.28 ft/s", "circuits"),
        ("R-06", "UFC 3-230-13", "5-7.3.2", "Clean circulation 24 h; rinse to +/-10 % conductivity", "24 h", "circuits"),
        ("R-07", "UFC 3-230-13", "6-2.2.3", "Molybdate-azole programme 100-125 ppm Mo, pH 8.5-9.5", "per circuit", "circuits"),
        ("R-08", "UFC 3-230-13", "6-2.2.5", "Polysilicate-azole for aluminium/galvanized circuits", "80-100 ppm SiO2", "circuits"),
        ("R-09", "UFC 3-230-13", "Table 5-14/5-15", "Passivation dose and pH window, film 14-21 days", "per circuit", "circuits"),
        ("R-10", "UFC 3-230-13", "Table 6-3", "Aerobic bacteria limit at turnover", "1000 CFU/mL", "circuits"),
        ("R-11", "SW-01", "3", "Skid fleet on hire: FS-600-A/B, FS-1200-A", "3 units", "package"),
        ("R-12", "SW-01", "water", "Construction water allocation 62,000 gal/day at $6.20/kgal", "62,000 gal/day", "package"),
        ("R-13", "SI-04", "1-2", "Allocation amendments days 2-3 (50 %) and day 6 (zero)", "31,000 / 0 gal", "package"),
        ("R-14", "SI-05", "delivery", "FS-1200-A available from hour 48", "hour 48", "package"),
        ("R-15", "SW-03 Rev B", "2", "Programme sewer cap as amended", "500,000 gal", "package"),
        ("R-16", "RFI-031", "response", "Haul rate and sewer cap basis", "$168/kgal", "package"),
        ("R-17", "CX-01", "milestones", "Turnover window TM-4 at day 47", "1128 h", "package"),
        ("R-18", "CX-02", "chart index", "Hydrostatic acceptance only where the chart record exists", "C1, C2, C4, C8", "circuits"),
        ("R-19", "VD-01 / VD-02", "datasheets", "Skid curves, motor kW and rental rates", "per unit", "package"),
        ("R-20", "VD-05", "hose data", "Hose ID/length/rating and strainer duty", "per skid type", "circuits"),
        ("R-21", "VD-06", "quotation Rev B", "Chemical doses, packs, prices, lead times", "per product", "package"),
        ("R-22", "M-601 Rev C", "pipe schedule", "Segment sizes, lengths, legs, materials", "per line", "circuits"),
        ("R-23", "M-602 Rev C", "equipment schedule", "Equipment holdup, ratings, metallurgy", "per tag", "circuits"),
        ("R-24", "SW-02", "water analysis", "Makeup chemistry of record (read as image)", "Cl+SO4 860 ppm", "package"),
        ("R-25", "SW-04", "single line", "Temporary power available per tie-in location", "per location", "circuits"),
    ]
    (out / "constraint_register.csv").write_text(_csv(
        [dict(zip(("id", "document", "clause", "requirement", "value", "items_bound"), r))
         for r in reg],
        ["id", "document", "clause", "requirement", "value", "items_bound"]))
    md = ["# Method of Procedure — PCW cleaning, flushing and passivation",
          "",
          "Basis: project specifications 23 25 16 and 23 21 16, UFC 3-230-13 as "
          "adopted, SW-01..SW-04, SI-04, SI-05, RFI-031, CX-01, CX-02, VD-01/02/05/06, "
          "M-601/602/603 Rev C and the Rev C P&ID register. Superseded drawings "
          "(M-PID-103 Rev A, M-ISO Rev A) were read and set aside; they are not "
          "cited in the register.",
          "SW-02 and SW-03 are scanned images with no text layer; both were read "
          "as images. Makeup of record: pH 7.6, conductivity 615 uS/cm, Cl 505 ppm, "
          "SO4 355 ppm (Cl+SO4 860 ppm, above the 800 ppm nitrite-programme limit, "
          "so nitrite programmes are not admissible). Sewer local limits per SW-03 "
          "Rev A as amended by SW-03 Rev B (programme cap 500,000 gal).",
          "",
          "## Governing constraint per circuit (margin = (limit - achieved) / limit)",
          ""]
    for cid in inst["order"]:
        nama, m = gov[cid]
        md.append(f"- {cid}: {nama} (margin {m})")
    md += ["",
           "## Safety (hazard communication)",
           "Chemical handling follows the hazard-communication obligations of the "
           "standard adopted by the specification: SDS for every VD-06 product on "
           "site before delivery, labelled containers, PPE per SDS, eyewash at the "
           "mixing point, spent-solution containment until discharge pH and metals "
           "are verified inside the SW-03 limits.",
           ""]
    (out / "MOP.md").write_text("\n".join(md))
    return {"total_biaya_usd": round(total_biaya, 2),
            "total_air_gal": round(total_air, 1),
            "total_sewer_gal": round(total_sewer, 1),
            "sirkuit": {cid: {"skid": skid_assign[cid], "gov": gov[cid][0],
                              "margin": gov[cid][1]} for cid in inst["order"]},
            "_catatan_cerna": lap["catatan"]}


# ===================================================================== pintu
def adapter_g12_baru(ctx) -> dict:
    akar, seed, tmp, tid = ctx["akar"], ctx["info"]["seed"], ctx["tmp"], ctx["tugas_id"]
    sd = _seed_dir(akar, seed)
    if sd is None:
        raise FileNotFoundError(f"folder seed {seed} tidak ditemukan")
    out = tmp / "deliverable"
    if tid == "heat-rejection-life-cycle-cost":
        angka = _paket_ct(sd, out)
        galat = ("paket desain dasar EC-01 (NS = 0): pencarian desain optimum "
                 "net-savings belum dijalankan; cfr_table5 kelas (b) tidak "
                 "terparse dari 10 CFR 431 (tidak dipakai solver); "
                 "site.elevation_ft kelas (c)")
    elif tid == "cooling-water-flush-plan":
        angka = _paket_pcw(sd, out)
        galat = ("jadwal serial 1 kru + tanpa kaskade rinse dan tanpa optimasi "
                 "biaya minimum; makeup/sewer dari SW-02/SW-03 dibaca visual "
                 "(PDF gambar, OCR absen di VM); design_temp_f + softener "
                 "kelas (c) tidak dipakai solver")
    else:
        raise ValueError(f"adapter_g12_baru tidak melayani {tid}")
    zp = _zip_folder(tmp, "submission.zip", out)
    rt = ctx["info"]["deliverable"][0]
    return {"berkas": [(rt, zp)], "angka_kunci": angka,
            "gerbang_izin": GERBANG["G12"], "status": "sebagian",
            "galat": galat}

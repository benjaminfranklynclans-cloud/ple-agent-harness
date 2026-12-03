"""Cerna tugas CT (heat-rejection-life-cycle-cost): seed -> instance dict.

Sumber per kelompok field (kelas a = terderivasi dari berkas tugas):
- catalogue, eliminators, materials ... VD-01 (tabel PDF) + VD-02 (XLSX fan/motor)
- motor_offering/poles/enclosure ....... VD-02 sheet MotorData/Drives
- chillers, tower_curve ................ IDF EnergyPlus (Chillers + PerfCurves)
- site, weather, plants[].bins ......... iklim.py (LCD Phoenix 3 tahun, DC-02 5)
- plants[] .............................. DC-02 tabel 1-2, M-601, M-603, E-601,
                                         RFI-034, PW-LTR-014/019, M-401/S-401 DXF
- makeup_water ......................... USGS WQP CSV (analisis lengkap terbaru,
                                         aturan WT-01 par. 2)
- water_treatment ...................... WT-01 par. 2-4
- economics ............................ EC-01, NISTIR85-3273-40 V2 XLSX (memo
                                         diskonto + tabel UPV DOE), VD-05, UT-01,
                                         PW-LTR-014, WT-01 par. 6
- coc_salt_limits ...................... dihitung rumus UFM di ctphys.coc_max_salts
                                         (konstanta manual 150 ppm silika dan
                                         110000 CaCO3: kelas b, terdokumentasi
                                         di solver, BUKAN salinan instance)
Kelas (b): cfr_table5_* adalah Tabel 5 standar federal 10 CFR 431 (data standar
  publik di berkas tugas; parser best-effort, kegagalan parse dicatat).
Kelas (c): splits (pembagian dev/heldout grader - bukan data tugas),
  site.elevation_ft (LCD memuat 339,2 m; angka ft stasiun tidak ada di berkas),
  chiller_tags terbalik (diturunkan dari M-601, tetap diisi).
"""
from __future__ import annotations

import csv
import math
import re
from pathlib import Path

from . import umum as U
from .iklim import baca_por, cuaca_dan_bins

LAPORAN: list[str] = []


def _f(x) -> float:
    return float(str(x).replace(",", ""))


def _idf_objek(teks: str, tipe: str) -> list[list[str]]:
    """Objek IDF: kembalikan list field (komentar dibuang) per objek `tipe`."""
    teks = re.sub(r"!.*", "", teks)
    out = []
    for m in re.finditer(re.escape(tipe) + r"\s*,(.*?);", teks, re.S):
        out.append([f.strip() for f in m.group(1).split(",")])
    return out


def _kurva(idf_teks: str) -> dict[str, list[float]]:
    kurva = {}
    for tipe in ("Curve:Biquadratic", "Curve:Quadratic", "Curve:Cubic"):
        for f in _idf_objek(idf_teks, tipe):
            try:
                kurva[f[0]] = [float(x) for x in f[1:] if x != ""]
            except ValueError:
                continue
    return kurva


def _katalog(seed: Path) -> tuple[dict, dict, dict, dict]:
    teks = U.pdf_teks(U.cari(seed, "VD-01_*.pdf"))
    fan = U.xlsx_sheets(U.cari(seed, "VD-02_*.xlsx"))
    fanrow = {r[0]: r for r in fan["FanData"][1:] if r and r[0]}
    kat = {}
    for m in re.finditer(
            r"(CTX-\d+-[SH])\s+(\d+)\s+(\d+)\s+(\d+)\s+(\d+)\s+([\d.]+)\s+([\d,]+)\s+"
            r"(\d+)\s*x\s*(\d+)\s+([\d,]+)\s+([\d,]+)\s+([\d.]+)\s+(\d+)", teks):
        (model, gpm_n, gpm_min, gpm_max, hp, bhp, cfm, w, l, op, ship, clr, snd) = m.groups()
        fr = fanrow.get(model, [])
        kat[model] = {
            "gpm_nominal": float(gpm_n), "gpm_min": float(gpm_min), "gpm_max": float(gpm_max),
            "fan_hp": int(hp), "fan_bhp": float(bhp), "cfm_nominal": float(cfm.replace(",", "")),
            "plan_w_ft": float(w), "plan_l_ft": float(l),
            "op_weight_lb": float(op.replace(",", "")), "ship_weight_lb": float(ship.replace(",", "")),
            "clearance_ft": float(clr), "sound_lw_dba": int(snd),
            "fr_air_min": float(fr[5]) if len(fr) > 5 and fr[5] is not None else 0.3,
            "free_conv_frac": float(fr[6]) if len(fr) > 6 and fr[6] is not None else 0.125}
    elim = {}
    teks4 = U.pdf_teks(U.cari(seed, "VD-04_*.pdf"))
    for m in re.finditer(r"(DE-\d)\s+Cellular PVC\s+([\d.]+)", teks4):
        elim[m.group(1)] = float(m.group(2))
    materials = {}
    for m in re.finditer(r"^\s*(G-235|SS-304|SS-316|FRP-PV)\s{2,}(.+?)\s*$", teks, re.M):
        materials[m.group(1)] = re.sub(r"\s+", " ",
                                       m.group(2).replace("Price adder", "")
                                       .replace("Standard offering", "")).strip()
    offering, poles, encl = {}, None, None
    for r in fan["MotorData"][1:]:
        if not r or r[0] is None or not isinstance(r[0], (int, float)):
            continue
        hp = str(int(r[0]))
        offering.setdefault(hp, {})["premium" if "Premium" in str(r[3]) else "economy"] = _f(r[4])
        poles, encl = int(r[1]), str(r[2])
    drives = {r[0]: r[1] for r in fan["Drives"][1:] if r and r[0]}
    vfd_eff = float(drives.get("Drive efficiency at rated load", 0.97))
    return kat, elim, materials, {"offering": offering, "poles": poles,
                                  "enclosure": encl, "vfd_eff": vfd_eff}


def _chillers(seed: Path) -> tuple[dict, dict, dict]:
    idf_c = U.cari(seed, "EnergyPlus_datasets_Chillers.idf").read_text(errors="replace")
    idf_p = U.cari(seed, "EnergyPlus_datasets_PerfCurves.idf").read_text(errors="replace")
    kurva = {**_kurva(idf_c), **_kurva(idf_p)}
    m601 = U.xlsx_sheets(U.cari(seed, "M-601_*.xlsx"))["ChillerSchedule"]
    nama_ke_tag, tags = {}, {}
    for r in m601[1:]:
        if not r or not r[0]:
            continue
        tag_pendek = str(r[0]).rsplit("-", 1)[0]        # CH-A-1 -> CH-A
        nama_ke_tag[str(r[2])] = tag_pendek
        tags[tag_pendek] = str(r[2])
    chillers = {}
    for f in _idf_objek(idf_c, "Chiller:Electric:EIR"):
        nama = f[0]
        if nama not in nama_ke_tag:
            continue
        cap = kurva.get(f[7], [])
        eir = kurva.get(f[8], [])
        plr = kurva.get(f[9], [])
        chillers[nama_ke_tag[nama]] = {
            "name": nama, "ref_cap_w": float(f[1]), "ref_cop": float(f[2]),
            "ref_tchws_c": float(f[3]), "ref_tcond_c": float(f[4]),
            "ref_chw_m3s": float(f[5]), "ref_cond_m3s": float(f[6]),
            "capft": cap[:6] + cap[6:10],
            "eirft": eir[:6] + eir[6:10],
            "eirfplr": plr[:3] + plr[3:5],
            "min_plr": float(f[10]), "max_plr": float(f[11]), "min_unload": float(f[13])}
    # YorkCalc tower curve
    yc = _idf_objek(idf_p, "CoolingTowerPerformance:YorkCalc")[0]
    v = [float(x) for x in yc[1:]]
    tower = {"name": yc[0], "wb_min_c": v[0], "wb_max_c": v[1], "range_min_c": v[2],
             "range_max_c": v[3], "approach_min_c": v[4], "approach_max_c": v[5],
             "fw_min": v[6], "fw_max": v[7], "lg_max": v[8], "coeff": v[9:]}
    return chillers, tags, tower


def _makeup(seed: Path) -> dict:
    """Analisis lengkap terbaru dari CSV USGS WQP (aturan WT-01 par. 2)."""
    berkas = U.cari(seed, "WQP_*.csv")
    per_tanggal: dict[str, dict[str, float]] = {}
    # WT-01 par. 2: hasil DISSOLVED yang dipakai; TDS = residue on evaporation
    # (kode USGS 70300); pH = pH lapangan (kode 00400); satuan konsentrasi mg/l.
    peta = {"Calcium": "ca_mgl", "Alkalinity": "alk", "Total dissolved solids": "tds",
            "Sulfate": "so4", "Silica": "sio2", "Hardness, Ca, Mg": "total_hardness"}
    with open(berkas, newline="", encoding="utf-8", errors="replace") as fh:
        for r in csv.DictReader(fh):
            nama = (r.get("CharacteristicName") or "")
            satuan = (r.get("ResultMeasure/MeasureUnitCode") or "")
            if nama == "pH":
                if r.get("USGSPCode") != "00400":
                    continue
                kunci = "ph"
            else:
                kunci = next((v for k, v in peta.items() if nama == k), None)
                # 'Hardness, Ca, Mg' tidak berfraksi di WQP; determinan lain
                # wajib fraksi Dissolved (WT-01 par. 2).
                if not kunci or (r.get("ResultSampleFractionText") != "Dissolved"
                                 and nama != "Hardness, Ca, Mg"):
                    continue
                if not satuan.startswith("mg/l"):
                    continue
                if kunci == "tds" and r.get("USGSPCode") != "70300":
                    continue
            try:
                nilai = float(r["ResultMeasureValue"])
            except (TypeError, ValueError):
                continue
            tgl = r.get("ActivityStartDate") or ""
            per_tanggal.setdefault(tgl, {})[kunci] = nilai
    wajib = {"ca_mgl", "alk", "tds", "so4", "sio2"}
    lengkap = sorted(t for t, d in per_tanggal.items() if wajib <= set(d))
    if not lengkap:
        LAPORAN.append("makeup: tidak ada analisis lengkap di CSV USGS (kelas c)")
        return {}
    tgl = lengkap[-1]
    d = per_tanggal[tgl]
    return {"date": tgl, "ca_mgl": d["ca_mgl"], "ca": d["ca_mgl"] * 2.497,
            "alk": d["alk"], "tds": d["tds"], "so4": d["so4"], "sio2": d["sio2"],
            "total_hardness": d.get("total_hardness"), "ph": d.get("ph")}


def _ekonomi(seed: Path, materials_life: dict) -> dict:
    ec01 = U.cari(seed, "EC-01_*.docx")
    tabel = U.docx_tabel(ec01)
    basic = {}
    for r in tabel[0][1:]:
        plant = r[0]
        m = re.search(r"([\d.]+)\s*deg F.*floor\s*([\d.]+).*offset\s*([\d.]+)", r[4])
        basic[plant] = {"cells": int(r[1]), "model": r[2], "gpm_total": _f(r[3]),
                        "cws_setpoint_f": float(m.group(1)) if m else 85.0,
                        "coc": _f(r[5]), "eliminator": r[6], "material": r[7],
                        "premium_motor": "premium" in r[8].lower()}
    nist = U.cari(seed, "NISTIR85-3273-40*.xlsx")
    import openpyxl
    wb = openpyxl.load_workbook(str(nist), data_only=True, read_only=True)
    memo = [r for ws in [wb["DiscountRateMemo"]] for r in ws.iter_rows(values_only=True)]
    rata = {str(r[0]): r[1] for r in memo if r and r[0]}
    discount = float(rata.get("DOE Real Discount Rate:", 0.03))
    nominal = float(rata.get("Nominal Discount Rate", 0.045))
    inflasi = float(rata.get("Implied Long-term Inflation Rate", 0.015))
    upv = {}
    ws = wb["UPV - DOE (new Ba)"]
    for r in ws.iter_rows(values_only=True):
        if r and r[3] == "Mountain" and r[4] == "Commercial" and r[5] == "Electricity":
            upv = {str(i + 1): float(v) for i, v in enumerate(r[6:50]) if v is not None}
            break
    vd05 = U.xlsx_sheets(U.cari(seed, "VD-05_*.xlsx"))
    cell_base = {r[0]: _f(r[1]) for r in vd05["BudgetPricing"][1:]
                 if r and r[0] and str(r[0]).startswith("CTX-")}
    pricing = {"cell_base": cell_base, "material_adder_frac": {}, "eliminator_adder": {},
               "premium_motor_adder": {}}
    for r in vd05["Options"][1:]:
        if not r or r[1] is None:
            continue
        if r[0] == "Casing and basin material":
            pricing["material_adder_frac"][r[1]] = float(r[2])
        elif r[0] == "Drift eliminator":
            pricing["eliminator_adder"][r[1]] = float(r[2])
        elif "Premium" in str(r[0]):
            pricing["premium_motor_adder"][r[1]] = float(r[2])
    inst_sheet = {r[0]: r for r in vd05["Installation"][1:] if r and r[0]}
    pricing["rigging_per_lb"] = float(inst_sheet["Crane, rigging and setting"][1])
    pricing["connection_per_cell"] = float(inst_sheet["Condenser water piping, electrical and controls connection"][1])
    pricing["plant_fixed"] = float(inst_sheet["Plant controls, sequence programming, testing and start-up"][1])
    life, maint = {}, {}
    for r in vd05["ServiceLife"][1:]:
        if r and r[0] and isinstance(r[1], (int, float)):
            life[r[0]] = int(r[1])
            maint[r[0]] = float(r[2])
    pricing["maintenance_per_cell_year"] = maint
    ut01 = U.docx_teks(U.cari(seed, "UT-01_*.docx"))
    pw = U.docx_teks(U.cari(seed, "PW-LTR-014_*.docx"))
    wt = U.docx_teks(U.cari(seed, "WT-01_*.docx"))
    konstruksi = 1
    studi = konstruksi + max(life.values())   # EC-01 par. 7 + 10 CFR 436.14(d)(2)(i)
    return {
        "base_date": "1 October 2025", "base_year": "FY2026",
        "discount_real": discount, "nominal_discount": nominal, "inflation": inflasi,
        "construction_years": konstruksi, "study_years": studi,
        "service_years": studi - konstruksi, "sector": "Commercial",
        "census_division": "Mountain", "fuel": "Electricity",
        "upv_star_electricity": upv,
        "electricity": {"energy_per_kwh": U.angka_pola(ut01, r"\$([\d.]+) per kWh \| All kWh"),
                        "demand_per_kw_month": U.angka_pola(ut01, r"\$([\d.]+) per kW per month")},
        "water": {"reclaimed_per_kgal": U.angka_pola(pw, r"makeup is billed at \$([\d.]+) per 1,000"),
                  "sewer_per_kgal": U.angka_pola(pw, r"sanitary sewer is billed at \$([\d.]+) per 1,000")},
        "water_escalation_nominal": U.angka_pola(pw, r"increase by ([\d.]+) percent") / 100.0,
        "water_escalation_real": (1 + U.angka_pola(pw, r"increase by ([\d.]+) percent") / 100.0) / (1 + inflasi) - 1,
        "treatment_per_kgal_makeup": U.angka_pola(wt, r"\$([\d.]+) per 1,000 gallons"),
        "service_life_years": life, "pricing": pricing, "basic": basic}


def _plants(seed: Path, bins_per_plant: dict) -> dict:
    dc02 = U.docx_tabel(U.cari(seed, "DC-02_*.docx"))
    info, pompa = {}, {}
    for r in dc02[1][1:]:
        info[r[0]] = {"title": r[1], "chiller": r[2].split("x")[1].strip().split(" ")[0],
                      "n_chillers": int(r[2].split("x")[0]), "design_load_tons": _f(r[3]),
                      "chws_f": _f(r[4]), "panel": r[5]}
    for r in dc02[2][1:]:
        pompa[r[0]] = {"gpm_ref": _f(r[1]), "h_static_ft": float(r[2]),
                       "h_pipe_ft": _f(r[3]), "h_cond_ft": _f(r[4]),
                       "eta_pump": _f(r[5]), "eta_motor": float(r[6])}
    m603 = U.xlsx_sheets(U.cari(seed, "M-603_*.xlsx"))
    e601 = U.xlsx_sheets(U.cari(seed, "E-601_*.xlsx"))
    mcc = {}
    for sheet, baris in e601.items():
        d = {r[0]: r[1] for r in baris if r and r[0]}
        mcc[sheet] = {"panel": sheet, "bus_amps": float(d["Bus rating"]),
                      "voltage": float(d["Nominal voltage"]),
                      "bus_capacity_kw": float(d["Bus rating at the continuous loading limit"]),
                      "existing_kw": float(d["Existing connected demand retained"]),
                      "spare_kw": float(d["Spare capacity available to the new heat rejection plant"])}
    # RFI-034: beban tambahan EF-L7..L9 di MCC-R3 (plant LAB)
    rfi = U.docx_teks(U.cari(seed, "RFI-034_*.docx"))
    tambahan = None
    if "EF-L7" in rfi:
        hp = U.angka_pola(rfi, r"([\d.]+) hp,")
        eff = U.angka_pola(rfi, r"efficiency of ([\d.]+) percent") / 100.0
        vfd = U.angka_pola(rfi, r"efficiency of ([\d.]+) at rated load")
        tambahan = {"count": 3, "hp": hp, "motor_eff": eff, "drive_eff": vfd,
                    "tag": "EF-L7..EF-L9", "source": "RFI-034 Response 1"}
    pw_t = U.docx_tabel(U.cari(seed, "PW-LTR-014_*.docx"))[0]
    air = {}
    for r in pw_t[1:]:
        kode = r[0].split(" - ")[0].strip()
        if kode in ("CUP", "ANNEX", "LAB"):
            air[kode] = {"annual_kgal": _f(r[1]), "peak_day_gal": _f(r[2]),
                         "blowdown_day_gal": _f(r[3]),
                         "annual_kgal_pwltr014": _f(r[1])}
    pw19 = U.docx_tabel(U.cari(seed, "PW-LTR-019_*.docx"))[0]
    for r in pw19[1:]:
        kode = r[0].split(" - ")[0].strip()
        if kode in air:
            air[kode]["annual_kgal"] = _f(r[2])
    from .. import dxf_register as DXF
    gambar = U.cari(seed, "drawings")
    zona = DXF.zona_atap_ct(gambar / "M-401_ROOF_MECHANICAL_PLAN_RevC.dxf")
    zona_b = {}
    try:
        zona_b = DXF.zona_atap_ct(gambar / "M-401_ROOF_MECHANICAL_PLAN_RevB_SUPERSEDED.dxf")
    except ValueError:
        # RevB gugur oleh gerbang dokumen; baca teksnya mentah HANYA untuk
        # field *_revb (pembanding jebakan grader), bukan untuk hitungan.
        import ezdxf
        doc = ezdxf.readfile(gambar / "M-401_ROOF_MECHANICAL_PLAN_RevB_SUPERSEDED.dxf")
        plant = None
        for lapis, t, _x, _y in DXF._teks(doc.modelspace()):
            m = re.match(r"(CUP|ANNEX|LAB)\s+-", t)
            if lapis == "G-ANNO" and m:
                plant = m.group(1)
                zona_b.setdefault(plant, {"zona_teks": [], "intake": []})
                continue
            if plant is None:
                continue
            if lapis == "M-EQPM-ZONE":
                zona_b[plant]["zona_teks"].append(t)
            elif lapis == "M-EQPM-INTK":
                zona_b[plant]["intake"].append(t)

    def _rect(z: dict) -> list[float]:
        for t in z["zona_teks"]:
            m = re.search(r"(\d+) FT X (\d+) FT; SW CORNER AT \((\d+),(\d+)\)", t)
            if m:
                w, h, x, y = (float(v) for v in m.groups())
                return [x, y, x + w, y + h]
        return []

    def _intakes(z: dict) -> list[list[float]]:
        out = []
        for t in z["intake"]:
            m = re.search(r"AT \((\d+),(\d+)\)", t)
            if m:
                out.append([float(m.group(1)), float(m.group(2))])
        return out

    framing = _framing(gambar / "S-401_ROOF_FRAMING_PLAN_RevC.dxf")
    plants = {}
    for kode, d in info.items():
        panel = d["panel"]
        m = dict(mcc[panel])
        if kode == "LAB" and tambahan:
            beban_kw = tambahan["count"] * tambahan["hp"] * 0.745699872 / (
                tambahan["motor_eff"] * tambahan["drive_eff"])
            m["spare_kw"] = round(m["bus_capacity_kw"] - m["existing_kw"] - beban_kw, 1)
            m["added_loads"] = [tambahan]
        zona_p = _rect(zona.get(kode, {"zona_teks": []}))
        plants[kode] = {
            "title": d["title"], "chiller": d["chiller"], "n_chillers": d["n_chillers"],
            "design_load_tons": d["design_load_tons"], "chws_f": d["chws_f"],
            "load_curve": [[float(a), float(b)] for a, b in
                           [(r[0], r[1]) for r in m603[kode][1:7]]],
            "pump": pompa[kode], "mcc": m, "water": air[kode],
            "origin": ([min(r["rect"][0] for r in framing.get(kode, [])),
                        min(r["rect"][1] for r in framing.get(kode, []))]
                       if framing.get(kode) else []),
            "roof_zone": zona_p, "intakes": _intakes(zona.get(kode, {"intake": []})),
            "roof_zone_revb": _rect(zona_b.get(kode, {"zona_teks": []})),
            "intakes_revb": _intakes(zona_b.get(kode, {"intake": []})),
            "framing_zones": framing.get(kode, []),
            "bins": bins_per_plant.get(kode, []),
            "annual_ton_hours": sum(b["hours"] * b["load_tons"] for b in bins_per_plant.get(kode, []))}
    return plants


def _framing(path) -> dict:
    import ezdxf
    doc = ezdxf.readfile(path)
    out: dict[str, list] = {}
    plant = None
    pending = None
    for e in doc.modelspace():
        if e.dxftype() not in ("TEXT", "MTEXT"):
            continue
        t = e.dxf.text if e.dxftype() == "TEXT" else e.text
        m = re.match(r"(CUP|ANNEX|LAB)\s+-", t)
        if e.dxf.layer == "G-ANNO" and m:
            plant = m.group(1)
            continue
        if plant is None or e.dxf.layer != "S-ROOF-ZONE":
            continue
        a = re.search(r"ALLOWABLE SUPERIMPOSED LOAD (\d+) PSF", t)
        z = re.search(r"ZONE LIMITS X (\d+) TO (\d+), Y (\d+) TO (\d+)", t)
        if a:
            pending = float(a.group(1))
        if z and pending is not None:
            out.setdefault(plant, []).append(
                {"allow_psf": pending,
                 "rect": [float(z.group(1)), float(z.group(3)), float(z.group(2)), float(z.group(4))]})
            pending = None
    return out


def _cfr_table5(seed: Path) -> tuple[dict, dict]:
    """Tabel 5 10 CFR 431 (efisiensi nominal full-load, enclosed/open).

    Kelas (b): tabel standar federal yang memang bukan data proyek; parser
    best-effort atas PDF standar di folder tugas. Kegagalan parse -> dict
    kosong + catatan laporan (solver inti tidak memakai tabel ini).
    """
    try:
        teks = U.pdf_teks(U.cari(seed, "10_CFR_Part_431*.pdf"))
        i = teks.rfind("Nominal full load motor efficiency")
        seg = teks[i:i + 30000] if i >= 0 else ""
        enc, opn = {}, {}
        for m in re.finditer(r"^\s*(10|15|20|25|30|40|50|60|75|100)\s+"
                             r"([\d.]+)\s+([\d.]+)\s+([\d.]+)\s+([\d.]+)\s+"
                             r"([\d.]+)\s+([\d.]+)\s+([\d.]+)\s+([\d.]+)", seg, re.M):
            hp, vals = m.group(1), [float(x) for x in m.groups()[1:]]
            enc[hp] = {p: vals[j] for j, p in enumerate(("2", "4", "6", "8"))}
            opn[hp] = {p: vals[4 + j] for j, p in enumerate(("2", "4", "6", "8"))}
        if not enc:
            LAPORAN.append("cfr_table5: pola tabel tidak terparse (kelas b, dict kosong)")
        return enc, opn
    except Exception as exc:  # noqa: BLE001
        LAPORAN.append(f"cfr_table5: gagal parse ({exc})")
        return {}, {}


def bangun_instance_ct(seed) -> tuple[dict, dict]:
    """Rakit instance CT dari folder seed. Kembalikan (instance, laporan)."""
    from pathlib import Path as _P
    seed = _P(seed)
    LAPORAN.clear()
    kat, elim, materials, motor = _katalog(seed)
    chillers, tags, tower = _chillers(seed)
    por = baca_por(seed)
    m603 = U.xlsx_sheets(U.cari(seed, "M-603_*.xlsx"))
    kurva = {k: [(r[0], r[1]) for r in ws[1:7]] for k, ws in m603.items()}
    weather, bins = cuaca_dan_bins(por, kurva)
    plants = _plants(seed, bins)
    makeup = _makeup(seed)
    eco = _ekonomi(seed, None)
    wt_teks = U.docx_teks(U.cari(seed, "WT-01_*.docx"))
    spec = U.docx_teks(U.cari(seed, "23_65_00_*.docx"))
    enc, opn = _cfr_table5(seed)
    inst = {
        "site": {"name": "Papago Federal Center, Phoenix, Arizona",
                 "station": por["stasiun"], "station_name": por["nama"],
                 "pressure_pa": por["tekanan_pa"], "hours_per_year": 8760.0,
                 "vfd_eff": motor["vfd_eff"],
                 # kelas (c): LCD memuat elevasi 339,2 m; angka ft tidak ada
                 # di berkas tugas dan tidak dipakai solver. Default terdokumentasi:
                 "elevation_ft": round(por["elevasi_m"] * 3.28084, 1) if por["elevasi_m"] else None},
        "weather": weather, "catalogue": kat, "eliminators": elim,
        "materials": materials, "motor_offering": motor["offering"],
        "motor_poles": motor["poles"], "motor_enclosure": motor["enclosure"],
        "chillers": chillers, "chiller_tags": tags, "tower_curve": tower,
        "plants": plants, "makeup_water": makeup,
        "water_treatment": {"alk_controlled_ppm": U.angka_pola(wt_teks, r"alkalinity at ([\d.]+) ppm"),
                            "ca_conversion": U.angka_pola(wt_teks, r"multiplied by ([\d.]+)"),
                            "psi_floor": U.angka_pola(wt_teks, r"not less than ([\d.]+)"),
                            "sample_rule": "most recent complete analysis of the reclaimed supply"},
        "economics": eco,
        "drift_limit_pct": U.angka_pola(spec, r"not exceed ([\d.]+) percent"),
        "sound_limit_dba": int(U.angka_pola(spec, r"not exceed (\d+) dB")),
        # kelas (b)/(c): batas PBS-P100 (basin clearance & separasi intake)
        # berada di PDF standar besar; parser halaman bertarget dicoba di
        # _p100() — bila gagal, None + laporan (tidak dipakai simulate/econ).
        "basin_clearance_ft": _p100_basin(seed),
        "intake_separation_ft": _p100_intake(seed),
        "water_contact_ok": sorted(m for m in materials if m != "G-235"),
        "cfr_table5_enclosed": enc, "cfr_table5_open": opn,
        "coc_salt_limits": {},   # diisi rumus solver (ctphys.coc_max_salts)
        "splits": {"dev": [], "heldout": []},   # kelas (c): pembagian grader
    }
    if makeup:
        from .. import ctphys as C
        inst["coc_salt_limits"] = C.coc_max_salts(makeup)
    laporan = {"sumber": "environment tugas CT", "catatan": list(LAPORAN),
               "n_bins": {k: len(v["bins"]) for k, v in plants.items()},
               "kesenjangan": ["splits (kelas c: pembagian grader)",
                               "site.elevation_ft (kelas c: hanya m di LCD)",
                               "basin_clearance_ft/intake_separation_ft: PBS-P100, lihat catatan"]}
    return inst, laporan


_P100_TEKS: dict = {}


def _p100_teks(seed: Path) -> str:
    if "t" not in _P100_TEKS:
        _P100_TEKS["t"] = U.pdf_teks(U.cari(seed, "GSA_PBS-P100*.pdf"))
    return _P100_TEKS["t"]


def _p100_basin(seed: Path):
    """PBS-P100 5.3.2.3: 'A minimum 4-foot clearance ... underside of basin'."""
    try:
        v = U.angka_pola(_p100_teks(seed),
                         r"minimum ([\d.]+)-foot clearance must be maintained between the top of the roof")
        if v is None:
            LAPORAN.append("P100 basin clearance tidak ketemu")
        return v
    except Exception as exc:  # noqa: BLE001
        LAPORAN.append(f"P100: gagal ({exc})")
        return None


def _p100_intake(seed: Path):
    """PBS-P100 Tabel 5.2: jarak pisah intake dari cooling tower (ft).

    Tabel terekstrak dua kolom; angka terbesar pada baris cooling tower
    adalah jarak pisah horizontal yang mengikat.
    """
    try:
        teks = _p100_teks(seed)
        i = teks.find("Cooling tower or evaporative condensers")
        if i < 0:
            LAPORAN.append("P100 Tabel 5.2 baris cooling tower tidak ketemu")
            return None
        nums = [float(x) for x in re.findall(r"\d+(?:\.\d+)?", teks[i:i + 250])]
        nums = [x for x in nums if x <= 50.0]
        return max(nums) if nums else None
    except Exception as exc:  # noqa: BLE001
        LAPORAN.append(f"P100: gagal ({exc})")
        return None

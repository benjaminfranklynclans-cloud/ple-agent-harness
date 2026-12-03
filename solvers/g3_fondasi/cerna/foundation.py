"""Cerna folder tugas foundation-strategy -> dict berbentuk truth.json.

Semua masukan yang dulu datang dari tests/grading/data/truth.json kini
digali dari berkas environment tugas SENDIRI (folder project/ seed):

- strata (sifat lapisan + stratigrafi bor): Geotechnical Data Report Rev.2
  (PDF §2 tabel sifat per lapisan & Es per pad; §3 tabel stasiun bor, dasar
  Stratum I, tebal Stratum II) + interpolasi linier antar stasiun bor per
  §4 GDR, dibulatkan 0,1 ft;
- beban & geometri unit: structural/AV-CR-2604_base_reactions.csv
  (SERVICE_D_PLUS_L -> Ps; STRENGTH_1.2D_1.6L -> Pu; kasus dinding W) +
  structural/AV-CR-2604_column_grid.dxf (stasiun x, ukuran kolom, dinding);
- okupansi & kelas paparan F/W/C: Basis of Design Rev.3 (DOCX, tabel §2);
- FS daya dukung per okupansi: UFC 3-220-01 Tabel 2-3; batas settlement
  total 1 in & distorsi sudut 1/500 & lebar minimum: UFC 3-220-01 §2-4.7.1;
- sulfat: laboratory_test_summary.xlsx (maksimum 2 contoh Stratum I per
  pad) -> kelas S dari tabel EM 1110-2-2000/ACI (S0 <0,10; S1 0,10-0,20;
  S2 0,20-2,00); f'c & w/cm: paling restriktif dari tabel paparan
  UFGS 03 30 00 §2.5.2 (F/W/C/S), lalu kekuatan terkecil yang tersedia
  di jadwal penawaran;
- muka air, dewatering, lereng galian: civil grading & groundwater record;
- kg pier, harga RAP, mobilisasi, syarat rig: proposal Kettleridge (PDF);
- harga satuan beton/baja/galian/urugan/dewatering: bid schedule (XLSX);
- frost: surat AHJ Loudoun LC-BD-26-0774 (ambang AFI 500 -> 42 in) + AFI
  100-tahun stasiun USC00444909 dari produk NCEI 1981-2010 (kolom terakhir
  berkas lebar-tetap DSI-9712D = kala ulang 100 tahun);
- konstanta RAP (ns=10 fondasi kaku, Ra minimum 0,33, kg 75-360 pci):
  FHWA GEC 13 §4.2.2-4.2.3 (diparser dari PDF referensi).

Kesenjangan jujur (TIDAK ada di berkas mentah, TIDAK diambil dari tests/):
- campus.dev_pads/heldout_pads = belahan penilaian grader; diisi kosong.
- const.criteria_rules_verified = cacah internal grader; diisi 0.
Keduanya tidak dipakai hitungan solver (terverifikasi grep di solvers/).
FS geser minimum 2,0 diparser dari UFC 3-220-01 §2-4.6.3.
"""
from __future__ import annotations

import re
from pathlib import Path

from . import dokumen as D

# Tabel paparan UFGS 03 30 00 §2.5.2 (maks w/cm, min f'c psi) — data
# referensi terbundel dari spec proyek, pola nec_tabel G8.
PAPARAN = {
    "F0": (None, 2500), "F1": (0.55, 3500), "F2": (0.45, 4500),
    "F3": (0.40, 5000),
    "W0": (None, 2500), "W1": (0.50, 4000), "W2": (0.50, 4000),
    "C0": (None, 2500), "C1": (None, 2500), "C2": (0.40, 5000),
    "S0": (None, 2500), "S1": (0.50, 4000), "S2": (0.45, 4500),
    "S3": (0.40, 5000),
}
FS_OKUPANSI_BAKU = {"Warehouse": 2.5, "Apartments, Office": 3.0,
                    "Light Industrial, Public": 3.5}


def kelas_sulfat(so4_pct: float) -> str:
    if so4_pct < 0.10:
        return "S0"
    if so4_pct <= 0.20:
        return "S1"
    if so4_pct <= 2.00:
        return "S2"
    return "S3"


def _proyek(akar: Path) -> Path:
    """Folder project/ seed dari akar tugas (bentuk tasks-dev) atau dari
    folder seed/proyek itu sendiri."""
    kandidat = [akar] + [p for p in akar.rglob("project") if p.is_dir()]
    for k in kandidat:
        if (k / "geotech").is_dir() and (k / "structural").is_dir():
            return k
    raise FileNotFoundError(f"folder project/ tidak ditemukan di bawah {akar}")


def _parse_gdr(teks: str):
    """-> (sifat lapisan {key: dict}, stratigrafi {pad: (stA, dasarA, stB,
    dasarB, tebalII)}, urutan pad)."""
    sifat = {}
    for m in re.finditer(r"^(I{1,3})\s+(\d{3})\s+(\d+\.\d+)\s+(\d+\.\d+)\s+"
                         r"((?:\d+\s+){5}\d+)\s*$", teks, re.M):
        es = [float(v) for v in m.group(5).split()]
        sifat[m.group(1)] = {"gamma_pcf": float(m.group(2)),
                             "phi_deg": float(m.group(3)),
                             "c_ksf": float(m.group(4)), "es_per_pad": es}
    strat = {}
    for m in re.finditer(r"(CR-P\d)\s+B-\d+([AB])\s+([\d.]+)\s+([\d.]+)\s+"
                         r"([\d.]+)", teks):
        pad, ab = m.group(1), m.group(2)
        e = strat.setdefault(pad, {})
        e[ab] = (float(m.group(3)), float(m.group(4)))
        e["tebal2"] = float(m.group(5))
    return sifat, strat


def _strata_pad(sifat, strat, pads, x_ft):
    """Profil 3 lapisan pada stasiun x: interpolasi linier dasar Stratum I
    antar dua bor (GDR §4), bulat 0,1 ft; tebal Stratum II seragam per pad."""
    out = {}
    for i, pad in enumerate(pads):
        e = strat[pad]
        (st_a, d_a), (st_b, d_b) = e["A"], e["B"]
        if x_ft <= st_a:
            dasar1 = d_a
        elif x_ft >= st_b:
            dasar1 = d_b
        else:
            dasar1 = d_a + (d_b - d_a) * (x_ft - st_a) / (st_b - st_a)
        dasar1 = round(dasar1, 1)
        dasar2 = dasar1 + e["tebal2"]
        lap = []
        for key, top, bot in (("I", 0.0, dasar1), ("II", dasar1, dasar2),
                              ("III", dasar2, 400.0)):
            s = sifat[key]
            lap.append({"key": key, "top_ft": top, "bot_ft": bot,
                        "gamma_pcf": s["gamma_pcf"], "phi_deg": s["phi_deg"],
                        "c_ksf": s["c_ksf"], "es_ksf": s["es_per_pad"][i]})
        out[pad] = lap
    return out


def _parse_bod(teks: str):
    pad_info = {}
    for ln in teks.splitlines():
        m = re.match(r"\s*(CR-P\d)\s*\|[^|]*\|\s*([^|]+?)\s*\|\s*(F\d)\s*\|"
                     r"\s*(W\d)\s*\|\s*(C\d)\s*$", ln)
        if m:
            pad_info[m.group(1)] = {"occupancy": m.group(2),
                                    "F": m.group(3), "W": m.group(4),
                                    "C": m.group(5)}
    fy = D.angka(r"fy = ([\d,]+) psi", teks) or 60000.0
    rho = D.angka(r"reinforcement ratio for shrinkage and temperature in a "
                  r"footing is ([\d.]+)", teks) or 0.0018
    df_max = D.angka(r"shall not exceed ([\d.]+) ft", teks) or 15.0
    return pad_info, fy, rho, df_max


def _parse_ufc(teks: str):
    fs = {}
    for nama, nilai in FS_OKUPANSI_BAKU.items():
        m = re.search(re.escape(nama) + r"\s+(\d\.\d)", teks)
        fs[nama] = float(m.group(1)) if m else nilai
    total_in = D.angka(r"or [\d.]+ mm \(([\d.]+) in\.\)", teks) or 1.0
    sudut = D.angka(r"angular distortion in\s+excess of 1/(\d+)", teks) or 500.0
    min_col = D.angka(r"individual column or pier foundations shall be "
                      r"\d+ mm \((\d+) inches\)", teks) or 24.0
    min_wall = D.angka(r"continuous\s+footings shall be \d+ mm \((\d+) "
                       r"inches\) wide or \d+ mm \((\d+) inches\) wider",
                       teks) or 18.0
    wall_plus = 8.0
    m = re.search(r"continuous\s+footings shall be \d+ mm \(\d+ inches\) "
                  r"wide or \d+ mm \((\d+) inches\) wider", teks)
    if m:
        wall_plus = float(m.group(1))
    # FS geser minimum dinding: UFC §2-4.6.3 "shall be not less than 2.0"
    m = re.search(r"factor of safety against sliding.*?not less than "
                  r"(\d+\.\d+|\d+)", teks, re.S)
    sliding = float(m.group(1)) if m else 2.0
    return fs, total_in, 1.0 / sudut, min_col, min_wall, wall_plus, sliding


def _parse_gec13(proyek: Path):
    """Konstanta RAP dari FHWA GEC 13 §4.2 (hal. sekitar 5-43 s.d. 5-45)."""
    ns, ra_min, kg_lo, kg_hi = 10.0, 0.33, 75.0, 360.0
    f = D.cari(proyek, r"FHWA_GEC13.*\.pdf$")
    if f:
        try:
            from pypdf import PdfReader
            r = PdfReader(str(f))
            teks = "\n".join((r.pages[i].extract_text() or "")
                             for i in range(350, min(372, len(r.pages))))
            m = re.search(r"stress ratio \((\d+)\) may\s+be considered", teks)
            if m:
                ns = float(m.group(1))
            m = re.search(r"minimum replacement ratio\s+of ([\d.]+)", teks)
            if m:
                ra_min = float(m.group(1))
            m = re.search(r"range from (\d+) pci to (\d+) pci", teks)
            if m:
                kg_lo, kg_hi = float(m.group(1)), float(m.group(2))
        except Exception:
            pass
    return ns, ra_min, [kg_lo, kg_hi]


def cerna_foundation(akar) -> dict:
    """Rakit dict masukan solver G3 (bentuk truth.json) dari folder tugas."""
    akar = Path(akar)
    proyek = _proyek(akar)

    gdr = D.teks_pdf(D.cari(proyek, r"Geotechnical_Data_Report.*\.pdf$"))
    sifat, strat = _parse_gdr(gdr)
    pads = sorted(strat)

    # --- geometri unit dari DXF grid
    dxf = D.cari(proyek, r"column_grid\.dxf$")
    import ezdxf
    doc = ezdxf.readfile(str(dxf))
    geom = {}   # (pad, tag) -> dict(x, col_in, L_fixed, wall_t)
    for e in doc.modelspace():
        if e.dxftype() != "TEXT":
            continue
        t = e.dxf.text
        m = re.match(r"(CR-P\d)-(F\d) STA ([\d.]+) COL (\d+)x", t)
        if m:
            geom[(m.group(1), m.group(2))] = {"x": float(m.group(3)),
                                              "col_in": float(m.group(4))}
            continue
        m = re.match(r"(CR-P\d)-(W1) STA ([\d.]+) SHEAR WALL L=([\d.]+) FT "
                     r"WALL t=(\d+) IN", t)
        if m:
            geom[(m.group(1), m.group(2))] = {
                "x": float(m.group(3)), "L_fixed": float(m.group(4)),
                "col_in": float(m.group(5))}

    # --- beban dari CSV reaksi dasar
    reaksi = {}
    for row in D.baca_csv(D.cari(proyek, r"base_reactions\.csv$")):
        reaksi.setdefault((row["pad"], row["foundation_tag"]),
                          {})[row["load_case"]] = row
    units = {}
    for pad in pads:
        daftar = []
        for tag in ("F1", "F2", "F3", "F4", "F5", "W1"):
            g = geom[(pad, tag)]
            r = reaksi[(pad, tag)]
            u = {"tag": tag, "x": g["x"], "col_in": g["col_in"],
                 "Ps": float(r["SERVICE_D_PLUS_L"]["P_kips"]),
                 "Pu": float(r["STRENGTH_1.2D_1.6L"]["P_kips"])}
            if tag == "W1":
                u.update(kind="wall", L_fixed=g["L_fixed"],
                         P_dead=float(r["DEAD_ONLY"]["P_kips"]),
                         W_uplift=abs(float(r["UPLIFT_W"]["P_kips"])),
                         H_service=float(
                             r["SERVICE_D_PLUS_L_PLUS_W"]["Hx_kips"]),
                         M_service=float(
                             r["SERVICE_D_PLUS_L_PLUS_W"]["My_kipft"]))
            else:
                u["kind"] = "column"
            daftar.append(u)
        units[pad] = daftar

    strata = {pad: {} for pad in pads}
    for pad in pads:
        for u in units[pad]:
            strata[pad][u["tag"]] = _strata_pad(sifat, strat, pads,
                                                u["x"])[pad]

    # --- dokumen kriteria & pemilik
    bod_teks = D.teks_docx(D.cari(proyek, r"Basis_of_Design.*Rev3.*\.docx$"))
    bod, fy, rho_floor, df_max = _parse_bod(bod_teks)
    ufc = D.teks_pdf(D.cari(proyek, r"UFC_3-220-01_Geotechnical.*\.pdf$"))
    fs_tab, total_in, sudut, min_col, min_wall_baku, wall_plus, sliding_fs = \
        _parse_ufc(ufc)
    wall_t = geom[(pads[0], "W1")]["col_in"]
    min_wall = max(min_wall_baku, wall_t + wall_plus)

    # --- harga: bid schedule + proposal RAP + record sipil
    bid = D.baca_xlsx(D.cari(proyek, r"bid_schedule.*\.xlsx$"))["unit_prices"]
    conc, harga = {}, {}
    for _item, desc, _unit, price in bid[1:]:
        if desc is None:
            continue
        m = re.search(r"f'c = (\d+) psi", str(desc))
        if m:
            conc[m.group(1)] = float(price)
        elif "Reinforcing steel" in str(desc):
            harga["rebar_usd_per_lb"] = float(price)
        elif "Structural excavation" in str(desc):
            harga["excavation_usd_per_cy"] = float(price)
        elif "Structural backfill" in str(desc):
            harga["backfill_usd_per_cy"] = float(price)
        elif "dewatering" in str(desc):
            harga["dewatering_usd_per_day"] = float(price)
    kett = D.teks_pdf(D.cari(proyek, r"Kettleridge.*\.pdf$"))
    kg = {}
    for m in re.finditer(r"(CR-P\d)\s+(\d+)\s+MT-\d+", kett):
        kg[m.group(1)] = float(m.group(2))
    prices = dict(harga)
    prices.update({
        "concrete_usd_per_cy": conc,
        "rap_usd_per_lf": D.angka(r"per vertical foot\s+\$\s+([\d.]+)", kett),
        "platform_usd_per_sy": D.angka(r"geosynthetic\s+\$\s+([\d.]+)", kett),
        "modulus_test_usd": D.angka(r"modulus test, each\s+\$\s+([\d,]+)",
                                    kett),
        "modulus_tests_per_pad": 1,
        "rap_mobilisation_usd_per_rig": D.angka(
            r"Mobilisation, per rig\s+\$\s+([\d,]+)", kett),
        "dewatering_days_per_ft": None, "slope_trigger_ft": None,
        "slope_ratio": None})
    civil = D.teks_pdf(D.cari(proyek, r"grading_and_groundwater.*\.pdf$"))
    prices["dewatering_days_per_ft"] = D.angka(
        r"([\d.]+) days per foot of excavation", civil)
    prices["slope_trigger_ft"] = D.angka(
        r"side slope required below \.+ ([\d.]+) ft", civil)
    prices["slope_ratio"] = D.angka(
        r"Maximum open-cut side slope \.+ ([\d.]+) horizontal", civil)
    gw = {}
    for m in re.finditer(r"(CR-P\d)\s+PZ-\d+\s+([\d.]+)", civil):
        gw[m.group(1)] = float(m.group(2))

    # --- sulfat & beton per pad
    lab = D.baca_xlsx(D.cari(proyek, r"laboratory_test_summary\.xlsx$"))
    so4 = {}
    for row in lab["lab_results"][1:]:
        if row[0] and row[9] is not None:
            so4[row[0]] = max(so4.get(row[0], 0.0), float(row[9]))
    kekuatan_tersedia = sorted(int(k) for k in conc)
    pads_out = {}
    for pad in pads:
        b = bod[pad]
        s_class = kelas_sulfat(so4[pad])
        kelas = sorted([b["C"], b["F"], s_class, b["W"]])
        wcm = min(PAPARAN[k][0] for k in kelas if PAPARAN[k][0] is not None)
        fc_butuh = max(PAPARAN[k][1] for k in kelas)
        fc = next(k for k in kekuatan_tersedia if k >= fc_butuh)
        pads_out[pad] = {
            "pad": pad, "occupancy": b["occupancy"],
            "fs_bearing": fs_tab[b["occupancy"]], "gw_depth_ft": gw[pad],
            "kg_pci": kg[pad], "so4_pct": so4[pad],
            "sulfate_exposure_class": s_class, "exposure_classes": kelas,
            "max_wcm": wcm, "fc_psi": fc}

    # --- frost & AFI
    ahj = D.teks_pdf(D.cari(proyek, r"AHJ_amendment.*\.pdf$"))
    stasiun = re.search(r"(USC\d{8})", ahj).group(1)
    ambang = D.angka(r"not exceeding (\d+) degree", ahj) or 500.0
    afi_file = D.cari(proyek, r"AFI_1981-2010.*\.txt$")
    afi_100 = None
    for ln in afi_file.read_text(errors="replace").splitlines():
        if ln.startswith(stasiun):
            afi_100 = int(re.sub(r"[A-Z]$", "", ln.split()[-1]))
    # Surat AHJ memberi dua cabang kedalaman frost; cabang dipilih oleh
    # perbandingan AFI 100-tahun lawan ambang (bukan regex pertama cocok).
    frost_bawah = D.angka(r"not exceeding \d+ degree F-days \.+ minimum "
                          r"depth of foundation bearing surface (\d+) in",
                          ahj)
    frost_atas = D.angka(r"(?<!not )exceeding \d+ degree F-days \.+ minimum "
                         r"depth of foundation bearing surface (\d+) in",
                         ahj)
    frost_in = frost_atas if (afi_100 or 0) > ambang else frost_bawah
    ns, ra_min, kg_range = _parse_gec13(proyek)
    const = {
        "afi_100yr": afi_100, "afi_period": "1981-2010",
        "afi_station": stasiun, "afi_threshold": ambang,
        "angular_distortion_limit": sudut,
        "criteria_rules_verified": 0,   # kesenjangan: cacah internal grader
        "df_max_ft": df_max, "df_min_ft": frost_in / 12.0,
        "df_step_ft": 0.25, "frost_depth_in": frost_in, "fy_psi": fy,
        "kg_range_pci": kg_range, "min_clear_spacing_ft": D.angka(
            r"Minimum clear spacing between adjacent piers\s+([\d.]+) ft",
            kett),
        "min_width_column_in": min_col, "min_width_wall_in": min_wall,
        "ns_rigid_footing": ns,
        "pads_per_rig": int(D.angka(r"AT MOST (\d+) building pads", kett)),
        "pier_dia_in": D.angka(r"Pier diameter \(as installed by our rig\)"
                               r"\s+(\d+) in", kett),
        "presumptive_bearing_psf": D.angka(
            r"presumptive net allowable bearing pressure of ([\d,]+) psf",
            gdr),
        "qg_allow_psf": D.angka(r"Maximum design top-of-pier stress\s+"
                                r"(\d+)", kett),
        "ra_min": ra_min, "rho_floor_project": rho_floor,
        "sliding_fs_min": sliding_fs,
        "total_settlement_limit_in": total_in,
        "treat_depth_max_ft": D.angka(r"Maximum treatment depth below "
                                      r"footing soffit\s+(\d+) ft", kett),
        "treat_depth_min_ft": D.angka(r"Minimum treatment depth below "
                                      r"footing soffit\s+(\d+) ft", kett)}
    return {"campus": {"pads": pads, "dev_pads": [], "heldout_pads": []},
            "const": const, "pads": pads_out, "prices": prices,
            "strata": strata, "units": units}

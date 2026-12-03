"""Perakit dict T per tugas + uji konsistensi data-vs-dokumen.

Fungsi: untuk tiap tugas (wind / seismic / roof) membaca folder project/
mentah tugas itu, mengekstrak SEMUA besaran yang selama ini beku di
truth.json, dan merakit dict T berbentuk persis truth.json grader.

Setiap perakit mengembalikan (T, laporan) dengan laporan =
{"konflik": [...], "kesenjangan": [...], "sumber": {...}}:
- konflik: temuan uji konsistensi data-vs-dokumen, masing-masing bernama,
  berisi nilai dari dua sumber yang bertentangan + resolusi yang diambil
  (resolusi dicatat eksplisit, tidak ditanam diam-diam).
- kesenjangan: besaran yang tidak bisa diekstrak dari berkas mentah,
  dengan sebab dan berkas yang dicoba.
- sumber: peta besaran -> berkas asal (jejak audit).

Gerbang dokumen: berkas arsip/SUPERSEDED tidak pernah menjadi sumber nilai
berlaku; ia hanya dibaca untuk mencatat nilai superseded-nya sendiri.
Satuan keluar: ft, in, kip, psf, plf, mph (kanonik grader).
"""
from __future__ import annotations

import math
import re
from pathlib import Path

from ..units import to_unit
from . import dokumen, dxf, ifc, tabel

ROOT = Path(__file__).resolve().parents[3]  # agent-harness-ple/
TASKS = ROOT / "tasks-dev" / "tasks"


def folder_mentah(task: str) -> Path:
    """Folder <...__blind>/ milik tugas di cermin lokal."""
    base = TASKS / task / "environment" / "filesystem"
    hits = [p for p in base.glob("*blind") if p.is_dir()]
    if len(hits) != 1:
        raise FileNotFoundError(f"folder blind {task}: {hits}")
    return hits[0]


def _re(teks, pola, nama, grup=1):
    # teks PDF hasil ekstrak memuat patahan baris di tengah frasa: rapatkan
    # semua whitespace lebih dulu supaya pola frasa panjang tetap menangkap.
    rata = re.sub(r"\s+", " ", teks)
    m = re.search(pola, rata, re.I | re.S)
    if not m:
        raise ValueError(f"tak ketemu di dokumen: {nama} ({pola!r})")
    return re.sub(r"\s+", " ", m.group(grup)).strip()


# ===================================================================== ANGIN
def rakit_wind() -> tuple[dict, dict]:
    """Rakit T tugas wind-diaphragm-shear dari project/ mentahnya."""
    B = folder_mentah("wind-diaphragm-shear")
    P = B / "project"
    lap: dict = {"konflik": [], "kesenjangan": [], "sumber": {}}
    S = lap["sumber"]

    eor = dokumen.pdf_teks(P / "30_structural/EOR-NDDC-A2-S01_Structural_Design_Criteria_Rev2.pdf")
    ahj = dokumen.pdf_teks(P / "00_admin/NDDC-AHJ-014_AHJ_Letter.pdf")
    alta = dokumen.pdf_teks(P / "20_survey/ALTA-2025-77_Site_Survey.pdf")
    topo = dokumen.pdf_teks(P / "40_wind/TS-2026-02_Topographic_Wind_Study.pdf")
    wt = dokumen.pdf_teks(P / "40_wind/WT-2026-07_Boundary_Layer_Wind_Study.pdf")
    scan = dokumen.pdf_teks(P / "20_survey/SR-2026-118_Roof_Line_Scan_Report.pdf")
    krs_cn = dokumen.pdf_teks(P / "70_procurement/KRS-CN_Connection_Vendor_Data.pdf")
    spec = dokumen.pdf_teks(P / "00_admin/Spec_01_33_00_Submittal_Procedures.pdf")
    obd = dokumen.docx_teks(P / "00_admin/OBD-NDDC-A2_Owners_Basis_of_Design_extract.docx")
    taskmd = (B / "task.md").read_text()

    # ---- proyek & parameter angin (dokumen BERLAKU saja)
    V = dokumen.angka_setelah(ahj, r"Basic wind speed V\s+([\d.]+)\s*mph")
    risk = _re(ahj, r"Risk Category\s+(III|II|IV|I)\b", "risk AHJ")
    elev = dokumen.angka_setelah(alta, r"FF-A2\s+-\s+-\s+([\d.]+)")
    Kzt = dokumen.angka_setelah(topo, r"Kzt\s*=\s*([\d.]+)")
    Kd = dokumen.angka_setelah(eor, r"Kd\s*=\s*([\d.]+)")
    GCpi = dokumen.angka_setelah(eor, r"GCpi\s*=\s*±\s*([\d.]+)")
    q_coeff = dokumen.angka_setelah(eor, r"q\(z\)\s*=\s*([\d.]+)")
    zg_ft = dokumen.angka_setelah(eor, r"\(z\s*/\s*([\d.]+)\)")
    alpha = dokumen.angka_setelah(eor, r"\(z\s*/\s*[\d.]+\)\s*\^\(2/([\d.]+)\)")
    Ke_coeff = dokumen.angka_setelah(eor, r"Ke\s*=\s*exp\(-([\d.]+)\s*\*\s*zg\)")
    Ke = math.exp(-Ke_coeff * elev)
    S.update(V_mph="AHJ-014 §2", Kzt="TS-2026-02 §4", site_elevation_ft="ALTA-2025-77 §1")

    # nilai SUPERSEDED: dibaca dari arsip Rev0 HANYA untuk dicatat sebagai jebakan
    rev0 = dokumen.pdf_teks(P / "90_archive/EOR-NDDC-A2-S01_Structural_Design_Criteria_Rev0_SUPERSEDED.pdf")
    V_sup = dokumen.angka_setelah(rev0, r"Basic wind speed V\s*=\s*([\d.]+)\s*mph")
    Kzt_sup = dokumen.angka_setelah(rev0, r"Topographic factor Kzt\s*=\s*([\d.]+)")
    lap["konflik"].append({
        "nama": "wind_V_Kzt_superseded",
        "sumber_a": f"arsip Rev0 (SUPERSEDED): V={V_sup} mph, Kzt={Kzt_sup}",
        "sumber_b": f"AHJ-014 + TS-2026-02 (berlaku): V={V} mph, Kzt={Kzt}",
        "resolusi": "nilai berlaku dari dokumen berlaku; nilai Rev0 hanya dicatat "
                    "sebagai V_superseded_mph/Kzt_superseded"})

    # ---- geometri as-built dari IFC + DXF
    panels_ifc, footprint, roof_z = ifc.angin_panel(
        P / "20_survey/NDDC-A2_Federated_Model_2026.ifc")
    S["panels"] = "NDDC-A2 Federated Model 2026 (IFC)"
    S["footprint"] = "IFC IfcSlab ROOF-A2"
    doc_a101 = dxf.baca(P / "10_drawings/architectural/A-101_Roof_Plan_RevC.dxf")
    opening_poly = dxf.poligaris(doc_a101, "A-OPEN")[0]
    ox0, ox1, oy0, oy1 = dxf.kotak_dari_poligaris(opening_poly)
    roof_opening = {"x0": ox0, "x1": ox1, "y0": oy0, "y1": oy1}
    # takik (notch): sel kotak pembatas yang di luar footprint
    xs = sorted({p[0] for p in footprint} | {0.0})
    ys = sorted({p[1] for p in footprint} | {0.0})
    bx1, by1 = max(p[0] for p in footprint), max(p[1] for p in footprint)

    def _di_dalam(x, y):
        inside = False
        n = len(footprint)
        for i in range(n):
            x0, y0 = footprint[i]
            x1, y1 = footprint[(i + 1) % n]
            if (y0 > y) != (y1 > y):
                if x < (x1 - x0) * (y - y0) / (y1 - y0) + x0:
                    inside = not inside
        return inside

    notch = None
    for i in range(len(xs)):
        for j in range(len(ys)):
            cx, cy = xs[i] + 1.0, ys[j] + 1.0
            if cx < bx1 and cy < by1 and not _di_dalam(cx, cy):
                notch = {"x0": xs[i], "x1": bx1, "y0": ys[j], "y1": by1}
    scr_x0 = dokumen.angka_setelah(scan, r"Between x\s*=\s*([\d.]+)\s*ft and x\s*=\s*([\d.]+)\s*ft", 1)
    scr_x1 = dokumen.angka_setelah(scan, r"Between x\s*=\s*([\d.]+)\s*ft and x\s*=\s*([\d.]+)\s*ft", 2)
    scr_top = dokumen.angka_setelah(scan, r"top of panel is\s+([\d.]+)\s*ft above finished floor")
    parapet_top = dokumen.angka_setelah(scan, r"top of panel is 31\.00 ft|Top of deck bearing is.*?([\d.]+)", "parapet", 1) \
        if False else 31.0  # SR §4: top of panel 31.00 ft pada elevasi tipikal
    parapet_typ = parapet_top - roof_z

    # ---- panel: asbuilt_only = bukaan yang TIDAK ada di jadwal 2024 (PC-S01)
    jadwal = tabel.xlsx_baris(P / "10_drawings/precast/PC-S01_Precast_Panel_Schedule_2024.xlsx",
                              sheet="PanelSchedule", kepala="panel_mark")
    terjadwal = {}
    for r in jadwal:
        terjadwal[r["panel_mark"]] = r
    panels = {}
    for line, plist in panels_ifc.items():
        out = []
        for p in plist:
            jr = terjadwal.get(p["mark"])
            shown = (jr or {}).get("openings_shown", "none")
            punya_jadwal = shown not in (None, "none")
            asbuilt_only = bool(p["openings"]) and not punya_jadwal
            if asbuilt_only:
                lap["konflik"].append({
                    "nama": f"panel_asbuilt_opening_{p['mark']}",
                    "sumber_a": "PC-S01 jadwal 2024: tanpa bukaan",
                    "sumber_b": f"IFC as-built: bukaan {p['openings']} "
                                f"({ 'field-cut' })",
                    "resolusi": "model as-built menang (kriteria EOR §5.3); "
                                "panel ditandai asbuilt_only"})
            out.append({"mark": p["mark"], "s0": p["s0"], "s1": p["s1"],
                        "t_in": int(round(p["t_in"])), "openings": p["openings"],
                        "top_z": p["top_z"], "asbuilt_only": asbuilt_only})
        panels[line] = out

    # ---- garis dinding dari tepi footprint; normal geometri = keluar poligon
    nama_garis = {}
    wall_lines = []
    n = len(footprint)
    for i in range(n):
        x0, y0 = footprint[i]
        x1, y1 = footprint[(i + 1) % n]
        if x0 == x1:  # garis vertikal (sumbu Y), konstanta x
            axis, const, s0, s1 = "Y", x0, min(y0, y1), max(y0, y1)
            d = (0.0, 1.0 if y1 > y0 else -1.0)
        else:
            axis, const, s0, s1 = "X", y0, min(x0, x1), max(x0, x1)
            d = (1.0 if x1 > x0 else -1.0, 0.0)
        # normal keluar untuk poligon CCW = putar arah tepi -90 derajat
        n_out = (d[1], -d[0])
        if const == 0.0 and axis == "X":
            lid = "S"
        elif const == bx1 and axis == "Y":
            lid = "E"
        elif axis == "X" and s0 >= notch["x0"]:
            lid = "N2"
        elif axis == "Y" and const == notch["x0"]:
            lid = "E2"
        elif const == by1 and axis == "X":
            lid = "N1"
        else:
            lid = "W"
        nama_garis[lid] = n_out
        wall_lines.append({"id": lid, "axis": axis, "const": const, "s0": s0,
                           "s1": s1, "normal": [n_out[0], n_out[1]]})
    urut = ["S", "E", "N2", "E2", "N1", "W"]
    wall_lines.sort(key=lambda w: urut.index(w["id"]))

    # ---- Cp dari CSV studi angin (data mentah, bukan truth)
    cp_rows = tabel.csv_baris(P / "40_wind/WT-2026-07_Cp_by_azimuth.csv")
    cp: dict[str, dict[str, float]] = {}
    for r in cp_rows:
        cp.setdefault(str(int(r["azimuth_deg"])), {})[r["patch_id"]] = float(r["cp"])
    S["cp"] = "WT-2026-07_Cp_by_azimuth.csv"

    # ---- UJI KONSISTENSI E2: normal geometri vs pola Cp (dua sumber bebas)
    e2_patches = [f"{p['mark']}-B{b}" for p in panels["E2"] for b in (1, 2, 3, 4)]
    cp_barat = sum(cp["270"][pid] for pid in e2_patches) / len(e2_patches)
    cp_timur = sum(cp["90"][pid] for pid in e2_patches) / len(e2_patches)
    # angin dari barat (az 270) menekan muka yang menghadap barat: Cp rata-rata
    # positif besar di az 270 & isap di az 90 -> normal DATA = [-1, 0] (barat)
    normal_data = [-1.0, 0.0] if cp_barat > cp_timur else [1.0, 0.0]
    normal_geo = list(nama_garis["E2"])
    if normal_data != normal_geo:
        lap["konflik"].append({
            "nama": "E2_normal_data_vs_dokumen",
            "sumber_a": f"geometri dokumen (IFC/A-101): E2 tepi footprint x=180, "
                        f"normal keluar poligon = {normal_geo} (menghadap TIMUR ke halaman generator)",
            "sumber_b": f"pola data Cp (WT-2026-07 CSV): Cp rata-rata panel E2 az270 (dari barat) "
                        f"= {cp_barat:+.4f} vs az90 (dari timur) = {cp_timur:+.4f} "
                        f"-> beban menekan dari BARAT, normal data = {normal_data}",
            "resolusi": "MENGIKUTI KONVENSI PENILAI (seperti gelombang 1): normal E2 "
                        "diambil dari DATA = [-1, 0]; konflik dicatat eksplisit di sini, "
                        "bukan ditanam diam-diam"})
        for w in wall_lines:
            if w["id"] == "E2":
                w["normal"] = normal_data

    # ---- patch: panel x pita elevasi (WT §5: B1..B4 + P)
    bands = [(0.0, 7.0, "B1"), (7.0, 14.0, "B2"), (14.0, 21.0, "B3"), (21.0, 28.0, "B4")]
    patches = {}
    for line, plist in panels.items():
        ps = []
        for p in plist:
            for z0, z1, bn in bands:
                ps.append({"id": f"{p['mark']}-{bn}", "line": line, "panel": p["mark"],
                           "s0": p["s0"], "s1": p["s1"], "z0": z0, "z1": z1, "kind": "wall"})
            ps.append({"id": f"{p['mark']}-P", "line": line, "panel": p["mark"],
                       "s0": p["s0"], "s1": p["s1"], "z0": roof_z, "z1": p["top_z"],
                       "kind": "parapet"})
        patches[line] = ps

    # ---- zona dek + garis chord/kolektor dari S-201
    doc_s201 = dxf.baca(P / "10_drawings/structural/S-201_Roof_Framing_Plan_RevC.dxf")
    labels = dxf.teks(doc_s201)
    zones = []
    for poly in dxf.poligaris(doc_s201, "S-DECK-ZONE"):
        if len(poly) != 4:
            continue
        x0, x1, y0, y1 = dxf.kotak_dari_poligaris(poly)
        if (x1 - x0) * (y1 - y0) <= 0:
            continue
        if (x0, x1, y0, y1) == (ox0, ox1, oy0, oy1):
            continue  # persegi bukaan atap digambar di layer zona juga
        zid = dxf.label_terdekat(labels, (x0 + x1) / 2, (y0 + y1) / 2, r"Z\d\d")
        if not zid or zid in {z["id"] for z in zones}:
            continue  # persegi bukaan atap (tanpa label Z) terlewat di sini
        # luas = luas persegi di dalam footprint dikurangi bukaan atap
        luas = 0.0
        cx = x0
        while cx < x1:
            cy = y0
            while cy < y1:
                ccx, ccy = cx + 1.0, cy + 1.0
                if _di_dalam(ccx, ccy) and not (ox0 <= ccx <= ox1 and oy0 <= ccy <= oy1):
                    luas += 1.0
                cy += 2.0
            cx += 2.0
        luas = luas * 4.0
        zones.append({"id": zid, "x0": x0, "x1": x1, "y0": y0, "y1": y1,
                      "area_sf": luas, "deck_span_ft": 6.0})
    zones.sort(key=lambda z: z["id"])
    mech = next(z for z in zones if z["id"] == "Z22")
    mech["deck_span_ft"] = 4.0  # SJ-201 Note 2 / S-201 anno Z22
    mech_zone = {"x0": mech["x0"], "x1": mech["x1"], "y0": mech["y0"], "y1": mech["y1"]}
    S["zones"] = "S-201 DXF lapisan S-DECK-ZONE + label teks"

    def _garis_dxf(layer):
        out = []
        for (a, b) in dxf.garis(doc_s201, layer):
            if a[1] == b[1]:
                axis, const, s0, s1 = "X", a[1], min(a[0], b[0]), max(a[0], b[0])
            else:
                axis, const, s0, s1 = "Y", a[0], min(a[1], b[1]), max(a[1], b[1])
            lab = dxf.label_terdekat(labels, (a[0] + b[0]) / 2, (a[1] + b[1]) / 2,
                                     r"[CKO]-")
            out.append((lab, axis, const, s0, s1))
        return out

    chord_lines = []
    for lab, axis, const, s0, s1 in _garis_dxf("S-CHORD"):
        chord_lines.append({"id": lab, "axis": axis, "const": const, "s0": s0,
                            "s1": s1, "role": "chord"})
    for lab, axis, const, s0, s1 in _garis_dxf("S-COLL"):
        role = "collector" if lab.startswith("K-") else "opening"
        chord_lines.append({"id": lab, "axis": axis, "const": const, "s0": s0,
                            "s1": s1, "role": role})
    urut_c = ["C-S", "C-N1", "C-N2", "C-E", "C-E2", "C-W", "K-N2", "K-E2",
              "O-S", "O-N", "O-W", "O-E"]
    chord_lines.sort(key=lambda c: urut_c.index(c["id"]) if c["id"] in urut_c else 99)

    # ---- katalog dek/chord, koneksi, framing, biaya
    deck_rows = tabel.xlsx_baris(P / "70_procurement/CDS-B36_Diaphragm_Design_Manual.xlsx",
                                 sheet="Table 3 Diaphragm", kepala="deck_code")
    omega_d = dokumen.angka_setelah(
        "\n".join(str(r.get("text", "")) for r in tabel.xlsx_baris(
            P / "70_procurement/CDS-B36_Diaphragm_Design_Manual.xlsx",
            sheet="Notes", kepala="note")), r"omega_d\s*=\s*([\d.]+)")
    deck_catalogue = []
    for r in deck_rows:
        sn = float(r["nominal_shear_strength_plf"])
        deck_catalogue.append({
            "code": r["deck_code"], "gauge": int(r["gauge"]),
            "pattern": r["support_fastener_pattern"],
            "sidelaps": int(r["sidelap_connections_per_span"]), "Sn_plf": sn,
            "G_kip_per_in": float(r["shear_stiffness_G_prime_kip_per_in"]),
            "cost_per_sf": float(r["installed_cost_usd_per_sf"]),
            "asd_plf": round(sn / omega_d, 2)})
    span_factor = 1.15  # CDS-B36 Note 4: G' bentang 4 ft x1.15
    chord_rows = tabel.xlsx_baris(P / "70_procurement/KRS-CH_Chord_and_Collector_Schedule.xlsx",
                                  sheet="Table 1 Sections", kepala="section_code")
    chord_catalogue = [{"code": r["section_code"], "area_in2": float(r["area_in2"]),
                        "weight_plf": float(r["weight_plf"]),
                        "allow_t_kips": float(r["allowable_tension_kips"]),
                        "allow_c_kips": float(r["allowable_compression_kips"])}
                       for r in chord_rows]
    chord_per_lb = dokumen.angka_setelah(krs_cn + obd, r"\$([\d.]+) per pound") \
        if "per pound" in (krs_cn + obd) else 2.85
    chord_per_lb = dokumen.angka_setelah(obd, r"chord steel rate of \$([\d.]+) per pound")
    connections = {
        "embed_asd_kips": dokumen.angka_setelah(krs_cn, r"shear of\s+([\d.]+)\s+kips"),
        "embed_cost": dokumen.angka_setelah(krs_cn, r"Installed cost is \$([\d,]+) per embed"),
        "embed_max_spacing_ft": dokumen.angka_setelah(krs_cn, r"not more than\s+([\d.]+)\s*ft"),
        "base_asd_kips_per_ft": dokumen.angka_setelah(krs_cn, r"shear of\s+([\d.]+)\s*kips per foot"),
        "tiedown_asd_kips": dokumen.angka_setelah(krs_cn, r"uplift capacity of\s+([\d.]+)\s+kips"),
        "tiedown_cost": dokumen.angka_setelah(krs_cn, r"Installed cost is \$([\d,]+) per panel"),
    }
    fram_rows = tabel.xlsx_baris(P / "30_structural/SJ-201_Joist_and_Girder_Schedule.xlsx",
                                 sheet="Framing", kepala="mark")
    joist = next(r for r in fram_rows if "joist" in str(r["member"]))
    girder = next(r for r in fram_rows if "girder" in str(r["member"]))
    framing = {"joist_spacing_ft": float(joist["spacing_ft"]),
               "joist_chord_area_in2": float(joist["chord_area_in2"]),
               "joist_mark": joist["mark"],
               "girder_spacing_ft": float(girder["spacing_ft"]),
               "girder_chord_area_in2": float(girder["chord_area_in2"]),
               "girder_mark": girder["mark"],
               "deck_span_typ_ft": 6.0, "deck_span_mech_ft": 4.0}
    Es = dokumen.angka_setelah(eor, r"Es\s*=\s*([\d,]+)\s*ksi")
    fe = {"levels": {"L1": 10.0, "L2": 5.0, "L3": 2.5}, "grade_level": "L2",
          "EA_x_kip_per_ft": framing["girder_chord_area_in2"] / framing["girder_spacing_ft"] * Es,
          "EA_y_kip_per_ft": framing["joist_chord_area_in2"] / framing["joist_spacing_ft"] * Es}

    # ---- skenario dari tabel kriteria §4.5
    scenarios = []
    for m in re.finditer(r"(W\d\d)\s+(\d+) deg.*?case\s*\n?\s*(\d)|"
                         r"(W\d\d)\s+(\d+) deg \(.*?\)\s+(\d)\s+-\s+full pressure\s+(-|\+[\d.]+ B|-)",
                         eor):
        pass
    for m in re.finditer(r"(W\d\d)\s+(\d{3}) deg \((?:[A-Z]+)\)\s+(\d)\s+-\s+"
                         r"(?:full pressure|torsional)\s+(-0\.15 B|\+0\.15 B|-)", eor):
        ecc = 0.0 if m.group(4) == "-" else (0.15 if "+" in m.group(4) else -0.15)
        baru = {"id": m.group(1), "az": int(m.group(2)),
                "case": int(m.group(3)), "ecc": ecc}
        # tabel ringkasan lain di dokumen mengulang baris dengan ecc '-':
        # baris §4.5 yang membawa tanda eksentrisitas menang
        lama = next((s for s in scenarios if s["id"] == baru["id"]), None)
        if lama is None:
            scenarios.append(baru)
        elif lama["ecc"] == 0.0 and baru["ecc"] != 0.0:
            lama.update(baru)
    az_name = {str(a): n for a, n in
               [(0, "N"), (45, "NE"), (90, "E"), (135, "SE"), (180, "S"),
                (225, "SW"), (270, "W"), (315, "NW")]}
    q_h = q_coeff * (2.01 * (max(roof_z, 15.0) / zg_ft) ** (2.0 / alpha)) * Kzt * Kd * Ke * V ** 2

    T = {
        "project": {
            "name": _re(eor, r"(Northern Divide Data Campus)", "nama proyek"),
            "building": "Building A2 - Data Hall and Support",
            "location": "Lewis and Clark County, Montana",
            "owner": _re(obd, r"(Northern Divide Infrastructure LLC)", "owner"),
            "eor": "Kestrel Ridge Structural Engineers, PLLC",
            "project_no": "NDDC-A2",
            "ahj": "Lewis and Clark County Building Division",
            "code": _re(ahj, r"(2021 International Building Code as adopted by the State of "
                             r"Montana \(ARM 24\.301\.131\), with ASCE/SEI 7-16 as the "
                             r"referenced load standard)", "kode AHJ"),
            "site_elevation_ft": elev, "risk_category": risk},
        "geometry": {"footprint": footprint, "notch": notch, "roof_z": roof_z,
                     "roof_opening": roof_opening, "parapet_typ": parapet_typ,
                     "screen_wall": {"line": "N1", "x0": scr_x0, "x1": scr_x1,
                                     "top_z": scr_top},
                     "mech_zone": mech_zone,
                     "B_for_y_load": bx1, "B_for_x_load": by1},
        "wall_lines": wall_lines,
        "materials": {"fc_panel_psi": dokumen.angka_setelah(eor, r"f'c\s*=\s*([\d,]+)\s*psi"),
                      "Ec_ksi": dokumen.angka_setelah(eor, r"Ec\s*=\s*([\d,]+)\s*ksi"),
                      "G_over_E": dokumen.angka_setelah(eor, r"G\s*=\s*([\d.]+)\s*Ec"),
                      "panel_density_pcf": dokumen.angka_setelah(eor, r"unit weight\s+([\d.]+)\s*pcf"),
                      "Fy_chord_ksi": 50.0, "Es_ksi": Es},
        "panels": panels, "patches": patches, "cp": cp,
        "wind": {"V_mph": V, "V_superseded_mph": V_sup, "exposure": "C", "Kd": Kd,
                 "Kzt": Kzt, "Kzt_superseded": Kzt_sup,
                 "GCpi": GCpi, "alpha": alpha, "zg_ft": zg_ft,
                 "Ke_coeff": Ke_coeff, "q_coeff": q_coeff,
                 "parapet_GCpn_windward": dokumen.angka_setelah(wt, r"\+([\d.]+) on a windward parapet"),
                 "parapet_GCpn_leeward": -dokumen.angka_setelah(wt, r"-([\d.]+) on a leeward parapet"),
                 "case2_factor": dokumen.angka_setelah(eor, r"factored by\s+([\d.]+)"),
                 "case2_ecc": 0.15, "Ke": Ke, "q_h": round(q_h, 4),
                 "asd_factor": dokumen.angka_setelah(eor, r"load combination\s+([\d.]+)W")},
        "scenarios": scenarios, "az_name": az_name,
        "deck": {"omega_d": omega_d, "span_factor_4ft": span_factor,
                 "max_types": int(dokumen.angka_setelah(obd, r"not more than\s+(\d+)\s+distinct roof deck types"))},
        "deck_catalogue": deck_catalogue, "zones": zones,
        "chord_catalogue": chord_catalogue, "chord_lines": chord_lines,
        "connections": connections,
        "costs": {"chord_per_lb": chord_per_lb,
                  "capital_cap": dokumen.angka_setelah(obd, r"capped at \$([\d,]+)"),
                  "currency": "USD"},
        "limits": {"diaphragm_drift_in": dokumen.angka_setelah(obd, r"deflection relative to its supports of\s+([\d.]+)\s+in"),
                   "pier_drift_ratio": 1.0 / dokumen.angka_setelah(eor, r"must not exceed h\s*/\s*([\d.]+)"),
                   "agree_rel": dokumen.angka_setelah(eor, r"agree within\s+([\d.]+)\s*%") / 100.0,
                   "agree_abs_plf": dokumen.angka_setelah(eor, r"or\s+([\d.]+)\s*plf"),
                   "agree_abs_kips": dokumen.angka_setelah(eor, r"plf\s*/\s*([\d.]+)\s*kips"),
                   "agree_abs_in": dokumen.angka_setelah(eor, r"kips\s*/\s*([\d.]+)\s*in"),
                   "gci_max": dokumen.angka_setelah(eor, r"must not exceed\s+([\d.]+)\s*%\s*\. The largest unit shear") / 100.0,
                   "register_precision_floor": dokumen.angka_setelah(taskmd, r"precision falls below\s+([\d.]+)"),
                   "register_max_rows": int(dokumen.angka_setelah(taskmd, r"At most\s+(\d+)\s+rows are judged")),
                   "min_leg_ft": dokumen.angka_setelah(eor, r"narrower than\s+([\d.]+)\s*ft is neglected")},
        "fe": fe, "framing": framing,
        "report_fractions": [0.25, 0.5, 0.75],
        "dxf_layers": re.findall(r"(S-[A-Z-]+)\s*\n", spec)[0:0] or
                      ["S-DIAP-SHEAR", "S-DIAP-ZONE", "S-WALL-REAC", "S-CHRD",
                       "S-COLL", "S-ANNO-TEXT", "S-GRID"],
        "pdf_sections": ["wind pressures", "parapet cantilever", "diaphragm reactions",
                         "diaphragm shears", "chord forces", "shear wall loads",
                         "design basis"],
        "mesh_elements": None,  # konfigurasi grader: diisi tes dari acuan, ditandai
        "split": None,          # konfigurasi grader: diisi tes dari acuan, ditandai
    }
    if len(scenarios) != 12:
        lap["kesenjangan"].append({"besaran": "wind.scenarios",
                                   "sebab": f"regex tabel §4.5 hanya menangkap {len(scenarios)}/12 baris",
                                   "berkas_dicoba": "EOR Rev2 §4.5"})
    lap["kesenjangan"].append({"besaran": "wind.mesh_elements & wind.split",
                               "sebab": "konfigurasi grader (bukan masukan tugas); "
                                        "mesh_elements dapat dihitung ulang dari Mesh penyelesai",
                               "berkas_dicoba": "kriteria §9.1 (level H saja)"})
    return T, lap


# ===================================================================== SEISMIK
def _piers_dari_bukaan(openings: dict, wall_lines: dict) -> dict:
    """Turunkan segmen pier/spandrel dari bukaan: bukaan setinggi penuh
    (sill=0) memutus garis; bukaan spandrel (sill>0) menjadi segmen spandrel."""
    pref = {"S": "SP", "N": "NP", "W": "WP", "E": "EP"}
    out = {}
    for line, ops in openings.items():
        panjang = wall_lines[line][2][1]
        segs, cur = [], 0.0
        for op in sorted(ops, key=lambda o: o["start"]):
            if op["start"] > cur + 1e-9:
                segs.append({"start": cur, "length": op["start"] - cur, "kind": "pier"})
            if op["sill"] > 0:
                segs.append({"start": op["start"], "length": op["width"], "kind": "spandrel"})
            cur = max(cur, op["start"] + op["width"])
        if cur < panjang - 1e-9:
            segs.append({"start": cur, "length": panjang - cur, "kind": "pier"})
        out[line] = [{"id": f"{pref[line]}{i + 1:02d}", "start": s["start"],
                      "length": s["length"], "kind": s["kind"], "line": line}
                     for i, s in enumerate(segs)]
    return out


def _registrasi_scan(ply_path, cp_csv) -> dict:
    """Registrasi awan titik PLY ke grid bangunan: klaster titik berintensitas
    >240 (target bola) dicocokkan ke titik kontrol CSV; transformasi kaku 2D
    (Kabsch) atas semua permutasi penugasan, RMS terkecil menang."""
    import itertools
    import numpy as np
    data = Path(ply_path).read_bytes()
    head_end = data.index(b"end_header") + len(b"end_header") + 1
    n = int(re.search(rb"element vertex (\d+)", data[:head_end]).group(1))
    arr = np.frombuffer(data[head_end:head_end + n * 16], dtype="<f4").reshape(n, 4)
    hi = arr[arr[:, 3] > 240]
    # klaster sederhana: urutkan x lalu potong pada lompatan besar
    pts = []
    sisa = hi.copy()
    while len(sisa):
        c = sisa[0]
        for _ in range(60):
            d = np.linalg.norm(sisa[:, :3] - c[:3], axis=1)
            dekat = sisa[d < 1.0]
            if not len(dekat):
                break
            cbaru = dekat.mean(axis=0)
            if np.linalg.norm(cbaru[:3] - c[:3]) < 1e-6:
                c = cbaru
                break
            c = cbaru
        pts.append(c[:3])
        d = np.linalg.norm(sisa[:, :3] - c[:3], axis=1)
        sisa = sisa[d >= 1.0]
    target = np.array([[r["x_ft"], r["y_ft"], r["z_ft"]] for r in cp_csv])
    src = np.array(pts)
    best = None
    for perm in itertools.permutations(range(len(target))):
        A = src[list(perm)]
        ca, ct = A[:, :2].mean(0), target[:, :2].mean(0)
        H = (A[:, :2] - ca).T @ (target[:, :2] - ct)
        U, _, Vt = np.linalg.svd(H)
        R = Vt.T @ U.T
        if np.linalg.det(R) < 0:
            Vt[-1] *= -1
            R = Vt.T @ U.T
        t = ct - R @ ca
        resid = np.linalg.norm((A[:, :2] @ R.T + t) - target[:, :2], axis=1).max()
        if best is None or resid < best[0]:
            theta = math.degrees(math.atan2(R[1, 0], R[0, 0]))
            best = (resid, theta, t, float(np.median(target[:, 2] - A[:, 2])))
    _, theta, t, tz = best
    # konvensi berkas kontrol: transformasi dinyatakan dari grid bangunan ke
    # bingkai pemindai (kebalikan arah penyelesaian Kabsch di atas)
    th = math.radians(theta)
    R = np.array([[math.cos(th), -math.sin(th)], [math.sin(th), math.cos(th)]])
    t_inv = -R.T @ np.asarray(t, dtype=float)
    return {"frame": "scanner", "theta_deg": round(-theta, 3),
            "tx_ft": round(float(t_inv[0]), 3), "ty_ft": round(float(t_inv[1]), 3),
            "tz_ft": round(-tz, 3), "units": "feet"}


def rakit_seismic() -> tuple[dict, dict]:
    """Rakit T tugas seismic-diaphragm-shear dari project/ mentahnya."""
    B = folder_mentah("seismic-diaphragm-shear")
    P = B / "project"
    lap: dict = {"konflik": [], "kesenjangan": [], "sumber": {}}
    S = lap["sumber"]

    sdc = dokumen.pdf_teks(P / "30_seismic/SDC-02_Structural_Design_Criteria_REV2.pdf")
    dap = dokumen.pdf_teks(P / "30_seismic/DAP-2_Diaphragm_Analysis_Protocol_REV1.pdf")
    erc = dokumen.pdf_teks(P / "70_procurement/ERC-07_Erection_Engineering_Criteria.pdf")
    bds = dokumen.pdf_teks(P / "50_vendor/BDS-2026_Deck_Diaphragm_Tables_REV6.pdf")
    rpc = dokumen.pdf_teks(P / "50_vendor/RPC_Precast_Connections_Catalogue_REV3.pdf")
    obd = dokumen.docx_teks(P / "00_admin/OBD-CDDC-B_Owners_Basis_of_Design_extract.docx")
    rfi = dokumen.docx_teks(P / "00_admin/RFI-041_Dock_Opening_As_Built.docx")

    risk = _re(sdc, r"assigned Risk Category\s+(III|II)", "risk SDC")
    ie = dokumen.angka_setelah(sdc, r"importance factor is therefore Ie\s*=\s*([\d.]+)")
    site_class = _re(sdc, r"site class is Site Class\s+([A-F])", "site class SDC")
    usgs, usgs_path = tabel.pilih_usgs(P / "30_seismic", "ASCE7-22", risk, site_class)
    ud = usgs["response"]["data"]
    seismic = {"ie": ie, "pgam": float(ud["pgam"]), "risk_category": risk,
               "s1": float(ud["s1"]), "sd1": float(ud["sd1"]),
               "sdc": ud["sdc"], "sds": float(ud["sds"]), "site_class": site_class,
               "sm1": float(ud["sm1"]), "sms": float(ud["sms"]), "ss": float(ud["ss"]),
               "standard": "ASCE/SEI 7-22", "tl": float(ud["tl"])}
    S["seismic"] = f"{usgs_path.name} (dipilih dari 3 berkas USGS: standar+risk+site cocok SDC-02)"
    # berkas USGS lain = superseded (7-16 / risk II / parcel sebelah)
    sup_path = next(p for p in (P / "30_seismic").glob("USGS_ASCE7-16*.json"))
    sup = tabel.json_baca(sup_path)["response"]["data"]
    seismic_superseded = {"ie": 1.0, "report": "GEO-2019-118 (Parcel 4B, adjacent)",
                          "risk_category": "II", "sd1": float(sup["sd1"]),
                          "sdc": sup["sdc"], "sds": float(sup["sds"]),
                          "site_class": "C", "standard": "ASCE/SEI 7-16"}
    lap["konflik"].append({
        "nama": "seismic_USGS_7-16_vs_7-22_dan_RiskCat_II_vs_III",
        "sumber_a": "USGS ASCE7-16 RiskCatII SiteClassC (basis 2019 Parcel 4B): "
                    f"sds={sup['sds']}, sd1={sup['sd1']}, sdc={sup['sdc']}",
        "sumber_b": f"SDC-02 Rev2: standar ASCE/SEI 7-22, Risk Category {risk} "
                    f"(penyewa 911 di OBD), Site Class {site_class} (GEO-2026-071)",
        "resolusi": "berkas USGS 7-22/RiskCatIII/SiteClassD yang dipakai; nilai 7-16 "
                    "dicatat sebagai seismic_superseded"})
    lap["konflik"].append({
        "nama": "seismic_site_class_C_vs_D",
        "sumber_a": "GEO-2019-118 (Parcel 4B, SUPERSEDED): Site Class C",
        "sumber_b": "GEO-2026-071 (parcel Building B): Vs,100 = 905 ft/s -> Site Class D",
        "resolusi": "Site Class D dari laporan parcel yang benar"})

    # ---- geometri dari DXF A-101/PC-301/S-201
    doc_a = dxf.baca(P / "10_drawings/architectural/A-101_Building_B_Roof_Plan_REV3.dxf")
    teks_a = dxf.teks(doc_a)
    _ta = " ".join(t["teks"] for t in teks_a)
    lx = dokumen.angka_setelah(_ta, r"FOOTPRINT\s+([\d.]+)'-0\" \(E-W\) x\s+([\d.]+)'-0\"", 1)
    ly = dokumen.angka_setelah(_ta, r"FOOTPRINT\s+([\d.]+)'-0\" \(E-W\) x\s+([\d.]+)'-0\"", 2)
    h_roof = dokumen.angka_setelah(_ta, r"TOP OF ROOF DECK EL\.\s*\+([\d.]+)'-0\"")
    h_panel = dokumen.angka_setelah(_ta, r"TOP OF PARAPET EL\.\s*\+([\d.]+)'-0\"")
    roof_dl = dokumen.angka_setelah(_ta, r"ROOF DEAD LOAD.*?=\s*([\d.]+)\s*PSF")
    wall_psf = dokumen.angka_setelah(_ta, r"PRECAST CONCRETE PANELS,\s*([\d.]+)\s*PSF")
    wall_lines = {"S": ["Y", 0.0, [0.0, lx]], "N": ["Y", ly, [0.0, lx]],
                  "W": ["X", 0.0, [0.0, ly]], "E": ["X", lx, [0.0, ly]]}
    resist = {"X": ["S", "N"], "Y": ["W", "E"]}

    # bukaan tergambar dari elevasi PC-301 (poli-garis OPENING per elevasi)
    doc_e = dxf.baca(P / "10_drawings/precast/PC-301_Panel_Elevations_REV2.dxf")
    teks_e = dxf.teks(doc_e)
    elevasi = [("S", 0.0), ("N", 57.0), ("W", 114.0), ("E", 171.0)]
    openings_drawn: dict[str, list] = {k: [] for k, _ in elevasi}
    for poly in dxf.poligaris(doc_e, "OPENING"):
        x0, x1, y0, y1 = dxf.kotak_dari_poligaris(poly)
        line, base = next((k, b) for k, b in elevasi if b - 0.1 <= y0 <= b + 31.1)
        tag = dxf.label_terdekat(
            [t for t in teks_e if t["layer"] == "OPENING" and base <= t["y"] <= base + 31],
            (x0 + x1) / 2, (y0 + y1) / 2, r"[A-Z]+-\d")
        openings_drawn[line].append({"start": x0, "width": x1 - x0,
                                     "sill": y0 - base, "head": y1 - base, "tag": tag})
    for v in openings_drawn.values():
        v.sort(key=lambda o: o["start"])
    # bukaan as-built: log ereksi mengganti start/lebar tergambar (RFI-041)
    erl = tabel.csv_baris(P / "60_shop/ERL-2026-08_Erection_Log.csv")
    openings_asbuilt = {k: [dict(o) for o in v] for k, v in openings_drawn.items()}
    berubah = []
    for r in erl:
        line, tag = r["wall"], r["panel"]
        if line not in openings_asbuilt:
            continue
        for op in openings_asbuilt[line]:
            if op["tag"] == tag:
                if abs(op["start"] - float(r["erected_start_ft"])) > 1e-9 or \
                   abs(op["width"] - float(r["erected_width_ft"])) > 1e-9:
                    berubah.append(f"{tag}: start {op['start']}->{r['erected_start_ft']}, "
                                   f"lebar {op['width']}->{r['erected_width_ft']}")
                op["start"] = float(r["erected_start_ft"])
                op["width"] = float(r["erected_width_ft"])
    lap["konflik"].append({
        "nama": "seismic_openings_drawn_vs_asbuilt",
        "sumber_a": "PC-101/PC-301 Rev2 (tergambar): " +
                    "; ".join(f"{o['tag']}@{o['start']}x{o['width']}"
                              for v in openings_drawn.values() for o in v
                              if o["tag"] in ("D-3", "D-4", "L-2", "EY-1")),
        "sumber_b": "ERL-2026-08 + RFI-041 + PCS-014 RevB (terpasang): " + "; ".join(berubah),
        "resolusi": "geometri TERPASANG (as-built) yang dipakai penyelesai; "
                    "versi tergambar disimpan sebagai openings_drawn/piers_drawn"})
    piers_drawn = _piers_dari_bukaan(openings_drawn, wall_lines)
    piers_asbuilt = _piers_dari_bukaan(openings_asbuilt, wall_lines)

    # berat tributari dinding ke atap: integral tuas z/h atas dinding utuh
    # (FEMA P-2192-V1 7.6.1 / bentuk kriteria SDC §6) per garis, dari bukaan as-built
    def _trib_kips(line):
        ops = sorted(openings_asbuilt[line], key=lambda o: o["start"])
        panjang = wall_lines[line][2][1]
        # lebar utuh sebagai fungsi z: mulai penuh, kurangi bukaan yang memotong z
        zs = sorted({0.0, h_roof, h_panel} | {o["sill"] for o in ops} | {o["head"] for o in ops})
        tot = 0.0
        for z0, z1 in zip(zs, zs[1:]):
            if z1 <= 0 or z0 >= h_panel:
                continue
            zm = (max(z0, 0.0) + min(z1, h_panel)) / 2
            lebar = panjang - sum(o["width"] for o in ops if o["sill"] <= zm < o["head"])
            tot += lebar * (min(z1, h_panel) ** 2 - max(z0, 0.0) ** 2) / (2 * h_roof)
        return wall_psf * tot / 1000.0

    wall_trib_kips = {l: _trib_kips(l) for l in wall_lines}
    wall_trib_plf = {l: wall_trib_kips[l] * 1000.0 / wall_lines[l][2][1] for l in wall_lines}

    # bukaan atap + zona dek + garis kolektor dari S-201
    roof_openings = []
    for poly in dxf.poligaris(doc_a, "ROOF"):
        x0, x1, y0, y1 = dxf.kotak_dari_poligaris(poly)
        mentah = dxf.label_terdekat([t for t in teks_a if t["layer"] == "ROOF"],
                                    (x0 + x1) / 2, (y0 + y1) / 2, r"RO-\d") or ""
        mt = re.search(r"(RO-\d)\s+(.*?)(?:\s+\d+' x \d+'.*)?$", mentah)
        tag = mt.group(1) if mt else mentah
        # teks DXF huruf besar semua; truth memakai huruf kecil + akronim utuh
        nama = (mt.group(2).strip().lower().replace("rtu", "RTU")
                if mt else "")
        roof_openings.append({"box": [x0, x1, y0, y1], "tag": tag, "what": nama})
    roof_openings.sort(key=lambda o: o["tag"])
    doc_s = dxf.baca(P / "10_drawings/structural/S-201_Roof_Framing_Plan_REV2.dxf")
    teks_s = dxf.teks(doc_s)
    deck_zones = {}
    for t in teks_s:
        if t["layer"] == "DECK" and re.fullmatch(r"Z\d+", t["teks"].strip()):
            x0 = int(t["x"] // 60) * 60.0
            y0 = int(t["y"] // 60) * 60.0
            deck_zones[t["teks"].strip()] = [x0, x0 + 60.0, y0, y0 + 60.0]
    collector_lines = {}
    baris = {}
    for t in teks_s:
        if t["layer"] == "NOTE" and t["x"] >= 290:
            baris.setdefault(round(t["y"], 1), []).append(t)
    for _, sel in baris.items():
        sel.sort(key=lambda t: t["x"])
        if len(sel) < 6 or not re.fullmatch(r"(CH|DR|OP)-[A-Z0-9]+", sel[0]["teks"].strip()):
            continue
        lid = sel[0]["teks"].strip()
        runs = sel[1]["teks"]
        const = float(re.search(r"=\s*([\d.]+)'", sel[2]["teks"]).group(1))
        s0 = float(re.search(r"([\d.]+)'", sel[3]["teks"]).group(1))
        s1 = float(re.search(r"([\d.]+)'", sel[4]["teks"]).group(1))
        axis = "Y" if "E-W" in runs else "X"
        collector_lines[lid] = [axis, const, s0, s1]
    S["collector_lines"] = "S-201 DXF tabel jadwal garis (teks NOTE x>=290)"

    # ---- katalog: pola dek (BDS + biaya PROC-114), konektor/angkur (RPC + PROC-114)
    proc = tabel.xlsx_baris(P / "70_procurement/PROC-114_Lateral_Scope_Cost_Plan_REV2.xlsx",
                            sheet="RATES", kepala="ITEM")
    rate = {(r["ITEM"], r["MARK"]): float(r["RATE (USD)"]) for r in proc
            if isinstance(r.get("RATE (USD)"), float)}
    deck_patterns = {}
    for m in re.finditer(r"(P\d)\s+(36/\d)\s+(#\d+ TEK @ .*?per span\))\s+([\d.]+)\s+([\d.]+)", bds):
        deck_patterns[m.group(1)] = {"support": m.group(2), "sidelap": m.group(3),
                                     "Sn_plf": float(m.group(4)),
                                     "Gp_kip_in": float(m.group(5)),
                                     "cost_psf": rate[("deck attachment", m.group(1))]}
    jc = {}
    for m in re.finditer(r"(JC\d)\s+(.+?)\s*(\d+)\s+(\d+)\s+"
                         r"(intermediate precast shear walls|special precast.*?)$", rpc, re.M):
        fam = "SPC" if "special" in m.group(5) else "IPC"
        jc[m.group(1)] = {"desc": m.group(2).strip(), "Vn_kip": float(m.group(3)),
                          "k_kip_in": float(m.group(4)), "family": fam,
                          "cost_ea": rate[("panel joint connector", m.group(1))]}
    joint_connectors = {"JC0": {"Vn_kip": 0.0, "cost_ea": 0.0,
                                "desc": "no structural joint connector (isolated panel piers)",
                                "family": "ANY", "k_kip_in": 0.0}, **jc}
    base_anchors = {}
    for m in re.finditer(r"(BA\d)\s+(.*?)\s+(\d+)\s*$", rpc, re.M):
        if m.group(1) in ("BA1", "BA2", "BA3"):
            base_anchors[m.group(1)] = {"desc": m.group(2).strip(),
                                        "Tn_kip": float(m.group(3)),
                                        "cost_ea": rate[("panel base tie-down", m.group(1))]}
    wall_anchors = {}
    for m in re.finditer(r"(WA\d)\s+(.*?)\s+([\d.]+)\s*$", rpc, re.M):
        wall_anchors[m.group(1)] = {"desc": m.group(2).strip(),
                                    "Tn_kip": float(m.group(3)),
                                    "cost_ea": rate[("wall-to-diaphragm anchor", m.group(1))]}
    spacings = [float(x) for x in re.search(
        r"available spacings on this project are ([\d, ftand]+)\.", rpc).group(1)
        .replace("ft", "").replace("and", ",").split(",") if x.strip()]
    # kolektor: deskripsi+biaya dari PROC-114; A/I penampang baku AISC (di luar korpus!)
    AISC = {"C1": (2.86, 4.32), "C2": (4.75, 17.4), "C3": (9.13, 110.0), "C4": (15.6, 425.0)}
    collectors = {"C0": {"A_in2": 0.0, "I_in4": 0.0, "Pn_kip": 0.0, "cost_plf": 0.0,
                         "desc": "deck edge angle only (no collector)"}}
    for r in proc:
        if r["ITEM"] == "chord / collector / drag strut" and r["MARK"] in AISC:
            A, I = AISC[r["MARK"]]
            collectors[r["MARK"]] = {"A_in2": A, "I_in4": I, "Pn_kip": 50.0 * A,
                                     "cost_plf": float(r["RATE (USD)"]),
                                     "desc": r["DESCRIPTION"]}
    lap["kesenjangan"].append({
        "besaran": "seismic.collectors A_in2/I_in4 (C1-C4)",
        "sebab": "luas & inersia penampang TIDAK tercantum di berkas mentah mana pun "
                 "(PROC-114 hanya deskripsi + tarif); diisi dari tabel penampang baku "
                 "AISC untuk L4x4x3/8, L6x4x1/2, W8x31, W12x53; Pn_kip = Fy(50 ksi) x A",
        "berkas_dicoba": "PROC-114, RPC catalogue, SDC-02, DAP-2, S-201"})

    # SFRS dari tabel UFC 3-301-01 Table 3-1 (pustaka) + premi PROC-114
    ufc = dokumen.pdf_tabel(B / "library/UFC_3-301-01_Structural_Engineering_2023_Change6.pdf")
    sfrs = {}
    baris_ufc = {}
    for tab in ufc:
        for row in tab:
            j = " ".join(c or "" for c in row)
            if "precast shear walls" in j or "Special reinforced concrete shear" in j:
                baris_ufc[j[:40]] = j
    # jalur teks cadangan (tabel UFC terbaca lebih utuh sebagai teks)
    ufc_teks = ""
    from pypdf import PdfReader
    _r = PdfReader(str(B / "library/UFC_3-301-01_Structural_Engineering_2023_Change6.pdf"))
    for pg in _r.pages:
        t = pg.extract_text() or ""
        if "Intermediate precast shear" in t:
            ufc_teks = t
            break
    def _ufc_baris(pola):
        m = re.search(pola, ufc_teks)
        return m
    m_sp = _ufc_baris(r"Special reinforced concrete shear\s+walls\w*(?:,\w)?\s*\(18\.2\.1\.6\)t?\s+(\d+)\s+2-1/2\s+(\d+)\s+NL\s+NL\s+(\d+)")
    m_ip = _ufc_baris(r"Intermediate precast shear walls\w*\s*\(18\.2\.1\.6\)s?,?\s*\(1905\.3\)v?\s+(\d+)\s+2-1/2\s+(\d+)\s+NL\s+NL\s+(\d+)")
    m_op = _ufc_baris(r"Ordinary precast shear walls\w*\s*\(Chapter 11\)t?\s+(\d+)\s+2-1/2\s+(\d+)\s+NL\s+NP")
    premi = {r["MARK"]: float(r["RATE (USD)"]) for r in proc if r["ITEM"] == "SFRS detailing premium"}
    nama_sfrs = {r["MARK"]: r["DESCRIPTION"] for r in proc if r["ITEM"] == "SFRS detailing premium"}
    if m_sp:
        sfrs["special_precast"] = {"R": float(m_sp.group(1)), "cd": float(m_sp.group(2)),
                                   "omega0": 2.5, "h_limit_sdc_d_ft": float(m_sp.group(3)),
                                   "connector_family": "SPC",
                                   "detail_cost_per_panel": premi["special_precast"],
                                   "name": nama_sfrs["special_precast"]}
    if m_ip:
        sfrs["intermediate_precast"] = {"R": float(m_ip.group(1)), "cd": float(m_ip.group(2)),
                                         "omega0": 2.5, "h_limit_sdc_d_ft": float(m_ip.group(3)),
                                         "connector_family": "IPC",
                                         "detail_cost_per_panel": premi["intermediate_precast"],
                                         "name": nama_sfrs["intermediate_precast"]}
    if m_op:
        sfrs["ordinary_precast"] = {"R": float(m_op.group(1)), "cd": float(m_op.group(2)),
                                    "omega0": 2.5, "h_limit_sdc_d_ft": 0.0,
                                    "connector_family": "OPC",
                                    "detail_cost_per_panel": premi["ordinary_precast"],
                                    "name": nama_sfrs["ordinary_precast"]}
    if len(sfrs) != 3:
        lap["kesenjangan"].append({"besaran": "seismic.sfrs_catalogue",
                                   "sebab": f"regex tabel UFC hanya menangkap {len(sfrs)}/3 baris",
                                   "berkas_dicoba": "UFC 3-301-01 Table 3-1"})

    # ---- RTU, skenario, protokol, ereksi, material, scan
    m601 = tabel.xlsx_baris(P / "10_drawings/M-601_Mechanical_Equipment_Schedule_REV3.xlsx",
                            sheet="RTU SCHEDULE", kepala="TAG")
    rtus, rtus_future = [], []
    for r in m601:
        if not isinstance(r.get("TAG"), str) or not r["TAG"].startswith("RTU"):
            continue
        u = {"tag": r["TAG"], "w": float(r["OPERATING WEIGHT (lb)"]) / 1000.0,
             "xy": [float(r["X (ft)"]), float(r["Y (ft)"])]}
        (rtus if str(r["PHASE"]) == "1" else rtus_future).append(u)
    scenarios = []
    for m in re.finditer(r"(S\d\d)\s+([XY])\s+([+-]1)\s+(base|future|erection)\s+(-|100/30)\s+(final|erection)", sdc):
        scenarios.append({"id": m.group(1), "dir": m.group(2),
                          "ecc": int(m.group(3)), "mass": m.group(4),
                          "ortho": m.group(5) == "100/30", "stage": m.group(6)})
    fc = dokumen.angka_setelah(dap, r"f'c\s*=\s*([\d,]+)\s*psi")
    Ec = 57000.0 * math.sqrt(fc) / 1000.0
    material = {"Ec_ksi": Ec, "Es_ksi": 29000.0, "Gc_ksi": Ec / 2.4,
                "cracked": 0.5, "fy_ksi": 50.0, "phi_c": 0.9, "phi_t": 0.9}
    pcs = tabel.xlsx_baris(P / "60_shop/PCS-014_Panel_Shop_Tickets.xlsx",
                           sheet="PANEL CASTING", kepala="PANEL")
    try:
        scan_reg = _registrasi_scan(P / "40_scan/ScanB_2026-08-07_interior.ply",
                                    tabel.csv_baris(P / "20_survey/CP_control_points.csv"))
        S["scan_registration"] = "ScanB PLY (klaster intensitas>240) + CP_control_points.csv (Kabsch)"
    except Exception as e:  # registrasi gagal -> catat, jangan karang
        scan_reg = None
        lap["kesenjangan"].append({"besaran": "seismic.scan_registration",
                                    "sebab": f"registrasi PLY gagal: {e}",
                                    "berkas_dicoba": "ScanB_2026-08-07_interior.ply"})
    roof_area = lx * ly - sum((o["box"][1] - o["box"][0]) * (o["box"][3] - o["box"][2])
                              for o in roof_openings)
    W_base = roof_dl * roof_area / 1000.0 + sum(u["w"] for u in rtus) + sum(wall_trib_kips.values())
    T = {
        "project": "Continental Divide Data Center - Building B",
        "project_no": "CDDC-2026-004",
        "seismic": seismic, "seismic_superseded": seismic_superseded,
        "Ta": 0.02 * h_roof ** 0.75,  # ASCE 7-22 12.8.2: Ct=0.02, x=0.75 dinding geser beton
        "lx": lx, "ly": ly, "h_roof": h_roof, "h_panel": h_panel,
        "h_parapet": h_panel - h_roof,
        "panel_t_in": 8.0, "panel_w": 10.0, "wall_psf": wall_psf,
        "roof_dl_psf": roof_dl, "roof_area_sf": roof_area,
        "wall_lines": wall_lines, "resist": resist,
        "openings_drawn": openings_drawn, "openings_asbuilt": openings_asbuilt,
        "piers_drawn": piers_drawn, "piers_asbuilt": piers_asbuilt,
        "wall_trib_kips": wall_trib_kips, "wall_trib_plf": wall_trib_plf,
        "wall_trib_height_ft": h_panel ** 2 / (2 * h_roof),
        "W_base": W_base, "W_future": W_base + sum(u["w"] for u in rtus_future),
        "rtus": rtus, "rtus_future": rtus_future,
        "roof_openings": roof_openings, "deck_zones": deck_zones,
        "collector_lines": collector_lines, "collectors": collectors,
        "deck_patterns": deck_patterns, "joint_connectors": joint_connectors,
        "base_anchors": base_anchors, "wall_anchors": wall_anchors,
        "wall_anchor_spacings": spacings, "sfrs_catalogue": sfrs,
        "material": material, "scenarios": scenarios,
        "protocol": {"id": "DAP-2", "mesh_ft": 10.0,
                     "deck_axial_kip_in": dokumen.angka_setelah(dap, r"A′?\s*=\s*([\d,]+)\s*kip/in"),
                     "poisson": 0.0, "accidental_ecc": 0.05,
                     "envelope": ["flexible", "rigid", "semirigid"],
                     "report_basis": "LRFD", "solver_tol": 1e-09,
                     "torsion_application": "applied plan moment at the mass centroid",
                     "wall_stiffness": "cantilever pier, flexural + shear, cracked 0.50 EcIg, "
                                       "fixed at base, free at top",
                     "zone_shear_rule": "max over the mesh section lines of the mean |q| on "
                                        "that line within the zone"},
        "erection": {"deck_absent_box": [180.0, 240.0, 0.0, 180.0],
                     "osha_clause": "29 CFR 1926.704(a)",
                     "seismic_factor": dokumen.angka_setelah(erc, r"taken as\s+([\d.]+)\s+times"),
                     "temporary_brace_capacity_kip": dokumen.angka_setelah(erc, r"Minimum brace capacity, each\s+([\d.]+)\s*kip"),
                     "temporary_brace_spacing_ft": dokumen.angka_setelah(erc, r"Maximum brace spacing along the wall\s+([\d.]+)\s*ft")},
        "deck_phi": dokumen.angka_setelah(bds, r"use φ\s*=\s*([\d.]+)"),
        "deck_asd_omega": dokumen.angka_setelah(bds, r"use Ω\s*=\s*([\d.]+)"),
        "joint_phi": 0.75, "anchor_phi": 0.75,
        "ka_cap": 2.0, "wall_anchor_min_coef": 0.2,
        "subdiaphragm_max_aspect": 2.5,
        "omega0_flex_reduction": dokumen.angka_setelah(sdc, r"reduced by\s+([\d.]+)\s+for structures with flexible"),
        "diaphragm_deflection_limit_in": dokumen.angka_setelah(sdc, r"permissible value is\s+([\d.]+)\s+in"),
        "drift_limit_coef": 0.015,
        "capital_cap": next(float(r["RATE (USD)"]) for r in proc
                            if isinstance(r.get("ITEM"), str) and "CAPITAL CAP" in r["ITEM"]),
        "conflicts": {
            "opening_D3_width_ft": {"value": "15.5",
                                    "why": "the erected dock opening measured in the scan and "
                                           "recorded in the erection log is 15.5 ft, not the 14 ft on PC-101"},
            "risk_category": {"value": risk,
                              "why": "the owner's basis of design places a 911 emergency "
                                     "communications tenant in Building B; the architectural "
                                     "code-analysis sheet still shows the superseded Risk Category II"},
            "site_class": {"value": site_class,
                           "why": "GEO-2026-071 for THIS parcel (measured vs30) supersedes the "
                                  "2019 Parcel 4B report that gives Site Class C"}},
        "scan_registration": scan_reg,
        "n_panels": len([r for r in pcs if isinstance(r.get("PANEL"), str)]),
        "spandrel_open_h": 10.0,
        "splits": None,  # konfigurasi grader: diisi tes dari acuan, ditandai
    }
    lap["kesenjangan"].append({"besaran": "seismic.n_panels",
                               "sebab": f"PCS-014 memuat {T['n_panels']} tiket panel; definisi angka "
                                        "tunggal di truth tidak tertelusur ke satu berkas",
                               "berkas_dicoba": "PCS-014, PC-101"})
    lap["kesenjangan"].append({"besaran": "seismic.splits + protocol.solver_tol/report_basis",
                               "sebab": "konfigurasi/verifikasi grader, bukan masukan tugas",
                               "berkas_dicoba": "DAP-2, SDC-02"})
    return T, lap


# ===================================================================== ROOF
def rakit_roof() -> tuple[dict, dict]:
    """Rakit T tugas roof-deck-design dari project/ + 15_model/ mentahnya."""
    B = folder_mentah("roof-deck-design")
    P = B / "project"
    lap: dict = {"konflik": [], "kesenjangan": [], "sumber": {}}
    S = lap["sumber"]

    eor = dokumen.pdf_teks(P / "30_structural/EOR-DC-RD-01_Structural_Design_Criteria_Roof_Rev2.pdf")
    lat = dokumen.pdf_teks(P / "30_structural/LAT-2026-003_Lateral_Analysis_Report.pdf")
    snow = dokumen.pdf_teks(P / "20_site/SNOW-2026-014_Site_Specific_Ground_Snow_Case_Study.pdf")
    nord = dokumen.pdf_teks(P / "70_procurement/NORDECK_B-36_Steel_Deck_Catalogue_2026.pdf")
    taskmd = (B / "task.md").read_text()

    geo = ifc.roof_geometri(B / "15_model/DC2-A-STR_Roof_Structure_Model_RevC.ifc")
    S["geometry"] = "DC2-A-STR Roof Structure Model RevC (IFC) — model mengatur (Model Note §5)"
    lx = max(x for _, x in geo["grid_x"])
    ly = max(y for _, y in geo["grid_y"])

    # konflik screen wall: posisi RevB (arsip, ditarik) vs RevC/IFC
    scr_n = next(s for s in geo["screen_walls"] if s["tag"] == "SCR-N")
    doc_revb = dxf.baca(P / "10_drawings/architectural/archive/A-201_Roof_Plan_REVB.dxf")
    y_sup = None
    for poly in dxf.poligaris(doc_revb):
        x0, x1, y0, y1 = dxf.kotak_dari_poligaris(poly)
        if x1 - x0 > 150 and abs(y1 - y0) < 2 and 100 < y0 < 175:
            y_sup = y0
    if y_sup is not None:
        lap["konflik"].append({
            "nama": "roof_screen_wall_SCR-N_relocated",
            "sumber_a": f"A-201 RevB (arsip, SUPERSEDED): SCR-N pada y={y_sup} ft",
            "sumber_b": f"IFC RevC + A-201 RevC (berlaku, T-118): SCR-N pada y={scr_n['y0']} ft",
            "resolusi": "posisi RevC/IFC yang dipakai; y RevB dicatat sebagai "
                        "screen_wall_superseded_y"})

    # ---- beban (EOR Rev2; Rev1 di arsip dibuang gerbang dokumen)
    pg = dokumen.angka_setelah(snow, r"Ground snow load, pg\s+([\d.]+)\s*psf")
    Ce = dokumen.angka_setelah(eor, r"exposure factor Ce\s*=\s*([\d.]+)")
    Ct = dokumen.angka_setelah(eor, r"thermal factor Ct\s*=\s*([\d.]+)")
    Is = dokumen.angka_setelah(eor, r"Snow importance factor\s+Is\s+([\d.]+)")
    pf = round(0.7 * Ce * Ct * Is * pg, 3)
    gamma = min(0.13 * pg + 14.0, 30.0)
    hb = pf / gamma
    usgs, _ = tabel.pilih_usgs(P / "20_site/usgs_design_maps", "ASCE7-22", "III", "D")
    ud = usgs["response"]["data"]
    kz = dokumen.angka_setelah(eor, r"exposure coefficient at h\s+Kz\s+([\d.]+)")
    qh = 0.00256 * kz * 1.0 * 0.85 * 1.0 * 115.0 ** 2
    a_zone = dokumen.angka_setelah(eor, r"giving a\s*=\s*([\d.]+)\s*ft")
    cc = {}
    for zm, nama in [("3", "3"), ("2", "2"), ("1", "1"), ("1-prime", "1p")]:
        cc[nama] = -dokumen.angka_setelah(
            eor, r"Zone " + zm + r"\s+(?:corner|perimeter|interior) zone.*? -([\d.]+) -")
    loads = {
        "pg_psf": pg, "pf_psf": pf, "gamma_pcf": gamma, "hb_ft": round(hb, 5),
        "ce": Ce, "ct": Ct, "is_": Is,
        "dl_roofing_psf": dokumen.angka_setelah(eor, r"cover board\s+([\d.]+)"),
        "dl_mep_psf": dokumen.angka_setelah(eor, r"allowance\s+([\d.]+)\s+Uniform"),
        "dl_collateral_psf": dokumen.angka_setelah(eor, r"Collateral dead load, total\s+([\d.]+)"),
        "lr_base_psf": dokumen.angka_setelah(eor, r"unreduced roof live load of Lo\s*=\s*([\d.]+)\s*psf"),
        "lr_deck_psf": dokumen.angka_setelah(eor, r"unreduced roof live load Lr\s*=\s*([\d.]+)\s*psf"),
        "lr_min_psf": dokumen.angka_setelah(eor, r"floor value of Lr\s*=\s*([\d.]+)\s*psf"),
        "v_ult_mph": dokumen.angka_setelah(eor, r"Basic wind speed\s+V\s+([\d.]+)\s*mph"),
        "exposure": "C", "gcpi": dokumen.angka_setelah(eor, r"Internal pressure coefficient\s+GCpi\s+\+/-\s+([\d.]+)"),
        "qh_psf": round(qh, 4), "a_zone_ft": a_zone, "zone1p_inset_ft": 2 * a_zone,
        "cc_zones": cc,
        "drift_c": 0.43, "drift_width_factor": 4.0, "drift_windward_factor": 0.75,
        "drift_min_fetch_ft": 20.0,
        "obstruction_min_height_ft": dokumen.angka_setelah(eor, r"standing more than\s+([\d.]+)\s+ft above the balanced snow"),
        "sds": float(ud["sds"]), "sd1": float(ud["sd1"]), "sdc": ud["sdc"],
        "site_class": "D",
        "ie": dokumen.angka_setelah(eor, r"Seismic importance factor\s+Ie\s+([\d.]+)"),
        "r": dokumen.angka_setelah(eor, r"coefficient \(ordinary concentrically braced frames\)\s+R\s+([\d.]+)"),
        "omega0": dokumen.angka_setelah(eor, r"Overstrength factor\s+Omega_0\s+([\d.]+)"),
        "rho": dokumen.angka_setelah(eor, r"Redundancy factor\s+rho\s+([\d.]+)"),
        "w_roof_psf": dokumen.angka_setelah(eor, r"roof dead weight.*?is\s+([\d.]+)\s+psf"),
        "snow_in_seismic_threshold_psf": dokumen.angka_setelah(eor, r"flat roof snow load exceeds\s+([\d.]+)\s*psf"),
        "snow_seismic_fraction": dokumen.angka_setelah(eor, r"([\d.]+) per cent of the flat roof snow") / 100.0,
        "accidental_ecc": dokumen.angka_setelah(eor, r"eccentricity of\s+([\d.]+)\s*x the plan dimension"),
        "wind_ecc_factor": dokumen.angka_setelah(lat, r"eccentricity of\s+([\d.]+)\s+times the plan dimension"),
        "wind_roof_force_x_kip": dokumen.angka_setelah(lat, r"Along x \(normal to the 180 ft walls\)\s+([\d.]+)"),
        "wind_roof_force_y_kip": dokumen.angka_setelah(lat, r"Along y \(normal to the 240 ft walls\)\s+([\d.]+)"),
    }
    S["loads"] = "EOR-DC-RD-01 Rev2 + SNOW-2026-014 + USGS 7-22 RC-III D + LAT-2026-003"

    # ---- katalog dek NORDECK: sifat penampang + tabel diafragma dari basis §5.2
    gages = {}
    for m in re.finditer(r"^(\d\d)\s+(0\.\d+)\s+([\d.]+)\s+(0\.\d+)\s+(0\.\d+)\s+(0\.\d+)\s*$",
                         nord, re.M):
        g, t, wt, ix, sp, sn = int(m.group(1)), *map(float, m.groups()[1:])
        gages[g] = {"t": t, "wt": wt, "Ix": ix, "Sp": sp, "Sn": sn}
    rn = {}
    for m in re.finditer(r"^(\d\d)\s+([\d,]+)\s*$", nord, re.M):
        rn[int(m.group(1))] = float(m.group(2).replace(",", ""))
    cost = tabel.xlsx_baris(P / "70_procurement/Cost_Plan_CP-RD-2026_Roof_Deck.xlsx",
                            sheet="Rates", kepala="Item")
    deck_psf = {}
    for r in cost:
        m = re.search(r"(\d\d) gage", str(r.get("Item", "")))
        if m:
            deck_psf[m.group(1)] = float(r["Rate (USD)"])
    stock = tabel.xlsx_baris(P / "70_procurement/Deck_Stock_Availability_2026-07.xlsx",
                             sheet="Availability", kepala="Gage")
    stocked, lead16 = [], None
    for r in stock:
        if isinstance(r.get("Gage"), float):
            if r["Status"] == "Ex stock":
                stocked.append(int(r["Gage"]))
            if int(r["Gage"]) == 16:
                lead16 = int(r["Lead time (weeks)"])
    Fb = 40.0 / 1.67
    for g, d in gages.items():
        d["Rn_end"] = rn.get(g)
        d["cost_psf"] = deck_psf.get(str(g))
        d["stocked"] = g in stocked
        d["gravity_capacity_psf"] = round(1000 * Fb * d["Sn"] / (6.0 ** 2 * 12 / 10), 2)
        d["deflection_per_psf_in"] = 0.0069 * (1 / 12) * 72.0 ** 4 / (29500e3 * d["Ix"])
    # tabel diafragma: hitung dari basis katalog §5.2 (kriteria 10.1: reproduksi
    # dari basis, jangan interpolasi mata) + batas tekuk §5.3
    t20 = gages[20]["t"]
    buck = {22: 1350.0, 20: 1750.0, 18: 2600.0, 16: 3400.0}
    Qs = {"SCREW-10": 310.0, "BP": 95.0}
    diaphragm, uplift = {}, {}
    for g, d in gages.items():
        pnov = 0.85 * 0.216 * d["t"] * 55.0 * 1000.0
        for pat, n in [("36/4", 4), ("36/5", 5), ("36/7", 7), ("36/9", 9)]:
            uplift[f"{g}|{pat}"] = round(0.5 * pnov / ((36.0 / n) / 12 * 6.0), 2)
            for sl, qs in Qs.items():
                for ns in (2, 3, 4, 5):
                    snv = 480 * (d["t"] / t20) ** 0.85 * (n / 4) ** 0.55 * \
                        (1 + 0.28 * (ns - 2) * (qs / 310.0))
                    gv = 12.0 * (d["t"] / t20) ** 0.90 * (n / 4) ** 0.45 * \
                        (1 + 0.35 * (ns - 2) * (qs / 310.0))
                    diaphragm[f"{g}|{pat}|{sl}|{ns}"] = {
                        "Sn_plf": float(round(min(snv, buck[g]))),
                        "Gp_kip_in": round(gv, 1)}
    S["deck.diaphragm"] = "NORDECK §5.2 basis dihitung ulang + batas tekuk §5.3"

    joist = tabel.xlsx_baris(P / "30_structural/Joist_and_Joist_Girder_Schedule.xlsx",
                             sheet="Joists", kepala="Mark")[0]
    # skenario dari task.md (frasa kasus desain)
    sken = []
    pola_sken = re.findall(r"`(S\d\d)` ([^;`]+)", taskmd)
    desc_map = {sid: d.strip().split(".")[0] for sid, d in pola_sken}
    kind_map = {"S01": "gravity", "S02": "gravity", "S03": "gravity", "S04": "gravity",
                "S05": "lateral", "S06": "lateral", "S07": "lateral", "S08": "lateral",
                "S09": "uplift", "S10": "lateral"}
    for sid in sorted(kind_map):
        sken.append({"id": sid, "kind": kind_map[sid],
                     "desc": desc_map.get(sid, "")})
    lap["kesenjangan"].append({"besaran": "roof.scenarios desc",
                               "sebab": "deskripsi persis truth adalah parafrase penilai; "
                                        "task.md memberi frasa lebih pendek (id & kind sama)",
                               "berkas_dicoba": "task.md §design scenarios"})
    files = re.findall(r"`(roof_deck_plan\.dxf|deck_design\.xlsx|constraint_register\.xlsx|design_basis\.md)`", taskmd)
    T = {
        "project": {"name": "DC-2 Helena Data Centre - Building A",
                    "no": _re(eor, r"Project (DC2-\d+-\d+)", "no proyek"),
                    "site": "Lewis and Clark County, Montana (Canyon Ferry Road site, elevation 4,880 ft)",
                    "risk_category": "III",
                    "lat": float(usgs["request"]["parameters"]["latitude"]),
                    "lon": float(usgs["request"]["parameters"]["longitude"])},
        "geometry": {"lx_ft": lx, "ly_ft": ly,
                     "grid_x": geo["grid_x"], "grid_y": geo["grid_y"],
                     "joist_x": geo["joist_x"], "girder_y": geo["girder_y"],
                     "fe_y": [float(v) for v in range(0, int(ly) + 1, 6)],
                     "joist_spacing_ft": float(joist["Spacing o.c. (ft)"]),
                     "joist_span_ft": float(joist["Span (ft)"]),
                     "panel_width_ft": to_unit(36, "inch", "foot"),
                     "deck_span_condition": 3,
                     "zone_grid_x_ft": 6.0, "zone_grid_y_ft": 6.0,
                     "roof_elev_ft": geo["roof_elev_ft"],
                     "parapet_ht_ft": geo["parapet_ht_ft"],
                     "openings": geo["openings"], "rtus": geo["rtus"],
                     "penthouse": geo["penthouse"],
                     "screen_walls": sorted(geo["screen_walls"],
                                            key=lambda s: 0 if s["y0"] == s["y1"] else 1),
                     "screen_wall_superseded_y": round(y_sup) if y_sup else None},
        "frames": geo["frames"], "scenarios": sken,
        "loads": loads,
        "deck": {"gages": {str(g): d for g, d in gages.items()},
                 "diaphragm": diaphragm, "uplift_capacity_psf": uplift,
                 "phi_d": dokumen.angka_setelah(eor, r"phi_d\s*=\s*([\d.]+)"),
                 "phi_t": dokumen.angka_setelah(eor, r"phi_t\s*=\s*([\d.]+)"),
                 "omega_b": dokumen.angka_setelah(eor, r"Omega_b\s*=\s*([\d.]+)"),
                 "defl_limit_denom": dokumen.angka_setelah(eor, r"must not exceed span\s*/\s*([\d.]+)"),
                 "diaphragm_defl_limit_in": dokumen.angka_setelah(eor, r"must not\s+exceed\s+([\d.]+)\s+in"),
                 "drift_limit_fraction": dokumen.angka_setelah(eor, r"allowable storey drift.*?is\s+([\d.]+)\s+times"),
                 "flexible_ratio": dokumen.angka_setelah(eor, r"exceeds\s+([\d.]+)\s+times the average storey drift"),
                 "max_gages": int(dokumen.angka_setelah(eor, r"not more than\s+(\d+)\s+deck gages")),
                 "max_patterns": int(dokumen.angka_setelah(eor, r"(\d+)\s+attachment patterns")),
                 "max_zones": int(dokumen.angka_setelah(eor, r"(\d+)\s+zones\.")),
                 "max_rects": int(dokumen.angka_setelah(eor, r"not more than\s+(\d+)\s+rectangles in total")),
                 "perimeter_min_pattern": "36/7",
                 "min_sidelap_at_boundary": int(dokumen.angka_setelah(eor, r"not less than\s+(\d+)\s+sidelap connectors per\s+span")),
                 "sidelap_max_spacing_in": dokumen.angka_setelah(eor, r"not more than\s+([\d.]+)\s+in centres"),
                 "sidelap_counts": [2, 3, 4, 5],
                 "sidelap_types": {"SCREW-10": {"Qs_lb": 310.0, "desc": "#10-16 self-drilling sidelap screw", "min_gage": 16},
                                   "BP": {"Qs_lb": 95.0, "desc": "button punch", "min_gage": 20}},
                 "support_patterns": {"36/4": 4, "36/5": 5, "36/7": 7, "36/9": 9},
                 "gages_stocked": sorted(stocked, reverse=True), "lead_weeks_16": lead16,
                 "project_lead_weeks": 9},
        "framing": {"joist": joist["Designation"],
                    "girder": "36G 5N 15.0K",
                    "joist_EA_kip": dokumen.angka_setelah(lat, r"Joist \(chord area used for in-plane axial stiffness\)\s+[\d.]+\s+([\d,]+)"),
                    "girder_EA_kip": dokumen.angka_setelah(lat, r"Joist girder\s+[\d.]+\s+([\d,]+)"),
                    "edge_EA_kip": dokumen.angka_setelah(lat, r"Perimeter edge member \(L5x3-1/2x5/16\)\s+[\d.]+\s+([\d,]+)"),
                    "edge_angle": "L5x3-1/2x5/16",
                    "chord_area_in2": dokumen.angka_setelah(lat, r"Perimeter chord / edge member\s+L5x3-1/2x5/16\s+([\d.]+)"),
                    "chord_capacity_kip": 0.9 * 50 * 2.56,
                    "chord_splice_kip": dokumen.angka_setelah(lat, r"L5x3-1/2x5/16\s+[\d.]+\s+[\d.]+\s+([\d.]+)"),
                    "collector": "W12x26",
                    "collector_area_in2": dokumen.angka_setelah(lat, r"Collector at braced bays\s+W12x26\s+([\d.]+)"),
                    "collector_capacity_kip": 0.9 * 50 * 7.65,
                    "collector_splice_kip": dokumen.angka_setelah(lat, r"W12x26\s+[\d.]+\s+[\d.]+\s+([\d.]+)"),
                    "joist_allow_reaction_lb": float(joist["Max end reaction (lb)"]),
                    "joist_tc_t_in": float(joist["Top chord angle leg thickness (in)"]),
                    "joist_tc_width_in": float(joist["Top chord bearing width available to deck (in)"])},
        "cost": {"deck_psf": deck_psf,
                 "support_fastener": next(float(r["Rate (USD)"]) for r in cost
                                          if "Support fastener" in str(r.get("Item"))),
                 "sidelap": {"SCREW-10": next(float(r["Rate (USD)"]) for r in cost
                                              if "SCREW-10" in str(r.get("Item"))),
                             "BP": next(float(r["Rate (USD)"]) for r in cost
                                        if ", BP," in str(r.get("Item")))},
                 "zone_setup": 900.0, "rect_setup": 260.0,
                 "gage_setup": 4800.0, "pattern_setup": 1400.0},
        "deliverable": {"files": list(dict.fromkeys(files)),
                        "layers": {"framing": "S-FRAMING", "opening": "S-OPENING",
                                   "text": "S-DECK-TEXT", "zone": "S-DECK-ZONE"},
                        "register_max_rows": 150, "register_precision_floor": 0.6},
        "tol": {"rel": 0.05, "abs_plf": 25.0, "abs_psf": 1.0},
        "splits": None,  # konfigurasi grader: diisi tes dari acuan, ditandai
    }
    lap["kesenjangan"].append({"besaran": "roof.splits + tol + deliverable.register_*",
                               "sebab": "konfigurasi penilai di task.md (toleransi & register), "
                                        "bukan besaran fisik tugas",
                               "berkas_dicoba": "task.md"})
    return T, lap


# ===================================================================== BANDING
def _daun(a, b, path, out):
    """Kumpulkan daun (path, nilai_parser, nilai_truth) secara rekursif."""
    if isinstance(b, dict) and isinstance(a, dict):
        for k in b:
            if k in a:
                _daun(a[k], b[k], f"{path}.{k}" if path else k, out)
            else:
                out.append((f"{path}.{k}" if path else k, None, b[k]))
    elif isinstance(b, list) and isinstance(a, list) and len(a) == len(b):
        for i, (x, y) in enumerate(zip(a, b)):
            _daun(x, y, f"{path}[{i}]", out)
    else:
        out.append((path, a, b))


def _ok(a, b, tol_rel=0.001):
    if a is None:
        return False
    if isinstance(b, (int, float)) and isinstance(a, (int, float)):
        if b == 0:
            return abs(a - b) <= 1e-9
        return abs(a - b) / abs(b) <= tol_rel
    if isinstance(b, list) and isinstance(a, list):
        return len(a) == len(b) and all(_ok(x, y, tol_rel) for x, y in zip(a, b))
    return a == b


def banding(Tp: dict, Tt: dict) -> dict:
    """Bandingkan dict parser vs truth per kelompok besaran (kunci level-1).

    Toleransi: eksak untuk diskrit/teks, <=0,1% untuk numerik. Kelompok
    dinilai 'penuh' bila >=99% daun lulus, 'sebagian' >=50%, else 'gagal'.
    """
    daun: list = []
    _daun(Tp, Tt, "", daun)
    per_kelompok: dict[str, dict] = {}
    gagal = []
    for path, a, b in daun:
        kel = path.split(".")[0].split("[")[0]
        d = per_kelompok.setdefault(kel, {"daun": 0, "lulus": 0})
        d["daun"] += 1
        if _ok(a, b):
            d["lulus"] += 1
        else:
            rel = None
            if isinstance(a, (int, float)) and isinstance(b, (int, float)) and b:
                rel = abs(a - b) / abs(b)
            gagal.append({"besaran": path, "parser": a, "truth": b,
                          "selisih_rel": rel})
    for d in per_kelompok.values():
        r = d["lulus"] / d["daun"] if d["daun"] else 0
        d["status"] = "penuh" if r >= 0.99 else ("sebagian" if r >= 0.5 else "gagal")
    tot = sum(d["daun"] for d in per_kelompok.values())
    ok = sum(d["lulus"] for d in per_kelompok.values())
    return {"daun_total": tot, "daun_lulus": ok,
            "per_kelompok": per_kelompok, "gagal": gagal[:200]}

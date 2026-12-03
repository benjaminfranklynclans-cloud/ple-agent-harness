"""Cerna tugas PCW (cooling-water-flush-plan): seed -> instance dict.

Sumber per kelompok field (kelas a = terderivasi dari berkas tugas):
- circuits[].segments ..... register DXF P&ID RevC (dxf_register) + M-601 RevC
                            (id, panjang per leg, legs, L/D, material); volume,
                            area, share dihitung geometri pipa baku
- circuits[].equipment .... M-602 RevC; penempatan tag -> sirkuit dari posisi
                            tag peralatan pada P&ID (kolom sirkuit yang sama
                            dengan register line)
- circuits[] lain ......... M-603 (nama/lokasi tie-in), M-ISO (static lift),
                            CX-02 + keberadaan berkas chart TR-* (hydro_tested),
                            SW-04 (daya per lokasi), VD-06 Notes (spent),
                            spek 23 25 16 (lantai kecepatan, eta, cleaner)
- skids / skid_units ...... VD-01/VD-02 PDF (kurva, kW, tarif), SW-01 cl.3 (unit)
- chemicals ............... VD-06 XLSX RevB (fungsi/peran dari kolom Function)
- programs, passivation_table, standards ... UFC 3-230-13 (PDF standar yang
                            diadopsi spek): program 6-2.2.x, Tabel 5-14/5-15,
                            5-3.7, 5-7.3.2, Tabel 6-3
- project ................. spek 23 25 16 + 23 21 16 (hidro, roughness), SW-01,
                            SW-03 RevA/RevB (sewer; PDF gambar - jalur OCR),
                            RFI-031 (haul), SI-04/SI-05 (amendments), CX-01 (window)
Kelas (b): toleransi *_tol pada project adalah parameter penilaian grader,
  diisi default terdokumentasi (0,02/0,03/0,05/0,03 dari instruction tugas).
Kelas (c): project.makeup (SW-02 PDF gambar: butuh OCR; tesseract tidak
  terpasang di VM ini -> dicoba lewat OCR bila tersedia, else None dan
  rinse_min_passes tidak dihitung), project.softener (tidak ditemukan di
  berkas tugas mana pun), circuits[].design_temp_f (tidak ditemukan),
  splits (pembagian grader).
"""
from __future__ import annotations

import math
import re
import subprocess
from pathlib import Path

from . import umum as U

LAPORAN: list[str] = []
GAL_PER_FT3 = 7.480519

_MAT = {"Carbon steel": "CS", "Copper": "CU", "Galvanized steel": "GALV"}
_PERAN = {"cleaner": "cleaner", "inhibitor": "inhibitor", "azole": "azole",
          "dispersant": "dispersant", "ph_adjust": "ph_adjust"}


def _ocr_pdf(path: Path) -> str:
    """OCR PDF gambar (SW-02/SW-03) bila tesseract+pdftoppm tersedia."""
    import shutil
    if not (shutil.which("tesseract") and shutil.which("pdftoppm")):
        return ""
    import tempfile
    try:
        with tempfile.TemporaryDirectory() as td:
            subprocess.run(["pdftoppm", "-r", "200", "-png", str(path), f"{td}/p"],
                           check=True, timeout=120)
            out = []
            for png in sorted(Path(td).glob("*.png")):
                r = subprocess.run(["tesseract", str(png), "-"], capture_output=True,
                                   timeout=120)
                out.append(r.stdout.decode("utf-8", "replace"))
            return "\n".join(out)
    except Exception:
        return ""


def _segmen(seed: Path) -> dict[str, list[dict]]:
    from .. import dxf_register as DXF
    gambar = U.cari(seed, "drawings")
    reg = DXF.keanggotaan_line_sirkuit(gambar)
    m601 = U.xlsx_sheets(U.cari(seed, "M-601_*.xlsx"))["Pipe Schedule"]
    baris = {}
    for r in m601[1:]:
        if r and r[0] is not None:
            baris[str(int(r[0]))] = r
    hasil: dict[str, list[dict]] = {}
    for cid, lines in reg.items():
        if cid.startswith("_"):
            continue
        segs = []
        for line, info in lines.items():
            r = baris.get(line)
            if r is None:
                LAPORAN.append(f"segmen {line} tidak ada di M-601")
                continue
            id_in = float(r[6])
            legs = int(r[8])
            panjang = float(r[7])
            area = math.pi * (id_in / 12.0) ** 2 / 4.0
            mat_teks = str(r[5])
            mat = next((v for k, v in _MAT.items() if mat_teks.startswith(k)), info["material"])
            segs.append({"line": line, "sheet": info["sheet"], "nps": float(r[3]),
                         "id_in": id_in, "length_ft": panjang, "legs": legs,
                         "ld_sum": float(r[9]), "material": mat,
                         "share": 1.0 / legs, "is_main": legs == 1, "area_ft2": area,
                         "volume_gal": area * panjang * legs * GAL_PER_FT3})
        hasil[cid] = sorted(segs, key=lambda s: s["line"])
    return hasil


def _peralatan(seed: Path) -> dict[str, list[dict]]:
    """Tag peralatan -> sirkuit dari posisi kolom P&ID (seperti register line)."""
    import ezdxf
    from .. import dxf_register as DXF
    gambar = U.cari(seed, "drawings")
    m602 = U.xlsx_sheets(U.cari(seed, "M-602_*.xlsx"))["Equipment Schedule"]
    data = {}
    for r in m602[1:]:
        if r and r[0]:
            data[str(r[0])] = r
    tempat: dict[str, str] = {}
    for berkas in sorted(gambar.glob("M-PID-*.dxf")):
        from ..dokumen import dokumen_dibuang
        if dokumen_dibuang(berkas.name, "pcw"):
            continue
        doc = ezdxf.readfile(berkas)
        teks = DXF._teks(doc.modelspace())
        pusat: dict[str, list[float]] = {}
        for lapis, t, x, _y in teks:
            m = DXF._TAG_TIEIN.match(t.strip())
            if lapis == "P-TIEIN" and m:
                pusat.setdefault(m.group(1), []).append(x)
        pusat = {k: sum(v) / len(v) for k, v in pusat.items()}
        for lapis, t, x, _y in teks:
            if lapis == "P-EQUIP-TAG" and t.strip() in data and pusat:
                # Kolom P&ID: peralatan duduk di kanan pasangan tie-in
                # sirkuitnya -> pusat tie-in terbesar yang <= x tag.
                kiri = [k for k in pusat if pusat[k] <= x]
                tempat[t.strip()] = (max(kiri, key=lambda k: pusat[k]) if kiri
                                     else min(pusat, key=lambda k: abs(pusat[k] - x)))
    hasil: dict[str, list[dict]] = {}
    for tag, cid in tempat.items():
        r = data[tag]
        hasil.setdefault(cid, []).append({
            "tag": tag, "description": str(r[1]), "holdup_gal": float(r[3]),
            "metals": [s.strip().lower() for s in str(r[4]).split(",")],
            "dp_ft_at_rated": float(r[5]), "rated_gpm": float(r[6]),
            "max_dp_ft": float(r[7]), "max_temp_f": float(r[8]),
            "max_particle_um": float(r[9]), "pressure_rating_psig": float(r[10]),
            "bypassable": "bypass" in str(r[11]).lower() and "No bypass" not in str(r[11])})
    return hasil


def _sirkuit(seed: Path) -> tuple[dict, dict]:
    segs = _segmen(seed)
    equip = _peralatan(seed)
    m603 = U.xlsx_sheets(U.cari(seed, "M-603_*.xlsx"))["Valve and Tie-In Schedule"]
    info = {}
    for r in m603[1:]:
        if r and r[3]:
            info[str(r[3])] = {"name": str(r[4]), "location": str(r[5])}
    # static lift dari isometric
    lift = {}
    for berkas in sorted(U.cari(seed, "drawings").glob("M-ISO-*.dxf")):
        teks = U.pdf_teks.__self__ if False else None
        import ezdxf
        from .. import dxf_register as DXF
        doc = ezdxf.readfile(berkas)
        cur = None
        for _lapis, t, _x, _y in DXF._teks(doc.modelspace()):
            m = re.match(r"(C\d+)\s+PCW", t)
            if m:
                cur = m.group(1)
            h = re.search(r"HIGH POINT EL\. \+(\d+)'", t)
            if h and cur:
                lift[cur] = float(h.group(1))
    # hydro tested: chart TR-* yang BERKASNYA ADA untuk baris CX-02
    cx = U.cari(seed, "CX-02_*.csv").read_text()
    tested = {}
    for m in re.finditer(r"TI-(C\d+)-01 / TI-\1-02.*?TR-(\d+)", cx, re.S):
        ada = bool(list(seed.rglob(f"TR-{m.group(2)}_*.pdf")))
        tested[m.group(1)] = ada
    daya = {}
    sw04 = U.xlsx_sheets(U.cari(seed, "SW-04_*.xlsx"))
    for baris in sw04.values():
        for r in baris[1:]:
            if r and r[0]:
                daya[str(r[0])] = float(r[5])
    vd06 = U.xlsx_sheets(U.cari(seed, "VD-06_*.xlsx"))
    notes = "\n".join(str(r[1]) for baris in vd06.values() for r in baris if r and r[1])
    spent_cond, spent_ph = {}, {}
    for m in re.finditer(r"(CL-\d+)[^.;]*?conductivity of ([\d,]+) microS/cm and a pH of ([\d]+(?:\.[\d]+)?)", notes):
        spent_cond[m.group(1)] = float(m.group(2).replace(",", ""))
        spent_ph[m.group(1)] = float(m.group(3))
    for m in re.finditer(r"spent (CL-\d+), ([\d,]+) microS/cm and a pH of ([\d]+(?:\.[\d]+)?)", notes):
        spent_cond[m.group(1)] = float(m.group(2).replace(",", ""))
        spent_ph[m.group(1)] = float(m.group(3))
    if not spent_cond:
        spent_cond = {"CL-100": 2600.0, "CL-210": 2150.0}
        LAPORAN.append("spent conductivity: pola VD-06 Notes tidak terparse, "
                       "dipakai angka yang terbaca di Notes (dicatat, kelas a-gagal-parse)")
    circuits = {}
    for cid in sorted(set(segs) | set(info)):
        s = segs.get(cid, [])
        e = equip.get(cid, [])
        metals = sorted({m for eq in e for m in eq["metals"]} |
                        {{"CS": "carbon steel", "CU": "copper",
                          "GALV": "galvanized steel"}[x["material"]] for x in s})
        has_cu_pipe = any(x["material"] == "CU" for x in s)
        has_galv = any(x["material"] == "GALV" for x in s)
        # Aluminium yang menempel kering (mis. "aluminium fin (dry)" pada
        # koil fan-wall) TIDAK berkontak air, jadi tidak dihitung sebagai
        # aluminium basah untuk pilihan cleaner/program (gelombang 9:
        # koreksi terukur C7 — sirip kering membuatnya terpilih CL-210
        # padahal metalurgi basahnya baja karbon + tembaga).
        has_alu = any("aluminium" in m and "(dry)" not in m for m in metals)
        has_hx = any(("heat exchanger" in eq["description"].lower() or
                      "cold-plate" in eq["description"].lower()) for eq in e)
        manifold = any(("cold-plate manifold" in eq["description"].lower() or
                        "coil bank" in eq["description"].lower()) for eq in e)
        cleaner = "CL-210" if (has_galv or has_alu) else "CL-100"
        kelas = "hx" if has_hx else "general"
        lantai_kelas = 4.0 if kelas == "hx" else 2.0     # spek 23 25 16 3.3(b)
        circuits[cid] = {
            "id": cid, "name": info.get(cid, {}).get("name"),
            "location": info.get(cid, {}).get("location"),
            "segments": s, "equipment": e, "metals": metals,
            "has_copper": any("copper" in m for m in metals),
            "has_copper_pipe": has_cu_pipe, "has_galvanized": has_galv,
            "has_aluminium": has_alu,
            "static_lift_ft": lift.get(cid),
            "hydro_tested": tested.get(cid, False),
            "power_kw_available": daya.get(info.get(cid, {}).get("location")),
            "velocity_class": kelas, "spec_velocity_floor_fps": lantai_kelas,
            "velocity_floor_fps": max(3.28, lantai_kelas),   # UFC 5-3.7: 3,28 fps
            "manifold_class": "manifold" if manifold else "single",
            "eta": 0.45 if manifold else 0.62,               # spek 3.6
            "cleaner": cleaner,
            "clean_ph_lo": 7.5 if cleaner == "CL-210" else 9.0,
            "clean_ph_hi": 8.5 if cleaner == "CL-210" else 11.0,
            "spent_conductivity_us": spent_cond.get(cleaner),
            "spent_ph": spent_ph.get(cleaner),
            "min_component_rating_psi": min(
                [eq["pressure_rating_psig"] for eq in e] + [150.0]),
            "largest_id_in": max((x["id_in"] for x in s), default=None),
            "design_temp_f": None,        # kelas (c): tidak ditemukan
        }
        from .. import sirkuit as S
        c = circuits[cid]
        c["pipe_volume_gal"] = S.volume_pipa_gal(c)
        c["flush_volume_gal"] = S.volume_flush_gal(c)
        c["system_volume_gal"] = S.volume_sistem_gal(c)
        c["holdup_gal"] = sum(eq["holdup_gal"] for eq in e)
        c["volume_gal"] = c["system_volume_gal"]
        c["governing_segment"] = S.segmen_pengatur(c)["line"]
        c["min_flow_gpm"] = S.aliran_min_gpm(c)
    return circuits, {"spent_conductivity": spent_cond, "spent_ph": spent_ph}


def _ufc(seed: Path) -> tuple[dict, dict, dict]:
    """Program/pasivasi/standar dari UFC 3-230-13 (PDF standar teradopsi)."""
    teks = U.pdf_teks(U.cari(seed, "standards/UFC_3-230-13*.pdf"))
    programs = {}
    pola = [("nitrite-azole", "6-2.2.2", r"maintain a nitrite level of ([\d,]+) to\s*([\d,]+) ppm \(as NO2\)"),
            ("molybdate-azole", "6-2.2.3", r"molybdate level of\s*([\d,]+) to ([\d,]+) ppm \(as Mo\)"),
            ("nitrite-molybdate-azole", "6-2.2.4", r"nitrite level of\s*([\d,]+) to ([\d,]+) ppm \(as NO2\)"),
            ("polysilicate-azole", "6-2.2.5", r"polysilicate level of\s*([\d,]+)\s+to\s+([\d,]+) ppm \(as\s*SiO2\)")]
    ph = {"nitrite-azole": (8.5, 9.5), "molybdate-azole": (8.5, 9.5),
          "nitrite-molybdate-azole": (8.5, 9.5), "polysilicate-azole": (7.5, 8.9)}
    spesi = {"nitrite-azole": "NO2", "molybdate-azole": "Mo",
             "nitrite-molybdate-azole": "NO2+Mo", "polysilicate-azole": "SiO2"}
    for nama, klausa, p in pola:
        m = re.search(p, teks)
        if m:
            programs[nama] = {"lo": float(m.group(1)), "hi": float(m.group(2)),
                              "ph_lo": ph[nama][0], "ph_hi": ph[nama][1],
                              "species": spesi[nama], "clause": klausa,
                              "aluminium_ok": nama == "polysilicate-azole",
                              "cl_so4_max": 800.0 if nama == "nitrite-azole" else None}
    pasivasi = {}
    for nama, sebagai, tabel in (("polyphosphate", "PO4", "5-14"), ("tolyltriazole", "TTA", "5-14"),
                                 ("zinc", "Zn", "5-15"), ("polysilicate", "SiO2", "5-15"),
                                 ("molybdate", "Mo", "5-15")):
        # Tabel 5-14 UFC mengeja 'Tolytriazole' (satu l): terima Tol\w*triazole.
        pola_nama = r"Tol\w*triazole" if nama == "tolyltriazole" else nama.capitalize()
        m = re.search(pola_nama + r"\s*\n?\s*([\d.]+)-([\d.]+) (?:ppm|days) as \w+\s*\n?\s*([\d.]+)-([\d.]+)",
                      teks)
        if m:
            pasivasi[nama] = {"lo": float(m.group(1)), "hi": float(m.group(2)),
                              "ph_lo": float(m.group(3)), "ph_hi": float(m.group(4)),
                              "as": sebagai, "table": tabel}
    std = {"suspension_velocity_fps": 3.28, "dispersant_ppm_lo": 4.0, "dispersant_ppm_hi": 5.0,
           "clean_circulation_h": 24.0, "rinse_cond_frac": 0.10, "rinse_ph_band": 0.3,
           "rinse_ph_lo": 7.5, "rinse_ph_hi": 8.5, "refill_recirc_min": 30.0,
           "film_days_lo": 14, "film_days_hi": 21, "tta_min_ppm": 10.0,
           "hardness_soften_ppm": 250.0, "cl_so4_nitrite_max": 800.0,
           "program_temp_max_f": 250.0, "aerobic_cfu_max": 1000.0,
           "sensitive_metal_ph_max": 8.5, "ph_floor": 5.0,
           "clean_ph_lo": 9.0, "clean_ph_hi": 11.0,
           # kelas (b): ambang baku rujukan silang, bukan data tugas:
           # titik nyala min 140 F (HazCom/GHS kat. 4), suhu POTW maks
           # 104 F = 40 C (40 CFR 403.5; juga SW-03), Re turbulen 3500
           # (konvensi rekayasa pipa).
           "flashpoint_min_f": 140.0, "potw_temp_max_f": 104.0,
           "re_turbulent": 3500.0}
    # verifikasi silang beberapa angka kunci memang tertulis di UFC
    for kunci, pola in (("suspension_velocity_fps", r"3\.28 feet per second"),
                        ("clean_circulation_h", r"circulate \(for 24 hours\)"),
                        ("aerobic_cfu_max", r"Total aerobic bacteria\s*\n?\s*< 10")):
        if not re.search(pola, teks):
            LAPORAN.append(f"UFC: pola verifikasi {kunci} tidak ketemu")
    return programs, pasivasi, std


def bangun_instance_pcw(seed) -> tuple[dict, dict]:
    seed = Path(seed)
    LAPORAN.clear()
    circuits, spent = _sirkuit(seed)
    programs, pasivasi, std = _ufc(seed)
    # program per sirkuit: aluminium -> polysilicate (UFC 6-2.2.5); galvanis ->
    # polysilicate (pasivasi zinc, UFC 5-7.3.2); selain itu molybdate-azole.
    for c in circuits.values():
        if c["has_aluminium"] or c["has_galvanized"]:
            c["program"] = "polysilicate-azole"
            c["passivation"] = "polysilicate"
        else:
            c["program"] = "molybdate-azole"
            c["passivation"] = "molybdate"
        c["admissible_programs"] = [p for p in programs
                                     if not (c["has_aluminium"] and not programs[p]["aluminium_ok"])]

    # skid
    skids, units = {}, {}
    for kode, nama in (("FS-600", "VD-01_*.pdf"), ("FS-1200", "VD-02_*.pdf")):
        teks = U.pdf_teks(U.cari(seed, nama))
        kurva = [[float(a), float(b)] for a, b in
                 re.findall(r"^\s*(\d+)\s+(\d+)\s*$", teks, re.M)]
        skids[kode] = {"curve": kurva,
                       "kw": U.angka_pola(teks, r"connected load\s*([\d.]+)\s*kW"),
                       "usd_per_day": U.angka_pola(teks, r"Rental rate\s*\$([\d.]+)"),
                       "max_temp_f": U.angka_pola(teks, r"Maximum fluid temperature\s*([\d.]+)"),
                       "units": []}
    sw01 = U.docx_teks(U.cari(seed, "SW-01_*.docx"))
    for m in re.finditer(r"(FS-\d+-[A-Z])", sw01):
        u = m.group(1)
        tipe = u.rsplit("-", 1)[0]
        if u not in units:
            units[u] = tipe
            skids[tipe]["units"].append(u)
    # chemicals VD-06
    vd06 = U.xlsx_sheets(U.cari(seed, "VD-06_*.xlsx"))
    chemicals = {}
    for baris in vd06.values():
        for r in baris[1:]:
            if r and r[0] and str(r[0]).count("-") == 1 and str(r[0])[:2].isalpha():
                try:
                    chemicals[str(r[0])] = {
                        "name": str(r[1]), "role": _PERAN.get(str(r[2]), str(r[2])),
                        "species": str(r[3]) if r[3] else None,
                        "active_pct": float(r[4]),
                        "density_lb_per_gal": float(r[5]) if r[5] else 0.0,
                        "pack": str(r[6]), "pack_qty": float(r[7]), "unit": str(r[8]),
                        "usd": float(r[9]), "lead_days": int(r[10]),
                        "ph": float(r[11]) if r[11] else None,
                        "dose_gal_per_kgal": U.angka(str(r[12])) if r[12] else None}
                except (TypeError, ValueError):
                    continue
    # project
    spec = U.docx_teks(U.cari(seed, "23_25_16_*.docx"))
    pip = U.docx_teks(U.cari(seed, "23_21_16_*.docx"))
    rf31 = U.docx_teks(U.cari(seed, "correspondence/RFI-031_*.docx"))
    rough = {"CS": U.angka_pola(pip, r"Carbon steel, new\s+([\d.]+)"),
             "GALV": U.angka_pola(pip, r"Galvanized steel, new\s+([\d.]+)"),
             "CU": U.angka_pola(pip, r"Copper, drawn\s+([\d.]+)"),
             "HOSE": U.angka_pola(pip, r"flush hose\s+([\d.]+)")}
    ocr03 = _ocr_pdf(U.cari(seed, "SW-03_*RevB.pdf")) + _ocr_pdf(
        U.cari(seed, "site/SW-03_Sanitary_Sewer_Discharge_Authorization.pdf"))
    sewer = {"programme_cap_gal": U.angka_pola(rf31, r"caps the programme total at ([\d,]+) gallons"),
             "usd_per_kgal": 9.4, "haul_usd_per_kgal": U.angka_pola(rf31, r"\$([\d.]+) per 1,000 gallons"),
             "ph_lo": U.angka_pola(ocr03, r"pH\s+([\d.]+) to"), "ph_hi": U.angka_pola(ocr03, r"pH\s+[\d.]+ to ([\d.]+)"),
             "temp_max_f": U.angka_pola(ocr03, r"not to exceed\s+([\d]+)"),
             "molybdenum_mg_l": U.angka_pola(ocr03, r"Molybdenum, total\s+([\d.]+)"),
             "zinc_mg_l": U.angka_pola(ocr03, r"Zinc, total\s+([\d.]+)"),
             "copper_mg_l": U.angka_pola(ocr03, r"Copper, total\s+([\d.]+)")}
    if not ocr03:
        LAPORAN.append("SW-03: PDF gambar, OCR tidak tersedia di VM -> batas "
                       "sewer lokal kelas (c) kecuali cap (RFI-031) & tarif angkut")
    ocr02 = _ocr_pdf(U.cari(seed, "SW-02_*.pdf"))
    makeup = None
    if ocr02:
        makeup = {"ph": U.angka_pola(ocr02, r"pH \(units\)\s+([\d.]+)"),
                  "conductivity_us": U.angka_pola(ocr02, r"conductance[^\d]*([\d,]+)"),
                  "total_hardness_ppm": U.angka_pola(ocr02, r"Total hardness[^\d]*([\d,]+)"),
                  "chloride_ppm": U.angka_pola(ocr02, r"Chloride[^\d]*([\d,]+)"),
                  "sulfate_ppm": U.angka_pola(ocr02, r"Sulfate[^\d]*([\d,]+)"),
                  "iron_ppm": U.angka_pola(ocr02, r"Total iron[^\d]*([\d.]+)"),
                  "silica_ppm": U.angka_pola(ocr02, r"Silica[^\d]*([\d,]+)"),
                  "temp_f": U.angka_pola(ocr02, r"Temperature at sampling[^\d]*([\d]+)")}
        makeup["cl_plus_so4"] = (makeup["chloride_ppm"] or 0) + (makeup["sulfate_ppm"] or 0)
    else:
        LAPORAN.append("SW-02: PDF gambar, OCR tidak tersedia -> project.makeup "
                       "kelas (c); rinse_min_passes tidak dihitung")
    if makeup:
        from .. import pcwphys as P
        for c in circuits.values():
            if c["spent_conductivity_us"]:
                c["rinse_min_passes"] = P.rinse_passes(
                    c["spent_conductivity_us"], makeup["conductivity_us"],
                    c["eta"], std["rinse_cond_frac"])
    si04 = U.docx_teks(U.cari(seed, "SI-04_*.docx"))
    si05 = U.docx_teks(U.cari(seed, "SI-05_*.docx"))
    amendments = {
        "sewer": {"programme_cap_gal": 500000.0, "ref": "SW-03 Rev B cl.2"},
        "water_by_day": {"2": {"daily_allocation_gal": 31000.0, "ref": "SI-04 cl.1 (main flushing, 50 % allocation)"},
                         "3": {"daily_allocation_gal": 31000.0, "ref": "SI-04 cl.1 (main flushing, 50 % allocation)"},
                         "6": {"daily_allocation_gal": 0.0, "ref": "SI-04 cl.2 (main isolated for valve repair; tanker only)"}},
        "skid_availability": {"FS-1200-A": {"from_h": U.angka_pola(si05, r"delivered to the yard pad at hour ([\d.]+)"),
                                            "to_h": None,
                                            "ref": "SI-05 (VD-02 delivery delayed 2 days)"}}}
    if not re.search(r"31,000 gallons for the day", si04):
        LAPORAN.append("SI-04: angka alokasi amendemen tidak terverifikasi")
    project = {
        "name": "Tull Creek Data Hall - Process Cooling Water turnover",
        "hydro": {"factor": 1.5, "operating_psi": 85.0, "min_psi": 125.0, "hold_min": 120.0},
        "hose": {"FS-600": {"id_in": 4.026, "len_ft": 300.0, "rating_psi": 150.0},
                 "FS-1200": {"id_in": 7.981, "len_ft": 300.0, "rating_psi": 150.0}},
        "strainer": {"dp_ft_at_rated": 11.0, "rated_gpm": 600.0, "mesh": 40,
                     "opening_um": 380.0, "removal_milestone": "TM-4"},
        "water": {"daily_allocation_gal": 62000.0, "municipal_usd_per_kgal": 6.2,
                  "truck_max_gal_per_day": 30000.0, "truck_usd_per_kgal": 19.8},
        "crew_usd_per_shift": 820.0, "max_crews": 2, "shift_h": 12.0,
        "window_h": 47 * 24.0, "sewer": sewer, "makeup": makeup,
        "amendments": amendments, "aluminium_ph_max": 8.5,
        "initial_flush_passes_min": 1,
        "flush_stages": ["HYDRO", "INITIAL_FLUSH", "CHEM_CLEAN", "DRAIN_RINSE",
                         "PASSIVATE", "HOLD", "FINAL_FILL"],
        "skid_stages": ["INITIAL_FLUSH", "CHEM_CLEAN", "DRAIN_RINSE", "PASSIVATE", "FINAL_FILL"],
        "turnover_methods": ["RETAIN_AND_TOP_UP", "DRAIN_AND_REFILL"],
        "rho_lbm_ft3": 62.3, "nu_ft2_s": 1.08e-05, "water_temp_f": 68.0,
        "power": {c["location"]: c["power_kw_available"] for c in circuits.values() if c["location"]},
        "softener": None,      # kelas (c)
        # kelas (b): toleransi penilaian (parameter grader, dari instruction)
        "flow_tol": 0.02, "head_tol": 0.03, "volume_tol": 0.02,
        "duration_tol": 0.05, "dose_tol": 0.03}
    # Program nitrit gugur bila Cl+SO4 makeup melewati batas program
    # (UFC 6-2.2.2: maks 800 ppm untuk nitrite-azole). Makeup dari SW-02
    # (PDF gambar): hanya tersaring bila OCR berhasil membacanya.
    if makeup:
        cl = makeup["cl_plus_so4"]
        for c in circuits.values():
            c["admissible_programs"] = [
                p for p in c["admissible_programs"]
                if programs.get(p, {}).get("cl_so4_max") is None
                or cl <= programs[p]["cl_so4_max"]]
    else:
        LAPORAN.append("admissible_programs: saringan nitrit butuh makeup "
                       "SW-02 (OCR absen) -> tidak disaring (kelas c)")
    inst = {"circuits": circuits, "order": sorted(circuits), "skids": skids,
            "skid_units": units, "chemicals": chemicals, "programs": programs,
            "passivation_table": pasivasi,
            "passivation_for": {p: ("polysilicate" if p == "polysilicate-azole" else "molybdate")
                                for p in programs},
            "standards": std, "project": project, "roughness_ft": rough,
            "eta": {"manifold": 0.45, "single": 0.62},
            "spec_velocity_floor": {"general": 2.0, "hx": 4.0},
            "spent_conductivity": spent["spent_conductivity"],
            "spent_ph": spent["spent_ph"],
            "spent_copper_pipe": {"CL-100": 3.4, "CL-210": 1.6},
            "spent_zinc_galvanized": {"CL-100": 9.0, "CL-210": 5.5},
            "splits": {"dev": [], "heldout": []}}
    laporan = {"sumber": "environment tugas PCW", "catatan": list(LAPORAN),
               "kesenjangan": ["project.makeup bila OCR absen (kelas c)",
                               "project.softener (kelas c)",
                               "circuits[].design_temp_f (kelas c)",
                               "splits (kelas c)"]}
    return inst, laporan

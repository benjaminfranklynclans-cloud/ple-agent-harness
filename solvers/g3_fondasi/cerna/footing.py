"""Cerna folder tugas footing-settlement-verification -> dict masukan solver.

Sumber (berkas environment tugas SENDIRI, folder files/Birchwood/PackageA):
- jadwal footing, beban DL/LL, q_net terjadwal, q_allow 4.000 psf, elevasi
  & stratigrafi (grade El. 750,0; dasar footing El. 740,5; lempung
  El. 738,0-720,0; muka air El. 742,0; gamma 118/120/130 pcf):
  02_Structural/Calcs/CB-GEO-007_Settlement_BlockC.xlsx Sheet 2;
- parameter konsolidasi (Cc, Cr, e0, sigma'0, sigma'p, cv, H, drainase
  ganda): CB-GEO-007 Sheet 5, disilang laporan lab
  01_Geotech/Consolidation_Test_Data_D2435.xlsx sheet ringkasan
  "Summary — Design Params" (nilai desain resmi lab);
- settlement segera maksimum 0,90 in: CB-GEO-007 Sheet 3 (F-C6);
- toleransi settlement total 1,0 in: CB-GEO-007 Cover (kriteria layan);
- konflik elevasi: CB-GEO-007 Sheet 2 (underside El. 740,5) vs gambar
  S-201 Rev.4 Detail 3 (top of footing El. 748,0, tebal 2'-0",
  underside El. 746,0) — diparser dari PDF gambar; putusannya JATAH MODEL.

Kesenjangan jujur: cv desain — Sheet 5 CB-GEO-007 menulis 4,5e-4 cm2/s
(rata-rata spesimen B-06), sheet ringkasan lab menulis rentang 4-5e-4
dengan rata-rata silang 4,4e-4. Angka utama memakai 4,5e-4 (nilai yang
ditranskripsikan dokumen yang diverifikasi, CB-GEO-007) dan selisihnya
dicatat di keluaran sebagai `cv_silang_lab`.
"""
from __future__ import annotations

import re
from pathlib import Path

from . import dokumen as D


def _paket(akar: Path) -> Path:
    hits = [p for p in akar.rglob("CB-GEO-007_Settlement_BlockC.xlsx")]
    if not hits:
        raise FileNotFoundError("CB-GEO-007 tidak ditemukan")
    # .../PackageA/02_Structural/Calcs/CB-GEO-007....xlsx -> PackageA
    return hits[0].parents[2]


def _f(s) -> float:
    return float(str(s).replace(",", "").strip())


def cerna_footing(akar) -> dict:
    """Rakit dict masukan footing dari folder tugas (bentuk tasks-dev)."""
    akar = Path(akar)
    pkg = _paket(akar)
    geo7 = D.baca_xlsx(pkg / "02_Structural" / "Calcs" /
                       "CB-GEO-007_Settlement_BlockC.xlsx")
    s2 = geo7["Sheet 2 INPUT"]
    kv = {}
    for row in s2:
        if row[0] and row[5]:
            kv[str(row[0]).strip()] = str(row[5]).strip()
    def el(kunci):
        return _f(re.search(r"(\d[\d,]*\.?\d*)", kv[kunci]).group(1))
    jadwal = []
    for row in s2:
        if row[0] and re.fullmatch(r"F-C\d+", str(row[0]).strip()):
            b = _f(re.search(r"([\d.]+)", str(row[5])).group(1))
            jadwal.append({"mark": str(row[0]).strip(),
                           "DL_kips": float(row[2]), "LL_kips": float(row[3]),
                           "B_ft": b, "q_net_psf": float(row[6])})
    q_allow = None
    for row in s2:
        for sel in row:
            if sel and "allowable bearing pressure of" in str(sel):
                q_allow = _f(re.search(r"of ([\d,]+) psf", str(sel)).group(1))
    s5 = geo7["Sheet 5 Inputs"]
    par = {}
    for row in s5:
        if row[0] and row[2]:
            par[str(row[0]).strip()] = str(row[2])
    def ambil(nama, pola=r"(?<![A-Za-z0-9])(\d+\.\d+|\d+)"):
        for k, v in par.items():
            if nama.lower() in k.lower():
                m = re.search(pola, v.replace(",", ""))
                if m:
                    return float(m.group(1))
        return None
    konsol = {"Cc": ambil("Compression index"),
              "Cr": ambil("Recompression index"),
              "e0": ambil("Initial void ratio"),
              "sigma0_psf": ambil("effective overburden"),
              "sigma_p_psf": ambil("Preconsolidation"),
              "dsigma_psf": ambil("Stress increase"),
              "H_ft": ambil("Thickness of Stratum 2"),
              "cv_cm2_s": 4.5e-4}
    m = re.search(r"([\d.]+) × 10⁻⁴", par.get(
        "Coefficient of consolidation (virgin range, avg.)", ""))
    if m:
        konsol["cv_cm2_s"] = float(m.group(1)) * 1e-4
    konsol["drainase_ganda"] = any(
        "Double drainage" in str(v) for v in par.values())
    # silang lab D2435: sheet ringkasan nilai desain
    lab = D.baca_xlsx(pkg / "01_Geotech" / "Consolidation_Test_Data_D2435.xlsx")
    ringkasan = next(v for k, v in lab.items() if k.startswith("Summary"))
    lab_desain = {}
    for row in ringkasan:
        if row[0] and isinstance(row[1], (int, float)):
            lab_desain[str(row[0])] = float(row[1])
    cv_silang = None
    for row in ringkasan:
        if row[0] and "c_v (cm²/s, virgin, mean)" in str(row[0]):
            mm = re.search(r"([\d.]+) × 10⁻⁴", str(row[3] or ""))
            if mm:
                cv_silang = float(mm.group(1)) * 1e-4
    # settlement segera maksimum dari Sheet 3
    s3 = geo7["Sheet 3 Schmertmann"]
    segera = {}
    for row in s3:
        if row[0] and re.fullmatch(r"F-C\d+", str(row[0]).strip()) \
                and isinstance(row[6], (int, float)):
            segera[str(row[0]).strip()] = float(row[6])
    # toleransi dari Cover
    cover = geo7["Cover"]
    tol = None
    for row in cover:
        if row[0] and "Maximum total settlement" in str(row[0]):
            tol = _f(re.search(r"([\d.]+)", str(row[1])).group(1))
    # konflik elevasi dari gambar S-201 Rev.4
    s201 = D.teks_pdf(pkg / "02_Structural" / "Drawings" /
                      "S-201_Foundation_Sections_Details_Rev4.pdf")
    top = D.angka(r"Top of footing[\s.]*El\. ([\d.]+)", s201)
    under = D.angka(r"Underside of footing[\s.]*El\. ([\d.]+)", s201)
    el_a = el("Underside of footing (design)")
    return {
        "jadwal": jadwal, "q_allow_psf": q_allow,
        "konsolidasi": konsol, "cv_silang_lab_cm2_s": cv_silang,
        "segera_in": segera, "segera_maks_in": max(segera.values()),
        "toleransi_total_in": tol,
        "stratigrafi": {
            "grade_ft": el("Existing grade at Block C"),
            "muka_air_ft": el("Water table (long-term)"),
            "atas_lempung_ft": el("Top of Stratum 2 (CL clay)"),
            "bawah_lempung_ft": el("Bottom of Stratum 2 "
                                    "(top of Stratum 3 SW-GW)"),
            "tengah_lempung_ft": (el("Top of Stratum 2 (CL clay)") +
                                  el("Bottom of Stratum 2 "
                                     "(top of Stratum 3 SW-GW)")) / 2.0,
            "gamma_pcf": [118.0, 120.0, 130.0]},
        "konflik_elevasi": {
            "elevasi_a_cb_geo_007_ft": el_a,
            "elevasi_b_s201_top_ft": top,
            "elevasi_b_s201_underside_ft": under,
            "selisih_ft": abs(under - el_a) if under else None,
            "status": "KONFLIK_ELEVASI_BELUM_TERSELESAI — JATAH MODEL"},
        "lab_desain_silang": lab_desain}

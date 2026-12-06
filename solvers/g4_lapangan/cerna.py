"""Parser masukan G4 dari berkas mentah tugas (pola cerna gelombang 3).

PDF dua jalur: pypdf dulu, pdfplumber sebagai cadangan bila teks kosong.
XLSX lewat openpyxl. Parser mengekstrak ANGKA MASUKAN dari dokumen sumber
(laporan lab, laporan lapangan, submittal, rencana, studi) — tidak pernah
menanam angka acuan/grader sebagai masukan; acuan hanya hidup di berkas tes.

JATAH MODEL: parser tidak menilai dokumen mana yang berlaku; ia mengekstrak
semua kandidat beserta label sumbernya, dan modul hitung menerapkan gerbang
izin aturan (kesesuaian material/metode) secara eksplisit.
"""
from __future__ import annotations

import re
from pathlib import Path


def teks_pdf(path) -> str:
    """Teks PDF dua jalur: pypdf -> pdfplumber bila hasil kosong/pendek."""
    path = str(path)
    teks = ""
    try:
        from pypdf import PdfReader
        teks = "\n".join((p.extract_text() or "") for p in PdfReader(path).pages)
    except Exception:
        teks = ""
    if len(teks.strip()) < 200:
        try:
            import pdfplumber
            with pdfplumber.open(path) as pdf:
                teks2 = "\n".join((p.extract_text() or "") for p in pdf.pages)
            if len(teks2) > len(teks):
                teks = teks2
        except Exception:
            pass
    return teks


def cari_pola(teks: str, pola: str, grup: int = 1, default=None):
    """Ambil float pertama yang cocok dengan regex `pola` (koma ribuan dibuang)."""
    m = re.search(pola, teks)
    if not m:
        return default
    return float(m.group(grup).replace(",", ""))


def baca_xlsx(path):
    """Baca workbook XLSX -> dict {nama_sheet: list baris tuple}."""
    import openpyxl
    wb = openpyxl.load_workbook(str(path), data_only=True)
    return {ws.title: [tuple(r) for r in ws.iter_rows(values_only=True)]
            for ws in wb}


def cari_folder_tugas(root, id_tugas: str) -> Path:
    """Folder environment/files sebuah tugas di cermin tasks-dev lokal."""
    return Path(root) / "tasks-dev" / "tasks" / id_tugas / "environment" / "files"


# ------------------------------------------------------- shoring/spillway
# Cerna gelombang 16: folder tugas -> parameter solver shoring & spillway.
# Semua angka ditarik dari DOKUMEN TUGAS SENDIRI (submittal Rev.1, suplemen
# Rev.2, GIR, gambar S-101/S-201, lembar C-6/C-9, studi master) — tidak
# pernah dari criteria.json grader. `acuan_tertulis` = angka yang tertulis
# di dokumen, dipakai adapter untuk cek silang lawan keluaran mesin.
# Hilang/tak cocok -> ValueError (adapter gagal keras, presolve fallback),
# bukan default diam-diam.

def _cari_berkas(akar, nama: str) -> Path:
    """Satu berkas berdasarkan nama di environment/files|tools/files."""
    akar = Path(akar)
    for base in (akar / "environment" / "files",
                 akar / "environment" / "tools" / "files"):
        if base.is_dir():
            hits = [p for p in base.rglob(nama) if p.is_file()]
            if hits:
                return sorted(hits)[0]
    raise FileNotFoundError(f"berkas {nama} tidak ditemukan di {akar}")


def _angka(s: str) -> float:
    return float(str(s).replace(",", "").replace("′", "").strip())


def _normal(teks: str) -> str:
    """Ratakan spasi/baris supaya regex tahan terhadap bungkus baris PDF."""
    return re.sub(r"\s+", " ", teks)


def _wajib(pola: str, teks: str, nama: str, grup=1):
    m = re.search(pola, teks)
    if not m:
        raise ValueError(f"cerna: pola {nama} tidak ketemu ({pola})")
    return _angka(m.group(grup))


def _baris_angka(teks: str, fragmen: str) -> list[float]:
    for baris in teks.splitlines():
        if fragmen in baris:
            return [float(x.replace(",", ""))
                    for x in re.findall(r"[\d,]+\.?\d*", baris)]
    raise ValueError(f"cerna: baris '{fragmen}' tidak ketemu")


def cerna_shoring(akar) -> dict:
    """Parameter solver shoring + acuan tertulis dari dokumen tugas."""
    akar = Path(akar)
    rev1_raw = teks_pdf(_cari_berkas(
        akar, "Submittal_31-SH-B_Shoring_Calculations_Rev1.pdf"))
    rev1 = _normal(rev1_raw)
    rev2 = _normal(teks_pdf(_cari_berkas(
        akar, "Kesterline_31-SH-B_Rev2_Supplement_KE-L-2026-0713.pdf")))
    gir = _normal(teks_pdf(_cari_berkas(
        akar, "Geotechnical_Investigation_Report_PkgA_Rev2.pdf")))
    s201 = teks_pdf(_cari_berkas(akar, "S-201_Foundation_Sections_Details_Rev4.pdf"))
    # --- Rev.1 §3.2: tabel properti tanah (gamma, phi, Ka, su) ---
    f_fill = _baris_angka(rev1_raw, "Engineered Fill (SP-SM)")
    f_clay = _baris_angka(rev1_raw, "long-term drained")
    f_su = _baris_angka(rev1_raw, "short-term undrained")
    gamma1, phi1, ka1 = f_fill[0], f_fill[1], f_fill[3]
    gamma2, phi2, ka2 = f_clay[0], f_clay[1], f_clay[3]
    su_desain = f_su[-1]
    # --- batas strata (silang Rev.1 §3.1 lawan R2.3) ---
    m = re.search(r"Compressible Clay Aquitard El\. ([\d.]+) to El\. ([\d.]+)",
                  rev1)
    if not m:
        raise ValueError("cerna: batas strata clay Rev.1 §3.1 tidak ketemu")
    el_atas_clay, el_bawah_clay = _angka(m.group(1)), _angka(m.group(2))
    m2 = re.search(r"118 pcf for the upper granular fill from El\. ([\d.]+) "
                   r"to El\. ([\d.]+)", rev2)
    if not m2 or (_angka(m2.group(1)), _angka(m2.group(2))) != (750.0, el_atas_clay):
        raise ValueError("cerna: batas strata fill R2.3 tidak cocok Rev.1 §3.1")
    # --- Rev.1 §4.1: surcharge ---
    q_psf = _wajib(r"Total design surcharge q = ([\d.]+) psf", rev1, "surcharge")
    # --- Rev.2 R2.1: geometri + muka air + kepala ---
    elev_atas = _wajib(r"ground surface at El\. ([\d.]+), final excavation "
                       r"subgrade at El\. ([\d.]+)", rev2, "permukaan", grup=1)
    elev_subgrade = _wajib(r"ground surface at El\. ([\d.]+), final excavation "
                           r"subgrade at El\. ([\d.]+)", rev2, "subgrade", grup=2)
    elev_air = _wajib(r"Design Phreatic Water Table Behind Wall: El\. ([\d.]+)",
                      rev2, "muka air")
    elev_akuifer = _wajib(r"aquifer is located at El\. ([\d.]+)", rev2, "akuifer")
    kepala_awal = _wajib(r"initial unpumped confined piezometric head at El\. "
                         r"([\d.]+)", rev2, "kepala awal")
    kepala_pompa = _wajib(r"hold the confined piezometric head at or below El\. "
                          r"([\d.]+)", rev2, "kepala terpompa")
    kepala_pemicu = _wajib(r"read above El\. ([\d.]+)", rev2, "kepala pemicu")
    tahan_bawah = _wajib(r"before excavating below El\. ([\d.]+)", rev2, "tahan bawah")
    drawdown = _wajib(r"planned drawdown of the confined head is [\d.]+ . [\d.]+ "
                      r"= ([\d.]+) ft", rev2, "drawdown")
    # --- Rev.2 R2.2: sumbat heave ---
    m = re.search(r"([\d.]+) ft clay plug at saturated unit weight[^=]*= (\d+) pcf",
                  rev2)
    if not m:
        raise ValueError("cerna: sumbat heave R2.2 tidak ketemu")
    tebal_sumbat, gamma_sumbat = _angka(m.group(1)), _angka(m.group(2))
    # --- GIR §6.3: rentang su lab UU ---
    m = re.search(r"Su = ([\d,]+) to ([\d,]+) psf", gir)
    if not m:
        raise ValueError("cerna: rentang su GIR §6.3 tidak ketemu")
    su_lab = (_angka(m.group(1)), _angka(m.group(2)))
    # --- Rev.2 R2.3 Tabel 2: beban + momen tertulis (cek silang mesin) ---
    m = re.search(r"\(Psoil\) ([\d,]+\.?\d*) lb/ft [\d.]+ ft \(effective resultant\) "
                  r"([\d,]+) ft-lb/ft", rev2)
    if not m:
        raise ValueError("cerna: Tabel 2 R2.3 (Psoil) tidak ketemu")
    beban_tanah_q, momen_tanah = _angka(m.group(1)), _angka(m.group(2))
    m = re.search(r"Hydrostatic Water Pressure, El\. [\d.]+ to El\. [\d.]+ \(Pw =.*?\) "
                  r"([\d,]+\.?\d*) lb/ft [\d.]+ ft \(at El\. [\d.]+\) ([\d,]+) ft-lb/ft",
                  rev2)
    if not m:
        raise ValueError("cerna: Tabel 2 R2.3 (hidrostatik) tidak ketemu")
    beban_hidro, momen_hidro = _angka(m.group(1)), _angka(m.group(2))
    m = re.search(r"Total Horizontal Driving Load & Moment Above Subgrade "
                  r"([\d,]+) lb/ft . ([\d,]+) ft-lb/ft", rev2)
    if not m:
        raise ValueError("cerna: Tabel 2 R2.3 (total) tidak ketemu")
    beban_total, momen_dorong = _angka(m.group(1)), _angka(m.group(2))
    sigma_v0 = _wajib(r"1,440 = ([\d,]+) psf", rev2, "sigma_v0")
    # --- Rev.2 R2.4/R2.5/R2.6: acuan tertulis turunan desain ---
    d_toe = _wajib(r"embedded a depth of D = ([\d.]+) ft", rev2, "D toe")
    pp = _wajib(r"= ([\d,]+) lb/ft acting at mid-embedment", rev2, "Pp")
    mr = _wajib(r"MR = [\d,]+ lb/ft . [\d.]+ ft = ([\d,]+) ft-lb/ft", rev2, "MR")
    th = _wajib(r"Th = [\d,]+ . [\d,]+ = ([\d,]+) lb/ft", rev2, "Th")
    t_kips = _wajib(r"([\d,]+) lb = ([\d.]+) kips", rev2, "T kips", grup=2)
    qult = _wajib(r"Qult = .*? = ([\d,]+) lb = [\d.]+ kips", rev2, "Qult")
    mallow = _wajib(r"/ 12 = ([\d.]+) kip-ft/ft", rev2, "Mallow")
    mmax = _wajib(r"maximum flexural demand of ([\d.]+) kip-ft/ft", rev2, "Mmax")
    elev_angkur = _wajib(r"at waler elevation El\. ([\d.]+)", rev2, "angkur")
    sudut = _wajib(r"inclination of (\d+)\D*below horizontal", rev2, "sudut")
    jarak = _wajib(r"spaced horizontally at ([\d.]+) ft centres", rev2, "jarak")
    m = re.search(r"(\d+) ft free length and a (\d+) ft bond length", rev2)
    if not m:
        raise ValueError("cerna: panjang free/bond R2.5 tidak ketemu")
    free_ft, bond_ft = _angka(m.group(1)), _angka(m.group(2))
    d_bond = _wajib(r"([\d.]+)-in nominal diameter drill hole", rev2, "d bond")
    tau_bond = _wajib(r"design bond stress of ([\d.]+) psi", rev2, "tau bond")
    fb = _wajib(r"Fb = 0\.60 Fy = ([\d.]+) ksi", rev2, "Fb")
    sx = _wajib(r"Sx = ([\d.]+) in3/ft", rev2, "Sx")
    # --- S-201 Rev.4: geometri TERCATAT (mat, podium, pile cap) ---
    mat_atas = _angka(_baris_angka(s201, "Top of mat")[-1])
    mat_bawah = _angka(_baris_angka(s201, "Underside of mat")[-1])
    podium = _wajib(r"underside of podium slab at El\. ([\d.]+)", _normal(s201),
                    "podium soffit")
    pilecap_bawah = _angka(_baris_angka(s201, "Underside of pile cap")[-1])
    parameter = {
        "elev_permukaan_ft": elev_atas, "elev_subgrade_ft": elev_subgrade,
        "elev_air_ft": elev_air, "elev_atas_akuifer_ft": elev_akuifer,
        "lapisan": [{"dari_ft": elev_atas, "ke_ft": el_atas_clay,
                     "gamma_pcf": gamma1, "phi_deg": phi1},
                    {"dari_ft": el_atas_clay, "ke_ft": elev_subgrade,
                     "gamma_pcf": gamma2, "phi_deg": phi2}],
        "q_psf": q_psf, "kepala_awal_ft": kepala_awal,
        "kepala_terpompa_ft": kepala_pompa, "kepala_pemicu_ft": kepala_pemicu,
        "tahan_bawah_el_ft": tahan_bawah, "drawdown_ft": drawdown,
        "tebal_sumbat_ft": tebal_sumbat, "gamma_sumbat_pcf": gamma_sumbat,
        "su_desain_psf": su_desain, "su_lab_psf": list(su_lab),
        "d_toe_ft": d_toe, "elev_angkur_ft": elev_angkur,
        "sudut_angkur_deg": sudut, "jarak_angkur_ft": jarak,
        "free_ft": free_ft, "bond_ft": bond_ft, "d_bond_in": d_bond,
        "tau_bond_psi": tau_bond, "fb_ksi": fb, "sx_in3_ft": sx,
        "mmax_kipft_ft": mmax, "momen_dorong_ftlb_ft": momen_dorong,
        "elev_mat_atas_ft": mat_atas, "elev_mat_bawah_ft": mat_bawah,
        "elev_podium_soffit_ft": podium,
        "elev_pilecap_bawah_ft": pilecap_bawah,
    }
    acuan = {"ka_fill": ka1, "ka_clay": ka2, "beban_tanah_surcharge_lb_ft": beban_tanah_q,
             "beban_hidrostatik_lb_ft": beban_hidro, "beban_total_lb_ft": beban_total,
             "momen_tanah_ftlb_ft": momen_tanah, "momen_hidrostatik_ftlb_ft": momen_hidro,
             "sigma_v0_psf": sigma_v0, "pp_lb_ft": pp, "mr_ftlb_ft": mr,
             "th_lb_ft": th, "t_kips": t_kips, "qult_lb": qult,
             "mallow_kipft_ft": mallow}
    sumber = {"rev1": "Submittal_31-SH-B_Shoring_Calculations_Rev1.pdf §3.1/§3.2/§4.1",
              "rev2": "Kesterline_31-SH-B_Rev2_Supplement_KE-L-2026-0713.pdf R2.1–R2.7",
              "gir": "Geotechnical_Investigation_Report_PkgA_Rev2.pdf §6.3",
              "s201": "S-201_Foundation_Sections_Details_Rev4.pdf"}
    return {"parameter": parameter, "acuan_tertulis": acuan, "sumber": sumber}


def _tabel_storage_c9(path_pdf) -> list:
    """Tabel Storage Summary C-9 -> [(elev, area_sf, incr_acft|None, kumul_acft)].

    Utama: pdfplumber (tabel vektor bersih). Cadangan: regex atas teks pypdf
    di wilayah tabel (diapit header & 'Phase 3 detention allocation').
    """
    try:
        import pdfplumber
        with pdfplumber.open(str(path_pdf)) as pdf:
            for pg in pdf.pages:
                if "Storage Summary Table" not in (pg.extract_text() or ""):
                    continue
                for tab in pg.extract_tables():
                    if not tab or "Contour Area" not in str(tab[0]):
                        continue
                    baris = []
                    for r in tab[1:]:
                        sel = re.sub(r"\s+", " ", r[0])
                        # sel desimal terbelah baris ("2,857. 91") -> gabung
                        sel = re.sub(r"(\d,\d{3}\.)\s*(\d+)", r"\1\2", sel)
                        ang = re.findall(r"[\d,]+\.\d+", sel)
                        if len(ang) < 1:
                            continue
                        elev = _angka(ang[0])
                        area = _angka(re.findall(r"[\d,]+", r[1])[0])
                        incr = None if (r[2] or "").strip() in ("—", "-", "") else \
                            _angka(re.findall(r"[\d.]+", r[2])[0])
                        kumul = _angka(re.findall(r"[\d.]+", r[3])[0])
                        baris.append((elev, area, incr, kumul))
                    if len(baris) == 10 and baris[0][0] == 2851.0 and \
                            baris[-1][3] == 8.02:
                        return baris
    except Exception:
        pass
    teks = teks_pdf(path_pdf)
    awal = teks.find("Cumulative Storage (ac-ft)")
    akhir = teks.find("Phase 3 detention allocation", awal)
    if awal < 0 or akhir < 0:
        raise ValueError("cerna: wilayah tabel Storage Summary C-9 tidak ketemu")
    wilayah = _normal(teks[awal:akhir])
    # urutan token per baris: elev area incr kumul (incr pertama '—')
    token = re.findall(r"2,8\d\d\.\s*\d\d|[\d,]+\.\d+|[\d,]+|—", wilayah)
    baris, i = [], 0
    while i + 3 < len(token):
        if not re.match(r"2,8\d\d\.", token[i]):
            i += 1
            continue
        elev = _angka(token[i].replace(" ", ""))
        area = _angka(token[i + 1])
        incr = None if token[i + 2] == "—" else _angka(token[i + 2])
        kumul = _angka(token[i + 3])
        baris.append((elev, area, incr, kumul))
        i += 4
    if len(baris) != 10 or baris[0][0] != 2851.0 or baris[-1][3] != 8.02:
        raise ValueError(f"cerna: tabel Storage Summary C-9 cadangan gagal "
                         f"({len(baris)} baris)")
    return baris


def _tabel_d2(teks_mds: str) -> list:
    """Tabel D-2 studi master -> [(elev, storage_acft, outflow_cfs|None)]."""
    awal = teks_mds.find("D-2. Phase 3 Basin")
    akhir = teks_mds.find("APPENDIX E", awal)
    if awal < 0 or akhir < 0:
        raise ValueError("cerna: wilayah Tabel D-2 tidak ketemu")
    baris = []
    for line in teks_mds[awal:akhir].splitlines():
        m = re.match(r"\s*2,(\d{3})\.(\d{2})\s+([\d.]+)\s+([\d.]+|—)\s*(.*)$", line)
        if m:
            baris.append((_angka(f"2{m.group(1)}.{m.group(2)}"),
                          _angka(m.group(3)),
                          None if m.group(4) == "—" else _angka(m.group(4))))
    if len(baris) != 7 or baris[0][0] != 2851.0:
        raise ValueError(f"cerna: Tabel D-2 gagal ({len(baris)} baris)")
    return baris


def cerna_spillway(akar) -> dict:
    """Parameter solver spillway + acuan tertulis dari lembar C-6/C-9 & MDS."""
    akar = Path(akar)
    plans = _normal(teks_pdf(_cari_berkas(
        akar, "DSR_Ph3_Improvement_Plans_C1-C9.pdf")))
    mds = teks_pdf(_cari_berkas(akar, "DSR_Master_Drainage_Study.pdf"))
    berm = _wajib(r"Top of berm elevation: ([\d,]+\.?\d+)", plans, "berm")
    wse = _wajib(r"100-year water surface elevation: ([\d,]+\.?\d+)", plans, "WSE")
    dasar = _wajib(r"Basin bottom elevation: ([\d,]+\.?\d+)", plans, "dasar")
    crest = _wajib(r"weir crest elevation ([\d,]+\.?\d+)", plans, "crest")
    panjang = _wajib(r"Weir length: ([\d.]+)", plans, "panjang weir")
    d50 = _wajib(r"D50 = (\d+)", plans, "D50 apron")
    atas_detail = _wajib(r"Weir crest elevation .*?\(([\d.]+). above "
                         r"100-year water surface\)", plans, "crest di atas WSE (detail)")
    atas_notes = _wajib(r"Emergency spillway crest set at .*?, ([\d.]+). "
                        r"above the 100-year water surface", plans, "crest di atas WSE (notes)")
    bawah_berm = _wajib(r"([\d.]+). below the top of berm", plans, "crest di bawah berm")
    c9 = _tabel_storage_c9(_cari_berkas(
        akar, "DSR_Ph3_Improvement_Plans_C1-C9.pdf"))
    d2 = _tabel_d2(mds)
    outflow_crest = next(q for e, s, q in d2 if e == crest)
    outflow_wse = next(q for e, s, q in d2 if e == wse)
    parameter = {
        "elev_crest_ft": crest, "elev_wse_ft": wse, "elev_berm_ft": berm,
        "elev_dasar_ft": dasar, "panjang_weir_ft": panjang,
        "apron_d50_in": d50, "crest_di_atas_wse_detail_ft": atas_detail,
        "crest_di_atas_wse_notes_ft": atas_notes,
        "crest_di_bawah_berm_notes_ft": bawah_berm,
        "tabel_c9": [[e, a, i, k] for e, a, i, k in c9],
        "tabel_d2": [[e, s, q] for e, s, q in d2],
    }
    acuan = {"outflow_crest_cfs": outflow_crest, "outflow_wse_cfs": outflow_wse,
             "storage_crest_acft": next(s for e, s, q in d2 if e == crest),
             "storage_wse_acft": next(s for e, s, q in d2 if e == wse)}
    sumber = {"plans": "DSR_Ph3_Improvement_Plans_C1-C9.pdf (C-6, C-9)",
              "mds": "DSR_Master_Drainage_Study.pdf App. D Tabel D-2"}
    return {"parameter": parameter, "acuan_tertulis": acuan, "sumber": sumber}

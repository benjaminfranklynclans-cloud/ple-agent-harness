"""Adapter per golongan: folder tugas (bentuk tasks-dev) -> deliverable.

Setiap adapter memanggil solver yang ADA di `solvers/` apa adanya (tidak
menulis ulang hitungan) dan mengembalikan dict:
  {berkas: [(jalur_runtime, Path_sumber_lokal)], angka_kunci: {...},
   gerbang_izin: [...], status: "tertulis"|"sebagian", galat: str|None}

Adapter yang API solver-nya tidak berbentuk folder->deliverable TIDAK
didaftarkan di sini; alasannya tercatat di peta.py (adapter=None).
"""
from __future__ import annotations

import json
import re
import tempfile
import zipfile
from pathlib import Path

# Kendala keras terkompilasi per golongan (dari taksonomi: jebakan per bidang).
GERBANG: dict[str, list[str]] = {
    "G1": ["dokumen SUPERSEDED/CANCELLED tidak boleh dikutip sebagai nilai berlaku",
           "normal dinding E2 mengikuti data penilai (pola Cp), bukan geometri dokumen",
           "satuan imperial penuh: kip/ft/in/psf/plf; jangan konversi diam-diam ke SI"],
    "G2": ["register mengutip dokumen SUPERSEDED/CANCELLED = gugur sekeluarga",
           "keputusan markup & konflik standar adalah jatah model, bukan mesin"],
    "G3": ["psf vs ksf beda x1000", "top vs underside of footing harus dibedakan"],
    "G4": ["acuan lab != material terpasang (ASTM D1557 != D698)",
           "angka antara spillway tidak boleh dibulatkan"],
    "G5": ["aturan ceiling/satuan kontrak mengikat (bond dibulatkan ke ratusan ribu)",
           "sel 'TBD' = paket 0"],
    "G6": ["satuan SI murni (m, m2, dB); akustik log10",
           "retensi di bawah grade (konvensi tinggi kontrak IFC)"],
    "G8": ["akar-3 fasa-vs-line (480Y/277, 208Y/120, 13,8 kV)",
           "design current != VD current; VD adalah anggaran rantai kumulatif"],
    "G9": ["kuantitas BOM toleransi 0; sensus simbol hanya dari legenda E-001"],
    "G10": ["angka resmi-tampak DILARANG dikutip: peta hosting 4,9 MW, minimum malam 1.100 kW, angka studi interim, permit != final approval",
            "studi jaringan sengaja di luar rekaman: kapasitas feeder wajib ditahan"],
    "G11": ["clash > 2 mm = skor 0 (gerbang all-or-nothing)",
            "proyek mm, translasi penempatan IFC dalam meter",
            "solution.py harus mandiri: tanpa membaca berkas masukan"],
    "G12": ["dokumen SUPERSEDED/CANCELLED dibuang sebelum hitungan (register)",
            "fisika grader memakai degC/Pa di tengah proyek degF/gpm; selisih suhu JANGAN dioffset; psig = gauge"],
    "G13": ["blok penilaian bawaan berkas tidak dipercaya; hitung ulang dari data mentah",
            "presisi tampilan dinilai (4 desimal write interval LES; 1 desimal limit validasi api)"],
}


def _seed_dir(akar: Path, seed: str | None) -> Path | None:
    if not seed:
        return None
    for base in ("filesystem", "files"):
        p = akar / "environment" / base / seed
        if p.is_dir():
            return p
    hits = [p for p in (akar / "environment").rglob(seed) if p.is_dir()]
    return hits[0] if hits else None


def _zip_dari(tmp: Path, nama: str, anggota: dict[str, str | bytes]) -> Path:
    zp = tmp / nama
    with zipfile.ZipFile(zp, "w", zipfile.ZIP_DEFLATED) as z:
        for arc, isi in anggota.items():
            z.writestr(arc, isi)
    return zp


def _md_angka(judul: str, angka: dict) -> str:
    baris = [f"# {judul}", ""]
    for k, v in angka.items():
        baris.append(f"- {k}: {v}")
    return "\n".join(baris) + "\n"


# ---------------------------------------------------------------- G11 penuh
def adapter_g11(ctx) -> dict:
    from solvers.g11_routing.cerna import rakit
    from solvers.g11_routing.pembangkit import bangun_solution
    akar, seed, tmp = ctx["akar"], ctx["info"]["seed"], ctx["tmp"]
    sd = _seed_dir(akar, seed)
    if sd is None:
        raise FileNotFoundError(f"folder seed {seed} tidak ditemukan")
    dir_input = sd / "input"
    data, laporan_parse = rakit.parse(dir_input)
    path_json = tmp / "data-cerna.json"
    path_json.write_text(json.dumps(data), encoding="utf-8")
    solusi = tmp / "solution.py"
    lap = bangun_solution(path_json, solusi)
    angka = {
        "panjang_total_mm": lap.get("panjang_total_mm"),
        "lolos_verifikasi_router": lap.get("lolos"),
        "jumlah_segmen_rute": lap.get("n_segmen"),
        "jumlah_elemen_latar": lap.get("n_latar"),
        "jumlah_bentrok": len(lap.get("bentrok", [])),
        "jumlah_pelanggaran": len(lap.get("pelanggaran", [])),
    }
    rt = ctx["info"]["deliverable"][0]
    return {"berkas": [(rt, solusi)], "angka_kunci": angka,
            "gerbang_izin": GERBANG["G11"], "status": "tertulis", "galat": None}


# ----------------------------------------------------------------- G6 penuh
def adapter_g6(ctx) -> dict:
    from solvers.g6_ifc import masukan, tata_letak, tulis_ifc
    akar, seed, tmp = ctx["akar"], ctx["info"]["seed"], ctx["tmp"]
    sd = _seed_dir(akar, seed)
    if sd is None:
        raise FileNotFoundError(f"folder seed {seed} tidak ditemukan")
    m = masukan.baca(sd)
    tl = tata_letak.bangun(m)
    cek = tata_letak.periksa(tl, m)
    tujuan = tmp / "model.ifc"
    tulis_ifc.tulis(tl, m, tujuan)
    angka = {k: v for k, v in (cek or {}).items()
             if isinstance(v, (int, float, str, bool))}
    angka.setdefault("setback_m", m.batas.setback_m)
    angka.setdefault("bising_maks_db", m.batas.bising_maks_db)
    rt = ctx["info"]["deliverable"][0]
    return {"berkas": [(rt, tujuan)], "angka_kunci": angka,
            "gerbang_izin": GERBANG["G6"], "status": "tertulis", "galat": None}


# ------------------------------------------------------------- G1 sebagian
def adapter_g1(ctx) -> dict:
    """Cerna folder mentah -> dict T (rakit solver), hitung angka kepala,
    tulis submission.zip SEBAGIAN: design_basis.md + hasil_hitung.json.

    Hambatan persis: grader menuntut paket persis (mis. angin: lateral_
    schedule.xlsx 8 sheet + diaphragm_plan.dxf + constraint_register.xlsx +
    calculations.pdf) dan konfigurasi grader (split skenario + pilihan deck/
    chord dari bound.json tests/) — solver tidak punya pembangun paket itu;
    angka kepala di bawah ini murni keluaran cerna+mesin solver.
    """
    import solvers.g1_diaphragm.cerna.rakit as rakit
    from solvers.g1_diaphragm import roof as R, seismic as S, wind as W
    akar, seed, tmp, tid = ctx["akar"], ctx["info"]["seed"], ctx["tmp"], ctx["tugas_id"]
    sd = _seed_dir(akar, seed)
    if sd is None:
        raise FileNotFoundError(f"folder seed {seed} tidak ditemukan")
    # rakit membaca lewat TASKS/<id>/environment/filesystem/<seed>: buat
    # struktur bayangan berisi symlink ke folder tugas sasaran.
    bayang = tmp / "tasks" / tid / "environment" / "filesystem"
    bayang.mkdir(parents=True)
    (bayang / seed).symlink_to(sd, target_is_directory=True)
    rakit.TASKS = tmp / "tasks"
    angka: dict = {}
    if tid == "wind-diaphragm-shear":
        T, lap = rakit.rakit_wind()
        angka = {"Ke": W.ke_factor(T),
                 "q_h_psf": float(W.q_at(T, T["geometry"]["roof_z"])),
                 "jumlah_pier": len(W.piers(T)),
                 "konflik_data_vs_dokumen": len(lap.get("konflik", []))}
    elif tid == "seismic-diaphragm-shear":
        T, lap = rakit.rakit_seismic()
        cs = S.cs_elf(T, "special_precast")
        angka = {"Cs": cs.get("cs"), "c_dia": cs.get("c_dia"),
                 "V_kip": (cs.get("cs") or 0) * T.get("W_base", 0),
                 "tinggi_tributari_dinding_ft": S.wall_trib_height_ft(T),
                 "konflik_data_vs_dokumen": len(lap.get("konflik", []))}
    else:  # roof-deck-design
        T, lap = rakit.rakit_roof()
        fp, w = R.seismic_diaphragm_force_kip(T)
        angka = {"bobot_seismik_psf": R.seismic_weight_psf(T),
                 "gaya_diafragma_seismik_kip": fp, "W_kip": w,
                 "konflik_data_vs_dokumen": len(lap.get("konflik", []))}
    zp = _zip_dari(tmp, "submission.zip", {
        "design_basis.md": _md_angka(f"Design basis {tid} (solver G1)", angka),
        "hasil_hitung.json": json.dumps(angka, indent=1),
    })
    rt = ctx["info"]["deliverable"][0]
    return {"berkas": [(rt, zp)], "angka_kunci": angka,
            "gerbang_izin": GERBANG["G1"], "status": "sebagian",
            "galat": "paket grader persis (xlsx/dxf/pdf per submission.py) tidak "
                     "dibangun solver; zip hanya memuat angka kepala solver"}


# ------------------------------------------------------------- G2 sebagian
def adapter_g2(ctx) -> dict:
    from solvers.g2_eor.kerangka import bangun_kerangka
    akar, seed, tmp = ctx["akar"], ctx["info"]["seed"], ctx["tmp"]
    sd = _seed_dir(akar, seed)
    if sd is None:
        raise FileNotFoundError(f"folder seed {seed} tidak ditemukan")
    proyek = sd / "project" if (sd / "project").is_dir() else sd
    hasil = bangun_kerangka(proyek)
    zp = _zip_dari(tmp, "submission.zip", hasil["files"])
    rt = ctx["info"]["deliverable"][0]
    return {"berkas": [(rt, zp)], "angka_kunci": hasil["angka"],
            "gerbang_izin": GERBANG["G2"], "status": "tertulis",
            "galat": "kerangka deterministik gelombang 13: 7 berkas; PRIMARY_VIEW, "
                     "closure graf callout, dan pilihan optimizer atas 8 komentar "
                     "preferensial adalah jatah model di runtime "
                     "(lihat design_basis.md)"}


# ------------------------------------------------------------- G4 sebagian (fill)
def adapter_g4(ctx) -> dict:
    from solvers.g4_lapangan import kompaksi as K
    akar, tmp = ctx["akar"], ctx["tmp"]
    files = akar / "environment" / "files"
    att = akar / "environment" / "tools" / "files"
    cari = [p for base in (files, att) if base.is_dir() for p in base.rglob("*.pdf")]
    lap_pdf = next((p for p in cari if "Field_Density_Report" in p.name), None)
    proc_pdf = next((p for p in cari if "Proctor_D1557" in p.name), None)
    if lap_pdf is None or proc_pdf is None:
        raise FileNotFoundError("PDF laporan kepadatan / proctor D1557 tidak ditemukan")
    lap = K.parse_laporan_kepadatan(lap_pdf)
    proc = K.parse_proctor(proc_pdf)
    batas = K.batas_penerimaan(proc["gamma_d_maks_pcf"], proc["w_opt_persen"])
    status = [K.nilai_lokasi(u, None)["status"] for u in lap["uji"]]
    angka = {"gamma_d_maks_pcf": proc["gamma_d_maks_pcf"],
             "w_opt_persen": proc["w_opt_persen"],
             "jumlah_uji_lapangan": len(status),
             "jumlah_diterima": sum(1 for s in status if s == "ACCEPT"),
             "jumlah_ditolak": sum(1 for s in status if s != "ACCEPT")}
    tujuan = tmp / "memo_angka_g4.md"
    tujuan.write_text(_md_angka("Angka penerimaan kompaksi (solver G4)", angka),
                      encoding="utf-8")
    return {"berkas": [], "berkas_bebas": [tujuan], "angka_kunci": angka,
            "gerbang_izin": GERBANG["G4"], "status": "sebagian",
            "galat": "deliverable rubric bersifat memo + aksi register; adapter "
                     "hanya menulis angka mesin deterministik"}


# ------------------------------------------------------------- G5 sebagian
def adapter_g5(ctx) -> dict:
    from solvers.g5_estimasi import estimasi as E
    akar, tmp = ctx["akar"], ctx["tmp"]
    xlsx = next((akar / "environment").rglob("DSR_Ph3_Engineers_Estimate.xlsx"), None)
    if xlsx is None:
        raise FileNotFoundError("DSR_Ph3_Engineers_Estimate.xlsx tidak ditemukan")
    R = E.ringkasan(xlsx)
    angka = {}
    for k, v in R.items():
        if isinstance(v, (int, float, str)):
            angka[k] = v
    for k in ("subtotal", "bond", "total"):
        for kk, vv in (R.get("bond_ringkasan") or {}).items() if isinstance(R.get("bond_ringkasan"), dict) else []:
            angka[f"bond_{kk}"] = str(vv)
    tujuan = tmp / "memo_angka_g5.md"
    isi = {k: str(v) for k, v in angka.items()}
    isi["subtotal_seksi2_terkoreksi"] = str(E.subtotal_seksi2_terkoreksi(R["seksi2_terkoreksi"]))
    tujuan.write_text(_md_angka("Angka estimasi terkoreksi (solver G5)", isi),
                      encoding="utf-8")
    angka["subtotal_seksi2_terkoreksi_usd"] = isi["subtotal_seksi2_terkoreksi"]
    return {"berkas": [], "berkas_bebas": [tujuan], "angka_kunci": angka,
            "gerbang_izin": GERBANG["G5"], "status": "sebagian",
            "galat": "deliverable rubric = memo + berkas di /filesystem & /app/output; "
                     "adapter hanya menulis angka mesin deterministik"}


# ------------------------------------------------------------ G10 sebagian
def adapter_g10(ctx) -> dict:
    from solvers.g10_solar import ami, periksa
    akar, tmp = ctx["akar"], ctx["tmp"]
    files = akar / "environment" / "files"
    if not files.is_dir():
        raise FileNotFoundError("environment/files tidak ditemukan")
    kunci = periksa.BERKAS_KUNCI["ami"]
    ami_path = files / kunci if (files / kunci).exists() else next(files.rglob(Path(kunci).name), None)
    if ami_path is None:
        raise FileNotFoundError(f"berkas AMI {kunci} tidak ditemukan")
    agg = ami.agregasi_srp3(ami_path)
    R = periksa.periksa_paket(files)
    angka = {"minimum_siang_kw": agg.minimum_siang_kw,
             "jumlah_interval_siang": agg.jumlah_interval_siang,
             "minimum_absolut_kw": agg.minimum_absolut_kw,
             "jumlah_konflik_dokumen": len(R.get("konflik", []))}
    tujuan = tmp / "memo_angka_g10.md"
    tujuan.write_text(_md_angka("Angka agregasi AMI (solver G10)", angka),
                      encoding="utf-8")
    return {"berkas": [], "berkas_bebas": [tujuan], "angka_kunci": angka,
            "gerbang_izin": GERBANG["G10"], "status": "sebagian",
            "galat": "memo rubric + aksi basis data adalah jatah model; adapter "
                     "hanya menulis angka agregasi deterministik"}


# ------------------------------------------------------------ G12 sebagian
def adapter_g12(ctx) -> dict:
    from solvers.g12_lcc_flush import dxf_register as DXF
    akar, seed, tmp, tid = ctx["akar"], ctx["info"]["seed"], ctx["tmp"], ctx["tugas_id"]
    sd = _seed_dir(akar, seed)
    if sd is None:
        raise FileNotFoundError(f"folder seed {seed} tidak ditemukan")
    drawings = next((p for p in sd.rglob("drawings") if p.is_dir()), sd)
    anggota = DXF.keanggotaan_line_sirkuit(drawings)
    n_line = len(anggota) if hasattr(anggota, "__len__") else None
    angka = {"jumlah_entri_register_line_sirkuit": n_line}
    if tid == "heat-rejection-life-cycle-cost":
        # ple-harness (koordinator gelombang 6): gerbang izin G12 — dokumen
        # SUPERSEDED dibuang SEBELUM hitungan; pilih M-401 yang berlaku
        # (RevC), bukan hasil rglob pertama (RevB_SUPERSEDED).
        m401 = next((p for p in sorted(drawings.rglob("M-401*.dxf"))
                     if "SUPERSEDED" not in p.name.upper()), None)
        if m401 is not None:
            zona = DXF.zona_atap_ct(m401)
            angka.update({f"zona_atap_{k}": v for k, v in zona.items()
                          if isinstance(v, (int, float, str))})
    zp = _zip_dari(tmp, "submission.zip", {
        "register_line_sirkuit.json": json.dumps(anggota, default=str, indent=1)[:2_000_000],
        "design_basis.md": _md_angka(f"Register DXF (solver G12) {tid}", angka),
    })
    rt = ctx["info"]["deliverable"][0]
    return {"berkas": [(rt, zp)], "angka_kunci": angka,
            "gerbang_izin": GERBANG["G12"], "status": "sebagian",
            "galat": "simulasi LCC/flush penuh solver memakan instance.json grader "
                     "(tests/corrino .../grading/data) yang tidak ada di folder "
                     "tugas; adapter hanya menulis register DXF hasil cerna solver"}


# ------------------------------------------------------------ G13 sebagian
def adapter_g13(ctx) -> dict:
    import solvers.g13_api_les.sumber as sumber
    from solvers.g13_api_les import les_mesh, solve_konvergensi, validasi_api
    akar, tmp, tid = ctx["akar"], ctx["tmp"], ctx["tugas_id"]
    # BERKAS menunjuk snapshot tasks-dev beku: arahkan ulang ke folder sasaran
    # dengan mencocokkan nama berkas di dalam folder tugas ini.
    baru = {}
    for kunci, path in sumber.BERKAS.items():
        hits = [p for p in akar.rglob(path.name) if p.is_file()]
        if hits:
            baru[kunci] = hits[0]
    # Gelombang 15: controldict_terkirim tidak punya pasangan nama
    # `controlDict` di environment fire-solve sendiri — tidak ada berkas itu
    # di Case/system/; yang ada di Case/system_archive/ tugas ini adalah
    # ekspor setup kasus OAS_case_setup_from_DWA.txt yang memuat blok
    # controlDict (Section 9). Selesaikan kunci itu dari ekspor tugas ini
    # sendiri, JANGAN dari default beku: di bawah presolve default itu
    # menunjuk repo/tasks-dev/ yang tidak ada (repo/solvers/ membayangi
    # solvers/), dan di luar presolve ia diam-diam membaca environment
    # tugas saudara fire-test-validation-memo. Jangkar ke Case/ yang sama
    # dengan log attempt 3 — folder tugas ini juga memuat system_archive/
    # proyek LAIN (CFDME-2025-033 Copperline) yang tidak boleh terambil.
    if "controldict_terkirim" not in baru:
        jangkar = baru.get("log_attempt3") or baru.get("studi_3grid")
        kandids = []
        if jangkar is not None:
            case_dir = jangkar.parent.parent  # <Proyek>/Case/{logs,verification}
            kandids = sorted(p for p in (case_dir / "system_archive").glob("*")
                             if p.is_file())
        for cand in kandids:
            try:
                teks = cand.read_text(errors="replace")
            except OSError:
                continue
            if "controlDict" in teks and re.search(r"^\s*endTime\s+\S+;",
                                                    teks, re.M):
                baru["controldict_terkirim"] = cand
                break
    sumber.BERKAS.update(baru)
    modul = {"les-mesh-resolution": les_mesh, "fire-solve-convergence": solve_konvergensi,
             "fire-test-validation-memo": validasi_api}[tid]
    hasil = modul.periksa()
    tabel = getattr(hasil, "tabel", [])
    angka = {str(b.get("butir")): b.get("nilai") for b in tabel[:12]
             if isinstance(b, dict)}
    tujuan = tmp / "memo_angka_g13.md"
    tujuan.write_text(_md_angka(f"Angka ekstraktor (solver G13) {tid}",
                                {k: str(v) for k, v in angka.items()}),
                      encoding="utf-8")
    return {"berkas": [], "berkas_bebas": [tujuan], "angka_kunci": angka,
            "gerbang_izin": GERBANG["G13"], "status": "sebagian",
            "galat": "vonis rubric adalah jatah model; adapter hanya menulis "
                     "angka ekstraktor deterministik"}


# ----------------------------------------------------------- Div26 sebagian
def adapter_div26(ctx) -> dict:
    """design_basis.xlsx dari mesin g9 div26; specs/*.docx = jatah model."""
    from solvers.g9_takeoff.div26 import cerna_ifc, dokumen
    from solvers.g9_takeoff.div26.rakit import bangun_workbook, daftar_section_sow
    akar, seed, tmp = ctx["akar"], ctx["info"]["seed"], ctx["tmp"]
    sd = _seed_dir(akar, seed)
    if sd is None:
        raise FileNotFoundError(f"folder seed {seed} tidak ditemukan")
    def cari(rel):
        p = sd / rel
        if p.exists():
            return p
        hits = [h for h in sd.rglob(Path(rel).name) if h.is_file()]
        if not hits:
            raise FileNotFoundError(rel)
        return hits[0]
    conductor = dokumen.baca_cds7(cari("40_product_data/CDS-7_Copper_Conductor_Data_Sheet.pdf"))
    raceway = dokumen.baca_rds1(cari("40_product_data/RDS-1_Raceway_Data_Sheet.pdf"))
    feeder = dokumen.baca_fdb01(cari("40_studies/FDB-01_Feeder_Design_Basis_Rev1.pdf"))
    lum = dokumen.baca_luminaire(cari("30_drawings/E-501_Luminaire_Schedule_RevC.xlsx"))
    desc_ke_mark = {v["desc"]: k for k, v in lum.items() if k.startswith("L")}
    ifc = cerna_ifc.cerna_ifc(cari("50_bim/BLDG4410-E_RevC.ifc"), desc_ke_mark)
    angka = {"jumlah_konduktor_cds7": len(conductor), "jumlah_feeder_fdb01": len(feeder),
             "jumlah_ruang_ifc": len(ifc["ruang"]),
             "jumlah_luminaire_ifc": sum(r.qty for r in ifc["ruang"].values())}
    raise RuntimeError(
        "cerna dokumen+IFC jalan, tetapi perakitan workbook penuh "
        "(bangun_workbook) butuh baris feeder/fotometrik/hubung-singkat yang "
        "di tes dirakit manual langkah demi langkah dari modul hitung; "
        f"angka cerna: {angka}")


from .adapters_g1 import adapter_g1_baru
from .adapters_g12 import adapter_g12_baru
from .adapters_g3 import adapter_g3
from .adapters_g8 import adapter_g8
from .adapters_mv import adapter_mv
from .adapters_frame import adapter_frame
from .adapters_g9 import adapter_div26_baru, adapter_g9

ADAPTERS = {
    "adapter_frame": adapter_frame,
    "adapter_g1_baru": adapter_g1_baru,
    "adapter_g12_baru": adapter_g12_baru,
    "adapter_g3": adapter_g3,
    "adapter_g8": adapter_g8,
    "adapter_mv": adapter_mv,
    "adapter_g9": adapter_g9,
    "adapter_div26_baru": adapter_div26_baru,
    "adapter_g11": adapter_g11,
    "adapter_g6": adapter_g6,
    "adapter_g1": adapter_g1,
    "adapter_g2": adapter_g2,
    "adapter_g4": adapter_g4,
    "adapter_g5": adapter_g5,
    "adapter_g10": adapter_g10,
    "adapter_g12": adapter_g12,
    "adapter_g13": adapter_g13,
    "adapter_div26": adapter_div26,
}

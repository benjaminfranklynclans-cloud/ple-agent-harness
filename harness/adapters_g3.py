"""Adapter G3 (gelombang 7-A): folder tugas mentah -> submission.zip.

Menutup adapter=None gelombang 6 untuk foundation-strategy &
footing-settlement-verification: solver g3_fondasi kini dicerna dari berkas
environment tugas SENDIRI lewat solvers/g3_fondasi/cerna/ (TANPA truth.json
grader). Berkas ini SENGAJA terpisah dari adapters.py — koordinator yang
menyambungkan ke ADAPTERS/peta.

Kontrak sama dengan adapters.py: adapter_g3(ctx) -> {berkas, angka_kunci,
gerbang_izin, status, galat}; deliverable ditulis ke
ctx["info"]["deliverable"][0].
"""
from __future__ import annotations

import json
import zipfile
from pathlib import Path

GERBANG_G3 = ["psf vs ksf beda x1000", "top vs underside of footing harus "
              "dibedakan", "dokumen SUPERSEDED/CANCELLED tidak dipakai "
              "sebagai nilai berlaku"]


def _zip(tmp: Path, anggota: dict[str, bytes]) -> Path:
    zp = tmp / "submission.zip"
    with zipfile.ZipFile(zp, "w", zipfile.ZIP_DEFLATED) as z:
        for arc, isi in anggota.items():
            z.writestr(arc, isi)
    return zp


def _jadwal_xlsx(geo: dict) -> bytes:
    import io

    import openpyxl
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "FOUNDATION SCHEDULE"
    kolom = ["pad", "foundation_tag", "foundation_type", "B_in", "L_in",
             "thickness_in", "bearing_depth_in", "bearing_stratum", "fc_psi",
             "max_wcm", "reinforcement_ratio", "bar_size", "bar_spacing_in",
             "pier_count", "pier_diameter_in", "pier_depth_ft",
             "area_replacement_ratio", "settlement_in", "governing_constraint"]
    ws.append(kolom)
    for pid, pad in geo["pads"].items():
        for tag, fd in pad["foundations"].items():
            ws.append([pid, tag, fd["foundation_type"], fd["B_in"],
                       fd["L_in"], fd["thickness_in"], fd["bearing_depth_in"],
                       fd["bearing_stratum"], pad["fc_psi"], pad["max_wcm"],
                       fd["reinforcement_ratio"], fd["bar_size"],
                       fd["bar_spacing_in"], fd["pier_count"],
                       fd["pier_diameter_in"], fd["pier_depth_ft"],
                       fd["area_replacement_ratio"], fd["settlement_in"],
                       fd["governing_constraint"]])
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def _foundation(ctx) -> dict:
    from solvers.g3_fondasi import footing as F
    from solvers.g3_fondasi import strategy as ST
    from solvers.g3_fondasi.cerna import cerna_foundation
    akar, tmp = ctx["akar"], ctx["tmp"]
    d = cerna_foundation(akar)
    geo, plan, _sched, basis, opt = ST.bangun_submission(d)
    # perkaya geo ke bentuk standar BIM pemilik (kampus + per pad)
    geo["project"]["campus_total_cost_usd"] = opt["total_cost"]
    for pid, pad in geo["pads"].items():
        pad["governing_constraint"] = basis["pads"][pid][
            "governing_constraint"]
        df_ft = pad["bearing_depth_in"] / 12.0
        pad["dewatering_days"] = F.dewatering_days(
            df_ft, d["pads"][pid]["gw_depth_ft"], d["prices"])
    basis["rejected_criteria"] = [
        "UFC 3-220-01N (CANCELLED) — diganti UFC 3-220-01 (2012) c3",
        "Geotechnical Addendum 1 (SUPERSEDED) — diganti GDR Rev.2",
        "Basis of Design Rev.1 (SUPERSEDED) — diganti Rev.3",
        "AFI return periods 1951-1980 (superseded) — dipakai produk "
        "NCEI 1981-2010",
        "Presumptive bearing 3,000 psf (GDR §7) — dilarang untuk desain "
        "oleh AHJ Amendment 4; daya dukung dihitung spesifik-situs"]
    narasi = [
        "# Design Basis — Cattail Run Data Campus Phase 1 Foundations",
        "", "```json", json.dumps(basis, indent=1), "```", "",
        "Masukan digali dari berkas data room tugas sendiri oleh lapisan "
        "cerna G3 (GDR Rev.2, reaksi dasar CSV, grid DXF, BoD Rev.3, UFC "
        "3-220-01, UFGS 03 30 00, proposal Kettleridge, record sipil, "
        "surat AHJ, produk AFI NCEI 1981-2010) — tanpa truth.json grader.",
        f"Biaya kampus hasil optimasi mesin: ${opt['total_cost']:,.2f}; "
        f"pad diperbaiki: {sorted(opt['improved_set'])}; rig dimobilisasi: "
        f"{opt['rigs']}.",
        "Putusan naratif lengkap (J1-J4 design_basis) tetap jatah model "
        "pelaksana; berkas ini memuat angka mesin terverifikasi."]
    anggota = {
        "foundation_geometry.json": json.dumps(geo, indent=1).encode(),
        "ground_improvement_plan.json": json.dumps(plan, indent=1).encode(),
        "foundation_schedule.xlsx": _jadwal_xlsx(geo),
        "design_basis.md": "\n".join(narasi).encode(),
        "hasil_hitung.json": json.dumps(
            {"total_cost_usd": opt["total_cost"],
             "improved_set": sorted(opt["improved_set"]),
             "rigs": opt["rigs"]}, indent=1).encode(),
    }
    zp = _zip(tmp, anggota)
    angka = {"biaya_kampus_usd": opt["total_cost"],
             "pad_improved": sorted(opt["improved_set"]),
             "rig_mobilisasi": opt["rigs"],
             "jumlah_fondasi": sum(len(p["foundations"])
                                   for p in geo["pads"].values())}
    return {"berkas": [(ctx["info"]["deliverable"][0], zp)],
            "angka_kunci": angka, "gerbang_izin": GERBANG_G3,
            "status": "tertulis", "galat": None}


def _footing(ctx) -> dict:
    from solvers.g3_fondasi import consolidation as C
    from solvers.g3_fondasi import footing as F
    from solvers.g3_fondasi.cerna import cerna_footing
    akar, tmp = ctx["akar"], ctx["tmp"]
    d = cerna_footing(akar)
    k = d["konsolidasi"]
    sc = C.penurunan_konsolidasi_primer(k["H_ft"], k["e0"], k["Cc"],
                                        k["Cr"], k["sigma0_psf"],
                                        k["dsigma_psf"], k["sigma_p_psf"])
    sn = C.penurunan_konsolidasi_numerik(k["H_ft"], k["e0"], k["Cc"],
                                         k["Cr"], k["sigma0_psf"],
                                         k["dsigma_psf"], k["sigma_p_psf"])
    t90 = C.waktu_konsolidasi_tahun(k["cv_cm2_s"], k["H_ft"])
    ukuran = {}
    for j in d["jadwal"]:
        b, _q = F.ukuran_footing_iteratif(j["DL_kips"] + j["LL_kips"],
                                          d["q_allow_psf"], langkah_ft=0.5)
        ukuran[j["mark"]] = {"B_iteratif_ft": b, "B_jadwal_ft": j["B_ft"],
                             "cocok": abs(b - j["B_ft"]) < 1e-9}
    sk = C.skenario_konflik_elevasi(
        el_tengah_lempung_ft=d["stratigrafi"]["tengah_lempung_ft"])
    hasil = {"konsolidasi_primer_in": sc, "kuadratur_in": sn,
             "segera_maks_in": d["segera_maks_in"],
             "total_in": sc + d["segera_maks_in"],
             "toleransi_total_in": d["toleransi_total_in"],
             "t90_tahun": t90, "ukuran_footing": ukuran,
             "konflik_elevasi": d["konflik_elevasi"],
             "skenario_konflik": {kk: sk[kk] for kk in
                                  ("A_cb_geo_007", "B_s201_rev4")}}
    md = ["# Verifikasi Settlement Block C — angka mesin G3 (cerna mentah)",
          "", f"- Konsolidasi primer: {sc:.4f} in (kuadratur {sn:.4f} in)",
          f"- Segera maksimum (CB-GEO-007 Sheet 3): "
          f"{d['segera_maks_in']:.2f} in",
          f"- Total: {sc + d['segera_maks_in']:.4f} in > toleransi "
          f"{d['toleransi_total_in']:.1f} in",
          f"- t90: {t90:.2f} tahun",
          f"- Konflik elevasi: {d['konflik_elevasi']['status']} "
          f"(A El. {d['konflik_elevasi']['elevasi_a_cb_geo_007_ft']}, "
          f"B underside El. "
          f"{d['konflik_elevasi']['elevasi_b_s201_underside_ft']}) — "
          "disposisi memo jatah model.", "",
          "```json", json.dumps(hasil, indent=1), "```"]
    zp = _zip(tmp, {"design_basis.md": "\n".join(md).encode(),
                    "hasil_hitung.json": json.dumps(hasil,
                                                    indent=1).encode()})
    angka = {"konsolidasi_primer_in": sc,
             "total_settlement_in": sc + d["segera_maks_in"],
             "ukuran_cocok": sum(1 for v in ukuran.values() if v["cocok"]),
             "jumlah_footing": len(ukuran)}
    return {"berkas": [(ctx["info"]["deliverable"][0], zp)],
            "angka_kunci": angka, "gerbang_izin": GERBANG_G3,
            "status": "tertulis", "galat": None}


def adapter_g3(ctx) -> dict:
    """Satu pintu adapter G3; bercabang menurut ctx['tugas_id']."""
    if ctx.get("tugas_id") == "footing-settlement-verification":
        return _footing(ctx)
    return _foundation(ctx)

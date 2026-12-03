"""Kompaksi — fill-compaction-acceptance (Item 054, Package A).

Mesin: rasio kompaksi relatif RC = gamma_d_lapangan / gamma_d_maks_lab x 100%
dan deviasi kadar air terhadap optimum, per lokasi uji, dengan GERBANG IZIN
ATURAN yang berjalan SEBELUM rasio dihitung:

1. Metode acuan wajib ASTM D1557 Method C (Spec 31 20 00 Art. 1.2.A.2);
   ASTM D698 hanya karakterisasi borrow historis (Art. 1.2.A.1) -> DITOLAK
   sebagai penyebut penerimaan.
2. Penyebut wajib dari material yang BENAR-BENAR ditempatkan di lokasi uji
   (Art. 1.4.C, 2.1.D, 3.4.D). Acuan dari sumber lain -> penyebut TAK TENTU,
   rasio TIDAK dihitung sebagai penerimaan (status mekanis TAK_TENTU).
3. Lolos mekanis per lokasi = RC >= lantai% DAN kadar air dalam jendela
   optimum + toleransi spec (Art. 3.4.B: -1% .. +2%, lantai 95%).

Keluaran mesin = angka + status mekanis per lokasi (LOLOS/GAGAL/TAK_TENTU).
JATAH MODEL (tidak dibangun): rumusan disposisi REJECTED pada record,
status Item 054 di register, dan syarat penutupan — itu putusan rubric.
"""
from __future__ import annotations

import math
import re

from .cerna import cari_pola, teks_pdf

# Aturan tertulis Spec 31 20 00 Rev.3 (diekstrak dari PDF spec, Art. 3.4.B/3.7.A)
LANTAI_PERSEN = 95.0        # % dari gamma_d_maks D1557-C material terpasang
TOL_AIR_BAWAH = -1.0        # titik-persen terhadap w_opt
TOL_AIR_ATAS = +2.0         # titik-persen terhadap w_opt
FREQ_SF_PER_UJI = 5000      # 1 uji per 5.000 sf per lift (Art. 3.4.B)
MIN_UJI_PER_LIFT = 3        # lantai 3 uji per lift (Art. 3.7.A.1)
METODE_WAJIB = ("D1557", "C")


def rasio_kompaksi(gamma_d_lapangan_pcf: float, gamma_d_maks_pcf: float) -> float:
    """RC (%) = gamma_d lapangan / gamma_d maks lab x 100. Tanpa pembulatan."""
    return gamma_d_lapangan_pcf / gamma_d_maks_pcf * 100.0


def batas_penerimaan(gamma_d_maks_pcf: float, w_opt_persen: float) -> dict:
    """Batas Art. 3.4.B dari satu penentuan D1557-C: lantai densitas + jendela air."""
    return {
        "lantai_pcf": LANTAI_PERSEN / 100.0 * gamma_d_maks_pcf,
        "air_min_persen": w_opt_persen + TOL_AIR_BAWAH,
        "air_maks_persen": w_opt_persen + TOL_AIR_ATAS,
    }


def gerbang_acuan(acuan: dict, material_terpasang: str) -> dict:
    """Gerbang izin aturan atas satu kandidat acuan lab.

    acuan: {metode: 'D1557'/'D698', method_letter, sumber, gamma_d_maks_pcf, w_opt}
    Mengembalikan {sah: bool, alasan: str}. Acuan tak sah TIDAK boleh dipakai
    sebagai penyebut penerimaan, betapa pun rapi angkanya.
    """
    if (acuan.get("metode"), acuan.get("method_letter")) != METODE_WAJIB:
        return {"sah": False,
                "alasan": f"metode {acuan.get('metode')} {acuan.get('method_letter')} "
                          "bukan ASTM D1557 Method C yang diwajibkan Art. 1.2.A.2/2.1.D"}
    if acuan.get("sumber", "").strip().lower() != material_terpasang.strip().lower():
        return {"sah": False,
                "alasan": f"sumber acuan '{acuan.get('sumber')}' != material terpasang "
                          f"'{material_terpasang}' (Art. 1.4.C/3.4.D)"}
    return {"sah": True, "alasan": "metode D1557-C dan sumber cocok dengan material terpasang"}


def nilai_lokasi(uji: dict, acuan_sah: dict | None) -> dict:
    """Nilai satu lokasi uji. Bila tak ada acuan sah -> status TAK_TENTU dan
    rasio penerimaan TIDAK diterbitkan (hanya rasio diagnostik opsional)."""
    hasil = {"id": uji["id"], "gamma_d_pcf": uji["gamma_d_pcf"], "w_persen": uji["w_persen"]}
    if acuan_sah is None:
        hasil.update(status="TAK_TENTU", rc_persen=None, deviasi_air=None,
                     lolos_densitas=None, lolos_air=None)
        return hasil
    rc = rasio_kompaksi(uji["gamma_d_pcf"], acuan_sah["gamma_d_maks_pcf"])
    b = batas_penerimaan(acuan_sah["gamma_d_maks_pcf"], acuan_sah["w_opt_persen"])
    lolos_d = uji["gamma_d_pcf"] >= b["lantai_pcf"]
    lolos_w = b["air_min_persen"] <= uji["w_persen"] <= b["air_maks_persen"]
    hasil.update(status="LOLOS" if (lolos_d and lolos_w) else "GAGAL",
                 rc_persen=rc, deviasi_air=uji["w_persen"] - acuan_sah["w_opt_persen"],
                 lolos_densitas=lolos_d, lolos_air=lolos_w, batas=b)
    return hasil


def uji_frekuensi(luas_sf: float, jumlah_uji: int) -> dict:
    """Cek frekuensi Art. 3.4.B + 3.7.A.1: maks(ceil(luas/5000), 3) uji per lift."""
    perlu = max(math.ceil(luas_sf / FREQ_SF_PER_UJI), MIN_UJI_PER_LIFT)
    return {"perlu": perlu, "ada": jumlah_uji, "cukup": jumlah_uji >= perlu}


# ---------------------------------------------------------------- parser ----
def parse_laporan_kepadatan(path) -> dict:
    """Parse Field Density Report (PDF): baris uji FD + acuan yang DIPAKAI laporan."""
    t = teks_pdf(path)
    uji = []
    for m in re.finditer(
            r"(FD-\d+)\s+([\d.]+)\s+.*?Lift\s+(\d+)\s+([\d.]+)\s+([\d.]+)\s+([\d.]+)\s+(PASS|FAIL)",
            t, re.S):
        uji.append({"id": m.group(1), "elev_ft": float(m.group(2)),
                    "lift": int(m.group(3)), "gamma_d_pcf": float(m.group(4)),
                    "w_persen": float(m.group(5)), "rc_laporan_persen": float(m.group(6)),
                    "status_laporan": m.group(7)})
    metode = "D698" if "ASTM D698" in t else ("D1557" if "ASTM D1557" in t else None)
    return {
        "uji": uji,
        "acuan_dipakai": {
            "metode": metode,
            "gamma_d_maks_pcf": cari_pola(t, r"Maximum Dry Density,[^0-9]*([\d.]+)\s*pcf"),
            "w_opt_persen": cari_pola(t, r"Content, wopt\s*([\d.]+)%"),
            "sumber": ("Wexford Ridge" if "Wexford" in t else None),
        },
        "syarat_laporan_persen": cari_pola(t, r"not less than\s+([\d.]+)\s*percent"),
    }


def parse_proctor(path) -> dict:
    """Parse laporan Proctor (PDF): metode, sumber, gamma_d_maks, w_opt."""
    t = teks_pdf(path)
    metode = "D1557" if "D1557" in t else ("D698" if "D698" in t else None)
    huruf = None
    m = re.search(r"Method\s+([A-C])\b", t)
    if m:
        huruf = m.group(1)
    sumber = None
    for kandidat in ("Larchwood Pit", "Wexford Ridge"):
        if kandidat in t:
            sumber = kandidat
            break
    return {"metode": metode, "method_letter": huruf, "sumber": sumber,
            "gamma_d_maks_pcf": cari_pola(t, r"Maximum dry density \([^)]*\)\s*([\d.]+)\s*pcf")
            or cari_pola(t, r"MAXIMUM DRY DENSITY\s*([\d.]+)\s*pcf"),
            "w_opt_persen": cari_pola(t, r"Optimum moisture content \(wopt\)\s*([\d.]+)\s*%")
            or cari_pola(t, r"OPTIMUM MOISTURE CONTENT\s*([\d.]+)\s*%")}

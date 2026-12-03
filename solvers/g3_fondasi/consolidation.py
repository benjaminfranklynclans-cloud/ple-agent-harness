"""Penurunan konsolidasi primer lempung (tugas footing-settlement-verification).

Mesin deterministik untuk angka yang dinilai rubric kriteria 14: penurunan
konsolidasi primer harus terhitung ulang dari Cc, Cr, e0, H dan tegangan
efektif yang dinyatakan. Rumus baku satu dimensi (e - log sigma'):

    s_c = H/(1+e0) * [ Cr*log10(sigma'p/sigma'0)
                       + Cc*log10((sigma'0+dsigma)/sigma'p) ]   (bila melewati sigma'p)
    s_c = H/(1+e0) * C*log10((sigma'0+dsigma)/sigma'0)          (satu cabang:
                       C = Cr bila tetap di bawah sigma'p, Cc bila sudah lewat)

Masukan acuan (berkas tugas, BUKAN tebakan): CB-GEO-007 Sheet 5 dan laporan
lab Vantree VMT-2025-0109-CON (ASTM D2435, contoh B-06 U3 & B-08 U2):
Cc=0,28; Cr=0,045; e0=0,92; sigma'0=1.850 psf di tengah lempung (El. 729,0);
sigma'p=1.900 psf (OCR 1,03 — praktis NC); dsigma=900 psf; H=18 ft
(El. 738,0 s.d. 720,0); cv=4,5e-4 cm2/s; drainase ganda.

GERBANG KEPUTUSAN — JATAH MODEL (mesin TIDAK memutuskan):
CB-GEO-007 Sheet 2 memakai underside of footing El. 740,5 ft, sedangkan
Detail 3/S-201 Rev.4 menaruh top of footing El. 748,0 ft dengan tebal
2 ft 0 in sehingga underside = El. 746,0 ft — selisih 5,5 ft. dsigma di
tengah lempung adalah fungsi kedalaman dari dasar footing ke tengah
lempung, jadi angka settlement bergantung pada elevasi mana yang benar.
Fungsi `skenario_konflik_elevasi` menghitung KEDUA skenario dan menandai
konfliknya; rumusan putusan/disposisi memo Item 051 tetap jatah model.
"""
from __future__ import annotations

import math

# Penanda eksplisit konflik elevasi dokumen (lihat docstring modul).
KONFLIK_ELEVASI = {
    "status": "KONFLIK_ELEVASI_BELUM_TERSELESAI — JATAH MODEL",
    "elevasi_a_ft": 740.5,      # CB-GEO-007 Sheet 2: underside of footing
    "elevasi_b_ft": 746.0,      # S-201 Rev.4 Detail 3: top 748,0 - tebal 2,0 ft
    "selisih_ft": 5.5,
    "catatan": ("Angka settlement bergantung pada elevasi mana yang benar; "
                "mesin memasok kedua skenario, putusan akhir jatah model."),
}

GAMMA_W_PCF = 62.4


def tegangan_efektif_profil(lapisan, muka_air_ft, kedalaman_ft):
    """Tegangan vertikal efektif sigma' (psf) pada kedalaman dari permukaan.

    lapisan: list (tebal_ft, gamma_total_pcf) dari permukaan ke bawah.
    Di bawah muka air dipakai gamma apung (gamma - 62,4 pcf).
    """
    sig = 0.0
    z = 0.0
    for tebal, gamma in lapisan:
        seg = min(tebal, kedalaman_ft - z)
        if seg <= 0:
            break
        z_top, z_bot = z, z + seg
        if z_bot <= muka_air_ft:
            sig += gamma * seg
        elif z_top >= muka_air_ft:
            sig += (gamma - GAMMA_W_PCF) * seg
        else:
            sig += gamma * (muka_air_ft - z_top) + \
                (gamma - GAMMA_W_PCF) * (z_bot - muka_air_ft)
        z = z_bot
    return sig


def penurunan_konsolidasi_primer(H_ft, e0, Cc, Cr, sigma0_psf, dsigma_psf,
                                 sigma_p_psf=None):
    """Penurunan konsolidasi primer (INCI), rumus tertutup e-log sigma'.

    Tiga keadaan: (1) sigma'0+dsigma <= sigma'p -> murni rekompresi (Cr);
    (2) sigma'0 >= sigma'p -> murni kompresi virgin (Cc);
    (3) menyeberang sigma'p -> dua cabang Cr lalu Cc. Tanpa sigma'p, tanah
    dianggap NC dan dipakai Cc penuh. H dalam ft, hasil dikembalikan inci.
    """
    sf = sigma0_psf + dsigma_psf
    H_in = H_ft * 12.0
    if sigma_p_psf is None or sigma_p_psf <= sigma0_psf:
        de = Cc * math.log10(sf / sigma0_psf)
    elif sf <= sigma_p_psf:
        de = Cr * math.log10(sf / sigma0_psf)
    else:
        de = Cr * math.log10(sigma_p_psf / sigma0_psf) + \
            Cc * math.log10(sf / sigma_p_psf)
    return H_in / (1.0 + e0) * de


def penurunan_konsolidasi_numerik(H_ft, e0, Cc, Cr, sigma0_psf, dsigma_psf,
                                  sigma_p_psf=None, n_langkah=20000):
    """PENGGANTI/cara independen: kuadratur numerik sepanjang lintasan tegangan.

    Rubric tugas ini tidak memberi angka acuan; uji silangnya adalah rute
    hitung kedua yang independen atas MASUKAN YANG SAMA: regangan vertikal
    diintegralkan selangkah demi selangkah dalam ruang log10(sigma'),
        epsilon = Sigma  C(sigma')/(1+e0) * d(log10 sigma'),
    dengan C = Cr di bawah sigma'p dan Cc di atasnya (tanpa sigma'p: Cc).
    Harus mereproduksi rumus tertutup sampai galat kuadratur (< 0,1%).
    """
    s0, sf = sigma0_psf, sigma0_psf + dsigma_psf
    u0, uf = math.log10(s0), math.log10(sf)
    du = (uf - u0) / n_langkah
    eps = 0.0
    for i in range(n_langkah):
        s_mid = 10.0 ** (u0 + (i + 0.5) * du)
        c = Cc if (sigma_p_psf is None or s_mid >= sigma_p_psf) else Cr
        eps += c / (1.0 + e0) * du
    return H_ft * 12.0 * eps


def penurunan_konsolidasi_sublapisan(H_ft, e0, Cc, Cr, sigma0_tengah_psf,
                                     dsigma_psf, sigma_p_psf, gamma_apung_pcf,
                                     n_sub=72):
    """Varian SENSITIVITAS (bukan uji silang): sigma'0(z) bervariasi linier
    dengan gamma apung di sekitar nilai tengah lapisan, dsigma & sigma'p
    konstan, rumus cabang diterapkan per sublapisan. Hasilnya wajar berbeda
    dari rumus satu-lapisan (di berkas tugas: lebih kecil, karena separuh
    atas lapisan lebih dekat ke sigma'p) — dilaporkan sebagai rentang
    sensitivitas, bukan sebagai koreksi atas angka utama.
    """
    dz = H_ft / n_sub
    total_in = 0.0
    for i in range(n_sub):
        z_dari_tengah = (i + 0.5) * dz - H_ft / 2.0   # + ke bawah
        s0 = sigma0_tengah_psf + gamma_apung_pcf * z_dari_tengah
        total_in += penurunan_konsolidasi_primer(dz, e0, Cc, Cr, s0,
                                                 dsigma_psf, sigma_p_psf)
    return total_in


def dsigma_dua_banding_satu(q_net_psf, B_ft, L_ft, z_ft):
    """Kenaikan tegangan (psf) pada kedalaman z di bawah dasar footing, 2:1."""
    return q_net_psf * (B_ft * L_ft) / ((B_ft + z_ft) * (L_ft + z_ft))


def waktu_konsolidasi_tahun(cv_cm2_s, H_ft, derajat=0.90, drainase_ganda=True):
    """Waktu mencapai derajat konsolidasi (Tv=0,848 untuk 90%), tahun.

    cv dinyatakan cm2/s dalam laporan lab — konversi ke ft2/hari eksplisit
    (1 cm2 = 0,00107639 ft2; 1 hari = 86.400 s) supaya tidak tertukar.
    """
    tv = {0.50: 0.197, 0.90: 0.848, 0.95: 1.129}[derajat]
    cv_ft2_hari = cv_cm2_s * 0.00107639 * 86400.0
    hdr = H_ft / 2.0 if drainase_ganda else H_ft
    hari = tv * hdr ** 2 / cv_ft2_hari
    return hari / 365.25


def skenario_konflik_elevasi(q_net_psf=3730.0, B_ft=10.5, L_ft=10.5,
                             el_tengah_lempung_ft=729.0,
                             H_ft=18.0, e0=0.92, Cc=0.28, Cr=0.045,
                             sigma0_psf=1850.0, sigma_p_psf=1900.0):
    """Hitung dsigma + konsolidasi untuk KEDUA elevasi dasar yang konflik.

    Elevasi A (CB-GEO-007): dasar El. 740,5 -> z ke tengah lempung 11,5 ft.
    Elevasi B (S-201 Rev.4): dasar El. 746,0 -> z = 17,0 ft.
    Hasil membawa penanda konflik; TIDAK ada putusan mana yang benar.
    """
    out = {"konflik": KONFLIK_ELEVASI}
    for nama, el in (("A_cb_geo_007", KONFLIK_ELEVASI["elevasi_a_ft"]),
                     ("B_s201_rev4", KONFLIK_ELEVASI["elevasi_b_ft"])):
        z = el - el_tengah_lempung_ft
        ds = dsigma_dua_banding_satu(q_net_psf, B_ft, L_ft, z)
        sc = penurunan_konsolidasi_primer(H_ft, e0, Cc, Cr, sigma0_psf, ds,
                                          sigma_p_psf)
        out[nama] = {"elevasi_dasar_ft": el, "z_ke_tengah_lempung_ft": z,
                     "dsigma_psf": ds, "konsolidasi_primer_in": sc}
    return out

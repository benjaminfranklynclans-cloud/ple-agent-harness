"""Shoring — shoring-design-verification (Item 048, Block B).

Mesin: hitung ulang beban lateral dinding penahan per satuan panjang (lb/ft):
tekanan tanah aktif Rankine berlapis (efektif, di bawah muka air memakai
gamma apung) + surcharge Ka*q + hidrostatik 1/2*gamma_w*Hw^2, pada geometri
APA PUN yang diberikan — lalu cek turunan desain Rev.2: heave dasar, momen
toe tak-terdrainase, beban & kapasitas bond angkur, kapasitas lentur pelat,
geometri zona bond, dan ambang pemicu piezometer.

Mesin membedakan dua geometri secara eksplisit:
- geometri DESAIN Rev.2 R2.3 (muka kerja bebas El. 750,0, H = 24 ft, air
  bebas dari El. 742,0) — direproduksi untuk verifikasi aritmetika desain;
- geometri TERCATAT (galian di dalam basement: atas mat El. 734,5 ke
  subgrade El. 726,0, H = 8,5 ft, tanpa muka air bebas) — hitung ulang mesin.

Keluaran = angka + perbandingan. JATAH MODEL (tidak dibangun): putusan
carried-forward R2.4–R2.7 sebagai disposisi, status register Item 048,
dan rumusan memo verifikasi.
"""
from __future__ import annotations

import math

from .units import GAMMA_W_PCF


def ka_rankine(phi_deg: float) -> float:
    """Koefisien aktif Rankine Ka = tan^2(45 - phi/2)."""
    return math.tan(math.radians(45.0 - phi_deg / 2.0)) ** 2


def beban_hidrostatik(hw_ft: float) -> float:
    """Resultante hidrostatik per ft dinding: Pw = 1/2 * gamma_w * Hw^2 (lb/ft)."""
    return 0.5 * GAMMA_W_PCF * hw_ft ** 2


def momen_hidrostatik_tentang(hw_ft: float, elev_dasar: float, elev_titik: float) -> float:
    """Momen Pw tentang elev_titik (magnitud); resultante bekerja Hw/3 di atas
    dasar, lengan = jarak vertikal titik ke garis kerja resultante."""
    return beban_hidrostatik(hw_ft) * abs(elev_titik - (elev_dasar + hw_ft / 3.0))


def beban_lateral_berlapis(lapisan, q_psf: float = 0.0, elev_air: float | None = None,
                           elev_dasar: float | None = None) -> dict:
    """Beban aktif berlapis dari permukaan (elev tertinggi) ke elev_dasar.

    lapisan: list dict {dari_ft, ke_ft (elevasi, menurun), gamma_pcf, phi_deg},
    diurut dari atas. Di bawah elev_air: tegangan efektif memakai gamma apung
    (gamma - gamma_w) dan tekanan air ditambah terpisah sebagai hidrostatik.
    Surcharge seragam q memberi tekanan Ka*q tetap per lapisan.
    Mengembalikan komponen tanah-efektif, surcharge, air, dan total (lb/ft).
    """
    p_tanah = p_q = 0.0
    sigma_v = 0.0  # tegangan vertikal total di batas atas lapisan berjalan
    for lap in lapisan:
        tebal = lap["dari_ft"] - lap["ke_ft"]
        ka = ka_rankine(lap["phi_deg"])
        # sigma_v berjalan sebagai tegangan EFEKTIF: di atas muka air bertambah
        # gamma*t; di bawah muka air bertambah (gamma-gamma_w)*t (u=0 tepat di
        # muka air, jadi nilai di batas itu sudah efektif).
        if elev_air is None or lap["ke_ft"] >= elev_air:
            # seluruh lapisan di atas muka air
            p_tanah += ka * (sigma_v * tebal + 0.5 * lap["gamma_pcf"] * tebal ** 2)
            sigma_v += lap["gamma_pcf"] * tebal
        elif lap["dari_ft"] <= elev_air:
            # seluruh lapisan di bawah muka air: efektif saja (air terpisah)
            g_apung = lap["gamma_pcf"] - GAMMA_W_PCF
            p_tanah += ka * (sigma_v * tebal + 0.5 * g_apung * tebal ** 2)
            sigma_v += g_apung * tebal
        else:
            # lapisan memotong muka air: bagi dua
            t1 = lap["dari_ft"] - elev_air
            t2 = tebal - t1
            p_tanah += ka * (sigma_v * t1 + 0.5 * lap["gamma_pcf"] * t1 ** 2)
            sigma_v += lap["gamma_pcf"] * t1
            g_apung = lap["gamma_pcf"] - GAMMA_W_PCF
            p_tanah += ka * (sigma_v * t2 + 0.5 * g_apung * t2 ** 2)
            sigma_v += g_apung * t2
        p_q += ka * q_psf * tebal
    hw = 0.0 if elev_air is None else max(0.0, elev_air - (elev_dasar or lapisan[-1]["ke_ft"]))
    p_air = beban_hidrostatik(hw)
    return {"tanah_efektif_lb_ft": p_tanah, "surcharge_lb_ft": p_q,
            "hidrostatik_lb_ft": p_air, "total_lb_ft": p_tanah + p_q + p_air,
            "hw_ft": hw}


def tinggi_tertahan(elev_atas_ft: float, elev_subgrade_ft: float) -> float:
    """Tinggi tertahan = selisih elevasi (tanpa pembulatan)."""
    return elev_atas_ft - elev_subgrade_ft


def fs_heave_dasar(tebal_sumbat_ft: float, gamma_tanah_pcf: float,
                   elev_kepala_ft: float, elev_atas_akuifer_ft: float,
                   faktor_resistansi: float = 0.9) -> dict:
    """FS heave DBM 6.2: FS = faktor*W / u, W = tebal*gamma, u = gamma_w*(kepala-atas akuifer)."""
    w = tebal_sumbat_ft * gamma_tanah_pcf
    u = GAMMA_W_PCF * (elev_kepala_ft - elev_atas_akuifer_ft)
    return {"W_psf": w, "resistansi_psf": faktor_resistansi * w, "uplift_psf": u,
            "FS": faktor_resistansi * w / u if u > 0 else float("inf")}


def elev_kepala_ambang_fs(tebal_sumbat_ft: float, gamma_tanah_pcf: float,
                          elev_atas_akuifer_ft: float, fs_syarat: float = 1.50,
                          faktor_resistansi: float = 0.9) -> float:
    """Elevasi kepala tertinggi yang masih memenuhi FS syarat heave."""
    u_izin = faktor_resistansi * tebal_sumbat_ft * gamma_tanah_pcf / fs_syarat
    return elev_atas_akuifer_ft + u_izin / GAMMA_W_PCF


def cek_toe_takterdrainase(su_psf: float, sigma_v0_psf: float, D_ft: float,
                           momen_penggerak_ftlb_ft: float, elev_angkur_ft: float,
                           elev_subgrade_ft: float) -> dict:
    """Formulasi R2.4: pn = 4*su - sigma_v0; Pp = pn*D; MR = Pp * lengan ke angkur."""
    pn = 4.0 * su_psf - sigma_v0_psf
    pp = pn * D_ft
    lengan = elev_angkur_ft - (elev_subgrade_ft - D_ft / 2.0)
    mr = pp * lengan
    return {"pn_psf": pn, "Pp_lb_ft": pp, "lengan_ft": lengan,
            "MR_ftlb_ft": mr, "FS": mr / momen_penggerak_ftlb_ft}


def beban_angkur(total_lb_ft: float, pp_lb_ft: float, fs_toe: float,
                 jarak_ft: float, sudut_deg: float) -> dict:
    """R2.5: Th = total - Pp/FS; T = Th*jarak / cos(sudut)."""
    th = total_lb_ft - pp_lb_ft / fs_toe
    t = th * jarak_ft / math.cos(math.radians(sudut_deg))
    return {"Th_lb_ft": th, "T_lb": t, "T_kips": t / 1000.0}


def kapasitas_bond_angkur(d_in: float, lb_ft: float, tau_psi: float) -> float:
    """Qult = pi * d * Lb * tau (lb), Lb dikonversi ft->in."""
    return math.pi * d_in * (lb_ft * 12.0) * tau_psi


def zona_bond(elev_angkur_ft: float, sudut_deg: float, free_ft: float, bond_ft: float):
    """Rentang elevasi zona bond: (elev mulai bond, elev ujung bond)."""
    s = math.sin(math.radians(sudut_deg))
    return (elev_angkur_ft - free_ft * s, elev_angkur_ft - (free_ft + bond_ft) * s)


def kapasitas_lentur(fb_ksi: float, sx_in3_ft: float) -> float:
    """Mallow = Fb*Sx/12 (kip-ft/ft)."""
    return fb_ksi * sx_in3_ft / 12.0


def reduksi_tekanan_rongga(delta_kepala_ft: float) -> float:
    """Penurunan tekanan pori akibat drawdown: gamma_w * delta kepala (psf)."""
    return GAMMA_W_PCF * delta_kepala_ft

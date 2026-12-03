"""Spillway — emergency-spillway-check (komentar G-4, lembar C-9).

Mesin: neraca elevasi basin (crest/WSE/berm TANPA membulatkan nilai antara),
tabel tahap-storage C-9 vs Tabel D-2 studi master yang diterima, dan
hidraulika weir ambang lebar Q = C*L*H^1,5 — dicek silang dengan
fluids.open_flow (Kindsvater-Carter, SI) pada satuan yang dikonversi Pint.

CATATAN KEJUJURAN HITUNG: record tidak memberi koefisien weir C. Maka mesin
menghitung (a) Q untuk pita C literatur ambang lebar 2,6–3,1 dan (b) C
tersirat yang dibutuhkan untuk melewatkan debit acuan pada head yang
tersedia — keduanya ditandai PENGGANTI di laporan/tes, bukan angka record.

Keluaran = angka + konsistensi. JATAH MODEL (tidak dibangun): putusan hak
discharge ke gutter Windmill Lane, perlu/tidaknya amendemen studi master,
dan rumusan memo ke Callaway.
"""
from __future__ import annotations

from .units import to_unit

PITA_C_LITERATUR = (2.6, 3.1)  # koefisien weir ambang lebar, satuan ft-detik


def debit_weir(C: float, L_ft: float, H_ft: float) -> float:
    """Q = C * L * H^1,5 (cfs). H <= 0 -> 0 (air belum melampaui crest)."""
    if H_ft <= 0:
        return 0.0
    return C * L_ft * H_ft ** 1.5


def c_tersirat(Q_cfs: float, L_ft: float, H_ft: float) -> float:
    """Koefisien C yang dibutuhkan agar Q tercapai pada head H."""
    return Q_cfs / (L_ft * H_ft ** 1.5)


def debit_weir_fluids(L_ft: float, H_ft: float, tinggi_crest_ft: float) -> float:
    """Cek silang independen: fluids Kindsvater-Carter (SI, crest tajam) —
    dipakai hanya sebagai pembanding orde, BUKAN pengganti rumus proyek.
    h2 = tinggi crest di atas dasar hulu (elev crest - elev dasar basin)."""
    from fluids.open_flow import Q_weir_rectangular_Kindsvater_Carter
    q_m3s = Q_weir_rectangular_Kindsvater_Carter(
        h1=to_unit(H_ft, "foot", "meter"),
        h2=to_unit(tinggi_crest_ft, "foot", "meter"),
        b=to_unit(L_ft, "foot", "meter"))
    return to_unit(q_m3s, "meter**3/second", "foot**3/second")


def neraca_elevasi(elev_crest: float, elev_wse: float, elev_berm: float) -> dict:
    """Selisih elevasi mentah (tanpa pembulatan antara): crest-WSE, berm-crest,
    freeboard berm-WSE."""
    return {"crest_di_atas_wse_ft": elev_crest - elev_wse,
            "berm_di_atas_crest_ft": elev_berm - elev_crest,
            "freeboard_berm_ft": elev_berm - elev_wse,
            "freeboard_saat_spillway_bekerja_ft": elev_berm - elev_crest}


def cek_tahap_storage(baris_c9, baris_d2) -> list:
    """Bandingkan tahap storage C-9 vs Tabel D-2 per elevasi yang sama persis.
    baris_*: list (elev_ft, storage_acre_ft, outflow_cfs|None)."""
    d2 = {round(e, 2): (s, q) for e, s, q in baris_d2}
    hasil = []
    for e, s, q in baris_c9:
        acuan = d2.get(round(e, 2))
        hasil.append({"elev_ft": e, "storage_c9": s,
                      "storage_d2": acuan[0] if acuan else None,
                      "cocok": (acuan is not None and abs(acuan[0] - s) < 1e-9)})
    return hasil

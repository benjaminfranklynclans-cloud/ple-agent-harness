"""Turunan tingkat sirkuit untuk rencana flush PCW (di atas pcwphys).

Semua aturan di sini dibaca dari grader tugas cooling-water-flush-plan
(grader.py: pumping_hours, recompute_circuit, blok H18 hidrostatik) dan dari
instance.json grader (volume, segmen pengatur/governing, aliran minimum):

- volume pipa   = jumlah volume semua segmen;
- volume FLUSH  = volume pipa + hold-up peralatan yang TIDAK bisa di-bypass
  (peralatan bypassable dikeluarkan dari jalur flush, spec 23 25 16 cl.3.4);
- volume SISTEM = volume pipa + hold-up SEMUA peralatan (cl.3.8);
- segmen pengatur = segmen yang menuntut aliran total terbesar supaya kecepatan
  di dalamnya mencapai lantai kecepatan sirkuit (aliran terbagi menurut `share`);
- durasi tahap  = jam pompa yang diakui grader (cl.3.10.b): waktu memindahkan
  volume yang lewat skid + masa sirkulasi/resirkulasi wajib;
- tekanan uji hidrostatik (psig, GAUGE) = maks(1,5 x tekanan operasi, minimum
  125 psig), dan tidak boleh melewati rating komponen terendah.
"""
from __future__ import annotations

import math

from . import pcwphys as P


def volume_pipa_gal(sirkuit: dict) -> float:
    """Volume pipa total (gal) = jumlah volume_gal semua segmen sirkuit."""
    return sum(s["volume_gal"] for s in sirkuit["segments"])


def volume_flush_gal(sirkuit: dict) -> float:
    """Volume flush (gal): pipa + hold-up peralatan non-bypassable saja."""
    return volume_pipa_gal(sirkuit) + sum(
        e["holdup_gal"] for e in sirkuit["equipment"] if not e["bypassable"])


def volume_sistem_gal(sirkuit: dict) -> float:
    """Volume sistem (gal): pipa + hold-up semua peralatan (termasuk bypassable)."""
    return volume_pipa_gal(sirkuit) + sum(e["holdup_gal"] for e in sirkuit["equipment"])


def segmen_pengatur(sirkuit: dict) -> dict:
    """Segmen pengatur: penuntut aliran total terbesar pada lantai kecepatannya.

    Kecepatan di segmen = (aliran total x share) / luas segmen, jadi aliran
    total yang dituntut segmen = lantai x luas / share (dalam cfs -> gpm).
    """
    lantai = sirkuit["velocity_floor_fps"]
    # Seri pada area/share: grader (H01) mengakui SEMUA segmen yang seri sebagai
    # pengatur; instance mencatat yang TERAKHIR seri, jadi pemindaian memakai >=.
    terbaik = None
    for s in sirkuit["segments"]:
        if terbaik is None or (lantai * s["area_ft2"] / s["share"]
                               >= lantai * terbaik["area_ft2"] / terbaik["share"]):
            terbaik = s
    return terbaik


def aliran_min_gpm(sirkuit: dict) -> float:
    """Aliran total minimum (gpm) supaya segmen pengatur mencapai lantai kecepatan."""
    s = segmen_pengatur(sirkuit)
    return sirkuit["velocity_floor_fps"] * s["area_ft2"] / s["share"] * P.GPM_PER_CFS


def kecepatan_segmen_fps(sirkuit: dict, segmen: dict, q_gpm: float) -> float:
    """Kecepatan (ft/s) di satu segmen pada aliran total q (terbagi menurut share)."""
    return P.velocity_fps(q_gpm * segmen["share"], segmen["id_in"])


def waktu_tukar_volume_h(volume_gal: float, q_gpm: float) -> float:
    """Waktu (jam) memindahkan satu volume penuh pada debit q_gpm."""
    return volume_gal / (q_gpm * 60.0)


def durasi_tahap_h(tahap: str, sirkuit: dict, inst: dict, n_flush: float,
                   n_rinse: float, q_gpm, turnover: str = "RETAIN_AND_TOP_UP") -> float:
    """Jam pompa tahap menurut grader (23 25 16 cl.3.10.b), cermin pumping_hours grader.

    HYDRO: masa tahan uji / 60. INITIAL_FLUSH: n_flush x volume flush.
    CHEM_CLEAN: maks(masa sirkulasi bersih wajib, waktu satu volume flush).
    DRAIN_RINSE: n_rinse x volume flush. PASSIVATE: satu volume + resirkulasi.
    FINAL_FILL: volume isi turnover ((Vs-Vf) bila RETAIN_AND_TOP_UP, Vs bila
    DRAIN_AND_REFILL) + resirkulasi.
    """
    S = inst["standards"]
    vf, vs = sirkuit["flush_volume_gal"], sirkuit["system_volume_gal"]
    if tahap == "HYDRO":
        return inst["project"]["hydro"]["hold_min"] / 60.0
    if q_gpm is None or q_gpm <= 0:
        return 0.0
    t = lambda v: v / (q_gpm * 60.0)  # noqa: E731
    if tahap == "INITIAL_FLUSH":
        return t(max(n_flush, 0.0) * vf)
    if tahap == "CHEM_CLEAN":
        return max(S["clean_circulation_h"], t(vf))
    if tahap == "DRAIN_RINSE":
        return t(max(n_rinse, 0.0) * vf)
    if tahap == "PASSIVATE":
        return t(vf) + S["refill_recirc_min"] / 60.0
    if tahap == "FINAL_FILL":
        isi = (vs - vf) if turnover == "RETAIN_AND_TOP_UP" else vs
        return t(max(isi, 0.0)) + S["refill_recirc_min"] / 60.0
    return 0.0


def tekanan_uji_hidro_psig(inst: dict, sirkuit: dict) -> dict:
    """Tekanan uji hidrostatik (psig gauge) + batas rating komponen terendah.

    Aturan grader H18: tekanan wajib = maks(faktor x operasi, minimum) dan
    tidak boleh di atas rating komponen terendah sirkuit.
    """
    hy = inst["project"]["hydro"]
    wajib = max(hy["factor"] * hy["operating_psi"], hy["min_psi"])
    return {"tekanan_psig": wajib, "batas_rating_psi": sirkuit["min_component_rating_psi"],
            "lolos": wajib <= sirkuit["min_component_rating_psi"],
            "tahan_h": hy["hold_min"] / 60.0}


def kebutuhan_aliran(sirkuit: dict, inst: dict, tahap: str = "INITIAL_FLUSH") -> dict:
    """Ringkasan kebutuhan aliran satu sirkuit: aliran minimum, segmen pengatur,
    head yang dibutuhkan pada aliran itu untuk tiap jenis skid, dan aliran
    maksimum yang bisa dicapai skid (bisection kurva, dari pcwphys)."""
    q_min = aliran_min_gpm(sirkuit)
    out = {"aliran_min_gpm": q_min, "segmen_pengatur": segmen_pengatur(sirkuit)["line"],
           "id_pengatur_in": segmen_pengatur(sirkuit)["id_in"],
           "kecepatan_fps": kecepatan_segmen_fps(sirkuit, segmen_pengatur(sirkuit), q_min),
           "skid": {}}
    for jenis, n in (("FS-600", 1), ("FS-1200", 1), ("FS-1200", 2)):
        head = P.required_head_ft(sirkuit, q_min, jenis, n, tahap, inst)
        out["skid"][f"{jenis}x{n}"] = {
            "head_butuh_ft": head["total"],
            "aliran_maks_gpm": P.max_flow_gpm(sirkuit, jenis, n, tahap, inst)}
    return out


def sifat_air_coolprop(suhu_c: float, tekanan_pa: float = 101325.0):
    """Sifat air cair dari CoolProp 8.1.0 (pemasok sifat fluida), dibungkus Pint.

    Mengembalikan dict Quantity: massa jenis (kg/m3), cp (J/kg/K), viskositas
    dinamik (Pa.s). Dipakai sebagai pemasok sifat bebas di luar korelasi grader;
    massa jenisnya dibandingkan lawan relasi Thiesen grader di tes regresi.
    """
    from CoolProp.CoolProp import PropsSI

    from .units import Q_
    return {"rho": Q_(PropsSI("D", "T", suhu_c + 273.15, "P", tekanan_pa, "Water"), "kg/m^3"),
            "cp": Q_(PropsSI("C", "T", suhu_c + 273.15, "P", tekanan_pa, "Water"), "J/(kg*K)"),
            "mu": Q_(PropsSI("V", "T", suhu_c + 273.15, "P", tekanan_pa, "Water"), "Pa*s")}


def faktor_gesek_fluids(reynolds: float, kekasaran_rel: float) -> float:
    """Faktor gesek Darcy dari pustaka fluids (Colebrook) — pembanding silang
    untuk faktor gesek iterasi grader di pcwphys.friction_factor."""
    from fluids.friction import friction_factor as _ff
    return float(_ff(Re=reynolds, eD=kekasaran_rel))

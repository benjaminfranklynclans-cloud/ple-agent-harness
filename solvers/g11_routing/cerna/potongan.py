"""Elevasi kunci dari A-301 (potongan bangunan), semua dalam mm.

Skala potongan dikalibrasi dari gambar itu sendiri: garis putus-putus
hijau "MINIMUM CLEAR HEIGHT 2600" dan garis lantai selesai (datum ±0)
keduanya tergambar pada Potongan 1 — jarak pikselnya adalah 2600 mm.
Dari skala itu dibaca:

- elevasi soffit plafon (tepi bawah band arsir slab plafon) -> tinggi aula;
- elevasi atas kabinet (garis ungu atap containment menumpu di atas
  kabinet) -> tinggi rak & CRAH;
- ketebalan panel lantai akses diambil dari konstanta anotasi solver
  (``satuan.PANEL_THICKNESS`` = 35 mm, Detail 2/A-301).

Yang TIDAK terbaca andal dari piksel potongan (jatuh kepala di-lorong
pada Detail 3 terlalu kecil, ±140 mm per piksel) dinyatakan FALLBACK
di :mod:`jadwal`, bukan ditebak di sini.
"""
from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np

from . import lembar
from .. import satuan as S


@dataclass
class Elevasi:
    """Elevasi hasil bacaan A-301 (mm di atas lantai selesai ±0)."""

    tinggi_aula_mm: float          # soffit plafon
    tinggi_kabinet_mm: float       # atas rak / CRAH / atap containment bawah
    tinggi_bersih_mm: float        # 2600 (garis dimensi pembaca skala)
    tebal_panel_mm: float          # panel lantai akses (35, anotasi)
    skala_mm_per_px: float
    catatan: list[str] = field(default_factory=list)


def baca_elevasi(img: np.ndarray) -> Elevasi:
    """Baca elevasi dari array RGB lembar A-301."""
    h, w = img.shape[:2]
    # Wilayah Potongan 1 pada lembar (kiri-tengah, di atas blok catatan).
    x0, x1 = int(0.22 * w), int(0.56 * w)
    y0, y1 = int(0.10 * h), int(0.64 * h)
    sub = img[y0:y1, x0:x1]
    g = lembar.gelap(sub)
    profil = g.sum(axis=1)

    # garis tinggi bersih dulu (jangkar): putus-putus hijau terpadat
    hijau = ((sub[:, :, 1] > sub[:, :, 0] + 30) & (sub[:, :, 1] > sub[:, :, 2] + 20)
             & (sub[:, :, 1] > 80))
    profil_hijau = hijau.sum(axis=1)
    bersih_rel = int(np.argmax(profil_hijau))

    # garis lantai: garis horizontal kuat PERTAMA jauh di bawah garis
    # bersih (garis slab struktural di bawahnya lagi lebih panjang pun
    # tidak boleh menang — lantai adalah datum pertama yang ditemui)
    bawah = profil[bersih_rel + 80:]
    ambang = 0.75 * float(bawah.max())
    lantai_rel = bersih_rel + 80 + int(np.argmax(bawah >= ambang))

    skala = 2600.0 / (lantai_rel - bersih_rel)     # mm per piksel

    # soffit: band arsir slab = kelompok baris berkepadatan SEDANG
    # (arsir diagonal jarang) berkelanjutan terpanjang di atas garis
    # bersih; soffit = muka bawah band itu (2 px di bawah baris arsir
    # terakhir: garis muka slab sendiri).
    band = [r for r in range(bersih_rel)
            if 25 < profil[r] < 0.45 * profil.max()]
    soffit_rel = None
    if band:
        kelompok, kini = [], [band[0]]
        for r in band[1:]:
            if r - kini[-1] <= 1:
                kini.append(r)
            else:
                kelompok.append(kini)
                kini = [r]
        kelompok.append(kini)
        # band slab adalah kelompok arsir paling ATAS yang cukup panjang
        # (di bawahnya masih ada garis gantungan sprinkler berkepadatan
        # serupa — itu bukan slab)
        utama = next((k for k in kelompok if len(k) >= 6), None)
        if utama is not None:
            soffit_rel = utama[-1] + 2
    if soffit_rel is None:
        raise ValueError("soffit plafon tidak ditemukan pada A-301")

    # atas kabinet: garis ungu atap containment (kluster ungu terpadat)
    ungu = ((sub[:, :, 2] > sub[:, :, 0] + 25) & (sub[:, :, 0] > 90)
            & (sub[:, :, 0] < 210))
    profil_ungu = ungu.sum(axis=1)
    kandidat = [r for r in range(bersih_rel, lantai_rel) if profil_ungu[r] > 60]
    if not kandidat:
        raise ValueError("garis atap containment tidak ditemukan pada A-301")
    # kluster ungu TERPADAT yang menang (garis atap sebenarnya); garis
    # penunjuk keterangan ungu yang tipis di bawahnya tidak ikut
    kelompok, kini = [], [kandidat[0]]
    for r in kandidat[1:]:
        if r - kini[-1] <= 3:
            kini.append(r)
        else:
            kelompok.append(kini)
            kini = [r]
    kelompok.append(kini)
    utama = max(kelompok, key=lambda k: sum(profil_ungu[r] for r in k))
    atap_bawah_rel = max(utama)

    # nilai rancangan bulat: jepret ke kelipatan 50 mm terdekat
    # (galat ukur piksel pada skala 12,7 mm/px mencapai belasan mm;
    # tanpa jepret, muka bawah atap bisa jatuh 2 mm di bawah puncak
    # kepala sprinkler lorong dan merusak uji "kepala di bawah atap")
    jepret = lambda v: round(v / 50.0) * 50.0  # noqa: E731
    return Elevasi(
        tinggi_aula_mm=jepret((lantai_rel - soffit_rel) * skala),
        tinggi_kabinet_mm=jepret((lantai_rel - atap_bawah_rel) * skala),
        tinggi_bersih_mm=2600.0,
        tebal_panel_mm=S.ke_mm(S.PANEL_THICKNESS),
        skala_mm_per_px=skala,
        catatan=[
            "skala potongan dari garis dimensi tinggi bersih 2600 mm (A-301)",
            "tinggi kabinet dari garis bawah atap containment pada Potongan 1",
        ],
    )

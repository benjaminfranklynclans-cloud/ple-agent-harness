"""Sensus posisi: seperti sensus_penuh tetapi mengembalikan POSISI deteksi.

Gelombang 8: pipa lama hanya mengembalikan hitungan per lembar, sehingga
klasifikasi kondisi per perangkat (A-102), dedupe match-line, dan aturan
addendum berbasis posisi tidak mungkin dilakukan.  Modul ini memakai
mesin NCC/FFT yang sama persis (ambang, supresi global, klasifikasi
cincin F4/F5) dan mengembalikan daftar deteksi ``(mark, y, x, skor)``
pada koordinat citra skala 1/2, supaya tahap sesudahnya (registrasi ke
A-102, keynote, addendum) bekerja per perangkat, bukan per hitungan.
"""
from __future__ import annotations

from pathlib import Path

import numpy as np

from .. import sensus as sensus_lama
from .sensus_penuh import (AMBANG, AMBANG_LONGAR, JARAK, LEMBAR_DENAH,
                           _korelasi, _ncc_dari_korelasi, _turun2)


def sensus_lembar_posisi(img2: np.ndarray, templates2: dict):
    """Deteksi satu lembar (skala 1/2): [(mark, y, x, skor)] + peta ncc."""
    f_img = np.fft.rfft2(img2)
    puncak_semua: list[tuple[float, str, int, int]] = []
    peta_ncc: dict[str, np.ndarray] = {}
    for mark, tpl in templates2.items():
        ncc = _ncc_dari_korelasi(img2, tpl, _korelasi(f_img, img2.shape, tpl))
        peta_ncc[mark] = ncc
        amb = AMBANG_LONGAR if mark in ("F4", "F5") else AMBANG
        for v, y, x in sensus_lama.puncak(ncc, amb, JARAK):
            puncak_semua.append((v, mark, y, x))
    puncak_semua.sort(reverse=True)
    diterima: list[tuple[float, str, int, int]] = []
    for v, mark, y, x in puncak_semua:
        if all(abs(y - ky) > JARAK or abs(x - kx) > JARAK
               for _v, _m, ky, kx in diterima):
            diterima.append((v, mark, y, x))
    th, tw = templates2["F4"].shape
    cincin = templates2["F4"] > 0.5
    keluar = []
    for v, mark, y, x in diterima:
        if mark in ("F4", "F5"):
            krop = img2[y:y + th, x:x + tw]
            cakupan = float((krop[cincin] > 0.5).mean()) if krop.shape == (th, tw) else 0.0
            mark = "F4" if cakupan >= 0.72 else "F5"
        keluar.append((mark, int(y), int(x), float(v)))
    return keluar, peta_ncc


def muat_template(drawings: Path) -> dict:
    legenda = sensus_lama.muat_biner(next(drawings.glob("E-001*.png")))
    return {m: _turun2(t[:, :84]) for m, t in
            sensus_lama.ekstrak_template(legenda).items()}


def sensus_folder_posisi(folder_seed) -> dict:
    """{kode_lembar: [(mark, y, x, skor)]} pada koordinat skala 1/2."""
    seed = Path(folder_seed)
    drawings = seed / "drawings" if (seed / "drawings").is_dir() else seed
    templates = muat_template(drawings)
    hasil: dict[str, list] = {}
    for kode in LEMBAR_DENAH:
        hits = sorted(drawings.glob(f"{kode}*.png"))
        if not hits:
            continue
        img2 = _turun2(sensus_lama.muat_biner(hits[0]))
        det, _peta = sensus_lembar_posisi(img2, templates)
        if det:
            hasil[kode] = det
    return hasil

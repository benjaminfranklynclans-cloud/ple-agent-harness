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

# Gelombang 20 — rescue glyph tertutup arsir/teks (sub-celah A):
# hanya R1/R3/P1; aturan terverifikasi diag_a5/a7 (0 palsu di lembar
# orangtua + enlarged): puncak longgar NCC>=0.55 dengan tutupan
# template>=0.80, tanpa deteksi diterima dalam JARAK.
RESCUE_MARKS = ("R1", "R3", "P1")
RESCUE_NCC = 0.55
RESCUE_COV = 0.80


def _tutupan_template(img2: np.ndarray, tpl: np.ndarray, y: int, x: int) -> float:
    """Fraksi piksel tinta template yang bertinta di citra (cov)."""
    th, tw = tpl.shape
    krop = img2[y:y + th, x:x + tw]
    if krop.shape != (th, tw):
        return 0.0
    tinta = tpl > 0.5
    if not tinta.any():
        return 0.0
    return float(((krop > 0.5) & tinta).sum() / tinta.sum())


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
    # Rescue g20 (sub-celah A): puncak longgar R1/R3/P1 yang lolos
    # NCC>=0.55 + tutupan>=0.80, tanpa deteksi diterima dalam JARAK.
    # Cek hanya lawan deteksi diterima AWAL: rescued boleh saling
    # berdekatan (R3+P1 enlarged tumpang tindih ~10 px).
    diterima_awal = list(diterima)
    for mark in RESCUE_MARKS:
        tpl = templates2[mark]
        for v, y, x in sensus_lama.puncak(peta_ncc[mark], RESCUE_NCC, JARAK):
            if v >= AMBANG:
                continue
            if any(abs(y - ky) <= JARAK and abs(x - kx) <= JARAK
                   for _vv, _m, ky, kx in diterima_awal):
                continue
            if _tutupan_template(img2, tpl, y, x) < RESCUE_COV:
                continue
            diterima.append((float(v), mark, int(y), int(x)))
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

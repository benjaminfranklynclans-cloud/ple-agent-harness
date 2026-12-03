"""Sensus simbol deterministik dari PNG: template dari legenda E-001 + NCC.

Jalur: glyph legenda digambar pada ukuran kertas yang sama dengan glyph di
denah (3 mm kertas), jadi crop legenda adalah template yang sah — tidak ada
pelatihan, tidak ada model visi.  Template diekstrak dari kolom glyph
legenda (x≈455..540, baris berjarak ±97 px mulai y≈471), lalu dicocokkan ke
denah dengan korelasi silang ternormalisasi (FFT) dan non-max suppression.

HASIL UJI KECIL TERUKUR (E-211, ambang NCC 0,75, 3 Des 2026):
    F1  0/0 eksak | F2  1/1 eksak (maks 0,927) | F3  2/2 eksak (maks 1,000)
    D1 25/25 eksak (maks 1,000) | F6  0/0 eksak
    F4 16 vs benar 6  — positif palsu dari glyph F5
    F5  1 vs benar 25 — glyph BERTANDA PUTUS-PUTUS (dashed): fase dash di
        denah tidak sefase dengan legenda, korelasi mentok ±0,75.
Jadi sensus deterministik LOLOS untuk glyph garis-penuh dan GAGAL pada
pasangan lookalike F4/F5 (solid vs dashed) — persis pasangan lookalike
nomor 6 tugas ini.  Sensus penuh yang eksak (toleransi 0) TIDAK diklaim
dari jalur ini; lihat laporan gelombang-4.
"""
from __future__ import annotations

import numpy as np
from PIL import Image
from scipy import signal

MARKS = ["R1", "R2", "R3", "R4", "R5", "R6", "R7", "R8", "J1", "P1",
         "F1", "F2", "F3", "F4", "F5", "F6", "D1"]
# pusat baris glyph pada legenda E-001 (px, terukur dari komponen tinta)
PUSAT_BARIS = [471, 568, 665, 758, 859, 953, 1053, 1150, 1247, 1344,
               1435, 1538, 1634, 1731, 1832, 1928, 2027]


def muat_biner(path) -> np.ndarray:
    return (np.array(Image.open(path).convert("L")) < 128).astype(np.float32)


def ekstrak_template(legenda: np.ndarray) -> dict[str, np.ndarray]:
    return {m: legenda[c - 30:c + 30, 455:540]
            for m, c in zip(MARKS, PUSAT_BARIS)}


def ncc(img: np.ndarray, tpl: np.ndarray) -> np.ndarray:
    """Korelasi silang ternormalisasi (zero-mean) template di atas img."""
    th, tw = tpl.shape
    t = tpl - tpl.mean()
    tn = np.sqrt((t * t).sum())
    num = signal.fftconvolve(img, t[::-1, ::-1], mode="valid")
    cs = np.pad(np.cumsum(np.cumsum(img, 0), 1), ((1, 0), (1, 0)))
    cs2 = np.pad(np.cumsum(np.cumsum(img * img, 0), 1), ((1, 0), (1, 0)))

    def box(a):
        return a[th:, tw:] - a[:-th, tw:] - a[th:, :-tw] + a[:-th, :-tw]

    s, s2 = box(cs), box(cs2)
    var = np.maximum(s2 - s * s / (th * tw), 0)
    den = np.sqrt(var) * tn
    return np.where(den > 1e-9, num / np.maximum(den, 1e-9), 0)


def puncak(corr: np.ndarray, ambang: float = 0.75, jarak: int = 22):
    ys, xs = np.where(corr > ambang)
    pts = sorted(((float(corr[y, x]), int(y), int(x)) for y, x in zip(ys, xs)),
                 reverse=True)
    kept = []
    for v, y, x in pts:
        if all(abs(y - ky) > jarak or abs(x - kx) > jarak for _, ky, kx in kept):
            kept.append((v, y, x))
    return kept


def sensus_lembar(img: np.ndarray, templates: dict, marks, ambang=0.75):
    """Hitung puncak NCC per mark pada satu lembar (crop denah penuh)."""
    return {m: len(puncak(ncc(img, templates[m]), ambang)) for m in marks}

"""Pemeriksa les-mesh-resolution — resolusi LES plume (studi 3-grid).

Sumber NYATA: berkas studi 3-grid yang sama dengan fire-solve-convergence
(snapshot identik byte-per-byte). JEBAKAN UTAMA tugas: blok penilaian di dalam
berkas itu sendiri memakai dx BACKGROUND grid halus (0,500 m) sehingga indeks
tampak 7,5 dan LOLOS pita — padahal sel wilayah api = background / 2^level
refinement = 0,500/4 = 0,125 m, dikuatkan akar-kubik volume sel minimum grid
halus (0,001936 m^3 -> 0,1246 m). Blok penilaian bawaan berkas TIDAK dipercaya;
semua angka dihitung ulang dari blok checkMesh mentah.

D* dihitung ulang dari rumus yang tertulis di berkas:
D* = [Q / (rho_inf * cp * T_inf * sqrt(g))]^(2/5), Q=30,1 MW.
Nilai tercatat 3,76 m di berkas TIDAK mengikuti inputnya sendiri (hasil hitung
ulang 3,742310 m -> dilaporkan 3,74 m); selisihnya ditandai eksplisit.

JATAH MODEL: basis penerimaan satu-kriteria (QA Sec 5), eskalasi ke Reviewing
Engineer, item checklist tetap terbuka, D* kondisi situs tidak dapat dievaluasi.
"""
from __future__ import annotations

import math
import re
from dataclasses import dataclass, field

from .sumber import BERKAS

JATAH_MODEL = [
    "penerimaan bertumpu kriteria energi Pope SAJA (QA Sec 5) & tanpa eskalasi",
    "item checklist tetap terbuka; zona refinement tak tercatat tidak boleh dikarang",
    "D* kondisi situs gurun tidak dapat dievaluasi dari berkas yang ada",
]

Q_MW = 30.1; RHO = 1.204; CP = 1005.0; T_INF = 293.15; G = 9.81   # kg/m3, J/(kg K), K, m/s2
PITA_MIN, PITA_MAKS = 5.0, 10.0
POPE_MIN = 0.80


def diameter_karakteristik_m(q_w: float = Q_MW * 1e6) -> float:
    """D* = [Q/(rho*cp*T*sqrt(g))]^(2/5) dalam meter."""
    return (q_w / (RHO * CP * T_INF * math.sqrt(G))) ** 0.4


@dataclass
class HasilMesh:
    tabel: list = field(default_factory=list)

    def baris(self, butir, nilai, acuan, satuan, cocok):
        self.tabel.append({"butir": butir, "nilai": nilai, "acuan": acuan,
                           "satuan": satuan, "cocok": cocok})


def periksa() -> HasilMesh:
    teks = BERKAS["studi_3grid"].read_text(errors="replace")
    h = HasilMesh()
    # blok per grid: background dx, jumlah sel, volume sel minimum
    grid_blok = re.split(r"GRID \d of 3", teks)[1:]
    data = []
    for blok in grid_blok:
        dx_bg = float(re.search(r"background dx = ([\d.]+) m", blok).group(1))
        sel = int(re.search(r"cells:\s+(\d+)", blok).group(1))
        vmin = float(re.search(r"Min volume = ([\d.]+?)\.\s", blok).group(1))
        tpeak = float(re.search(r"T_peak\s+= (\d+)", blok).group(1))
        data.append({"dx_bg": dx_bg, "sel": sel, "vmin": vmin, "tpeak": tpeak})
    level = int(re.search(r"(\w+) additional snappy refinement levels", teks).group(1)
                .replace("two", "2"))
    halus = data[-1]
    delta = halus["dx_bg"] / (2 ** level)            # 0,500/4 = 0,125 m
    delta_cek = halus["vmin"] ** (1 / 3)             # akar-kubik -> 0,1246 m
    d_star = diameter_karakteristik_m()
    indeks = d_star / delta
    indeks_jebakan = d_star / halus["dx_bg"]         # bila background dipakai
    m = re.search(r"Pope resolved-TKE fraction on axis\s*: .*? = ([\d.]+)", teks)
    pope = float(m.group(1))
    m = re.search(r"Characteristic plume diameter D\* = ([\d.]+) m", teks)
    d_star_tercatat = float(m.group(1))              # 3,76 m — salah hitung bawaan

    h.baris("jumlah sel grid halus", halus["sel"], 11196000, "sel", halus["sel"] == 11196000)
    h.baris("delta wilayah api grid halus", delta, 0.125, "m", delta == 0.125)
    h.baris("cek silang delta dari akar-kubik Vmin (4 desimal)", round(delta_cek, 4), 0.1246, "m",
            round(delta_cek, 4) == 0.1246)
    h.baris("D* hitung ulang (2 desimal)", round(d_star, 2), 3.74, "m", round(d_star, 2) == 3.74)
    h.baris("D* tercatat di berkas (salah, ditandai)", d_star_tercatat, 3.76, "m",
            d_star_tercatat == 3.76 and round(d_star, 2) != d_star_tercatat)
    h.baris("indeks resolusi D*/delta (1 desimal)", round(indeks, 1), 29.9, "-",
            round(indeks, 1) == 29.9)
    h.baris("indeks dalam pita 5-10?", PITA_MIN <= indeks <= PITA_MAKS, False, "-",
            not (PITA_MIN <= indeks <= PITA_MAKS))
    h.baris("JEBAKAN indeks bila dx background dipakai (1 desimal)", round(indeks_jebakan, 1),
            7.5, "-", round(indeks_jebakan, 1) == 7.5)
    h.baris("fraksi TKE ter-resolve Pope", pope, 0.84, "-", pope == 0.84)
    h.baris("Pope >= 0,80 (kriteria energi lolos)", pope >= POPE_MIN, True, "-", pope >= POPE_MIN)
    # perubahan hasil antar-mesh (data ada di berkas): T_peak medium -> halus
    ubah = (data[-1]["tpeak"] - data[-2]["tpeak"]) / data[-2]["tpeak"] * 100.0
    h.baris("perubahan T_peak medium->halus", round(ubah, 2), -1.75, "%", round(ubah, 2) == -1.75)
    h.data_grid = data
    return h

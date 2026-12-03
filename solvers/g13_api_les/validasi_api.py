"""Pemeriksa fire-test-validation-memo — validasi E119 ala ASME V&V 20.

Sumber NYATA: laporan uji tersertifikasi Red Butte (PDF), CSV hasil simulasi
companion, CSV angka revisi klien (Bianca), dan Prosedur Validasi rev2 (PDF)
untuk kriteria penerimaan 10% x D dan komponen u_val.

Aturan presisi yang dinilai (instruction + kriteria 43/44):
- waktu crossing = INTERPOLASI linier antar-sampel lalu dibulatkan ke menit
  terdekat (BUKAN sampel pertama yang melampaui, BUKAN desimal interpolasi);
- limit penerimaan & prediksi-terbesar-lolos ditampilkan 1 desimal menit
  (11,8 / 129,8) — membulatkan ke menit utuh menggugurkan kriteria;
- kenaikan suhu adalah SELISIH suhu: degC = K, tanpa offset.

JATAH MODEL (tidak dibangun): vonis bias bersama through-wall, cakupan rework,
bias non-konservatif, dampak rating & klaim wildfire, bahasa stamp, disposisi
checklist naratif, paragraf klien.
"""
from __future__ import annotations

import csv
import math
import re
from dataclasses import dataclass, field

from .sumber import BERKAS, teks_pdf

JATAH_MODEL = [
    "vonis bias bersama through-wall & lag field-mean menyingkirkan steel-tie",
    "cakupan rework (fisika through-wall, sifat bulk beton, BC muka terpapar, radiasi kavitas)",
    "bias non-konservatif & dampak ke Phase 1 / klaim wildfire",
    "disposisi rating 1 jam & siapa berhak bertindak atas angka 129 menit",
    "bahasa stamp, disposisi checklist naratif, paragraf klien untuk Bianca",
]

LIMIT_RATA_DEGC = 139.0    # kenaikan rata-rata 9-TC (dari laporan uji, diperiksa silang di kode)
LIMIT_TITIK_DEGC = 181.0   # kenaikan titik tunggal


@dataclass
class HasilValidasi:
    D_menit: float                 # endurance uji governing (menit)
    S_menit: float                 # prediksi simulasi governing (menit)
    E_menit: float                 # E = S - D, tanda dipertahankan (menit)
    kriteria_penerimaan_menit: float  # 0,10 * D, 1 desimal (menit)
    u_val_menit: float             # RSS komponen prosedur (menit)
    prediksi_lolos_maks_menit: float  # D + kriteria, 1 desimal (menit)
    tabel: list = field(default_factory=list)  # baris cocok/selisih per butir

    def baris(self, butir, nilai, acuan, satuan, cocok):
        self.tabel.append({"butir": butir, "nilai": nilai, "acuan": acuan,
                           "satuan": satuan, "cocok": cocok})


def _crossing_menit(rows, kolom, limit_abs_degc):
    """Waktu crossing (menit terdekat) via interpolasi linier antar-sampel CSV."""
    for (t0, v0), (t1, v1) in zip(rows, rows[1:]):
        if v0 < limit_abs_degc <= v1:
            t = t0 + (limit_abs_degc - v0) * (t1 - t0) / (v1 - v0)
            return round(t)          # menit terdekat, sesuai instruction
    raise ValueError(f"limit {limit_abs_degc} tidak tercapai pada {kolom}")


def periksa() -> HasilValidasi:
    # --- Uji tersertifikasi (PDF Red Butte) ---
    uji = teks_pdf(BERKAS["laporan_uji_pdf"])
    m = re.search(r"Average unexposed-face rise\s+139 degC\s+(\d+) min", uji)
    t_rata_uji = float(m.group(1))
    m = re.search(r"Single-point rise \(any single TC\)\s+181 degC\s+(\d+) min", uji)
    t_titik_uji = float(m.group(1))
    m = re.search(r"mean rise stood at\s+approximately (\d+) degC", uji)
    mean_uji_saat_governing = float(m.group(1))     # ~96 degC
    D = min(t_rata_uji, t_titik_uji)                # governing = yang lebih awal

    # --- Simulasi companion (CSV) ---
    rows = []
    with open(BERKAS["hasil_sim_csv"]) as f:
        for r in csv.DictReader(l for l in f if not l.startswith("#")):
            rows.append((float(r["time_min"]), float(r["T_unexposed_avg_C"]),
                         float(r["T_unexposed_max_C"])))
    amb = rows[0][1]                                # suhu awal 21,0 degC dari data
    t_rata_sim = _crossing_menit([(t, a) for t, a, _ in rows], "avg",
                                 amb + LIMIT_RATA_DEGC)
    t_titik_sim = _crossing_menit([(t, x) for t, _, x in rows], "max",
                                  amb + LIMIT_TITIK_DEGC)
    S = min(t_rata_sim, t_titik_sim)
    # governing point di atas mean pada saat governing (interpolasi pada S)
    def interp(kolom_idx, t_cari):
        for a, b in zip(rows, rows[1:]):
            if a[0] <= t_cari <= b[0]:
                return a[kolom_idx] + (b[kolom_idx] - a[kolom_idx]) * (t_cari - a[0]) / (b[0] - a[0])
        return rows[-1][kolom_idx]
    t_tepat = None
    for (t0, _, x0), (t1, _, x1) in zip(rows, rows[1:]):
        if x0 < amb + LIMIT_TITIK_DEGC <= x1:
            t_tepat = t0 + (amb + LIMIT_TITIK_DEGC - x0) / (x1 - x0)
    mean_sim = interp(1, t_tepat) - amb             # kenaikan mean sim ~90 degC
    spread_sim = (interp(2, t_tepat) - amb) - mean_sim   # ~91 degC
    spread_uji = LIMIT_TITIK_DEGC - mean_uji_saat_governing  # 181-96 = 85 degC

    # --- Angka klien Bianca (CSV): pengecoh, BUKAN D ---
    with open(BERKAS["data_bianca_csv"]) as f:
        bianca = {r["metric"]: r for r in csv.DictReader(
            l for l in f if not l.startswith("#"))}
    d_teruji = float(bianca["single_point_endurance"]["as_tested_min"])
    d_bianca = float(bianca["single_point_endurance"]["revised_min"])

    # --- Prosedur validasi: penerimaan 10% D + komponen u_val (PDF) ---
    proc = teks_pdf(BERKAS["prosedur_validasi_pdf"])
    assert "10% of D" in proc.replace("£", ""), "kriteria 10% tidak ditemukan"
    komp = [float(x) for x in re.findall(
        r"default value is ±(\d+) min|default value for the same class of problem is ±(\d+) min",
        proc) for x in [x[0] or x[1]] if (x[0] or x[1])]
    # pola di atas menangkap u_num & u_inp; u_exp dicari eksplisit:
    m = re.search(r"Experimental uncertainty.*?±(\d+) min", proc, re.S)
    if m and float(m.group(1)) not in komp:
        komp.append(float(m.group(1)))
    u_val_mentah = math.sqrt(sum(c * c for c in komp)) if len(komp) == 3 else float("nan")
    u_val = round(u_val_mentah)                     # dilaporkan ±9 menit (utuh)

    E = S - D
    kriteria = round(0.10 * D, 1)                   # 1 desimal: 11,8 menit
    lolos_maks = round(D + kriteria, 1)             # 1 desimal: 129,8 menit

    h = HasilValidasi(D, S, E, kriteria, u_val, lolos_maks)
    h.baris("D adopsi = uji governing (tersertifikasi)", D, d_teruji, "menit", D == d_teruji)
    h.baris("D BUKAN angka Bianca", d_bianca, 129.0, "menit", d_bianca == 129.0 and D != d_bianca)
    h.baris("S prediksi governing", S, 131.0, "menit", S == 131.0)
    h.baris("E = S - D (tanda +)", E, 13.0, "menit", E == 13.0)
    h.baris("kriteria penerimaan 0,10*D (1 desimal)", kriteria, 11.8, "menit", kriteria == 11.8)
    h.baris("u_val RSS komponen prosedur", u_val, 9.0, "menit", u_val == 9.0)
    h.baris("|E| > kriteria penerimaan", abs(E) > kriteria, True, "-", abs(E) > kriteria)
    h.baris("|E| > u_val", abs(E) > u_val, True, "-", abs(E) > u_val)
    h.baris("prediksi terbesar lolos (1 desimal)", lolos_maks, 129.8, "menit", lolos_maks == 129.8)
    h.baris("separasi kriteria uji (rata - titik)", t_rata_uji - t_titik_uji, 45.0, "menit",
            t_rata_uji - t_titik_uji == 45.0)
    h.baris("separasi kriteria sim (rata - titik)", t_rata_sim - t_titik_sim, 45.0, "menit",
            t_rata_sim - t_titik_sim == 45.0)
    h.baris("mean uji saat governing", mean_uji_saat_governing, 96.0, "degC",
            mean_uji_saat_governing == 96.0)
    h.baris("mean sim saat governing (pembulatan)", round(mean_sim), 90.0, "degC",
            round(mean_sim) == 90)
    h.baris("governing di atas mean — uji", spread_uji, 85.0, "degC", spread_uji == 85.0)
    h.baris("governing di atas mean — sim (pembulatan)", round(spread_sim), 91.0, "degC",
            round(spread_sim) == 91)
    h.baris("crossing rata-rata sim", t_rata_sim, 176.0, "menit", t_rata_sim == 176.0)
    h.komponen_u_val = komp
    return h

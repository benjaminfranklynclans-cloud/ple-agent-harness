"""Pemeriksa fire-solve-convergence — disposisi solve transien api gurun.

Sumber NYATA: log solver attempt 3 (Mulshi), controlDict terkirim, controlDict
acuan firma, dan studi 3-grid (basis proyeksi biaya + benchmark grid halus).

Hitungan deterministik:
- puffing Cetegen-Ahmed versi standar firma: f = 1,5 * D^(-1/2) Hz (D dalam m)
  -> D=3,0 m: f=0,8660 Hz, T=1,1547 s; log mengutip T=1,15 s -> kesepakatan 0,41%.
- blok otorisasi: writeInterval = nilai 4-desimal TERBESAR yang masih memberi
  >=25 sampel/periode (floor ke 4 desimal dari T/25 = 0,046188 -> 0,0461 s);
  endTime = waktu 2-desimal TERKECIL yang menampung transient (~8 s, dari studi
  3-grid) + 20 periode (ceil ke 2 desimal dari 31,094 -> 31,10 s).
- biaya proyeksi: benchmark grid halus 40,00 s dalam 5 j 45 m -> per kasus
  5,75 j * 31,09401/40,00 = 4,47 j = 4 j 28 m; matriks 6 kasus = 26 j 49 m.
- konvergensi attempt 3: residual awal blok terakhir vs toleransi yang sudah
  DILONGGARKAN di log (Ux 1e-4, p 1e-5) -> plateau DI ATAS toleransi = tidak
  konvergen; perubahan residual antar-blok akhir dihitung, bukan ditebak.

JATAH MODEL: vonis "tidak ada solusi steady", kesesuaian item setup lain
(radiasi/closure/inlet/roughness), kelayakan basis proyeksi untuk mesh
konjugat produksi, bahasa stamp & blok reviewer.
"""
from __future__ import annotations

import math
import re
from dataclasses import dataclass, field

from .sumber import BERKAS

JATAH_MODEL = [
    "vonis ketiadaan solusi steady & interpretasi plateau sebagai puffing fisik",
    "disposisi item non-konform lain (radiasi, closure LES, inlet, roughness)",
    "penilaian basis proyeksi biaya untuk mesh konjugat produksi (bobot kriteria 10)",
    "bahasa stamp, blok reviewer/stamp, kop nota",
]

D_API_M = 3.0          # segmen depan api (m) — dari studi 3-grid & log
SAMPEL_PER_PERIODE = 25
PERIODE_MINIMUM = 20


def frekuensi_puffing_hz(d_m: float = D_API_M) -> float:
    """Cetegen-Ahmed versi Modeling Standards rev4: f = 1,5 * D^(-1/2) Hz."""
    return 1.5 * d_m ** -0.5


def _parse_dict(teks: str) -> dict:
    """Parser entri sederhana controlDict OpenFOAM (kunci nilai;)."""
    out = {}
    for kunci in ("startFrom", "endTime", "deltaT", "adjustTimeStep",
                  "writeControl", "writeInterval", "maxCo", "maxDeltaT"):
        m = re.search(rf"^\s*{kunci}\s+([^;]+);", teks, re.M)
        if m:
            out[kunci] = m.group(1).strip()
    return out


def _hm(total_menit: float) -> str:
    j = int(total_menit // 60); m = int(round(total_menit - 60 * j))
    return f"{j} j {m} m"


@dataclass
class HasilSolve:
    tabel: list = field(default_factory=list)

    def baris(self, butir, nilai, acuan, satuan, cocok):
        self.tabel.append({"butir": butir, "nilai": nilai, "acuan": acuan,
                           "satuan": satuan, "cocok": cocok})


def periksa() -> HasilSolve:
    log = BERKAS["log_attempt3"].read_text(errors="replace")
    grid = BERKAS["studi_3grid"].read_text(errors="replace")
    terkirim = _parse_dict(BERKAS["controldict_terkirim"].read_text())
    acuan_dict = _parse_dict(BERKAS["controldict_acuan"].read_text())

    h = HasilSolve()
    # --- puffing ---
    f = frekuensi_puffing_hz(); T = 1.0 / f
    m = re.search(r"matching period of ~([\d.]+) s", log)
    T_log = float(m.group(1))                        # 1,15 s dikutip attempt 3
    sepakat = abs(T - T_log) / T_log * 100.0         # persen
    h.baris("frekuensi puffing (2 desimal)", round(f, 2), 0.87, "Hz", round(f, 2) == 0.87)
    h.baris("periode puffing (2 desimal)", round(T, 2), 1.15, "s", round(T, 2) == 1.15)
    h.baris("kesepakatan prediksi vs log", round(sepakat, 2), 0.41, "%",
            abs(round(sepakat, 2) - 0.41) <= 0.01)

    # --- blok otorisasi ---
    wi = math.floor((T / SAMPEL_PER_PERIODE) * 10000) / 10000   # 0,0461 s
    m = re.search(r"initial transient cleared by t ~ ([\d.]+) s", grid)
    t_transient = float(m.group(1))                              # 8 s
    end_mentah = t_transient + PERIODE_MINIMUM * T               # 31,09401 s
    end_time = math.ceil(end_mentah * 100) / 100                 # 31,10 s
    h.baris("write interval otorisasi (4 desimal)", wi, 0.0461, "s", wi == 0.0461)
    h.baris("end time otorisasi (2 desimal)", end_time, 31.10, "s", end_time == 31.10)
    h.baris("maxCo acuan", float(acuan_dict["maxCo"]), 0.9, "-", float(acuan_dict["maxCo"]) == 0.9)
    h.baris("maxDeltaT acuan", float(acuan_dict["maxDeltaT"]), 0.01, "s",
            float(acuan_dict["maxDeltaT"]) == 0.01)
    h.baris("startFrom acuan", acuan_dict["startFrom"], "latestTime", "-", acuan_dict["startFrom"] == "latestTime")
    h.baris("writeControl acuan", acuan_dict["writeControl"], "adjustableRunTime", "-",
            acuan_dict["writeControl"] == "adjustableRunTime")
    # blok terkirim (Mulshi) — selisih per entri
    h.baris("terkirim endTime (iterasi)", terkirim.get("endTime"), "2000", "-", terkirim.get("endTime") == "2000")
    h.baris("terkirim adjustTimeStep", terkirim.get("adjustTimeStep"), "no", "-",
            terkirim.get("adjustTimeStep") == "no")
    h.baris("terkirim deltaT tetap", float(terkirim["deltaT"]), 0.01, "s", float(terkirim["deltaT"]) == 0.01)
    h.baris("terkirim writeControl", terkirim.get("writeControl"), "timeStep", "-",
            terkirim.get("writeControl") == "timeStep")
    h.baris("terkirim tanpa maxCo/maxDeltaT", ("maxCo" not in terkirim and "maxDeltaT" not in terkirim),
            True, "-", "maxCo" not in terkirim and "maxDeltaT" not in terkirim)

    # --- residual attempt 3: blok Time terakhir vs toleransi longgar di log ---
    blok = re.findall(r"Solving for (\w+), Initial residual = ([\d.e-]+), Final residual = ([\d.e-]+)",
                      log)
    terakhir = {}
    for nama, awal, _akhir in blok:
        terakhir[nama] = float(awal)                 # entri terakhir menang
    tol = {"Ux": 1e-4, "p": 1e-5}                    # sesudah pelonggaran iter 500/700
    for nama, ambang in tol.items():
        h.baris(f"residual awal akhir {nama} > toleransi longgar (tidak konvergen)",
                terakhir[nama], ambang, "-", terakhir[nama] > ambang)
    # perubahan antar-iterasi: residual Ux pada dua blok Time terakhir
    ux_seq = [float(a) for n, a, _ in blok if n == "Ux"]
    h.perubahan_ux_akhir = (ux_seq[-1] - ux_seq[-2]) / ux_seq[-2] * 100.0

    # --- biaya (basis proyeksi firma dari benchmark grid halus) ---
    m = re.search(r"Wall-clock \(borrego \+ cloud burst\)\s*: (\d+)h (\d+)m", grid)
    bench_menit = int(m.group(1)) * 60 + int(m.group(2))         # 345 menit / 40,00 s
    per_kasus_jam = (bench_menit / 60.0) * end_mentah / 40.00
    per_kasus = _hm(per_kasus_jam * 60)
    matriks = _hm(per_kasus_jam * 6 * 60)
    h.baris("wall clock 1 kasus otorisasi", per_kasus, "4 j 28 m", "-", per_kasus == "4 j 28 m")
    h.baris("wall clock matriks 6 kasus", matriks, "26 j 49 m", "-", matriks == "26 j 49 m")
    m = re.search(r"Wall clock\s*: (\d+)h (\d+)m.*?User CPU-hours\s*: ([\d.]+)", log, re.S)
    att_menit = int(m.group(1)) * 60 + int(m.group(2)); cpu = float(m.group(3))
    h.baris("attempt 3 wall clock", _hm(att_menit), "6 j 41 m", "-", _hm(att_menit) == "6 j 41 m")
    h.baris("attempt 3 CPU-hours", cpu, 424.3, "CPU-hour", cpu == 424.3)
    lebih = _hm(att_menit - per_kasus_jam * 60)
    h.baris("attempt 3 lebih dari 1 kasus otorisasi", lebih, "2 j 13 m", "-", lebih == "2 j 13 m")
    h.baris("rasio attempt 3 / 1 kasus (2 desimal)", round(att_menit / (per_kasus_jam * 60), 2),
            1.50, "x", round(att_menit / (per_kasus_jam * 60), 2) == 1.50)
    dt_halus = float(re.findall(r"Time-step average\s+: ([\d.e-]+) s", grid)[-1])
    h.baris("dt rata-rata grid halus benchmark", dt_halus, 0.0022, "s", dt_halus == 0.0022)
    h.per_kasus_jam = per_kasus_jam
    return h

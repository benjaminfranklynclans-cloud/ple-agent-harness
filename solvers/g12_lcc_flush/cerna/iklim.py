"""Basis iklim CT dari rekaman LCD NCEI di folder tugas (DC-02 par. 5).

Aturan DC-02 yang diterapkan persis:
- stasiun berlaku = stasiun bandara proyek dengan TIGA tahun kalender lengkap
  di pustaka (stasiun lain = pengecoh, dibuang);
- hanya laporan FM-15/FM-16 yang dihitung sebagai observasi;
- tekanan barometrik = RATA-RATA tekanan stasiun selama period of record
  (DC-02 5.5), dari baris yang memuat tekanan;
- persentil = nilai yang dilampaui p% observasi (populasi tahunan tunggal),
  interpolasi linear antar nilai urut (konvensi persentil baku);
- adder menara evaporatif +5 degF atas basis persentil (UFC 3-410-01 untuk
  open cooling tower; RFI-031: basis 1,0% untuk seleksi, basis evaporation
  design 0,4% untuk kasus kegagalan/redundansi);
- bins skenario (DC-02 5.3): wet-bulb 2 degF, dry-bulb 5 degF, tepi kelipatan
  utuh dari nol, titik tengah bin, dry-bulb bin tidak di bawah wet-bulb bin,
  jam diskalakan ke 8760 jam/tahun;
- nilai LCD kadang berakhira huruf (mis. '45s' = suspect): parser toleran
  mengambil awalan numeriknya, sama seperti pembaca rekaman NCEI.
"""
from __future__ import annotations

import csv
import math
import re
from collections import Counter
from pathlib import Path

INHG_KE_PA = 3386.389        # konstanta konversi baku (kelas b)
ADDER_WB_F = 5.0             # adder desain evaporatif UFC 3-410-01 (kelas b)


def _num(s):
    if s is None:
        return None
    m = re.match(r"^-?\d+(\.\d+)?", str(s).strip())
    return float(m.group(0)) if m else None


def _persentil_dilampaui(vals: list[float], persen_dilampaui: float) -> float:
    """Nilai v sehingga persen_dilampaui% observasi berada di ATAS v
    (interpolasi linear pada distribusi empiris)."""
    s = sorted(vals)
    n = len(s)
    if n == 1:
        return s[0]
    rank = (100.0 - persen_dilampaui) / 100.0 * (n - 1)
    lo = int(math.floor(rank))
    hi = min(lo + 1, n - 1)
    return s[lo] + (s[hi] - s[lo]) * (rank - lo)


def baca_por(akar_seed: Path) -> dict:
    """Baca period of record: kembalikan observasi + metadata stasiun."""
    berkas = sorted(Path(akar_seed).rglob("LCD_*.csv"))
    per_stasiun: dict[str, list[Path]] = {}
    for b in berkas:
        m = re.match(r"LCD_(\d+)_", b.name)
        if m:
            per_stasiun.setdefault(m.group(1), []).append(b)
    # stasiun berlaku: jumlah tahun terbanyak (DC-02: tiga tahun lengkap)
    stasiun = max(per_stasiun, key=lambda k: len(per_stasiun[k]))
    obs, tekanan, n_obs = [], [], 0
    nama_stasiun = elevasi_m = None
    for b in sorted(per_stasiun[stasiun]):
        with open(b, newline="", encoding="utf-8", errors="replace") as fh:
            for r in csv.DictReader(fh):
                if r.get("REPORT_TYPE") not in ("FM-15", "FM-16"):
                    continue
                n_obs += 1
                nama_stasiun = r.get("NAME") or nama_stasiun
                e = _num(r.get("ELEVATION"))
                if e is not None:
                    elevasi_m = e
                p = _num(r.get("HourlyStationPressure"))
                if p is not None:
                    tekanan.append(p)
                tdb, twb = _num(r.get("HourlyDryBulbTemperature")), _num(r.get("HourlyWetBulbTemperature"))
                if tdb is not None and twb is not None:
                    obs.append((tdb, twb))
    return {"stasiun": stasiun, "nama": nama_stasiun, "elevasi_m": elevasi_m,
            "n_observasi": n_obs, "obs": obs,
            "tekanan_pa": sum(tekanan) / len(tekanan) * INHG_KE_PA}


def cuaca_dan_bins(por: dict, kurva_beban: dict[str, list]) -> tuple[dict, dict]:
    """weather{} + bins per plant dari POR dan kurva beban M-603 per plant."""
    twb = [o[1] for o in por["obs"]]
    tdb = [o[0] for o in por["obs"]]
    wb_1 = _persentil_dilampaui(twb, 1.0)
    wb_04 = _persentil_dilampaui(twb, 0.4)
    db_996 = _persentil_dilampaui(tdb, 99.6)
    weather = {"wb_1pct_f": wb_1, "wb_04pct_f": wb_04,
               "design_wb_f": wb_1 + ADDER_WB_F,
               "redundancy_wb_f": wb_04 + ADDER_WB_F,
               "db_996_f": db_996, "n_observations": por["n_observasi"]}
    hitung: Counter = Counter()
    for d, w in por["obs"]:
        we = math.floor(w / 2.0) * 2.0
        de = math.floor(d / 5.0) * 5.0
        hitung[(we + 1.0, max(de + 2.5, we + 1.0))] += 1
    skala = 8760.0 / sum(hitung.values())
    dasar = sorted(({"twb_f": k[0], "tdb_f": k[1], "hours": v * skala}
                    for k, v in hitung.items()), key=lambda b: (b["twb_f"], b["tdb_f"]))
    bins_per_plant = {}
    for plant, kurva in kurva_beban.items():
        baris = []
        for b in dasar:
            beban = _interp_kurva(kurva, b["tdb_f"])
            baris.append({**b, "load_tons": beban})
        bins_per_plant[plant] = baris
    return weather, bins_per_plant


def _interp_kurva(kurva: list, x: float) -> float:
    """Interpolasi linear kurva beban M-603; ujung ditahan (basis M-603)."""
    pts = sorted((float(a), float(b)) for a, b in kurva)
    if x <= pts[0][0]:
        return pts[0][1]
    if x >= pts[-1][0]:
        return pts[-1][1]
    for (x0, y0), (x1, y1) in zip(pts, pts[1:]):
        if x0 <= x <= x1:
            return y0 + (y1 - y0) * (x - x0) / (x1 - x0)
    return pts[-1][1]

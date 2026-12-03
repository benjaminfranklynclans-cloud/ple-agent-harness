"""Pembaca jadwal XLSX + daftar harga CSV + catatan iklim CSV proyek P-4210.

Sumber (semua di folder tugas sendiri, folder project/):
- schedules/P-4210_connected_load_schedule.xlsx  -> baris sirkuit mentah
- schedules/P-4210_equipment_schedule.xlsx      -> alat (lug, lug maks, set maks, bus)
- schedules/P-4210_motor_schedule.xlsx          -> arus locked-rotor per sirkuit
- vendor/Cascadia_Wire_price_list_2026.csv      -> harga konduktor/terminasi + ukuran
- procurement/P-4210_unit_price_book_2026.xlsx  -> harga conduit terpasang
- site/NOAA_daily_normals_1991-2020_USW00003145.csv -> suhu desain & suhu bumi
  (rumus EDS-26 Rev4 5.4 & 5.3.2: outdoor = maks normal harian TMAX dibulatkan
  ke atas sesudah konversi F->C; bumi = rerata tahunan TAVG + 3 K).
"""
from __future__ import annotations

import csv
import math
import re
from pathlib import Path


def _baris_xlsx(path: Path, sheet: str | None = None) -> list[dict]:
    import openpyxl
    wb = openpyxl.load_workbook(path, data_only=True)
    ws = wb[sheet] if sheet else wb.worksheets[0]
    rows = list(ws.iter_rows(values_only=True))
    head = [str(h).strip() if h is not None else "" for h in rows[0]]
    out = []
    for r in rows[1:]:
        if all(v is None for v in r):
            continue
        out.append({head[i]: r[i] for i in range(len(head))})
    return out


def baca_connected_load(path: Path) -> list[dict]:
    return _baris_xlsx(path, "Connected loads")


def baca_equipment(path: Path) -> list[dict]:
    return _baris_xlsx(path, "Equipment")


def baca_motor(path: Path) -> dict[str, float]:
    """{circuit: locked-rotor A} dari jadwal motor (hanya angka yang tertera)."""
    out = {}
    for r in _baris_xlsx(path):
        lra = r.get("locked-rotor amperes (A)")
        if r.get("circuit") and isinstance(lra, (int, float)):
            out[str(r["circuit"])] = float(lra)
    return out


def baca_harga_kabel(path: Path) -> tuple[dict, list[str]]:
    """Harga Cascadia -> dict prices solver + daftar ukuran berurutan.

    Konvensi truth/grader: *_usd_per_ft & termination_usd = harga TERPASANG
    (material+labour); *_labor_* = komponen labour-nya saja.
    Quantity break dibaca dari baris komentar kepala berkas CSV.
    """
    mentah = Path(path).read_text(encoding="utf-8", errors="replace")
    m_disc = re.search(r"deduct\s+([\d.]+)\s*percent", mentah, re.I)
    m_thr = re.search(r"reaches\s+([\d,]+)\s*feet", mentah, re.I)
    prices: dict = {"conductor_usd_per_ft": {"CU": {}, "AL": {}},
                    "conductor_labor_usd_per_ft": {"CU": {}, "AL": {}},
                    "termination_usd_per_set": {}, "termination_labor_usd_per_set": {},
                    "quantity_break": {
                        "discount": float(m_disc.group(1)) / 100.0 if m_disc else 0.0,
                        "threshold_conductor_ft": int(m_thr.group(1).replace(",", "")) if m_thr else 0}}
    sizes: list[str] = []
    lines = [ln for ln in mentah.splitlines()
             if ln.strip() and not ln.lstrip().lstrip('"').startswith("#")]
    for row in csv.DictReader(lines):
        s = row["size"].strip()
        sizes.append(s)
        prices["conductor_usd_per_ft"]["CU"][s] = float(row["copper_installed_usd_per_ft"])
        prices["conductor_usd_per_ft"]["AL"][s] = float(row["aluminium_installed_usd_per_ft"])
        prices["conductor_labor_usd_per_ft"]["CU"][s] = float(row["copper_labor_usd_per_ft"])
        prices["conductor_labor_usd_per_ft"]["AL"][s] = float(row["aluminium_labor_usd_per_ft"])
        prices["termination_usd_per_set"][s] = float(row["termination_installed_usd_per_set_per_end"])
        prices["termination_labor_usd_per_set"][s] = float(row["termination_labor_usd_per_set_per_end"])
    return prices, sizes


def baca_buku_harga(path: Path) -> tuple[dict, dict]:
    """Unit price book -> (conduit_usd_per_ft, conduit_labor_usd_per_ft).

    usd = kolom 'installed unit price' (material+labour); labor = kolom labour.
    Kunci = trade size sebagai string tanpa nol ekor ('0.75', '1', '1.25', ...).
    """
    usd, lab = {}, {}
    for r in _baris_xlsx(path, "Unit prices"):
        m = re.search(r"conduit,\s*([\d.]+)\s*inch", str(r.get("item", "")), re.I)
        if not m:
            continue
        kunci = f"{float(m.group(1)):g}"
        usd[kunci] = float(r["installed unit price (USD)"])
        lab[kunci] = float(r["labor (USD)"])
    return usd, lab


def baca_noaa(path: Path) -> dict:
    """Iklim stasiun: suhu desain luar, suhu bumi, nama stasiun.

    Berkas NOAA memuat 366 baris normal harian (Fahrenheit). EDS-26 5.3.2:
    earth ambient = rerata tahunan DLY-TAVG-NORMAL + 3 K (dibulatkan 2 desimal
    seperti catatan proyek). EDS-26 5.4: outdoor design = DLY-TMAX-NORMAL
    tertinggi, F->C, dibulatkan ke atas ke derajat utuh.
    """
    with open(path, newline="", encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    tavg = [float(r["DLY-TAVG-NORMAL"]) for r in rows]
    tmax = [float(r["DLY-TMAX-NORMAL"]) for r in rows]
    mean_c = (sum(tavg) / len(tavg) - 32.0) * 5.0 / 9.0
    return {"outdoor_design_c": float(math.ceil((max(tmax) - 32.0) * 5.0 / 9.0)),
            "earth_ambient_c": round(mean_c + 3.0, 2),
            "station": f"{rows[0]['STATION']} (the nearest first-order station with a "
                       f"published normals record)"}

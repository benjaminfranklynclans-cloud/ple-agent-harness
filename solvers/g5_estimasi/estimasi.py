"""Mesin rekonsiliasi estimasi G5 — engineers-estimate-check.

Alur deterministik:
1. Baca DSR_Ph3_Engineers_Estimate.xlsx (sheet 'Estimate') dengan openpyxl;
   hitung ulang SETIAP baris sebagai kuantitas x harga satuan dalam Decimal
   (rumus sel tidak dipercaya; nilai dihitung dari C dan E).
2. Rekonsiliasi Section 2 lawan plans (rencana.py) dan jadwal terbit
   (jadwal.py), dengan aturan instruction:
   - panjang pipa = ceiling ke foot utuh pada total per diameter;
   - bila plans tidak memberi dimensi/stationing untuk baris yang sudah ada,
     kuantitas bawaan BERDIRI;
   - bila jadwal menulis "Actual", nilai bawaan BERDIRI;
   - item tanpa padanan di jadwal DITANDAI, nilai bawaan tetap, tanpa nilai baru;
   - pekerjaan di plans yang hilang dari estimasi MASUK rekonsiliasi (2.03).
3. Subtotal Section 2 terkoreksi; total konstruksi = subtotal semua section
   dengan Section 2 diganti versi terkoreksi; bond = total konstruksi +
   tunjangan lump sum (Addendum 11.05; 11.02 owner-carried per 11.06),
   dibulatkan ke atas ke $1.000 berikutnya (Sec. 12.02).
"""
from __future__ import annotations

import re
from decimal import Decimal
from pathlib import Path

import openpyxl

from . import rencana
from .jadwal import JADWAL_SEKSI2, TUNJANGAN_LUMP_SUM
from .uang import D, ceiling_foot, ceiling_ratusan_ribu_bond, ekstensi

FILES = (Path(__file__).resolve().parents[2] / "tasks-dev" / "tasks" /
         "engineers-estimate-check" / "environment" / "files")
ESTIMATE_XLSX = FILES / "Cost Estimates" / "DSR_Ph3_Engineers_Estimate.xlsx"

_ITEM_RE = re.compile(r"^\d+\.\d+$")
_SECT_RE = re.compile(r"^SECTION\s+(\d+)")
_SUM_RE = re.compile(r"SUM\(F(\d+):F(\d+)\)")


def baca_estimasi(path: Path = ESTIMATE_XLSX) -> list[dict]:
    """Baca semua baris item estimasi; hitung extended cost sendiri (Decimal).

    Rumus harga khusus yang didukung persis seperti di berkas: item 1.16
    '=ROUND(0.015*SUM(F7:F13),2)' (SWPPP 1.5% dari item 1.01 s.d. 1.14).
    Baris subtotal/header dilewati; section dilacak dari header 'SECTION n'.
    """
    wb = openpyxl.load_workbook(path, data_only=False)
    ws = wb["Estimate"]
    baris: list[dict] = []
    per_baris: dict[int, Decimal] = {}   # nomor baris excel -> extended cost
    section = None
    for row in ws.iter_rows(min_row=1, max_row=ws.max_row):
        a = row[0].value
        if isinstance(a, str) and _SECT_RE.match(a.strip()):
            section = int(_SECT_RE.match(a.strip()).group(1))
            continue
        if not (isinstance(a, str) and _ITEM_RE.match(a.strip())):
            continue
        qty_raw, unit, price_raw = row[2].value, row[3].value, row[4].value
        if isinstance(price_raw, str) and price_raw.startswith("="):
            m = _SUM_RE.search(price_raw)
            if not m:
                raise ValueError(f"rumus harga tak dikenal di baris {row[0].row}: {price_raw}")
            dasar = sum(per_baris[r] for r in range(int(m.group(1)), int(m.group(2)) + 1))
            price = (D("0.015") * dasar).quantize(D("0.01"))
        else:
            price = D(price_raw)
        ext = ekstensi(qty_raw, price)
        per_baris[row[0].row] = ext
        baris.append({
            "section": section, "item": a.strip(), "deskripsi": row[1].value,
            "qty": D(qty_raw), "unit": unit, "harga": price, "ext": ext,
            "baris_excel": row[0].row,
        })
    return baris


def subtotal_section(baris: list[dict], section: int) -> Decimal:
    """Subtotal satu section dari baris-baris itemnya (Decimal eksak)."""
    return sum((b["ext"] for b in baris if b["section"] == section), Decimal("0"))


def rekonsiliasi_seksi2(baris: list[dict]) -> list[dict]:
    """Bangun baris Section 2 TERKOREKSI: qty, harga, ext, status, sumber.

    Status: 'tetap' (bawaan berdiri), 'berubah', 'baru' (hilang dari estimasi,
    ada di plans), 'dihapus' (tidak sah menurut plans), 'ditandai' (flag,
    nilai bawaan tetap).
    """
    asal = {b["item"]: b for b in baris if b["section"] == 2}
    out: list[dict] = []

    def tambah(item, qty, harga, status, sumber, ket=""):
        out.append({"item": item, "qty": D(qty), "unit": JADWAL_SEKSI2[item][1],
                    "harga": D(harga), "ext": ekstensi(qty, harga),
                    "status": status, "sumber": sumber, "ket": ket})

    # --- Pipa RCP: ceiling pada total per diameter (HGL + Line B R14) ---
    per_dia = rencana.panjang_pipa_per_diameter()
    for item, dia in (("2.04", 36), ("2.06", 48), ("2.08", 60)):
        qty_baru = ceiling_foot(per_dia[dia])
        status = "tetap" if D(qty_baru) == asal[item]["qty"] else "berubah"
        tambah(item, qty_baru, JADWAL_SEKSI2[item][2], status,
               "C-8 + HGL Pipe Schedule",
               f"total persis {per_dia[dia]} LF -> ceiling {qty_baru} LF")

    # --- 2.03 BARU: outlet 30" RCP C-9, hilang dari estimasi terbit ---
    pjg = rencana.panjang_outlet_c9_lf()
    tambah("2.03", ceiling_foot(pjg), JADWAL_SEKSI2["2.03"][2], "baru",
           "C-9", f"(2,851.00 - 2,850.75) / 0.25% = {pjg} LF")

    # --- Struktur: 2.35 (48") gugur; 2.36 (60") + 2.38 (kelebihan kedalaman) ---
    mh = rencana.manhole_c8()
    tambah("2.35", 0, JADWAL_SEKSI2["2.35"][2], "dihapus", "C-8",
           "semua manhole C-8 berdiameter 5 ft (60 in); tidak ada manhole 48 in")
    tambah("2.36", len(mh), JADWAL_SEKSI2["2.36"][2], "baru", "C-8",
           "manhole: " + ", ".join(m["id"] for m in mh))
    tambah("2.38", rencana.kelebihan_kedalaman_vf(), JADWAL_SEKSI2["2.38"][2],
           "baru", "C-8",
           "kedalaman > langit-langit 10 ft (item 2.36), per VF")

    # --- Baris lain Section 2: bawaan berdiri (termasuk flag & 'Actual') ---
    for item, b in asal.items():
        if item in {x["item"] for x in out}:
            continue
        status, ket = "tetap", "plans tak memberi dimensi/stationing baru; bawaan berdiri"
        if item == "2.30":
            status = "ditandai"
            ket = ("curb inlet Type G per SD-305 (C-8); jadwal hanya Type A/B/"
                   "combination -> ditandai, nilai bawaan tetap di subtotal")
        if item == "2.45":
            ket = "jadwal menulis 'Actual' -> nilai bawaan berdiri"
        out.append({"item": item, "qty": b["qty"], "unit": b["unit"],
                    "harga": b["harga"], "ext": b["ext"], "status": status,
                    "sumber": "estimasi terbit" if status == "tetap" else "C-8 / jadwal",
                    "ket": ket})
    return sorted(out, key=lambda x: x["item"])


def subtotal_seksi2_terkoreksi(baris_terkoreksi: list[dict]) -> Decimal:
    """Jumlah extended cost semua baris Section 2 terkoreksi."""
    return sum((b["ext"] for b in baris_terkoreksi), Decimal("0"))


def hitung_bond(baris: list[dict], subtotal_s2_baru: Decimal) -> dict:
    """Total bond: konstruksi (S2 terkoreksi) + lump sum, lalu ceiling $1.000.

    Item 11.02 (8% design/inspection) TIDAK diterapkan: owner-carried di luar
    estimasi bond per Addendum 11.06. Persentase bawaan 11.01/11.03 juga tidak
    dipakai: diganti lump sum yang disepakati per Addendum 11.05.
    """
    konstruksi = Decimal("0")
    for s in range(1, 9):
        konstruksi += subtotal_s2_baru if s == 2 else subtotal_section(baris, s)
    tunjangan = sum(TUNJANGAN_LUMP_SUM.values(), Decimal("0"))
    tak_bulat = konstruksi + tunjangan
    return {"konstruksi": konstruksi, "tunjangan": tunjangan,
            "tak_bulat": tak_bulat, "bulat": ceiling_ratusan_ribu_bond(tak_bulat)}


def ringkasan(path: Path = ESTIMATE_XLSX) -> dict:
    """Satu panggilan penuh: baca, rekonsiliasi, subtotal, bond."""
    baris = baca_estimasi(path)
    koreksi = rekonsiliasi_seksi2(baris)
    s2_baru = subtotal_seksi2_terkoreksi(koreksi)
    return {"baris_asal": baris, "seksi2_terkoreksi": koreksi,
            "subtotal_s2_asal": subtotal_section(baris, 2),
            "subtotal_s2_terkoreksi": s2_baru,
            "bond": hitung_bond(baris, s2_baru),
            "flag": rencana.FLAG_TANPA_PADANAN}

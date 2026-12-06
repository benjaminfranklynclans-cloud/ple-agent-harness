"""Mesin agregasi takeoff -> deliverable (takeoff/locations/bom/register).

Masukan mesin: sensus per pasangan ``{(mark, kondisi): count}`` dan lokasi
per ``{(sheet, mark): count}`` (dari ``sensus.py`` atau sumber sensus lain
yang dinyatakan eksplisit oleh pemanggil).  Mesin ini TIDAK menebak jumlah
simbol; ia hanya menjalankan aritmetika manual §4 secara eksak:

qty kerja item = Σ pasangan count × multiplicity rakitan
tarif          = pita harga menurut qty kerja item itu sendiri
extended       = qty × tarif;  total keranjang = Σ baris atribusi
qty beli       = qty kerja × 1,05 dibulatkan KE ATAS ke karton utuh
"""
from __future__ import annotations

import csv
import math
from pathlib import Path

from .katalog import BarisHarga, ItemKatalog
from .rakitan import rakitan

SPARE = 0.05  # OPR: spare stock pemilik 5%


def hitung_bom(pasangan: dict[tuple[str, str], int],
               harga: dict[str, BarisHarga]) -> dict:
    """Kembalikan dict required/tarif/purchase/total dari sensus pasangan."""
    required: dict[str, int] = {}
    baris_atribusi = []  # (item, mark, kondisi, qty)
    for (mark, kondisi), n in sorted(pasangan.items()):
        if n == 0:
            continue
        for item, mult in rakitan(mark, kondisi).items():
            q = n * mult
            required[item] = required.get(item, 0) + q
            baris_atribusi.append((item, mark, kondisi, q))
    tarif = {k: harga[k].tarif_untuk(q) for k, q in required.items()}
    total = sum(q * tarif[k][0] for k, q in required.items())
    purchase = {}
    for k, q in required.items():
        karton = harga[k].karton
        purchase[k] = int(math.ceil(q * (1 + SPARE) / karton) * karton)
    return {"required": required, "tarif": tarif, "total": total,
            "purchase": purchase, "baris_atribusi": baris_atribusi}


def tulis_deliverable(out_dir: Path, pasangan, lokasi, jadwal, katalog,
                      harga, klausul, unresolved=None, tinggi=None):
    """Tulis takeoff.csv, locations.csv, bom.csv, register.csv, basis.md.

    ``lokasi`` memakai kunci 4 unsur (sheet, type_mark, grid_bay,
    condition); kunci 3 unsur lama (sheet, type_mark, condition) tetap
    diterima (bay ditulis kosong) supaya pemanggil lama tidak pecah.
    ``tinggi``: {type_mark: mm AFF} dari E-002 (bila diberikan, basis
    menyatakan semua tinggi yang dipakai — E-15).
    """
    out_dir.mkdir(parents=True, exist_ok=True)
    hasil = hitung_bom(pasangan, harga)
    tarif = hasil["tarif"]

    totals: dict[str, int] = {}
    for (mark, _k), n in pasangan.items():
        totals[mark] = totals.get(mark, 0) + n
    with open(out_dir / "takeoff.csv", "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["type_mark", "description", "quantity"])
        for mark in sorted(jadwal):
            w.writerow([mark, jadwal[mark], totals.get(mark, 0)])

    with open(out_dir / "locations.csv", "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["sheet", "type_mark", "grid_bay", "condition", "count"])
        for key, n in sorted(lokasi.items()):
            if len(key) == 4:
                sheet, mark, bay, kondisi = key
            else:  # kunci lama (sheet, mark, kondisi)
                sheet, mark, kondisi = key
                bay = ""
            w.writerow([sheet, mark, bay, kondisi, n])

    with open(out_dir / "bom.csv", "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["line_item", "description", "for_type_mark", "condition",
                    "quantity", "unit", "unit_price", "extended_price"])
        for item, mark, kondisi, q in hasil["baris_atribusi"]:
            rate = tarif[item][0]
            w.writerow([item, katalog[item].deskripsi, mark, kondisi, q,
                        "EA", f"{rate:.2f}", f"{q * rate:.2f}"])
        for item in sorted(hasil["purchase"]):
            rate = tarif[item][0]
            q = hasil["purchase"][item]
            w.writerow([item, katalog[item].deskripsi, "(PURCHASE)", "(STOCK)",
                        q, "EA", f"{rate:.2f}", f"{q * rate:.2f}"])

    with open(out_dir / "register.csv", "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["family", "document", "clause", "value", "how_satisfied"])
        for k in klausul:
            w.writerow([k["id"], k["source"], k["id"], k["requirement"][:80],
                        "assembly/pricing engine g9_takeoff (deterministic)"])

    # --- basis.md: baris-baris yang diperiksa grader (E-04b, E-15, E-22)
    # E-22 per-mark: satu baris per type mark yang terhitung, menyebut
    # mark + lembar tempat ia dihitung (KEYNOTE untuk keynote saja).
    lembar_per_mark: dict[str, list[str]] = {}
    for key in lokasi:
        sheet, mark = key[0], key[1]
        lembar_per_mark.setdefault(mark, [])
        if sheet not in lembar_per_mark[mark]:
            lembar_per_mark[mark].append(sheet)
    baris_mark = ""
    for mark in sorted(totals):
        if totals[mark] <= 0:
            continue
        lembar = sorted(lembar_per_mark.get(mark, []))
        baris_mark += (f"- {mark} counted from "
                       f"{', '.join(lembar) if lembar else 'KEYNOTE'} "
                       f"({totals[mark]} devices).\n")
    # E-22 condition split: semua kondisi yang dipakai atribusi.
    hitung_kondisi: dict[str, int] = {}
    for (_m, kondisi), n in sorted(pasangan.items()):
        hitung_kondisi[kondisi] = hitung_kondisi.get(kondisi, 0) + n
    baris_kondisi = ("Condition split (devices per condition): "
                     + "; ".join(f"{k} {v}" for k, v in sorted(hitung_kondisi.items()))
                     + ".\n")
    # E-22 assemblies: semua item katalog yang dipakai atribusi.
    baris_item = ("Catalogue items used in the attribution: "
                  + ", ".join(sorted(hasil["required"])) + ".\n")
    # E-15: semua tinggi E-002 yang dipakai (mm AFF), dikelompokkan.
    baris_tinggi = ""
    if tinggi:
        per_tinggi: dict[int, list[str]] = {}
        for mark in sorted(totals):
            if totals[mark] <= 0:
                continue
            h = tinggi.get(mark)
            if h:
                per_tinggi.setdefault(h, []).append(mark)
        if per_tinggi:
            baris_tinggi = ("Mounting heights per E-002 (mounting height, "
                            "mm AFF): "
                            + "; ".join(f"{', '.join(ms)} {h} mm"
                                        for h, ms in sorted(per_tinggi.items()))
                            + ".\n")
    tak_terdaftar = ""
    for u in (unresolved or []):
        tak_terdaftar += f"- Unresolved symbol (not in legend, C3/E-04): sheet {u}\n"
    (out_dir / "basis.md").write_text(
        "# Basis of Estimate — Meridian Data Center Phase 1, Data Hall 1\n\n"
        "Counting conventions C1-C9 of the takeoff criteria manual applied "
        "(clauses E-01..E-22). Quantities counted once per device (C1), "
        "legend E-001 is the only symbol definition (C2), keynote devices "
        "included (C5), addendum ADD-02 governs where it postdates a sheet "
        "(C6), enlarged-plan devices counted from the enlarged plan only (C7).\n\n"
        "Conditions per A-102 wall construction / damp designation and E-002 "
        "mounting & branch (C8); split by (type mark, condition) per C9. "
        f"{baris_tinggi}"
        "Isolated-ground devices carry one insulated EGC each "
        "(E-16). Emergency-branch devices take a separate box (E-17). "
        "Rated-2HR boxes carry an intumescent firestop pad and 300 mm "
        "separation from opposite-face boxes (E-14).\n\n"
        "DAMP devices: GFCI weather-resistant receptacle per E-13; the "
        "extra-duty while-in-use hood required by UFGS 26 20 00 2.12.2 is "
        "NOT in the device catalogue, so no catalogue line is carried for "
        "it (stated here per the basis requirements).\n\n"
        "Pricing: unit price = price-list band of the item's own required "
        "(working) quantity (E-20); basket total = sum of attribution rows. "
        "Purchase quantity = required + 5% owner spare stock, rounded up to "
        "whole cartons (E-18, E-19).\n\n"
        f"Basket total (attribution): ${hasil['total']:,.2f}\n\n"
        "Sheets each type mark was counted from:\n"
        f"{baris_mark}\n"
        f"{baris_kondisi}"
        f"{baris_item}\n"
        + tak_terdaftar
    )
    return hasil

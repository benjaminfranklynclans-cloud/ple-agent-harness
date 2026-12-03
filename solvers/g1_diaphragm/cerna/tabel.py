"""Pembaca data tabel: XLSX, CSV, JSON — termasuk pemilih berkas USGS.

Fungsi: mengubah lembar XLSX menjadi list dict per baris (baris kepala dicari
dari nama kolom yang diharapkan, bukan diasumsikan baris pertama), CSV menjadi
list dict, dan JSON menjadi dict. Pemilih USGS: dari beberapa berkas output
USGS di folder tugas, pilih yang cocok dengan standar/risk-category/site-class
yang BERLAKU menurut dokumen kriteria — bukan yang terbaru namanya.

Masuk: path. Keluar: struktur Python polos (angka sebagai float bila bisa).
"""
from __future__ import annotations

import csv
import json
from pathlib import Path


def _num(v):
    """Ubah sel menjadi float bila memang angka; biarkan apa adanya bila teks."""
    if isinstance(v, (int, float)):
        return float(v)
    return v


def xlsx_baris(path, sheet: str | None = None, kepala: str | None = None) -> list[dict]:
    """Baris-baris satu lembar XLSX sebagai list dict.

    `kepala` = nama kolom yang menandai baris header (dicari di 12 baris
    pertama); bila None, baris non-kosong pertama dipakai sebagai header.
    """
    import openpyxl
    wb = openpyxl.load_workbook(str(path), data_only=True)
    ws = wb[sheet] if sheet else wb.worksheets[0]
    rows = [list(r) for r in ws.iter_rows(values_only=True)]
    hi = None
    for i, r in enumerate(rows[:12]):
        cells = [str(c).strip() if c is not None else "" for c in r]
        if kepala is None and any(cells):
            hi = i
            break
        if kepala is not None and kepala in cells:
            hi = i
            break
    if hi is None:
        raise ValueError(f"header {kepala!r} tak ketemu di {path}")
    head = [str(c).strip() if c is not None else f"col{j}"
            for j, c in enumerate(rows[hi])]
    out = []
    for r in rows[hi + 1:]:
        if all(c is None for c in r):
            continue
        out.append({head[j]: _num(c) for j, c in enumerate(r) if j < len(head)})
    return out


def xlsx_lembar(path) -> list[str]:
    """Nama-nama lembar sebuah workbook XLSX."""
    import openpyxl
    return openpyxl.load_workbook(str(path), data_only=True).sheetnames


def csv_baris(path) -> list[dict]:
    """Baris-baris CSV sebagai list dict (nilai numerik menjadi float)."""
    with open(path, newline="", encoding="utf-8-sig") as f:
        out = []
        for row in csv.DictReader(f):
            d = {}
            for k, v in row.items():
                try:
                    d[k] = float(v)
                except (TypeError, ValueError):
                    d[k] = v
            out.append(d)
        return out


def json_baca(path) -> dict:
    """Baca berkas JSON menjadi dict."""
    return json.loads(Path(path).read_text(encoding="utf-8-sig"))


def pilih_usgs(folder, standar: str, risk: str, site_class: str) -> tuple[dict, Path]:
    """Pilih berkas USGS yang berlaku dari folder berisi beberapa keluaran.

    Kriteria kecocokan dibaca dari ISI berkas (request.referenceDocument,
    parameters.riskCategory, parameters.siteClass), bukan dari nama berkas.
    Mengembalikan (isi_json, path_terpilih).
    """
    cocok = []
    for p in sorted(Path(folder).glob("*.json")):
        try:
            d = json_baca(p)
        except Exception:
            continue
        req = d.get("request", {})
        par = req.get("parameters", {})
        if (req.get("referenceDocument") == standar
                and par.get("riskCategory") == risk
                and par.get("siteClass") == site_class):
            cocok.append((d, p))
    if len(cocok) != 1:
        raise ValueError(f"USGS berlaku tak unik ({len(cocok)}) di {folder}")
    return cocok[0]

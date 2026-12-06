"""Pembaca dokumen proyek Division 26 — semua angka dari berkas tugas."""
from __future__ import annotations

import re
from pathlib import Path

import openpyxl
import pdfplumber


def _teks_pdf(path: Path) -> str:
    with pdfplumber.open(path) as pdf:
        return "\n".join((p.extract_text() or "") for p in pdf.pages)


def _tabel_pdf(path: Path):
    baris = []
    with pdfplumber.open(path) as pdf:
        for p in pdf.pages:
            for t in p.extract_tables() or []:
                baris.extend(t)
    return baris


def baca_cds7(path: Path) -> dict[str, dict]:
    """Tabel konduktor CDS-7: size -> r, x, area, amp75, ocpd."""
    out = {}
    for r in _tabel_pdf(path):
        if r and r[0] and re.fullmatch(r"\d+(/\d)?|\d/\d", str(r[0]).strip()):
            out[str(r[0]).strip()] = {
                "r": float(r[1]), "x": float(r[2]), "area": float(r[3]),
                "amp75": float(r[4]), "ocpd": float(r[5])}
    return out


def baca_rds1(path: Path) -> dict[str, dict[float, float]]:
    """Luas interior raceway RDS-1: tabel transpos, baris = trade size,
    kolom = EMT | RMC | PVC Schedule 40; 'not made' dilewati."""
    out: dict[str, dict[float, float]] = {"EMT": {}, "RMC": {}, "PVC40": {}}
    for r in _tabel_pdf(path):
        if r and r[0] and re.fullmatch(r"\d+(\.\d+)?", str(r[0]).strip()):
            size = float(r[0])
            for key, cell in zip(("EMT", "RMC", "PVC40"), r[1:4]):
                try:
                    out[key][size] = float(cell)
                except (TypeError, ValueError):
                    continue
    return out


def baca_fdb01(path: Path) -> dict[str, dict]:
    """Tabel 1 FDB-01: feeder -> from, to, volts, load_a, material."""
    mat_map = {"PVC": "PVC40", "RIGID": "RMC", "ELECTRICAL": "EMT"}
    out = {}
    for r in _tabel_pdf(path):
        if r and r[0] and re.fullmatch(r"[A-Z][A-Z0-9\-]+", str(r[0]).strip()) \
                and len(r) >= 6 and str(r[4]).strip().isdigit():
            mat = str(r[5]).upper()
            key = next((v for k, v in mat_map.items() if mat.startswith(k)), "EMT")
            out[str(r[0]).strip()] = {
                "from": str(r[1]).strip(), "to": str(r[2]).strip(),
                "volts": float(r[3]), "load_a": float(r[4]), "material": key}
    return out


def baca_transfer_loads(path: Path) -> dict[str, dict]:
    """Sheet 'Generator transfer loads' M-601 -> beban generator."""
    wb = openpyxl.load_workbook(path, data_only=True)
    ws = wb["Generator transfer loads"]
    out = {}
    for row in ws.iter_rows(min_row=2, values_only=True):
        if row[0]:
            tag = str(row[0]).strip()
            if tag.startswith("EF-1,"):
                tag = "EF-1-4"
            out[tag] = {"kva_run": float(row[4]), "kva_start": float(row[5]),
                        "ats": str(row[2]).strip(), "desc": str(row[1]).strip()}
    return out


def baca_luminaire(path: Path) -> dict[str, dict]:
    """Jadwal E-501: type -> desc, watts, rated_lm, file ies."""
    wb = openpyxl.load_workbook(path, data_only=True)
    ws = wb["Luminaires"]
    out = {}
    for row in ws.iter_rows(min_row=2, values_only=True):
        if row[0] and re.fullmatch(r"[LPX]\d", str(row[0]).strip()):
            out[str(row[0]).strip()] = {
                "desc": str(row[1]).strip(),
                "mounting": str(row[2]).strip(),
                "rated_lm": float(row[3]) if row[3] else None,
                "watts": float(row[4]) if row[4] else None}
    return out


def baca_reflektansi(path: Path) -> dict[str, tuple[float, float, float]]:
    """A-601: nomor ruang -> (plafon, dinding, lantai)."""
    wb = openpyxl.load_workbook(path, data_only=True)
    ws = wb["A-601"]
    out = {}
    for row in ws.iter_rows(min_row=2, values_only=True):
        if row[0]:
            out[str(row[0]).strip()] = (float(row[6]), float(row[7]), float(row[8]))
    return out


def baca_gen1(path: Path) -> dict[str, float | str]:
    """GEN-1: rating standby kW/kVA + model, dari lembar data pabrikan."""
    t = _teks_pdf(path)
    m = re.search(r"Rating,\s*standby\s+(\d+(?:\.\d+)?)\s*kW\s*/\s*(\d+(?:\.\d+)?)\s*kVA", t)
    model = re.search(r"Model\s+(CP-[\w-]+)", t)
    if m is None:
        raise ValueError(f"rating GEN-1 tidak terbaca di {path}")
    return {"kw": float(m.group(1)), "kva": float(m.group(2)),
            "model": model.group(1) if model else ""}


def baca_trafo_kering(path: Path) -> dict[str, dict]:
    """Tabel 1 SCB-01: trafo kering -> kva, z_pct, xr."""
    out = {}
    for r in _tabel_pdf(path):
        if r and r[0] and re.fullmatch(r"T-[A-Z0-9]+", str(r[0]).strip()):
            try:
                out[str(r[0]).strip()] = {"kva": float(r[1]),
                                          "z_pct": float(r[2]),
                                          "xr": float(r[3])}
            except (TypeError, ValueError):
                continue
    return out


def baca_utilitas(path: Path) -> dict:
    """UP-4410 Rev 2: fault MVA, X/R, trafo layanan kVA / %Z / X/R."""
    t = _teks_pdf(path)
    fault = float(re.search(r"(\d+(?:\.\d+)?)\s*MVA", t).group(1))
    xr = float(re.search(r"fault.*?X/R\s*=\s*(\d+(?:\.\d+)?)", t, re.S).group(1))
    kva = float(re.search(r"(\d+(?:\.\d+)?)\s*kVA,\s*480Y", t).group(1))
    z = float(re.search(r"Z\s*=\s*(\d+(?:\.\d+)?)\s*%", t).group(1))
    txr = float(re.search(r"Z\s*=\s*[\d.]+ %, X/R = (\d+(?:\.\d+)?)", t).group(1))
    return {"fault_mva": fault, "xr": xr, "xfmr_kva": kva,
            "xfmr_z_pct": z, "xfmr_xr": txr}


def baca_motor_dxf(path: Path, bus_tags) -> dict[str, float]:
    """FLA motor per bus dari anotasi one-line E-601 (DXF):
    teks 'MOTOR LOADS (...): TOTAL FLA <n> A' dipasangkan ke label bus
    terdekat di gambar (jarak Euclid posisi teks)."""
    import math

    import ezdxf
    doc = ezdxf.readfile(path)
    teks = []
    for e in doc.modelspace():
        if e.dxftype() == "TEXT":
            teks.append((e.dxf.insert.x, e.dxf.insert.y, e.dxf.text))
    label = {}
    for x, y, t in teks:
        token = t.strip().split()[0] if t.strip() else ""
        if token in bus_tags and "PANELBOARD" in t or token in bus_tags \
                and ("SWITCHBOARD" in t or "TRANSFER SWITCH" in t):
            label[token] = (x, y)
    out = {b: 0.0 for b in bus_tags}
    for x, y, t in teks:
        m = re.search(r"TOTAL FLA\s+(\d+(?:\.\d+)?)\s*A", t)
        if m and label:
            bus = min(label, key=lambda b: math.dist((x, y), label[b]))
            out[bus] = float(m.group(1))
    return out

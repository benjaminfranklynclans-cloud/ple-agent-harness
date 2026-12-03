"""Register keanggotaan dari DXF — DXF adalah SATU-SATUNYA sumber keanggotaan.

PCW (cooling-water-flush-plan): keanggotaan line -> sirkuit TIDAK ditabulasikan
di mana pun; ia hanya tergambar di P&ID. Modul ini membaca entitas TEXT/MTEXT
lapis P-LINE-TAG, P-TIEIN dan P-EQUIP-TAG pada P&ID yang BERLAKU (RevC).
Gambar tersusun dalam kolom-kolom sirkuit: tiap kolom punya pasangan tie-in
TI-Cn-01/02 di kakinya, jadi line tag dimasukkan ke sirkuit yang pusat kolom
tie-in-nya terdekat pada sumbu x. Berkas bernama SUPERSEDED (M-PID-103 RevA)
DIBUANG oleh gerbang dokumen dan tidak pernah dibaca — keanggotaan C5 dari
RevA berbeda dari RevC, jadi ini bukan formalitas.

CT (heat-rejection-life-cycle-cost): zona peralatan + posisi intake per plant
dibaca dari M-401 RevC; M-401 RevB SUPERSEDED dibuang dengan cara yang sama.
"""
from __future__ import annotations

import re
from pathlib import Path

import ezdxf

from .dokumen import dokumen_dibuang

_TAG_LINE = re.compile(r'([\d.]+)"-PCW-(\d+)-([A-Z]+)(?:\s*\(x(\d+)\))?')
_TAG_TIEIN = re.compile(r"TI-(C\d+)-\d+")
_TAG_CIRCUIT_NAME = re.compile(r"^(C\d+)\s")


def _teks(msp):
    """Semua (lapis, teks, x, y) dari entitas TEXT/MTEXT modelspace."""
    out = []
    for e in msp:
        if e.dxftype() == "TEXT":
            t = e.dxf.text
        elif e.dxftype() == "MTEXT":
            t = e.text
        else:
            continue
        ins = e.dxf.insert
        out.append((e.dxf.layer, t, float(ins.x), float(ins.y)))
    return out


def keanggotaan_line_sirkuit(folder_gambar: Path) -> dict:
    """Register line -> sirkuit dari semua P&ID PCW yang berlaku di folder.

    Mengembalikan {sirkuit: {line: {"nps": float, "material": str, "legs": int,
    "sheet": nama sheet}}} plus kunci khusus "_dibuang" berisi berkas DXF yang
    gugur oleh gerbang dokumen (tidak dibaca).
    """
    hasil: dict = {"_dibuang": []}
    for berkas in sorted(Path(folder_gambar).glob("M-PID-*.dxf")):
        if dokumen_dibuang(berkas.name, "pcw"):
            hasil["_dibuang"].append(berkas.name)
            continue
        doc = ezdxf.readfile(berkas)
        teks = _teks(doc.modelspace())
        sheet = berkas.name.split("_")[0]  # M-PID-101 dst.
        # pusat kolom tiap sirkuit dari posisi tie-in-nya
        pusat: dict[str, list[float]] = {}
        for lapis, t, x, _y in teks:
            m = _TAG_TIEIN.match(t.strip())
            if lapis == "P-TIEIN" and m:
                pusat.setdefault(m.group(1), []).append(x)
        pusat = {k: sum(v) / len(v) for k, v in pusat.items()}
        for lapis, t, x, _y in teks:
            if lapis != "P-LINE-TAG":
                continue
            m = _TAG_LINE.search(t)
            if not m or not pusat:
                continue
            sirkuit = min(pusat, key=lambda k: abs(pusat[k] - x))
            hasil.setdefault(sirkuit, {})[m.group(2)] = {
                "nps": float(m.group(1)), "material": m.group(3),
                "legs": int(m.group(4) or 1), "sheet": sheet}
    return hasil


def zona_atap_ct(berkas_m401: Path) -> dict:
    """Zona peralatan + intake per plant dari M-401 yang berlaku (RevC).

    Mengembalikan {plant: {"zona_teks": [...], "intake": [...]}}; melempar
    ValueError bila berkas yang diberikan ternyata yang SUPERSEDED.
    """
    if dokumen_dibuang(Path(berkas_m401).name, "ct"):
        raise ValueError(f"{berkas_m401.name} gugur (SUPERSEDED) — pakai RevC")
    doc = ezdxf.readfile(berkas_m401)
    out: dict = {}
    plant = None
    for lapis, t, _x, _y in _teks(doc.modelspace()):
        m = re.match(r"(CUP|ANNEX|LAB)\s+-", t)
        if lapis == "G-ANNO" and m:
            plant = m.group(1)
            out.setdefault(plant, {"zona_teks": [], "intake": []})
            continue
        if plant is None:
            continue
        if lapis == "M-EQPM-ZONE":
            out[plant]["zona_teks"].append(t)
        elif lapis == "M-EQPM-INTK":
            out[plant]["intake"].append(t)
    return out

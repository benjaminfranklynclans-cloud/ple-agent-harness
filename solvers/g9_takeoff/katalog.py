"""Pembaca dokumen terstruktur tugas takeoff.

Sumbernya HANYA berkas masukan tugas (bukan data grader):
- ``drawings/E-002_device_and_mounting_schedule.md`` — 17 type mark.
- ``product_data/device_catalogue_2026.md`` — katalog item + kelas LISTED FOR.
- ``product_data/price_list_2026Q2.md`` — pita harga per item + karton.
- ``criteria/takeoff_criteria_manual.md`` — klausul E-01..E-22 untuk register.

Semua parser bekerja di atas tabel markdown ``| ... |``; angka harga dibaca
sebagai float dari teks tabel, tidak pernah diketik ulang di kode.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path


@dataclass
class ItemKatalog:
    kode: str
    deskripsi: str
    listed_for: str
    kelas: str
    unit: str


@dataclass
class BarisHarga:
    kode: str
    deskripsi: str
    unit: str
    karton: int
    # daftar (batas_bawah, batas_atas_atau_None, tarif)
    pita: list[tuple[int, int | None, float]] = field(default_factory=list)

    def tarif_untuk(self, qty_kerja: int) -> tuple[float, str]:
        """Tarif pita yang memuat qty KERJA item itu sendiri (manual §4.3)."""
        for lo, hi, rate in self.pita:
            if qty_kerja >= lo and (hi is None or qty_kerja <= hi):
                label = f"{lo}-{hi}" if hi is not None else f"{lo}+"
                return rate, label
        raise ValueError(f"qty {qty_kerja} di luar semua pita {self.kode}")


def _baris_tabel(teks: str):
    for line in teks.splitlines():
        line = line.strip()
        if line.startswith("|") and line.endswith("|"):
            sel = [c.strip() for c in line.strip("|").split("|")]
            if sel and not set(sel[0]) <= set("-: "):
                yield sel


def baca_jadwal_e002(path: Path) -> dict[str, str]:
    """type_mark -> deskripsi dari jadwal E-002."""
    out: dict[str, str] = {}
    for sel in _baris_tabel(path.read_text()):
        if len(sel) >= 2 and re.fullmatch(r"[A-Z]\d", sel[0]):
            out[sel[0]] = sel[1]
    return out


def baca_tinggi_e002(path: Path) -> dict[str, int | None]:
    """type_mark -> tinggi pemasangan (mm AFF) dari kolom MOUNTING
    HEIGHT E-002; None bila bukan angka (CEILING / IN ACCESS FLOOR /
    AT UNIT).  Dipakai basis E-15: semua tinggi E-002 yang dipakai
    wajib dinyatakan di basis."""
    out: dict[str, int | None] = {}
    for sel in _baris_tabel(path.read_text()):
        if len(sel) >= 3 and re.fullmatch(r"[A-Z]\d", sel[0]):
            m = re.search(r"(\d+)\s*MM AFF", sel[2].upper())
            out[sel[0]] = int(m.group(1)) if m else None
    return out


def baca_katalog(path: Path) -> dict[str, ItemKatalog]:
    out: dict[str, ItemKatalog] = {}
    for sel in _baris_tabel(path.read_text()):
        if len(sel) >= 7 and sel[0].startswith("`") :
            kode = sel[0].strip("`")
            out[kode] = ItemKatalog(kode, sel[1], sel[4], sel[5], sel[6])
    return out


_RANGE = re.compile(r"(\d+)\s*[–-]\s*(\d+)")
_RANGE_OPEN = re.compile(r"(\d+)\s*\+")


def _parse_pita(sel_rate: list[str]) -> list[tuple[int, int | None, float]]:
    """sel bergantian: BAND, RATE, BAND, RATE, BAND, RATE."""
    pita = []
    for i in range(0, len(sel_rate) - 1, 2):
        band, rate = sel_rate[i], sel_rate[i + 1]
        m = _RANGE.search(band)
        if m:
            lo, hi = int(m.group(1)), int(m.group(2))
        else:
            m2 = _RANGE_OPEN.search(band)
            lo, hi = int(m2.group(1)), None
        pita.append((lo, hi, float(rate)))
    return pita


def baca_harga(path: Path) -> dict[str, BarisHarga]:
    out: dict[str, BarisHarga] = {}
    for sel in _baris_tabel(path.read_text()):
        if len(sel) >= 10 and sel[0].startswith("`"):
            kode = sel[0].strip("`")
            out[kode] = BarisHarga(
                kode=kode, deskripsi=sel[1], unit=sel[2],
                karton=int(sel[3]), pita=_parse_pita(sel[4:10]),
            )
    return out


def baca_klausul_manual(path: Path) -> list[dict]:
    """Klausul E-xx dari manual §5 untuk register.csv."""
    out = []
    for sel in _baris_tabel(path.read_text()):
        if len(sel) >= 4 and re.fullmatch(r"\*\*E-\d+b?\*\*", sel[0]):
            out.append({
                "id": sel[0].strip("*"),
                "hard": sel[1].strip().upper() == "HARD",
                "requirement": sel[2],
                "source": sel[3],
            })
    return out

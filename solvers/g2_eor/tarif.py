"""Tarif & parameter jadwal, dibaca dari berkas masukan nyata.

Sumber tarif uang + laju produksi: correspondence/production_rate_schedule.xlsx
(jadwal tarif A-E work order 74213). Rumus biaya perpanjangan
2600*D + 140*D^2 dan definisi D = max(0, finish - deadline) berasal dari
instruction tugas (bukan dari jadwal tarif; jadwal sendiri menyatakan
perpanjangan dihargai Contracting Officer).

Jendela backcheck (15 hari) dan lead iklan (30 hari) adalah nilai dari
regulasi review — mesin menerimanya sebagai parameter bernama, bukan
menebaknya; nilai bawaan mengikuti yang terbaca pada korpus tugas.
"""
from __future__ import annotations

import datetime as dt
from dataclasses import dataclass
from decimal import Decimal
from pathlib import Path

import openpyxl

from .uang import D


@dataclass(frozen=True)
class Tarif:
    """Semua tarif satu paket hitungan; uang Decimal, laju Decimal."""

    bundle: Decimal          # per berkas PDF terbit-ulang
    sheet: Decimal           # per lembar terbit-ulang
    ink: Decimal             # per in2 luas markup yang digabungkan
    new_sheet: Decimal       # per lembar tambahan
    delta: Decimal           # per lembar bertanda revisi (hanya status AMENDMENT)
    opt1: Decimal            # overflow ganti-terlama, per lembar blok-penuh
    opt2: Decimal            # overflow tumpah, per lembar blok-penuh padat-blok
    ncr: Decimal             # per komentar non-concurrence
    new_mb: Decimal          # ukuran plot lembar tambahan (MB) untuk kemasan
    rate: Decimal            # lembar selesai per hari kalender
    dpb: Decimal             # hari kalender per bundle
    dpn: Decimal             # hari kalender per non-concurrence
    start: dt.date           # hari pertama produksi
    delay_per_day: Decimal = Decimal("2600")
    delay_per_day2: Decimal = Decimal("140")
    backcheck_days: int = 15
    advert_lead_days: int = 30
    cap_sheets: int = 50
    cap_mb: Decimal = Decimal("50")


# Pemetaan baris jadwal tarif (kolom ITEM) -> field Tarif.
_PETA = {
    "Re-issue bundle setup": "bundle",
    "Sheet re-issue": "sheet",
    "Markup incorporation": "ink",
    "Added sheet": "new_sheet",
    "Revision delta and cloud": "delta",
    "Revision block overflow - replace oldest": "opt1",
    "Revision block overflow - spill": "opt2",
    "Added sheet plot size": "new_mb",
    "Non-concurrence documentation": "ncr",
    "Production throughput": "rate",
    "Bundle processing": "dpb",
    "Non-concurrence processing": "dpn",
}


def baca_tarif_xlsx(path: str | Path) -> Tarif:
    """Baca jadwal tarif korespondensi menjadi Tarif (Decimal semua)."""
    wb = openpyxl.load_workbook(path, data_only=True)
    ws = wb["PRODUCTION RATES"] if "PRODUCTION RATES" in wb.sheetnames else wb.worksheets[0]
    nilai: dict[str, object] = {}
    for row in ws.iter_rows(values_only=True):
        if not row or row[0] is None:
            continue
        item = str(row[0]).strip()
        if item in _PETA:
            nilai[_PETA[item]] = row[2]
        elif item == "Production start":
            nilai["start"] = row[2]
    hilang = [f for f in list(_PETA.values()) + ["start"] if f not in nilai]
    if hilang:
        raise ValueError(f"baris tarif tidak ditemukan di {path}: {hilang}")
    start = nilai["start"]
    if isinstance(start, dt.datetime):
        start = start.date()
    elif isinstance(start, str):
        start = dt.date.fromisoformat(start)
    return Tarif(
        bundle=D(nilai["bundle"]), sheet=D(nilai["sheet"]), ink=D(nilai["ink"]),
        new_sheet=D(nilai["new_sheet"]), delta=D(nilai["delta"]),
        opt1=D(nilai["opt1"]), opt2=D(nilai["opt2"]), ncr=D(nilai["ncr"]),
        new_mb=D(nilai["new_mb"]), rate=D(nilai["rate"]),
        dpb=D(nilai["dpb"]), dpn=D(nilai["dpn"]), start=start,
    )


def biaya_delay(tarif: Tarif, d: int) -> Decimal:
    """Biaya perpanjangan solicitation: 2600*D + 140*D^2 (instruction)."""
    if d <= 0:
        return Decimal("0")
    dd = Decimal(d)
    return tarif.delay_per_day * dd + tarif.delay_per_day2 * dd * dd

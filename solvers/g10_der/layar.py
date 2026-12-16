"""(b) Layar angka G10 dengan satuan pint.

Dari ekspor AMI interval: beban puncak, minimum siang SRP-3 §4
(jendela 10:00-16:00 menurut waktu MULAI interval), minimum absolut,
jumlah interval, jendela data; lalu rasio penetrasi DER (kapasitas
diminta vs beban puncak / vs minimum siang) sebagai besaran pint
sehingga perbandingan kW<->MW tidak pernah tercampur diam-diam.

Golongan screen mengikuti praktik nyata (lihat laporan): penetration
screen (agregat DER vs % beban puncak), 100%-of-minimum-load screen
(supplemental), fault-current / interrupting-duty screen, voltage
screen. Di korpus fiktif ini hanya Screen D yang punya data angka;
layar lain diputuskan dari indeks rekaman (mesin.py).
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, time
from pathlib import Path

import openpyxl
from pint import UnitRegistry

ureg = UnitRegistry()
Q = ureg.Quantity

MULAI_SIANG, AKHIR_SIANG = time(10, 0), time(16, 0)


@dataclass
class LayarAngka:
    berkas: str
    jumlah_interval_total: int
    tanggal_awal: datetime
    tanggal_akhir: datetime
    beban_puncak: object            # pint Quantity kW
    minimum_siang: object           # pint Quantity kW (start 10:00-15:45)
    waktu_minimum_siang: datetime
    jumlah_interval_siang: int
    minimum_siang_inkl16: object    # konvensi alternatif start <= 16:00
    jumlah_interval_siang_inkl16: int
    minimum_absolut: object         # pint Quantity kW (pengecoh semalam)
    waktu_minimum_absolut: datetime


def baca_ami(jalur: str | Path):
    wb = openpyxl.load_workbook(jalur, read_only=True, data_only=True)
    ws = wb[wb.sheetnames[0]]
    meta, data, mulai = [], [], False
    for baris in ws.iter_rows(values_only=True):
        if not mulai:
            if baris and baris[0] == "Timestamp":
                mulai = True
            elif baris and baris[0]:
                meta.append(str(baris[0]))
            continue
        ts, kw = baris[0], baris[1]
        if isinstance(ts, datetime) and isinstance(kw, (int, float)):
            data.append((ts, float(kw)))
    wb.close()
    return meta, data


def agregasi_ami(jalur: str | Path) -> LayarAngka:
    _, data = baca_ami(jalur)
    siang = [(kw, ts) for ts, kw in data if MULAI_SIANG <= ts.time() < AKHIR_SIANG]
    siang16 = [(kw, ts) for ts, kw in data if MULAI_SIANG <= ts.time() <= AKHIR_SIANG]
    min_siang, min16 = min(siang), min(siang16)
    min_abs = min((kw, ts) for ts, kw in data)
    return LayarAngka(
        berkas=str(jalur),
        jumlah_interval_total=len(data),
        tanggal_awal=data[0][0], tanggal_akhir=data[-1][0],
        beban_puncak=Q(max(kw for _, kw in data), "kW"),
        minimum_siang=Q(min_siang[0], "kW"), waktu_minimum_siang=min_siang[1],
        jumlah_interval_siang=len(siang),
        minimum_siang_inkl16=Q(min16[0], "kW"),
        jumlah_interval_siang_inkl16=len(siang16),
        minimum_absolut=Q(min_abs[0], "kW"), waktu_minimum_absolut=min_abs[1],
    )


def rasio_penetrasi(kapasitas_diminta_kw: float, layar: LayarAngka) -> dict:
    """Rasio agregat-sederhana DER terhadap beban (pint, dimensionless)."""
    diminta = Q(kapasitas_diminta_kw, "kW")
    return {
        "vs_puncak": (diminta / layar.beban_puncak).to(""),
        "vs_minimum_siang": (diminta / layar.minimum_siang).to(""),
    }


def baris_peta_hosting(jalur_peta: str | Path, feeder: str) -> dict | None:
    """Baris feeder pada ekspor peta hosting-capacity, nilai apa adanya."""
    wb = openpyxl.load_workbook(jalur_peta, read_only=True, data_only=True)
    hasil = None
    for nama in wb.sheetnames:
        for baris in wb[nama].iter_rows(values_only=True):
            if baris and baris[0] == feeder and isinstance(baris[3], (int, float)):
                hasil = {"feeder": baris[0], "gardu": baris[1],
                         "tegangan": baris[2],
                         "kapasitas_tersedia_mw": float(baris[3]),
                         "kategori": baris[4], "tanggal_studi_terakhir": baris[5]}
    wb.close()
    return hasil

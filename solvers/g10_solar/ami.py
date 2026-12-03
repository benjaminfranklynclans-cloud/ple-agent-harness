"""Agregasi AMI feeder menurut SRP-3 Rev 3 §4 (Screen D solar).

Satu-satunya inti TERHITUNG golongan G10.  Aturan §4 yang diterapkan
persis dari teks prosedur (Standards/SRP-3_Rev3_...pdf):

- minimum beban = minimum beban interval 15 menit di dalam jendela siang
  10:00–16:00 waktu lokal, dari data AMI 12 bulan kalender lengkap
  terakhir; interval dinilai dari WAKTU MULAI intervalnya
  (start 10:00–15:45 inklusif; konvensi alternatif start 16:00 ikut
  dilaporkan terpisah, bukan dicampur);
- minimum absolut semalam DILARANG dipakai (§4 menyebutnya by name) —
  mesin tetap menghitungnya hanya sebagai bukti pengecoh;
- interval yang terkena gangguan feeder / load transfer / planned
  switching yang DIKETAHUI dikecualikan, masing-masing dengan alasannya;
  daftar eksklusi adalah MASUKAN eksplisit pemanggil (dari worksheet /
  rekaman), mesin tidak mengarang eksklusi.

Semua besaran dalam kW (satuan asli ekspor AMI); tidak ada konversi
MW<->kW di dalam mesin selain yang dinyatakan eksplisit pemanggil.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, time
from pathlib import Path

import openpyxl

JENDELA_MULAI = time(10, 0)   # SRP-3 §4: jendela siang 10:00-16:00
JENDELA_AKHIR = time(16, 0)
KADENS_MENIT = 15             # kadens koleksi AMI feeder


@dataclass
class HasilAgregasi:
    """Hasil agregasi AMI §4; semua beban dalam kW."""

    berkas: str
    jumlah_interval_total: int          # semua baris data di ekspor
    tanggal_awal: datetime              # cap waktu interval pertama
    tanggal_akhir: datetime             # cap waktu interval terakhir
    jumlah_interval_siang: int          # start 10:00-15:45 (konvensi utama)
    minimum_siang_kw: float             # kW — angka Screen D
    waktu_minimum_siang: datetime
    jumlah_interval_siang_inkl16: int   # konvensi alternatif: start <= 16:00
    minimum_siang_inkl16_kw: float      # kW
    minimum_absolut_kw: float           # kW — TERLARANG sebagai basis Screen D
    waktu_minimum_absolut: datetime
    eksklusi: list = field(default_factory=list)  # [(timestamp, alasan)]


def baca_ekspor_ami(jalur: str | Path):
    """Baca ekspor AMI mentah -> (judul_meta, [(timestamp, beban_kw)]).

    Baris judul/blok header dicari dari isi (baris yang sel pertamanya
    persis 'Timestamp'), bukan dari posisi baris yang ditanam.
    """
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


def agregasi_srp3(jalur: str | Path,
                  eksklusi: dict[datetime, str] | None = None) -> HasilAgregasi:
    """Hitung minimum siang §4 dari berkas ekspor AMI mentah.

    ``eksklusi``: {timestamp_interval: alasan} untuk interval gangguan /
    load transfer / planned switching yang diketahui dari rekaman.
    Interval tereksklusi dikeluarkan dari SEMUA hitungan jendela dan
    dicatat di hasil beserta alasannya (§6(c) mewajibkan dokumentasi).
    """
    eksklusi = dict(eksklusi or {})
    _, data = baca_ekspor_ami(jalur)
    dipakai = [(ts, kw) for ts, kw in data if ts not in eksklusi]
    siang = [(kw, ts) for ts, kw in dipakai
             if JENDELA_MULAI <= ts.time() < JENDELA_AKHIR]
    siang16 = [(kw, ts) for ts, kw in dipakai
               if JENDELA_MULAI <= ts.time() <= JENDELA_AKHIR]
    min_siang = min(siang)
    min_siang16 = min(siang16)
    min_abs = min((kw, ts) for ts, kw in dipakai)
    return HasilAgregasi(
        berkas=str(jalur),
        jumlah_interval_total=len(data),
        tanggal_awal=data[0][0],
        tanggal_akhir=data[-1][0],
        jumlah_interval_siang=len(siang),
        minimum_siang_kw=min_siang[0],
        waktu_minimum_siang=min_siang[1],
        jumlah_interval_siang_inkl16=len(siang16),
        minimum_siang_inkl16_kw=min_siang16[0],
        minimum_absolut_kw=min_abs[0],
        waktu_minimum_absolut=min_abs[1],
        eksklusi=sorted((ts, eksklusi[ts]) for ts in eksklusi if ts in dict(data)),
    )


def lolos_screen_d(hasil: HasilAgregasi, kapasitas_diminta_kw: float) -> bool:
    """§4: kapasitas diminta (kW) harus <= minimum siang (kW)."""
    return kapasitas_diminta_kw <= hasil.minimum_siang_kw

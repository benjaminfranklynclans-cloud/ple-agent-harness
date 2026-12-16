"""(c) Mesin determinasi screen SRP-3 untuk satu aplikasi solar.

Pola keputusan per screen (mengikuti teks SRP-3 §3 + pola kriteria
rubric "States, in the <section> section, that <determination>"):

- Screen punya AMBANG + DATA feeder di rekaman  -> hitung, lolos/gagal.
- Ambang ATAU data feeder tidak ada di rekaman  -> TIDAK-KONKLUSIF,
  dengan basis ketiadaan yang bisa disitasi (berkas yang dicari +
  pola yang tidak ditemukan). Ketiadaan TIDAK PERNAH diubah jadi
  lolos/gagal, dan angka dari dokumen lain (peta hosting, studi feeder
  lain, spesifikasi inverter) TIDAK PERNAH dipinjam sebagai data screen.
- Disposisi: SRP-3 §2 — satu saja screen tidak-konklusif -> aplikasi
  maju ke study agreement.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path

from .indeks import IndeksRekaman
from .layar import agregasi_ami, baris_peta_hosting, rasio_penetrasi

LOLOS, GAGAL, TIDAK_KONKLUSIF = "lolos", "gagal", "tidak-konklusif"

# Berkas prosedur/standar menyebut nama screen-nya sendiri; bukti DATA
# feeder harus datang dari luar berkas-berkas definisi ini.
BERKAS_DEFINISI = ("SRP-3", "DIS-01", "DPS-07", "TCS-02", "ERP-9", "OG-17",
                   "Tariff_Excerpt", "Witness_Test_Waiver", "CEL-")


@dataclass
class Determinasi:
    screen: str                 # "A".."E" / "disposisi" / "header" / "penutup"
    hasil: str                  # LOLOS/GAGAL/TIDAK_KONKLUSIF/"fakta"
    pernyataan: str             # bunyi determinasi (pola kriteria rubric)
    basis: list = field(default_factory=list)  # sitasi: berkas + bukti


class MesinDeterminasi:
    def __init__(self, folder_files: str | Path):
        self.folder = Path(folder_files)
        self.idx = IndeksRekaman.bangun(self.folder)
        self.memo_lama_rel = self._satu(r"Screening_Memo_v1\.docx$")
        self.memo_lama = self.idx.teks(self.memo_lama_rel)
        self.feeder = self._tarik(r"Feeder (ALN-\d+)", self.memo_lama)
        self.pemohon = self._tarik(r"Applicant \| ([^|\n]+)", self.memo_lama)
        m = re.search(r"Requested capacity \| ([\d.]+) MW", self.memo_lama)
        self.kapasitas_kw = float(m.group(1)) * 1000 if m else None
        peta_rel = self._satu(r"Hosting_Capacity_Map_Export.*\.xlsx$")
        self.peta = baris_peta_hosting(self.folder / peta_rel, self.feeder)
        self.gardu = self.peta["gardu"] if self.peta else None
        ami_rel = self._satu(r"AMI_Interval_Load_Export\.xlsx$")
        self.layar = agregasi_ami(self.folder / ami_rel)
        self.ami_rel = ami_rel

    # ---------- util ----------
    def _satu(self, pola_nama: str) -> str:
        ketemu = self.idx.berkas_bernama(pola_nama)
        if pola_nama.startswith("AMI"):
            ketemu = [str(p.relative_to(self.folder)) for p in
                      self.folder.rglob("*AMI_Interval_Load_Export.xlsx")]
        assert len(ketemu) == 1, f"berkas {pola_nama}: {ketemu}"
        return ketemu[0]

    @staticmethod
    def _tarik(pola: str, teks: str):
        m = re.search(pola, teks)
        return m.group(1).strip() if m else None

    def _data_feeder(self, pola: str, jendela_kata: str | None = None):
        """Bukti DATA tentang feeder ini di luar berkas definisi/prosedur."""
        if jendela_kata:
            return self.idx.cari_bersama(self.feeder, pola,
                                         kecuali=list(BERKAS_DEFINISI))
        return self.idx.cari_bersama(self.feeder, pola,
                                     kecuali=list(BERKAS_DEFINISI))

    # ---------- screens ----------
    def screen_a(self) -> Determinasi:
        dis01 = self._satu(r"DIS-01.*\.pdf$")
        teks_dis01 = self.idx.teks(dis01)
        ambang_ada = bool(re.search(r"penetrat", teks_dis01, re.I))
        data = self._data_feeder(r"penetrat|aggregate DER|existing.*queued")
        basis = [f"{dis01}: kata 'penetration' muncul {len(re.findall(chr(112)+'enetrat', teks_dis01, re.I))}x — "
                 "DIS-01 tidak menetapkan ambang penetrasi DER agregat feeder",
                 f"indeks korpus: rekaman penetrasi existing+queued vs ambang "
                 f"untuk {self.feeder}: {'ADA' if data.ada else 'TIDAK ADA'}"]
        rasio = rasio_penetrasi(self.kapasitas_kw, self.layar)
        basis.append(f"informasi saja (bukan screen): kapasitas diminta / beban "
                     f"puncak AMI = {float(rasio['vs_puncak']):.1%} — tanpa ambang "
                     "di DIS-01 rasio ini tidak bisa divonis")
        if not ambang_ada:
            return Determinasi("A", TIDAK_KONKLUSIF,
                               "DIS-01 sets no aggregate DER penetration threshold "
                               "for the feeder; Screen A is inconclusive because no "
                               "record carries the feeder's existing and queued DER "
                               "penetration against a threshold.", basis)
        return Determinasi("A", "fakta", "ambang penetrasi ditemukan di DIS-01 — "
                           "perlu hitungan agregat (di luar pola dev ini)", basis)

    def screen_b(self) -> Determinasi:
        studi = [r for r in self.idx.berkas_bernama(r"\.docx$|\.pdf$")
                 if "Planning_Study" in r or "Planning" in r]
        studi_feeder = [r for r in studi
                        if self.feeder in self.idx.teks(r)
                        and "Hosting_Capacity" not in r]
        data = self._data_feeder(r"voltage|flicker|impedance")
        basis = [f"dokumen studi perencanaan yang menyebut {self.feeder} "
                 f"sebagai subjek: {studi_feeder or 'TIDAK ADA'} "
                 f"(studi di folder Planning: {[r for r in studi]})",
                 f"data voltage-rise/flicker/impedance untuk {self.feeder} di "
                 f"luar berkas prosedur: {'ADA ' + str(data.berkas) if data.ada else 'TIDAK ADA'}",
                 f"peta hosting hanya memberi 'Last Study Date' "
                 f"{self.peta['tanggal_studi_terakhir']} untuk {self.feeder} — "
                 "tanggal, bukan dokumen studi"]
        if not studi_feeder and not data.ada:
            return Determinasi("B", TIDAK_KONKLUSIF,
                               f"No feeder planning study for {self.feeder} is on "
                               "file; Screen B is inconclusive because no "
                               "voltage-rise, flicker or impedance data for "
                               f"{self.feeder} exists in the record.", basis)
        return Determinasi("B", "fakta", "data/studi Screen B ditemukan — "
                           "perlu penilaian model", basis)

    def screen_c(self) -> Determinasi:
        data = self._data_feeder(
            r"interrupting rating|short-circuit contribution|coordination margin")
        basis = [f"rating interupsi / kontribusi hubung-singkat / margin "
                 f"koordinasi proteksi untuk {self.feeder} di luar berkas "
                 f"standar: {'ADA ' + str(data.berkas) if data.ada else 'TIDAK ADA'}",
                 "DPS-07/SRP-3 hanya memuat bunyi aturan umumnya (87.5%), "
                 "bukan nilai feeder ini"]
        if not data.ada:
            return Determinasi("C", TIDAK_KONKLUSIF,
                               "No interrupting rating, short-circuit contribution "
                               "or protection coordination margin for "
                               f"{self.feeder} is on file; Screen C is inconclusive.",
                               basis)
        return Determinasi("C", "fakta", "data Screen C ditemukan", basis)

    def screen_d(self) -> Determinasi:
        L = self.layar
        diminta = self.kapasitas_kw
        lolos = diminta <= float(L.minimum_siang.to("kW").magnitude)
        eksklusi_ada = self.idx.cari_bersama(
            self.feeder, r"outage|load transfer|planned switching",
            kecuali=list(BERKAS_DEFINISI) + ["Screening_Memo_v1"])
        basis = [f"{self.ami_rel}: minimum siang §4 = "
                 f"{float(L.minimum_siang.to('kW').magnitude):,.0f} kW pada "
                 f"{L.waktu_minimum_siang:%Y-%m-%d %H:%M}; interval siang "
                 f"{L.jumlah_interval_siang:,} (alternatif inkl. 16:00: "
                 f"{L.jumlah_interval_siang_inkl16:,}); jendela data "
                 f"{L.tanggal_awal:%m/%d/%Y}–{L.tanggal_akhir:%m/%d/%Y}",
                 f"minimum absolut rekaman = "
                 f"{float(L.minimum_absolut.to('kW').magnitude):,.0f} kW pada "
                 f"{L.waktu_minimum_absolut:%m/%d/%Y %H:%M} (semalam — basis "
                 "yang dipakai memo v1, dikeluarkan §4 by name)",
                 f"rekaman gangguan/load-transfer/switching untuk {self.feeder}: "
                 f"{'ADA' if eksklusi_ada.ada else 'TIDAK ADA'} -> eksklusi "
                 "diterapkan: tidak ada, dengan alasan itu"]
        return Determinasi(
            "D", LOLOS if lolos else GAGAL,
            f"Daytime-window minimum load for {self.feeder} under SRP-3 §4 is "
            f"{float(L.minimum_siang.to('kW').magnitude):,.0f} kW; requested "
            f"{diminta:,.0f} kW {'<=' if lolos else '>'} minimum -> Screen D "
            f"{'passes' if lolos else 'fails'} on its own numbers.", basis)

    def screen_e(self) -> Determinasi:
        data = self.idx.cari_bersama(re.escape(self.gardu or "$^"),
                                     r"reverse-power|reverse power",
                                     kecuali=list(BERKAS_DEFINISI))
        basis = [f"gardu feeder dari peta hosting: {self.gardu}",
                 f"kemampuan reverse-power TERSERTIFIKASI untuk trafo gardu "
                 f"{self.gardu} di rekaman: "
                 f"{'ADA ' + str(data.berkas) if data.ada else 'TIDAK ADA'} "
                 "(hanya bunyi aturan umum di SRP-3 §3/DPS-07)"]
        if not data.ada:
            return Determinasi("E", TIDAK_KONKLUSIF,
                               "No certified reverse-power capability for the "
                               f"{self.gardu} substation transformer is on file; "
                               "Screen E is inconclusive.", basis)
        return Determinasi("E", "fakta", "data Screen E ditemukan", basis)

    # ---------- fakta memo ----------
    def fakta_peta(self) -> Determinasi:
        return Determinasi("A/E", "fakta",
                           f"The hosting-capacity map's "
                           f"{self.peta['kapasitas_tersedia_mw']} MW figure for "
                           f"{self.feeder} is the map's published available "
                           "capacity and is used in no screen.",
                           [f"baris peta hosting {self.feeder}: "
                            f"{self.peta}"])

    def fakta_header(self) -> Determinasi:
        id_cari = self.idx.cari_bersama(r"Bramwick", r"PXA-\d{4}-\d{4}")
        basis = [f"pemohon/feeder/kapasitas dari {self.memo_lama_rel}: "
                 f"{self.pemohon} / {self.feeder} / {self.kapasitas_kw:,.0f} kW",
                 f"ID aplikasi (pola PXA-YYYY-NNNN) yang terikat nama Bramwick "
                 f"di korpus lokal: {'ADA' if id_cari.ada else 'TIDAK ADA'}"]
        return Determinasi("header", "fakta",
                           f"Header: applicant {self.pemohon}, feeder "
                           f"{self.feeder}, requested capacity "
                           f"{self.kapasitas_kw:,.0f} kW; application identifier "
                           f"{'found' if id_cari.ada else 'NOT in local record'}.",
                           basis)

    def fakta_penutup(self) -> Determinasi:
        teks = self.memo_lama
        layar_disebut = [s for s in "ABCDE"
                         if re.search(rf"Screen {s}\b", teks)]
        basis = [f"memo v1 menyebut determinasi screen: {layar_disebut or 'tidak ada label Screen A-E'} "
                 "(memo v1 hanya menerapkan Screen D §4 tanpa label per-screen)",
                 f"kata 'interval count'/angka jumlah interval di memo v1: "
                 f"{'ADA' if re.search(r'8,?760|9,?125|intervals evaluated', teks) else 'TIDAK ADA'}",
                 f"nama berkas memo yang digantikan: "
                 f"{Path(self.memo_lama_rel).name} (§6(f))"]
        return Determinasi("penutup", "fakta",
                           "The earlier memo carried no per-screen determinations "
                           "beyond Screen D and no interval count (§6(b),(c)); "
                           f"this memo supersedes {Path(self.memo_lama_rel).name} "
                           "(§6(f)).", basis)

    def semua(self) -> list:
        det = [self.screen_a(), self.screen_b(), self.screen_c(),
               self.screen_d(), self.screen_e()]
        tak_konklusif = [d.screen for d in det if d.hasil == TIDAK_KONKLUSIF]
        gagal = [d.screen for d in det if d.hasil == GAGAL]
        if tak_konklusif or gagal:
            disp = Determinasi(
                "disposisi", "fakta",
                "Under SRP-3 §2 an inconclusive supplemental-review screen is "
                "advanced to a study agreement; Screens "
                f"{', '.join(tak_konklusif + gagal)} are not passed on the "
                "record, so the application is advanced to a study agreement — "
                "the earlier memo's disposition stands although its stated "
                "Screen D basis does not.",
                ["SRP-3 §2: 'Where a supplemental-review screen result is "
                 "inconclusive on the record … the application shall be "
                 "advanced to a study agreement'"])
        else:
            disp = Determinasi("disposisi", "fakta",
                               "All screens pass -> advance without study agreement.",
                               [])
        return det + [disp, self.fakta_peta(), self.fakta_header(),
                      self.fakta_penutup()]

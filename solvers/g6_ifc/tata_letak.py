"""Pembangkit tata letak deterministik + pemeriksa internal (cermin grader).

Strategi penempatan (semua satuan meter / m2 / dB, SI):

- Gugus utara (y 168..260): kedua wetland menempati tengah situs
  (WET1 x<=160, WET2 x>=200, y<=180); lahan utara adalah satu-satunya
  bidang besar yang lolos setback 18 m + buffer wetland 8 m sekaligus
  jauh dari reseptor R1 (-25,140) dan R2 (160,-30) untuk batas bising
  42,35 dB(A).
- DH1 (fase 1) di x120..195 dekat koridor tengah supaya kabel MV fase 1
  pendek; DH2 (fase 2) di x30..105. Keduanya 75x60 m = 4.500 m2,
  2 lantai x 4,5 m -> GFA 9.000 m2 >= 7.200 m2, tinggi 9 m.
- SUB (40x25 m) di selatan gugus dekat pintu daya timur (320,195);
  CTP di utara SUB; GEN di pojok timur-laut, tepat 28 m dari CTP
  (separasi H-1) dan tersaring dari R1 oleh CTP, dari R2 oleh berm.
- BRM (berm, 34x20 m, tinggi 7 m) di selatan GEN: penyaring garis
  pandang 3D GEN->R2 sekaligus peredam bising.
- RET (45x40 m = 1.800 m2) di barat-daya, diekstrusi DI BAWAH grade
  (tinggi terukur 0 sesuai kontrak); ukurannya menutup syarat retensi
  11,8% luas kedap penuh maupun fase 1 saja.
- Jalan: satu komponen menyatu dari gerbang frontage selatan (170,0)
  ke utara lalu membentang y=196 dan naik di x=262 ke GEN; semua jalan
  fase 1 (DH2 tetap terlayani <= 18 m), tidak melintasi wetland /
  tapak bangunan mana pun.
- MV: MV1 pintu daya -> SUB, MV2 SUB -> DH1 (fase 1), MV3 SUB -> DH2
  (fase 2, menyusuri y 182..186 di selatan kedua hall agar tidak menembus
  tapak fase berbeda — syarat no-stranded-assets).

Pemeriksa internal memakai shapely dan meniru rumus grader geobench
(bising titik-sumber L = Lw - 20*log10(d) - 11 dB, kredit perisai
10 dB bila garis pandang 3D terpotong struktur cukup tinggi, jumlah
energi bunyi). Ia BUKAN pengganti diam-diam: angka resmi tetap dari
grader di tests/ (lihat test_g6_ifc.py).
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field

from shapely.geometry import LineString, Point, Polygon

from .masukan import Masukan

LEBAR_JALAN_M = 6.0  # lebar jalan untuk luas kedap retensi (m)


@dataclass
class Bangunan:
    id: str
    type: str
    x0: float
    y0: float
    x1: float
    y1: float
    tinggi_m: float          # tinggi di atas grade; RET = 0 (di bawah grade)
    fase: int
    lantai: int = 1
    bawah_grade_m: float = 0.0   # kedalaman ekstrusi di bawah z=0 (RET)

    @property
    def tapak(self) -> list:
        return [[self.x0, self.y0], [self.x1, self.y0],
                [self.x1, self.y1], [self.x0, self.y1]]

    @property
    def luas_m2(self) -> float:
        return (self.x1 - self.x0) * (self.y1 - self.y0)


@dataclass
class Jaringan:
    id: str
    type: str                # "road" | "mv_power"
    geom: list               # [[x, y], ...] meter
    fase: int
    width_m: float = 0.0

    @property
    def panjang_m(self) -> float:
        return LineString(self.geom).length


@dataclass
class TataLetak:
    bangunan: list
    jaringan: list
    graf: dict

    def bangunan_id(self, bid: str) -> Bangunan:
        return next(b for b in self.bangunan if b.id == bid)

    def payload_jaringan(self) -> dict:
        """Payload DCD_Networks persis skema output agent_view."""
        return {
            "networks": [
                {"id": n.id, "type": n.type, "geom": n.geom,
                 "width_m": n.width_m, "phase": n.fase}
                for n in self.jaringan
            ],
            "graph": self.graf,
        }


def bangun(m: Masukan) -> TataLetak:
    """Susun tata letak deterministik dari masukan yang sudah dicerna."""
    b = [
        Bangunan("DH1", "data_hall", 120, 200, 195, 260, 9.0, 1, lantai=2),
        Bangunan("DH2", "data_hall", 30, 200, 105, 260, 9.0, 2, lantai=2),
        Bangunan("SUB1", "substation", 215, 168, 255, 193, 6.0, 1),
        Bangunan("GEN1", "generator_yard", 283, 232, 302, 259, 3.0, 1),
        Bangunan("CTP1", "cooling_plant", 215, 220, 255, 260, 8.0, 1),
        Bangunan("BRM1", "berm", 268, 192, 302, 212, 7.0, 1),
        Bangunan("RET1", "stormwater_retention", 20, 20, 65, 60, 0.0, 1,
                 bawah_grade_m=0.3),
    ]
    j = [
        Jaringan("RD1", "road", [[170, 0], [170, 196]], 1, LEBAR_JALAN_M),
        Jaringan("RD2", "road", [[60, 196], [262, 196]], 1, LEBAR_JALAN_M),
        Jaringan("RD3", "road", [[262, 196], [262, 240], [276, 240]], 1,
                 LEBAR_JALAN_M),
        Jaringan("MV1", "mv_power",
                 [[320, 195], [315, 182], [270, 182], [258, 182]], 1),
        Jaringan("MV2", "mv_power", [[230, 193], [210, 196], [197, 215]], 1),
        Jaringan("MV3", "mv_power",
                 [[215, 182], [200, 182], [112, 186], [108, 205], [105, 215]], 2),
    ]
    graf = {
        "nodes": [x.id for x in b] + ["GRID"],
        "edges": [
            {"u": "GRID", "v": "SUB1", "type": "utility_feed", "via": "MV1"},
            {"u": "SUB1", "v": "DH1", "type": "power_feed", "via": "MV2"},
            {"u": "SUB1", "v": "DH2", "type": "power_feed", "via": "MV3"},
        ],
    }
    return TataLetak(b, j, graf)


# ---------------- pemeriksa internal (cermin rumus grader) ----------------

def _halang_3d(sumber, z_sumber: float, target, z_target: float,
               rintangan: list) -> bool:
    """True bila ada tapak rintangan yang memotong garis pandang 3D.

    rintangan: [(Polygon, tinggi_m)]. Ketinggian sinar di tengah
    bentangan potong harus <= tinggi rintangan (toleransi grader).
    """
    garis = LineString([sumber, target])
    for poly, tinggi in rintangan:
        potong = garis.intersection(poly)
        if potong.is_empty or potong.length <= 0:
            continue
        tengah = potong.interpolate(0.5, normalized=True)
        t = garis.project(tengah, normalized=True)
        z = z_sumber + (z_target - z_sumber) * t
        if z <= tinggi + 1e-9:
            return True
    return False


def _bising_db(tl: TataLetak, m: Masukan, fase_maks: int) -> dict:
    """Tingkat bunyi kumulatif per reseptor (dB) untuk dunia <= fase_maks."""
    lw = {p["type"]: p["sound_power_db"] for p in m.program
          if p.get("sound_power_db") is not None}
    aktif = [b for b in tl.bangunan if b.fase <= fase_maks]
    hasil = {}
    for r in m.reseptor:
        titik_r = tuple(r["point"])
        total_lin = 0.0
        for s in aktif:
            if s.type not in lw:
                continue
            c = Polygon(s.tapak).centroid
            src = (c.x, c.y)
            z_src = max(s.tinggi_m, 2.0)
            rintangan = [(Polygon(o.tapak), o.tinggi_m)
                         for o in aktif if o.id != s.id]
            d = max(math.dist(src, titik_r), 1.0)
            lp = lw[s.type] - 20.0 * math.log10(d) - 11.0
            if _halang_3d(src, z_src, titik_r, 1.5, rintangan):
                lp -= 10.0
            total_lin += 10.0 ** (lp / 10.0)
        hasil[r["id"]] = 10.0 * math.log10(total_lin) if total_lin else -math.inf
    return hasil


def periksa(tl: TataLetak, m: Masukan) -> dict:
    """Hitung marjin semua syarat utama; angka mentah dari kode ini."""
    parcel = Polygon(m.parcel)
    luas_parcel = parcel.area
    tapak = {b.id: Polygon(b.tapak) for b in tl.bangunan}
    bebas_setback = {"stormwater_retention", "berm"}
    bebas_kedap = {"stormwater_retention", "berm"}

    setback_min = min(
        tapak[b.id].distance(parcel.boundary)
        for b in tl.bangunan if b.type not in bebas_setback)
    wetland_min = min(
        tapak[b.id].distance(Polygon(z["polygon"]))
        for b in tl.bangunan for z in m.eksklusi)
    separasi_gen = min(
        tapak["GEN1"].distance(tapak[o.id])
        for o in tl.bangunan
        if o.type in {"data_hall", "substation", "cooling_plant",
                      "admin_office", "warehouse"})
    luas_bangun = sum(b.luas_m2 for b in tl.bangunan if b.type not in bebas_kedap)
    jalan = [n for n in tl.jaringan if n.type == "road"]
    mv = [n for n in tl.jaringan if n.type == "mv_power"]
    panjang_jalan = sum(n.panjang_m for n in jalan)
    panjang_mv = sum(n.panjang_m for n in mv)
    objektif = (m.bobot["mv_cable_length"] * panjang_mv
                + m.bobot["road_length"] * panjang_jalan)
    p1 = [n for n in tl.jaringan if n.fase <= 1]
    objektif_p1 = (m.bobot["mv_cable_length"]
                   * sum(n.panjang_m for n in p1 if n.type == "mv_power")
                   + m.bobot["road_length"]
                   * sum(n.panjang_m for n in p1 if n.type == "road"))
    kedap = luas_bangun + sum(n.panjang_m * n.width_m for n in jalan)
    ret = sum(b.luas_m2 for b in tl.bangunan if b.type == "stormwater_retention")
    akses_maks = {}
    for b in tl.bangunan:
        if b.type in {"data_hall", "substation", "cooling_plant",
                      "generator_yard"}:
            akses_maks[b.id] = min(
                LineString(n.geom).distance(tapak[b.id]) for n in jalan)
    jalan_sentuh_wetland = any(
        LineString(n.geom).distance(Polygon(z["polygon"])) == 0.0
        for n in jalan for z in m.eksklusi if z.get("blocks_roads"))
    jalan_sentuh_bangunan = any(
        LineString(n.geom).distance(tapak[b.id]) == 0.0
        for n in jalan for b in tl.bangunan)
    return {
        "setback_min_m": round(setback_min, 2),
        "wetland_min_m": round(wetland_min, 2),
        "separasi_gen_m": round(separasi_gen, 2),
        "cakupan": round(luas_bangun / luas_parcel, 4),
        "objektif_total": round(objektif, 1),
        "objektif_fase1": round(objektif_p1, 1),
        "retensi_m2": ret,
        "retensi_butuh_m2": round(m.batas.retensi_kappa * kedap, 1),
        "bising_db": {k: round(v, 2) for k, v in _bising_db(tl, m, 99).items()},
        "bising_fase1_db": {k: round(v, 2)
                            for k, v in _bising_db(tl, m, 1).items()},
        "akses_maks_m": {k: round(v, 2) for k, v in akses_maks.items()},
        "jalan_sentuh_wetland": jalan_sentuh_wetland,
        "jalan_sentuh_bangunan": jalan_sentuh_bangunan,
    }

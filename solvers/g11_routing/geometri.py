"""Geometri kotak aksis-sejajar (AABB) — semua koordinat float milimeter (mm).

Masuk/keluar setiap fungsi: mm. Kotak dinyatakan ``(minx, miny, minz,
maxx, maxy, maxz)``; elemen grader semuanya prisma kotak aksis-sejajar,
jadi tumpang-tindih AABB > toleransi pada ketiga sumbu == interpenetrasi
padat (persis uji ``_box_clashes`` grader).
"""
from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class Elemen:
    """Satu elemen kotak: latar (rak/kolom/dll) atau segmen rute."""

    kind: str
    name: str
    lo: tuple[float, float, float]
    hi: tuple[float, float, float]
    facing: str | None = None
    psets: dict = field(default_factory=dict)

    @property
    def ukuran(self) -> tuple[float, float, float]:
        return tuple(self.hi[i] - self.lo[i] for i in range(3))

    @property
    def pusat(self) -> tuple[float, float, float]:
        return tuple((self.lo[i] + self.hi[i]) / 2.0 for i in range(3))


def tumpang(e1: Elemen, e2: Elemen) -> tuple[float, float, float]:
    """Kedalaman tumpang-tindih per sumbu (mm); negatif bila terpisah."""
    return tuple(
        min(e1.hi[i], e2.hi[i]) - max(e1.lo[i], e2.lo[i]) for i in range(3)
    )


def bentrok(e1: Elemen, e2: Elemen, tol_mm: float) -> bool:
    """True bila interpenetrasi > tol_mm pada KETIGA sumbu (aturan grader)."""
    return min(tumpang(e1, e2)) > tol_mm


def jarak(e1: Elemen, e2: Elemen, sumbu=(0, 1, 2)) -> float:
    """Jarak kotak: maksimum celah per sumbu terpilih (mm); negatif bila tumpang.

    Sama dengan ``_gap_mm`` grader — dipakai uji sambungan (250 mm) dan
    uji jangkauan CRAH (2500 mm, denah saja: sumbu=(0,1)).
    """
    return max(
        max(e1.lo[i], e2.lo[i]) - min(e1.hi[i], e2.hi[i]) for i in sumbu
    )


def titik_di_poligon(poligon, x: float, y: float) -> bool:
    """Ray-casting; titik di tepi dianggap di dalam (semantik dcgen.units)."""
    inside = False
    j = len(poligon) - 1
    for i in range(len(poligon)):
        xi, yi = poligon[i]
        xj, yj = poligon[j]
        if (yi > y) != (yj > y):
            x_cross = (xj - xi) * (y - yi) / (yj - yi) + xi
            if x < x_cross:
                inside = not inside
        j = i
    return inside


def kotak_di_poligon(poligon, x0, y0, x1, y1) -> bool:
    """True bila keempat sudut kotak di dalam poligon aula (semantik grader)."""
    return all(
        titik_di_poligon(poligon, px, py)
        for px, py in ((x0, y0), (x1, y0), (x1, y1), (x0, y1))
    )

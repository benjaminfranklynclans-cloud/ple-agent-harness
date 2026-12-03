"""A* deterministik di grid denah 2D — semua koordinat milimeter (mm).

Dipakai untuk jalur spur CHW di plenum bawah lantai: grid sel ``langkah_mm``,
rintangan = tapak elemen (diinflate ``margin_mm``), gerak 4-arah
(aksis-sejajar), biaya = panjang Manhattan (mm). Deterministik: urutan
tetangga tetap (E, N, W, S) dan antre prioritas diikat ``(f, h, x, y)``
sehingga hasil tidak bergantung pada urutan iterasi dict/set.
"""
from __future__ import annotations

import heapq


def cari_jalur(
    awal: tuple[float, float],
    tujuan: tuple[float, float],
    rintangan: list[tuple[float, float, float, float]],
    batas: tuple[float, float, float, float],
    langkah_mm: float = 100.0,
    margin_mm: float = 5.0,
) -> list[tuple[float, float]] | None:
    """Jalur aksis-sejajar awal->tujuan (daftar titik sudut, mm) atau None.

    ``rintangan``/``batas`` = (minx, miny, maxx, maxy) dalam mm. Titik awal
    dan tujuan dibulatkan ke sel grid terdekat; sel terlarang bila pusatnya
    masuk rintangan terinflate. Sel awal/tujuan selalu diizinkan.
    """
    x0, y0, x1, y1 = batas
    nx = int(round((x1 - x0) / langkah_mm))
    ny = int(round((y1 - y0) / langkah_mm))

    def ke_sel(p):
        return (
            min(max(int(round((p[0] - x0) / langkah_mm)), 0), nx),
            min(max(int(round((p[1] - y0) / langkah_mm)), 0), ny),
        )

    def pusat(sel):
        return (x0 + sel[0] * langkah_mm, y0 + sel[1] * langkah_mm)

    def terlarang(sel) -> bool:
        cx, cy = pusat(sel)
        for a, b, c, d in rintangan:
            if a - margin_mm <= cx <= c + margin_mm and b - margin_mm <= cy <= d + margin_mm:
                return True
        return False

    s, t = ke_sel(awal), ke_sel(tujuan)
    buka: list = []
    heapq.heappush(buka, (0.0, 0.0, s[0], s[1]))
    g_skor = {s: 0.0}
    induk: dict = {}
    tutup: set = set()
    while buka:
        _f, _h, cx, cy = heapq.heappop(buka)
        sel = (cx, cy)
        if sel in tutup:
            continue
        tutup.add(sel)
        if sel == t:
            jalur = [pusat(sel)]
            while sel in induk:
                sel = induk[sel]
                jalur.append(pusat(sel))
            jalur.reverse()
            return _sederhanakan(jalur)
        for dx, dy in ((1, 0), (0, 1), (-1, 0), (0, -1)):
            nb = (cx + dx, cy + dy)
            if not (0 <= nb[0] <= nx and 0 <= nb[1] <= ny):
                continue
            if nb != t and terlarang(nb):
                continue
            g_baru = g_skor[sel] + langkah_mm
            if g_baru < g_skor.get(nb, float("inf")):
                g_skor[nb] = g_baru
                induk[nb] = sel
                h = (abs(nb[0] - t[0]) + abs(nb[1] - t[1])) * langkah_mm
                heapq.heappush(buka, (g_baru + h, h, nb[0], nb[1]))
    return None


def _sederhanakan(jalur: list[tuple[float, float]]) -> list[tuple[float, float]]:
    """Buang titik tengah yang segaris (jalur tetap aksis-sejajar, mm)."""
    if len(jalur) <= 2:
        return jalur
    out = [jalur[0]]
    for i in range(1, len(jalur) - 1):
        (ax, ay), (bx, by), (cx, cy) = jalur[i - 1], jalur[i], jalur[i + 1]
        if (ax == bx == cx) or (ay == by == cy):
            continue
        out.append(jalur[i])
    out.append(jalur[-1])
    return out

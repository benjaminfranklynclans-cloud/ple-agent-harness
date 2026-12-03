"""Pembaca DXF: teks berposisi, poli-garis, dan garis, dikelompokkan per lapisan.

Fungsi: satu-satunya pintu membaca gambar CAD. DXF tugas-tugas ini memakai
satuan kaki (wind/seismic) — parser pemanggil yang menyatakan konversinya.
Teks dikembalikan bersama titik sisipnya supaya label bisa dipasangkan ke
geometri terdekat (mis. label zona Z22 ke persegi zonanya).

Masuk: path DXF. Keluar: objek dokumen ezdxf + daftar dict sederhana.
"""
from __future__ import annotations


def baca(path):
    """Buka DXF dan kembalikan dokumen ezdxf."""
    import ezdxf
    return ezdxf.readfile(str(path))


def teks(doc) -> list[dict]:
    """Semua TEXT/MTEXT: {teks, layer, x, y} pada titik sisip."""
    out = []
    for e in doc.modelspace():
        if e.dxftype() == "TEXT":
            t, ins = e.dxf.text, e.dxf.insert
        elif e.dxftype() == "MTEXT":
            t, ins = e.text, e.dxf.insert
        else:
            continue
        out.append({"teks": t, "layer": e.dxf.layer,
                    "x": float(ins.x), "y": float(ins.y)})
    return out


def poligaris(doc, layer: str | None = None) -> list[list[tuple]]:
    """Semua LWPOLYLINE (opsional satu lapisan): list titik (x, y) float."""
    out = []
    for e in doc.modelspace():
        if e.dxftype() != "LWPOLYLINE":
            continue
        if layer is not None and e.dxf.layer != layer:
            continue
        out.append([(float(p[0]), float(p[1])) for p in e.get_points("xy")])
    return out


def garis(doc, layer: str | None = None) -> list[tuple]:
    """Semua LINE (opsional satu lapisan): ((x0, y0), (x1, y1))."""
    out = []
    for e in doc.modelspace():
        if e.dxftype() != "LINE":
            continue
        if layer is not None and e.dxf.layer != layer:
            continue
        s, t = e.dxf.start, e.dxf.end
        out.append(((float(s.x), float(s.y)), (float(t.x), float(t.y))))
    return out


def kotak_dari_poligaris(pts: list[tuple]) -> tuple:
    """Kotak pembatas (x0, x1, y0, y1) dari titik-titik poligaris."""
    xs = [p[0] for p in pts]
    ys = [p[1] for p in pts]
    return (min(xs), max(xs), min(ys), max(ys))


def label_terdekat(labels: list[dict], x: float, y: float, pola: str | None = None) -> str | None:
    """Teks label terdekat ke titik (x, y); `pola` = awalan teks yang diterima."""
    import re
    best, bd = None, 1e18
    for lb in labels:
        if pola and not re.match(pola, lb["teks"].strip()):
            continue
        d = (lb["x"] - x) ** 2 + (lb["y"] - y) ** 2
        if d < bd:
            best, bd = lb["teks"].strip(), d
    return best

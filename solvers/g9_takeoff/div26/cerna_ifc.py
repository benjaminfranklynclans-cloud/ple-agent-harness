"""Cerna model koordinasi IFC (BLDG4410-E_RevC.ifc) — geometri design basis.

Yang diambil:
- ruang: nomor, nama, asal (x, y) ft, extents (w, d) ft, tinggi plafon ft,
  jenis ruang dari nama (untuk target IES-26 11.6);
- luminaire per ruang: type mark (dicocokkan lewat deskripsi type object
  ke jadwal E-501), posisi (x, y) ft relatif gedung, tinggi pasang ft;
- run raceway: per feeder tag — panjang rute satu arah (ft, dari polyline
  SweptDiskSolid, mm/304,8), jumlah raceway (grup segmen CND-<tag>-<run>-*),
  trade size (NominalDiameter mm/25,4);
- bus: distribution board, trafo, ATS dari elemen IFC.

Referensi raceway yang BUKAN feeder FDB-01 (FA-*, TEL-*, H2A-REVB yang
superseded) tidak dibuang diam-diam: dikembalikan sebagai temuan.
"""
from __future__ import annotations

import math
import re
from dataclasses import dataclass, field
from pathlib import Path

MM_FT = 1 / 304.8

_KIND = [
    ("lobby", "lobby"), ("open office", "open_office"), ("office", "office"),
    ("conference", "conference"), ("training", "training"),
    ("break", "break"), ("corridor", "corridor"), ("toilet", "toilet"),
    ("restroom", "toilet"), ("janitor", "janitor"), ("storage", "storage"),
    ("mechanical", "mechanical"), ("electrical", "electrical"),
    ("communications", "communications"), ("comm ", "communications"),
]


def jenis_ruang(nama: str) -> str:
    n = nama.lower()
    for kunci, kind in _KIND:
        if kunci in n:
            return kind
    if "comm" in n:
        return "communications"
    return "office"


@dataclass
class Ruang:
    number: str
    name: str
    kind: str
    x: float
    y: float
    w: float
    d: float
    ceiling: float
    lum_type: str = ""
    lum_xy: list = field(default_factory=list)
    lum_z: float = 0.0

    @property
    def area(self) -> float:
        return self.w * self.d

    @property
    def qty(self) -> int:
        return len(self.lum_xy)


@dataclass
class RunFeeder:
    tag: str
    length_ft: float
    n_raceways: int
    trade_in: float


def _props(e) -> dict:
    out = {}
    for p in e.IsDefinedBy or []:
        ps = p.RelatingPropertyDefinition
        if ps.is_a("IfcPropertySet"):
            for pr in ps.HasProperties:
                try:
                    out[pr.Name] = pr.NominalValue.wrappedValue
                except Exception:
                    pass
    return out


def _polyline_len(e) -> float:
    tot = 0.0
    for r in e.Representation.Representations:
        for it in r.Items:
            if it.is_a("IfcSweptDiskSolid"):
                pts = [tuple(c.Coordinates) for c in it.Directrix.Points]
                for a, b in zip(pts, pts[1:]):
                    tot += math.dist(a, b)
    return tot


def cerna_ifc(path: Path, desc_ke_mark: dict[str, str]):
    import ifcopenshell
    m = ifcopenshell.open(str(path))

    # ---- ruang + luminaire
    ruang: dict[str, Ruang] = {}
    for sp in m.by_type("IfcSpace"):
        num = str(_props(sp).get("Reference") or sp.Name)
        prof = depth = None
        for r in sp.Representation.Representations:
            for it in r.Items:
                if it.is_a("IfcExtrudedAreaSolid"):
                    prof, depth = it.SweptArea, it.Depth
        loc = sp.ObjectPlacement.RelativePlacement.Location.Coordinates
        ruang[num] = Ruang(
            number=num, name=sp.LongName or sp.Name,
            kind=jenis_ruang(sp.LongName or sp.Name),
            x=loc[0] * MM_FT, y=loc[1] * MM_FT,
            w=prof.XDim * MM_FT, d=prof.YDim * MM_FT,
            ceiling=depth * MM_FT)
    type_mark = {}
    for rel in m.by_type("IfcRelDefinesByType"):
        t = rel.RelatingType
        mark = desc_ke_mark.get(t.Name)
        if mark:
            for o in rel.RelatedObjects:
                type_mark[o.id()] = mark
    z_dasar = {}
    for sp in m.by_type("IfcSpace"):
        num = str(_props(sp).get("Reference") or sp.Name)
        z_dasar[num] = sp.ObjectPlacement.RelativePlacement.Location.Coordinates[2] * MM_FT
    for fx in m.by_type("IfcLightFixture"):
        mm = re.match(r"LTG-(\d+)-", fx.Name or "")
        if not mm or mm.group(1) not in ruang:
            continue
        r = ruang[mm.group(1)]
        loc = fx.ObjectPlacement.RelativePlacement.Location.Coordinates
        r.lum_xy.append((loc[0] * MM_FT, loc[1] * MM_FT))
        # tinggi pasang di atas lantai storey ruangnya (bukan absolut)
        r.lum_z = loc[2] * MM_FT - z_dasar.get(mm.group(1), 0.0)
        if fx.id() in type_mark:
            r.lum_type = type_mark[fx.id()]

    # ---- run raceway per feeder
    grup: dict[str, dict[str, float]] = {}
    trade: dict[str, float] = {}
    for s in m.by_type("IfcCableCarrierSegment"):
        tag = _props(s).get("Reference")
        if not tag:
            continue
        mm = re.match(r"CND-.+-(\d+)-\d+$", s.Name or "")
        run = mm.group(1) if mm else "1"
        grup.setdefault(tag, {})[run] = grup.setdefault(tag, {}).get(run, 0.0) \
            + _polyline_len(s) * MM_FT
        dia = _props(s).get("NominalDiameter")
        if dia:
            trade[tag] = round(dia / 25.4, 2)
    runs = {t: RunFeeder(t, max(v.values()), len(v), trade.get(t, 0.0))
            for t, v in grup.items()}

    # ---- bus
    bus = [e.Name for e in m.by_type("IfcElectricDistributionBoard")] + \
          [e.Name for e in m.by_type("IfcSwitchingDevice")]
    trafo = [e.Name for e in m.by_type("IfcTransformer")]
    return {"ruang": ruang, "runs": runs, "bus": sorted(bus),
            "trafo": sorted(trafo)}

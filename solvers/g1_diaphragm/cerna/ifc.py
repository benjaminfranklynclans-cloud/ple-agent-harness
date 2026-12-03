"""Pembaca geometri IFC untuk tugas G1.

Fungsi: mengekstrak geometri as-built dari model IFC (satuan model = mm,
dikonversi ke ft/in di batas lewat Pint):
- angin (NDDC-A2 Federated Model): denah slab (footprint), panel-panel
  pracetak per garis dinding (Pset_PrecastPanel) dan bukaannya
  (IfcOpeningElement + IfcRelVoidsElement, termasuk bukaan field-cut).
- roof-deck (DC2-A-STR RevC): sumbu grid, garis joist/girder dari IfcBeam,
  bukaan slab (IfcRelVoidsElement pada IfcSlab), obstruksi atap
  (IfcBuildingElementProxy + Pset_RoofObstruction, berat kg -> lb),
  rangka braced (IfcMember + Pset_BracedFrame), tinggi parapet (IfcWall).

Masuk: path IFC. Keluar: dict geometri dalam ft (berat dalam lb).
"""
from __future__ import annotations

from ..units import to_unit

MM_FT = 304.8  # mm per ft (dokumen model note roof; IFC angin juga mm)


def _psets(el) -> dict:
    from ifcopenshell.util.element import get_psets
    return get_psets(el)


def _profil_titik(el) -> list[tuple]:
    """Titik-titik profil sapuan (x, y) elemen ekstrusi, koordinat model mm."""
    rep = el.Representation.Representations[0].Items[0]
    prof = rep.SweptArea
    if hasattr(prof, "OuterCurve"):
        return [(float(p.Coordinates[0]), float(p.Coordinates[1]))
                for p in prof.OuterCurve.Points]
    # IfcRectangleProfileDef: persegi berpusat di Position (atau asal)
    pos = prof.Position.Location.Coordinates if prof.Position else (0.0, 0.0)
    cx, cy = float(pos[0]), float(pos[1])
    hx, hy = float(prof.XDim) / 2.0, float(prof.YDim) / 2.0
    return [(cx - hx, cy - hy), (cx + hx, cy - hy),
            (cx + hx, cy + hy), (cx - hx, cy + hy)]


def _penempatan(el) -> tuple:
    """Offset (dx, dy) rantai IfcLocalPlacement elemen (rotasi = identitas
    pada kedua model tugas ini; diverifikasi dari RefDirection bawaan)."""
    dx = dy = 0.0
    pl = el.ObjectPlacement
    while pl is not None:
        rp = getattr(pl, "RelativePlacement", None)
        if rp is not None:
            loc = rp.Location.Coordinates
            dx += float(loc[0])
            dy += float(loc[1])
        pl = getattr(pl, "PlacementRelTo", None)
    return dx, dy


def _kotak(el) -> tuple:
    """Kotak denah (x0, x1, y0, y1) dalam ft dari profil + penempatan."""
    dx, dy = _penempatan(el)
    pts = _profil_titik(el)
    xs = [(p[0] + dx) / MM_FT for p in pts]
    ys = [(p[1] + dy) / MM_FT for p in pts]
    return (min(xs), max(xs), min(ys), max(ys))


# ------------------------------------------------------------------ angin
def angin_panel(path) -> tuple[dict, list, float]:
    """Panel as-built per garis dinding + footprint + elevasi dek (ft).

    Keluar: (panels, footprint, roof_z_ft) dengan panels berbentuk
    {line: [{mark, s0, s1, t_in, openings: [[s0, s1, z0, z1]], top_z}]} —
    stasiun s diukur sepanjang sumbu garis (x untuk garis X, y untuk garis Y)
    persis konvensi truth.json.
    """
    import ifcopenshell
    f = ifcopenshell.open(str(path))
    # bukaan -> dinding pemiliknya
    pemilik = {}
    for rel in f.by_type("IfcRelVoidsElement"):
        pemilik[rel.RelatedOpeningElement.Name] = rel.RelatingBuildingElement.Name
    bukaan = {}
    for o in f.by_type("IfcOpeningElement"):
        ps = _psets(o).get("Pset_OpeningCommon", {})
        bukaan[o.Name] = {
            "s0": to_unit(ps["StartStationMm"], "millimeter", "foot"),
            "s1": to_unit(ps["EndStationMm"], "millimeter", "foot"),
            "z0": to_unit(ps["SillElevationMm"], "millimeter", "foot"),
            "z1": to_unit(ps["HeadElevationMm"], "millimeter", "foot"),
            "provenance": ps.get("Provenance", ""),
        }
    panels: dict[str, list] = {}
    for w in f.by_type("IfcWall"):
        ps = _psets(w).get("Pset_PrecastPanel")
        if not ps:
            continue
        ops = []
        for oname, wall in pemilik.items():
            if wall == w.Name:
                o = bukaan[oname]
                ops.append([o["s0"], o["s1"], o["z0"], o["z1"]])
        panels.setdefault(ps["WallLine"], []).append({
            "mark": ps["PanelMark"],
            "s0": to_unit(ps["StartStationMm"], "millimeter", "foot"),
            "s1": to_unit(ps["EndStationMm"], "millimeter", "foot"),
            "t_in": to_unit(ps["ThicknessMm"], "millimeter", "inch"),
            "openings": sorted(ops),
            "top_z": to_unit(ps["TopElevationMm"], "millimeter", "foot"),
        })
    for v in panels.values():
        v.sort(key=lambda p: p["s0"])
    slab = f.by_type("IfcSlab")[0]
    pts = _profil_titik(slab)
    footprint = [[round(p[0] / MM_FT, 6), round(p[1] / MM_FT, 6)] for p in pts[:-1]]
    roof_z = float(_psets(slab)["Pset_RoofCommon"]["TopOfDeckElevationFt"])
    return panels, footprint, roof_z


# ------------------------------------------------------------------ roof
def roof_geometri(path) -> dict:
    """Geometri atap dari IFC RevC: grid, joist, girder, bukaan, obstruksi,
    rangka braced, parapet, elevasi atap. Semua panjang ft, berat lb."""
    import ifcopenshell
    f = ifcopenshell.open(str(path))
    grid_x, grid_y = [], []
    g = f.by_type("IfcGrid")[0]
    for ax in g.UAxes:
        x = float(ax.AxisCurve.Points[0].Coordinates[0]) / MM_FT
        grid_x.append([ax.AxisTag, x])
    for ax in g.VAxes:
        y = float(ax.AxisCurve.Points[0].Coordinates[1]) / MM_FT
        grid_y.append([ax.AxisTag, y])
    joist_x, girder_y = set(), set()
    for b in f.by_type("IfcBeam"):
        x0, x1, y0, y1 = _kotak(b)
        if b.Name.startswith("JG"):
            girder_y.add(round((y0 + y1) / 2.0, 6))
        else:
            joist_x.add(round((x0 + x1) / 2.0, 6))
    bukaan = []
    slab = f.by_type("IfcSlab")[0]
    for rel in slab.HasOpenings:
        o = rel.RelatedOpeningElement
        ps = _psets(o).get("Pset_RoofOpening", {})
        x0, x1, y0, y1 = _kotak(o)
        bukaan.append({"tag": o.Name, "kind": ps.get("OpeningPurpose", ""),
                       "x0": x0, "x1": x1, "y0": y0, "y1": y1})
    bukaan.sort(key=lambda o: o["tag"])
    rtus, penthouse, screens = [], None, []
    for e in f.by_type("IfcBuildingElementProxy"):
        ps = _psets(e).get("Pset_RoofObstruction", {})
        x0, x1, y0, y1 = _kotak(e)
        h = to_unit(ps["HeightAboveRoof"], "millimeter", "foot")
        if e.Name.startswith("RTU"):
            rtus.append({"tag": e.Name, "x0": x0, "x1": x1, "y0": y0, "y1": y1,
                         "height_ft": h,
                         "weight_lb": to_unit(ps["OperatingWeight"], "kilogram", "pound")})
        elif e.Name == "MEP-PH-1":
            penthouse = {"tag": e.Name, "x0": x0, "x1": x1, "y0": y0, "y1": y1,
                         "height_ft": h}
        elif e.Name.startswith("SCR"):
            # dinding layar: garis tengah (sisi panjang nol-tebal pada truth)
            if (x1 - x0) >= (y1 - y0):
                screens.append({"tag": e.Name, "x0": x0, "x1": x1,
                                "y0": round((y0 + y1) / 2.0, 6),
                                "y1": round((y0 + y1) / 2.0, 6), "height_ft": h})
            else:
                screens.append({"tag": e.Name, "x0": round((x0 + x1) / 2.0, 6),
                                "x1": round((x0 + x1) / 2.0, 6),
                                "y0": y0, "y1": y1, "height_ft": h})
    rtus.sort(key=lambda r: int(r["tag"].split("-")[1]))
    screens.sort(key=lambda s: s["tag"])
    frames, seen = [], set()
    for m in f.by_type("IfcMember"):
        ps = _psets(m).get("Pset_BracedFrame", {})
        ref = ps.get("Reference")
        if not ref or ref in seen:
            continue
        seen.add(ref)
        arah = ps["FrameDirection"]
        frames.append({"tag": ref, "dir": arah,
                       "line": to_unit(ps["WallLine"], "millimeter", "foot"),
                       "lo": to_unit(ps["BayFrom"], "millimeter", "foot"),
                       "hi": to_unit(ps["BayTo"], "millimeter", "foot"),
                       "k": float(ps["RoofLevelStiffness"])})
    frames.sort(key=lambda fr: fr["tag"])
    parapet = None
    for w in f.by_type("IfcWall"):
        ps = _psets(w).get("Pset_RoofObstruction", {})
        if ps.get("ObstructionType") == "PARAPET":
            parapet = to_unit(ps["HeightAboveRoof"], "millimeter", "foot")
    storey = f.by_type("IfcBuildingStorey")[0]
    return {"grid_x": grid_x, "grid_y": grid_y,
            "joist_x": sorted(joist_x), "girder_y": sorted(girder_y),
            "openings": bukaan, "rtus": rtus, "penthouse": penthouse,
            "screen_walls": screens, "frames": frames,
            "parapet_ht_ft": parapet,
            "roof_elev_ft": to_unit(storey.Elevation, "millimeter", "foot")}

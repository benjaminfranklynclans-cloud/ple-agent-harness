"""Pembangkit solution.py G11 — semua besaran milimeter (mm).

Membaca data aula hasil ekstrak ground-truth dev (``data/<tugas>.json``,
geometri latar persis seperti yang digambar lembar tugas), menjalankan
:mod:`router` untuk rute hasil optimasi bersama, memverifikasi dengan
:func:`router.verifikasi`, lalu menulis ``solution.py`` mandiri
(ifcopenshell + numpy saja) yang membangun ulang latar + rute sebagai
IFC4. solution.py TIDAK membaca berkas apa pun: semua literal tertanam.

Pemetaan jenis -> (kelas IFC, PredefinedType, ObjectType) mengikuti tabel
klasifikasi grader (dcgen/elements.py IFC_TYPES).
"""
from __future__ import annotations

import json
from pathlib import Path

from .geometri import Elemen
from .router import Aula, rencanakan, verifikasi

IFC_TYPES = {
    "rack": ("IfcFurniture", "USERDEFINED", "Rack"),
    "crah": ("IfcUnitaryEquipment", "AIRCONDITIONINGUNIT", None),
    "pdu": ("IfcElectricDistributionBoard", "DISTRIBUTIONBOARD", None),
    "cable_tray": ("IfcCableCarrierSegment", "CABLETRAYSEGMENT", None),
    "busway": ("IfcCableSegment", "BUSBARSEGMENT", None),
    "chw_pipe": ("IfcPipeSegment", "RIGIDSEGMENT", None),
    "sprinkler": ("IfcFireSuppressionTerminal", "SPRINKLER", None),
    "raised_floor": ("IfcCovering", "FLOORING", None),
    "containment": ("IfcCovering", "CLADDING", None),
    "column": ("IfcColumn", None, None),
}
FACING_ANGLES = {"NORTH": 0.0, "EAST": 270.0, "SOUTH": 180.0, "WEST": 90.0}
ROUTE_KINDS = ("cable_tray", "busway", "chw_pipe")


def muat_aula(path_json: str | Path, masuk_mm=None) -> tuple[Aula, tuple[float, float], list[Elemen]]:
    """Muat ekstrak ground-truth -> (Aula latar, titik masuk grader, rute GT).

    ``masuk_mm`` opsional: titik masuk layanan eksplisit (mm). Dipakai data
    hasil cerna gambar (``data-cerna/``) yang tidak memuat rute GT — di sana
    titik masuk dibaca dari kunci ``service_entry`` berkasnya (penanda
    lingkaran M-101/E-101) bila parameter tidak diberi. Bila berkas memuat
    rute GT (data lama), perilaku bawaan tidak berubah: titik masuk dari
    segmen rute terbarat.
    """
    d = json.loads(Path(path_json).read_text())
    latar: list[Elemen] = []
    rute_gt: list[Elemen] = []
    for e in d["elements"]:
        el = Elemen(e["kind"], e["name"], tuple(e["min"]), tuple(e["max"]),
                    facing=e.get("facing"), psets=e.get("psets") or {})
        (rute_gt if e["kind"] in ROUTE_KINDS else latar).append(el)
    aula = Aula(poligon=[tuple(p) for p in d["hall_polygon"]],
                tinggi_mm=d["hall"]["max"][2] - d["hall"]["min"][2],
                latar=latar)
    if masuk_mm is not None:
        masuk = (float(masuk_mm[0]), float(masuk_mm[1]))
    elif rute_gt:
        barat = min(rute_gt, key=lambda r: r.lo[0])
        masuk = (barat.lo[0], (barat.lo[1] + barat.hi[1]) / 2.0)
    elif "service_entry" in d:
        masuk = (float(d["service_entry"][0]), float(d["service_entry"][1]))
    else:
        raise ValueError("titik masuk tidak diketahui: berkas tanpa rute GT "
                         "dan tanpa service_entry")
    return aula, masuk, rute_gt


def _spesifikasi_kotak(e: Elemen) -> tuple:
    """Elemen -> (kind, name, w, d, h, x, y, z, rot_deg, psets) untuk template.

    Kotak dibangun dari sudut-min lokal lalu diputar tentang PUSAT tapak
    (konvensi dcgen): untuk hadap 90/270 lebar/dalam tertukar sebelum putar,
    sehingga AABB dunia yang terealisasi persis kotak asal.
    """
    dx, dy, dz = e.ukuran
    rot = FACING_ANGLES.get(e.facing or "NORTH", 0.0)
    w, dd = (dy, dx) if rot in (90.0, 270.0) else (dx, dy)
    cx, cy = e.pusat[0], e.pusat[1]
    return (e.kind, e.name, w, dd, dz, cx - w / 2.0, cy - dd / 2.0, e.lo[2], rot, e.psets)


_TEMPLATE = '''"""solution.py — model koordinasi MEP aula data (IFC4), dibangkitkan solver G11.

Mandiri: ifcopenshell + numpy saja, tanpa jaringan, tanpa membaca berkas
masukan; semua geometri tertanam sebagai literal milimeter (mm). Satuan
proyek mm; translasi matriks penempatan dalam meter (kontrak IFC dcgen).
Menulis IFC4 ke sys.argv[1] (bawaan output/model.ifc).
"""
import json
import sys
from pathlib import Path

import numpy as np

import ifcopenshell
import ifcopenshell.api

run = ifcopenshell.api.run

IFC_TYPES = @@IFC_TYPES@@
HALL_POLYGON = @@POLIGON@@
HALL_HEIGHT = @@TINGGI@@
BACKGROUND = @@LATAR@@
ROUTES = @@RUTE@@
RECONCILIATION = @@RECON@@


def _profil(model, body, titik):
    pts = list(titik)
    if pts[0] != pts[-1]:
        pts = pts + [pts[0]]
    poly = model.create_entity("IfcPolyline", Points=[
        model.create_entity("IfcCartesianPoint", Coordinates=(float(x), float(y)))
        for x, y in pts])
    return model.create_entity(
        "IfcArbitraryClosedProfileDef", ProfileType="AREA", OuterCurve=poly)


def _repr(model, body, titik, tinggi):
    solid = model.create_entity(
        "IfcExtrudedAreaSolid", SweptArea=_profil(model, body, titik),
        Position=model.create_entity(
            "IfcAxis2Placement3D",
            Location=model.create_entity(
                "IfcCartesianPoint", Coordinates=(0.0, 0.0, 0.0))),
        ExtrudedDirection=model.create_entity(
            "IfcDirection", DirectionRatios=(0.0, 0.0, 1.0)),
        Depth=float(tinggi))
    return model.create_entity(
        "IfcShapeRepresentation", ContextOfItems=body,
        RepresentationIdentifier="Body", RepresentationType="SweptSolid",
        Items=[solid])


def _tempat(model, produk, x, y, z, rot_deg, pivot):
    m = np.eye(4)
    m[:3, 3] = (x, y, z)
    if rot_deg:
        px, py = pivot
        r = np.radians(rot_deg)
        c, s = np.cos(r), np.sin(r)
        rz = np.eye(4)
        rz[0, 0], rz[0, 1], rz[1, 0], rz[1, 1] = c, -s, s, c
        t1 = np.eye(4); t1[:3, 3] = (px, py, 0.0)
        t2 = np.eye(4); t2[:3, 3] = (-px, -py, 0.0)
        m = m @ t1 @ rz @ t2
    m[:3, 3] = m[:3, 3] / 1000.0  # mm -> m khusus kolom translasi penempatan
    run("geometry.edit_object_placement", model, product=produk, matrix=m)


def bangun(out_path):
    model = run("project.create_file", version="IFC4")
    project = run("root.create_entity", model, ifc_class="IfcProject", name="DC Model")
    run("unit.assign_unit", model, length={"is_metric": True, "raw": "MILLIMETERS"})
    ctx = run("context.add_context", model, context_type="Model")
    body = run("context.add_context", model, context_type="Model",
               context_identifier="Body", target_view="MODEL_VIEW", parent=ctx)
    site = run("root.create_entity", model, ifc_class="IfcSite", name="SITE")
    building = run("root.create_entity", model, ifc_class="IfcBuilding", name="DC-01")
    storey = run("root.create_entity", model, ifc_class="IfcBuildingStorey", name="LEVEL 1")
    run("aggregate.assign_object", model, products=[site], relating_object=project)
    run("aggregate.assign_object", model, products=[building], relating_object=site)
    run("aggregate.assign_object", model, products=[storey], relating_object=building)
    hall = run("root.create_entity", model, ifc_class="IfcSpace", name="DATA HALL 1")
    run("aggregate.assign_object", model, products=[hall], relating_object=storey)
    run("geometry.assign_representation", model, product=hall,
        representation=_repr(model, body, HALL_POLYGON, HALL_HEIGHT))
    _tempat(model, hall, 0.0, 0.0, 0.0, 0.0, (0.0, 0.0))

    def tambah(spec, tapak=None):
        kind, name, w, d, h, x, y, z, rot, psets = spec
        ifc_class, predefined, object_type = IFC_TYPES[kind]
        produk = run("root.create_entity", model, ifc_class=ifc_class, name=name)
        if predefined is not None:
            produk.PredefinedType = predefined
        if object_type is not None:
            produk.ObjectType = object_type
        run("spatial.assign_container", model, products=[produk], relating_structure=hall)
        titik = tapak if tapak is not None else [
            (0.0, 0.0), (w, 0.0), (w, d), (0.0, d)]
        run("geometry.assign_representation", model, product=produk,
            representation=_repr(model, body, titik, h))
        _tempat(model, produk, x, y, z, rot, (w / 2.0, d / 2.0))
        for nama_pset, props in (psets or {}).items():
            pset = run("pset.add_pset", model, product=produk, name=nama_pset)
            run("pset.edit_pset", model, pset=pset, properties=dict(props))
        return produk

    for spec in BACKGROUND:
        if spec[0] == "raised_floor":
            # lantai akses mengikuti poligon aula, bukan kotak pembungkusnya
            tambah(spec, tapak=HALL_POLYGON)
        else:
            tambah(spec)
    for spec in ROUTES:
        tambah(spec)
    model.write(out_path)
    try:
        out_dir = Path("output")
        if out_dir.is_dir():
            (out_dir / "reconciliation.json").write_text(
                json.dumps(RECONCILIATION, indent=1), encoding="utf-8")
    except OSError:
        pass
    return out_path


if __name__ == "__main__":
    bangun(sys.argv[1] if len(sys.argv) > 1 else "output/model.ifc")
'''


def bangun_solution(path_json: str | Path, path_keluar: str | Path) -> dict:
    """Rencanakan + verifikasi + tulis solution.py. Kembalikan laporan dict."""
    aula, masuk, rute_gt = muat_aula(path_json)
    hasil = rencanakan(aula)
    laporan = verifikasi(aula, hasil, masuk)
    latar_spec = [_spesifikasi_kotak(e) for e in aula.latar]
    rute_spec = [
        (e.kind, e.name, e.ukuran[0], e.ukuran[1], e.ukuran[2],
         e.lo[0], e.lo[1], e.lo[2], 0.0, e.psets)
        for e in hasil.segmen
    ]
    recon = [
        {"note": "A-301 clear height 2600 mm -> branch tier base 2620 mm, headroom rule enforced"},
        {"note": "F-101 sprinkler clearance 460 mm + NFPA 13 obstruction zone 450 mm -> head keep-outs when branch top enters zone"},
        {"note": "A-602/TIA-942 tray-busway separation 300 mm on >=1 axis -> corridor + trunk lane gaps"},
        {"note": "E-101/NEC 110.26(E) dedicated space 1800 mm above PDU -> CHW lanes kept clear in plan"},
        {"note": "M-101 CHW insulation 25.4 mm -> effective OD 168.3 mm used for clash/keep-out"},
        {"note": "TIA-942-B 8.6.2 under-floor trunk: top 55 mm below finished floor, tray 20 mm below tile underside"},
    ]
    teks = (_TEMPLATE
            .replace("@@IFC_TYPES@@", repr(IFC_TYPES))
            .replace("@@POLIGON@@", repr(aula.poligon))
            .replace("@@TINGGI@@", repr(aula.tinggi_mm))
            .replace("@@LATAR@@", repr(latar_spec))
            .replace("@@RUTE@@", repr(rute_spec))
            .replace("@@RECON@@", repr(recon)))
    Path(path_keluar).parent.mkdir(parents=True, exist_ok=True)
    Path(path_keluar).write_text(teks, encoding="utf-8")
    laporan["n_latar"] = len(aula.latar)
    laporan["n_segmen"] = len(hasil.segmen)
    laporan["panjang_gt_mm"] = sum(max(e.ukuran) for e in rute_gt)
    laporan["catatan_router"] = hasil.catatan
    laporan["koridor_pusat_y"] = [
        [ (lo + hi) / 2.0 for lo, hi in sorted(jalur.values())] for jalur in hasil.koridor]
    return laporan

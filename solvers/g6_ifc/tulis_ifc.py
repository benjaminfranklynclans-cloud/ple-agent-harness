"""Penulis berkas IFC4 (STEP) dari tata letak, memakai ifcopenshell.

Mengikuti docs/ifc_contract.md persis:
- tepat satu IfcProject, satuan panjang SI METRE, satu IfcSite
  teragregasi di bawah proyek, semua IfcBuilding di bawah situs;
- tiap bangunan: Body 'SweptSolid' berisi IfcExtrudedAreaSolid dari
  IfcArbitraryClosedProfileDef atas IfcIndexedPolyCurve (koordinat
  dunia dalam meter, placement identitas), ekstrusi +Z;
- bangunan bertingkat (yang punya syarat GFA): IfcBuildingStorey nyata
  per lantai teragregasi di bawah bangunan, Elevation di dalam rentang
  z solid, lantai dasar di 0;
- retensi diekstrusi di BAWAH grade (z dalam [-0,3, 0]) sehingga tinggi
  terukur grader = maks z = 0 m;
- pset identitas DCD_Layout per bangunan (LayoutId IfcText, LayoutType
  IfcText, Phase IfcInteger, GrossFloorAreaM2 IfcReal untuk penggunaan
  bertingkat) lewat IfcRelDefinesByProperties;
- payload jalan/MV/graf sebagai JSON satu properti `json` pada pset
  DCD_Networks di IfcSite.

CATATAN VERSI: berkas ditulis ifcopenshell 0.9.0.post1 (venv-solver);
grader resmi memakai 0.8.5. Entitas yang dipakai adalah IFC4 baku yang
sama di kedua versi; selisih perilaku dicatat di laporan bila muncul.
"""

from __future__ import annotations

import json
from pathlib import Path

import ifcopenshell
import ifcopenshell.guid

from .masukan import Masukan
from .tata_letak import Bangunan, TataLetak


def _guid() -> str:
    return ifcopenshell.guid.new()


def _profil(f, tapak: list):
    """IfcArbitraryClosedProfileDef dari poligon tapak (meter, tertutup)."""
    titik = [tuple(map(float, p)) for p in tapak] + [tuple(map(float, tapak[0]))]
    daftar = f.create_entity("IfcCartesianPointList2D", CoordList=titik)
    kurva = f.create_entity(
        "IfcIndexedPolyCurve", Points=daftar,
        Segments=[f.create_entity("IfcLineIndex", wrappedValue=[1, 2, 3, 4, 5])],
        SelfIntersect=False)
    return f.create_entity("IfcArbitraryClosedProfileDef",
                           ProfileType="AREA", ProfileName=None, OuterCurve=kurva)


def _solid(f, b: Bangunan, konteks_badan):
    """Bangun IfcProductDefinitionShape berisi satu ekstrusi tapak."""
    z0 = -b.bawah_grade_m if b.bawah_grade_m else 0.0
    kedalaman = b.bawah_grade_m if b.bawah_grade_m else b.tinggi_m
    asal = f.create_entity("IfcCartesianPoint",
                           Coordinates=(0.0, 0.0, float(z0)))
    sumbu_z = f.create_entity("IfcDirection", DirectionRatios=(0.0, 0.0, 1.0))
    sumbu_x = f.create_entity("IfcDirection", DirectionRatios=(1.0, 0.0, 0.0))
    letak = f.create_entity("IfcAxis2Placement3D", Location=asal,
                            Axis=sumbu_z, RefDirection=sumbu_x)
    arah = f.create_entity("IfcDirection", DirectionRatios=(0.0, 0.0, 1.0))
    ekstrusi = f.create_entity("IfcExtrudedAreaSolid",
                               SweptArea=_profil(f, b.tapak),
                               Position=letak, ExtrudedDirection=arah,
                               Depth=float(kedalaman))
    rep = f.create_entity("IfcShapeRepresentation",
                          ContextOfItems=konteks_badan,
                          RepresentationIdentifier="Body",
                          RepresentationType="SweptSolid", Items=[ekstrusi])
    return f.create_entity("IfcProductDefinitionShape", Name=None,
                           Description=None, Representations=[rep])


def _pset(f, nama: str, props: list):
    pset = f.create_entity("IfcPropertySet", GlobalId=_guid(), OwnerHistory=None,
                           Name=nama, Description=None, HasProperties=props)
    return pset


def _rel_props(f, objek, pset):
    return f.create_entity("IfcRelDefinesByProperties", GlobalId=_guid(),
                           OwnerHistory=None, Name=None, Description=None,
                           RelatedObjects=[objek], RelatingPropertyDefinition=pset)


def tulis(tl: TataLetak, m: Masukan, tujuan: Path) -> Path:
    """Tulis model.ifc; kembalikan path berkas yang ditulis."""
    f = ifcopenshell.file(schema=m.skema_ifc)
    # satuan SI: panjang METRE (gerbang grader: skala tepat 1,0 m)
    u_panjang = f.create_entity("IfcSIUnit", UnitType="LENGTHUNIT",
                                Prefix=None, Name="METRE")
    u_luas = f.create_entity("IfcSIUnit", UnitType="AREAUNIT",
                             Prefix=None, Name="SQUARE_METRE")
    u_volume = f.create_entity("IfcSIUnit", UnitType="VOLUMEUNIT",
                               Prefix=None, Name="CUBIC_METRE")
    satuan = f.create_entity("IfcUnitAssignment",
                             Units=[u_luas, u_volume, u_panjang])
    asal = f.create_entity("IfcCartesianPoint", Coordinates=(0.0, 0.0, 0.0))
    sumbu_z = f.create_entity("IfcDirection", DirectionRatios=(0.0, 0.0, 1.0))
    sumbu_x = f.create_entity("IfcDirection", DirectionRatios=(1.0, 0.0, 0.0))
    letak = f.create_entity("IfcAxis2Placement3D", Location=asal,
                            Axis=sumbu_z, RefDirection=sumbu_x)
    konteks = f.create_entity("IfcGeometricRepresentationContext",
                              ContextIdentifier=None, ContextType="Model",
                              CoordinateSpaceDimension=3, Precision=1e-05,
                              WorldCoordinateSystem=letak, TrueNorth=None)
    konteks_badan = f.create_entity(
        "IfcGeometricRepresentationSubContext", ContextIdentifier="Body",
        ContextType="Model", CoordinateSpaceDimension=None, Precision=None,
        WorldCoordinateSystem=None, TrueNorth=None, ParentContext=konteks,
        TargetScale=None, TargetView="MODEL_VIEW", UserDefinedTargetView=None)
    proyek = f.create_entity("IfcProject", GlobalId=_guid(), OwnerHistory=None,
                             Name=f"dcbim_{m.id_tugas}", Description=None,
                             ObjectType=None, LongName=None, Phase=None,
                             RepresentationContexts=[konteks],
                             UnitsInContext=satuan)
    situs = f.create_entity("IfcSite", GlobalId=_guid(), OwnerHistory=None,
                            Name=f"SITE_{m.id_tugas}", Description=None,
                            ObjectType=None, ObjectPlacement=None,
                            Representation=None, LongName=None,
                            CompositionType="ELEMENT", RefLatitude=None,
                            RefLongitude=None, RefElevation=None,
                            LandTitleNumber=None, SiteAddress=None)
    f.create_entity("IfcRelAggregates", GlobalId=_guid(), OwnerHistory=None,
                    Name=None, Description=None, RelatingObject=proyek,
                    RelatedObjects=[situs])

    entitas_bangunan = []
    for b in tl.bangunan:
        bentuk = _solid(f, b, konteks_badan)
        ged = f.create_entity("IfcBuilding", GlobalId=_guid(),
                              OwnerHistory=None, Name=b.id, Description=None,
                              ObjectType=None, ObjectPlacement=None,
                              Representation=bentuk, LongName=None,
                              CompositionType="ELEMENT", ElevationOfRefHeight=None,
                              ElevationOfTerrain=None, BuildingAddress=None)
        entitas_bangunan.append(ged)
        # lantai nyata untuk penggunaan bertingkat (syarat GFA)
        if b.lantai > 1:
            f2f = b.tinggi_m / b.lantai
            storeys = []
            for i in range(b.lantai):
                storeys.append(f.create_entity(
                    "IfcBuildingStorey", GlobalId=_guid(), OwnerHistory=None,
                    Name=f"{b.id}_S{i + 1}", Description=None, ObjectType=None,
                    ObjectPlacement=None, Representation=None, LongName=None,
                    CompositionType="ELEMENT", Elevation=float(i * f2f)))
            f.create_entity("IfcRelAggregates", GlobalId=_guid(),
                            OwnerHistory=None, Name=None, Description=None,
                            RelatingObject=ged, RelatedObjects=storeys)
        props = [
            f.create_entity("IfcPropertySingleValue", Name="LayoutId",
                            Description=None,
                            NominalValue=f.create_entity("IfcText", wrappedValue=b.id),
                            Unit=None),
            f.create_entity("IfcPropertySingleValue", Name="LayoutType",
                            Description=None,
                            NominalValue=f.create_entity("IfcText", wrappedValue=b.type),
                            Unit=None),
            f.create_entity("IfcPropertySingleValue", Name="Phase",
                            Description=None,
                            NominalValue=f.create_entity("IfcInteger", wrappedValue=b.fase),
                            Unit=None),
        ]
        if b.lantai > 1:
            props.append(f.create_entity(
                "IfcPropertySingleValue", Name="GrossFloorAreaM2",
                Description=None,
                NominalValue=f.create_entity(
                    "IfcReal", wrappedValue=float(b.luas_m2 * b.lantai)),
                Unit=None))
        _rel_props(f, ged, _pset(f, m.pset_bangunan, props))

    f.create_entity("IfcRelAggregates", GlobalId=_guid(), OwnerHistory=None,
                    Name=None, Description=None, RelatingObject=situs,
                    RelatedObjects=entitas_bangunan)

    payload = json.dumps(tl.payload_jaringan())
    prop_json = f.create_entity(
        "IfcPropertySingleValue", Name="json", Description=None,
        NominalValue=f.create_entity("IfcText", wrappedValue=payload), Unit=None)
    _rel_props(f, situs, _pset(f, m.pset_jaringan, [prop_json]))

    tujuan.parent.mkdir(parents=True, exist_ok=True)
    f.write(str(tujuan))
    return tujuan

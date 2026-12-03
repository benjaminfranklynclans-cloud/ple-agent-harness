"""Parser masukan mentah tugas data-center-site-model.

Membaca:
- agent_view.json  : geometri situs (parcel, wetland+buffer, reseptor,
  pintu utilitas), program bangunan, bobot objektif, dan prosa
  brief_document (satu-satunya sumber angka batas yang mengikat).
- docs/ifc_contract.md : nama pset wajib (DCD_Layout / DCD_Networks),
  skema IFC4, konvensi tinggi (retensi di bawah grade).

Angka batas digali dari prosa brief dengan regex yang menunjuk klausulnya
masing-masing; bila satu angka tidak ditemukan, parser berhenti dengan
galat (tidak ada nilai bawaan karangan). Satuan: meter, m2, dB — semua
besaran disimpan sebagai float polos DALAM satuan SI itu, dinyatakan
eksplisit lewat nama kunci (mis. setback_m).
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from pathlib import Path


@dataclass
class BatasBrief:
    """Angka-angka mengikat dari brief_document (satuan SI)."""

    setback_m: float            # klausul 2.3: jarak bangunan ke garis lot
    cakupan_maks: float         # klausul 2.5: fraksi luas tapak maks (tak berdimensi)
    separasi_bahaya_m: float    # Schedule B: H-1 ke struktur berpenghuni
    retensi_kappa: float        # klausul 4.2: fraksi luas kedap untuk retensi
    bising_maks_db: float       # klausul 5.1: batas di reseptor residensial
    cap_objektif: float         # klausul 6.4: 1,0*MV + 0,3*jalan maks (m-ekuivalen)
    cap_objektif_fase1: float   # klausul 7.1: cap khusus fase 1
    tinggi_maks_m: float        # Addendum A.4: tinggi struktur maks
    f2f_min_m: float            # Addendum A.5: tinggi antar-lantai min
    f2f_max_m: float            # Addendum A.5: tinggi antar-lantai maks
    akses_m: float              # Schedule C: jarak maks struktur ke jalan akses
    tol_gabung_m: float         # klausul 8.1: segmen berjarak <= ini dianggap menyatu
    tol_lekat_m: float          # klausul 8.3: sambungan utilitas <= ini dari struktur
    tol_gerbang_m: float        # klausul 8.4: pintu masuk <= ini dari garis frontage
    buffer_wetland_m: float     # klausul 4.1/4.4: jarak struktur ke wetland


@dataclass
class Masukan:
    """Hasil cerna agent_view.json + kontrak IFC."""

    id_tugas: str
    parcel: list                # [[x, y], ...] meter
    frontage_edge: list         # indeks sisi parcel untuk gerbang
    reseptor: list              # [{id, point, kind}]
    pintu_utilitas: list        # [{kind, point}]
    eksklusi: list              # [{id, kind, buffer_m, blocks_roads, polygon}]
    program: list               # [{id, type, min_area_m2, count, phase, ...}]
    bobot: dict                 # {"mv_cable_length": 1.0, "road_length": 0.3}
    batas: BatasBrief
    pset_bangunan: str = "DCD_Layout"
    pset_jaringan: str = "DCD_Networks"
    skema_ifc: str = "IFC4"


def _cari(pola: str, teks: str, nama: str) -> float:
    """Ambil satu angka dari prosa; gagal keras bila tidak ketemu."""
    m = re.search(pola, teks, flags=re.IGNORECASE | re.DOTALL)
    if not m:
        raise ValueError(f"angka brief tidak ditemukan: {nama} (pola {pola!r})")
    return float(m.group(1))


def cerna_brief(brief: str) -> BatasBrief:
    """Gali angka mengikat dari prosa brief_document."""
    return BatasBrief(
        setback_m=_cari(r"set back not less than ([\d.]+) m", brief, "setback 2.3"),
        cakupan_maks=_cari(r"shall not exceed ([\d.]+) percent of the gross lot area",
                           brief, "cakupan 2.5") / 100.0,
        separasi_bahaya_m=_cari(r"Class H-1.*?([\d.]+) m to any occupied structure",
                                brief, "separasi Schedule B H-1"),
        retensi_kappa=_cari(r"not less than ([\d.]+) percent of the total impervious area",
                            brief, "retensi 4.2") / 100.0,
        bising_maks_db=_cari(r"shall not exceed ([\d.]+) dB\(A\)", brief, "bising 5.1"),
        cap_objektif=_cari(r"three tenths of the roadway length in metres, shall not "
                           r"exceed ([\d.]+)", brief, "cap 6.4"),
        cap_objektif_fase1=_cari(r"Phase 1 roadway length \(x0\.3\) shall not exceed "
                                 r"([\d.]+)", brief, "cap fase1 7.1"),
        tinggi_maks_m=_cari(r"No structure shall exceed ([\d.]+) m in height above grade",
                            brief, "tinggi maks A.4"),
        f2f_min_m=_cari(r"between ([\d.]+) m and [\d.]+ m", brief, "f2f min A.5"),
        f2f_max_m=_cari(r"between [\d.]+ m and ([\d.]+) m", brief, "f2f maks A.5"),
        akses_m=_cari(r"Occupied and hazardous-use structures: within ([\d.]+) m",
                      brief, "akses Schedule C"),
        tol_gabung_m=_cari(r"treated as joined where they lie within ([\d.]+) m",
                           brief, "tol gabung 8.1"),
        tol_lekat_m=_cari(r"drawn to within ([\d.]+) m of the structures they serve",
                          brief, "tol lekat 8.3"),
        tol_gerbang_m=_cari(r"drawn to within ([\d.]+) m of the designated frontage",
                            brief, "tol gerbang 8.4"),
        buffer_wetland_m=_cari(r"No structure shall be erected within ([\d.]+) m of the "
                               r"delineated wetland \(WET2\)", brief, "buffer wetland 4.1"),
    )


def cerna_kontrak(teks_kontrak: str) -> tuple[str, str, str]:
    """Ambil nama pset + skema dari docs/ifc_contract.md."""
    pset_b = re.search(r"Identity pset \(per building\): `(\w+)`", teks_kontrak)
    pset_j = re.search(r"Networks pset \(on the IfcSite\): `(\w+)`", teks_kontrak)
    skema = re.search(r"schema \*\*(IFC\d)\*\*", teks_kontrak)
    if not (pset_b and pset_j and skema):
        raise ValueError("kontrak IFC: nama pset / skema tidak ditemukan")
    return pset_b.group(1), pset_j.group(1), skema.group(1)


def baca(folder_tugas: Path) -> Masukan:
    """Baca folder tugas (agent_view.json + docs/ifc_contract.md)."""
    av = json.loads((folder_tugas / "agent_view.json").read_text(encoding="utf-8"))
    kontrak = (folder_tugas / "docs" / "ifc_contract.md").read_text(encoding="utf-8")
    pset_b, pset_j, skema = cerna_kontrak(kontrak)
    situs = av["site"]
    return Masukan(
        id_tugas=av["id"],
        parcel=[[float(x), float(y)] for x, y in situs["parcel"]],
        frontage_edge=list(situs["frontage_edge"]),
        reseptor=situs.get("receptors", []),
        pintu_utilitas=situs.get("utility_entries", []),
        eksklusi=situs.get("exclusions", []),
        program=av["program"],
        bobot=av["objective"]["weights"],
        batas=cerna_brief(av["brief_document"]),
        pset_bangunan=pset_b,
        pset_jaringan=pset_j,
        skema_ifc=skema,
    )

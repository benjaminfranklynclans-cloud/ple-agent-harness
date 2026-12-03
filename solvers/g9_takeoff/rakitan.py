"""Aturan rakitan (assembly) per pasangan (type mark, kondisi).

Sumber aturan: manual kriteria §2 + E-002 + katalog (LISTED FOR).
Rakitan yang dipilih adalah yang DIPERBOLEHKAN spek untuk kondisi itu;
di antara yang diperbolehkan, mesin memilih yang termurah pada tarif pita
berjalan (iterasi sampai titik tetap, karena tarif bergantung qty kerja).

Keputusan yang terbaca langsung dari dokumen:
- DRY-STUD: kotak 4SQ + plaster ring untuk perangkat dinding berkotak
  (26 05 33); perangkat notifikasi F1/F2 tanpa ring.
- DRY-MASONRY: kotak masonry untuk receptacle/junction (R1, R2, J1);
  appliance notifikasi tetap di kotak 4SQ (daftar rakitan yang diizinkan
  untuk F1 pada masonry memang memuat 4SQ, bukan masonry).
- RATED-2HR: rakitan DRY-STUD + 1 intumescent firestop pad per kotak (E-14).
- DAMP: receptacle GFCI weather-resistant (E-13). Hood while-in-use
  extra-duty yang disyaratkan spek TIDAK ADA di katalog — tidak dibuat
  barisnya; dinyatakan di basis.md (jebakan tugas yang disengaja).
- CEILING: detector + kotak 4SQ; D1 duct detector = install-only, tanpa kotak.
- ACCESS-FLOOR: R7 = floor box 2-gang; F5 = detector access-floor + 4SQ.
- EMERGENCY: rakitan DRY-STUD (kotak terpisah per E-17 tercermin dari
  hitungan per perangkat).
- IG: rakitan DRY-STUD + 1 konduktor IG per perangkat (E-16).
"""
from __future__ import annotations

# item perangkat per type mark (multiplicity per satu perangkat)
PERANGKAT: dict[str, dict[str, int]] = {
    "R1": {"DEV-DUP-20": 1},
    "R2": {"DEV-DUP-20": 2},   # quadraplex = dua badan duplex
    "R3": {"DEV-GFCI-20": 1},
    "R4": {"DEV-IG-20": 1},
    "R5": {"DEV-GFCI-20": 1},
    "R6": {"DEV-DUP-20": 1},
    "R7": {},                  # isinya floor box saja (lihat rakitan())
    "R8": {},                  # tidak ada item katalog 50 A; qty tugas ini 0
    "J1": {},
    "P1": {},
    "F1": {"APP-STROBE-120": 1},
    "F2": {"APP-BS-120": 1},   # audible-visible termurah yang diizinkan
    "F3": {"APP-PULL": 1},
    "F4": {"DET-PHOTO": 1},
    "F5": {"DET-PHOTO-UF": 1},
    "F6": {},                  # beam detector tidak ada di katalog; qty 0
    "D1": {"INS-DUCT-DET": 1},
}

# mark yang memakai plaster ring pada kondisi stud/rated/emergency/IG
_MARK_RING = {"R1", "R2", "R3", "R4", "R5", "R6"}
# mark yang memakai kotak masonry pada DRY-MASONRY
_MARK_MASONRY = {"R1", "R2", "R3", "R4", "R5", "R6", "J1", "F3"}


def rakitan(mark: str, kondisi: str) -> dict[str, int]:
    """Satu rakitan yang diizinkan spek untuk pasangan ini (belum dihargai)."""
    out: dict[str, int] = dict(PERANGKAT[mark])
    if kondisi == "DAMP" and mark in ("R1", "R2", "R6"):
        # E-13 / manual §2 DAMP: receptacle di lokasi damp WAJIB GFCI
        # wet-location, menggantikan device normal mark itu.
        out = {"DEV-GFCI-20": PERANGKAT[mark]["DEV-DUP-20"]}
    if mark == "D1":
        return out  # install-only, furnished by Div 23, tanpa kotak
    if mark == "R7":
        out["BOX-FLOOR-2G"] = 1
        return out
    if mark == "P1":
        out["BOX-PULL-12"] = 1
        if kondisi == "RATED-2HR":
            out["ACC-FIRESTOP-PAD"] = 1
        return out
    # kotak menurut kondisi
    if kondisi == "DRY-MASONRY" and mark in _MARK_MASONRY:
        out["BOX-MAS-4KO"] = 1
    else:
        out["BOX-4SQ-15"] = 1
    if mark == "J1":
        out["CVR-4SQ-BLANK"] = 1
    if kondisi in ("DRY-STUD", "RATED-2HR", "EMERGENCY", "IG") and mark in _MARK_RING:
        out["RING-1G-58"] = 1
    if kondisi == "RATED-2HR":
        out["ACC-FIRESTOP-PAD"] = 1
    if kondisi == "IG" or mark == "R4":
        out["ACC-IG-CONDUCTOR"] = 1
    return out

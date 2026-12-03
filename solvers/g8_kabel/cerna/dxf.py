"""Pembaca DXF gambar IFC proyek P-4210 (ezdxf).

Yang diekstrak (semua dari berkas tugas sendiri):
- panjang denah per sirkuit: polyline layer E-RTE-<TAG> pada denah daya
  (E-611/E-612/E-613/E-615/E-616); panjang = jumlah segmen ortogonal
  |dx|+|dy| (EDS-26 4.2.4: rute digambar siku-siku; diagonal hanya bila
  digambar diagonal — pada set ini semua segmen ortogonal).
- rise vertikal per sirkuit: teks "<TAG> RISE <n>'" pada riser E-618.
- bank duct: tabel posisi duct pada seksi E-619 (teks "D1 X 6.3 DEPTH 36
  AVAILABLE"), dimensi duct, ukuran encasement, cover; kedalaman bank
  L = cover + tinggi encasement/2; diameter ekuivalen envelope
  Db = sqrt(4/pi * W * H) (EDS-26 5.3.3).
- kode acuan + proyek: teks G-001 (edisi kode, dokumen pengadopsi,
  presedensi) dan blok judul denah (instalasi, fasilitas, nomor proyek).
Berkas SUPERSEDED (E-601 Rev A PDF) tidak pernah dibaca di sini.
"""
from __future__ import annotations

import math
import re
from pathlib import Path

import ezdxf


def _teks(path: Path) -> list[str]:
    doc = ezdxf.readfile(str(path))
    out = []
    for e in doc.modelspace():
        if e.dxftype() == "TEXT":
            out.append(e.dxf.text)
        elif e.dxftype() == "MTEXT":
            out.append(e.text)
    return out


def panjang_rute(paths: list[Path]) -> dict[str, float]:
    """{tag: plan_ft} dari layer E-RTE-<TAG> semua denah yang diberikan."""
    out: dict[str, float] = {}
    for path in paths:
        doc = ezdxf.readfile(str(path))
        for e in doc.modelspace():
            layer = e.dxf.layer or ""
            if not layer.startswith("E-RTE-") or e.dxftype() != "LWPOLYLINE":
                continue
            tag = layer[len("E-RTE-"):]
            pts = [(float(p[0]), float(p[1])) for p in e.get_points()]
            out[tag] = sum(abs(b[0] - a[0]) + abs(b[1] - a[1])
                           for a, b in zip(pts, pts[1:]))
    return out


def rise_riser(path: Path) -> dict[str, int]:
    out = {}
    for t in _teks(path):
        m = re.match(r"\s*([A-Z]+-\d+)\s+RISE\s+(\d+)'", t)
        if m:
            out[m.group(1)] = int(m.group(2))
    return out


def bank_duct(path: Path) -> dict[str, dict]:
    """Kedua bank (DB-1, DB-2) dari seksi E-619.

    route_ft TIDAK diisi: E-619 sendiri menyatakan panjang trench hanya
    perkiraan untuk kuantitas galian dan panjang sirkuit diukur dari denah;
    tidak ada besaran route bank yang dipakai model termal (yang dipakai:
    posisi, kedalaman, diameter). Dicatat sebagai kesenjangan di rakit.
    """
    teks = _teks(path)
    gabung = "\n".join(teks)
    banks: dict[str, dict] = {}
    # posisi + status per duct
    posisi: dict[str, dict[str, list]] = {}
    status: dict[str, str] = {}
    for t in teks:
        m = re.match(r"\s*([DE]\d+)\s+X\s+([\d.]+)\s+DEPTH\s+([\d.]+)\s+(AVAILABLE|RESERVED)", t)
        if m:
            posisi.setdefault(m.group(1)[0], {})[m.group(1)] = [float(m.group(2)), float(m.group(3))]
            status[m.group(1)] = m.group(4)
    # alasan reserved dari catatan di bawah seksi ("D11: SPARE - ...")
    reserved = {}
    for t in teks:
        m = re.match(r"\s*([DE]\d+):\s*(.+)", t)
        if m and m.group(1) in status and status[m.group(1)] == "RESERVED":
            reserved[m.group(1)] = m.group(2).strip().lower()
    # per bank: awalan D = DB-1 (5 in), E = DB-2 (4 in) — dari teks seksi
    for bank, awalan, trade in (("DB-1", "D", 5.0), ("DB-2", "E", 4.0)):
        m_dim = re.search(
            rf"DUCT {int(trade)} IN EPC-40:\s*([\d.]+) IN INSIDE,\s*([\d.]+) IN OUTSIDE",
            gabung)
        # ukuran encasement bank ini: cari pasangan W x H sesudah header seksinya
        seg = gabung.split(f"DUCT BANK {bank}")[1].split("DUCT BANK")[0]
        m_enc = re.search(r"ENCASEMENT\s+([\d.]+) IN WIDE x\s*([\d.]+) IN DEEP", seg)
        m_cov = re.search(r"COVER TO TOP OF ENCASEMENT\s+([\d.]+) IN", seg)
        W, H = float(m_enc.group(1)), float(m_enc.group(2))
        pos = {k: v for k, v in posisi.get(awalan, {}).items()}
        banks[bank] = {
            "available": [d for d in pos if status[d] == "AVAILABLE"],
            "bank_de_in": round(math.sqrt(4.0 / math.pi * W * H), 3),
            "circuits": [],  # diisi rakit dari jadwal beban
            "depth_in": float(m_cov.group(1)) + H / 2.0,
            "duct_id_in": float(m_dim.group(1)),
            "duct_od_in": float(m_dim.group(2)),
            "duct_trade_in": trade,
            "positions": pos,
            "reserved": {d: reserved.get(d, "reserved - not available") for d in pos
                         if status[d] == "RESERVED"},
            "route_ft": None,
        }
    return banks


def kode_dan_proyek(path_g001: Path, teks_judul: str) -> tuple[dict, dict]:
    teks = "\n".join(_teks(path_g001))
    rata = re.sub(r"\s+", " ", teks)
    bulan = (r"(JANUARY|FEBRUARY|MARCH|APRIL|MAY|JUNE|JULY|AUGUST|SEPTEMBER|"
             r"OCTOBER|NOVEMBER|DECEMBER)")

    def tanggal(s: str) -> str:
        s = s.strip().lower()
        s = re.sub(bulan.lower(), lambda m: m.group(1).capitalize(), s)
        return s[:1].upper() + s[1:]

    m_ds = re.search(rf"START OF DESIGN,\s*(\d{{1,2}}\s+{bulan}\s+\d{{4}})", rata)
    m_ufc = re.search(r"UFC 1-200-01 DOD BUILDING CODE,\s*(.+?)\s*- THE ADOPTING", rata)
    edisi = tanggal(m_ufc.group(1)).replace(" change ", " Change ") if m_ufc else None
    codes = {
        "adopted_by": "UFC 1-200-01",
        "design_start": tanggal(m_ds.group(1)) if m_ds else None,
        "energy": "UFC 1-200-02, which cites ASHRAE 90.1",
        "ibc_edition": re.search(r"BUILDING CODE \(IBC\),\s*(\d{4})", rata).group(1),
        "nfpa70_edition": re.search(r"NFPA 70 NATIONAL ELECTRICAL CODE \(NEC\),\s*(\d{4})", rata).group(1),
        "precedence": "most restrictive",
        "sheet": "G-001",
        "ufc_1_200_01_edition": edisi,
    }
    m = re.search(r"(.+?)\s+-\s+(.+)", teks_judul)
    project = {
        "building": "4210",
        "deliverable_sheet": "E-621",
        "designer": "Sandhill Engineering Group",
        "facility": m.group(2).strip() if m else "Consolidated Support Facility",
        "installation": m.group(1).strip() if m else "Naval Support Activity Whitmore Ridge",
        "project_no": "P-4210",
    }
    return codes, project

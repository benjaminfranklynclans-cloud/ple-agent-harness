"""Ekstraksi deterministik lembar gambar EOR dari PDF semasa.

Sumber data: berkas PDF lembar di drawings/bp2_current dan bp3_current.
Yang diekstrak per lembar:
  - entri blok revisi (MARK, DESCRIPTION, DATE) -> n_hist, full (n>=8)
  - title block DESIGNED/DRAWN/CHECKED + seal -> cacat title block
    (CHK_EQUALS_DES / CHK_EQUALS_DRW / SEAL_DISCIPLINE_MISMATCH,
     kosakata persis instruction.md)
  - ISSUE DATE
Tidak ada tebakan: semua nilai berasal dari teks PDF.
"""
from __future__ import annotations

import json
import re
from pathlib import Path

import pdfplumber

_BULAN = r"(JAN|FEB|MAR|APR|MAY|JUN|JUL|AUG|SEP|OCT|NOV|DEC)"
_ENTRI = re.compile(r"^([0-9A-Z])\s+(.+?)\s+" + _BULAN + r"\s+(\d{4})\s*$")
_NAMA = re.compile(r"74213_BP-[23]_([A-Z]{1,2}-\d{3}[A-Z]?)(?:_|\.)")

# disiplin lembar -> kata seal yang diharapkan pada title block
SEAL_DHARAP = {
    "C": "CIVIL", "E": "ELECTRICAL", "G": "ARCHITECTURAL", "GI": "ARCHITECTURAL",
    "M": "MECHANICAL", "S": "STRUCTURAL", "A": "ARCHITECTURAL", "T": "TELECOMMUNICATIONS",
}


def _disiplin(sheet: str) -> str:
    return sheet.split("-")[0].upper()


def ekstrak_lembar(pdf: str | Path) -> dict:
    p = Path(pdf)
    m = _NAMA.search(p.name)
    sheet = m.group(1).upper() if m else p.stem
    out = {"sheet": sheet, "entries": [], "des": "", "drw": "", "chk": "",
           "seal": "", "issue_date": "", "defects": []}
    with pdfplumber.open(p) as doc:
        txt = (doc.pages[0].extract_text() or "") if doc.pages else ""
    di_blok = False
    for raw in txt.split("\n"):
        line = raw.strip()
        if line.startswith("REVISION (ISSUE) BLOCK"):
            di_blok = True
            continue
        if di_blok:
            em = _ENTRI.match(line)
            if em:
                out["entries"].append({"mark": em.group(1),
                                       "description": em.group(2).strip(),
                                       "date": f"{em.group(3)} {em.group(4)}"})
                continue
            if line and not line.startswith(("OWNER", "DESIGN FIRM")) and \
                    not re.match(r"^[0-9A-Z]\s", line):
                # baris non-entri sesudah blok -> blok selesai bila bukan entri
                if out["entries"]:
                    di_blok = False
        dm = re.match(r"DESIGNED BY:\s*(\S+)", line)
        if dm:
            out["des"] = dm.group(1)
        dm = re.match(r"DRAWN BY:\s*(\S+)", line)
        if dm:
            out["drw"] = dm.group(1)
        dm = re.match(r"CHECKED BY:\s*(\S+)", line)
        if dm:
            out["chk"] = dm.group(1)
        dm = re.match(r"REGISTERED PROFESSIONAL\s*-\s*(.+)", line)
        if dm:
            out["seal"] = dm.group(1).strip().upper()
        dm = re.match(r"ISSUE DATE:\s*(.+)", line)
        if dm:
            out["issue_date"] = dm.group(1).strip().upper()
    out["n_hist"] = len(out["entries"])
    out["full"] = out["n_hist"] >= 8
    if out["chk"] and out["des"] and out["chk"] == out["des"]:
        out["defects"].append("CHK_EQUALS_DES")
    if out["chk"] and out["drw"] and out["chk"] == out["drw"]:
        out["defects"].append("CHK_EQUALS_DRW")
    harap = SEAL_DHARAP.get(_disiplin(sheet), "")
    if out["seal"] and harap and out["seal"] != harap:
        out["defects"].append("SEAL_DISCIPLINE_MISMATCH")
    return out


def ekstrak_paket(folder_gambar: str | Path) -> list[dict]:
    out = []
    for pdf in sorted(Path(folder_gambar).glob("*.pdf")):
        out.append(ekstrak_lembar(pdf))
    return out


if __name__ == "__main__":
    import sys
    base = Path(sys.argv[1])
    hasil = {}
    for paket, sub in (("BP-2", "bp2_current"), ("BP-3", "bp3_current")):
        hasil[paket] = ekstrak_paket(base / sub)
    print(json.dumps(hasil, indent=1))

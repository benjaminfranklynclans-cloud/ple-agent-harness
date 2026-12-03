"""Register komentar: log markup XML + anotasi nyata pada PDF gambar.

Log XML (review/eor_markup_log_BP-2.xml, eor_markup_log_BP-3.xml) hanya
membawa bagian komentar yang diserahkan (penulis, tanggal, signifikansi,
markup_ref). Luas tinta, lembar asal, warna, dan cap waktu markup TIDAK ada
di XML — semuanya hidup sebagai objek anotasi pada PDF lembar, terhubung
lewat nama anotasi (NM) yang sama dengan markup_ref.

Luas tinta (in2) = luas rect anotasi dalam titik^2 / 72^2, dihitung Decimal
dari bilangan bulat/setengah titik pada rect, jadi perkalian tarif tinta
di ledger eksak sampai sen.
"""
from __future__ import annotations

import re
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field
from decimal import Decimal
from pathlib import Path

import pdfplumber

from .uang import D


@dataclass
class Komentar:
    """Satu komentar review EOR sebagaimana tercatat di masukan."""

    comment_id: str
    package: str
    markup_ref: str
    author: str
    submitted: str
    significance: str
    concern: str
    # Diisi dari anotasi PDF (None bila markup tidak ketemu di lembar semasa):
    sheet: str = ""                    # id lembar asal, mis. "S-101"
    ditemukan: bool = False            # anotasi ketemu di lembar semasa
    area_in2: Decimal = Decimal("0")   # luas rect anotasi (in2)
    colour: str = ""                   # nama warna dari vektor C anotasi
    timestamp: str = ""                # CreationDate anotasi (mentah)
    subject: str = ""                  # Subj anotasi (jenis perubahan ala markup)


@dataclass
class Register:
    komentar: list[Komentar] = field(default_factory=list)

    def by_id(self) -> dict[str, Komentar]:
        return {k.comment_id: k for k in self.komentar}


def baca_log_xml(path: str | Path) -> list[Komentar]:
    """Baca satu log markup XML menjadi daftar Komentar (tanpa data PDF)."""
    root = ET.parse(path).getroot()
    hasil = []
    for el in root.iter("comment"):
        def teks(tag: str) -> str:
            anak = el.find(tag)
            return (anak.text or "").strip() if anak is not None and anak.text else ""
        hasil.append(Komentar(
            comment_id=el.get("id", ""), package=el.get("package", ""),
            markup_ref=el.get("markup_ref", ""), author=teks("author"),
            submitted=teks("submitted"), significance=teks("significance"),
            concern=teks("review_concern"),
        ))
    return hasil


_NAMA_LEMBAR = re.compile(r"_BP-\d_(.+)\.pdf$", re.IGNORECASE)


def _nama_warna(c) -> str:
    """Petakan vektor warna RGB anotasi (0..1) ke nama warna markup.

    Konvensi korpus: hijau ~(0.05,0.55,0.15), biru ~(0.1,0.25,0.8),
    merah dominan R. Pemetaan mekanis dari kanal dominan + hijau.
    """
    if not c:
        return ""
    r, g, b = (float(x) for x in list(c)[:3])
    if g > r and g > b:
        return "green"
    if b > r and b > g:
        return "blue"
    if r > g and r > b:
        return "red"
    return ""


def pasang_anotasi_pdf(komentar: list[Komentar], folder_gambar: str | Path) -> None:
    """Isi sheet/area/warna/timestamp tiap komentar dari anotasi PDF semasa.

    Hanya folder lembar semasa yang dipindai oleh pemanggil (bukan
    superseded/record — keputusan folder mana yang semasa adalah konteks
    pemanggil). Anotasi dicocokkan lewat NM == markup_ref.
    """
    target = {k.markup_ref: k for k in komentar if k.markup_ref}
    folder = Path(folder_gambar)
    for pdf in sorted(folder.glob("*.pdf")):
        m = _NAMA_LEMBAR.search(pdf.name)
        sheet = m.group(1).upper() if m else pdf.stem
        with pdfplumber.open(pdf) as doc:
            for page in doc.pages:
                for a in page.annots or []:
                    data = a.get("data") or {}
                    nm = data.get("NM")
                    if isinstance(nm, bytes):
                        nm = nm.decode("utf-8", "replace")
                    if nm not in target:
                        continue
                    k = target[nm]
                    k.ditemukan = True
                    rect = data.get("Rect")
                    if rect and len(rect) == 4:
                        lebar = abs(D(rect[2]) - D(rect[0]))
                        tinggi = abs(D(rect[3]) - D(rect[1]))
                        k.area_in2 = (lebar * tinggi) / Decimal(72 * 72)
                    k.sheet = sheet
                    k.colour = _nama_warna(data.get("C"))
                    cd = data.get("CreationDate")
                    k.timestamp = cd.decode("utf-8", "replace") if isinstance(cd, bytes) else str(cd or "")
                    subj = data.get("Subj")
                    k.subject = subj.decode("utf-8", "replace") if isinstance(subj, bytes) else str(subj or "")


def baca_register(folder_proyek: str | Path) -> Register:
    """Register penuh 34 komentar: XML BP-2 + BP-3, anotasi dari PDF semasa."""
    proyek = Path(folder_proyek)
    reg = Register()
    for paket, sub in (("BP-2", "bp2_current"), ("BP-3", "bp3_current")):
        ks = baca_log_xml(proyek / "review" / f"eor_markup_log_{paket}.xml")
        pasang_anotasi_pdf(ks, proyek / "drawings" / sub)
        reg.komentar.extend(ks)
    return reg

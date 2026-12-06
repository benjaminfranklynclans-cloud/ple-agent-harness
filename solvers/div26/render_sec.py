"""Renderer .SEC (UFGS SpecsIntact) -> paragraf bernomor, TAI-aware.

Porting dari renderer gelombang 18 (`hitung/g18/harness_naif.py`), dengan dua
perbaikan produksi:

1. Bracket ditangani parser REKURSIF (:mod:`bracket`) — bukan regex maks
   400 karakter. Perilaku pada bracket biasa identik dengan pilot; pada
   bracket bersarang/panjang, tanda dihapus secara benar (mode "keep")
   sehingga keputusan section tidak perlu lagi membuka bracket panjang
   secara manual (E6a pilot).
2. Semua jalur masukan diparameterisasi (lihat :mod:`paths`) — tidak ada lagi
   jalur ``/tmp/g18`` yang dikode-keras.

Aturan render (tetap, dari gelombang 18 §1–2):

- NOTE editor (``NTE``) selalu dibuang; header/metadata (``MTA``/``HDR``)
  dibuang.
- TAI-aware: elemen ``TAI`` dengan ``OPT`` non-Army (``NOT-ARMY``, ``NAVY``,
  ``AIR FORCE``, ...) dibuang beserta isinya; ``OPT="ARMY"`` dipertahankan.
  Elemen ``MET`` (satuan metrik) dibuang, ``ENG`` dipertahankan.
- Kalimat yang menyitasi UFC dibuang (``ufc="drop"``); kalimat tailoring
  non-Army dari ``master_index.json`` dibuang (``tailoring="drop"``).
- Penomoran: ``SPT`` tingkat atas = artikel baru (``PART.ART``); ``SPT``
  bersarang dan ``SUB`` = sub-paragraf (``PART.ART.SUB``) — BUKAN artikel
  baru (perangkap gelombang 18: penomoran bersarang sebagai artikel baru
  membuat FMT_STRUCTURE gagal).
- ``PART`` dirender ``PART n NAMA``; akhir section ``-- End of Section --``.

Keluaran: list ``(kind, text)`` dengan kind salah satu dari
``scn | stl | dte | part | art | sub | txt | li | ref | end`` — persis
bentuk yang dimakan :func:`bangun_docx.build_docx` dan grader in-memory.
"""
from __future__ import annotations

import json
import re
import xml.etree.ElementTree as ET
from pathlib import Path

from . import bracket as _bracket
from .paths import default_grading_root, default_sec_dir

SECTIONS = ["26 05 73", "26 20 00", "26 24 13", "26 32 15", "26 36 23", "26 51 00"]
PART_NAMES = ["", "GENERAL", "PRODUCTS", "EXECUTION"]
DROP_TAI = {"NOT-ARMY", "NAVY", "AIR FORCE", "AIR FORCE,NAVY", "NAVY,AIR FORCE"}
UFC_RE = re.compile(r"\bUFC\s*\d-\d{3}-\d{2}[A-Z]?\b", re.I)


def text_of(el) -> str:
    """Teks elemen dengan tailoring: buang sub-pohon TAI non-Army dan MET."""
    parts: list[str] = []

    def rec(e):
        if e.tag == "TAI" and (e.get("OPT") or "") in DROP_TAI:
            return
        if e.tag == "MET":
            return
        if e.text:
            parts.append(e.text)
        for c in e:
            rec(c)
            if c.tail:
                parts.append(c.tail)

    rec(el)
    return re.sub(r"\s+", " ", "".join(parts)).strip()


def split_sentences(text: str) -> list[str]:
    """Pecah paragraf jadi kalimat (kasar, cukup untuk filter UFC/tailoring)."""
    parts = re.split(r"(?<=[.;:])\s+", text)
    return [p.strip() for p in parts if p.strip()]


def load_master_index(grading_root: str | Path | None = None) -> dict:
    path = Path(grading_root) / "grading/data/master_index.json" if grading_root else (
        default_grading_root() / "grading/data/master_index.json"
    )
    return json.loads(Path(path).read_text())


def _ensure_grading_on_path(grading_root: str | Path | None) -> Path:
    """Pastikan paket ``grading`` (kode grader asli) bisa diimpor."""
    import sys

    gr = Path(grading_root) if grading_root else default_grading_root()
    if str(gr) not in sys.path:
        sys.path.insert(0, str(gr))
    return gr


def render(
    sec_no: str,
    bracket: str = "keep",
    ufc: str = "drop",
    tailoring: str = "drop",
    sec_dir: str | Path | None = None,
    master_index: dict | None = None,
    grading_root: str | Path | None = None,
) -> list[tuple[str, str]]:
    """Render satu section .SEC menjadi list paragraf ``(kind, text)``."""
    sec_path = (Path(sec_dir) if sec_dir else default_sec_dir()) / f"{sec_no}.SEC"
    if master_index is None:
        master_index = load_master_index(grading_root)
    _ensure_grading_on_path(grading_root)
    from grading.spec_text import norm  # noqa: E402 — butuh grading di sys.path

    master = master_index[sec_no]
    nonarmy = [norm(s) for s in master.get("non_army_tailoring", [])]
    tree = ET.parse(sec_path)
    root = tree.getroot()
    paras: list[tuple[str, str]] = []
    part = 0
    art_no = 0
    sub_no = 0

    def fix(t: str) -> str:
        t = _bracket.strip_brackets(t, bracket)
        return re.sub(r"\s+", " ", t).strip()

    def emit(t: str, kind: str = "txt", sentence_filter: bool = True):
        if not t:
            return
        t = fix(t)
        if not t:
            return
        if sentence_filter:
            kept = []
            for s in split_sentences(t):
                ns = norm(s)
                if ufc == "drop" and UFC_RE.search(s):
                    continue
                if tailoring == "drop" and any(na and na in ns for na in nonarmy):
                    continue
                kept.append(s)
            t = " ".join(kept)
        if t:
            paras.append((kind, t))

    def walk(el, nested: int = 0):
        nonlocal part, art_no, sub_no
        tag = el.tag
        if tag in ("MTA", "HDR"):
            return
        if tag == "NTE":
            return  # NOTE editor: selalu dibuang
        if tag == "SCN":
            paras.append(("scn", text_of(el)))
            return
        if tag == "STL":
            paras.append(("stl", text_of(el)))
            return
        if tag == "DTE":
            paras.append(("dte", text_of(el)))
            return
        if tag == "PRT":
            ttl = el.find("TTL")
            t = text_of(ttl) if ttl is not None else text_of(el)
            m = re.search(r"PART\s*([123])", t, re.I)
            part = int(m.group(1)) if m else part
            art_no = 0
            paras.append(("part", f"PART {part} {PART_NAMES[part]}"))
            for c in el:
                if c.tag != "TTL":
                    walk(c)
            return
        if tag == "SPT":
            ttl = el.find("TTL")
            title = text_of(ttl) if ttl is not None else ""
            if nested == 0:
                art_no += 1
                sub_no = 0
                paras.append(("art", f"{part}.{art_no} {title}"))
            else:
                sub_no += 1
                emit(f"{part}.{art_no}.{sub_no} {title}", kind="sub", sentence_filter=False)
            for c in el:
                if c.tag != "TTL":
                    walk(c, nested + 1)
            return
        if tag == "TXT":
            emit(text_of(el))
            return
        if tag == "SUB":
            sub_no += 1
            emit(f"{part}.{art_no}.{sub_no} {text_of(el)}", kind="sub")
            return
        if tag in ("ITM", "OLI", "LST"):
            emit(text_of(el), kind="li")
            return
        if tag == "REF":
            for c in el:
                if c.tag == "ORG":
                    emit(text_of(c), kind="ref", sentence_filter=False)
            kids = list(el)
            i = 0
            while i < len(kids):
                if kids[i].tag == "RID":
                    rid = text_of(kids[i])
                    rtl = ""
                    if i + 1 < len(kids) and kids[i + 1].tag == "RTL":
                        rtl = text_of(kids[i + 1])
                        i += 1
                    line = f"{rid} {rtl}"
                    if ufc == "drop" and UFC_RE.search(line):
                        i += 1
                        continue
                    emit(line, kind="ref", sentence_filter=False)
                i += 1
            return
        if tag == "END":
            paras.append(("end", "-- End of Section --"))
            return
        for c in el:
            walk(c, nested)

    for el in root:
        walk(el)
    return paras

"""Mesin keputusan per section — DATA, bukan kode keras di renderer.

Satu section = satu tabel keputusan (``keputusan/<section>.py`` atau JSON
dengan bentuk yang sama)::

    {"section": "26 05 73",
     "render": {"bracket": "keep", "ufc": "drop", "tailoring": "drop"},
     "operations": [
       {"op": "replace", "old": "...", "new": "...", "expect": 1,
        "tag": "E1-system-description", "source": "SOW 3.5; E-601"},
       {"op": "set_para",
        "match": {"kind": "exact", "text": "____"},
        "new": "Kalimat baru dari dokumen sumber.", "tag": "E7-scope-sentence"},
       {"op": "del_para",
        "match": {"kind": "startswith", "text": "UFM 3-560-01"},
        "tag": "E15-drop-ufm-ref"},
       {"op": "assert_clean", "tag": "E16-no-bracket-or-blank"},
     ]}

Jenis operasi:

- ``replace`` — ganti semua kemunculan ``old`` dengan ``new`` di seluruh
  paragraf; jumlah kemunculan HARUS sama dengan ``expect`` (bawaan 1),
  kalau tidak :class:`KeputusanError`. Ini yang membuat kesalahan ketik
  atau perubahan master langsung ketahuan, bukan lolos diam-diam.
- ``set_para`` — tulis ulang SATU paragraf yang cocok dengan ``match``
  (tepat satu yang cocok, kalau tidak gagal). ``match.kind``: ``exact`` |
  ``startswith`` | ``contains``. Dipakai untuk kalimat sisip (``require``)
  dan blanko yang berdiri sendiri sebagai satu paragraf.
- ``del_para`` — hapus SATU paragraf yang cocok dengan ``match``.
- ``occurrence`` (opsional, di ``match`` ``set_para``/``del_para``) —
  bila teksnya identik di beberapa paragraf dan hanya satu salinan yang
  dituju, pilih salinan ke-``occurrence`` (0-based, urutan paragraf saat
  ini). Tanpa ini, ``match`` yang cocok >1 selalu gagal.
- ``del_empty`` — hapus SEMUA paragraf yang teksnya kosong (dipakai
  sesudah ``replace`` dengan ``new`` kosong yang mengosongkan paragraf
  duplikat identik — mesin tidak bisa membedakan salinan identik, jadi
  salinan yang dikosongkan dibersihkan di akhir, bukan dibiarkan jadi
  baris kosong di docx).
- ``assert_clean`` — gagal bila masih ada bracket (rekursif, lihat
  :mod:`bracket`) atau blanko ``_____`` di paragraf mana pun. Sapuan akhir
  sebelum docx dibangun.

Menambah section baru = menambah satu berkas tabel keputusan + kalimat
sisip; renderer, builder docx, dan loop grade tidak berubah.
"""
from __future__ import annotations

import importlib.util
import json
from pathlib import Path

from . import bracket as _bracket

MATCH_KINDS = ("exact", "startswith", "contains")


class KeputusanError(Exception):
    """Operasi keputusan meleset (jumlah cocok != harap) — gagal keras."""


def _match(text: str, spec: dict) -> bool:
    kind = spec.get("kind")
    needle = spec.get("text", "")
    if kind == "exact":
        return text == needle
    if kind == "startswith":
        return text.startswith(needle)
    if kind == "contains":
        return needle in text
    raise KeputusanError(f"match.kind tak dikenal: {kind!r} (pakai {MATCH_KINDS})")


def _find_one(paras: list, spec: dict, tag: str) -> int:
    hits = [i for i, (_, t) in enumerate(paras) if _match(t, spec)]
    occ = spec.get("occurrence")
    if occ is not None:
        # Hapus/ubah salinan ke-occ dari paragraf yang teksnya identik
        # (mis. butir uji yang sama di uji pabrik dan uji lapangan):
        # urutan salinan mengikuti urutan paragraf saat ini.
        if not isinstance(occ, int) or not 0 <= occ < len(hits):
            raise KeputusanError(
                f"EDIT GAGAL [{tag}]: salinan ke-{occ} tidak ada "
                f"({len(hits)} paragraf cocok, match={spec!r})"
            )
        return hits[occ]
    if len(hits) != 1:
        raise KeputusanError(
            f"EDIT GAGAL [{tag}]: paragraf cocok {len(hits)}, harap 1 (match={spec!r})"
        )
    return hits[0]


def apply_keputusan(
    paras: list[tuple[str, str]], keputusan: dict
) -> tuple[list[tuple[str, str]], list[str]]:
    """Terapkan tabel keputusan pada paragraf render. Kembalikan (paras, log).

    ``paras`` tidak diubah di tempat; hasil adalah list baru.
    """
    paras = list(paras)
    log: list[str] = []
    for op in keputusan.get("operations", []):
        kind = op.get("op")
        tag = op.get("tag", "?")
        if kind == "replace":
            old, new = op["old"], op["new"]
            expect = op.get("expect", 1)
            n = 0
            out = []
            for k, t in paras:
                if old in t:
                    n += t.count(old)
                    t = t.replace(old, new)
                out.append((k, t))
            if n != expect:
                raise KeputusanError(
                    f"EDIT GAGAL [{tag}]: {old[:60]!r} cocok {n}x, harap {expect}x"
                )
            paras = out
            log.append(f"{tag}: ganti {old[:60]!r} ({n}x)")
        elif kind == "set_para":
            i = _find_one(paras, op["match"], tag)
            paras[i] = (paras[i][0], op["new"])
            log.append(f"{tag}: tulis ulang paragraf {i}")
        elif kind == "del_para":
            i = _find_one(paras, op["match"], tag)
            del paras[i]
            log.append(f"{tag}: hapus paragraf {i}")
        elif kind == "del_empty":
            n = len(paras)
            paras = [(k, t) for k, t in paras if t.strip() != ""]
            log.append(f"{tag}: hapus {n - len(paras)} paragraf kosong")
        elif kind == "assert_clean":
            left: list[str] = []
            for _, t in paras:
                left += _bracket.has_bracket_or_blank(t)
            if left:
                raise KeputusanError(
                    f"EDIT GAGAL [{tag}]: masih ada bracket/blank tersisa: {left[:5]!r}"
                )
            log.append(f"{tag}: bersih (tanpa bracket/blank)")
        else:
            raise KeputusanError(f"operasi tak dikenal: {kind!r} [{tag}]")
    return paras, log


def load_keputusan(
    section_id: str, keputusan_dir: str | Path | None = None
) -> dict:
    """Muat tabel keputusan section dari ``keputusan/<section>.py`` atau ``.json``.

    Nama berkas memakai garis bawah, mis. section ``"26 05 73"`` ->
    ``26_05_73.py``. Modul Python dimuat lewat jalur berkas (bukan impor
    nama paket) supaya nama berawalan angka tetap bisa dipakai.
    """
    base = Path(keputusan_dir) if keputusan_dir else Path(__file__).parent / "keputusan"
    stem = section_id.replace(" ", "_")
    py_path = base / f"{stem}.py"
    if py_path.exists():
        spec = importlib.util.spec_from_file_location(f"div26_keputusan_{stem}", py_path)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        data = dict(mod.KEPUTUSAN)
    elif (base / f"{stem}.json").exists():
        data = json.loads((base / f"{stem}.json").read_text())
    else:
        raise FileNotFoundError(
            f"tabel keputusan {section_id!r} tidak ada di {base} "
            f"(harapkan {stem}.py atau {stem}.json)"
        )
    if data.get("section") != section_id:
        raise KeputusanError(
            f"tabel keputusan di {py_path} untuk section {data.get('section')!r}, "
            f"bukan {section_id!r}"
        )
    return data

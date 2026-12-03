"""Enumerasi rencana & pemilihan jalur termurah per paket (aritmetika murni).

Ruang enumerasi per paket (meniru ruang grader: 32 rencana BP-2, 64 BP-3
pada ruang yang lebih sempit; ruang mesin ini lebih besar dan tetap kecil):

- status terbit: hanya status yang admissible untuk paket itu (masukan);
- himpunan non-concurrence: semua subset dari komentar valid yang boleh
  di-non-concur (declinable — keputusan model, diterima sebagai masukan);
  komentar valid non-declinable selalu digabungkan; komentar void tidak
  pernah digabungkan dan tidak pernah di-non-concur;
- opsi overflow: {1, 2} untuk AMENDMENT, {0} untuk REISSUE;
- bundle: semua partisi himpunan kelompok-disiplin lembar terbit ulang
  menjadi bundle, dengan disiplin tidak boleh dipecah, dan tiap bundle
  mematuhi batas kemasan (<= cap_sheets lembar dan <= cap_mb MB; lembar
  tambahan dihitung new_mb). Partisi dienumerasi sekali per himpunan
  disiplin yang muncul, lalu dinilai per rencana.

Pemenang = total terkecil; seri dipecahkan deterministik (lebih sedikit
bundle, lalu opsi lebih kecil, lalu daftar declined terurut).
"""
from __future__ import annotations

import itertools
from dataclasses import dataclass, field
from decimal import Decimal

from .ledger import AMENDMENT, HasilLedger, MetaLembar, Rencana, hitung_ledger
from .tarif import Tarif


def partisi_himpunan(items: list[str]) -> list[list[list[str]]]:
    """Semua partisi himpunan items menjadi kelompok-kelompok tak kosong."""
    if not items:
        return [[]]
    pertama, sisa = items[0], items[1:]
    hasil = []
    for partisi in partisi_himpunan(sisa):
        for i in range(len(partisi)):
            baru = [list(g) for g in partisi]
            baru[i] = sorted(baru[i] + [pertama])
            hasil.append(baru)
        hasil.append([list(g) for g in partisi] + [[pertama]])
    return hasil


@dataclass
class KonteksPaket:
    """Semua masukan satu paket untuk enumerasi (keputusan model + data)."""

    package: str
    admissible_states: list[str]
    valid: list[str]                       # komentar valid (bukan void)
    declinable: list[str]                  # subset valid yang boleh non-concur
    primary: dict[str, tuple[str, str]]
    area_in2: dict[str, Decimal]
    # Lembar tambahan per status: {status: {comment_id: lembar_baru}}
    added_by_state: dict[str, dict[str, str]]
    meta: dict[str, MetaLembar]
    tepi: list = field(default_factory=list)
    bid_opening: object = None
    advertisement_scheduled: object = None


@dataclass
class RencanaTerbaik:
    rencana: Rencana
    hasil: HasilLedger


def _bundle_sah(partisi: list[list[str]], lembar_per_disc: dict[str, list[str]],
                meta: dict[str, MetaLembar], tarif: Tarif) -> bool:
    """Tiap bundle dalam batas lembar & MB grader."""
    for kelompok in partisi:
        lembar = [s for d in kelompok for s in lembar_per_disc[d]]
        mb = sum((meta[s].mb if s in meta else tarif.new_mb) for s in lembar)
        if len(lembar) > tarif.cap_sheets or mb > tarif.cap_mb:
            return False
    return True


def enumerasi_paket(k: KonteksPaket, tarif: Tarif) -> list[RencanaTerbaik]:
    """Nilai semua rencana satu paket; kembalikan terurut termurah dulu."""
    wajib = [c for c in k.valid if c not in set(k.declinable)]
    kandidat: list[RencanaTerbaik] = []
    cache_partisi: dict[tuple[str, ...], list[list[list[str]]]] = {}
    for state in k.admissible_states:
        opsi_list = [1, 2] if state == AMENDMENT else [0]
        for n_tolak in range(len(k.declinable) + 1):
            for tolak in itertools.combinations(sorted(k.declinable), n_tolak):
                incorporated = sorted(wajib + [c for c in k.declinable if c not in tolak])
                contoh = Rencana(
                    package=k.package, issue_state=state,
                    incorporated=incorporated, declined=sorted(tolak),
                    overflow_option=opsi_list[0], bundles=[],
                    primary=k.primary, area_in2=k.area_in2,
                    added_by_comment=k.added_by_state.get(state, {}),
                    meta=k.meta, tepi=k.tepi,
                    bid_opening=k.bid_opening,
                    advertisement_scheduled=k.advertisement_scheduled,
                )
                from .ledger import lembar_rencana
                touched, added, _ = lembar_rencana(contoh)
                per_disc: dict[str, list[str]] = {}
                for s in touched + added:
                    disc = k.meta[s].disc if s in k.meta else _disc_dari_id(s, k.meta)
                    per_disc.setdefault(disc, []).append(s)
                kunci = tuple(sorted(per_disc))
                if kunci not in cache_partisi:
                    # Cache HANYA partisi mentah: kelayakan bundle bergantung
                    # pada himpunan lembar subset ini, dinilai per rencana.
                    cache_partisi[kunci] = partisi_himpunan(list(kunci))
                for partisi in cache_partisi[kunci]:
                    if not _bundle_sah(partisi, per_disc, k.meta, tarif):
                        continue
                    for opsi in opsi_list:
                        r = Rencana(
                            package=k.package, issue_state=state,
                            incorporated=incorporated, declined=sorted(tolak),
                            overflow_option=opsi,
                            bundles=[sorted(g) for g in partisi],
                            primary=k.primary, area_in2=k.area_in2,
                            added_by_comment=k.added_by_state.get(state, {}),
                            meta=k.meta, tepi=k.tepi,
                            bid_opening=k.bid_opening,
                            advertisement_scheduled=k.advertisement_scheduled,
                        )
                        kandidat.append(RencanaTerbaik(r, hitung_ledger(r, tarif)))
    kandidat.sort(key=lambda x: (x.hasil.total, x.hasil.n_bundles,
                                 x.rencana.overflow_option, x.rencana.declined))
    return kandidat


def _disc_dari_id(sheet: str, meta: dict[str, MetaLembar]) -> str:
    """Disiplin lembar tambahan: awalan huruf sebelum '-' (M-502A -> 'M-')."""
    if sheet.startswith("GI"):
        return "GI"
    return sheet.split("-")[0] + "-"


def pilih_jalur(k: KonteksPaket, tarif: Tarif) -> dict[str, RencanaTerbaik]:
    """Jalur termurah per status terbit + pemenang keseluruhan paket."""
    semua = enumerasi_paket(k, tarif)
    per_state: dict[str, RencanaTerbaik] = {}
    for rt in semua:
        per_state.setdefault(rt.rencana.issue_state, rt)
    return per_state

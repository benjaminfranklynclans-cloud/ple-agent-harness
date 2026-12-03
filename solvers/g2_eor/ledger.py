"""Ledger biaya satu rencana penerbitan, dihitung persis rumus grader.

Satu rencana = (status terbit, himpunan komentar digabungkan, himpunan
komentar di-non-concur, opsi overflow, partisi bundle). Dari himpunan
komentar digabungkan, mesin menurunkan sendiri:

- lembar berubah  = lembar asal tiap komentar + lembar tambahan barunya
                    + lembar indeks GI-001 (indeks selalu digenerasi ulang);
- lembar terdampak = closure transitif graf callout dari view yang berubah;
- tinta (in2)      = jumlah luas markup komentar yang DIGABUNGKAN saja
                    (komentar non-concurrence tidak membayar tinta).

Baris ledger (semua Decimal, ke sen):
- bundles_usd        = BUNDLE * jumlah bundle
- sheets_usd         = SHEET * |lembar terbit ulang semasa| + INK * tinta
- added_sheets_usd   = NEW * |lembar tambahan|
- revision_marks_usd = DELTA * |semua lembar terbit ulang|  (hanya AMENDMENT)
- overflow_option_usd= AMENDMENT saja: opsi 1 -> OPT1 * |lembar blok-penuh|;
                       opsi 2 -> OPT2 * |lembar blok-penuh berblok >= 3|
                       (rumus grader: opsi selain 1 dihitung sebagai opsi 2)
- non_concurrence_usd= NCR * |komentar non-concurrence|
- delay_usd          = 2600*D + 140*D^2

Jadwal: hari produksi = ceil(total lembar / RATE) + DPB*bundle + DPN*NCR;
selesai = START + hari. Tenggat: AMENDMENT -> bid_opening - backcheck;
PRE_ADVERTISEMENT_REISSUE -> tanggal iklan terjadwal - advert_lead.
D = max(0, selesai - tenggat) dalam hari kalender.
"""
from __future__ import annotations

import datetime as dt
import math
from dataclasses import dataclass, field
from decimal import Decimal

from .graf import Tepi, closure_terdampak
from .tarif import Tarif, biaya_delay
from .uang import D, ke_sen

AMENDMENT = "AMENDMENT"
REISSUE = "PRE_ADVERTISEMENT_REISSUE"


@dataclass(frozen=True)
class MetaLembar:
    """Meta satu lembar semasa (disediakan pemanggil — lihat __init__ mesin).

    full: blok revisi sudah penuh (riwayat revisi mencapai kapasitas blok);
    n_blocks: jumlah blok gambar pada lembar (penentu biaya opsi tumpah);
    mb: ukuran plot PDF lembar (MB) untuk batas kemasan bundle;
    disc: awalan disiplin lembar, mis. "M-", "S-", "GI".
    """

    disc: str
    mb: Decimal
    full: bool = False
    n_blocks: int = 1


@dataclass
class Rencana:
    """Masukan rencana: keputusan (jatah model) + pilihan terhitung."""

    package: str
    issue_state: str                       # AMENDMENT | PRE_ADVERTISEMENT_REISSUE
    incorporated: list[str]                # comment_id yang digabungkan
    declined: list[str] = field(default_factory=list)   # non-concurrence
    overflow_option: int = 0               # 1 | 2 | 0 (0 = tidak berlaku)
    bundles: list[list[str]] = field(default_factory=list)  # kelompok disiplin per bundle
    # Data per komentar (dari register + keputusan model):
    primary: dict[str, tuple[str, str]] = field(default_factory=dict)  # id -> (lembar, view)
    area_in2: dict[str, Decimal] = field(default_factory=dict)         # id -> luas tinta
    added_by_comment: dict[str, str] = field(default_factory=dict)     # id -> lembar tambahan
    # Konteks paket:
    meta: dict[str, MetaLembar] = field(default_factory=dict)
    tepi: list[Tepi] = field(default_factory=list)
    bid_opening: dt.date | None = None
    advertisement_scheduled: dt.date | None = None


@dataclass
class HasilLedger:
    ledger: dict[str, Decimal]
    total: Decimal
    production_days: int
    delay_days: int
    finish: dt.date
    deadline: dt.date
    touched: list[str]        # lembar semasa terbit ulang (terurut)
    added: list[str]          # lembar tambahan (terurut)
    n_bundles: int
    ink_in2: Decimal


def lembar_rencana(r: Rencana) -> tuple[list[str], list[str], Decimal]:
    """Turunkan (lembar semasa terbit ulang, lembar tambahan, tinta in2)."""
    berubah: set[str] = set()
    view_berubah: set[tuple[str, str]] = set()
    tinta = Decimal("0")
    for cid in r.incorporated:
        lembar, view = r.primary[cid]
        if lembar:
            berubah.add(lembar)
            view_berubah.add((lembar, view))
        tinta += D(r.area_in2.get(cid, Decimal("0")))
    terdampak = closure_terdampak(view_berubah, r.tepi)
    tambahan = sorted({r.added_by_comment[c] for c in r.incorporated
                       if c in r.added_by_comment})
    semasa = (berubah | terdampak | {"GI-001"}) - set(tambahan)
    return sorted(semasa), tambahan, tinta


def hitung_ledger(r: Rencana, tarif: Tarif) -> HasilLedger:
    """Hitung ledger lengkap satu rencana; semua uang Decimal ke sen."""
    post = r.issue_state == AMENDMENT
    touched, added, tinta = lembar_rencana(r)
    n_semua = len(touched) + len(added)

    c_sheets = ke_sen(tarif.sheet * len(touched) + tarif.ink * tinta)
    c_new = ke_sen(tarif.new_sheet * len(added))
    c_delta = ke_sen(tarif.delta * n_semua) if post else Decimal("0.00")
    full = [s for s in touched if r.meta[s].full]
    full_padat = [s for s in full if r.meta[s].n_blocks >= 3]
    if post:
        c_opt = ke_sen(tarif.opt1 * len(full) if r.overflow_option == 1
                       else tarif.opt2 * len(full_padat))
    else:
        c_opt = Decimal("0.00")
    n_bundles = len([b for b in r.bundles if b])
    c_bundle = ke_sen(tarif.bundle * n_bundles)
    c_ncr = ke_sen(tarif.ncr * len(r.declined))

    hari_prod = math.ceil(n_semua / float(tarif.rate))
    days = int(hari_prod + int(tarif.dpb) * n_bundles + int(tarif.dpn) * len(r.declined))
    finish = tarif.start + dt.timedelta(days=days)
    if post:
        if r.bid_opening is None:
            raise ValueError("AMENDMENT butuh bid_opening")
        deadline = r.bid_opening - dt.timedelta(days=tarif.backcheck_days)
    else:
        if r.advertisement_scheduled is None:
            raise ValueError("PRE_ADVERTISEMENT_REISSUE butuh advertisement_scheduled")
        deadline = r.advertisement_scheduled - dt.timedelta(days=tarif.advert_lead_days)
    d = max(0, (finish - deadline).days)
    c_delay = ke_sen(biaya_delay(tarif, d))

    total = ke_sen(c_bundle + c_sheets + c_new + c_delta + c_opt + c_ncr + c_delay)
    return HasilLedger(
        ledger={
            "bundles_usd": c_bundle, "sheets_usd": c_sheets,
            "added_sheets_usd": c_new, "revision_marks_usd": c_delta,
            "overflow_option_usd": c_opt, "non_concurrence_usd": c_ncr,
            "delay_usd": c_delay, "total_usd": total,
        },
        total=total, production_days=days, delay_days=d,
        finish=finish, deadline=deadline,
        touched=touched, added=added, n_bundles=n_bundles, ink_in2=tinta,
    )

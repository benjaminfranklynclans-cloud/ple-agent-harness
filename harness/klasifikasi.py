"""Klasifikasi deterministik tugas PLE -> golongan G1..G13 / TAK_DIKENAL.

Fungsi murni, tanpa I/O: `klasifikasikan(instruction, berkas, folder)`.
Urutan keputusan (deterministik):
  (a) ID persis: nama folder (basename) == salah satu dari 29 id dev_set.
  (b) Pola nama folder seed di `folder` atau di jalur-jalur `berkas`.
  (c) Kata kunci isi instruction per golongan (skor terbanyak menang;
      seri -> golongan bernomor terkecil).
  (d) Kata kunci KHUSUS-TUGAS (gelombang 15): sesudah (c) memilih golongan,
      pin down tugas_id bila satu tugas ber-adapter menang unik & jelas;
      bila seri/ragu, tugas_id tetap None (presolve fallback).
"""
from __future__ import annotations

import re
from pathlib import PurePosixPath

# id dev_set -> golongan (taksonomi-minggu-2-20261130.md).
# frame-extension-method TIDAK diberi golongan G oleh taksonomi (satu-satunya
# dari 29) dan tidak ada solver-nya -> TAK_DIKENAL secara eksplisit.
ID_GOLONGAN: dict[str, str] = {
    "wind-diaphragm-shear": "G1",
    "seismic-diaphragm-shear": "G1",
    "roof-deck-design": "G1",
    "eor-review-corrections": "G2",
    "foundation-strategy": "G3",
    "footing-settlement-verification": "G3",
    "fill-compaction-acceptance": "G4",
    "shoring-design-verification": "G4",
    "emergency-spillway-check": "G4",
    "engineers-estimate-check": "G5",
    "data-center-site-model": "G6",
    "landscape-sheet-revision": "G7",
    "lv-cable-sizing": "G8",
    "mv-conveyance-study": "G8",
    "division-26-specifications": "G8",
    "data-hall-device-takeoff": "G9",
    "solar-supplemental-review": "G10",
    "solar-witness-test-package": "G10",
    "pre-application-capacity-response": "G10",
    "permission-to-operate-memo": "G10",
    "backfeed-energization-reply": "G10",
    "data-hall-mep-routing": "G11",
    "data-hall-mep-routing-offset": "G11",
    "heat-rejection-life-cycle-cost": "G12",
    "cooling-water-flush-plan": "G12",
    "fire-test-validation-memo": "G13",
    "fire-solve-convergence": "G13",
    "les-mesh-resolution": "G13",
    "frame-extension-method": "TAK_DIKENAL",
}

# (pola regex atas nama folder seed, golongan, tugas_id|None)
POLA_SEED: list[tuple[str, str, str | None]] = [
    (r"dc_model__hall_.*__mep_routing", "G11", None),  # id dari seed di bawah
    (r"frontier__DCBim", "G6", "data-center-site-model"),
    (r"dc_structural__eor_revision", "G2", "eor-review-corrections"),
    (r"dc_structural__foundation_strategy", "G3", "foundation-strategy"),
    (r"field_eng__constructability_4d", "TAK_DIKENAL", "frame-extension-method"),
    (r"final_batch4__structural_task5_wind", "G1", "wind-diaphragm-shear"),
    (r"final_batch4__structural_task6_seismic", "G1", "seismic-diaphragm-shear"),
    (r"final_batch4__structural_task7_roof_deck", "G1", "roof-deck-design"),
    (r"electrical__lv_cable_sizing", "G8", "lv-cable-sizing"),
    (r"final_batch4__electrical_task12_conveyance", "G8", "mv-conveyance-study"),
    (r"final_batch4__electrical_task17", "G9", "data-hall-device-takeoff"),
    (r"final_batch4__electrical_task8_electrical_specs", "G8", "division-26-specifications"),
    (r"final_batch4__mechanical_task3_ct_heat_lcc", "G12", "heat-rejection-life-cycle-cost"),
    (r"final_batch4__mechanical_task5_pcw_flush", "G12", "cooling-water-flush-plan"),
]

# seed routing memuat nomor seed -> id persis
_SEED_ROUTING = {
    "dc_model__hall_seed000_d000__mep_routing": "data-hall-mep-routing",
    "dc_model__hall_seed005_d100__mep_routing": "data-hall-mep-routing-offset",
}

KATA_KUNCI: dict[str, tuple[str, ...]] = {
    "G1": ("diaphragm", "shear-wall", "shear wall", "roof deck", "wind-diaphragm",
           "seismic diaphragm"),
    "G2": ("engineer-of-record", "engineer of record", "eor review", "bid package",
           "review's corrections", "review corrections"),
    "G3": ("spread footing", "footing", "foundation strategy", "settlement verification",
           "aggregate pier"),
    "G4": ("compaction", "shoring", "spillway", "field density", "excavation"),
    "G5": ("engineer's estimate", "engineers estimate", "engineer’s estimate",
           "bond conversation", "surety"),
    "G6": ("ifc model", "site design", "site model", "bim model", "bim",
           "data-center campus", "wetland"),
    "G7": ("landscape", "street-tree", "street tree", "resubmittal"),
    "G8": ("cable sizing", "voltage drop", "duct-bank", "duct bank", "ampacity",
           "conveyance study", "division 26", "13.8 kv",
           "division 26 specifications", "project specifications"),
    "G9": ("takeoff", "bill of materials", "device takeoff"),
    "G10": ("solar", "interconnection", "permission to operate", "backfeed",
            "witness-test", "witness test", "pre-application", "photovoltaic", " pv "),
    "G11": ("mep routing", "clash-free", "clash free", "route the overhead mep"),
    "G12": ("life-cycle cost", "life cycle cost", "flushing", "flush plan",
            "condenser-water", "heat rejection"),
    "G13": ("les", "mesh-resolution", "mesh resolution", "fire-simulation",
            "fire simulation", "fire-resistance", "convergence", "e119",
            "residual", "steady-solve", "mesh", "resolution-basis", "cfd"),
    "TAK_DIKENAL": ("constructability", "frame extension", "temporary works",
                    "reshoring", "shoring capacity"),
}


# (d) kata kunci KHUSUS-TUGAS per golongan -> tugas_id.
# Dipakai lapis (d) sesudah lapis (c) memilih golongan (gelombang 15).
# HANYA tugas BER-ADAPTER di peta yang ada di sini. Tugas tanpa adapter
# (G7 landscape-sheet-revision, G10 backfeed-energization-reply /
# permission-to-operate-memo / pre-application-capacity-response /
# solar-witness-test-package) SENGAJA tidak ada — tugas_id mereka tetap
# None supaya presolve fallback, bukan dispatch paksa. Frasa dipilih dari
# instruction.md tiap tugas dan dicek tidak bertabrakan dengan instruction
# tugas lain se-golongan (gelombang 16: G4 kini lengkap — fill 5/5,
# shoring 4/4, spillway 4/4, silang 0 di semua pasangan).
KATA_KUNCI_TUGAS: dict[str, dict[str, tuple[str, ...]]] = {
    "G3": {
        "footing-settlement-verification": ("item 051", "block c",
                                            "thelbridge_verification_memo_item051"),
    },
    "G4": {
        "fill-compaction-acceptance": ("item 054", "fill compaction",
                                       "field density", "slab-on-grade",
                                       "31 20 00"),
        "shoring-design-verification": ("item 048", "kesterline", "block b",
                                        "thelbridge_verification_memo_item048"),
        "emergency-spillway-check": ("g-4", "c-9", "callaway",
                                     "emergency spillway"),
    },
    "G5": {
        "engineers-estimate-check": ("dsr_ph3_engineers_estimate",
                                     "surety broker", "section 2 subtotal",
                                     "revised rounded bond"),
    },
    "G10": {
        "solar-supplemental-review": ("bramwick", "supplemental review",
                                      "aln-214", "screening_memo"),
    },
    "G13": {
        "fire-solve-convergence": ("steady-solve", "residual plateau",
                                   "transient_solve_disposition"),
        "fire-test-validation-memo": ("e119", "section 7",
                                      "companion simulation", "bianca"),
        "les-mesh-resolution": ("resolution-basis", "resolution index",
                                "plume resolution", "marguerite"),
    },
}


def _cocok_kata(isi: str, kata: str) -> bool:
    return re.search(r"(?<![a-z0-9])" + re.escape(kata) + r"s?(?![a-z0-9])",
                     isi) is not None


def _dari_kata_kunci_tugas(golongan: str, isi: str) -> str | None:
    """Lapis (d): pin down tugas_id dari kata kunci khusus-tugas.

    Pemenang harus unik (jumlah kata kunci terbanyak, tanpa seri) dan
    mengenai >=1 kata kunci; bila seri/ragu kembalikan None supaya presolve
    fallback seperti sebelumnya (jangan tebak).
    """
    tabel = KATA_KUNCI_TUGAS.get(golongan)
    if not tabel:
        return None
    hitung = {tid: sum(1 for k in katas if _cocok_kata(isi, k))
              for tid, katas in tabel.items()}
    terbaik = max(hitung.values())
    pemenang = [tid for tid, n in hitung.items() if n == terbaik]
    if terbaik >= 1 and len(pemenang) == 1:
        return pemenang[0]
    return None


def _dari_seed(teks: str):
    for nama, tid in _SEED_ROUTING.items():
        if nama in teks:
            return "G11", tid
    for pola, gol, tid in POLA_SEED:
        if re.search(pola, teks):
            return gol, tid
    return None


def klasifikasikan(instruction: str, berkas: list[str], folder: str) -> dict:
    """Klasifikasikan satu tugas. Murni & deterministik."""
    folder = folder or ""
    base = PurePosixPath(folder.replace("\\", "/")).name
    # (a) ID persis dari nama folder tugas
    if base in ID_GOLONGAN:
        return {"golongan": ID_GOLONGAN[base], "tugas_id": base, "cara": "id",
                "alasan": f"nama folder persis id dev_set '{base}'"}
    # (b) pola seed: di folder, lalu di jalur berkas
    for sumber, teks in (("folder", folder),) + tuple(
            ("berkas", b) for b in (berkas or [])):
        hit = _dari_seed(teks)
        if hit:
            gol, tid = hit
            return {"golongan": gol, "tugas_id": tid, "cara": "folder",
                    "alasan": f"pola nama seed cocok ({sumber}: {teks[:120]})"}
    # (c) kata kunci isi instruction
    isi = f" {(instruction or '').lower()} "
    skor: dict[str, int] = {}
    for gol, katas in KATA_KUNCI.items():
        n = sum(1 for k in katas
                if re.search(r"(?<![a-z0-9])" + re.escape(k) + r"s?(?![a-z0-9])", isi))
        if n:
            skor[gol] = n
    if skor:
        maks = max(skor.values())

        def _urut(g: str) -> int:
            return int(g[1:]) if g.startswith("G") and g[1:].isdigit() else 99

        gol = sorted((g for g, n in skor.items() if n == maks), key=_urut)[0]
        # (d) pin down tugas_id dari kata kunci khusus-tugas (gelombang 15).
        tid = _dari_kata_kunci_tugas(gol, isi)
        return {"golongan": gol, "tugas_id": tid, "cara": "isi",
                "alasan": f"kata kunci isi terbanyak untuk {gol} ({maks} kata kunci)"
                          + (f"; kata kunci tugas {tid}" if tid else "")}
    return {"golongan": "TAK_DIKENAL", "tugas_id": None, "cara": "isi",
            "alasan": "tidak ada id, pola seed, atau kata kunci yang cocok"}

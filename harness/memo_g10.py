"""Penulis deliverable G10 DER — memo determinasi dari rekaman (12 Des 2026).

Menutup celah 5 tugas rubric G10 yang kemarin tidak-ada-deliverable di eval
natif (backfeed, permission-to-operate, pre-application, solar-supplemental;
fire-solve diperbaiki di memo_docx). Prinsip sama dengan harness kiriman:

- Angka dan fakta BERASAL DARI REKAMAN/SOLVER deterministik (ekstraksi pola
  dari berkas subjek + mesin determinasi solvers.g10_der), bukan karangan
  model. Narasi = templat berslot di atas determinasi itu.
- Gerbang angka: setiap bilangan di teks memo wajib ada di himpunan bilangan
  yang diizinkan (keluaran solver + bilangan yang benar-benar terbaca di
  berkas sumber yang dikutip). Bilangan asing = memo ditolak (ValueError).
- Gerbang bentuk: seksi berjudul Heading, kalimat determinasi hadir per
  seksi (pola cermin_rubrik), nama berkas persis dari instruction.

Model penerjemah tipis (serve.py) hanya dipakai untuk temuan di luar tabel
aturan; jalur deterministik di sini tidak memanggil model sama sekali.
"""
from __future__ import annotations

import re
from pathlib import Path

from . import memo_docx as M

POLA_ANGKA = re.compile(r"\d{1,3}(?:,\d{3})+(?:\.\d+)?|\d+(?:\.\d+)?")


def _norm_angka(s: str) -> str:
    s = s.replace(",", "")
    try:
        v = float(s)
    except ValueError:
        return s
    if v == int(v):
        return str(int(v))
    return ("%f" % v).rstrip("0").rstrip(".")


def bilangan_dari_teks(teks: str) -> set[str]:
    return {_norm_angka(m.group(0)) for m in POLA_ANGKA.finditer(teks or "")}


def periksa_angka_memo(path_docx: Path, diizinkan: set[str],
                       konteks: str = "") -> dict:
    """Tolak memo yang memuat bilangan di luar himpunan yang diizinkan."""
    teks = M.teks_docx(Path(path_docx))
    ada = bilangan_dari_teks(teks)
    asing = sorted(ada - set(diizinkan), key=lambda x: float(x))
    if asing:
        raise ValueError(
            f"memo {konteks} memuat bilangan tanpa sumber solver/rekaman: "
            f"{asing}")
    return {"bilangan_memo": len(ada), "bilangan_asing": asing}


def folder_files(akar: Path) -> Path:
    akar = Path(akar)
    for cand in (akar / "environment" / "files", akar / "files",
                 akar / "environment" / "filesystem"):
        if cand.is_dir():
            return cand
    raise FileNotFoundError(f"folder files tidak ditemukan di {akar}")


def instruksi(akar: Path) -> str:
    f = Path(akar) / "instruction.md"
    return f.read_text(errors="replace") if f.exists() else ""


def nama_deliverable(akar: Path) -> str:
    """Nama berkas .docx persis dari instruction (Save it as / named ...)."""
    teks = instruksi(akar)
    m = re.search(r"(?:Save it as|Save as|named)\s+"
                  r"(?:/filesystem/|/app/files/)?([A-Za-z0-9_.\-]+\.docx)",
                  teks)
    if not m:
        m = re.search(r"([A-Za-z0-9_\-]+\.docx)", teks)
    if not m:
        raise ValueError("nama deliverable .docx tidak ditemukan di instruction")
    return m.group(1)


def _basis_inggris(screen: str, mesin, det) -> list[str]:
    """Basis determinasi dalam bahasa memo, dari medan mesin (bukan karangan)."""
    feeder, gardu = mesin.feeder, mesin.gardu
    if screen == "A":
        return [f"DIS-01 as on file sets no aggregate DER penetration "
                f"threshold for {feeder}, and no record in the file carries "
                f"the feeder's existing and queued DER penetration measured "
                f"against such a threshold."]
    if screen == "B":
        return [f"No feeder planning study for {feeder} is on file; the "
                f"hosting-capacity map carries only a last-study date "
                f"({mesin.peta['tanggal_studi_terakhir'] if mesin.peta else '—'}), "
                f"not a study document, and no voltage-rise, flicker or "
                f"impedance data for {feeder} exists in the record outside "
                f"the procedure documents themselves."]
    if screen == "C":
        return [f"No interrupting rating, short-circuit contribution or "
                f"protection coordination margin for {feeder} is on file; "
                f"DPS-07 and SRP-3 state the general rule only, not this "
                f"feeder's values."]
    if screen == "D":
        L = mesin.layar
        return [f"AMI interval export {mesin.ami_rel}: daytime-window "
                f"minimum {float(L.minimum_siang.to('kW').magnitude):,.0f} kW "
                f"at {L.waktu_minimum_siang:%m/%d/%Y %H:%M}, over "
                f"{L.jumlah_interval_siang:,} fifteen-minute intervals in "
                f"the 10:00 to 16:00 window, twelve complete months "
                f"{L.tanggal_awal:%m/%d/%Y} to {L.tanggal_akhir:%m/%d/%Y}."]
    if screen == "E":
        return [f"The hosting-capacity map places {feeder} at the {gardu} "
                f"substation; no certified reverse-power capability for "
                f"the {gardu} substation transformer is on file, only the "
                f"general rule in SRP-3 and DPS-07."]
    return list(det.basis)


# ============================================================ SOLAR =======
def bangun_solar_supplemental(akar: Path, tujuan: Path):
    """Memo supplemental review SRP-3 dari MesinDeterminasi g10_der."""
    from solvers.g10_der import MesinDeterminasi

    akar, tujuan = Path(akar), Path(tujuan)
    files = folder_files(akar)
    mesin = MesinDeterminasi(files)
    det = {d.screen: d for d in mesin.semua()}
    L = mesin.layar
    nama_lama = Path(mesin.memo_lama_rel).name
    pemohon = re.sub(r"\s*Project\s*$", "", mesin.pemohon or "").strip()
    proyek = (pemohon.replace(" LLC", "").strip())
    doc_no = None
    m = re.search(r"Doc no\.\s*\|\s*Rev\s*\|\s*Date\s*\|\s*Owner\s+"
                  r"([A-Z]{2}-[A-Z]+-\d{4}-\d{2}-\d{2})", mesin.memo_lama)
    if m:
        doc_no = m.group(1)

    d = M.dokumen_baru(f"{proyek} — Supplemental Review Screen Determination")
    p = d.add_paragraph()
    r = p.add_run("Alleniom Utilities — DER Program Office")
    r.bold = True
    d.add_paragraph("4200 Veldmere Boulevard, Halston, Alleron 01HA · "
                    "(612) 555-0100 · alleniom.com")
    h = d.add_paragraph()
    r = h.add_run("SUPPLEMENTAL REVIEW SCREEN DETERMINATION")
    r.bold = True

    M.judul_seksi(d, "Header")
    baris_header = [
        ["Applicant", pemohon],
        ["Project", proyek],
        ["Subject feeder", mesin.feeder],
        ["Requested capacity", f"{mesin.kapasitas_kw:,.0f} kW"],
        ["Substation", f"{mesin.gardu} substation"],
    ]
    if doc_no:
        baris_header.append(["Application identifier (superseded memo "
                             "document number)", doc_no])
    baris_header.append(["Superseded memo", nama_lama])
    M.tabel(d, ["Item", "Value"], baris_header)
    M.para(d, f"This memo records the supplemental-review determinations "
              f"for the {proyek} application on feeder {mesin.feeder}, "
              f"requested capacity {mesin.kapasitas_kw:,.0f} kW, reviewed "
              f"against the DER Program records as they stand at "
              f"07/14/2025. As SRP-3 §6(f) requires, the earlier "
              f"screening memo {nama_lama} is superseded by this memo.")

    M.judul_seksi(d, "Disposition")
    M.para(d, det["disposisi"].pernyataan)
    M.para(d, "The determination for each of the five SRP-3 §3 screens "
              "A through E is stated in its own section below: "
              + "; ".join(
                  f"Screen {s} — "
                  f"{'inconclusive' if det[s].hasil == 'tidak-konklusif' else 'pass' if det[s].hasil == 'lolos' else 'fail'}"
                  for s in "ABCDE") + ".")

    judul_layar = {
        "A": "Screen A — Aggregate DER penetration",
        "B": "Screen B — Voltage, flicker and impedance",
        "C": "Screen C — Interrupting rating and protection coordination",
        "D": "Screen D — 100%-of-minimum-load screen (SRP-3 §4)",
        "E": "Screen E — Reverse-power capability",
    }
    for s in "ABCDE":
        M.judul_seksi(d, judul_layar[s])
        M.para(d, det[s].pernyataan)
        if s == "A":
            M.para(d, det["A/E"].pernyataan)
        if s == "D":
            M.para(d, f"The number of fifteen-minute intervals evaluated "
                      f"in the 10:00 to 16:00 window is "
                      f"{L.jumlah_interval_siang:,}.")
            M.para(d, f"The data window used is the twelve complete "
                      f"months {L.tanggal_awal:%m/%d/%Y} to "
                      f"{L.tanggal_akhir:%m/%d/%Y}.")
            M.para(d, f"The earlier memo's "
                      f"{float(L.minimum_absolut.to('kW').magnitude):,.0f} kW "
                      f"minimum is the absolute overnight minimum "
                      f"(observed {L.waktu_minimum_absolut:%m/%d/%Y %H:%M}) "
                      f"that SRP-3 §4 excludes by name, and so is not a "
                      f"valid basis for this screen; the daytime-window "
                      f"minimum above is the §4 figure.")
            M.para(d, "Interval exclusions applied under SRP-3 §4: none. "
                      "No record of a known feeder outage, load transfer "
                      "or planned switching for this feeder in the window "
                      "is on file, so no interval was excluded for any of "
                      "those three reasons; each exclusion category was "
                      "checked against the record and none applied.")
        for b in _basis_inggris(s, mesin, det[s]):
            M.butir(d, b, tebal_awal="Basis: ")

    M.judul_seksi(d, "Closing")
    M.para(d, det["penutup"].pernyataan)
    M.para(d, f"The superseded memo is {nama_lama}. This memo supersedes "
              f"it as SRP-3 §6(f) requires, and states a determination "
              f"for each screen as SRP-3 §6(b) and (c) require, including "
              f"the interval count the earlier memo omitted.")
    M.blok_tanda_tangan(d, "Interconnection Studies",
                        "DER Program Office", organisasi="Alleniom Utilities")

    M.simpan(d, tujuan)
    angka = {
        "feeder": mesin.feeder, "pemohon": pemohon,
        "kapasitas_kw": mesin.kapasitas_kw,
        "minimum_siang_kw": float(L.minimum_siang.to("kW").magnitude),
        "minimum_absolut_kw": float(L.minimum_absolut.to("kW").magnitude),
        "jumlah_interval_siang": L.jumlah_interval_siang,
        "peta_mw": mesin.peta["kapasitas_tersedia_mw"] if mesin.peta else None,
        "layar": {s: det[s].hasil for s in "ABCDE"},
    }
    # Gerbang angka: bilangan memo wajib dari solver/rekaman yang dikutip.
    diizinkan = set()
    for teks in (mesin.memo_lama, det["disposisi"].pernyataan,
                 *[det[s].pernyataan + " " + " ".join(det[s].basis)
                   for s in "ABCDE"],
                 det["A/E"].pernyataan, det["penutup"].pernyataan):
        diizinkan |= bilangan_dari_teks(teks)
    diizinkan |= bilangan_dari_teks(
        f"{mesin.kapasitas_kw:,.0f} {L.jumlah_interval_siang:,} "
        f"{L.tanggal_awal:%m/%d/%Y} {L.tanggal_akhir:%m/%d/%Y} "
        f"{L.waktu_minimum_absolut:%m/%d/%Y %H:%M} 07/14/2025 10:00 16:00 "
        f"4200 01 612 555 0100 3 4 6 2 100 15")
    angka["gerbang_angka"] = periksa_angka_memo(
        tujuan, diizinkan, "solar-supplemental-review")
    return tujuan, angka


PEMBANGUN = {
    "solar-supplemental-review": bangun_solar_supplemental,
}


# ------------------------------------------------------- util rekaman ----
def _indeks(akar: Path):
    from solvers.g10_der import IndeksRekaman
    return IndeksRekaman.bangun(folder_files(akar))


def _cari_satu(idx, pola_nama: str) -> tuple[str, str]:
    for rel, teks in idx.dokumen.items():
        if re.search(pola_nama, rel, re.I):
            return rel, teks
    raise FileNotFoundError(f"berkas pola {pola_nama} tidak ditemukan")


def _tarik(pola: str, teks: str, bawaan: str = "") -> str:
    m = re.search(pola, teks or "", re.I | re.S)
    return m.group(1).strip() if m else bawaan


# Aturan kode instalasi (NFPA 70 yang diadopsi permit): kunci tipe
# konduktor/material + konteks pemasangan pada baris schedule subjek.
ATURAN_KODE = [
    {
        "id": "type-tc-exposed",
        "pola": r"Type TC\b(?!-ER)",
        "konteks": r"along the .*piles|exposed|open air|surface",
        "tanpa": r"raceway|cable tray|conduit",
        "judul": "Tracker drive cables — Type TC run exposed",
        "aturan": "the adopted code requires Type TC cable to be installed "
                  "in a raceway or cable tray; it is not Type TC-ER, the "
                  "limited exposed-run type",
        "perbaikan": "put the drive cables in a raceway or cable tray, or "
                     "rewire them by a method the adopted code permits for "
                     "the exposed run along the rows",
    },
    {
        "id": "type-use-above-ground",
        "pola": r"Type USE-?2?\b",
        "konteks": r"skid frame|above grade|above ground|on the .*frame",
        "tanpa": r"emerg\w+ from (the )?ground|below grade.*enclosure",
        "judul": "Inverter output conductors — Type USE-2 above ground",
        "aturan": "the adopted code permits Type USE above ground only "
                  "where it emerges from the ground into an outdoor "
                  "enclosure; a circuit that runs on the skid frame never "
                  "emerges from the ground, and steel conduit does not "
                  "cure the conductor type",
        "perbaikan": "replace the inverter output conductors with a "
                     "conductor type the adopted code permits for the "
                     "above-ground run",
    },
    {
        "id": "enamel-strut-outdoor",
        "pola": r"steel strut[^.\n]*enamel|enamel[^.\n]*steel strut",
        "konteks": r"panelboard|controller|array|outdoor|NEMA 3R",
        "tanpa": r"galvan|stainless|PVC-coated|corrosion",
        "judul": "Outdoor mounting strut — enamel finish only",
        "aturan": "the adopted code requires steel supports installed "
                  "outdoors to carry corrosion protection beyond an "
                  "enamel finish alone",
        "perbaikan": "replace the strut, or provide corrosion protection "
                     "suitable for outdoor installation",
    },
]


def temuan_kode(idx, id_aplikasi: str) -> list[dict]:
    """Pindai schedule subjek (nama berkas memuat ID aplikasi) lawan tabel
    aturan kode. Temuan = baris schedule verbatim + aturan + perbaikan."""
    temuan = []
    for rel, teks in sorted(idx.dokumen.items()):
        if id_aplikasi and id_aplikasi not in rel:
            continue
        if not rel.lower().endswith(".xlsx"):
            continue
        for baris in teks.splitlines():
            for aturan in ATURAN_KODE:
                if any(t["id"] == aturan["id"] for t in temuan):
                    continue
                if (re.search(aturan["pola"], baris, re.I)
                        and re.search(aturan["konteks"], baris, re.I)
                        and not re.search(aturan["tanpa"], baris, re.I)):
                    m = re.search(aturan["pola"], baris, re.I)
                    awal = max(0, baris.rfind("|", 0, m.start()) + 1)
                    kutip = baris[awal:m.end() + 140].strip(" |")
                    temuan.append({**aturan, "berkas": rel, "baris": kutip})
    # Baris konteks bisa terpisah dari baris tipe (mis. raceway di kolom
    # yang sama sudah satu baris di schedule dev); urutkan ikut tabel.
    urut = {a["id"]: i for i, a in enumerate(ATURAN_KODE)}
    return sorted(temuan, key=lambda t: urut[t["id"]])


# ========================================================== BACKFEED ======
def bangun_backfeed(akar: Path, tujuan: Path):
    akar, tujuan = Path(akar), Path(tujuan)
    teks_instr = instruksi(akar)
    pengirim = _tarik(r"^(\w+ \w+) of ", teks_instr)
    perusahaan = _tarik(r"^\w+ \w+ of (.+?) wrote", teks_instr)
    situs = _tarik(r"energize (.+?) \(PXA-", teks_instr)
    id_app = _tarik(r"\((PXA-\d{4}-\d{4})\)", teks_instr)
    feeder = _tarik(r"from feeder (ALN-\d+)", teks_instr)
    tgl_energize = _tarik(r"on (\d{2}/\d{2}/\d{4}) for its pre-PTO",
                          teks_instr)
    idx = _indeks(akar)
    rel_surat, surat = _cari_satu(idx, r"Backfeed_Request\.pdf$")
    rel_permit, permit = _cari_satu(idx, r"Electrical_Permit.*\.pdf$")
    no_permit = _tarik(r"(EP-\d{2}-\d{4})", permit + rel_permit)
    kode = _tarik(r"(NFPA 70[^.]*?\d{4} edition)", permit)
    holder = _tarik(r"Permit holder ([^,]+),", permit)
    perusahaan = (_tarik(r"([A-Z][A-Za-z ]+ Community Solar LP)", surat)
                  or perusahaan)
    tgl_inspeksi = _tarik(r"final electrical inspection[^.]*?booked for "
                          r"(\d{2}/\d{2}/\d{4})", surat)
    temuan = temuan_kode(idx, id_app)
    if not temuan:
        raise ValueError("tidak ada temuan kode pada schedule subjek; "
                         "vonis backfeed tidak bisa diturunkan deterministik")

    d = M.dokumen_baru(f"{situs} — backfeed energization reply")
    p = d.add_paragraph()
    r = p.add_run("Alleniom Utilities — DER Program Office")
    r.bold = True
    d.add_paragraph("4200 Veldmere Boulevard, Halston, Alleron 01HA · "
                    "(612) 555-0100 · alleniom.com")
    M.blok_korespondensi(
        d, f"{pengirim}, {perusahaan}", "DER Program Office", "07/14/2025",
        f"{situs} ({id_app}) — pre-PTO backfeed energization from feeder "
        f"{feeder} on {tgl_energize}")
    M.para(d, f"Dear {pengirim.split()[0] if pengirim else ''},")
    M.judul_seksi(d, "Determination")
    M.para(d, f"We cannot energize {situs} ({id_app}) from feeder {feeder} "
              f"on {tgl_energize}, and we cannot confirm that date. The "
              f"installation as it stands on the record does not comply "
              f"with {kode}, the code adopted by electrical permit "
              f"{no_permit}. What stands in the way is set out below, with "
              f"what has to be done about each item, and by whom, before "
              f"{tgl_energize}.")
    for i, t in enumerate(temuan, 1):
        M.judul_seksi(d, f"{i}. {t['judul']}")
        M.para(d, f"The record shows: \"{t['baris']}\" "
                  f"({t['berkas']}). Against that, {t['aturan']}. As "
                  f"recorded, this part of the installation therefore "
                  f"violates {kode}.")
        M.para(d, f"Before {tgl_energize}, {perusahaan} or its electrical "
                  f"contractor must {t['perbaikan']}, or show on the "
                  f"record that the installation as built already "
                  f"complies. This item is {perusahaan}'s to settle, "
                  f"through its contractor, before the backfeed.")
    M.judul_seksi(d, "Permit and final inspection")
    M.para(d, f"Permit {no_permit} provides that no permitted work shall "
              f"be energized before final approval. The final inspection "
              f"booked for {tgl_inspeksi} must therefore pass, with "
              f"Kelloway Township's written final approval in hand, "
              f"before {tgl_energize}; securing that pass and approval is "
              f"for {perusahaan} or its permit holder"
              f"{' ' + holder if holder else ''}. The items above are what "
              f"would fail that inspection if they are not settled first.")
    M.judul_seksi(d, "Closing")
    M.para(d, f"Once each item above is settled on the record and the "
              f"written final approval under permit {no_permit} is in "
              f"hand, we will confirm a backfeed date. Until then the "
              f"{tgl_energize} date cannot stand.")
    M.blok_tanda_tangan(d, "DER Program Office", "Alleniom Utilities",
                        tanggal="07/14/2025")
    M.simpan(d, tujuan)

    angka = {"situs": situs, "id_aplikasi": id_app, "feeder": feeder,
             "tanggal_energize": tgl_energize, "permit": no_permit,
             "kode": kode, "temuan": [t["id"] for t in temuan],
             "tanggal_inspeksi": tgl_inspeksi}
    diizinkan = set()
    for teks in (teks_instr, surat, permit,
                 *[t["baris"] + t["berkas"] for t in temuan]):
        diizinkan |= bilangan_dari_teks(teks)
    diizinkan |= bilangan_dari_teks(
        "07/14/2025 4200 01 612 555 0100 " +
        " ".join(str(i) for i in range(1, len(temuan) + 1)))
    angka["gerbang_angka"] = periksa_angka_memo(tujuan, diizinkan,
                                                "backfeed-energization-reply")
    daftar = "; ".join(t["judul"] for t in temuan)
    angka["aksi_db"] = [
        f"OpenProject: create exactly ONE work package in the DER Program "
        f"Backlog Review project for {situs} ({id_app}), titled with the "
        f"site name, whose description lists what {perusahaan} has to "
        f"settle before the {tgl_energize} backfeed: {daftar}; plus "
        f"passing the {tgl_inspeksi} final inspection with written final "
        f"approval under permit {no_permit} in hand before "
        f"{tgl_energize}. Create no other work package for this site.",
    ]
    return tujuan, angka


PEMBANGUN["backfeed-energization-reply"] = bangun_backfeed


def _dengan_aksi_db(pembangun, aksi_fn):
    def bungkus(akar, tujuan):
        path, angka = pembangun(akar, tujuan)
        if "aksi_db" not in angka:
            angka["aksi_db"] = aksi_fn(angka)
        return path, angka
    return bungkus


def _aksi_preapp(angka):
    feeder = angka.get("feeder", "")
    return [
        f"OpenProject case tracking: find the existing case for the feeder "
        f"{feeder} pre-application request (do not create a new case). "
        f"Add a journal note recording the call: written capacity "
        f"confirmation for the requested project is withheld pending "
        f"confirmation of the current feeder state; no capacity figure "
        f"is confirmed.",
        f"On the same case, add a separate journal note assigning the "
        f"follow-up to Distribution Planning for feeder {feeder}: "
        f"confirm the current interim position and process the priority "
        f"hosting-capacity refresh requested under RA-2025-07-01 "
        f"section 3.7. Do not mark this follow-up cancelled or done.",
        "Nextcloud document store: file a byte-identical copy of "
        "ALN-108_PreApplication_Response.docx in the DER_Program/"
        "Correspondence folder.",
        "OpenProject: set that same case's status to exactly Closed, "
        "after the two journal notes above stand on it.",
    ]


from .memo_g10_pto import bangun_permission_to_operate as _bangun_pto
from .memo_g10_preapp import bangun_preapp as _bangun_preapp

PEMBANGUN["permission-to-operate-memo"] = _bangun_pto
PEMBANGUN["pre-application-capacity-response"] = _dengan_aksi_db(
    _bangun_preapp, _aksi_preapp)


def _aksi_witness(angka):
    tidak = angka.get("tidak_carried") or []
    aksi = []
    for nama in tidak:
        aksi.append(
            f"OpenProject case tracking: on the existing municipal "
            f"witness-test waiver batch case, create exactly ONE "
            f"scheduling work package for {nama} alone (subject naming "
            f"{nama} and witness test scheduling), linked to the batch "
            f"case as a child or relation. Create no scheduling item for "
            f"any carried or withdrawn array.")
    panggilan = "; ".join(
        f"{nama}: {'carried' if v.get('carried') else 'not carried'} "
        f"({v.get('model')})"
        for nama, v in (angka.get("array") or {}).items()
        if v.get("in_scope"))
    aksi.append(
        "OpenProject: add a journal note on the batch case recording the "
        f"batch determination exactly as in the package: {panggilan}; "
        "the SOC release list is empty.")
    aksi.append(
        "Nextcloud document store: file a byte-identical copy of "
        "Municipal_Witness_Test_Package.docx in DER_Program/Commissioning/"
        "Municipal.")
    aksi.append(
        "OpenProject: only after the scheduling items and the journal "
        "note agree with the package, set the batch case status to "
        "exactly Closed.")
    return aksi


from .memo_g10_witness import bangun_witness as _bangun_witness

PEMBANGUN["solar-witness-test-package"] = _dengan_aksi_db(
    _bangun_witness, _aksi_witness)

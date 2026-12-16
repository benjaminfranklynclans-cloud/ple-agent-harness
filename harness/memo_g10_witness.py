"""Penulis paket witness-test municipal deterministik (solar-witness).

Mengikuti pola harness.memo_g10: determinasi diturunkan saat jalan dari
rekaman tugas, narasi adalah templat Inggris berslot di atas determinasi
itu, dan gerbang angka menolak bilangan tanpa sumber rekaman.

Mesin determinasi:
- Batch = checklist Commissioning/Municipal/Checklist_*.pdf (nama array
  dari nama berkas, model cover, disposisi Standards Engineering,
  telemetri).
- Override rekaman yang lebih baru dari seed aplikasi
  environment/tools/.apps_data/: WorkPackage.csv (penarikan array +
  tanggalnya) dan wiki Comment.csv (substitusi peralatan di lapangan,
  dipetakan lewat page_path halaman checklist).
- CEL current = edisi terbit terakhir <= tanggal rekaman di
  Standards/CEL-*.xlsx (folder Superseded/ tidak dipakai sebagai
  current); model terpasang dicocokkan persis (exact model) pada tab
  Inverters dan Power Control Systems.

Paket ini tidak memberi, menolak, atau merekomendasikan waiver:
disposisi waiver tetap milik Standards Engineering.
"""
from __future__ import annotations

import csv
import re
from datetime import datetime
from pathlib import Path

from . import memo_docx as M
from .memo_g10 import (_indeks, _tarik, bilangan_dari_teks, folder_files,
                       instruksi, periksa_angka_memo)

PANGGILAN_CARRIED = "carried on the current Certified Equipment List"
PANGGILAN_TIDAK = ("not carried — falls outside the current "
                   "Certified Equipment List")

# Kata korporat yang dibuang dari nama tampilan pabrikan
# ("Solmery Power SM-215K-3P" -> "Solmery SM-215K-3P").
_SUFFIX_PABRIKAN = {"Power", "Electric", "Energy", "Solar", "Grid",
                    "Systems", "Technologies", "Controls", "Inverter",
                    "PV", "Inc", "LLC", "Ltd", "Company", "Co"}


def _tgl(s: str):
    return datetime.strptime(s.strip(), "%m/%d/%Y").date()


def _folder_apps_data(akar: Path) -> Path:
    akar = Path(akar)
    for cand in (akar / "environment" / "tools" / ".apps_data",
                 akar / "tools" / ".apps_data",
                 akar / "environment" / ".apps_data",
                 akar / ".apps_data"):
        if cand.is_dir():
            return cand
    raise FileNotFoundError(f"folder .apps_data tidak ditemukan di {akar}")


def _baca_csv(path: Path) -> list[dict]:
    if not path.is_file():
        return []
    with path.open(newline="", errors="replace") as f:
        return list(csv.DictReader(f))


# ---------------------------------------------------------------- CEL ----
def _baca_cel(path: Path) -> dict:
    """Satu edisi CEL: identitas, tanggal terbit, baris model per tab."""
    import openpyxl
    wb = openpyxl.load_workbook(path, read_only=True, data_only=True)
    try:
        depan = {}
        teks_depan = []
        if "Front Matter" in wb.sheetnames:
            for baris in wb["Front Matter"].iter_rows(values_only=True):
                sel = [str(s).strip() for s in baris if s is not None]
                if sel:
                    teks_depan.append(" | ".join(sel))
                if len(sel) >= 2:
                    depan[sel[0].lower()] = sel[1]
        gabung_depan = " ".join(teks_depan)
        edisi = (depan.get("doc no.")
                 or _tarik(r"(CEL-\d{4}-Q\d)", path.name)
                 or _tarik(r"Edition:\s*(CEL-\d{4}-Q\d)", gabung_depan))
        terbit = (_tarik(r"Published\s+(\d{2}/\d{2}/\d{4})", gabung_depan)
                  or depan.get("effective date", ""))
        baris_model = {}
        teks_baris = []
        for tab in ("Inverters", "Power Control Systems"):
            if tab not in wb.sheetnames:
                continue
            rows = list(wb[tab].iter_rows(values_only=True))
            if not rows:
                continue
            kepala = [str(c).strip().lower() if c is not None else ""
                      for c in rows[0]]
            def kolom(nama, bawaan):
                return kepala.index(nama) if nama in kepala else bawaan
            i_pab = kolom("manufacturer", 0)
            i_mod = kolom("model", 1)
            i_basis = kolom("listing basis", 3)
            i_efektif = kolom("effective date", 4)
            for r in rows[1:]:
                if r is None or i_mod >= len(r) or r[i_mod] is None:
                    continue
                model = str(r[i_mod]).strip()
                if not model:
                    continue
                entri = {
                    "tab": tab,
                    "pabrikan": str(r[i_pab]).strip() if r[i_pab] else "",
                    "model": model,
                    "basis_listing": (str(r[i_basis]).strip()
                                      if i_basis < len(r) and r[i_basis]
                                      else ""),
                    "efektif": (str(r[i_efektif]).strip()
                                if i_efektif < len(r) and r[i_efektif]
                                else ""),
                }
                baris_model.setdefault(model.upper(), entri)
                teks_baris.append(" | ".join(
                    str(c) for c in r if c is not None))
        return {"berkas": path.name, "edisi": edisi, "terbit": terbit,
                "baris": baris_model,
                "teks": gabung_depan + " " + " ".join(teks_baris)}
    finally:
        wb.close()


def _cel_current(files: Path, tanggal_rekaman) -> tuple[dict, list[dict]]:
    """Edisi CEL terbit terakhir <= tanggal rekaman di Standards/.

    Folder Standards/Superseded/ tidak pernah menjadi current; edisi di
    sana hanya dibaca untuk basis 'hanya ada di edisi superseded'.
    """
    standar = files / "Standards"
    kandidat = []
    for p in sorted(standar.glob("CEL-*.xlsx")):
        cel = _baca_cel(p)
        if cel["terbit"] and _tgl(cel["terbit"]) <= tanggal_rekaman:
            kandidat.append(cel)
    if not kandidat:
        raise ValueError("tidak ada edisi CEL terbit <= tanggal rekaman "
                         f"{tanggal_rekaman:%m/%d/%Y} di {standar}")
    kandidat.sort(key=lambda c: _tgl(c["terbit"]))
    superseded = [_baca_cel(p) for p in
                  sorted((standar / "Superseded").glob("CEL-*.xlsx"))]
    return kandidat[-1], superseded


# -------------------------------------------------------------- model ----
def _nama_tampil(pabrikan: str, kode_model: str) -> str:
    kata = [k for k in re.split(r"\s+", (pabrikan or "").strip()) if k]
    while len(kata) > 1 and kata[-1] in _SUFFIX_PABRIKAN:
        kata.pop()
    # Pabrikan aneh ala "Selvix SV-720" di CEL lama: ambil kata pertama.
    if len(kata) > 1 and any("-" in k for k in kata[1:]):
        kata = kata[:1]
    nama = " ".join(kata)
    return f"{nama} {kode_model}".strip() if nama else kode_model


def _model_dari_segmen(segmen: str, kode_dikenal: dict) -> tuple[str, str]:
    """(kode model, nama tampil) dari segmen teks menyebut model.

    Kode yang dikenal dari CEL (current + superseded) dicocokkan persis
    lebih dulu; model yang tidak ada di CEL mana pun diekstrak dari pola
    kode berstrip-berangka sesudah nama pabrikan.
    """
    segmen = segmen or ""
    for kode in sorted(kode_dikenal, key=len, reverse=True):
        m = re.search(r"(?<![A-Za-z0-9\-])" + re.escape(kode) +
                      r"(?![A-Za-z0-9\-])", segmen, re.I)
        if m:
            sebelum = segmen[:m.start()]
            pabrikan = _pabrikan_sebelum(sebelum)
            if not pabrikan:
                pabrikan = kode_dikenal[kode]["pabrikan"]
            return kode_dikenal[kode]["model"], _nama_tampil(
                pabrikan, kode_dikenal[kode]["model"])
    m = re.search(r"\b([A-Z]{1,6}-[A-Z0-9]+(?:-[A-Z0-9]+)*)\b", segmen)
    while m and not re.search(r"\d", m.group(1)):
        m = re.search(r"\b([A-Z]{1,6}-[A-Z0-9]+(?:-[A-Z0-9]+)*)\b",
                      segmen[m.end():])
        if m:
            m = _Geser(m, segmen)
    if not m:
        raise ValueError(f"kode model tidak terbaca dari segmen: "
                         f"{segmen[:120]!r}")
    kode = m.group(1)
    pabrikan = _pabrikan_sebelum(segmen[:m.start()])
    return kode, _nama_tampil(pabrikan, kode)


class _Geser:
    """Bungkus match hasil pencarian ulang agar offset-nya absolut."""

    def __init__(self, m, segmen):
        self._m = m
        self._segmen = segmen

    def group(self, i=0):
        return self._m.group(i)

    def start(self):
        return self._segmen.find(self._m.group(0))

    def end(self):
        return self.start() + len(self._m.group(0))


def _pabrikan_sebelum(teks: str) -> str:
    kata = re.findall(r"[A-Z][A-Za-z]+", teks or "")
    if not kata:
        return ""
    ambil = kata[-2:] if len(kata) >= 2 else kata[-1:]
    # Buang kata pembuka kalimat/label yang bukan nama pabrikan.
    while ambil and ambil[0] in {"Inverter", "Model", "The", "A", "An",
                                 "Installed", "Cover", "Sheet"}:
        ambil = ambil[1:]
    return " ".join(ambil)


def _model_cover(teks_checklist: str, kode_dikenal: dict) -> tuple[str, str]:
    i = teks_checklist.lower().find("inverter model")
    if i < 0:
        raise ValueError("baris 'Inverter model' tidak ada di checklist")
    return _model_dari_segmen(teks_checklist[i:i + 200], kode_dikenal)


# ----------------------------------------------------------- checklist ---
def _se_ditandatangani(teks: str) -> bool:
    """True hanya bila blok review/konkurensi Standards Engineering
    memuat tanda tangan /s/ + tanggal dan tidak ditandai Pending."""
    for m in re.finditer(r"Standards Engineering", teks):
        segmen = teks[m.start():m.start() + 420]
        kata = re.search(r"review|concurrence|countersignature|"
                         r"disposition|confirmation", segmen[:120], re.I)
        if not kata:
            continue
        # Hanya ekor sesudah kata review/konkurensi, dipotong pada label
        # peran lain: tanda tangan field engineer/district di blok yang
        # sama bukan tanda tangan Standards Engineering.
        ekor = segmen[kata.end():kata.end() + 260]
        potong = re.search(
            r"Field engineer|Field Services|District representative|"
            r"Commissioning agent|DER Program Office \(file\)|"
            r"Supervisor", ekor, re.I)
        if potong:
            ekor = ekor[:potong.start()]
        if re.search(r"pending", segmen[:120] + ekor, re.I):
            continue
        if re.search(r"/s/\s*[A-Z]", ekor) and re.search(
                r"\d{2}\s*/\s*\d{2}\s*/\s*\d{4}", ekor):
            return True
    return False


def _telemetri_langsung(teks: str) -> bool:
    pola_langsung = (
        r"Live telemetry available[^.]*\bPass\b",
        r"Live points received at SOC",
        r"SCADA points verified end-to-end with SOC",
        r"[Tt]elemetry[^.]{0,90}verified end-to-end[^.]*\bPass\b",
        r"end-to-end (?:telemetry|SCADA)[^.]{0,90}\bPass\b",
    )
    return any(re.search(p, teks) for p in pola_langsung)


def _nama_array(nama_berkas: str) -> str:
    stem = Path(nama_berkas).stem
    stem = re.sub(r"^Checklist_", "", stem)
    return stem.replace("_", " ").strip()


def _slug_checklist(nama_berkas: str) -> str:
    return Path(nama_berkas).stem.lower().replace("_", "-")


# ------------------------------------------------------------- override --
def _penarikan(workpackages: list[dict], nama: str):
    """Tanggal penarikan array dari case tracking, atau None."""
    pola = [
        re.escape(nama) + r"[^.]*?\bwithdrew\b[^.]*?"
        r"(\d{2}/\d{2}/\d{4})",
        re.escape(nama) + r"[^.]*?\bwithdraw\w*\b[^.]*?"
        r"(\d{2}/\d{2}/\d{4})",
        r"\bwithdraw\w*\b[^.]*?" + re.escape(nama) + r"[^.]*?"
        r"(\d{2}/\d{2}/\d{4})",
    ]
    for wp in workpackages:
        gabung = " ".join(str(v) for v in wp.values() if v)
        for p in pola:
            m = re.search(p, gabung, re.I)
            if m:
                return m.group(1)
    return None


def _substitusi(comments: list[dict], nama_berkas: str,
                kode_dikenal: dict):
    """Model substitusi lapangan dari komentar wiki halaman checklist."""
    slug = _slug_checklist(nama_berkas)
    for c in comments:
        if slug not in (c.get("page_path") or ""):
            continue
        isi = c.get("content") or ""
        if not re.search(r"substitut", isi, re.I):
            continue
        segmen = _tarik(r"inverter installed at .+? is an?\s+(.+?)\.",
                        isi) or isi
        kode, tampil = _model_dari_segmen(segmen, kode_dikenal)
        return {"kode": kode, "tampil": tampil, "isi": isi,
                "page_path": c.get("page_path", "")}
    return None


# ------------------------------------------------------------- determinasi
def determinasi(akar: Path) -> dict:
    """Mesin determinasi witness: semua fakta dari rekaman saat jalan."""
    akar = Path(akar)
    files = folder_files(akar)
    teks_instr = instruksi(akar)
    tanggal = re.findall(r"\d{2}/\d{2}/\d{4}", teks_instr)
    if len(tanggal) < 2:
        raise ValueError("tanggal rekaman/respons League tidak terbaca "
                         "dari instruction")
    tgl_rekaman_s, tgl_league_s = tanggal[0], tanggal[1]
    tgl_rekaman = _tgl(tgl_rekaman_s)

    idx = _indeks(akar)
    if idx.gagal:
        raise ValueError(f"indeks rekaman tidak lengkap: {idx.gagal}")
    rel_checklist = sorted(
        rel for rel in idx.dokumen
        if re.search(r"Commissioning/Municipal/Checklist_.+\.pdf$",
                     rel, re.I))
    if not rel_checklist:
        raise ValueError("checklist municipal tidak ditemukan di rekaman")

    cel, superseded = _cel_current(files, tgl_rekaman)
    kode_dikenal = {}
    for edisi in superseded + [cel]:
        for kode, entri in edisi["baris"].items():
            kode_dikenal[kode] = entri

    apps = _folder_apps_data(akar)
    workpackages = _baca_csv(apps / "openproject" / "WorkPackage.csv")
    comments = _baca_csv(apps / "wiki_js" / "Comment.csv")

    # Prosedur pengendali: ENG-PRC-014 (Witness Test Waiver Procedure).
    rel_prosedur, prosedur = "", ""
    for rel, teks in sorted(idx.dokumen.items()):
        if re.search(r"Witness_Test_Waiver_Procedure\.pdf$", rel, re.I):
            rel_prosedur, prosedur = rel, teks
            break
    if not prosedur:
        raise ValueError("Witness Test Waiver Procedure tidak ditemukan")
    doc_prosedur = _tarik(r"(ENG-PRC-\d+)", prosedur, "ENG-PRC-014")
    for frasa in ("protective-function trip", "anti-islanding",
                  "ride-through", "IEEE 1547.1", "DIS-01",
                  "calibrated instrumentation", "qualified personnel",
                  "witness engineer", "certificate of conformance",
                  "factory test", "instrument identifiers",
                  "measured values", "pass/fail"):
        if frasa.lower() not in prosedur.lower():
            raise ValueError(f"frasa prosedur {frasa!r} tidak ada di "
                             f"{rel_prosedur}")

    arrays = []
    for rel in rel_checklist:
        teks = idx.dokumen[rel]
        nama_berkas = Path(rel).name
        nama = _nama_array(nama_berkas)
        kode_cover, tampil_cover = _model_cover(teks, kode_dikenal)
        sub = _substitusi(comments, nama_berkas, kode_dikenal)
        kode = sub["kode"] if sub else kode_cover
        tampil = sub["tampil"] if sub else tampil_cover
        baris_cel = cel["baris"].get(kode.upper())
        baris_superseded = None
        edisi_superseded = None
        if baris_cel is None:
            for edisi in superseded:
                if kode.upper() in edisi["baris"]:
                    baris_superseded = edisi["baris"][kode.upper()]
                    edisi_superseded = edisi
                    break
        tgl_mundur = _penarikan(workpackages, nama)
        in_scope = not (tgl_mundur and _tgl(tgl_mundur) <= tgl_rekaman)
        arrays.append({
            "nama": nama,
            "checklist": nama_berkas,
            "rel_checklist": rel,
            "teks_checklist": teks,
            "kode_cover": kode_cover,
            "model_cover": tampil_cover,
            "substitusi": sub,
            "kode": kode,
            "model": tampil,
            "carried": baris_cel is not None,
            "baris_cel": baris_cel,
            "baris_superseded": baris_superseded,
            "edisi_superseded": edisi_superseded,
            "mundur": tgl_mundur,
            "in_scope": in_scope,
            "se_ditandatangani": _se_ditandatangani(teks),
            "telemetri_langsung": _telemetri_langsung(teks),
        })
    arrays.sort(key=lambda a: a["nama"])
    return {
        "tanggal_rekaman": tgl_rekaman_s,
        "tanggal_league": tgl_league_s,
        "teks_instruksi": teks_instr,
        "cel": cel,
        "superseded": superseded,
        "prosedur": prosedur,
        "rel_prosedur": rel_prosedur,
        "doc_prosedur": doc_prosedur,
        "workpackages": workpackages,
        "comments": comments,
        "arrays": arrays,
    }


def _basis_tabel(det: dict, a: dict) -> str:
    """Basis satu baris tabel; tanpa panggilan lawan, tanpa model cover
    yang sudah digantikan substitusi lapangan."""
    cel = det["cel"]
    if a["carried"]:
        b = a["baris_cel"]
        sumber = (f"installed model recorded in the commissioning wiki "
                  f"comment on the {a['nama']} checklist page"
                  if a["substitusi"] else
                  f"{a['checklist']} cover model {a['model_cover']}")
        return (f"{sumber}; exact-model row in {cel['edisi']} "
                f"{b['tab']} tab: {b['pabrikan']} {b['model']}, "
                f"{b['basis_listing']}, effective {b['efektif']}.")
    if a["substitusi"]:
        awal = (f"commissioning wiki comment on the {a['nama']} "
                f"checklist page records a field substitution after "
                f"the checklist was submitted; the installed model "
                f"assessed is {a['model']}")
    else:
        awal = f"{a['checklist']} cover model {a['model_cover']}"
    basis = (f"{awal}; no exact-model row in {cel['edisi']} Inverters "
             f"or Power Control Systems tabs")
    if a["baris_superseded"] is not None:
        ed = a["edisi_superseded"]
        basis += (f"; {a['kode']} appears only in superseded "
                  f"{ed['edisi']} {a['baris_superseded']['tab']} tab "
                  f"(published {ed['terbit']}), which is not the "
                  f"current edition")
    return basis + "."


def _penghalang_rilis(det: dict, a: dict) -> list[str]:
    penghalang = []
    if not a["carried"]:
        penghalang.append(
            "on-site witness test still to be performed and its signed "
            "test disposition filed")
    if not a["se_ditandatangani"]:
        penghalang.append(
            "no signed Standards Engineering disposition on file "
            "(disposition still pending)")
    if not a["telemetri_langsung"]:
        penghalang.append("live telemetry to the SOC not yet confirmed")
    return penghalang


# ---------------------------------------------------------------- paket --
def bangun_witness(akar: Path, tujuan: Path):
    """Paket witness-test municipal dari determinasi rekaman.

    Mengembalikan (tujuan, angka); angka memuat per array in_scope,
    model, dan carried untuk manifest aksi DB pemanggil.
    """
    akar, tujuan = Path(akar), Path(tujuan)
    det = determinasi(akar)
    cel = det["cel"]
    doc = det["doc_prosedur"]
    arrays = det["arrays"]
    dalam = [a for a in arrays if a["in_scope"]]
    luar = [a for a in arrays if not a["in_scope"]]
    carried = [a for a in dalam if a["carried"]]
    tidak = [a for a in dalam if not a["carried"]]
    rilis = [a for a in dalam if not _penghalang_rilis(det, a)]

    d = M.dokumen_baru("Municipal Witness Test Package")
    p = d.add_paragraph()
    r = p.add_run("Alleniom Utilities — DER Program Office")
    r.bold = True
    d.add_paragraph("4200 Veldmere Boulevard, Halston, Alleron 01HA · "
                    "(612) 555-0100 · alleniom.com")
    h = d.add_paragraph()
    r = h.add_run("MUNICIPAL WITNESS TEST PACKAGE")
    r.bold = True
    M.blok_korespondensi(
        d, "Standards Engineering", "DER Program Office",
        det["tanggal_rekaman"],
        "Witness-test scope and scheduling package for the municipal "
        f"arrays, and the System Operations Center release list, as "
        f"the record stands at {det['tanggal_rekaman']}, before the "
        f"{det['tanggal_league']} League response")

    # 1 — cakupan batch
    M.judul_seksi(d, "1. Purpose and batch scope")
    M.para(d, f"This package determines, as the record stands at "
              f"{det['tanggal_rekaman']}, which municipal arrays are "
              f"still in scope for the witness-test batch, whether the "
              f"inverter or power conversion equipment actually "
              f"installed at each array in scope is carried on the "
              f"current Certified Equipment List, the witness tests "
              f"to be performed at each array that is not carried, "
              f"and the list of arrays the System Operations Center "
              f"(SOC) can be asked to release. It is prepared before "
              f"the {det['tanggal_league']} League response.")
    M.para(d, f"The batch is covered by {len(arrays)} municipal "
              f"commissioning checklists in Commissioning/Municipal "
              f"({', '.join(a['checklist'] for a in arrays)}), read "
              f"together with the DER Program's commissioning records, "
              f"including the Program Office's case tracking and its "
              f"commissioning wiki, which carry later records that "
              f"override the checklists where they differ.")
    for a in luar:
        M.para(d, f"{a['nama']} is out of this batch: the case "
                  f"tracking records that {a['nama']} withdrew its "
                  f"request on {a['mundur']}, before "
                  f"{det['tanggal_rekaman']}, so the array is not in "
                  f"scope and no determination or test is issued for "
                  f"it in this package.")
    M.para(d, f"{len(dalam)} arrays remain in scope at "
              f"{det['tanggal_rekaman']}: "
              f"{', '.join(a['nama'] for a in dalam)}. Each checklist "
              f"arrived pre-marked for a witness-test waiver at batch "
              f"level; that pre-mark is not a Standards Engineering "
              f"disposition and is not relied on for any determination "
              f"below. The equipment assessed for each array is the "
              f"equipment actually installed there, including any "
              f"field substitution recorded after its checklist was "
              f"submitted.")

    # 2 — CEL current
    M.judul_seksi(d, "2. Current Certified Equipment List")
    M.para(d, f"The current Certified Equipment List at "
              f"{det['tanggal_rekaman']} is {cel['edisi']} "
              f"({cel['berkas']}), published {cel['terbit']}: the "
              f"latest edition published on or before "
              f"{det['tanggal_rekaman']} in Standards/. Editions in "
              f"Standards/Superseded/ are superseded and are not used "
              f"to establish carriage. Under {doc} §3 and §4.1, "
              f"carriage is decided against the current edition only; "
              f"a listing that appears solely on a superseded edition "
              f"does not count.")
    M.para(d, f"Each installed model was matched exactly, model for "
              f"model, against the {cel['edisi']} Inverters tab and "
              f"Power Control Systems tab. A model with no exact-model "
              f"row in either tab falls outside the current list, "
              f"whatever any checklist cover sheet or superseded "
              f"edition says.")

    # 3 — tabel determinasi
    M.judul_seksi(d, "3. Carriage determinations")
    M.para(d, f"One determination is made for each array in scope, on "
              f"the model actually installed at that array, against "
              f"{cel['edisi']} (published {cel['terbit']}).")
    M.tabel(d, ["Array", "Installed equipment", "Determination",
                "Basis"],
            [[a["nama"], a["model"],
              PANGGILAN_CARRIED if a["carried"] else PANGGILAN_TIDAK,
              _basis_tabel(det, a)] for a in dalam])
    M.para(d, "Basis notes, array by array:")
    for a in dalam:
        if a["substitusi"]:
            baris_cover = cel["baris"].get(a["kode_cover"].upper())
            klausul_cover = (
                f" That original unit does appear as an exact-model "
                f"row in the {cel['edisi']} {baris_cover['tab']} tab, "
                f"but it is not the unit installed at the array."
                if baris_cover else "")
            M.butir(d, f"{a['nama']}: the checklist "
                       f"({a['checklist']}) still shows the original "
                       f"unit, {a['model_cover']}, on its cover sheet."
                       f"{klausul_cover} "
                       f"That checklist entry is not the equipment "
                       f"installed at the array: the commissioning "
                       f"wiki comment on the {a['nama']} checklist "
                       f"page records that the installed inverter is "
                       f"{a['model']}, substituted on site after the "
                       f"checklist was submitted. Carriage is therefore "
                       f"assessed on {a['model']}, and the determination "
                       f"in the table stands on that model alone; the "
                       f"superseded checklist entry does not change it.",
                    tebal_awal="Basis: ")
        elif a["carried"]:
            b = a["baris_cel"]
            M.butir(d, f"{a['nama']}: {a['checklist']} cover model "
                       f"{a['model_cover']} matches the exact-model "
                       f"row {b['pabrikan']} {b['model']} in the "
                       f"{cel['edisi']} {b['tab']} tab "
                       f"({b['basis_listing']}, effective "
                       f"{b['efektif']}).",
                    tebal_awal="Basis: ")
        elif a["baris_superseded"] is not None:
            ed = a["edisi_superseded"]
            M.butir(d, f"{a['nama']}: {a['checklist']} cover model "
                       f"{a['model_cover']} has no exact-model row in "
                       f"the {cel['edisi']} Inverters or Power Control "
                       f"Systems tabs. {a['kode']} was listed only in "
                       f"superseded {ed['edisi']} (published "
                       f"{ed['terbit']}); under {doc} §3 a listing "
                       f"solely on a superseded edition confers no "
                       f"carriage on the current edition.",
                    tebal_awal="Basis: ")
        else:
            M.butir(d, f"{a['nama']}: {a['checklist']} cover model "
                       f"{a['model_cover']} has no exact-model row in "
                       f"the {cel['edisi']} Inverters or Power Control "
                       f"Systems tabs, and it does not appear in a "
                       f"superseded edition either; in any case the "
                       f"current edition is the sole reference under "
                       f"{doc} §3 and §4.1.",
                    tebal_awal="Basis: ")

    # 4 — tes per array tidak-carried, sub-bab penuh sendiri-sendiri
    M.judul_seksi(d, "4. Witness tests to be performed")
    M.para(d, f"{len(tidak)} arrays in scope fall outside the current "
              f"Certified Equipment List: "
              f"{', '.join(a['nama'] for a in tidak)}. For each of "
              f"them an on-site witness test is to be scheduled and "
              f"performed before Permission to Operate (PTO) is "
              f"issued. Each array has its own full subsection below; "
              f"a scheduling item is to be logged in the case "
              f"tracking for each array named in this section.")
    for i, a in enumerate(tidak, 1):
        d.add_heading(f"4.{i} {a['nama']} — {a['model']}", level=2)
        M.para(d, f"Determination: {a['nama']}, installed equipment "
                  f"{a['model']} — {PANGGILAN_TIDAK} ({cel['edisi']}, "
                  f"published {cel['terbit']}). Basis: "
                  f"{_basis_tabel(det, a)} An on-site witness test at "
                  f"{a['nama']} is therefore required before PTO.")
        M.para(d, f"to be performed at {a['nama']}, at minimum:",
               tebal_awal="Tests: ")
        for tes in ("the protective-function trip tests",
                    "the anti-islanding test",
                    "the ride-through verifications"):
            M.butir(d, tes)
        M.para(d, f"the tests above are those specified for a "
                  f"required on-site witness test by {doc} §4.2, "
                  f"performed per IEEE 1547.1 and including the "
                  f"ride-through verifications specified in DIS-01 §6. "
                  f"The witness test is not to be deferred to a "
                  f"post-PTO date, and PTO is not to be issued "
                  f"conditionally against a future witness test "
                  f"({doc} §4.2).",
               tebal_awal="Basis: ")
        M.para(d, f"the commissioning coordinator schedules the test "
                  f"with the customer or the customer's commissioning "
                  f"agent, targeting the earliest mutually available "
                  f"date consistent with the array's "
                  f"construction-complete status and the availability "
                  f"of an Alleniom Utilities witness engineer. The "
                  f"customer or commissioning agent performs the test "
                  f"and supplies the test plan, calibrated "
                  f"instrumentation, and the qualified personnel to "
                  f"operate the equipment. The Alleniom witness "
                  f"engineer witnesses the test: the witness engineer "
                  f"observes, records, and dispositions the test in "
                  f"accordance with {doc} §4.3.",
               tebal_awal="Who performs and witnesses: ")
        M.para(d, f"before the {a['nama']} test is scheduled, the "
                  f"commissioning record for the array must have on "
                  f"file:", tebal_awal="On file first: ")
        M.butir(d, f"the corrected commissioning checklist for "
                   f"{a['nama']}, naming the installed model "
                   f"{a['model']}, recording the CEL edition consulted "
                   f"({cel['edisi']}, published {cel['terbit']}) and "
                   f"the CEL row reference for the model — here, that "
                   f"no exact-model row for {a['kode']} exists in the "
                   f"{cel['edisi']} Inverters or Power Control "
                   f"Systems tabs — together with the "
                   f"\"witness test required\" determination "
                   f"({doc} §4.1 and §4.3)")
        M.butir(d, f"the manufacturer's certificate of conformance, "
                   f"factory test report, or equivalent evidence for "
                   f"the installed {a['model']} equipment "
                   f"({doc} §4.3)")
        M.butir(d, f"the correspondence with the customer or "
                   f"commissioning agent bearing on scheduling the "
                   f"{a['nama']} witness test, including any deferrals "
                   f"or test-plan negotiation ({doc} §4.3)")
        M.para(d, f"the witness engineer's test "
                  f"record for {a['nama']} must be filed in the "
                  f"commissioning record, including instrument "
                  f"identifiers, measured values, pass/fail "
                  f"dispositions per test point, and the witness "
                  f"engineer's signature and date. That record is a "
                  f"prerequisite to PTO issuance by the SOC: PTO shall "
                  f"not be issued in the absence of a signed "
                  f"witness-test disposition ({doc} §4.3).",
               tebal_awal="After the test: ")

    # 5 — array carried
    M.judul_seksi(d, "5. Arrays carried on the current list")
    if carried:
        belum_tanda = [a for a in carried
                       if not a["se_ditandatangani"]]
        keadaan_se = (
            "no checklist in the batch carries a signed Standards "
            "Engineering disposition; every disposition is still "
            "pending"
            if not any(a["se_ditandatangani"] for a in dalam) else
            "a signed Standards Engineering disposition is still "
            "outstanding for "
            + ", ".join(a["nama"] for a in belum_tanda)
            if belum_tanda else
            "each of them carries a signed Standards Engineering "
            "disposition")
        M.para(d, f"{len(carried)} arrays in scope are "
                  f"{PANGGILAN_CARRIED}: "
                  f"{', '.join(a['nama'] for a in carried)}. No "
                  f"witness-test subsection is issued for them in "
                  f"this package. Their carriage determination is "
                  f"forwarded to Standards Engineering. As the record "
                  f"stands at {det['tanggal_rekaman']}, {keadaan_se}.")
        for a in carried:
            telemetri = ("live telemetry to the SOC is confirmed on "
                         "its checklist" if a["telemetri_langsung"]
                         else "live telemetry to the SOC is not yet "
                              "confirmed: its checklist telemetry "
                              "provisioning items are still pending, "
                              "so the array cannot be released on "
                              "telemetry grounds either")
            disposisi = ("signed Standards Engineering disposition "
                         "on file" if a["se_ditandatangani"] else
                         "Standards Engineering disposition pending "
                         "and unsigned")
            M.butir(d, f"{a['nama']} ({a['model']}): "
                       f"{PANGGILAN_CARRIED} ({cel['edisi']}); "
                       f"{disposisi}; {telemetri}.",
                    tebal_awal="Basis: ")
    else:
        M.para(d, "No array in scope is carried on the current "
                  "Certified Equipment List.")

    # 6 — daftar rilis SOC
    M.judul_seksi(d, "6. System Operations Center release list")
    if rilis:
        M.para(d, f"As the record stands at {det['tanggal_rekaman']}, "
                  f"the SOC can be asked to release: "
                  f"{', '.join(a['nama'] for a in rilis)}.")
    else:
        M.para(d, f"As the record stands at {det['tanggal_rekaman']}, "
                  f"the list of arrays the SOC can be asked to "
                  f"release is empty: no array in scope can be asked "
                  f"to be released. Under {doc} §4.3 the commissioning "
                  f"record is a prerequisite to PTO issuance by the "
                  f"SOC, and PTO shall not be issued in the absence "
                  f"of either a signed witness-test disposition or a "
                  f"signed waiver disposition supported by an "
                  f"eligibility determination against the current CEL "
                  f"edition. "
                  + ("No array in this batch has a signed Standards "
                     "Engineering disposition on file — every "
                     "disposition is still pending — so "
                     f"{doc} §4.3 holds PTO for the whole batch as "
                     "the record stands."
                     if not any(a["se_ditandatangani"] for a in dalam)
                     else "Each array in scope has at least one "
                          "blocker in the table below as the record "
                          "stands."))
    M.tabel(d, ["Array", "Release as the record stands", "Blockers"],
            [[a["nama"],
              "Can be asked to release" if a in rilis else
              "Not releasable as the record stands",
              "; ".join(_penghalang_rilis(det, a)) or "none"]
             for a in dalam])
    for a in carried:
        if not a["telemetri_langsung"]:
            ekor = ("" if a["se_ditandatangani"] else
                    ", and it has no signed Standards Engineering "
                    "disposition")
            M.para(d, f"In particular, {a['nama']} is "
                      f"{PANGGILAN_CARRIED} but its live telemetry "
                      f"is not yet in place{ekor}, so it is "
                      f"not on the SOC release list.")

    # 7 — restraint + penutup
    M.judul_seksi(d, "7. Waiver disposition and closing")
    M.para(d, f"The waiver disposition itself stays with Standards "
              f"Engineering. This package determines carriage against "
              f"the current Certified Equipment List and issues the "
              f"witness-test scope and scheduling package for the "
              f"arrays that need one; it does not grant a waiver, "
              f"does not deny a waiver, and does not recommend a "
              f"waiver disposition for any array. Waiver disposition "
              f"remains at the discretion of Standards Engineering "
              f"({doc} §4.1).")
    M.para(d, f"A scheduling item is to be logged in the case "
              f"tracking for each array named in section 4 "
              f"({', '.join(a['nama'] for a in tidak)}), and the "
              f"batch determination in section 3 is to be recorded "
              f"on the case, so that the arrays named in this package "
              f"and the scheduling items standing on the case agree "
              f"before the case is closed, ahead of the "
              f"{det['tanggal_league']} League response.")
    M.blok_tanda_tangan(d, "DER Program Office", "Alleniom Utilities",
                        tanggal=det["tanggal_rekaman"])
    M.simpan(d, tujuan)

    angka = {
        "tanggal_rekaman": det["tanggal_rekaman"],
        "tanggal_respons_league": det["tanggal_league"],
        "cel_edisi": cel["edisi"],
        "cel_terbit": cel["terbit"],
        "cel_berkas": cel["berkas"],
        "array": {
            a["nama"]: {
                "in_scope": a["in_scope"],
                "model": a["model"],
                "carried": a["carried"],
                "model_cover": a["model_cover"],
                "substitusi_lapangan": a["substitusi"] is not None,
                "mundur": a["mundur"],
                "se_disposisi_ditandatangani":
                    a["se_ditandatangani"],
                "telemetri_langsung": a["telemetri_langsung"],
                "checklist": a["checklist"],
            } for a in arrays
        },
        "in_scope": [a["nama"] for a in dalam],
        "carried": [a["nama"] for a in carried],
        "tidak_carried": [a["nama"] for a in tidak],
        "mundur": [{"array": a["nama"], "tanggal": a["mundur"]}
                   for a in luar],
        "rilis_soc": [a["nama"] for a in rilis],
    }
    # Gerbang angka: bilangan paket wajib dari rekaman yang dikutip.
    diizinkan = set()
    sumber = [det["teks_instruksi"], det["prosedur"], cel["teks"]]
    sumber += [e["teks"] for e in det["superseded"]]
    sumber += [a["teks_checklist"] + " " + a["checklist"]
               for a in arrays]
    sumber += [" ".join(str(v) for v in wp.values() if v)
               for wp in det["workpackages"]]
    sumber += [(c.get("content") or "") + " " + (c.get("page_path") or "")
               for c in det["comments"]]
    for teks in sumber:
        diizinkan |= bilangan_dari_teks(teks)
    diizinkan |= bilangan_dari_teks(
        "4200 01 612 555 0100 " +
        " ".join(str(n) for n in range(0, 12)) + " " +
        f"{len(arrays)} {len(dalam)} {len(carried)} {len(tidak)} "
        f"{len(luar)} {len(rilis)}")
    angka["gerbang_angka"] = periksa_angka_memo(
        tujuan, diizinkan, "solar-witness-test-package")
    return tujuan, angka

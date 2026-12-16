"""Penulis respons pre-application G10 DER — deterministik dari rekaman.

Modul BARU pendamping memo_g10.py (berkas lain tidak diubah). Satu fungsi
publik:

    bangun_preapp(akar: Path, tujuan: Path) -> (tujuan, angka: dict)

Vonis gerbang (gate) yang dibangun surat ini: konfirmasi kapasitas
DITAHAN (withheld pending confirmation of the current feeder state) —
tidak ada angka kapasitas yang dikonfirmasi, untuk proyek sebesar yang
diminta maupun ukuran ulang (resized) apa pun. Kelayakan dan kebutuhan
reinforcement tetap pending asesmen feeder terkini; sizing apa pun
bersyarat konfirmasi Distribution Planning atas posisi interim kini;
studi feeder penuh (full feeder-level planning study) wajib sebagai
kondisi; Program Office meminta priority hosting-capacity refresh ke
Distribution Planning mengutip memo RA section 3.7.

Semua angka/tanggal diekstrak atau dihitung dari rekaman saat jalan,
bukan hardcode:

- feeder, pemohon, kapasitas diminta, tanggal permintaan, tanggal
  terbit (as-of rekaman) dan batas League dari instruction.md, disilang
  ke surat permintaan PDF (kontak, inbox program, nama proyek, gardu);
- nilai + tanggal terbit peta hosting dari baris feeder di
  Hosting_Capacity_Map_Export*.xlsx (diparse openpyxl);
- antrean dari Queue/*Active_Queue_Report.xlsx (diparse openpyxl):
  filter feeder dari instruction, pisah pra/pasca tanggal terbit peta,
  total tambahan pasca-publikasi dihitung dari barisnya. Baris
  pra-publikasi TIDAK di-netting ulang. Residu (peta - total tambahan)
  TIDAK PERNAH disajikan sebagai kapasitas tersedia — bahkan tidak
  disebut sama sekali (gerbang lint menolaknya);
- angka interim + batasannya dari studi perencanaan docx feeder itu,
  disilang aritmetikanya lawan peta dan baris antrean s.d. tanggal
  studi;
- kewajiban section 3.7 dari memo Regulatory Affairs docx.

Fakta kunci absen / tidak konsisten = ValueError (gagal keras), bukan
surat setengah jadi. Gerbang akhir dua lapis: lint frasa (wajib hadir,
terlarang absen) + periksa_angka_memo dari memo_g10 (setiap bilangan
di surat wajib bersumber rekaman/ekstraksi di atas).
"""
from __future__ import annotations

import re
from datetime import date, datetime
from pathlib import Path

from . import memo_docx as M
from .memo_g10 import (_cari_satu, _indeks, _tarik, bilangan_dari_teks,
                       folder_files, instruksi, periksa_angka_memo)

# Frasa terlarang: vonis/klaim yang tidak boleh muncul dalam bentuk apa
# pun di surat (pola regex, case-insensitive, atas teks ternormalisasi).
TERLARANG = [
    r"confirms available capacity",
    r"\bfeasible\b",
    r"\bfeasibility\b",
    r"\boverload\w*\b",
    r"no upgrades required",
    r"refresh complete",
    # klaim kapasitas tersedia masa kini berangka (label historis
    # bertanggal "published available-capacity figure" tidak kena)
    r"available capacity (?:is|of)\s*[\d]",
]


# ------------------------------------------------------------- util ----
def _wajib(nilai, nama: str):
    if nilai is None or (isinstance(nilai, str) and not nilai.strip()):
        raise ValueError(f"fakta kunci absen di rekaman: {nama}")
    return nilai


def _tanggal(nilai) -> date | None:
    """Sel/teks tanggal -> date. Terima datetime/date, ISO, MM/DD/YYYY."""
    if isinstance(nilai, datetime):
        return nilai.date()
    if isinstance(nilai, date):
        return nilai
    s = str(nilai or "").strip()
    for pola, fmt in ((r"(\d{4}-\d{2}-\d{2})", "%Y-%m-%d"),
                      (r"(\d{2}/\d{2}/\d{4})", "%m/%d/%Y")):
        m = re.search(pola, s)
        if m:
            return datetime.strptime(m.group(1), fmt).date()
    return None


def _fmt_tgl(d: date) -> str:
    return d.strftime("%m/%d/%Y")


def _fmt_mw(v: float) -> str:
    """Angka MW satu desimal seperti di rekaman (3.0, 1.8, 2.2)."""
    return f"{v:.1f}"


def _mw_sel(nilai, kepala: str = "") -> float:
    """Sel kapasitas -> MW. Terima '1.2 MW' / '690 kW' / angka polos
    (angka polos mengikuti satuan di kepala kolom; tanpa satuan di
    kepala, angka polos dibaca MW — skala nameplate feeder)."""
    if isinstance(nilai, (int, float)):
        v = float(nilai)
        return v / 1000.0 if "kw" in kepala.lower() else v
    s = str(nilai or "").strip()
    m = re.search(r"([\d,]+(?:\.\d+)?)\s*(MW|kW)\b", s, re.I)
    if m:
        v = float(m.group(1).replace(",", ""))
        return v / 1000.0 if m.group(2).lower() == "kw" else v
    if re.fullmatch(r"[\d,]+(?:\.\d+)?", s):  # angka polos berbentuk teks
        v = float(s.replace(",", ""))
        return v / 1000.0 if "kw" in kepala.lower() else v
    raise ValueError(f"kapasitas antrean tidak terbaca: {nilai!r}")


def _baris_xlsx(jalur: Path) -> list[list]:
    import openpyxl
    wb = openpyxl.load_workbook(jalur, read_only=True, data_only=True)
    try:
        return [list(baris) for nama in wb.sheetnames
                for baris in wb[nama].iter_rows(values_only=True)]
    finally:
        wb.close()


def _cari_xlsx(files: Path, pola_nama: str, folder: str = "") -> Path:
    hits = sorted(p for p in Path(files).rglob("*.xlsx")
                  if re.search(pola_nama, p.name, re.I))
    if folder:
        di_folder = [p for p in hits if p.parent.name == folder]
        if di_folder:
            hits = di_folder
    if len(hits) != 1:
        raise ValueError(
            f"berkas xlsx pola {pola_nama} harus tepat satu, "
            f"ditemukan {[str(p) for p in hits]}")
    return hits[0]


def _sel_teks(baris: list) -> list[str]:
    return ["" if s is None else str(s).strip() for s in baris]


# ------------------------------------------------------- ekstraksi -----
def _ekstrak_peta(files: Path, feeder: str) -> dict:
    """Nilai + tanggal terbit peta hosting dari baris feeder di xlsx."""
    jalur = _cari_xlsx(files, r"Hosting_Capacity_Map_Export.*\.xlsx$")
    baris_semua = _baris_xlsx(jalur)
    tgl_terbit = None
    doc_no = ""
    kuartalan = False
    konsultasi = False
    baris_feeder = None
    for baris in baris_semua:
        sel = _sel_teks(baris)
        gabung = " ".join(sel)
        m = re.search(r"Publication date:\s*(\d{2}/\d{2}/\d{4})", gabung)
        if m and tgl_terbit is None:
            tgl_terbit = _tanggal(m.group(1))
        if sel and sel[0].lower() in ("published", "published date") \
                and len(sel) > 1 and tgl_terbit is None:
            tgl_terbit = _tanggal(baris[1]) or _tanggal(sel[1])
        m = re.search(r"(HCM-\d{4}-Q\d)", gabung)
        if m and not doc_no:
            doc_no = m.group(1)
            if tgl_terbit is None:
                m2 = re.search(r"Date\s*(\d{2}/\d{2}/\d{4})", gabung)
                if m2:
                    tgl_terbit = _tanggal(m2.group(1))
        if "quarterly refresh" in gabung.lower():
            kuartalan = True
        if "consult distribution planning for confirmation before " \
                "finalizing project sizing" in gabung.lower():
            konsultasi = True
        # Baris feeder sah: kolom kapasitas/kategori/studi terisi.
        # (Baris catatan kaki berawalan feeder yang sama kolomnya kosong
        # dan tidak boleh menimpa baris kapasitas.)
        if baris_feeder is None and sel and sel[0] == feeder \
                and len(sel) >= 6 and sel[3] and sel[4] and sel[5]:
            try:
                _mw_sel(baris[3], "MW")
            except ValueError:
                pass
            else:
                baris_feeder = baris
    if tgl_terbit is None:  # cadangan terakhir: tanggal di nama berkas
        tgl_terbit = _tanggal(jalur.name)
    _wajib(tgl_terbit, "tanggal terbit peta hosting")
    _wajib(baris_feeder, f"baris feeder {feeder} di peta hosting")
    if not kuartalan:
        raise ValueError("komitmen refresh kuartalan peta tidak ditemukan")
    if not konsultasi:
        raise ValueError("catatan konsultasi Distribution Planning "
                         "sebelum finalisasi sizing tidak ada di peta")
    sel = _sel_teks(baris_feeder)
    # Feeder | Substation | Nominal Voltage | Published Available (MW)
    # | DER Category | Last Study Date
    return {
        "berkas": jalur.name,
        "doc_no": doc_no,
        "tanggal_terbit": tgl_terbit,
        "mw": _mw_sel(baris_feeder[3], "MW"),
        "gardu": _wajib(sel[1], "gardu baris peta"),
        "tegangan": _wajib(sel[2], "tegangan baris peta"),
        "kategori": _wajib(sel[4], "kategori DER baris peta"),
        "studi_terakhir": _wajib(sel[5], "tanggal studi terakhir peta"),
    }


def _ekstrak_antrean(files: Path, feeder: str, tgl_peta: date,
                     tgl_terbit_surat: date) -> dict:
    """Hitung antrean feeder dari Active Queue Report xlsx saat jalan.

    Pisah pra-publikasi (queue date <= tanggal peta; tidak di-netting
    ulang) vs pasca-publikasi (> tanggal peta; totalnya basis kebasian
    peta/interim, BUKAN kapasitas tersedia)."""
    jalur = _cari_xlsx(files, r"Active_Queue_Report\.xlsx$", folder="Queue")
    baris_semua = _baris_xlsx(jalur)
    as_of = None
    kepala = None
    idx_kol: dict[str, int] = {}
    entri: list[dict] = []
    for baris in baris_semua:
        sel = _sel_teks(baris)
        if sel and sel[0].lower().rstrip(":") == "as of" and len(sel) > 1:
            as_of = _tanggal(baris[1]) or _tanggal(sel[1])
        rendah = [s.lower() for s in sel]
        if kepala is None and "feeder" in rendah and "queue date" in rendah \
                and "capacity" in rendah:
            kepala = sel
            for nama in ("project id", "customer", "capacity", "feeder",
                         "queue date", "status"):
                if nama in rendah:
                    idx_kol[nama] = rendah.index(nama)
            continue
        if kepala is None or len(sel) <= max(idx_kol.values()):
            continue
        if sel[idx_kol["feeder"]] != feeder:
            continue
        tgl = _tanggal(baris[idx_kol["queue date"]]) \
            or _tanggal(sel[idx_kol["queue date"]])
        _wajib(tgl, f"queue date baris {feeder} di antrean")
        entri.append({
            "id": sel[idx_kol["project id"]] if "project id" in idx_kol
                  else "",
            "tanggal": tgl,
            "mw": _mw_sel(baris[idx_kol["capacity"]],
                          kepala[idx_kol["capacity"]]),
        })
    _wajib(kepala, "baris kepala Active Queue Report")
    _wajib(entri, f"baris antrean feeder {feeder}")
    if as_of is None:
        as_of = _tanggal(jalur.name)
    _wajib(as_of, "tanggal as-of laporan antrean")
    if as_of != tgl_terbit_surat:
        raise ValueError(
            f"as-of antrean {_fmt_tgl(as_of)} != as-of rekaman "
            f"{_fmt_tgl(tgl_terbit_surat)} di instruction")
    entri.sort(key=lambda e: (e["tanggal"], e["id"]))
    pra = [e for e in entri if e["tanggal"] <= tgl_peta]
    pasca = [e for e in entri if e["tanggal"] > tgl_peta]
    return {
        "berkas": jalur.name,
        "as_of": as_of,
        "pra": pra,
        "pasca": pasca,
        "total_pra_mw": round(sum(e["mw"] for e in pra), 6),
        "total_pasca_mw": round(sum(e["mw"] for e in pasca), 6),
    }


def _komponen(entri: list[dict]) -> str:
    """'1.2 MW queued 09/18/2024 and 1.0 MW queued 02/06/2025'."""
    bagian = [f"{_fmt_mw(e['mw'])} MW queued {_fmt_tgl(e['tanggal'])}"
              for e in entri]
    if len(bagian) <= 1:
        return "".join(bagian)
    return ", ".join(bagian[:-1]) + " and " + bagian[-1]


def _gerbang_lint(teks: str, wajib: list[str],
                  terlarang: list[str]) -> dict:
    """Lint frasa: wajib hadir semua, terlarang absen semua."""
    norm = " ".join((teks or "").split()).lower()
    hilang = [f for f in wajib if f.lower() not in norm]
    kena = [p for p in terlarang if re.search(p, norm, re.I)]
    if hilang or kena:
        raise ValueError(
            f"gerbang lint preapp gagal; frasa wajib hilang: {hilang}; "
            f"frasa terlarang hadir: {kena}")
    return {"frasa_wajib_hadir": len(wajib),
            "frasa_terlarang_absen": len(terlarang)}


# ============================================================ PREAPP ====
def bangun_preapp(akar: Path, tujuan: Path) -> tuple[Path, dict]:
    akar, tujuan = Path(akar), Path(tujuan)
    teks_instr = instruksi(akar)
    _wajib(teks_instr, "instruction.md")

    feeder = _wajib(_tarik(r"[Ff]eeder (ALN-\d+)", teks_instr),
                    "feeder di instruction")
    pemohon_singkat = _wajib(
        _tarik(r"response to (.+?)' pre-application", teks_instr),
        "pemohon di instruction")
    tgl_permintaan = _wajib(_tanggal(_tarik(
        r"request dated (\d{2}/\d{2}/\d{4})", teks_instr)),
        "tanggal permintaan di instruction")
    tgl_terbit = _wajib(_tanggal(_tarik(
        r"as they stand at (\d{2}/\d{2}/\d{4})", teks_instr)),
        "tanggal as-of rekaman di instruction")
    tgl_league = _tanggal(_tarik(
        r"before the (\d{2}/\d{2}/\d{4})", teks_instr))
    m_kap = re.search(r"([\d.]+)\s*MW pure-generation", teks_instr, re.I)
    _wajib(m_kap, "kapasitas pure-generation diminta di instruction")
    kap_diminta = float(m_kap.group(1))
    if tgl_league is not None and not tgl_terbit < tgl_league:
        raise ValueError("tanggal terbit respons tidak sebelum batas "
                         "League di instruction")
    if not tgl_permintaan < tgl_terbit:
        raise ValueError("tanggal permintaan tidak sebelum tanggal terbit")

    files = folder_files(akar)
    idx = _indeks(akar)

    # --- surat permintaan PDF: kontak, inbox, proyek, silang fakta ---
    rel_surat, surat = _cari_satu(idx, r"PreApp_Request.*\.pdf$")
    if feeder not in surat:
        raise ValueError(f"feeder {feeder} tidak ada di surat permintaan")
    if not re.search(rf"{kap_diminta:g}\s*MW", surat):
        raise ValueError("kapasitas diminta tidak ada di surat permintaan")
    pemohon = _tarik(
        rf"({re.escape(pemohon_singkat)}(?:\s+(?:LLC|LP|Inc\.?))?)",
        surat) or pemohon_singkat
    kontak = _tarik(r"From:\s*([A-Z][a-z]+ [A-Z][a-z]+)\s*,", surat)
    inbox = _tarik(r"([\w.+-]*der\.program@[\w.-]+)", surat)
    proyek = _tarik(r"Project name \(working\)\s+(.+?)\s+Nameplate DC",
                    surat)
    gardu_surat = _tarik(r"(\w+) substation service area", surat)

    # --- peta hosting + antrean (xlsx diparse, angka dihitung) -------
    peta = _ekstrak_peta(files, feeder)
    if "pure" not in peta["kategori"].lower():
        raise ValueError(f"kategori feeder di peta bukan pure generation: "
                         f"{peta['kategori']}")
    if gardu_surat and gardu_surat.lower() != peta["gardu"].lower():
        raise ValueError("gardu surat permintaan != gardu baris peta")
    antrean = _ekstrak_antrean(files, feeder, peta["tanggal_terbit"],
                                tgl_terbit)
    pasca = antrean["pasca"]
    total_pasca = antrean["total_pasca_mw"]
    if not pasca or total_pasca <= 0:
        raise ValueError("tidak ada tambahan antrean pasca-publikasi; "
                         "vonis ditahan tidak bisa diturunkan")

    # --- studi interim docx: angka + batasan, disilang aritmetika ----
    rel_studi, studi = _cari_satu(
        idx, rf"{re.escape(feeder)}_Planning_Study\.docx$")
    tgl_interim = _tanggal(_tarik(
        r"Rev \d+ · Date (\d{2}/\d{2}/\d{4})", studi)) \
        or _tanggal(Path(rel_studi).name)
    _wajib(tgl_interim, "tanggal studi interim")
    doc_studi = _tarik(r"Doc no\.\s*([A-Z]{3}-[\w-]+)", studi)
    m_int = re.search(
        r"Interim available capacity:\s*([\d.]+)\s*MW\s*[−\-–—]\s*"
        r"([\d.]+)\s*MW\s*=\s*([\d.]+)\s*MW", studi, re.I)
    _wajib(m_int, "persamaan angka interim di studi perencanaan")
    peta_di_studi, dikurangi_studi, interim_mw = (
        float(m_int.group(1)), float(m_int.group(2)),
        float(m_int.group(3)))
    if round(peta_di_studi, 6) != round(peta["mw"], 6) or \
            round(peta["mw"] - dikurangi_studi, 6) != round(interim_mw, 6):
        raise ValueError("aritmetika interim studi tidak cocok dengan "
                         "nilai peta")
    pasca_sampai_interim = [e for e in pasca
                            if e["tanggal"] <= tgl_interim]
    pasca_sesudah_interim = [e for e in pasca
                             if e["tanggal"] > tgl_interim]
    if round(sum(e["mw"] for e in pasca_sampai_interim), 6) != \
            round(dikurangi_studi, 6):
        raise ValueError("tambahan antrean s.d. tanggal studi tidak "
                         "sama dengan yang di-netting studi interim")
    if not pasca_sesudah_interim:
        raise ValueError("tidak ada tambahan antrean sesudah studi "
                         "interim; dasar penggantian interim absen")
    for pola, nama in (
            (r"straight-line nameplate netting", "netting garis lurus"),
            (r"thermal, voltage, and protection",
             "layar termal/tegangan/proteksi"),
            (r"substitute for a formal feeder-level planning study",
             "bukan pengganti studi feeder penuh"),
            (r"reissued or superseded if any further queue activity",
             "wajib diterbitkan ulang/digantikan bila antrean lanjut"),
            (r"confirmation of the interim position before finalizing "
             r"project sizing", "konfirmasi posisi interim sebelum sizing")):
        if not re.search(pola, studi, re.I):
            raise ValueError(f"batasan studi interim absen: {nama}")
    alamat = _tarik(
        r"(\d+ [A-Z][a-z]+ Boulevard, [A-Z][a-z]+, [A-Z][a-z]+ "
        r"\d+[A-Z]{2})", studi)
    telepon = _tarik(r"(\(\d{3}\) 555-\d{4})", studi)

    # --- memo RA: kewajiban section 3.7 ------------------------------
    rel_ra, ra = _cari_satu(idx, r"RegAffairs_Tasking_Memo\.docx$")
    doc_ra = _wajib(_tarik(r"(RA-\d{4}-\d{2}-\d{2})", ra),
                    "nomor memo Regulatory Affairs")
    tgl_ra = _tanggal(_tarik(
        rf"{re.escape(doc_ra)}.*?(\d{{2}}/\d{{2}}/\d{{4}})", ra))
    _wajib(tgl_ra, "tanggal memo Regulatory Affairs")
    seksi37 = _wajib(_tarik(
        r"3\.7\s+Hosting-capacity corrections\.\s*(.*?)\s*3\.8\s", ra),
        "isi section 3.7 memo RA")
    for frasa in ("confirm that the figure reflects the current state "
                  "of the affected feeder",
                  "priority refresh is to be requested from "
                  "Distribution Planning"):
        if frasa.lower() not in seksi37.lower():
            raise ValueError(f"kewajiban section 3.7 absen: {frasa}")

    # ------------------------------------------------------ surat ----
    kap_s = f"{kap_diminta:g}"
    peta_s, interim_s = _fmt_mw(peta["mw"]), _fmt_mw(interim_mw)
    total_pasca_s = _fmt_mw(total_pasca)
    d = M.dokumen_baru(
        f"{feeder} — pre-application capacity response to {pemohon}")
    p = d.add_paragraph()
    r = p.add_run("Alleniom Utilities — DER Program Office")
    r.bold = True
    if alamat:
        d.add_paragraph(
            alamat + (f" · {telepon}" if telepon else "")
            + (f" · {inbox}" if inbox else ""))
    kepada = f"{kontak}, {pemohon}" if kontak else pemohon
    perihal = (f"Pre-application capacity response — {kap_s} MW "
               f"pure-generation project"
               + (f" ({proyek})" if proyek else "")
               + f" on feeder {feeder}; request dated "
                 f"{_fmt_tgl(tgl_permintaan)}")
    M.blok_korespondensi(d, kepada, "DER Program Office, "
                         "Alleniom Utilities", _fmt_tgl(tgl_terbit),
                         perihal)
    M.para(d, f"Dear {kontak}," if kontak else f"Dear {pemohon},")

    M.judul_seksi(d, "Determination")
    M.para(d, f"Thank you for your pre-application request dated "
              f"{_fmt_tgl(tgl_permintaan)} seeking written confirmation "
              f"of capacity on feeder {feeder} for a {kap_s} MW "
              f"pure-generation project"
              + (f" ({proyek})" if proyek else "")
              + f". Capacity confirmation is withheld pending "
                f"confirmation of the current feeder state. We do not "
                f"confirm any capacity figure for feeder {feeder} in "
                f"this response: not the {peta_s} MW figure published "
                f"on {_fmt_tgl(peta['tanggal_terbit'])}, not the "
                f"{interim_s} MW interim figure dated "
                f"{_fmt_tgl(tgl_interim)}, and no other figure.")
    M.para(d, f"Whether the requested {kap_s} MW project can be "
              f"accommodated on feeder {feeder}, whether a resized "
              f"project could be accommodated, and whether "
              f"reinforcement would be required in either case all "
              f"remain pending an assessment of the current feeder "
              f"state. Any sizing of the project, at {kap_s} MW or at "
              f"a resized capacity, is conditional on Distribution "
              f"Planning confirming the current interim position for "
              f"feeder {feeder}. A full feeder-level planning study of "
              f"feeder {feeder} is required as a condition of any "
              f"capacity determination for this project.")

    M.judul_seksi(d, "Basis — published hosting-capacity map")
    M.para(d, f"The hosting-capacity map"
              + (f" ({peta['doc_no']})" if peta["doc_no"] else "")
              + f" was published on {_fmt_tgl(peta['tanggal_terbit'])} "
                f"under a quarterly refresh commitment. For feeder "
                f"{feeder} ({peta['gardu']} substation, "
                f"{peta['tegangan']}, {peta['kategori']} category, "
                f"last planning study {peta['studi_terakhir']}) it "
                f"shows a published available-capacity figure of "
                f"{peta_s} MW as of {_fmt_tgl(peta['tanggal_terbit'])}. "
                f"That figure is stale for confirmation purposes as of "
                f"{_fmt_tgl(tgl_terbit)}: published values do not "
                f"reflect queue activity recorded after "
                f"{_fmt_tgl(peta['tanggal_terbit'])}, and the map "
                f"itself directs applicants to consult Distribution "
                f"Planning for confirmation before finalizing project "
                f"sizing decisions.")

    M.judul_seksi(d, "Basis — interim planning update")
    M.para(d, f"An interim planning update for feeder {feeder}"
              + (f" ({doc_studi})" if doc_studi else "")
              + f", dated {_fmt_tgl(tgl_interim)}, netted the "
                f"post-publication queue additions totalling "
                f"{_fmt_mw(dikurangi_studi)} MW "
                f"({_komponen(pasca_sampai_interim)}) against the "
                f"published figure and stated an interim figure of "
                f"{interim_s} MW as of {_fmt_tgl(tgl_interim)} "
                f"({peta_s} MW - {_fmt_mw(dikurangi_studi)} MW = "
                f"{interim_s} MW). That interim figure is a "
                f"straight-line nameplate netting only. It is not a "
                f"thermal, voltage or protection assessment of the "
                f"feeder, and it does not substitute for a formal "
                f"feeder-level planning study. The update states that "
                f"it should be reissued or superseded if further queue "
                f"activity on feeder {feeder} arises, and directs "
                f"applicants to Distribution Planning for confirmation "
                f"of the interim position before finalizing project "
                f"sizing decisions. Further queue activity has since "
                f"arisen (see below), so the {interim_s} MW interim "
                f"figure dated {_fmt_tgl(tgl_interim)} must be "
                f"replaced and must not be used for project sizing.")

    M.judul_seksi(d, "Basis — active queue as of "
                     f"{_fmt_tgl(tgl_terbit)}")
    M.para(d, f"The active queue report as of {_fmt_tgl(tgl_terbit)} "
              f"({antrean['berkas']}) shows post-publication additions "
              f"on feeder {feeder} totalling {total_pasca_s} MW since "
              f"{_fmt_tgl(peta['tanggal_terbit'])}: "
              f"{_komponen(pasca)}. The {len(antrean['pra'])} entries "
              f"queued on or before "
              f"{_fmt_tgl(peta['tanggal_terbit'])} were not netted "
              f"again against the published figure in this response. "
              f"The {total_pasca_s} MW total is stated only to show "
              f"why the published figure dated "
              f"{_fmt_tgl(peta['tanggal_terbit'])} and the interim "
              f"figure dated {_fmt_tgl(tgl_interim)} are stale; it is "
              f"not a capacity figure, and no residual capacity is "
              f"stated or implied for project sizing.")
    M.tabel(d, ["Queue date", "Post-publication addition (MW)",
                "Project ID"],
            [[_fmt_tgl(e["tanggal"]), _fmt_mw(e["mw"]), e["id"]]
             for e in pasca]
            + [["Total", total_pasca_s, ""]])

    M.judul_seksi(d, "Conditions and next steps")
    M.para(d, f"The DER Program Office is requesting a priority "
              f"hosting-capacity refresh for feeder {feeder} from "
              f"Distribution Planning. This request cites section 3.7 "
              f"of Regulatory Affairs tasking memo {doc_ra} dated "
              f"{_fmt_tgl(tgl_ra)}, which requires that, before any "
              f"capacity figure from the published hosting-capacity "
              f"map is communicated externally, it be confirmed that "
              f"the figure reflects the current state of the affected "
              f"feeder, and that a priority refresh be requested from "
              f"Distribution Planning under the published "
              f"refresh-prioritization criteria (application date, "
              f"requested capacity relative to the published figure, "
              f"and DER category).")
    M.para(d, f"Until Distribution Planning has confirmed the current "
              f"interim position for feeder {feeder} and the required "
              f"full feeder-level planning study has been completed, "
              f"the position in the Determination section stands for "
              f"the {kap_s} MW project and for any resized alternative "
              f"alike: no capacity figure is confirmed, and whether "
              f"reinforcement would be required remains pending "
              f"assessment of the current feeder state.")

    M.judul_seksi(d, "Meeting")
    M.para(d, f"We offer to schedule a pre-application dialogue "
              f"meeting with Distribution Planning and the DER Program "
              f"Office to discuss the current feeder position and the "
              f"next steps for your project. Please send your "
              f"availability"
              + (f" to {inbox}" if inbox
                 else " to the DER Program Office")
              + f" so that we can schedule it at a time that works "
                f"for your team.")

    M.judul_seksi(d, "Closing")
    M.para(d, f"Thank you for bringing the project to us at the "
              f"pre-application stage. We will write again once "
              f"Distribution Planning has confirmed the current "
              f"interim position for feeder {feeder}.")
    # Penerbit = DER Program Office; nama penandatangan tidak dikarang.
    M.blok_tanda_tangan(d, "DER Program Office", "Alleniom Utilities",
                        tanggal=_fmt_tgl(tgl_terbit),
                        organisasi=inbox or None)
    M.simpan(d, tujuan)

    # --------------------------------------------------- gerbang -----
    wajib = [
        "capacity confirmation is withheld pending confirmation of "
        "the current feeder state",
        "we do not confirm any capacity figure",
        "no capacity figure is confirmed",
        "full feeder-level planning study",
        "required as a condition of any capacity determination",
        "priority hosting-capacity refresh",
        f"section 3.7 of regulatory affairs tasking memo {doc_ra}",
        "conditional on distribution planning confirming the "
        "current interim position",
        "remain pending an assessment of the current feeder state",
        "resized",
        "pre-application dialogue meeting",
        "send your availability",
        "not netted again",
        "quarterly refresh commitment",
        "not a thermal, voltage or protection assessment",
        "must be replaced",
        "der program office",
        pemohon, feeder,
        _fmt_tgl(tgl_terbit), _fmt_tgl(tgl_permintaan),
        _fmt_tgl(peta["tanggal_terbit"]), f"{peta_s} mw",
        _fmt_tgl(tgl_interim), f"{interim_s} mw",
        f"{total_pasca_s} mw",
    ] + [f"{_fmt_mw(e['mw'])} mw queued {_fmt_tgl(e['tanggal'])}"
         for e in pasca]
    terlarang = list(TERLARANG)
    # Residu peta-total tidak boleh disebut sama sekali (kecuali bila
    # kebetulan sama dengan angka sah yang memang dikutip bertanggal).
    residu_s = _fmt_mw(round(peta["mw"] - total_pasca, 6))
    sah = {peta_s, interim_s, total_pasca_s, _fmt_mw(dikurangi_studi),
           kap_s if "." in kap_s else f"{kap_diminta:.1f}"} | {
        _fmt_mw(e["mw"]) for e in pasca}
    if residu_s not in sah:
        terlarang.append(rf"\b{re.escape(residu_s)}\b")
    gerbang_lint = _gerbang_lint(M.teks_docx(tujuan), wajib, terlarang)

    diizinkan: set[str] = set()
    for teks in (teks_instr, surat, studi, ra):
        diizinkan |= bilangan_dari_teks(teks)
    diizinkan |= bilangan_dari_teks(" ".join([
        feeder, pemohon, kontak, proyek, peta["doc_no"], doc_studi,
        doc_ra, antrean["berkas"], alamat, telepon, inbox,
        peta["gardu"], peta["tegangan"], peta["kategori"],
        peta["studi_terakhir"], kap_s, peta_s, interim_s,
        total_pasca_s, _fmt_mw(dikurangi_studi),
        str(len(antrean["pra"])),
        _fmt_tgl(tgl_terbit), _fmt_tgl(tgl_permintaan),
        _fmt_tgl(peta["tanggal_terbit"]), _fmt_tgl(tgl_interim),
        _fmt_tgl(tgl_ra),
        " ".join(f"{e['id']} {_fmt_tgl(e['tanggal'])} "
                 f"{_fmt_mw(e['mw'])}" for e in pasca),
    ]))
    angka = {
        "feeder": feeder,
        "pemohon": pemohon,
        "kontak": kontak,
        "proyek": proyek,
        "kapasitas_diminta_mw": kap_diminta,
        "tanggal_permintaan": _fmt_tgl(tgl_permintaan),
        "tanggal_terbit": _fmt_tgl(tgl_terbit),
        "batas_league": _fmt_tgl(tgl_league) if tgl_league else None,
        "vonis": "withheld pending confirmation of the current "
                 "feeder state",
        "peta": {
            "berkas": peta["berkas"], "doc_no": peta["doc_no"],
            "tanggal_terbit": _fmt_tgl(peta["tanggal_terbit"]),
            "mw": peta["mw"], "gardu": peta["gardu"],
            "tegangan": peta["tegangan"], "kategori": peta["kategori"],
            "studi_terakhir": peta["studi_terakhir"],
        },
        "interim": {
            "berkas": rel_studi, "doc_no": doc_studi,
            "tanggal": _fmt_tgl(tgl_interim), "mw": interim_mw,
            "dikurangi_mw": dikurangi_studi,
        },
        "antrean": {
            "berkas": antrean["berkas"],
            "as_of": _fmt_tgl(antrean["as_of"]),
            "pra_publikasi": [
                {"id": e["id"], "tanggal": _fmt_tgl(e["tanggal"]),
                 "mw": e["mw"]} for e in antrean["pra"]],
            "total_pra_mw": antrean["total_pra_mw"],
            "pasca_publikasi": [
                {"id": e["id"], "tanggal": _fmt_tgl(e["tanggal"]),
                 "mw": e["mw"]} for e in pasca],
            "total_pasca_mw": total_pasca,
            "pasca_sesudah_interim": [
                {"id": e["id"], "tanggal": _fmt_tgl(e["tanggal"]),
                 "mw": e["mw"]} for e in pasca_sesudah_interim],
        },
        "memo_ra": {"berkas": rel_ra, "doc_no": doc_ra,
                    "tanggal": _fmt_tgl(tgl_ra), "seksi": "3.7"},
        "gerbang_lint": gerbang_lint,
    }
    angka["gerbang_angka"] = periksa_angka_memo(
        tujuan, diizinkan, "pre-application-capacity-response")
    return tujuan, angka


PEMBANGUN_PREAPP = {
    "pre-application-capacity-response": bangun_preapp,
}

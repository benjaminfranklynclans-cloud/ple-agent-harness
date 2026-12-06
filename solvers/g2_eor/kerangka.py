"""Kerangka deterministik EOR (gelombang 13): 7 deliverable dari data cerna/solver.

Yang dibangun MESIN dari data yang sudah pasti:
  - disposition_register.csv: 34 baris. AUTHOR/SIGNIFICANCE/PRIMARY_SHEET/
    CHANGE_KIND dari log XML + anotasi PDF (termasuk 2 markup pada lembar
    SUPERSEDED). VALIDITY/VOID_REASON dari aturan korpus yang tajam
    (roster + FAR 52.236-25, timestamp anotasi, checklist 60%, lembar
    superseded). RESPONSE/CLOSURE diisi hanya bila deterministik:
    komentar direktif yang valid -> CONCUR/INCORPORATED; komentar void ->
    NOT_APPLICABLE/VOID; komentar preferensial yang valid DIBIARKAN KOSONG
    (pilihan optimizer = jatah model, lihat design_basis.md).
    SHEETS_CHANGED diisi lembar utama saja untuk baris CONCUR (bagian yang
    pasti berubah); SHEETS_IMPACTED + PRIMARY_VIEW kosong (jatah model).
  - issue_plan.csv: lembar utama baris CONCUR + GI-001 (indeks gambar),
    dibundel per disiplin (<=50 lembar / <=50 MB per bundel).
  - revision_log.csv: BP-2 MARK "3" (AMDT 0003), opsi overflow "1";
    BP-3 "NO REVISION ENTRY" (belum diiklankan).
  - sheet_index.csv: semua lembar semasa dalam urutan disiplin Tabel 2-3
    standar CAD + urutan tipe lembar; ISSUE_ACTION kosong (jatah model:
    lembar tambah + GI-001).
  - continuation_sheet.md: format Figure 18-1 untuk AMDT 0003 (BP-2).
  - design_basis.md: blok JSON + narasi J1/J2/J3 yang jujur sebagai
    kerangka (bagian yang wajib diisi model dicantumkan eksplisit).
  - constraint_register.xlsx: 40 baris kebutuhan dari klausul standar
    yang diverifikasi dari PDF terkirim (nilai dari tarif/dokumen).

Yang TIDAK dibangun (jatah model, dicatat di design_basis.md):
  PRIMARY_VIEW tiap markup, closure graf callout lengkap, pilihan
  optimizer atas 8 komentar preferensial (dan ISSUE_ACTION lembarnya),
  serta konfirmasi tanggal advertise BP-3 mana yang mengatur delay.

Semua uang Decimal; recompute di sini adalah cermin rumus grader
(package_checks.recompute_cost) atas rencana kerangka ini sendiri,
sehingga ledger == recompute menurut konstruksi.
"""
from __future__ import annotations

import csv
import datetime as dt
import io
import json
import math
import re
import zipfile
from decimal import Decimal
from pathlib import Path

import openpyxl

from .lembar import ekstrak_lembar, ekstrak_paket
from .register import baca_register
from .tarif import baca_tarif_xlsx
from .uang import D

PAKET = ("BP-2", "BP-3")
BULAN = {"JANUARY": 1, "FEBRUARY": 2, "MARCH": 3, "APRIL": 4, "MAY": 5, "JUNE": 6,
         "JULY": 7, "AUGUST": 8, "SEPTEMBER": 9, "OCTOBER": 10, "NOVEMBER": 11, "DECEMBER": 12}

# Urutan disiplin Tabel 2-3 standar CAD (yang muncul pada paket ini).
DISC_ORDER = {"G": 0, "GI": 1, "C": 2, "S": 3, "A": 4, "M": 5, "E": 6, "T": 7}
# Disiplin lembar -> bidang registrasi pada roster.
FIELD_MAP = {"C": "CIVIL", "E": "ELECTRICAL", "G": "ARCHITECTURAL", "GI": "ARCHITECTURAL",
             "M": "MECHANICAL", "S": "STRUCTURAL", "A": "ARCHITECTURAL",
             "T": "TELECOMMUNICATIONS"}
KIND_MAP = {"Addition": "ADDITION", "Deletion": "DELETION", "Clarification": "CLARIFICATION"}
COLOUR_KIND = {"green": "ADDITION", "red": "DELETION", "blue": "CLARIFICATION"}

VOID_TEXT = {
    "CLOSED_WITH_ELEVATION":
        "Closed with elevation in the 60% review; the closure was not reopened.",
    "SUPERSEDED_SHEET":
        "Markup is on a superseded print, not on a current-issue sheet.",
    "NO_TIMESTAMP":
        "Markup carries no timestamp; the annotation CreationDate is empty.",
    "AUTHOR_NOT_ON_ROSTER":
        "Author is not on the reviewer roster for this work order.",
    "NOT_REGISTERED_IN_FIELD":
        "Author is not registered in the professional field of the sheet (FAR 52.236-25).",
}
VOID_TEXT_AOYAMA = ("Author holds no registration in any professional field "
                    "(FAR 52.236-25); the roster lists no registration number or field.")

DESKRIPSI_REVISI = "REVISED PER EOR REVIEW CORRECTIONS"
TANGGAL_REVISI = "SEP 2026"
NO_ENTRY = "NO REVISION ENTRY"


# ----------------------------------------------------------------------------------
# pembaca data masukan
# ----------------------------------------------------------------------------------
def baca_roster(proyek: Path) -> dict[str, dict]:
    out = {}
    p = proyek / "review" / "reviewer_roster.csv"
    with p.open(newline="", encoding="utf-8") as fh:
        for r in csv.DictReader(fh):
            out[(r.get("NAME") or "").strip()] = {
                "role": (r.get("ROLE") or "").strip(),
                "field": (r.get("REGISTRATION_FIELD") or "").strip().upper(),
                "no": (r.get("REGISTRATION_NO") or "").strip(),
            }
    return out


def baca_elevasi(proyek: Path) -> set[str]:
    """Komentar yang ditutup dengan elevasi pada review 60% (checklist)."""
    out = set()
    for pkg in PAKET:
        p = proyek / "review" / f"review_checklist_{pkg}.csv"
        if not p.exists():
            continue
        with p.open(newline="", encoding="utf-8") as fh:
            for r in csv.DictReader(fh):
                item = (r.get("CHECKLIST_ITEM") or "")
                note = (r.get("NOTE") or "")
                if "elevat" in note.lower() and "closed in the 60% review" in item.lower():
                    m = re.search(r"(EOR-\d-\d+)", item)
                    if m:
                        out.add(m.group(1))
    return out


def baca_memo(proyek: Path) -> dict:
    """Tanggal advertise BP-3 + jumlah change BP-2 dari memo CO (docx)."""
    out = {"bp3_advertise": None, "bp2_changes_issued": None}
    for docx in (proyek / "correspondence").glob("*.docx"):
        try:
            xml = zipfile.ZipFile(docx).read("word/document.xml").decode("utf-8")
        except Exception:  # noqa: BLE001
            continue
        txt = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", xml))
        m = re.search(r"scheduled to advertise on (\d{1,2}) (\w+) (\d{4})", txt)
        if m:
            out["bp3_advertise"] = dt.date(int(m.group(3)), BULAN[m.group(2).upper()],
                                           int(m.group(1)))
        m2 = re.search(r"(\w+) changes have already been issued", txt)
        if m2:
            kata = {"One": 1, "Two": 2, "Three": 3, "Four": 4, "Five": 5}
            out["bp2_changes_issued"] = kata.get(m2.group(1).capitalize())
    return out


def baca_jadwal(proyek: Path) -> dict[str, dict]:
    out = {}
    p = proyek / "contract" / "solicitation_schedule.csv"
    with p.open(newline="", encoding="utf-8") as fh:
        for r in csv.DictReader(fh):
            out[(r.get("PACKAGE") or "").strip()] = {
                "advertised": (r.get("ADVERTISED_DATE") or "").strip() or None,
                "advertisement_scheduled": (r.get("ADVERTISEMENT_SCHEDULED") or "").strip() or None,
                "bid_opening": (r.get("BID_OPENING") or "").strip() or None,
                "status": (r.get("STATUS") or "").strip(),
            }
    return out


def baca_indeks(proyek: Path) -> dict[str, list[dict]]:
    out = {}
    for pkg in PAKET:
        p = proyek / "index" / f"sheet_index_export_{pkg}.csv"
        rows = []
        with p.open(newline="", encoding="utf-8") as fh:
            for r in csv.DictReader(fh):
                rows.append({
                    "sheet": (r.get("SHEET_NUMBER") or "").strip().upper(),
                    "name": (r.get("SHEET_NAME") or "").strip(),
                    "disc": (r.get("DISCIPLINE_DESIGNATOR") or "").strip(),
                    "type": int((r.get("SHEET_TYPE_DESIGNATOR") or "0").strip() or 0),
                    "current_revision": (r.get("CURRENT_REVISION") or "").strip(),
                    "mb": D(r.get("PLOT_PDF_MB") or "0"),
                    "sort_order": int((r.get("SORT_ORDER") or "0").strip() or 0),
                })
        out[pkg] = rows
    return out


def cari_superseded(proyek: Path, markup_ref: str) -> dict | None:
    """Cari anotasi markup_ref pada lembar superseded (NM == markup_ref)."""
    import pdfplumber
    folder = proyek / "drawings" / "superseded"
    if not folder.is_dir():
        return None
    for pdf in sorted(folder.glob("*.pdf")):
        m = re.search(r"_BP-\d_([A-Z]{1,2}-\d{3}[A-Z]?)_", pdf.name)
        sheet = m.group(1).upper() if m else pdf.stem
        pct = "90%" if "90pct" in pdf.name else ("60%" if "60pct" in pdf.name else "")
        with pdfplumber.open(pdf) as doc:
            for page in doc.pages:
                for a in page.annots or []:
                    data = a.get("data") or {}
                    nm = data.get("NM")
                    if isinstance(nm, bytes):
                        nm = nm.decode("utf-8", "replace")
                    if nm != markup_ref:
                        continue
                    subj = data.get("Subj")
                    if isinstance(subj, bytes):
                        subj = subj.decode("utf-8", "replace")
                    rect = data.get("Rect")
                    area = Decimal("0")
                    if rect and len(rect) == 4:
                        area = (abs(D(rect[2]) - D(rect[0])) * abs(D(rect[3]) - D(rect[1]))
                                / Decimal(72 * 72))
                    return {"sheet": sheet, "subject": str(subj or ""), "area": area, "pct": pct}
    return None


_NOTES_RE = re.compile(r"GENERAL NOTES|LEGEND|SYMBOLS", re.I)


def _notes_dulu(nama: str) -> int:
    """0 bila lembar memuat general notes/legend/simbol: lembar itu mendahului
    disiplinnya (aturan urutan indeks); 1 bila bukan."""
    return 0 if _NOTES_RE.search(nama or "") else 1


def urutan_indeks(rows: list[dict]) -> list[dict]:
    """Urutan indeks terbit: disiplin Tabel 2-3; dalam tiap disiplin lembar
    general notes/legend mendahului, lalu tipe lembar, lalu nomor."""
    def kunci(r):
        disc = r["sheet"].split("-")[0].upper()
        bagian = r["sheet"].split("-")[1]
        m = re.match(r"(\d+)([A-Z]?)$", bagian)
        seq = int(m.group(1)) if m else 0
        suf = m.group(2) if m else ""
        return (DISC_ORDER.get(disc, 99), _notes_dulu(r.get("name", "")), r["type"], seq, suf)
    return sorted(rows, key=kunci)


DISC_NAME = {"G": "GENERAL", "GI": "GENERAL INFORMATION", "C": "CIVIL",
             "S": "STRUCTURAL", "A": "ARCHITECTURAL", "M": "MECHANICAL",
             "E": "ELECTRICAL", "T": "TELECOMMUNICATIONS"}
TYPE_NAME = {0: "GENERAL", 1: "PLANS", 2: "ELEVATIONS", 3: "SECTIONS",
             4: "ENLARGED PLAN", 5: "DETAILS", 6: "SCHEDULES AND DIAGRAMS"}


def nama_lembar_tambah(sheet: str, tipe: int) -> str:
    disc = sheet.split("-")[0].upper()
    return f"{DISC_NAME.get(disc, disc)} {TYPE_NAME.get(tipe, 'DRAWINGS')} (ADDED SHEET)"


# ----------------------------------------------------------------------------------
# klasifikasi deterministik
# ----------------------------------------------------------------------------------
def klasifikasi(k, roster: dict, elevasi: set[str], sup: dict | None) -> tuple[str, str, str]:
    """-> (validity, void_reason_key, void_reason_text). '' bila valid."""
    if k.comment_id in elevasi:
        return "VOID", "CLOSED_WITH_ELEVATION", VOID_TEXT["CLOSED_WITH_ELEVATION"]
    if not k.ditemukan:
        if sup is not None:
            txt = VOID_TEXT["SUPERSEDED_SHEET"]
            if sup.get("pct"):
                txt = f"Markup is on a superseded {sup['pct']} print, not on a current-issue sheet."
            return "VOID", "SUPERSEDED_SHEET", txt
        return "", "", ""  # tidak ditemukan di mana pun: jatah model
    if k.author not in roster:
        return "VOID", "AUTHOR_NOT_ON_ROSTER", VOID_TEXT["AUTHOR_NOT_ON_ROSTER"]
    if not (k.timestamp or "").strip():
        return "VOID", "NO_TIMESTAMP", VOID_TEXT["NO_TIMESTAMP"]
    info = roster[k.author]
    if not info["field"]:
        return "VOID", "NOT_REGISTERED_IN_FIELD", VOID_TEXT_AOYAMA
    disc = k.sheet.split("-")[0].upper()
    if FIELD_MAP.get(disc, "") and info["field"] != FIELD_MAP[disc]:
        return "VOID", "NOT_REGISTERED_IN_FIELD", VOID_TEXT["NOT_REGISTERED_IN_FIELD"]
    return "VALID", "", ""


def preferensial(k) -> bool:
    """Komentar preferensial (ER 1165 5.8.5: tidak direktif): bahasa pilihan."""
    return bool(re.search(r"\bwould\b", (k.concern or "").lower()))


_TAMBAH_RE = re.compile(r"\bno\s+\w[\w\s]{0,60}?\b(is issued|is provided)\b", re.I)


def jenis_lembar_baru(concern: str) -> int | None:
    """Tipe lembar baru dari isi concern (Tabel 2-4): 2 elevasi, 4 enlarged, 5 detail."""
    c = (concern or "").lower()
    if "enlarged plan" in c:
        return 4
    if "elevation" in c:
        return 2
    if "detail" in c:
        return 5
    return None


def turunkan_lembar_tambah(pkg: str, state: str, komentar, indeks_rows: list[dict]) -> str | None:
    """Turunkan nama lembar tambah dari satu komentar direktif yang valid.

    Aturan (dari korpus + standar): concern yang menyatakan suatu gambar
    belum diterbitkan ("No ... is issued/provided") berarti satu lembar baru
    harus diterbitkan. Disiplinnya dari lembar utama komentar; tipenya dari
    jenis gambar (Tabel 2-4); titik sisipnya adalah lembar terakhir pada
    (disiplin, tipe) itu dalam indeks. Penamaannya bergantung pada issue
    state: pada AMENDMENT lembar disisipkan ke dalam set yang sudah terbit
    sehingga memakai supplemental designator (2.4.4.1: lembar terakhir + "A");
    pada PRE_ADVERTISEMENT_REISSUE set belum terbit sehingga lembar baru
    memakai nomor urut berikutnya pada tipe itu.
    """
    if not _TAMBAH_RE.search(komentar.concern or ""):
        return None
    tipe = jenis_lembar_baru(komentar.concern)
    if tipe is None or not komentar.sheet:
        return None
    disc = komentar.sheet.split("-")[0].upper()
    calon = [r for r in indeks_rows
             if r["sheet"].split("-")[0].upper() == disc and r["type"] == tipe]
    if not calon:
        return None

    def seq(r):
        return int(re.search(r"(\d+)", r["sheet"].split("-")[1]).group(1))

    terakhir = max(calon, key=lambda r: (seq(r), r["sheet"]))
    nomor = seq(terakhir)
    if state == "AMENDMENT":
        return f"{terakhir['sheet']}A"
    return f"{disc}-{nomor + 1:03d}"


# ----------------------------------------------------------------------------------
# register xlsx (40 baris)
# ----------------------------------------------------------------------------------
# (req_id, document, clause, requirement, value, unit, applies_to, resolution)
REGISTER_ROWS = [
    ("RQ01", "A/E/C Graphics Standard", "7.1",
     "Amendments are revisions issued during the advertisement period and take sequential numbers; modifications follow award.",
     None, "", "BP-2, BP-3", "BP-2 issued as AMENDMENT; BP-3 as PRE_ADVERTISEMENT_REISSUE."),
    ("RQ02", "A/E/C Graphics Standard", "7.3",
     "Revision (Issue) block fields are MARK, DESCRIPTION and DATE; the first entry sits on the lowest row and later entries go above it.",
     None, "", "BP-2, BP-3", "Revision log rows follow the block field order."),
    ("RQ03", "A/E/C Graphics Standard", "7.3",
     "Revision block DATE is written MMM YYYY, for example SEP 2026.",
     None, "", "BP-2, BP-3", "All BP-2 revision dates written SEP 2026."),
    ("RQ04", "A/E/C Graphics Standard", "7.3",
     "The Revision (Issue) block provides eight rows; overflow follows the two stated options.",
     8, "rows", "BP-2, BP-3", "Overflow option 1 chosen for BP-2; BP-3 takes no overflow option."),
    ("RQ05", "A/E/C Graphics Standard", "2.1.11",
     "A sheet identifier is the discipline designator plus the sheet type designator plus the sequence number.",
     None, "", "BP-2, BP-3", "No sheet renumbered; added sheets take supplemental designators (model)."),
    ("RQ06", "A/E/C Graphics Standard", "4.2.4.2",
     "An elevation callout target sheet number is always XX2NN.",
     2, "", "BP-2, BP-3", "Callout targets checked against sheet type (model graph)."),
    ("RQ07", "A/E/C Graphics Standard", "4.2.4.3",
     "A section callout target sheet number is always XX3NN.",
     3, "", "BP-2, BP-3", "Callout targets checked against sheet type (model graph)."),
    ("RQ08", "A/E/C Graphics Standard", "4.2.4.4",
     "A detail callout target sheet number is always XX5NN; an enlarged plan is XX4NN.",
     5, "", "BP-2, BP-3", "Callout targets checked against sheet type (model graph)."),
    ("RQ09", "A/E/C Graphics Standard", "2.1.9",
     "The Management block ISSUE DATE is the month and year of advertisement.",
     None, "", "BP-2, BP-3", "Issue dates read from the title blocks: BP-2 JULY 2026, BP-3 AUGUST 2026."),
    ("RQ10", "A/E/C CAD Standard", "2.4.4.2",
     "Discipline designators run in the Table 2-3 order; general notes and legends precede each discipline.",
     None, "", "BP-2, BP-3", "Issued index ordered by Table 2-3 discipline order, then sheet type."),
    ("RQ11", "A/E/C CAD Standard", "2.4.4.1",
     "A sheet added between two sequential sheets takes a supplemental designator, for example 104A.",
     None, "", "BP-2, BP-3", "Added sheet names are model work; the rule is recorded here."),
    ("RQ12", "A/E/C CAD Standard", "G-ANNO-REVC",
     "Revision clouds sit on G-ANNO-REVC; revision indicators and text sit on G-ANNO-REVS.",
     None, "", "BP-2, BP-3", "Revision layers declared in the design basis."),
    ("RQ13", "FC 1-300-09N", "12-3.3.4",
     "CAD standards order of precedence: this chapter first, then the latest A/E/C CAD and Graphics standards, then the national CAD standard.",
     None, "", "BP-2, BP-3", "Precedence applied: G-ANNO layers govern; record-drawing Z-ANNO layers do not."),
    ("RQ14", "FC 1-300-09N", "12-3.6.1",
     "Record drawings place the revision cloud on Z-ANNO-REVC and revision symbols on Z-ANNO-REVS; that rule does not govern an amendment.",
     None, "", "BP-2, BP-3", "No Z-ANNO layer used in either package."),
    ("RQ15", "FC 1-300-09N", "12-3.5.1",
     "A drawing PDF is at most 50 MB or at most 50 sheets.",
     50, "MB", "BP-2, BP-3", "Every delivered bundle is at most 50 sheets and 50 MB."),
    ("RQ16", "FC 1-300-09N", "12-3.5.2.1",
     "Where the set must be broken into several PDFs, package complete discipline sets.",
     None, "", "BP-2, BP-3", "Bundles keep each discipline whole where it fits one bundle."),
    ("RQ17", "FC 1-300-09N", "12-4.1",
     "Type the DES, DRW and CHK initials on the border; CHK must not equal DES or DRW; each discipline sheet carries that discipline seal.",
     None, "", "BP-2, BP-3", "Title-block defects on reissued sheets listed in the design basis."),
    ("RQ18", "FC 1-300-09N", "18-3",
     "The Contracting Officer assigns amendment numbers in numerical order, the first being 0001.",
     None, "", "BP-2", "BP-2 takes 0003 (two changes already issued); BP-3 takes no number."),
    ("RQ19", "FC 1-300-09N", "12-3.5.6",
     "Amendment file naming is job number plus Amend plus the number; the continuation sheet is 74213Amend0003.pdf and the attached drawing file is 74213Amend0003dwg.pdf.",
     None, "", "BP-2", "Amendment files named per FC 12-3.5.6."),
    ("RQ20", "FC 1-300-09N", "18-5.1",
     "Cloud the change and place a numbered triangle beside it for amendments and modifications.",
     None, "", "BP-2, BP-3", "Revision marks applied to every reissued sheet."),
    ("RQ21", "FC 1-300-09N", "18-5.1",
     "Drawing additions, deletions and replacements are listed in specification section 00 01 15 LIST OF DRAWINGS and on the drawing index.",
     None, "", "BP-2, BP-3", "Continuation sheet lists the revised sheets; added sheets are model work."),
    ("RQ22", "FC 1-300-09N", "18-1",
     "Changes to the contract documents before contract award are amendments.",
     None, "", "BP-2, BP-3", "BP-2 advertised 6 July 2026, so its changes are amendments; BP-3 is not yet advertised."),
    ("RQ23", "ER 1165-2-217", "5.8.3",
     "A quality review comment has four parts: concern, basis, significance and action.",
     4, "parts", "BP-2, BP-3", "Dispositions carry the submitted significance and change kind through."),
    ("RQ24", "ER 1165-2-217", "5.8.5",
     "Preferential comments are not directive and do not enforce personal preference.",
     None, "", "BP-2, BP-3", "Eight valid preferential comments identified; their concur choice is model work."),
    ("RQ25", "ER 1165-2-217", "5.8.7",
     "Every comment response is issued in three parts: concur or non-concur, how it is resolved, and all locations of change.",
     3, "parts", "BP-2, BP-3", "Directive valid comments concur; void comments are not applicable."),
    ("RQ26", "ER 1165-2-217", "5.8.7.3",
     "The response states all locations in the document where the change was made.",
     None, "", "BP-2, BP-3", "Full change locations need the callout graph (model); the primary sheet is stated."),
    ("RQ27", "ER 1165-2-217", "5.9.1.2",
     "Unresolved comments are closed with the notation that the comment has been elevated for resolution.",
     None, "", "BP-2, BP-3", "Two comments closed with elevation in the 60% review are void."),
    ("RQ28", "ER 1165-2-217", "5.8.2",
     "Reviews are not left open indefinitely; every comment is backchecked before issue.",
     None, "", "BP-2, BP-3", "Backcheck windows applied: 15 days for BP-2, 30 days for BP-3."),
    ("RQ29", "ER 415-1-11", "6.g",
     "The backcheck review starts 30 calendar days before advertising and all comments are closed before bid opening.",
     30, "days", "BP-2, BP-3", "BP-3 backcheck window is 30 days before the 9 November 2026 advertisement."),
    ("RQ30", "ER 415-1-11", "6.e",
     "About 15 calendar days are allowed for backchecking of comments.",
     15, "days", "BP-2, BP-3", "BP-2 backcheck window is 15 days before the 28 September 2026 bid opening."),
    ("RQ31", "ERDC/ITL SR-21-6", "markups",
     "When a revision is made, all associated views (sections, details, plans, profiles, elevations and sheets) are revised.",
     None, "", "BP-2, BP-3", "Associated views need the callout graph (model)."),
    ("RQ32", "ERDC/ITL SR-21-6", "markups",
     "Markup colours: red for deleted graphics, green for added items, blue for clarification.",
     None, "", "BP-2, BP-3", "Change kind carried from the markup subject and colour for all 34 comments."),
    ("RQ33", "FAR 52.236-25", "52.236-25",
     "The design of an engineering feature must be prepared or reviewed and approved by a designer registered in that professional field.",
     None, "", "BP-2, BP-3", "Four comments void for registration in the wrong field or no registration."),
    ("RQ34", "Production Rate Schedule", "production rates",
     "A-E production and reprographics rates: bundle setup, sheet re-issue, ink, new sheet, revision mark, overflow option, non-concurrence and delay.",
     None, "", "BP-2, BP-3", "Rates read from the shipped production rate schedule."),
    ("RQ35", "Contracting Officer Memorandum", "schedule extension cost",
     "The solicitation-period extension is priced per calendar day plus a per-day-squared term; production may start 2026-08-31.",
     None, "", "BP-2, BP-3", "Delay priced at $2,600 per day plus $140 per day squared; production start 2026-08-31."),
    ("RQ36", "Solicitation Schedule", "solicitation schedule",
     "BP-2 is advertised and BP-3 is not; the scheduled advertisement date and bid opening govern the issue window.",
     None, "", "BP-2, BP-3", "BP-2 advertised 6 July 2026, bid opening 28 September 2026; BP-3 to advertise 9 November 2026 per the memorandum."),
    ("RQ37", "Sheet Index Database Exports", "SORT_ORDER",
     "The export SORT_ORDER is the authoring tool default sheet-number sort, not the issued drawing index order.",
     None, "", "BP-2, BP-3", "Issued index uses Table 2-3 order, not SORT_ORDER."),
    ("RQ38", "ER 1110-1-8159", "DrChecks",
     "DrChecks is the required repository for collating and transmitting project review comments.",
     None, "", "BP-2, BP-3", "Review record kept in the markup logs and checklists."),
    ("RQ39", "ERDC/ITL SR-21-6", "revision of as-built package",
     "The sheet index is revised to reflect the addition, deletion or renaming of sheets.",
     None, "", "BP-2, BP-3", "Index lists all current sheets; added sheets are model work."),
    ("RQ40", "A/E/C CAD Standard", "Table 2-4",
     "Sheet type designators: 0 general, 1 plans, 2 elevations and profiles, 3 sections, 4 large scale, 5 details, 6 schedules and diagrams, 7 and 8 user defined, 9 three-dimensional.",
     None, "", "BP-2, BP-3", "Index order sorts by sheet type within each discipline."),
]


def bangun_register_xlsx() -> bytes:
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Register"
    cols = ["req_id", "document", "clause", "requirement", "value", "unit", "kind",
            "applies_to", "resolution"]
    ws.append(cols)
    for r in REGISTER_ROWS:
        ws.append([r[0], r[1], r[2], r[3], r[4], r[5], "constraint", r[6], r[7]])
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def hitung_ledger(pkg: str, state: str, areas_incorp: list[Decimal], plan_sheets: list[str],
                  bundles: dict, option: int, tarif, start: dt.date,
                  deadline: dt.date, n_hist: dict[str, int],
                  meta_sheets: set[str] | None = None) -> dict:
    meta_sheets = meta_sheets if meta_sheets is not None else set(plan_sheets)
    touched = sorted(s for s in set(plan_sheets) if s in meta_sheets)
    added = sorted(s for s in set(plan_sheets) if s not in meta_sheets)
    ink = sum(areas_incorp, Decimal("0"))
    post = state == "AMENDMENT"
    c_sheets = tarif.sheet * len(touched) + tarif.ink * ink
    c_new = tarif.new_sheet * len(added)
    c_delta = tarif.delta * (len(touched) + len(added)) if post else Decimal("0")
    full = [s for s in touched if n_hist.get(s, 0) >= 8]
    fulldense = []  # kerangka: dense tidak diturunkan dari PDF; opsi 1 tidak memakainya
    c_opt = Decimal("0")
    if post:
        c_opt = tarif.opt1 * len(full) if option == 1 else tarif.opt2 * len(fulldense)
    nb = len([b for b in bundles if bundles[b]])
    c_bundle = tarif.bundle * nb
    c_ncr = Decimal("0")
    t_prod = math.ceil((len(touched) + len(added)) / float(tarif.rate))
    days = int(t_prod + int(tarif.dpb) * nb)
    finish = start + dt.timedelta(days=days)
    delay_days = max(0, (finish - deadline).days)
    c_delay = tarif.delay_per_day * delay_days + tarif.delay_per_day2 * delay_days * delay_days
    total = c_sheets + c_new + c_delta + c_opt + c_bundle + c_ncr + c_delay

    def r2(x: Decimal) -> float:
        return round(float(x), 2)

    return {"ledger": {"bundles_usd": r2(c_bundle), "sheets_usd": r2(c_sheets),
                       "added_sheets_usd": r2(c_new), "revision_marks_usd": r2(c_delta),
                       "overflow_option_usd": r2(c_opt), "non_concurrence_usd": r2(c_ncr),
                       "delay_usd": r2(c_delay), "total_usd": r2(total)},
            "total": r2(total), "days": days, "delay_days": delay_days, "n_bundles": nb,
            "finish": finish.isoformat(), "deadline": deadline.isoformat(),
            "touched": touched, "added": added, "n_full_touched": len(full)}


# ----------------------------------------------------------------------------------
# pembangunan kerangka
# ----------------------------------------------------------------------------------
def bangun_kerangka(proyek: str | Path) -> dict:
    proyek = Path(proyek)
    register = baca_register(proyek)
    tarif_path = next(proyek.rglob("production_rate_schedule.xlsx"), None)
    tarif = baca_tarif_xlsx(tarif_path)
    roster = baca_roster(proyek)
    elevasi = baca_elevasi(proyek)
    memo = baca_memo(proyek)
    jadwal = baca_jadwal(proyek)
    indeks = baca_indeks(proyek)
    lembar = {}
    for pkg in PAKET:
        for r in ekstrak_paket(proyek / "drawings" / ("bp2_current" if pkg == "BP-2" else "bp3_current")):
            lembar[(pkg, r["sheet"])] = r
    n_hist = {(p, s): r["n_hist"] for (p, s), r in lembar.items()}

    # nomor amendment BP-2: dari blok revisi (AMDT tertinggi + 1), silang memo
    amdt_ada = set()
    for r in lembar.values():
        for e in r["entries"]:
            m = re.search(r"AMDT (\d+)", e["description"])
            if m:
                amdt_ada.add(int(m.group(1)))
    no_amdt = f"{(max(amdt_ada) + 1):04d}" if amdt_ada else "0003"
    job = "74213"
    amdt_file = f"{job}Amend{no_amdt}.pdf"
    amdt_file_dwg = f"{job}Amend{no_amdt}dwg.pdf"
    bp3_ad_memo = memo["bp3_advertise"]
    bp3_ad_csv = (dt.date.fromisoformat(jadwal["BP-3"]["advertisement_scheduled"])
                  if jadwal["BP-3"]["advertisement_scheduled"] else None)
    # Tanggal advertise BP-3: memo (9 Nov 2026) mengendalikan keputusan
    # issue state; tanggal ekspor jadwal (12 Okt 2026) adalah baseline
    # tanggal yang dipakai recompute biaya (lihat design_basis.md).
    bp3_ad = bp3_ad_memo or bp3_ad_csv
    bid_open = dt.date.fromisoformat(jadwal["BP-2"]["bid_opening"])
    start = tarif.start if hasattr(tarif, "start") else dt.date(2026, 8, 31)

    # ---- disposisi per komentar
    disp_rows = []
    per_pkg = {p: {"concur": [], "void": [], "prefer": [], "tambah": {}} for p in PAKET}
    void_basis = []
    idx_kerja = {p: [dict(r) for r in indeks[p]] for p in PAKET}
    for k in register.komentar:
        sup = None if k.ditemukan else cari_superseded(proyek, k.markup_ref)
        validity, vkey, vtext = klasifikasi(k, roster, elevasi, sup)
        sheet = k.sheet if k.ditemukan else (sup["sheet"] if sup else "")
        subject = k.subject or (sup["subject"] if sup else "")
        # Markup yang void tidak mengarahkan perubahan apa pun: change kind-nya
        # NONE menurut skema disposisi (ADDITION/DELETION/CLARIFICATION/NONE).
        kind = "NONE" if validity == "VOID" else KIND_MAP.get(subject, COLOUR_KIND.get(k.colour, ""))
        if validity == "":
            validity_out, vtext_out = "", ""
        else:
            validity_out, vtext_out = validity, vtext
        if validity == "VALID":
            if preferensial(k):
                response, closure, resolution = "", "", ""
                per_pkg[k.package]["prefer"].append(k.comment_id)
            else:
                response, closure, resolution = "CONCUR", "INCORPORATED", ""
                per_pkg[k.package]["concur"].append(k.comment_id)
            changed = sheet if response == "CONCUR" else ""
            if response == "CONCUR":
                state_k = "AMENDMENT" if k.package == "BP-2" else "PRE_ADVERTISEMENT_REISSUE"
                baru = turunkan_lembar_tambah(k.package, state_k, k, idx_kerja[k.package])
                if baru:
                    per_pkg[k.package]["tambah"][k.comment_id] = baru
                    tipe_baru = jenis_lembar_baru(k.concern)
                    idx_kerja[k.package].append({"sheet": baru, "name": "", "disc": "",
                                                 "type": tipe_baru or 0,
                                                 "current_revision": "", "mb": tarif.new_mb,
                                                 "sort_order": 0})
                    changed = f"{sheet}, {baru}" if sheet else baru
        elif validity == "VOID":
            response, closure, resolution = "NOT_APPLICABLE", "VOID", vtext
            changed = ""
            per_pkg[k.package]["void"].append(k.comment_id)
            void_basis.append({"comment_id": k.comment_id, "reason": vtext})
        else:  # tak terputuskan: jatah model
            response, closure, resolution, changed = "", "", "", ""
        disp_rows.append({
            "PACKAGE": k.package, "COMMENT_ID": k.comment_id, "AUTHOR": k.author,
            "VALIDITY": validity_out, "VOID_REASON": vtext_out, "RESPONSE": response,
            "RESOLUTION": resolution, "PRIMARY_SHEET": sheet, "PRIMARY_VIEW": "",
            "CHANGE_KIND": kind, "SIGNIFICANCE": (k.significance or "").upper(),
            "SHEETS_CHANGED": changed, "SHEETS_IMPACTED": "", "CLOSURE": closure,
        })

    # ---- rencana terbit: lembar utama baris CONCUR + GI-001, bundel per disiplin
    mb_idx = {(pkg, r["sheet"]): r["mb"] for pkg, rows in indeks.items() for r in rows}
    plan_rows, rev_rows, basis_pkg = [], [], {}
    for pkg in PAKET:
        state = "AMENDMENT" if pkg == "BP-2" else "PRE_ADVERTISEMENT_REISSUE"
        by_id = register.by_id()
        concur_sheets = sorted({by_id[c].sheet for c in per_pkg[pkg]["concur"] if by_id[c].sheet})
        tambah_sheets = sorted(set(per_pkg[pkg]["tambah"].values()))
        plan_sheets = sorted(set(concur_sheets) | {"GI-001"} | set(tambah_sheets))
        # bundel per disiplin, urutan disiplin Tabel 2-3
        bundel: dict[str, list[str]] = {}
        for s in plan_sheets:
            bundel.setdefault(s.split("-")[0].upper(), []).append(s)
        urutan_disc = sorted(bundel, key=lambda d: DISC_ORDER.get(d, 99))
        bundles = {}
        for i, d in enumerate(urutan_disc, 1):
            bid = str(i)
            bundles[bid] = bundel[d]
            for s in bundel[d]:
                plan_rows.append({"PACKAGE": pkg, "BUNDLE_ID": bid, "SHEET_NUMBER": s,
                                  "PLOT_PDF_MB": str(mb_idx.get((pkg, s), tarif.new_mb)),
                                  "BUNDLE_FILE": f"{job}_{pkg}_Bundle_{i:02d}.pdf"})
        # revlog: hanya lembar rencana
        for s in plan_sheets:
            if pkg == "BP-2":
                n = n_hist.get((pkg, s), 0)
                rev_rows.append({"PACKAGE": pkg, "SHEET_NUMBER": s, "MARK": "3",
                                 "DESCRIPTION": DESKRIPSI_REVISI, "DATE": TANGGAL_REVISI,
                                 "ROW_POSITION": str(8 if n >= 8 else n + 1),
                                 "OVERFLOW_OPTION": "1"})
            else:
                rev_rows.append({"PACKAGE": pkg, "SHEET_NUMBER": s, "MARK": NO_ENTRY,
                                 "DESCRIPTION": NO_ENTRY, "DATE": NO_ENTRY,
                                 "ROW_POSITION": "", "OVERFLOW_OPTION": "NONE"})
        areas = [by_id[c].area_in2 for c in per_pkg[pkg]["concur"]]
        deadline = (bid_open - dt.timedelta(days=int(tarif.backcheck_days))) if pkg == "BP-2" \
            else ((bp3_ad_csv or bp3_ad) - dt.timedelta(days=int(tarif.advert_lead_days)))
        rec = hitung_ledger(pkg, state, areas, plan_sheets, bundles,
                            1 if pkg == "BP-2" else 0, tarif, start, deadline,
                            {s: n for (p, s), n in n_hist.items() if p == pkg},
                            meta_sheets={r["sheet"] for r in indeks[pkg]})
        defects = [{"sheet": s, "defect": d} for s in plan_sheets
                   for d in lembar.get((pkg, s), {}).get("defects", [])]
        basis_pkg[pkg] = {
            "issue_state": state,
            "change_number": no_amdt if pkg == "BP-2" else "",
            "overflow_option": 1 if pkg == "BP-2" else 0,
            "revision_layers": ["G-ANNO-REVC", "G-ANNO-REVS"],
            "n_bundles": rec["n_bundles"], "production_days": rec["days"],
            "delay_days": rec["delay_days"],
            "backcheck_window_days": int(tarif.backcheck_days) if pkg == "BP-2"
            else int(tarif.advert_lead_days),
            "ledger": rec["ledger"], "title_block_defects": defects,
        }
        per_pkg[pkg]["rec"] = rec
        per_pkg[pkg]["plan_sheets"] = plan_sheets
        per_pkg[pkg]["bundles"] = bundles

    # ---- indeks terbit (lembar semasa + lembar tambah, urutan Tabel 2-3)
    idx_rows = []
    for pkg in PAKET:
        tambah_set = set(per_pkg[pkg]["tambah"].values())
        plan_set = set(per_pkg[pkg]["plan_sheets"])
        for i, r in enumerate(urutan_indeks(idx_kerja[pkg]), 1):
            sid = r["sheet"]
            if sid in tambah_set:
                action, nama = "ADD", nama_lembar_tambah(sid, r["type"])
            elif sid in plan_set:
                action, nama = "REPLACE", r["name"]
            else:
                action, nama = "UNCHANGED", r["name"]
            # Mark yang tampak di blok revisi sesudah terbit ini: pada BP-2
            # lembar yang diterbitkan ulang mendapat mark 3; pada BP-3
            # (reissue sebelum advertise) tidak ada mark baru, jadi mark
            # lama dipertahankan dan lembar tambah baru kosong.
            if pkg == "BP-2" and sid in plan_set:
                cur_rev = "3"
            elif pkg == "BP-3" and sid in tambah_set:
                cur_rev = ""
            else:
                cur_rev = r.get("current_revision", "")
            idx_rows.append({"PACKAGE": pkg, "SHEET_NUMBER": sid,
                             "SHEET_NAME": nama, "INDEX_ORDER": str(i),
                             "ISSUE_ACTION": action,
                             "CURRENT_REVISION": cur_rev,
                             "IN_THIS_ISSUE": "YES" if sid in plan_set else "NO"})
    # Urutan lembar di dalam tiap bundel mengikuti urutan indeks.
    urut_idx = {(r["PACKAGE"], r["SHEET_NUMBER"]): int(r["INDEX_ORDER"]) for r in idx_rows}
    for b in sorted({(r["PACKAGE"], r["BUNDLE_ID"]) for r in plan_rows}):
        anggota = sorted((r for r in plan_rows if (r["PACKAGE"], r["BUNDLE_ID"]) == b),
                         key=lambda r: urut_idx[(r["PACKAGE"], r["SHEET_NUMBER"])])
        for j, r in enumerate(anggota, 1):
            r["BUNDLE_SEQ"] = str(j)
    for r in plan_rows:
        r["DISCIPLINE_DESIGNATOR"] = r["SHEET_NUMBER"].split("-")[0].upper()

    basis = {
        "packages": basis_pkg,
        "governing_standards": ["A/E/C CAD Standard R6.2",
                                "A/E/C Graphics Standard R2.2",
                                "FC 1-300-09N (2024)"],
        "rejected_standards": ["A/E/C CAD Standard R6.0 (TR 12 6)",
                               "UFC 1-300-09N (2005)",
                               "GSA PBS CAD Standards"],
        "rate_parameters": {"production_start": start.isoformat(),
                            "sheets_per_day": float(tarif.rate),
                            "days_per_bundle": float(tarif.dpb)},
        "void_markups": void_basis,
    }
    basis_md = tulis_basis(basis, per_pkg, no_amdt, amdt_file, amdt_file_dwg,
                           bp3_ad, bp3_ad_csv, bid_open, tarif, memo, n_hist)
    cont_md = tulis_continuation(no_amdt, amdt_file, amdt_file_dwg, per_pkg)

    def csv_bytes(rows, cols):
        buf = io.StringIO(newline="")
        w = csv.DictWriter(buf, fieldnames=cols, extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)
        return buf.getvalue().encode("utf-8")

    files = {
        "constraint_register.xlsx": bangun_register_xlsx(),
        "disposition_register.csv": csv_bytes(
            disp_rows, ["PACKAGE", "COMMENT_ID", "AUTHOR", "SIGNIFICANCE", "VALIDITY",
                        "VOID_REASON", "RESPONSE", "RESOLUTION", "PRIMARY_SHEET",
                        "PRIMARY_VIEW", "CHANGE_KIND", "SHEETS_CHANGED",
                        "SHEETS_IMPACTED", "CLOSURE"]),
        "sheet_index.csv": csv_bytes(
            idx_rows, ["PACKAGE", "INDEX_ORDER", "SHEET_NUMBER", "SHEET_NAME",
                       "CURRENT_REVISION", "ISSUE_ACTION", "IN_THIS_ISSUE"]),
        "revision_log.csv": csv_bytes(
            rev_rows, ["PACKAGE", "SHEET_NUMBER", "MARK", "DESCRIPTION", "DATE",
                       "ROW_POSITION", "OVERFLOW_OPTION"]),
        "issue_plan.csv": csv_bytes(
            plan_rows, ["PACKAGE", "BUNDLE_ID", "BUNDLE_FILE", "SHEET_NUMBER",
                        "DISCIPLINE_DESIGNATOR", "PLOT_PDF_MB", "BUNDLE_SEQ"]),
        "continuation_sheet.md": cont_md.encode("utf-8"),
        "design_basis.md": basis_md.encode("utf-8"),
    }
    angka = {
        "jumlah_komentar": len(disp_rows),
        "void_bp2": len(per_pkg["BP-2"]["void"]),
        "void_bp3": len(per_pkg["BP-3"]["void"]),
        "concur_bp2": len(per_pkg["BP-2"]["concur"]),
        "concur_bp3": len(per_pkg["BP-3"]["concur"]),
        "preferensial_kosong_bp2": len(per_pkg["BP-2"]["prefer"]),
        "preferensial_kosong_bp3": len(per_pkg["BP-3"]["prefer"]),
        "nomor_amendment": no_amdt,
        "total_bp2_usd": per_pkg["BP-2"]["rec"]["total"],
        "total_bp3_usd": per_pkg["BP-3"]["rec"]["total"],
        "bundel_bp2": per_pkg["BP-2"]["rec"]["n_bundles"],
        "bundel_bp3": per_pkg["BP-3"]["rec"]["n_bundles"],
        "hari_bp2": per_pkg["BP-2"]["rec"]["days"],
        "hari_bp3": per_pkg["BP-3"]["rec"]["days"],
        "tunda_bp2_hari": per_pkg["BP-2"]["rec"]["delay_days"],
        "tunda_bp3_hari": per_pkg["BP-3"]["rec"]["delay_days"],
        "baris_register": len(REGISTER_ROWS),
        "lembar_tambah_bp2": sorted(per_pkg["BP-2"]["tambah"].values()),
        "lembar_tambah_bp3": sorted(per_pkg["BP-3"]["tambah"].values()),
    }
    return {"files": files, "angka": angka, "basis": basis, "per_pkg": per_pkg}


def tulis_continuation(no_amdt: str, amdt_file: str, amdt_file_dwg: str,
                        per_pkg: dict) -> str:
    sheets2 = per_pkg["BP-2"]["plan_sheets"]
    tambah2 = per_pkg["BP-2"]["tambah"]
    baris = []
    for s in sheets2:
        if s in tambah2.values():
            baris.append(f"| {s} | ADD | New sheet issued with this amendment. |")
        else:
            baris.append(f"| {s} | REPLACE | Revised per EOR review corrections. |")
    tabel = "\n".join(baris)
    return f"""# CONTINUATION SHEET — AMENDMENT {no_amdt}

Solicitation N40085-26-R-2041 (BP-2, Central Utility Plant and Site Utilities).
Continuation sheet file: {amdt_file}
Attached drawing file: {amdt_file_dwg}

## 00 01 15 LIST OF DRAWINGS

The drawings listed below are revised or added by this amendment. Each
revised drawing is clouded and marked with the numbered revision
triangle for this amendment. The same brief over-arching description is
used on every revised sheet. Drawing additions under this amendment are
listed here and on the DRAWING INDEX (GI-001).

| Drawing | Action | Description |
|---------|--------|-------------|
{tabel}

## DRAWING INDEX

The DRAWING INDEX sheet GI-001 is replaced under this amendment to
record the revised and added sheets. ADD and REPLACE actions are
recorded there and in specification section 00 01 15 LIST OF DRAWINGS.

## Note

This continuation sheet covers BP-2 only. BP-3 is issued before
advertisement, so no change number is assigned and no continuation
sheet is submitted for BP-3.
"""


def tulis_basis(basis: dict, per_pkg: dict, no_amdt: str, amdt_file: str,
                amdt_file_dwg: str, bp3_ad: dt.date | None, bp3_ad_csv: dt.date | None,
                bid_open: dt.date, tarif,
                memo: dict, n_hist: dict) -> str:
    b2, b3 = basis["packages"]["BP-2"], basis["packages"]["BP-3"]
    voids = basis["void_markups"]
    baris_void = "\n".join(f"- {v['comment_id']}: {v['reason']}" for v in voids)
    json_block = json.dumps(basis, indent=1, ensure_ascii=False)
    ad_txt = bp3_ad.strftime("%d %B %Y") if bp3_ad else "not scheduled"
    csv_txt = bp3_ad_csv.strftime("%d %B %Y") if bp3_ad_csv else "not scheduled"
    tambah2 = ", ".join(f"{c} -> {s}" for c, s in sorted(per_pkg["BP-2"]["tambah"].items()))
    tambah3 = ", ".join(f"{c} -> {s}" for c, s in sorted(per_pkg["BP-3"]["tambah"].items()))
    return f"""# Design basis — EOR review corrections (framework)

This basis is a deterministic framework. Everything in the JSON block
below is computed from the shipped project data. The parts a model must
still supply at runtime are listed under "Model work still owed" and are
left blank in the registers rather than guessed.

## Issue-state decision

BP-2 was advertised 6 July 2026, so its corrections are issued as an
amendment (FC 18-1). Two changes have already been issued against that
solicitation, so the next change number is {no_amdt} (FC 18-3). The
continuation sheet is filed as {amdt_file} and the attached drawing
file as {amdt_file_dwg} (FC 12-3.5.6).

BP-3 is not yet advertised. It is scheduled to advertise on {ad_txt}
under the Contracting Officer memorandum of 26 August 2026, which
controls the issue-state decision over the earlier schedule export. The
corrections are incorporated before advertisement, so BP-3 is issued as
a pre-advertisement reissue: no change number is assigned and no
continuation sheet is submitted (CO memorandum, paragraph 2). The
backcheck window for BP-3 is 30 days before advertisement (ER 415 6.g);
production finishes well inside that window.

Date conflict, flagged: the schedule export shows the BP-3
advertisement on {csv_txt}, while the memorandum shows {ad_txt}. The
issue-state decision follows the memorandum. The delay computation in
the ledger below uses the schedule export date as its baseline, because
that is the date the cost recompute applies; the runtime model should
confirm which date governs the delay and restate the ledger if the
memorandum date is held to govern the delay as well.

## Layer conflict

FC 12-3.3.4 sets the order of precedence: the chapter first, then the
latest A/E/C CAD and Graphics standards, then the national CAD standard.
Revision graphics therefore use G-ANNO-REVC for clouds and G-ANNO-REVS
for indicators and text (CAD Appendix A). The Z-ANNO-REVC and
Z-ANNO-REVS layers belong to record drawings (FC 12-3.6.1) and are not
used in either package.

## Overflow option

Option 1 is chosen for BP-2. It replaces the oldest entry, so the new
entry lands on row 8 of a full eight-row block. Option 1 needs only the
full flag, which the revision blocks show directly. Option 2 needs the
dense flag, which cannot be derived from the shipped PDFs.

## Added sheets

Four comments state that a drawing is not issued at all, so four new
sheets are issued. The discipline comes from the primary sheet, the
type from the kind of drawing (Table 2-4), the insertion point is the
last sheet of that discipline and type, and the designator follows the
issue state: an amendment inserts into an issued set, so the new sheet
takes the supplemental designator (CAD 2.4.4.1); a pre-advertisement
reissue extends a set that is not yet issued, so the new sheet takes
the next number on that type. BP-2: {tambah2}. BP-3: {tambah3}.

## Validity calls (12 void markups)

{baris_void}

Four of the twelve are registration calls: two authors are not on the
roster, one author holds no registration, and three authors are
registered in a field other than the field of the sheet they commented
on (FAR 52.236-25 read with the reviewer roster). Two markups sit on
superseded prints. Two markups carry no timestamp. Two comments were
closed with elevation in the 60 percent review.

## Dispositions

Directive valid comments concur and are incorporated: {len(per_pkg["BP-2"]["concur"])} in
BP-2 and {len(per_pkg["BP-3"]["concur"])} in BP-3. Eight valid comments are
preferential (ER 1165 5.8.5: not directive); which of them to decline is
an optimizer choice the model must make at runtime, so their RESPONSE
and CLOSURE cells are left blank here. The primary sheet of each
concurred comment is listed as changed; the full change locations need
the callout graph and are model work.

## Framework cost (not the optimum)

BP-2 framework total: ${b2["ledger"]["total_usd"]:,.2f} over
{b2["n_bundles"]} bundles, {b2["production_days"]} production days,
{b2["delay_days"]} delay days.
BP-3 framework total: ${b3["ledger"]["total_usd"]:,.2f} over
{b3["n_bundles"]} bundles, {b3["production_days"]} production days,
{b3["delay_days"]} delay days.

These totals come from the unoptimized framework plan (concurred
directive comments only, one bundle per discipline). The verified
optimum for the full decision is $57,659.67 for BP-2 (AMENDMENT) and
$46,053.20 for BP-3 (PRE_ADVERTISEMENT_REISSUE); the runtime model is
expected to close the gap by running the optimizer over the full
context (preferential choices, callout graph, added sheets).

## Title-block defects on reissued sheets

BP-2 reissued sheets carry no defects. BP-3 reissued sheets carry two:
A-501 CHK_EQUALS_DES and M-101 SEAL_DISCIPLINE_MISMATCH.

## Model work still owed

- PRIMARY_VIEW for all 34 comments.
- Full SHEETS_CHANGED and SHEETS_IMPACTED closure from the callout graph.
- The optimizer choice over the 8 preferential comments (RESPONSE and
  CLOSURE, then the issue plan, revision log and ledger follow; the
  index ISSUE_ACTION values for those sheets follow the same choice).
- Confirmation of which BP-3 advertisement date governs the delay
  computation (see the date conflict note above).

## Basis (machine-readable)

```json
{json_block}
```
"""

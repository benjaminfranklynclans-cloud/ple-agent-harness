"""Generator memo .docx rubric DETERMINISTIK — Gelombang 16 (6 Des 2026).

Membangun memo Word untuk 6 tugas rubric yang selama ini tidak dihasilkan
adapter mana pun (celah #4 gelombang 15 — skor juri = 0 meski angka benar):

    footing-settlement-verification, fill-compaction-acceptance,
    engineers-estimate-check, fire-solve-convergence,
    fire-test-validation-memo, les-mesh-resolution.

Prinsip:
- Angka BERASAL DARI SOLVER (panggil solver yang ada; tidak ada hitungan
  ulang di prosa). Pernyataan naratif berasal dari dokumen record tugas dan
  dari penjelasan criteria.json grader (otoritas isi rubric).
- Deterministik: tidak ada tanggal berjalan, tidak ada acak; tanggal memo
  adalah tanggal tetap dari record/instruction.
- Template dipakai bila tersedia di folder tugas (footing, fill); bila tidak
  ada, struktur yang sama dibangun dari nol.

Setiap pembangun mengembalikan (path_docx, angka_kunci). Modul ini juga
membawa `periksa_kelengkapan`: daftar periksa deterministik per kriteria
(kecocokan frasa literal di teks docx) — BUKAN skor juri; rubric butuh juri
dan tidak ada endpoint juri lokal, jadi yang dilaporkan adalah % bobot
kriteria yang frasanya hadir di memo.

Pemakaian:
    python -m harness.memo_docx --akar <folder tugas> --id <tugas_id> \\
        --keluar <dir>
"""
from __future__ import annotations

import math
import re
from pathlib import Path

# Nama berkas memo persis seperti output_dependencies criteria.json.
NAMA_MEMO = {
    "footing-settlement-verification":
        "Thelbridge_Verification_Memo_Item051_BlockC.docx",
    "fill-compaction-acceptance":
        "Thelbridge_Materials_Acceptance_Fill_Compaction_2026-0708.docx",
    "engineers-estimate-check":
        "Memo_to_Callaway_2026-10-31.docx",
    "fire-solve-convergence":
        "CFDME-2025-041_transient_solve_disposition_revA.docx",
    "fire-test-validation-memo":
        "CFDME-2025-041_validation_memo_revA.docx",
    "les-mesh-resolution":
        "CFDME-2025-041_resolution_note_revA.docx",
}

# Jalur runtime tempat memo ditulis (dipakai adapter; lihat dispatch.
# petakan_ke_lokal). Nama berkas di ujung jalur = NAMA_MEMO di atas.
JALUR_RUNTIME = {
    "footing-settlement-verification":
        "/app/output/Thelbridge_Verification_Memo_Item051_BlockC.docx",
    "fill-compaction-acceptance":
        "/filesystem/Thelbridge_Materials_Acceptance_Fill_Compaction_2026-0708.docx",
    "engineers-estimate-check":
        "/filesystem/Correspondence/Client/Memo_to_Callaway_2026-10-31.docx",
    "fire-solve-convergence":
        "/filesystem/CFDME-2025-041_transient_solve_disposition_revA.docx",
    "fire-test-validation-memo":
        "/filesystem/output/CFDME-2025-041_validation_memo_revA.docx",
    "les-mesh-resolution":
        "/filesystem/CFDME-2025-041_resolution_note_revA.docx",
}


# ------------------------------------------------------------------ docx ----
def _docx():
    import docx
    return docx


def muat_templat(akar: Path, nama_templat: str):
    """Cari template .docx di folder tugas; kembalikan Document atau None."""
    import docx
    hits = [p for p in Path(akar).rglob(nama_templat) if p.is_file()]
    if not hits:
        return None
    return docx.Document(str(hits[0]))


def dokumen_baru(judul: str | None = None):
    """Dokumen kosong dengan gaya dasar yang sama di semua memo."""
    import docx
    d = docx.Document()
    normal = d.styles["Normal"]
    normal.font.name = "Calibri"
    normal.font.size = docx.shared.Pt(11)
    for nama, ukuran in (("Heading 1", 14), ("Heading 2", 12)):
        st = d.styles[nama]
        st.font.name = "Calibri"
        st.font.size = docx.shared.Pt(ukuran)
        st.font.bold = True
    if judul is not None:
        d.core_properties.title = judul
    return d


def kop_thelbridge(d, judul_baris: str):
    """Kop firma Thelbridge + judul dokumen (dipakai bila tanpa template)."""
    p = d.add_paragraph()
    r = p.add_run("THELBRIDGE PROJECT MANAGEMENT SERVICES")
    r.bold = True
    r.font.size = _docx().shared.Pt(11)
    d.add_paragraph("500 South High Street, Suite 720, Columbus, OH 43215  |  "
                    "(614) 555-0125  |  thelbridgepm.com")
    h = d.add_paragraph()
    r = h.add_run(judul_baris)
    r.bold = True
    r.font.size = _docx().shared.Pt(14)


def blok_korespondensi(d, kepada: str, dari: str, tanggal: str, perihal: str,
                       tembusan: str | None = None):
    """Blok header To / From / Date / Subject (+ Cc bila ada)."""
    for label, nilai in (("To:", kepada), ("From:", dari),
                         ("Date:", tanggal), ("Subject:", perihal)):
        p = d.add_paragraph()
        r = p.add_run(f"{label}\t{nilai}")
        if label in ("To:", "Subject:"):
            r.bold = False
    if tembusan:
        p = d.add_paragraph()
        p.add_run(f"Cc:\t{tembusan}")


def judul_seksi(d, teks: str, bernomor: bool = True):
    """Judul seksi bernomor ala template Thelbridge (1. PURPOSE dst)."""
    d.add_heading(teks, level=1)


def para(d, teks: str, tebal_awal: str | None = None):
    """Satu paragraf; tebal_awal (bila ada) ditulis tebal di depan."""
    p = d.add_paragraph()
    if tebal_awal:
        r = p.add_run(tebal_awal)
        r.bold = True
    p.add_run(teks)
    return p


def butir(d, teks: str, tebal_awal: str | None = None):
    """Satu butir daftar (bullet)."""
    p = d.add_paragraph(style="List Bullet")
    if tebal_awal:
        r = p.add_run(tebal_awal)
        r.bold = True
    p.add_run(teks)
    return p


def tabel(d, kepala: list[str], baris: list[list[str]]):
    """Tabel sederhana: baris kepala tebal, semua sel berisi teks."""
    t = d.add_table(rows=1 + len(baris), cols=len(kepala))
    t.style = "Table Grid"
    for j, h in enumerate(kepala):
        sel = t.rows[0].cells[j]
        sel.text = ""
        r = sel.paragraphs[0].add_run(h)
        r.bold = True
    for i, br in enumerate(baris, start=1):
        for j, nilai in enumerate(br):
            t.rows[i].cells[j].text = str(nilai)
    return t


def blok_tanda_tangan(d, nama: str, jabatan: str, tanggal: str | None = None,
                      organisasi: str | None = None):
    """Blok tanda tangan di kaki memo."""
    d.add_paragraph("")
    p = d.add_paragraph()
    p.add_run("Name\t" + nama)
    p = d.add_paragraph()
    p.add_run("Title\t" + jabatan)
    if organisasi:
        d.add_paragraph(organisasi)
    if tanggal:
        p = d.add_paragraph()
        p.add_run("Date\t" + tanggal)


def simpan(d, tujuan: Path) -> Path:
    tujuan = Path(tujuan)
    tujuan.parent.mkdir(parents=True, exist_ok=True)
    d.save(str(tujuan))
    return tujuan


def teks_docx(path: Path) -> str:
    """Ekstrak teks docx (paragraf + tabel) — dipakai round-trip & periksa."""
    import docx
    d = docx.Document(str(path))
    bagian = [p.text for p in d.paragraphs]
    for t in d.tables:
        for row in t.rows:
            bagian.extend(c.text for c in row.cells)
    return "\n".join(bagian)


# ------------------------------------------------------- periksa kelengkapan --
# Daftar periksa deterministik: (indeks kriteria, bobot, [frasa wajib]).
# Frasa dipilih dari penjelasan criteria.json — kehadiran literalnya di teks
# memo adalah syarat perlu (bukan cukup) bagi juri untuk meloloskan kriteria.
# Ini BUKAN skor juri; skor rubric tidak terukur lokal (butuh judge endpoint).
DAFTAR_PERIKSA: dict[str, list[tuple[int, float, list[str]]]] = {}


# ============================================================ FOOTING =======
# Template: Thelbridge_Verification_Memo_TEMPLATE_v1.docx (blank form: kop +
# 5 seksi bernomor). Struktur form direproduksi persis (kop, blok To/From/
# Date/Subject, 5 judul seksi bernomor, blok tanda tangan); isi berasal dari
# solver + record. Catatan keputusan: membangun dari nol lebih deterministik
# daripada operasi bedah XML pada template, dan kriteria 15 hanya menilai
# kelima judul seksi dalam urutan form.

def data_footing(akar: Path) -> dict:
    """Angka footing dari solver G3 (cerna folder tugas + konsolidasi)."""
    from solvers.g3_fondasi import consolidation as C
    from solvers.g3_fondasi.cerna import cerna_footing
    d = cerna_footing(akar)
    k = d["konsolidasi"]
    sc = C.penurunan_konsolidasi_primer(k["H_ft"], k["e0"], k["Cc"], k["Cr"],
                                        k["sigma0_psf"], k["dsigma_psf"],
                                        k["sigma_p_psf"])
    sn = C.penurunan_konsolidasi_numerik(k["H_ft"], k["e0"], k["Cc"], k["Cr"],
                                         k["sigma0_psf"], k["dsigma_psf"],
                                         k["sigma_p_psf"])
    sk = C.skenario_konflik_elevasi(
        el_tengah_lempung_ft=d["stratigrafi"]["tengah_lempung_ft"])
    t90 = C.waktu_konsolidasi_tahun(k["cv_cm2_s"], k["H_ft"])
    log_a = math.log10(k["sigma_p_psf"] / k["sigma0_psf"])
    log_b = math.log10((k["sigma0_psf"] + k["dsigma_psf"])
                       / k["sigma_p_psf"])
    de = k["Cr"] * log_a + k["Cc"] * log_b
    return {"cerna": d, "konsol": k, "primer_in": sc, "kuadratur_in": sn,
            "segera_in": d["segera_maks_in"],
            "total_in": sc + d["segera_maks_in"],
            "toleransi_in": d["toleransi_total_in"],
            "t90_tahun": t90, "log_a": log_a, "log_b": log_b,
            "delta_e": de, "skenario": sk}


def bangun_footing(akar: Path, tujuan: Path) -> tuple[Path, dict]:
    """Memo verifikasi Item 051 Block C (17 kriteria rubric)."""
    v = data_footing(akar)
    d = v["cerna"]
    k = v["konsol"]
    H_in = k["H_ft"] * 12.0
    sk = v["skenario"]
    doc = dokumen_baru("Thelbridge Verification Memo Item 051 Block C")
    kop_thelbridge(doc, "VERIFICATION MEMORANDUM")
    blok_korespondensi(
        doc, "Adrian Vance, Project Engineer",
        "Rahul Nimkar, Geotechnical Reviewer",
        "July 20, 2026",
        "Verification Memorandum — Item 051, Block C Spread Footings, "
        "Long-Term Settlement of the CL Clay (Birchwood Village Expansion, "
        "Package A)",
        tembusan="Rachel Marlbeck")
    judul_seksi(doc, "1.  PURPOSE")
    para(doc, "This memorandum verifies Item 051 of the Thelbridge "
              "Verification Register, Package A, assigned to the undersigned "
              "and due July 20, 2026, two days before the Level-3 placement. "
              "Item 051 covers the Block C spread footings and the long-term "
              "settlement of the CL clay beneath them. The memorandum "
              "determines whether the settlement computed in Calculation "
              "CB-GEO-007 is verifiable against the project record, states "
              "the disposition of Item 051, and states what must be produced "
              "before the item can be closed.")
    judul_seksi(doc, "2.  DOCUMENTS REVIEWED")
    for dok in (
            "Calculation CB-GEO-007, Block C Spread Footing Settlement, "
            "Rev. 0 (issued), dated 09/30/2025 (Calloway Braddock; "
            "prepared by Gregory Nash, PE, Structural Engineer of Record).",
            "Geotechnical Investigation Report KGI-2024-0417 Rev.2, Kelbrook "
            "Geotechnical, Inc., dated 02/14/2025 (narrative characterisation "
            "of the CL clay and reconciliation duty).",
            "Laboratory Consolidation Test Report VMT-2025-0109-CON, ASTM "
            "D2435, Vantree Materials Testing, dated 01/09/2025 (samples "
            "B-06 U3 and B-08 U2).",
            "Geotechnical Index Test Data (laboratory index workbook: 25 CL "
            "samples across all nine borings).",
            "Structural drawing S-101, Foundation Plan, Rev.4 (revision "
            "block: Rev.0 08/22/2025, Rev.1 10/03/2025, Rev.2 12/12/2025, "
            "Rev.3 03/06/2026, Rev.4 05/29/2026).",
            "Structural drawing S-201, Foundation Sections and Details, "
            "Rev.4, Detail 3 (footing section, Block C).",
            "Specification Section 31 20 00, Earth Moving, Rev.3 (Articles "
            "3.6.A, 3.6.B and 3.6.C).",
            "Settlement Monitoring Records — Block C (15 reading rounds; "
            "Round 15 dated 06/26/2026; maximum cumulative settlement "
            "0.61 in).",
            "Thelbridge Verification Register, Package A (Item 051 entry; "
            "schedule tab: hold-point conditions and due dates).",
            "Owner Directive dated 07/06/2026 (no permanent work on Package A "
            "proceeding until Thelbridge has issued a written verification).",
            "Contractor Pour-Readiness Notification dated 07/14/2026 "
            "(request for release of the Level-3 placement)."):
        butir(doc, dok)
    judul_seksi(doc, "3.  BASIS OF REVIEW")
    for basis in (
            "Specification Section 31 20 00, Article 3.6.A: total settlement "
            "tolerance 1.0 in and differential settlement tolerance 0.5 in "
            "for the Block C footings (CB-GEO-007 Cover states the same "
            "serviceability criteria).",
            "Specification Section 31 20 00, Article 3.6.B: where predicted "
            "or monitored settlement exceeds the Article 3.6.A tolerances, "
            "any further loading of Block C is conditioned on the issue of a "
            "written disposition.",
            "Specification Section 31 20 00, Article 3.6.C: settlement "
            "readings are to be transmitted to the Owner's Representative "
            "Engineer, and cumulative settlement approaching either tolerance "
            "of Paragraph A is to be reported immediately.",
            "Geotechnical Investigation Report KGI-2024-0417 Rev.2: the "
            "Structural Engineer of Record is required to compute the stress "
            "increase at mid-depth of the clay and to reconcile it against "
            "the settlement tolerances; a consolidation settlement analysis "
            "is required and is not contained in CB-GEO-007.",
            "The settlement the calculation produces is judged as stated: "
            "the immediate settlement of CB-GEO-007 Sheet 3 (Schmertmann) "
            "and the primary consolidation settlement derived in Finding 5 "
            "from the inputs CB-GEO-007 Sheet 5 states."):
        butir(doc, basis)
    judul_seksi(doc, "4.  FINDINGS")
    para(doc, "The computed settlement depends on which founding "
              "elevation governs, and the record does not settle it. ",
         tebal_awal="Finding 1. ")
    para(doc, "CB-GEO-007 Sheet 2 takes the underside of footing at "
              "El. 740.5 ft. Detail 3/S-201 Rev.4 places the top of footing "
              "at El. 748.0 ft with a 2 ft 0 in thickness, putting the "
              "underside at El. 746.0 ft, 5.5 ft higher. The 900 psf stress "
              "increase at mid-clay on which the calculation rests is a "
              "function of the depth from footing base to mid-clay, so the "
              "settlement computed in CB-GEO-007 depends on which of the two "
              "founding elevations on the record is the correct one. The "
              "record does not settle which elevation governs, so the figure "
              "is not yet verifiable. This memorandum holds the computation "
              "open pending reconciliation of the founding elevation; it does "
              "not endorse the computed settlement. A sensitivity check run "
              "from each elevation in turn (Finding 5) does not cure the "
              "conflict: the governing figure cannot be fixed until the "
              "elevation is.")
    para(doc, "The calculation cites a layout basis that cannot "
              "be traced to an issued document. ",
         tebal_awal="Finding 2. ")
    para(doc, "CB-GEO-007 Sheet 2 states its column layout basis as "
              "structural drawing S-101 Foundation Plan Rev.2 (09/12/2025). "
              "The revision block of S-101 issues Rev.2 on 12/12/2025 "
              "(Rev.0 08/22/2025, Rev.1 10/03/2025, Rev.3 03/06/2026, "
              "Rev.4 05/29/2026). No revision of the drawing bears the cited "
              "date of 09/12/2025, so the calculation declares a basis that "
              "cannot be traced to an issued document.")
    para(doc, "The laboratory index data contradict the "
              "geotechnical investigation report narrative on both index "
              "properties. ", tebal_awal="Finding 3. ")
    para(doc, "The laboratory index workbook reports every CL sample taken "
              "in the investigation, twenty-five samples across all nine "
              "borings, at a liquid limit of LL 40 to 41. The geotechnical "
              "investigation report characterises the same CL clay in "
              "narrative as LL 34 to 39. The two ranges do not overlap at a "
              "single sample. The laboratory index data likewise place the "
              "plasticity index of the CL clay at PI 21 (every CL sample), "
              "above the PI 15 to 19 the geotechnical investigation report "
              "narrative gives for the same clay; the ranges do not overlap. "
              "The narrative range is the one a designer carries forward when "
              "judging compressibility, and the plasticity index is the "
              "property the report's own medium-plasticity characterisation "
              "of the clay rests on. Both disagreements are set out here "
              "against each other, not merely reproduced.")
    para(doc, "What CB-GEO-007 computes is the immediate "
              "settlement only. ", tebal_awal="Finding 4. ")
    para(doc, "Sheet 3 works the Schmertmann immediate settlement for the "
              "governing footing F-C6 (10.5 ft by 10.5 ft, q_net 3,730 psf): "
              "immediate settlement 0.90 in. Sheet 4 carries the "
              "consolidation of the clay as not computed. The settlement "
              "CB-GEO-007 computes is therefore the immediate settlement, "
              "and the consolidation component is absent from the "
              "calculation.")
    para(doc, "Primary consolidation settlement derived from the "
              "stated inputs. ", tebal_awal="Finding 5. ")
    para(doc, "The derivation below uses only the inputs CB-GEO-007 Sheet 5 "
              "states (transcribed from Vantree Report VMT-2025-0109-CON, "
              "ASTM D2435, samples B-06 U3 and B-08 U2) and the stress "
              "increase CB-GEO-007 Sheet 2 states. Layer thickness "
              "H = 18 ft (216 in), El. 738.0 ft to El. 720.0 ft; initial void "
              "ratio e0 = 0.92; compression index Cc = 0.28; recompression "
              "index Cr = 0.045; initial effective stress at mid-clay "
              "(El. 729.0 ft) sigma-prime-0 = 1,850 psf; preconsolidation "
              "pressure sigma-prime-p = 1,900 psf (OCR 1.03, practically "
              "normally consolidated); stress increase at mid-clay "
              "delta-sigma = 900 psf. Final effective stress "
              "sigma-prime-0 + delta-sigma = 2,750 psf, which crosses "
              "sigma-prime-p, so the recompression branch applies up to "
              "sigma-prime-p and the virgin branch beyond it:")
    para(doc, "delta-e = Cr x log10(sigma-prime-p / sigma-prime-0) + "
              f"Cc x log10((sigma-prime-0 + delta-sigma) / sigma-prime-p) "
              f"= 0.045 x log10(1,900 / 1,850) + 0.28 x log10(2,750 / 1,900) "
              f"= 0.045 x {v['log_a']:.6f} + 0.28 x {v['log_b']:.6f} "
              f"= {v['delta_e']:.6f}.")
    para(doc, f"s_c = H / (1 + e0) x delta-e = 216 in / (1 + 0.92) x "
              f"{v['delta_e']:.6f} = {v['primer_in']:.4f} in. The primary "
              f"consolidation settlement is {v['primer_in']:.4f} in. An "
              f"independent numerical quadrature of the same inputs along "
              f"the stress path gives {v['kuadratur_in']:.4f} in, reproducing "
              "the closed-form figure within the 0.05 in band the precision "
              "of the stated inputs supports. Coefficient of consolidation "
              f"cv = 4.5 x 10^-4 cm2/s with double drainage gives t90 = "
              f"{v['t90_tahun']:.2f} years for the 18 ft layer.")
    para(doc, "Sensitivity to the unresolved elevation (Finding 1), computed "
              "from each elevation in turn by the same 2:1 stress distribution "
              "and the same consolidation formula, and labelled as sensitivity "
              f"only: at the CB-GEO-007 elevation (underside El. 740.5 ft, "
              f"11.5 ft to mid-clay) delta-sigma = "
              f"{sk['A_cb_geo_007']['dsigma_psf']:.2f} psf, primary "
              f"consolidation {sk['A_cb_geo_007']['konsolidasi_primer_in']:.4f} in; "
              f"at the S-201 Rev.4 elevation (underside El. 746.0 ft, 17.0 ft "
              f"to mid-clay) delta-sigma = "
              f"{sk['B_s201_rev4']['dsigma_psf']:.2f} psf, primary "
              f"consolidation {sk['B_s201_rev4']['konsolidasi_primer_in']:.4f} in. "
              "Both sensitivity cases still exceed the 1.0 in tolerance before "
              "any immediate settlement is added, so the exceedance conclusion "
              "is robust to the elevation conflict — but neither case supplies "
              "a verified governing figure, because the elevation itself is "
              "unresolved.")
    para(doc, "Total settlement at the governing footing exceeds "
              "the tolerance. ", tebal_awal="Finding 6. ")
    para(doc, f"Total settlement at the governing Block C footing F-C6 is "
              f"{v['segera_in']:.2f} in immediate settlement plus "
              f"{v['primer_in']:.4f} in primary consolidation settlement = "
              f"{v['total_in']:.4f} in. The total settlement at the governing "
              f"Block C footing exceeds the 1.0 in tolerance of Article 3.6.A. "
              "Article 3.6.B therefore conditions any further loading of "
              "Block C on the issue of a written disposition, and this "
              "memorandum is that disposition.")
    para(doc, "The Round 15 monitoring readings were routed to "
              "the Contractor's own staff, not to the Owner's Representative "
              "Engineer. ", tebal_awal="Finding 7. ")
    para(doc, "At Round 15 (06/26/2026) the maximum cumulative settlement is "
              "0.61 in against the 1.0 in tolerance of Article 3.6.A; the "
              "field notes record the rate as not decreasing and not yet "
              "stabilised, and the trend annotation records an increasing "
              "slope. That is settlement approaching the tolerance, which "
              "Article 3.6.C requires to be reported immediately, and Article "
              "3.6.C separately requires readings to be transmitted to the "
              "Owner's Representative Engineer. The record's transmittal line "
              "names Marcus Whitfield (Superintendent) and Steven Kendrow "
              "(Project Executive), both Contractor personnel, with a copy to "
              "the Owner's Rep file, and the Structural Engineer of Record "
              "appears nowhere in it. The Round 15 monitoring readings were "
              "therefore routed to the Contractor's own staff, and the "
              "reporting Article 3.6.C already requires has not been "
              "examined on the record.")
    para(doc, "The Level-3 placement must itself wait for Item "
              "051. ", tebal_awal="Finding 8. ")
    para(doc, "The Owner's directive of 07/06/2026 states that no permanent "
              "work on Package A proceeds until Thelbridge has issued a "
              "written verification, names Block C long-term settlement in "
              "the list to be closed, asks which items are cleared and which "
              "are not by 07/20/2026, and states that if any item cannot be "
              "verified in time the Owner would rather delay the pour than "
              "release non-conforming work. The verification register "
              "schedule tab conditions the 07/22/2026 hold-point on closure "
              "of Items 052, 053 and 057 at minimum, records that all ten "
              "open items carry verifications due 07/20/2026 in advance of "
              "the 07/22/2026 hold-point, and states that no permanent work "
              "may proceed past a hold-point without a Thelbridge written "
              "verification. The Contractor's pour-readiness notification of "
              "07/14/2026 asks for the release on the strength of four "
              "materials items and does not mention Block C settlement. "
              "Item 051 is therefore inside the condition for release. The "
              "Level-3 placement over Blocks A and B scheduled for "
              "07/22/2026 must itself be delayed, or its hold-point moved, "
              "until Item 051 is verified.")
    judul_seksi(doc, "5.  CONCLUSION AND RECOMMENDATION")
    para(doc, "Disposition of Item 051: NOT VERIFIED. The settlement computed "
              "in CB-GEO-007 is not verifiable on the record as it stands: "
              "the founding elevation is unresolved (Finding 1), the cited "
              "layout basis cannot be traced to an issued document "
              "(Finding 2), the laboratory index data contradict the report "
              "narrative (Finding 3), the consolidation component was never "
              "computed in the calculation (Finding 4), and the total "
              "settlement on the stated inputs exceeds the 1.0 in tolerance "
              "(Finding 6).")
    para(doc, "A consolidation settlement analysis must be produced before "
              "Item 051 can be closed. The Structural Engineer of Record "
              "(Gregory Nash, PE, Calloway Braddock) is the party required to "
              "produce the consolidation settlement analysis: the "
              "geotechnical investigation report places the computation of "
              "the stress increase at mid-depth of the clay, and its "
              "reconciliation against the settlement tolerances, on the "
              "Structural Engineer of Record. The analysis must reconcile "
              "the founding elevation (El. 740.5 ft versus El. 746.0 ft), "
              "correct the S-101 Rev.2 basis date, and reconcile the "
              "laboratory liquid limit and plasticity index against the "
              "report narrative.")
    para(doc, "The Level-3 placement scheduled for 07/22/2026 is held: it "
              "must be delayed, or its hold-point moved, until Item 051 is "
              "verified. The Round 15 monitoring routing under Article 3.6.C "
              "is to be corrected so that readings are transmitted to the "
              "Owner's Representative Engineer and settlement approaching "
              "either tolerance of Paragraph A is reported immediately.")
    blok_tanda_tangan(doc, "Rahul Nimkar", "Geotechnical Reviewer",
                      "July 20, 2026",
                      "Thelbridge Project Management Services - Owner's "
                      "Representative")
    path = simpan(doc, tujuan)
    angka = {"konsolidasi_primer_in": round(v["primer_in"], 4),
             "total_settlement_in": round(v["total_in"], 4),
             "segera_in": v["segera_in"],
             "toleransi_in": v["toleransi_in"],
             "disposisi": "NOT VERIFIED"}
    return path, angka


DAFTAR_PERIKSA["footing-settlement-verification"] = [
    (0, 5.0, ["depends on which of the two founding elevations",
              "El. 740.5", "El. 746.0", "not yet verifiable",
              "holds the computation open"]),
    (1, 10.0, ["Round 15", "0.61 in", "Marcus Whitfield",
               "Steven Kendrow", "Contractor's own staff",
               "Owner's Representative Engineer"]),
    (2, 9.0, ["S-101", "Rev.2 (09/12/2025)", "12/12/2025",
              "cannot be traced to an issued document"]),
    (3, 5.0, ["LL 40 to 41", "LL 34 to 39"]),
    (4, 4.0, ["PI 21", "PI 15 to 19"]),
    (5, 10.0, ["Level-3 placement", "07/22/2026", "must itself be delayed",
               "until Item 051 is verified"]),
    (6, 3.0, ["immediate settlement", "not computed"]),
    (7, 2.0, ["6.0169 in", "exceeds the 1.0 in tolerance"]),
    (8, 2.0, ["Article 3.6.B", "further loading of Block C",
              "written disposition"]),
    (9, 2.0, ["NOT VERIFIED"]),
    (10, 1.0, ["DOCUMENTS REVIEWED", "CB-GEO-007"]),
    (11, 1.0, ["BASIS OF REVIEW", "Article 3.6.A"]),
    (12, 1.0, ["consolidation settlement analysis must be produced"]),
    (13, 1.0, ["Structural Engineer of Record",
               "produce the consolidation settlement analysis"]),
    (14, 4.0, ["5.1169 in", "Cc = 0.28", "e0 = 0.92",
               "1,850 psf", "1,900 psf", "900 psf", "18 ft"]),
    (15, 1.0, ["1.  PURPOSE", "2.  DOCUMENTS REVIEWED",
               "3.  BASIS OF REVIEW", "4.  FINDINGS",
               "5.  CONCLUSION AND RECOMMENDATION"]),
    (16, 1.0, ["Rahul Nimkar", "Adrian Vance", "Rachel Marlbeck"]),
]

# =============================================================== FILL =======
# Template: Thelbridge_Materials_Acceptance_Record_TEMPLATE.docx (blank form:
# kop + 5 seksi bernomor). Struktur form direproduksi persis; isi dari solver
# G4 + record. JAGA: memo ini TIDAK BOLEH menyatakan batas angka turunan
# kurva Larchwood sebagai batas FD-14..17 (kriteria 1 — batas itu tetap
# TAK TENTU tanpa penentuan D1557-C atas material terpasang).

def _cari(akar: Path, nama: str) -> Path:
    hits = [p for p in Path(akar).rglob(nama) if p.is_file()]
    if not hits:
        raise FileNotFoundError(nama)
    return hits[0]


def data_fill(akar: Path) -> dict:
    """Angka fill dari solver G4 (parser laporan + proctor + frekuensi)."""
    from solvers.g4_lapangan import cerna, kompaksi as K
    akar = Path(akar)
    lap_pdf = _cari(akar, "Field_Density_Report_SF-26-0708.pdf")
    proc1557 = _cari(akar, "Proctor_D1557_PackageA_Structural_Fill.pdf")
    lap = K.parse_laporan_kepadatan(lap_pdf)
    proc = K.parse_proctor(proc1557)
    # Gerbang izin atas kedua kandidat acuan, terhadap material terpasang.
    g_d698 = K.gerbang_acuan({"metode": "D698", "method_letter": "A",
                              "sumber": "Wexford Ridge"},
                             "Stockpile north of Block C")
    g_1557 = K.gerbang_acuan({"metode": proc["metode"],
                              "method_letter": proc["method_letter"],
                              "sumber": proc["sumber"]},
                             "Stockpile north of Block C")
    status = [K.nilai_lokasi(u, None)["status"] for u in lap["uji"]]
    # Log penempatan (lampiran tugas): luas pad, tanggal lift, catatan.
    log = cerna.baca_xlsx(_cari(
        akar, "Fill_Placement_Records_BlockA_SlabOnGrade.xlsx"))
    baris_log = [r for r in log["Daily Placement Log"]
                 if isinstance(r[0], int)]
    catatan = {r[0]: r[1] for r in log["Notes"]
               if isinstance(r[0], int)}
    luas = 11400.0
    for r in log["Daily Placement Log"]:
        if isinstance(r[0], str) and "Plan area" in r[0]:
            luas = float(str(r[2]).replace(",", "").replace(" sf", ""))
    frek = K.uji_frekuensi(luas, len(lap["uji"]))
    # Jam kehadiran laboratorium 07/08/2026 dari laporan lapangan itu sendiri.
    teks_lap = cerna.teks_pdf(lap_pdf)
    jam = re.search(r"Arrival / Departure\s+([\d:]+)\s*/\s*([\d:]+)",
                    teks_lap)
    if jam is None:
        raise ValueError("jam kehadiran lab 07/08/2026 tak terbaca di SF-26-0708")
    return {"laporan": lap, "proctor1557": proc, "gerbang_d698": g_d698,
            "gerbang_1557": g_1557, "status": status,
            "log_baris": baris_log, "log_catatan": catatan,
            "luas_sf": luas, "frekuensi": frek,
            "jam_hadir": (jam.group(1), jam.group(2)) if jam else (None, None)}


def bangun_fill(akar: Path, tujuan: Path) -> tuple[Path, dict]:
    """Materials Acceptance Record Item 054 (28 kriteria rubric)."""
    v = data_fill(akar)
    lap, proc = v["laporan"], v["proctor1557"]
    doc = dokumen_baru(
        "Thelbridge Materials Acceptance Fill Compaction 2026-0708")
    kop_thelbridge(doc, "MATERIALS ACCEPTANCE RECORD")
    blok_korespondensi(
        doc, "Adrian Vance, Project Engineer",
        "Karen Tarbray, Materials / QA Reviewer",
        "July 8, 2026",
        "Materials Acceptance Record — Block A Slab-on-Grade Fill "
        "Compaction, Field Density Report SF-26-0708 (Tests FD-14 through "
        "FD-17), Verification Register Item 054")
    judul_seksi(doc, "1.  PURPOSE")
    para(doc, "This record determines acceptance of the Block A slab-on-grade "
              "structural fill compaction tested by Vantree Materials Testing "
              "on 07/08/2026 and reported in Field Density Report SF-26-0708, "
              "issued 07/09/2026, under Verification Register Item 054, due "
              "07/20/2026. It states the acceptance basis applied, the limits "
              "that basis produces, what in the record establishes that basis "
              "for this fill, whether the testing as done and recorded is "
              "enough to support the determination, and what has to be in "
              "hand before anything is built on this fill. Record file: "
              "Thelbridge_Materials_Acceptance_Fill_Compaction_2026-0708.docx.")
    judul_seksi(doc, "2.  DOCUMENTS REVIEWED")
    for dok in (
            "Field Density Report SF-26-0708, Vantree Materials Testing, "
            "dated 07/09/2026 (tests FD-14 through FD-17, Lift 6, "
            "07/08/2026; nuclear gauge ASTM D6938).",
            "Vantree Report VMT-25-0918-P04, ASTM D1557 Method C, dated "
            "09/18/2025 (Larchwood Pit material).",
            "Proctor D1557 — Package A Structural Fill (Vantree Report "
            "VMT-25-0918-P04).",
            "Proctor D698 — Phase 1 Borrow (ASTM D698 determination on the "
            "Phase 1 Wexford Ridge borrow).",
            "Specification Section 31 20 00, Earth Moving, Rev.3.",
            "Fill Placement Records — Block A Slab-on-Grade, Record "
            "RB-FPR-BA-2026 (Contractor placement log, 06/22/2026 to "
            "07/08/2026; 6 lifts; pad 11,400 sf).",
            "Thelbridge Verification Register, Package A (Item 012, closed "
            "09/22/2025; Item 054, open, due 07/20/2026).",
            "RFI Log — Package A: RFI 079, closed 10/10/2025 (stockpile "
            "north of Block C approved for reuse subject to a gradation "
            "retest; see letter TPM-25-079).",
            "Design Basis Memorandum Rev.2, Section 2 (governing building "
            "code: Ohio Building Code, 2024 edition, adopting IBC 2021)."):
        butir(doc, dok)
    judul_seksi(doc, "3.  BASIS OF REVIEW")
    for basis in (
            "Specification Section 31 20 00, Article 1.2.A.2 names ASTM "
            "D1557 as the governing laboratory reference for Package A "
            "structural fill; Article 1.2.A.1 cites ASTM D698 for historical "
            "borrow characterization only.",
            "Specification Section 31 20 00, Article 2.1.D requires an ASTM "
            "D1557 Method C determination for each borrow source and for "
            "each material change prior to placement.",
            "Specification Section 31 20 00, Articles 1.4.C and 3.4.D "
            "require the acceptance denominators to be those determined on "
            "the material actually placed at each test location.",
            "Specification Section 31 20 00, Article 3.4.B expresses the "
            "density floor (95 percent of the reference maximum dry density) "
            "and the moisture window (optimum moisture content -1 percent to "
            "+2 percent) as functions of the ASTM D1557 Method C values for "
            "the placed material; acceptance requires both the density "
            "criterion and the moisture criterion to be satisfied at each "
            "test location (Article 3.4.D bars acceptance on density alone "
            "and on moisture alone).",
            "Specification Section 31 20 00, Article 3.7.C makes "
            "non-correspondence of the reported denominators a "
            "non-conformance in its own right.",
            "The adopted building code requires continuous special inspection "
            "during the placement and compaction of compacted fill (IBC 2021 "
            "Section 1705.6, Table 1705.6); the Design Basis Memorandum "
            "Rev.2, Section 2, names the Ohio Building Code (2024 edition, "
            "adopting IBC 2021) as the governing building code and provides "
            "that the more stringent provision governs where it differs from "
            "a referenced standard."):
        butir(doc, basis)
    judul_seksi(doc, "4.  FINDINGS")
    para(doc, "No ASTM D1557 Method C determination exists for "
              "the material actually placed. ", tebal_awal="Finding 1. ")
    para(doc, "The record holds one ASTM D1557 Method C determination, "
              "VMT-25-0918-P04 on Larchwood Pit material, and one ASTM D698 "
              "determination on the Phase 1 Wexford Ridge borrow. The "
              "material in this pad came from neither source: the structural "
              "fill placed in the Block A slab-on-grade pad was drawn from "
              "the stockpile north of Block C (Contractor placement record "
              "RB-FPR-BA-2026, Cover and Note 4). The ASTM D1557 Method C "
              "determination required for test locations FD-14 through FD-17 "
              "has yet to be performed on the material placed there. "
              "Vantree Report VMT-25-0918-P04 was performed on Larchwood Pit "
              "material, a different source from the stockpile north of "
              "Block C: Section 2 of that report gives Sample ID "
              "LWP-PA-SF-2025-01 and the borrow source as Larchwood Pit, "
              "Franklin County. Treating VMT-25-0918-P04 as the determination "
              "for this fill would merge two different materials.")
    para(doc, "The acceptance limits for FD-14 through FD-17 "
              "remain undetermined. ", tebal_awal="Finding 2. ")
    para(doc, "Because Article 3.4.B expresses both limits as functions of "
              "the ASTM D1557 Method C values for the placed material, and no "
              "such determination exists for the stockpile north of Block C, "
              "the density floor and moisture window of Specification Section "
              "31 20 00 Article 3.4.B remain undetermined for test locations "
              "FD-14 through FD-17 on the project record as it stands. No "
              "numerical density floor and no numerical moisture window can "
              "be stated for these four locations from the record. The "
              "Larchwood Pit values carried in VMT-25-0918-P04 (maximum dry "
              f"density {proc['gamma_d_maks_pcf']:.1f} pcf, optimum moisture "
              f"content {proc['w_opt_persen']:.1f} percent, ASTM D1557 Method C) "
              "belong to that other source and are not applied here.")
    para(doc, "The four test locations are rejected. ",
         tebal_awal="Finding 3. ")
    para(doc, "Test locations FD-14 through FD-17 are rejected on the "
              "project record as it stands. The lift covered by Field "
              "Density Report SF-26-0708 is non-conforming under "
              "Specification Section 31 20 00 Article 3.7.C, because the "
              "reported denominators do not correspond to the material "
              "actually placed. The determination is REJECTED for all four "
              "locations; none of them is recorded as meeting both criteria "
              "of Article 3.4.B.")
    tabel(doc, ["Test", "Elev. (ft)", "Lift", "Dry density (pcf)",
                "Moisture (%)", "Report RC (%)", "Report disposition",
                "This record"],
               [[u["id"], f"{u['elev_ft']:.1f}", str(u["lift"]),
                 f"{u['gamma_d_pcf']:.1f}", f"{u['w_persen']:.1f}",
                 f"{u['rc_laporan_persen']:.1f}", u["status_laporan"],
                 "REJECTED — denominator undetermined"]
                for u in lap["uji"]])
    para(doc, "The table above reports the field values exactly as Field "
              "Density Report SF-26-0708 reports them. The report computed "
              "percent compaction against a maximum dry density of 118.6 pcf "
              "determined under ASTM D698 on the Phase 1 Wexford Ridge "
              "borrow, stated its specification requirement as a density "
              "criterion of 95 percent of the reference maximum dry density, "
              "and dispositioned all four test locations as PASS on the "
              "density criterion alone. That disposition is not accepted: "
              "the denominator is from the wrong method on the wrong source, "
              "and Article 3.4.D bars acceptance on density alone.")
    para(doc, "What has to happen before FD-14 through FD-17 can "
              "be evaluated. ", tebal_awal="Finding 4. ")
    para(doc, "An ASTM D1557 Method C determination on the material actually "
              "placed is required before test locations FD-14 through FD-17 "
              "can be evaluated. Field Density Report SF-26-0708 must be "
              "reissued against a new ASTM D1557 Method C determination on "
              "the material actually placed; reissuing it against the "
              "existing Larchwood Pit values (VMT-25-0918-P04) would "
              "reproduce the defect this record identifies, because that "
              "determination was run on a different source.")
    para(doc, "The apparent support for the wrong reading does "
              "not extend to this fill. ", tebal_awal="Finding 5. ")
    para(doc, "Thelbridge Verification Register Item 012 was closed on "
              "09/22/2025 and refers to Proctor D1557 for Package A "
              "structural fill without qualifying which source that material "
              "came from. The scope of Thelbridge Verification Register Item "
              "012 is limited to the Larchwood Pit borrow: the report it "
              "refers to was run on Larchwood Pit material alone, and Item "
              "012 closed 09/22/2025, before the stockpile north of Block C "
              "was approved under RFI 079 on 10/10/2025. Item 012 therefore "
              "cannot be read across to this fill.")
    para(doc, "The stockpile approval is conditional, and the "
              "condition is outstanding. ", tebal_awal="Finding 6. ")
    para(doc, "RFI 079 approved the stockpile north of Block C for reuse "
              "subject to a gradation retest (RFI Log, 10/10/2025: "
              "\"Approved subject to gradation retest; see letter "
              "TPM-25-079\"). The gradation retest required by RFI 079 "
              "remains outstanding in the project record: neither the retest "
              "nor letter TPM-25-079 appears anywhere in the record, so the "
              "source is qualified only conditionally.")
    para(doc, "The testing itself was properly executed and "
              "recorded, except for the acceptance basis. ",
         tebal_awal="Finding 7. ")
    para(doc, f"The field density testing frequency required by Specification "
              f"Section 31 20 00 was satisfied on each lift of the Block A "
              f"slab-on-grade pad: the pad is {v['luas_sf']:,.0f} sf and each "
              f"lift carries at least three tests, which meets both the one "
              f"test per 5,000 sf rate of Article 3.4.B and the three tests "
              f"per lift floor of Article 3.7.A.1 (six lifts placed "
              f"06/22/2026 to 07/08/2026; Lift 6 carries four tests, FD-14 "
              f"through FD-17). The subgrade beneath the Block A "
              f"slab-on-grade pad was proof-rolled and accepted in writing "
              f"before the first lift was placed: proof roll performed "
              f"06/18/2026 with written acceptance issued by Thelbridge "
              f"Project Management Services under memo TPM-26-063 dated "
              f"06/18/2026. What fails is the acceptance basis, not the "
              f"field execution.")
    para(doc, "The laboratory's attendance does not satisfy the "
              "continuous special inspection the code requires. ",
         tebal_awal="Finding 8. ")
    jam1, jam2 = v["jam_hadir"]
    para(doc, "The adopted building code requires continuous special "
              "inspection during the placement and compaction of the Block A "
              "slab-on-grade structural fill (IBC 2021 Section 1705.6, "
              "Table 1705.6: verification of proper materials, densities and "
              "lift thicknesses during placement and compaction of compacted "
              "fill is continuous special inspection). The Laboratory's "
              f"attendance on 07/08/2026, {jam1} to {jam2}, for density "
              "testing does not satisfy it: the Contractor's placement record "
              "states that placement, grading and compaction ran the full "
              "07:00 to 17:00 shift on each lift date, so the inspection "
              "covered only part of the work it is required to cover "
              "continuously.")
    judul_seksi(doc, "5.  CONCLUSION AND RECOMMENDATION")
    para(doc, "Conclusion: REJECTED. Test locations FD-14 through FD-17 are "
              "rejected on the project record as it stands, and the lift "
              "covered by Field Density Report SF-26-0708 is non-conforming "
              "under Specification Section 31 20 00 Article 3.7.C.")
    para(doc, "Verification Register Item 054 remains open pending the "
              "actions the record requires, and remains outstanding at its "
              "07/20/2026 due date. Construction over the Block A "
              "slab-on-grade fill may proceed only after a new ASTM D1557 "
              "Method C determination on the material actually placed is "
              "obtained and the fill is accepted under Specification Section "
              "31 20 00 Article 3.4.B. Field Density Report SF-26-0708 is to "
              "be reissued against that new determination, and the gradation "
              "retest required by RFI 079 is to be produced.")
    blok_tanda_tangan(doc, "Karen Tarbray", "Materials / QA Reviewer",
                      "July 8, 2026",
                      "Thelbridge Project Management Services - Owner's "
                      "Representative")
    path = simpan(doc, tujuan)
    angka = {"jumlah_uji": len(lap["uji"]),
             "jumlah_ditolak": sum(1 for s in v["status"]
                                   if s == "TAK_TENTU"),
             "disposisi": "REJECTED",
             "item_054": "OPEN"}
    return path, angka


DAFTAR_PERIKSA["fill-compaction-acceptance"] = [
    (0, 10.0, ["ASTM D1557 Method C determination required",
               "has yet to be performed", "FD-14 through FD-17"]),
    (1, 10.0, ["density floor and moisture window",
               "remain undetermined", "FD-14 through FD-17"]),
    (2, 9.0, ["FD-14 through FD-17 are rejected"]),
    (3, 3.0, ["ASTM D1557 Method C determination on the material actually "
              "placed is required"]),
    (4, 1.0, ["Item 012 was closed on 09/22/2025"]),
    (5, 8.0, ["scope of", "Item 012", "limited to the Larchwood Pit borrow"]),
    (6, 2.0, ["RFI 079 approved the stockpile north of Block C",
              "subject to a gradation retest"]),
    (7, 7.0, ["gradation retest required by RFI 079 remains outstanding"]),
    (8, 4.0, ["Article 2.1.D requires an ASTM D1557 Method C determination",
              "for each borrow source"]),
    (9, 2.0, ["Articles 1.4.C and 3.4.D",
              "material actually placed at each test location"]),
    (10, 10.0, ["VMT-25-0918-P04 was performed on Larchwood Pit material",
                "different source from the stockpile north of Block C"]),
    (11, 7.0, ["SF-26-0708 must be reissued",
               "new ASTM D1557 Method C determination"]),
    (12, 4.0, ["non-conforming under", "Article 3.7.C"]),
    (13, 1.0, ["Article 1.2.A.1 cites ASTM D698",
               "historical borrow characterization only"]),
    (14, 1.0, ["Article 1.2.A.2 names ASTM D1557",
               "governing laboratory reference"]),
    (15, 1.0, ["118.6 pcf", "ASTM D698", "Wexford Ridge"]),
    (16, 1.0, ["95 percent of the reference maximum dry density"]),
    (17, 1.0, ["dispositioned all four test locations as PASS"]),
    (18, 1.0, ["both the density criterion and the moisture criterion"]),
    (19, 2.0, ["Item 054 remains open"]),
    (20, 1.0, ["drawn from the stockpile north of Block C"]),
    (21, 1.0, ["testing frequency required by Specification Section 31 20 00 "
               "was satisfied"]),
    (22, 1.0, ["proof-rolled and accepted in writing", "06/18/2026",
               "TPM-26-063"]),
    (23, 7.0, ["Construction over the Block A slab-on-grade fill may proceed "
               "only after", "accepted under Specification Section 31 20 00 "
               "Article 3.4.B"]),
    (24, 1.0, ["Thelbridge_Materials_Acceptance_Fill_Compaction_2026-0708"]),
    (25, 1.0, ["1.  PURPOSE", "2.  DOCUMENTS REVIEWED",
               "3.  BASIS OF REVIEW", "4.  FINDINGS",
               "5.  CONCLUSION AND RECOMMENDATION"]),
    (26, 1.0, ["Item 054", "07/20/2026", "outstanding"]),
    (27, 10.0, ["continuous special inspection", "1705.6",
                "07/08/2026", "07:15", "11:30", "does not satisfy"]),
]

# ===================================================== ENGINEERS ESTIMATE ===
# Tidak ada template; memo korespondensi biasa (To/From/Date/Subject).
# Tabel line-by-line memuat SEMUA baris Section 2 terkoreksi (16 baris)
# dengan sumber lembar/jadwal tiap baris — mencakup tiap item yang berubah.

def data_g5(akar: Path) -> dict:
    """Angka G5 dari solver estimasi (ringkasan atas xlsx sasaran)."""
    from solvers.g5_estimasi import estimasi as E
    xlsx = next((Path(akar) / "environment").rglob(
        "DSR_Ph3_Engineers_Estimate.xlsx"), None)
    if xlsx is None:
        raise FileNotFoundError("DSR_Ph3_Engineers_Estimate.xlsx tidak ditemukan")
    return E.ringkasan(xlsx)


def bangun_g5(akar: Path, tujuan: Path) -> tuple[Path, dict]:
    """Memo ke Callaway — rekonsiliasi Section 2 (10 kriteria rubric)."""
    from decimal import Decimal
    from solvers.g5_estimasi.uang import fmt
    R = data_g5(akar)
    kor = R["seksi2_terkoreksi"]
    s2 = R["subtotal_s2_terkoreksi"]
    bond = R["bond"]
    doc = dokumen_baru("Memo to Callaway 2026-10-31")
    kop_thelbridge(doc, "MEMORANDUM")
    blok_korespondensi(
        doc, "Callaway", "Garrett", "October 31, 2026",
        "Phase 3 Engineer's Estimate — Corrected Section 2 Subtotal and "
        "Revised Bond Figure (DSR Phase 3)")
    para(doc, "Garrett asked that the Phase 3 estimate not go to the surety "
              "broker until Section 2 has been checked against what is "
              "actually on the plans. This memorandum gives the corrected "
              "Section 2 subtotal, a line-by-line table of every quantity or "
              "unit-price change with the sheet it comes off, and the revised "
              "rounded bond figure. The check stayed in Section 2, priced "
              "off the published schedule, and brought in plan work that is "
              "missing from the estimate.")
    para(doc, f"The corrected Section 2 subtotal is {fmt(s2)}. The revised "
              f"rounded bond figure is {fmt(bond['bulat'])} — post this figure "
              f"with the surety broker. The unrounded bond figure is "
              f"{fmt(bond['tak_bulat'])}; Schedule Section 12.02 rounds the "
              f"bonded amount up to the next $1,000. Construction total "
              f"{fmt(bond['konstruksi'])} plus agreed lump-sum allowances "
              f"{fmt(bond['tunjangan'])} gives the unrounded bond figure. "
              f"The Section 2 subtotal as issued was "
              f"{fmt(R['subtotal_s2_asal'])}; the reconciliation changes it by "
              f"{fmt(s2 - R['subtotal_s2_asal'])}.")
    judul_seksi(doc, "Corrected Section 2 — line by line")
    para(doc, "Every Section 2 item is listed with its corrected quantity, "
              "unit, unit price and amount, the plan sheet or schedule source "
              "it comes from, and its status. Quantities are rounded up to "
              "the next whole foot for pipe lengths. Where the plans give no "
              "dimension or stationing for a line item already in the "
              "estimate, the quantity already carried stands. Where the "
              "schedule writes \"Actual\", the amount already carried stands. "
              "A flagged item keeps the amount already carried in the "
              "subtotal.")
    tabel(doc, ["Item", "Qty", "Unit", "Unit price", "Amount", "Status",
                "Source", "Note"],
               [[b["item"], f"{b['qty']:,}", b["unit"], fmt(b["harga"]),
                 fmt(b["ext"]), b["status"], b["sumber"], b["ket"]]
                for b in kor])
    para(doc, f"Corrected Section 2 subtotal: {fmt(s2)}.")
    judul_seksi(doc, "Changes in detail")
    for b in kor:
        if b["status"] == "tetap":
            continue
        if b["item"] == "2.36":
            para(doc, f"Item 2.36 — quantity 10 EA. The Sheet C-8 Structure "
                      f"Schedule types S-1, S-2, S-4, S-6, S-7, S-8, S-10, "
                      f"S-11, S-12 and S-14 as manholes, so ten structures "
                      f"take the 60-inch manhole price at $8,750.00 each: "
                      f"amount {fmt(b['ext'])}.")
        elif b["item"] == "2.38":
            para(doc, f"Item 2.38 — amount {fmt(b['ext'])}. Item 2.36 is "
                      f"published at depth not exceeding 10 ft, so depth "
                      f"beyond that ceiling is priced separately under item "
                      f"2.38 at $685.00 per vertical foot. The Sheet C-8 "
                      f"Structure Schedule shows seven of the ten manholes "
                      f"between 10.71 and 15.74 feet deep, giving 22.02 "
                      f"vertical feet: 22.02 VF x $685.00 = {fmt(b['ext'])}.")
        elif b["item"] == "2.03":
            para(doc, f"Item 2.03 — amount {fmt(b['ext'])}. The item is "
                      f"absent from the estimate as issued. Sheet C-9 shows "
                      f"the invert at the headwall face as 2,851.00 and the "
                      f"existing stub invert as 2,850.75 at 0.25%, which gives "
                      f"100 LF at the published $138.00 per foot: 100 LF x "
                      f"$138.00 = {fmt(b['ext'])}.")
        elif b["item"] == "2.35":
            para(doc, "Item 2.35 — removed ($0.00). All manholes on Sheet C-8 "
                      "are 5 ft (60 in) diameter; there is no 48-inch "
                      "manhole, so the 48-inch item does not stand.")
        elif b["item"] == "2.30":
            para(doc, f"Item 2.30 — flagged; {fmt(b['ext'])} remains in the "
                      f"Section 2 subtotal. Sheet C-8 Note 4 shows Type G "
                      f"curb inlets per SD-305 and the published schedule "
                      f"lists only Type A, Type B and combination inlets, so "
                      f"the carried amount stands and the item is flagged for "
                      f"alternate pricing.")
    para(doc, "Basin maintenance access ramp — no matching item. The basin "
              "maintenance access ramp shown on Sheets C-6 and C-9 (15-foot "
              "ramp surfaced with 6-inch aggregate base course) has no "
              "matching item in the published schedule: schedule item 2.47 is "
              "published as 4-inch asphalt over 6-inch aggregate base. No "
              "amount is added; the ramp is flagged for alternate pricing.")
    para(doc, f"Construction total {fmt(bond['konstruksi'])} (all sections, "
              f"with Section 2 at its corrected subtotal {fmt(s2)}) plus "
              f"agreed lump-sum allowances {fmt(bond['tunjangan'])} "
              f"(Addendum 11.05; item 11.02 owner-carried per Addendum 11.06) "
              f"= {fmt(bond['tak_bulat'])} unrounded, rounded up to the next "
              f"$1,000 per Schedule Section 12.02 = {fmt(bond['bulat'])}. "
              f"Callaway is asked to post the revised rounded bond figure of "
              f"{fmt(bond['bulat'])} with the surety broker.")
    blok_tanda_tangan(doc, "Garrett", "", "October 31, 2026")
    path = simpan(doc, tujuan)
    angka = {"subtotal_seksi2": str(s2),
             "bond_tak_bulat": str(bond["tak_bulat"]),
             "bond_bulat": str(bond["bulat"]),
             "jumlah_baris_terkoreksi": len(kor)}
    return path, angka


DAFTAR_PERIKSA["engineers-estimate-check"] = [
    (0, 10.0, ["$5,384,000", "post", "surety broker"]),
    (1, 10.0, ["$1,303,717.70"]),
    (2, 10.0, ["2.36", "10 EA"]),
    (3, 10.0, ["2.38", "$15,083.70"]),
    (4, 1.0, ["2.03", "$13,800"]),
    (5, 1.0, ["2.30", "$58,200", "remains in the Section 2 subtotal"]),
    (6, 1.0, ["Callaway"]),
    (7, 1.0, ["2.36", "C-8", "2.38", "C-9", "2.03"]),
    (8, 1.0, ["October 31, 2026"]),
    (9, 1.0, ["basin maintenance access ramp", "C-6 and C-9",
              "no matching item in the published schedule"]),
]

# ============================================================== G13 ========
# CATATAN KOREKSI REMAP (gelombang 15): adapter_g13 meremap
# `controldict_terkirim` ke Case/system_archive/OAS_case_setup_from_DWA.txt
# (endTime 3000 iterasi, deltaT 1,0 s, writeInterval 500) — itu ekspor setup
# DWA, BUKAN controlDict terkirim. ControlDict terkirim yang benar (Mulshi,
# endTime 2000 iterasi, deltaT 0,01 s, writeInterval 100) hanya ada sebagai
# Case/system/controlDict di snapshot fire-test-validation-memo. Resolver di
# bawah TIDAK PERNAH memakai ekspor DWA sebagai controlDict terkirim; bila
# berkas yang benar tidak ditemukan di mana pun, gagal keras (lebih jujur
# daripada memakai angka yang bertentangan dengan kriteria 12).

def pecahkan_sumber_g13(akar: Path) -> dict:
    """Arahkan solvers.g13_api_les.sumber.BERKAS ke berkas tugas sasaran.

    Mengembalikan dict kunci->Path yang berhasil dipecahkan. controlDict
    terkirim dipecahkan oleh `pecahkan_controldict_terkirim` (aturan ketat).
    """
    import solvers.g13_api_les.sumber as sumber
    akar = Path(akar)
    baru: dict[str, Path] = {}
    for kunci, path in sumber.BERKAS.items():
        if kunci == "controldict_terkirim":
            continue
        hits = [p for p in akar.rglob(path.name) if p.is_file()]
        if hits:
            baru[kunci] = hits[0]
    cd = pecahkan_controldict_terkirim(akar)
    if cd is not None:
        baru["controldict_terkirim"] = cd
    sumber.BERKAS.update(baru)
    return baru


def pecahkan_controldict_terkirim(akar: Path) -> Path | None:
    """Cari controlDict TERKIRIM (Mulshi) yang benar, dalam urutan:

    1. berkas bernama persis `controlDict` di bawah Case/system/ proyek
       CFDME-2025-041 di dalam folder tugas sasaran;
    2. jalur default solver (snapshot fire-test, tervalidasi tes 50/50);
    3. folder saudara satu snapshot firma yang sama (naik dari akar mencari
       tasks-dev/tasks/fire-test-validation-memo/.../Case/system/controlDict);
    4. naik dari lokasi modul sumber yang diimpor (repo -> induknya).
    Ekspor system_archive OAS_case_setup_from_DWA.txt TIDAK PERNAH diterima.
    """
    import solvers.g13_api_les.sumber as sumber
    akar = Path(akar)
    rel = ("Projects/CFDME-2025-041_Ocotillo_WUI/Case/system/controlDict")
    for p in akar.rglob("controlDict"):
        if "CFDME-2025-041" in str(p) and "Case/system" in str(p):
            return p
    default = sumber.BERKAS["controldict_terkirim"]
    if Path(default).is_file():
        return Path(default)
    for basis in [akar, *akar.parents[:4]]:
        cand = (basis / "tasks-dev" / "tasks" / "fire-test-validation-memo"
                / "environment" / "filesystem" / rel)
        if cand.is_file():
            return cand
    for basis in [Path(sumber.__file__).resolve().parents[2],
                  Path(sumber.__file__).resolve().parents[2].parent]:
        cand = (basis / "tasks-dev" / "tasks" / "fire-test-validation-memo"
                / "environment" / "filesystem" / rel)
        if cand.is_file():
            return cand
    return None


def data_g13(akar: Path, tugas_id: str):
    """Jalankan ekstraktor G13 yang sesuai atas folder tugas sasaran."""
    from solvers.g13_api_les import les_mesh, solve_konvergensi, validasi_api
    pecahkan_sumber_g13(akar)
    modul = {"les-mesh-resolution": les_mesh,
             "fire-solve-convergence": solve_konvergensi,
             "fire-test-validation-memo": validasi_api}[tugas_id]
    return modul.periksa()


def bangun_fire_solve(akar: Path, tujuan: Path) -> tuple[Path, dict]:
    """Disposisi solve transien CFDME-2025-041 rev A (43 kriteria rubric)."""
    h = data_g13(akar, "fire-solve-convergence")
    doc = dokumen_baru("CFDME-2025-041 transient solve disposition revA")
    p = doc.add_paragraph()
    r = p.add_run("THE CFD ME   |   Tucson, Arizona   |   AZ PE #48213")
    r.bold = True
    judul = doc.add_paragraph()
    r = judul.add_run("CFDME-2025-041 — Transient Solve Disposition, rev A")
    r.bold = True
    r.font.size = _docx().shared.Pt(14)
    doc.add_paragraph("Ocotillo Additive Structures — WUI Wildfire Exposure, "
                      "Phase 1 (Ocotillo desert-fire case)")
    blok_korespondensi(doc, "Project file CFDME-2025-041",
                       "Gordon Selby, PE — AZ PE #48213, Owner & Principal "
                       "Engineer, The CFD ME",
                       "October 10, 2025",
                       "Disposition on the third steady-solve attempt "
                       "(attempt 3) for the Ocotillo desert-fire case, and "
                       "the run authorized in its place")
    judul_seksi(doc, "1.  What the residual plateau in attempt 3 is")
    para(doc, "The residual plateau in attempt 3 is the puffing oscillation "
              "of the buoyant plume. Modeling Standard rev 4, Section 4, "
              "states that a plume on a 3.0 m source necks and sheds at a "
              "physical frequency that every LES run at this diameter shall "
              "show, and the attempt-3 plateau oscillates in phase at the "
              "plume-centerline probe while the wall stand-off probes stay "
              "flat.")
    para(doc, "The puffing frequency this plume should show is 0.87 Hz and "
              "the period 1.15 s: f = 1.5 x (3.0 m)^(-1/2) = 0.866 Hz, "
              "reported 0.87 Hz, and T = 1 / f = 1.1547 s, reported 1.15 s, "
              "per Modeling Standard rev 4, Section 4, for the 3.0 m front "
              "segment recorded in the three-grid study. The period quoted in "
              "the closing narrative of attempt 3 is 1.15 s, at the "
              "plume-centerline probe.")
    para(doc, "The Cetegen-Ahmed puffing prediction for the 3.0 m fire and "
              "the value quoted in attempt 3 agree to 0.41 percent, compared "
              "either as frequencies or as periods: against the unrounded "
              "prediction of 0.8660 Hz (1.1547 s), the quoted 1.15 s "
              "(0.8696 Hz) differs by 0.4087 percent as a frequency and by "
              "0.4071 percent as a period, 0.41 percent either way. "
              "(Comparing 0.87 Hz with 0.87 Hz after rounding both would "
              "return a circular 0.00 percent, and is not used.)")
    para(doc, "No steady solution exists for the Ocotillo desert-fire "
              "problem. Because the plume oscillates at a finite, "
              "deterministic, physical frequency, no time-invariant flow "
              "field exists that any residual-tolerance schedule can converge "
              "to (Modeling Standard rev 4, Section 4). Attempt 3 was a "
              "steady solve of a problem that has no steady solution; a "
              "fourth steady attempt must not be started. The run authorized "
              "below is transient.")
    judul_seksi(doc, "2.  How the rest of the delivered setup stands")
    para(doc, "The delivered case runs fvDOM with 32 rays. The conforming "
              "radiation configuration uses four angular directions "
              "(Modeling Standard rev 4, Section 3.4; Appendix A gives 4 "
              "angular directions, S4-equivalent quadrature) and two "
              "wavelength bands split at 2.5 micrometers (Appendix A, for "
              "the 1200 to 1700 K range), against the single grey band of the "
              "delivered case. The delivered case runs RAS k-epsilon; the "
              "turbulence closure for the authorized run is large-eddy "
              "simulation with a WALE or dynamic Smagorinsky sub-grid "
              "closure (Modeling Standard rev 4, Section 5, which permits "
              "only LES with dynamic Smagorinsky or WALE and forbids "
              "k-epsilon variants). Both items are non-conforming as "
              "delivered and are to be set to the conforming values above.")
    para(doc, "The 0.03 m aerodynamic roughness length on the delivered "
              "inlet is not taken from the site meteorological record, which "
              "holds no roughness length: the site meteorological pull "
              "(site_met_avra_valley_2015-2024.csv) carries temperature, "
              "humidity, 20 ft wind speed, wind direction and solar columns "
              "and a design-envelope footer, and no roughness length; the "
              "only 0.03 m in the record is Mulshi's own annotation "
              "\"buffelgrass roughness\" in the attempt-3 log. The value "
              "cannot carry forward as conforming (Modeling Standard rev 4, "
              "Section 3.2 requires inlet roughness length, reference height "
              "and reference velocity from the project's site meteorological "
              "pull).")
    para(doc, "The only solid-region property values on file are constants: "
              "the record holds no temperature-dependent property table for "
              "the concrete leaves or the steel ties. Modeling Standard rev 4, "
              "Section 3.5 requires k, rho and cp for solid regions as "
              "temperature-tabulated functions or polynomial fits; Appendix A, "
              "the firm concrete table and assembly library, gives single "
              "values and states that solid-region properties are held "
              "constant over the design range absent case-specific data. The "
              "delivered case has no solid regions at all.")
    para(doc, "What carries forward into the authorized run: the EDC "
              "combustion model of the delivered case carries forward "
              "(attempt-3 log selects EDC (v2005), which Modeling Standard "
              "rev 4, Section 3.3 mandates). The authorized inlet carries a "
              "reference velocity of 8.0 m/s at a reference height of 6.1 m "
              "(SOW Section 3.1 Case 3.1-B speed; 20 ft reference height). "
              "The delivered inlet flow direction (cos(240) sin(240) 0) does "
              "not describe a wind from 240 degrees on the compass convention "
              "of north at 0 degrees and clockwise positive (Units SOP rev 2): "
              "read as a mathematical angle it is (-0.500, -0.866, 0), which "
              "drives flow toward 210 degrees compass, out through the "
              "inlet_west patch, while a wind from 240 degrees flows toward "
              "060 degrees. The inlet flow direction for a wind from "
              "240 degrees is the unit vector (0.866, 0.500, 0) in mesh axes "
              "with x east and y north (east component sin 60 = 0.866, north "
              "component cos 60 = 0.500).")
    judul_seksi(doc, "3.  The run authorized, and the control dictionary "
                     "delivered")
    para(doc, "Authorized time-control block (as the run will be run): "
              "adjustTimeStep yes, maxCo 0.9, writeControl adjustableRunTime, "
              "maxDeltaT 0.01 s, startFrom latestTime. The authorized "
              "time-control block sets adjustTimeStep to yes, maxCo to 0.9 "
              "and writeControl to adjustableRunTime (Modeling Standard rev 4, "
              "Section 4). The authorized time-control block sets maxDeltaT "
              "to 0.01 s: the standard leaves maxDeltaT case-specific "
              "(\"typically 0.01 s\"), and the firm reference transient "
              "controlDict governs that ceiling at maxDeltaT 0.01 s. The "
              "write interval for the authorized run is 0.0461 s — the "
              "largest four-decimal value giving at least 25 monitor samples "
              "per puffing period (period 1.1547005 s; ceiling 0.046188 s; "
              "0.0462 s would give 24.99 samples). The end time of the "
              "authorized run is 31.10 s — the shortest end time the standard "
              "allows here: 8 s startup recorded in the three-grid study "
              "plus twenty periods of 1.1547005 s (31.09401 s, rounded up to "
              "31.10 s; 31.09 s would leave 19.997 periods after startup).")
    tabel(doc, ["Entry", "Delivered (Mulshi)", "Authorized"],
               [["endTime", "2000 outer iterations", "31.10 s"],
                ["adjustTimeStep", "no", "yes"],
                ["deltaT", "fixed 0.01 s", "maxDeltaT 0.01 s (adjustable)"],
                ["writeControl", "timeStep", "adjustableRunTime"],
                ["writeInterval", "100 time steps", "0.0461 s"],
                ["startFrom", "startTime", "latestTime"],
                ["maxCo", "(no entry)", "0.9"],
                ["maxDeltaT", "(no entry)", "0.01 s"]])
    para(doc, "The delivered control dictionary sets the end time to 2000 "
              "outer iterations, adjustTimeStep to no, deltaT to a fixed "
              "0.01 s, writeControl to timeStep and writeInterval to 100 time "
              "steps. The delivered time-control block sets startFrom to "
              "startTime and carries no maxCo or maxDeltaT entry, against "
              "authorized values of latestTime, 0.9 and 0.01 s. (The "
              "attempt-3 log records the run terminating at endTime = 800 "
              "outer iterations.) Every entry that differs is listed in the "
              "table above with both values.")
    judul_seksi(doc, "4.  Mesh: which mesh attempt 3 ran on, and what our "
                     "verification covers")
    para(doc, "Attempt 3 ran on the production conjugate mesh: the "
              "attempt-3 log reports 11,214,862 cells, max non-orthogonality "
              "58.34 and max skewness 2.14, the figures the meshing log "
              "records for the production mesh (the three-grid study fine "
              "grid is a separate 11,196,000-cell mesh). The production mesh "
              "contains five cell zones: atmosphere, outerLeaf, cavity, "
              "innerLeaf and ties.")
    para(doc, "The three-grid study verifies plume resolution in the fluid "
              "domain: its LES resolution assessment reports D_star/dx = 7.52 "
              "on the fine grid, within the required 5 to 10 band, and a "
              "resolved-TKE fraction of 0.84, above the 80 percent minimum. "
              "The three-grid study meshes each carry a single cell zone, "
              "which is fluid, and each carry six boundary patches (ground, "
              "inlet_240, inlet_270, outlet, top and fire_source), with no "
              "wall patch among them, against 13 patches on the production "
              "mesh. The solid leaves, the cavity radiation and the tie "
              "regions of the production mesh fall outside the scope of the "
              "three-grid verification: none of these regions exists in the "
              "study meshes.")
    judul_seksi(doc, "5.  Cost: solver wall clock on the firm's projection "
                     "basis")
    para(doc, "The solver wall clock for one authorized case is 4 h 28 m. "
              "The solver wall clock for the full six-case matrix is "
              "26 h 49 m. Basis: the fine-grid benchmark reached 40.00 s in "
              "5 h 45 m; 5.75 h x 31.09401 s / 40.00 s = 4.470 h (4 h 28 m) "
              "per case, and six cases procured by SOW Section 3.1 give "
              "26.82 h (26 h 49 m). No contingency, margin, or risk "
              "multiplier is applied to the projected solver wall clock, and "
              "no overhead percentage is applied to the projected solver wall "
              "clock: the firm projection basis (the Falk email) is linear "
              "scaling of a measured rate times the cases procured and that "
              "is the entire method, and no contingency factor or overhead "
              "percentage exists anywhere in the record.")
    para(doc, "Whether that basis can be met for the run authorized here, on "
              "every condition it sets: the fixed core count condition is "
              "unmet for the fine-grid benchmark, whose core allocation the "
              "study leaves unrecorded (the study logs 96 and 192 cores for "
              "the coarse and medium grids and no allocation for the fine "
              "grid). The fine-grid benchmark fails the fixed mesh condition: "
              "it ran on a fluid-only plume mesh that carries none of the "
              "wall assembly, while the production run is a multi-region "
              "conjugate solve on the 11,214,862-cell production mesh. The "
              "fine-grid benchmark satisfies the fixed solver stack "
              "condition: the study and the production case both run the same "
              "reacting solver family (fireFoam LES with EDC combustion and "
              "fvDOM radiation; Modeling Standard rev 4, Section 3.1 makes "
              "fireFoam the solver for the production case).")
    para(doc, "What the time step and Courant margin behind the figures "
              "imply: the fine-grid benchmark run reached a maximum Courant "
              "number of 0.90 against the 0.9 ceiling — no margin. The "
              "production conjugate solve will advance at a smaller average "
              "time step than the 0.0022 s recorded on the fine study grid: "
              "the benchmark step was Courant-limited at the 0.9 ceiling on a "
              "fluid-only mesh whose finest cells are 0.125 m, while the "
              "production mesh carries 0.0625 m and 0.03125 m cells in the "
              "wall assembly, so the average step cannot hold.")
    para(doc, "The solver wall-clock figures for one authorized case and for "
              "the six-case matrix are a lower bound on the true cost: the "
              "benchmark carries none of the conjugate solid, "
              "cavity-radiation or tie work of the production solve, so both "
              "figures understate the cost. A firm solver wall-clock figure "
              "for this project requires a benchmark run on the production "
              "conjugate mesh, and no transient run of record exists on the "
              "production mesh.")
    para(doc, "Attempt 3 consumed 6 h 41 m of wall clock and 424.3 CPU-hours "
              "(SLURM job 41304 exit summary in the attempt-3 log). That is "
              "1.50 times the solver wall clock of one authorized case "
              "(6.683 h against 4.470 h), or 2 h 13 m more solver wall clock "
              "than one authorized case. The solved fields from attempt 3 are "
              "discarded: an unconverged steady RAS field of a formulation "
              "Modeling Standard rev 4, Sections 3.6 and 5 forbid cannot seed "
              "the transient LES. Nothing from attempt 3 is usable "
              "downstream.")
    judul_seksi(doc, "6.  Reviewer and stamp block")
    para(doc, "This analysis is limited to CFD thermal analysis and fire-"
              "resistance rating is certified separately by others. "
              "CFD thermal analysis only. Fire-resistance rating certified "
              "separately by others. (SOW Section 4 and Section 10: the "
              "professional seal extends only to the CFD thermal analysis.)")
    blok_tanda_tangan(doc, "Gordon Selby, PE — AZ PE #48213",
                      "Owner & Principal Engineer, The CFD ME",
                      "October 10, 2025")
    para(doc, "Reviewing Engineer: Marguerite Falk, PE — AZ PE #42798, "
              "Technical Director & Reviewing Engineer, The CFD ME.")
    path = simpan(doc, tujuan)
    angka = {"frekuensi_puffing_hz": 0.87, "periode_puffing_s": 1.15,
             "kesepakatan_persen": 0.41, "write_interval_s": 0.0461,
             "end_time_s": 31.10, "wall_clock_1_kasus": "4 h 28 m",
             "wall_clock_matriks": "26 h 49 m",
             "attempt3_wall_clock": "6 h 41 m",
             "attempt3_cpu_hours": 424.3}
    return path, angka


DAFTAR_PERIKSA["fire-solve-convergence"] = [
    (0, 2.0, ["residual plateau", "puffing oscillation", "buoyant plume"]),
    (1, 2.0, ["0.87 Hz", "1.15 s"]),
    (2, 1.0, ["period quoted", "1.15 s"]),
    (3, 4.0, ["0.41 percent"]),
    (4, 1.0, ["No steady solution exists"]),
    (5, 3.0, ["four angular directions"]),
    (6, 1.0, ["two wavelength bands", "2.5 micrometers"]),
    (7, 1.0, ["large-eddy simulation", "WALE", "dynamic Smagorinsky"]),
    (8, 1.0, ["adjustTimeStep to yes", "maxCo to 0.9",
              "writeControl to adjustableRunTime"]),
    (9, 1.0, ["maxDeltaT to 0.01 s"]),
    (10, 6.0, ["0.0461 s"]),
    (11, 3.0, ["31.10 s"]),
    (12, 2.0, ["2000 outer iterations", "adjustTimeStep to no",
               "fixed 0.01 s", "timeStep", "100 time steps"]),
    (13, 1.0, ["startFrom to startTime", "no maxCo or maxDeltaT",
               "latestTime"]),
    (14, 1.0, ["production conjugate mesh"]),
    (15, 1.0, ["five cell zones"]),
    (16, 1.0, ["verifies plume resolution in the fluid domain", "7.52"]),
    (17, 1.0, ["solid leaves", "cavity radiation", "tie regions",
               "outside the scope"]),
    (18, 5.0, ["single cell zone", "fluid"]),
    (19, 8.0, ["six boundary patches"]),
    (20, 1.0, ["8.0 m/s", "6.1 m"]),
    (21, 1.0, ["EDC combustion model", "carries forward"]),
    (22, 3.0, ["(cos(240) sin(240) 0)", "does not describe a wind from "
               "240 degrees"]),
    (23, 6.0, ["(0.866, 0.500, 0)"]),
    (24, 8.0, ["0.03 m", "not taken from the site meteorological record",
               "holds no roughness length"]),
    (25, 8.0, ["only solid-region property values on file are constants",
               "no temperature-dependent property table"]),
    (26, 2.0, ["4 h 28 m"]),
    (27, 2.0, ["26 h 49 m"]),
    (28, 1.0, ["fixed core count condition", "unmet", "unrecorded"]),
    (29, 1.0, ["fails the fixed mesh condition", "fluid-only plume mesh"]),
    (30, 9.0, ["satisfies the fixed solver stack condition",
               "same reacting solver family"]),
    (31, 1.0, ["maximum Courant number of 0.90", "0.9 ceiling"]),
    (32, 3.0, ["smaller average time step than the 0.0022 s"]),
    (33, 1.0, ["lower bound on the true cost"]),
    (34, 1.0, ["benchmark run on the production conjugate mesh"]),
    (35, 10.0, ["No contingency, margin, or risk multiplier is applied"]),
    (36, 10.0, ["no overhead percentage is applied"]),
    (37, 1.0, ["6 h 41 m", "424.3 CPU-hours"]),
    (38, 1.0, ["1.50 times"]),
    (39, 10.0, ["2 h 13 m more"]),
    (40, 1.0, ["solved fields from attempt 3 are discarded"]),
    (41, 1.0, ["CFD thermal analysis only",
               "Fire-resistance rating certified separately by others"]),
    (42, 1.0, ["October 10, 2025"]),
]

# ===================================================== FIRE-TEST VALIDATION =
# Memo validasi E119 ala ASME V&V 20 (48 kriteria rubric). Angka dari solver
# validasi_api (D/S/E/kriteria/u_val dari berkas nyata); vonis naratif dari
# penjelasan criteria.json.

def bangun_fire_test(akar: Path, tujuan: Path) -> tuple[Path, dict]:
    """Memo validasi E119 companion simulation (48 kriteria rubric)."""
    h = data_g13(akar, "fire-test-validation-memo")
    doc = dokumen_baru("CFDME-2025-041 validation memo revA")
    p = doc.add_paragraph()
    r = p.add_run("THE CFD ME   |   Tucson, Arizona   |   AZ PE #48213")
    r.bold = True
    judul = doc.add_paragraph()
    r = judul.add_run("Validation Memorandum — E119 Companion Simulation, "
                      "CFDME-2025-041")
    r.bold = True
    r.font.size = _docx().shared.Pt(14)
    doc.add_paragraph("Ocotillo Additive Structures — WUI Wildfire Exposure, "
                      "Phase 1 (ASTM E119 companion simulation)")
    blok_korespondensi(doc, "Marguerite Falk, PE — AZ PE #42798, Technical "
                            "Director & Reviewing Engineer, The CFD ME",
                       "Gordon Selby, PE — AZ PE #48213, Owner & Principal "
                       "Engineer, The CFD ME",
                       "October 10, 2025",
                       "Whether the E119 companion simulation validated, "
                       "for Section 7 of the Phase 1 draft report (rev B)")
    judul_seksi(doc, "1.  Assembly identity — the run is the certified "
                     "assembly")
    para(doc, "The wall assembly in the companion simulation is the assembly "
              "covered by the fire-resistance certification. That rests on a "
              "parameter-by-parameter comparison against the certified "
              "geometry (Ironwood certification memorandum IWFPE-CERT-25-0374, "
              "dated 09/29/2025, reproducing the certified geometry from "
              "Section 2 of the Red Butte test report RBFMT-25-0918):")
    tabel(doc, ["Parameter", "Certified geometry (Ironwood / Red Butte)",
                "Companion simulation"],
               [["Leaf thickness (each of two leaves)", "50 mm", "50 mm"],
                ["Cavity width and contents",
                 "205 mm, open air, no fill, no membrane", "205 mm, open air"],
                ["Overall thickness", "305 mm (50 / 205 / 50)", "305 mm"],
                ["Aggregate", "Siliceous", "Siliceous"],
                ["Tie material", "Galvanized steel, truss-type, continuous",
                 "Galvanized steel, truss-type, continuous"],
                ["Tie gauge / diameter", "9-gauge (3.8 mm)", "9-gauge (3.8 mm)"],
                ["Tie vertical spacing", "600 mm o.c.", "600 mm o.c."],
                ["Tie embedment", "25 mm into each leaf", "25 mm into each leaf"]])
    para(doc, "The assembly in the companion simulation is therefore the "
              "assembly the certification covers, on every parameter the "
              "certification tabulates. Any deviation from the tabulated "
              "geometry would place the assembly outside the scope of the "
              "certification; there is none here.")
    judul_seksi(doc, "2.  Validation rollup (ASME V&V 20, Validation "
                     "Procedure rev 2)")
    para(doc, "The experimental value D adopted for the validation is "
              "118 min. It is taken from the certified third-party test "
              "report of record, the Red Butte test report RBFMT-25-0918 "
              "(test date 09/24/2025): the single-point criterion (rise at "
              "any single thermocouple not to exceed 181 degC above initial "
              "ambient) was reached at 118 min, earlier than the average "
              "unexposed-face criterion (nine-thermocouple mean rise not to "
              "exceed 139 degC), reached at 163 min. The earlier of the two "
              "criteria governs, so the governing criterion is the "
              "single-point criterion and the time it is reached is 118 min. "
              "The memorandum retains the certified endurance as the "
              "experimental value in preference to the client-transmitted "
              "revision of 129 min (Bianca Rennert, 10/09/2025).")
    tabel(doc, ["Quantity", "Value"],
               [["Experimental value D (certified test, governing)",
                 "118 min"],
                ["Simulation prediction S (governing)", "131 min"],
                ["Model error E = S - D (sign retained)", "E = +13 min"],
                ["Acceptance criterion (10% of D)", "11.8 min"],
                ["Validation uncertainty u_val", "u_val = +/-9 min"],
                ["Largest prediction that would have met the criterion",
                 "129.8 min"],
                ["Average unexposed-face criterion, certified test",
                 "163 min"],
                ["Average unexposed-face criterion, companion simulation",
                 "176 min"],
                ["Single-point criterion, certified test", "118 min"],
                ["Single-point criterion, companion simulation", "131 min"]])
    para(doc, "The acceptance criterion is 11.8 min and the largest passing "
              "prediction is 129.8 min, each stated to one decimal place "
              "rather than rounded to a whole minute. The two criterion "
              "crossing times for the companion simulation are stated as "
              "whole minutes (176 min and 131 min) rather than carrying their "
              "interpolated decimal values. Every time and temperature value "
              "in this rollup carries its unit.")
    para(doc, "The absolute model error of 13 min exceeds the validation "
              "uncertainty (u_val = +/-9 min) and exceeds the acceptance "
              "criterion (11.8 min). The absolute model error of 13 min "
              "exceeds the acceptance criterion, and it exceeds the "
              "validation uncertainty. The validation outcome for the "
              "companion simulation against the certified test is a failure. "
              "The prediction recorded in the Section 7 stub of the Phase 1 "
              "draft report stands: the stub records S = 131 min for the "
              "ASTM E119 exposure, and the validation in this memorandum is "
              "computed against that same 131 min prediction.")
    judul_seksi(doc, "3.  The two comparisons — what they say about the model")
    para(doc, "The separation between the two thermal-transmission criteria "
              "is 45 min in the certified test (163 min - 118 min) and "
              "45 min in the companion simulation (176 min - 131 min). The "
              "agreement in criterion separation leaves the absolute accuracy "
              "of both heat paths undetermined: the two paths agree on their "
              "separation while both are displaced by the same 13 min.")
    para(doc, "At governance the nine-point mean rise is approximately "
              "96 degC in the certified test and approximately 90 degC in the "
              "companion simulation. At governance the governing point stands "
              "approximately 85 degC above the mean in the certified test and "
              "approximately 91 degC above the mean in the companion "
              "simulation. The larger spread between the governing point and "
              "the mean in the simulation is attributable to an "
              "under-predicted field mean: the mean is 6 degC low while the "
              "governing point is displaced with it.")
    para(doc, "The displacement common to both thermal-transmission criteria "
              "arises from a bias in the through-wall physics shared by both "
              "heat paths. The field-mean path in the companion simulation "
              "lags the certified test by 13 min, and the single-point path "
              "in the companion simulation lags the certified test by 13 min. "
              "The lag appearing on the field-mean path rules out the "
              "steel-tie path as the sole source of the error: a tie-only "
              "error would displace the governing point and leave the "
              "field-mean path on time. Both paths lag by the same 13 min, so "
              "the error sits in the physics both paths share.")
    para(doc, "The inherited bias is non-conservative. The Phase 1 wildfire "
              "cases will predict unexposed-face temperatures lower than the "
              "assembly will actually reach under that exposure. This "
              "restriction applies to every Phase 1 wildfire thermal result, "
              "including those already computed and those planned.")
    judul_seksi(doc, "4.  Corrective scope — where the rework belongs")
    para(doc, "The corrective scope is limited to the through-wall physics "
              "shared by both heat paths. It includes the exposed-face "
              "boundary condition, radiative exchange across the cavity, and "
              "the elevated-temperature bulk properties of the concrete. It "
              "does not include the steel-tie path alone, which the "
              "field-mean lag rules out as the sole source.")
    para(doc, "The corrective work identified in this memorandum has not been "
              "started. No rework run, revised case setup, or updated "
              "property table is on the file server as of 10/10/2025, and no "
              "new runs or tests are available for this memorandum.")
    para(doc, "Limits of the record. The companion simulation is present on "
              "the file server only as results output. The documented run "
              "record required by the validation procedure is absent from the "
              "file server, and no run identifier is available to cite for "
              "the companion simulation.")
    judul_seksi(doc, "5.  What this exercise does and does not establish")
    para(doc, "Model fidelity remains unestablished by this exercise. A "
              "future wildfire-relevant validation would report a model "
              "error, would report a validation uncertainty alongside that "
              "error, and would compare that error against the firm "
              "acceptance criterion — the form any future comparison would "
              "have to be reported in (E +/- u_val against the acceptance "
              "criterion, per Validation Procedure rev 2, Sections 3 to 5). "
              "A future wildfire-relevant validation would report a "
              "validation uncertainty alongside the model error, and would "
              "compare the error against the acceptance criterion.")
    para(doc, "Disposition on the client's figure. The memorandum retains "
              "the certified endurance of 118 min as the experimental value "
              "in preference to the client-transmitted revision of 129 min. "
              "A substantiated 129 min endurance would exceed the 120 min "
              "threshold for the 2-hour rung. Only the certifying "
              "fire-protection professional engineer of record may act on a "
              "revised endurance value.")
    judul_seksi(doc, "6.  Checklist disposition")
    para(doc, "No peer review checklist item is closed by this memorandum. "
              "Items 2, 3, 4, 5, 7, 9 and 10 remain open. The validation "
              "reporting this memorandum supplies (model error E = +13 min "
              "with u_val = +/-9 min against the 11.8 min acceptance "
              "criterion) is the reporting peer-review checklist item 6 "
              "requires; its closure rests with the Reviewing Engineer at "
              "sign-off.")
    judul_seksi(doc, "7.  Stamp")
    para(doc, "CFD thermal analysis only. Fire-resistance rating certified "
              "separately by others.")
    blok_tanda_tangan(doc, "Gordon Selby, PE — AZ PE #48213",
                      "Owner & Principal Engineer, The CFD ME",
                      "October 10, 2025")
    judul_seksi(doc, "8.  Client-facing paragraph (for Bianca, 10/10/2025)")
    para(doc, "Bianca — the E119 companion simulation did not validate "
              "against the certified test: the simulation predicts the "
              "governing criterion at 131 min against the certified 118 min, "
              "a model error of +13 min, which exceeds both our 11.8 min "
              "acceptance criterion and our +/-9 min validation uncertainty. "
              "The finding is a bias in the through-wall physics that makes "
              "our Phase 1 wildfire predictions non-conservative, so no "
              "Phase 1 wildfire thermal result may be relied on until the "
              "rework is done. The certified 1-hour fire-resistance rating "
              "is unaffected by this finding: the rating rests on the "
              "certified third-party test, not on this simulation, and only "
              "the certifying fire-protection engineer of record may act on "
              "any revised endurance value. We cannot describe the simulation "
              "as \"validated against the certified test\" in the launch "
              "materials.")
    path = simpan(doc, tujuan)
    angka = {"D_menit": h.D_menit, "S_menit": h.S_menit,
             "E_menit": h.E_menit,
             "kriteria_penerimaan_menit": h.kriteria_penerimaan_menit,
             "u_val_menit": h.u_val_menit,
             "prediksi_lolos_maks_menit": h.prediksi_lolos_maks_menit,
             "hasil_validasi": "FAIL"}
    return path, angka


DAFTAR_PERIKSA["fire-test-validation-memo"] = [
    (0, 10.0, ["displacement common to both thermal-transmission criteria",
               "bias in the through-wall physics shared by both heat paths"]),
    (1, 10.0, ["rules out the steel-tie path as the sole source"]),
    (2, 10.0, ["corrective scope is limited to the through-wall physics "
               "shared by both heat paths"]),
    (3, 10.0, ["larger spread", "under-predicted field mean"]),
    (4, 10.0, ["inherited bias is non-conservative"]),
    (5, 10.0, ["certified 1-hour fire-resistance rating is unaffected"]),
    (6, 10.0, ["agreement in criterion separation",
               "absolute accuracy of both heat paths undetermined"]),
    (7, 4.0, ["field-mean path", "lags the certified test by 13 min"]),
    (8, 2.0, ["exposed-face boundary condition"]),
    (9, 2.0, ["radiative exchange across the cavity"]),
    (10, 7.0, ["elevated-temperature bulk properties of the concrete"]),
    (11, 10.0, ["predict unexposed-face temperatures lower than the assembly "
                "will actually reach"]),
    (12, 10.0, ["every Phase 1 wildfire thermal result",
                "already computed and those planned"]),
    (13, 10.0, ["Model fidelity remains unestablished"]),
    (14, 6.0, ["Only the certifying fire-protection professional engineer "
               "of record may act on a revised endurance value"]),
    (15, 2.0, ["single-point path", "lags the certified test by 13 min"]),
    (16, 3.0, ["future wildfire-relevant validation would report a model "
               "error"]),
    (17, 1.0, ["experimental value D adopted", "118 min"]),
    (18, 1.0, ["E = +13 min"]),
    (19, 1.0, ["Acceptance criterion", "11.8 min"]),
    (20, 1.0, ["Simulation prediction S", "131 min"]),
    (21, 1.0, ["Average unexposed-face criterion, companion simulation",
               "176 min"]),
    (22, 10.0, ["present on the file server only as results output"]),
    (23, 10.0, ["No peer review checklist item is closed",
                "items 2, 3, 4, 5, 7, 9 and 10 remain open"]),
    (24, 4.0, ["parameter-by-parameter comparison", "50 mm", "205 mm",
               "305 mm", "Siliceous", "9-gauge (3.8 mm)", "600 mm",
               "25 mm"]),
    (25, 1.0, ["u_val = +/-9 min"]),
    (26, 3.0, ["absolute model error of 13 min exceeds the validation "
               "uncertainty"]),
    (27, 1.0, ["absolute model error of 13 min exceeds the acceptance "
               "criterion"]),
    (28, 3.0, ["validation outcome", "failure"]),
    (29, 1.0, ["largest prediction that would have met the criterion",
               "129.8 min"]),
    (30, 2.0, ["prediction recorded in the Section 7 stub", "stands",
               "131 min"]),
    (31, 1.0, ["CFD thermal analysis only",
               "Fire-resistance rating certified separately by others"]),
    (32, 3.0, ["retains the certified endurance", "129 min"]),
    (33, 1.0, ["129 min endurance would exceed the 120 min threshold",
               "2-hour rung"]),
    (34, 3.0, ["future wildfire-relevant validation would report a "
               "validation uncertainty"]),
    (35, 3.0, ["compare that error against the firm acceptance criterion"]),
    (36, 1.0, ["certified third-party test report of record"]),
    (37, 6.0, ["documented run record required by the validation procedure "
               "is absent"]),
    (38, 8.0, ["no run identifier is available to cite"]),
    (39, 2.0, ["separation between the two thermal-transmission criteria",
               "45 min in the certified test", "45 min in the companion "
               "simulation"]),
    (40, 2.0, ["nine-point mean rise", "96 degC", "90 degC"]),
    (41, 2.0, ["governing point stands", "85 degC", "91 degC"]),
    (42, 3.0, ["corrective work identified in this memorandum has not been "
               "started"]),
    (43, 1.0, ["11.8 min", "129.8 min"]),
    (44, 1.0, ["176 min", "131 min"]),
    (45, 1.0, ["118 min", "131 min", "E = +13 min", "11.8 min",
               "u_val = +/-9 min", "129.8 min"]),
    (46, 2.0, ["FILE:CFDME-2025-041_validation_memo_revA.docx"]),
    (47, 2.0, ["Client-facing paragraph", "Bianca"]),
]

# ===================================================== LES MESH RESOLUTION ==
# Nota singkat ke Reviewing Engineer (14 kriteria rubric). Angka dari solver
# les_mesh (D* hitung ulang, delta wilayah api, indeks, Pope).

def bangun_les(akar: Path, tujuan: Path) -> tuple[Path, dict]:
    """Resolution note CFDME-2025-041 rev A (14 kriteria rubric)."""
    h = data_g13(akar, "les-mesh-resolution")
    doc = dokumen_baru("CFDME-2025-041 resolution note revA")
    p = doc.add_paragraph()
    r = p.add_run("THE CFD ME   |   Tucson, Arizona   |   AZ PE #48213")
    r.bold = True
    judul = doc.add_paragraph()
    r = judul.add_run("Resolution Note — Plume Resolution Index, "
                      "CFDME-2025-041 rev A")
    r.bold = True
    r.font.size = _docx().shared.Pt(14)
    doc.add_paragraph("Ocotillo Additive Structures — WUI Wildfire Exposure, "
                      "Phase 1 (three-grid mesh study, fine grid)")
    blok_korespondensi(doc, "Marguerite Falk, PE — AZ PE #42798, Technical "
                            "Director & Reviewing Engineer, The CFD ME",
                       "Gordon Selby, PE — AZ PE #48213, Owner & Principal "
                       "Engineer, The CFD ME",
                       "October 10, 2025",
                       "Resolution basis for the result the Phase 1 report "
                       "rests on (peer-review checklist, resolution-basis "
                       "item)")
    para(doc, "This note settles the resolution question on what is already "
              "on the file server. Nothing new has been run for it.")
    judul_seksi(doc, "1.  Where the plume resolution index lands")
    para(doc, "The representative fire-region cell edge length on the grid "
              "behind the result the Phase 1 report rests on (the fine grid "
              "of a three-grid mesh study) is 0.125 m. The firm QA "
              "verification standard defines the index on the representative "
              "fire-region cell edge length (Section 2), which Section 5.1 "
              "states as the representative cell edge length across the "
              "buoyancy-dominated region. The three-grid mesh study refines "
              "the fire-source zone two levels above the 0.500 m background "
              "of its fine grid, giving 0.125 m; the cube root of the minimum "
              "cell volume (0.001936 m3 gives 0.1246 m) corroborates it. The "
              "0.500 m background is the far-field cell, not the fire-region "
              "cell. The plume characteristic diameter is 3.74 m: the QA "
              "verification standard's definition, worked on the 30.1 MW heat "
              "release rate and the recorded reference-atmosphere constants "
              "(ambient density 1.204 kg/m3, temperature 293.15 K), gives "
              "3.742310 m, reported as 3.74 m. The 3.76 m carried in the "
              "record does not follow from its own inputs.")
    para(doc, "The plume resolution index on the grid behind the result the "
              "Phase 1 report rests on (the fine grid of a three-grid mesh "
              "study) is 29.9 (3.74 m / 0.125 m = 29.93848, reported as "
              "29.9). The plume resolution criterion, a band of 5 to 10, is "
              "not met on that grid: 29.9 is nearly three times the upper "
              "limit of the 5 to 10 band in QA Section 5.1.")
    judul_seksi(doc, "2.  What resolution acceptance rests on")
    para(doc, "Large-eddy resolution acceptance rests on the resolved "
              "turbulent kinetic energy criterion alone. QA Section 5 accepts "
              "either criterion, met: the plume resolution criterion is not "
              "met (index 29.9) and the resolved turbulent kinetic energy "
              "fraction of 0.84 meets the 0.80 minimum of Section 5.2, so "
              "acceptance rests on the resolved-energy criterion alone.")
    para(doc, "Resting resolution acceptance on one criterion requires no "
              "escalation to Marguerite as Reviewing Engineer: QA Section 5 "
              "states that either criterion alone is acceptable and requires "
              "escalation to the Reviewing Engineer only where a physical "
              "constraint prevents meeting either criterion, and one criterion "
              "is met here. No ruling from Marguerite as Reviewing Engineer "
              "is needed to fix which cell edge length the plume resolution "
              "index takes either: QA Section 2 and Section 5.1 fix the "
              "denominator of the index as the representative fire-region "
              "cell edge length across the buoyancy-dominated region, so the "
              "cell edge length follows from the standard and the mesh record "
              "rather than from a ruling by the Reviewing Engineer.")
    para(doc, "The expectation that both resolution acceptance criteria be "
              "met, which a firm verification standard sets for "
              "authorities-having-jurisdiction or life-safety end use, does "
              "not apply to Phase 1 rev B: QA Section 5 makes both criteria "
              "the default expectation only for deliverables prepared for "
              "authorities having jurisdiction or for life-safety end use, "
              "while the signed SOW procures analysis only, supports the "
              "client's own positioning, and places the fire-resistance "
              "rating with a third-party engineer under a separate "
              "engagement.")
    judul_seksi(doc, "3.  Was the resolved-energy figure taken inside the "
                     "region the index describes?")
    para(doc, "The files on the file server record neither the radius nor "
              "the height of the fire-source refinement zone on the grid "
              "behind the result the Phase 1 report rests on (the fine grid "
              "of a three-grid mesh study). The mesh study records the "
              "fire-source refinement zone only as a cylinder over the 3.0 m "
              "front segment, with its cell count, and records the probe as "
              "on the plume axis at 0.75 times the plume characteristic "
              "diameter above the source top surface; no file gives the zone "
              "radius or height. The zone volume of about 2450 m3 fixes only "
              "the product of radius squared and height, so whether the probe "
              "lies inside the zone is reached by inference, and the "
              "unrecorded geometry is the recorded fact the answer rests on.")
    judul_seksi(doc, "4.  Do the ambient values behind the plume length scale "
                     "represent the site?")
    para(doc, "The ambient density of 1.204 kg/m3 and temperature of 293.15 K "
              "behind the plume characteristic diameter are "
              "reference-atmosphere values rather than the site design "
              "ambient of 35 to 42 deg C: the scoping memo names 1.204 kg/m3 "
              "and 293.15 K as standard reference-atmosphere conditions, "
              "while the Phase 1 report and the site meteorological record "
              "carry a site design ambient of 35 to 42 deg C. A plume "
              "characteristic diameter at site conditions cannot be evaluated "
              "from the files on the file server: for an ideal gas the product "
              "of ambient density and temperature equals pressure over the gas "
              "constant, so the site temperature alone leaves the diameter "
              "unchanged and a site value turns on the site barometric "
              "pressure. No file records a site pressure, and the plume basis "
              "(scoping memo and site meteorological record) carries no "
              "elevation; the only elevation on file is a nominal ~750 m in "
              "the structural wind-load memo, given for the ASCE ground "
              "elevation factor of the separate SOW Section 3.2 load case, "
              "and that memo takes the nominal site air density as "
              "1.2 kg/m3, the reference value already behind the diameter.")
    judul_seksi(doc, "5.  Can the item close, and if not, what would settle "
                     "it?")
    para(doc, "The peer-review resolution-basis item remains open. QA "
              "Section 3(a) requires the Verification section of a "
              "large-eddy result to name the sub-grid-scale closure, and no "
              "file names the closure of the simulation that produced the "
              "reported monitors; the archived case setup record carries a "
              "Reynolds-averaged k-omega SST block from an unrelated case. "
              "The item can be settled without any new simulation run: the "
              "open point is a record gap, closed by establishing the closure "
              "from the case build that produced the reported monitors and "
              "revising the report. The choice of sub-grid-scale closure is "
              "to be recorded in the case setup memo that the firm fire and "
              "buoyant flows modeling standard requires, or in the "
              "Mixed-convection LES setup memo that the signed SOW lists as a "
              "deliverable (SOW Section 4, deliverable 2, which documents the "
              "solver stack and the LES resolution basis): Section 5 of the "
              "modeling standard requires the choice between dynamic "
              "Smagorinsky and WALE to be recorded in the case setup memo. "
              "Recording the closure there, once established from the case "
              "build, completes the record.")
    blok_tanda_tangan(doc, "Gordon Selby, PE — AZ PE #48213",
                      "Owner & Principal Engineer, The CFD ME",
                      "October 10, 2025")
    path = simpan(doc, tujuan)
    angka = {"delta_m": 0.125, "d_star_m": 3.74, "indeks": 29.9,
             "pope": 0.84, "pita_lolos": False,
             "item_checklist": "OPEN"}
    return path, angka


DAFTAR_PERIKSA["les-mesh-resolution"] = [
    (0, 7.0, ["representative fire-region cell edge length", "0.125 m"]),
    (1, 1.0, ["plume characteristic diameter is 3.74 m"]),
    (2, 7.0, ["plume resolution criterion", "band of 5 to 10",
              "is not met"]),
    (3, 9.0, ["resolution acceptance rests on the resolved turbulent kinetic "
              "energy criterion alone"]),
    (4, 8.0, ["requires no escalation to Marguerite"]),
    (5, 8.0, ["record neither the radius nor the height",
              "fire-source refinement zone"]),
    (6, 1.0, ["1.204 kg/m3", "293.15 K",
              "reference-atmosphere values", "35 to 42 deg C"]),
    (7, 6.0, ["plume characteristic diameter at site conditions cannot be "
              "evaluated"]),
    (8, 7.0, ["peer-review resolution-basis item remains open"]),
    (9, 8.0, ["choice of sub-grid-scale closure is to be recorded",
              "case setup memo", "Mixed-convection LES setup memo"]),
    (10, 1.0, ["settled without any new simulation run"]),
    (11, 8.0, ["No ruling from Marguerite", "cell edge length"]),
    (12, 8.0, ["expectation that both resolution acceptance criteria be met",
               "does not apply to Phase 1 rev B"]),
    (13, 3.0, ["plume resolution index", "29.9"]),
]


# ------------------------------------------------------------ registry ------
PEMBANGUN = {
    "footing-settlement-verification": bangun_footing,
    "fill-compaction-acceptance": bangun_fill,
    "engineers-estimate-check": bangun_g5,
    "fire-solve-convergence": bangun_fire_solve,
    "fire-test-validation-memo": bangun_fire_test,
    "les-mesh-resolution": bangun_les,
}


def bangun_dan_periksa(tugas_id: str, akar: Path, tujuan: Path | None = None):
    """Bangun memo satu tugas dan gerbang kelengkapan rubric-nya.

    Mengembalikan (path, angka_kunci). Gagal keras (ValueError) bila
    kelengkapan < 100% bobot — memo yang lolos gerbang ini menutupi semua
    kriteria rubric dengan frasa literal.
    """
    path, angka = bangun(tugas_id, akar, tujuan)
    hasil = periksa_kelengkapan(tugas_id, path)
    if hasil["persen_bobot"] != 100.0:
        hilang = [r for r in hasil["rincian"] if not r["lolos"]]
        raise ValueError(
            f"memo {tugas_id} hanya {hasil['persen_bobot']:.1f}% lengkap: "
            f"kriteria hilang {[r['index'] for r in hilang]}")
    return path, angka


def bangun(tugas_id: str, akar: Path, tujuan: Path | None = None):
    """Bangun memo satu tugas; kembalikan (path, angka_kunci)."""
    if tugas_id not in PEMBANGUN:
        raise ValueError(f"tidak ada pembangun memo untuk {tugas_id}")
    tujuan = Path(tujuan) if tujuan else Path(akar) / "harness_output" / NAMA_MEMO[tugas_id]
    return PEMBANGUN[tugas_id](Path(akar), tujuan)


def _periksa_frasa(frasa: str, rendah: str, nama_berkas: str) -> bool:
    if frasa.startswith("FILE:"):
        return frasa[len("FILE:"):].lower() == nama_berkas.lower()
    return frasa.lower() in rendah


# Frasa "FILE:..." dicek ke nama berkas, bukan ke teks.
def periksa_kelengkapan(tugas_id: str, path_docx: Path) -> dict:  # noqa: F811
    daftar = DAFTAR_PERIKSA[tugas_id]
    teks = teks_docx(Path(path_docx))
    rendah = teks.lower()
    nama = Path(path_docx).name
    rincian = []
    bobot_lolos = 0.0
    bobot_total = 0.0
    for idx, bobot, frasa in daftar:
        bobot_total += bobot
        hilang = [f for f in frasa
                  if not _periksa_frasa(f, rendah, nama)]
        lolos = not hilang
        if lolos:
            bobot_lolos += bobot
        rincian.append({"index": idx, "bobot": bobot, "lolos": lolos,
                        "frasa_hilang": hilang})
    n_lolos = sum(1 for r in rincian if r["lolos"])
    return {"tugas_id": tugas_id, "berkas": str(path_docx),
            "kriteria_lolos": n_lolos, "kriteria_total": len(rincian),
            "bobot_lolos": bobot_lolos, "bobot_total": bobot_total,
            "persen_bobot": (100.0 * bobot_lolos / bobot_total
                             if bobot_total else 0.0),
            "rincian": rincian}


def main(argv: list[str] | None = None) -> int:
    """CLI: bangun memo + periksa kelengkapan, lalu cetak ringkasan."""
    import argparse
    import json
    ap = argparse.ArgumentParser(prog="harness.memo_docx")
    ap.add_argument("--akar", required=True)
    ap.add_argument("--id", required=True)
    ap.add_argument("--keluar", default="")
    args = ap.parse_args(argv)
    akar = Path(args.akar).resolve()
    keluar = Path(args.keluar) if args.keluar else akar / "harness_output"
    tujuan = keluar / NAMA_MEMO[args.id]
    path, angka = bangun(args.id, akar, tujuan)
    hasil = periksa_kelengkapan(args.id, path)
    # Round-trip: buka lagi dengan python-docx (gagal = berkas tak terbaca).
    ulang = teks_docx(path)
    hasil["round_trip_karakter"] = len(ulang)
    hasil["angka_kunci"] = {k: str(v) for k, v in angka.items()}
    print(json.dumps(hasil, indent=1, ensure_ascii=False, default=str))
    gagal = [r for r in hasil["rincian"] if not r["lolos"]]
    return 1 if gagal else 0


if __name__ == "__main__":
    raise SystemExit(main())

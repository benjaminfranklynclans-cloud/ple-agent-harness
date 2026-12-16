"""Gerbang CERMIN RUBRIK — pemeriksa berkas jawaban rubric sebelum kirim.

Tambang putaran 2 (8 Des 2026), menanam aturan cermin rubrik putaran 1
(skill penulisan_writeup_kaggle) menjadi gerbang yang bisa MENOLAK berkas:

  1. JUDUL = KATA RUBRIK — frasa wajib kriteria harus berada di dalam seksi
     berjudul (Heading), bukan menumpuk di pembuka/tanpa seksi. (Daftar
     periksa gelombang 16 hanya memeriksa kehadiran di seluruh dokumen.)
  2. BUKTI INLINE — seksi yang memuat frasa kriteria wajib memuat bukti
     angka (bilangan, idealnya bersatuan) di seksi yang sama.
  3. NALAR SEBELUM SIMPULAN — di seksi itu, bukti angka pertama harus muncul
     SEBELUM penanda simpulan/putusan pertama.
  4. PUTUSAN EKSPLISIT — seksi memuat penanda disposisi (acceptable / meets /
     exceeds / not approved / recommend / disposition / pass / fail ...).
  5. ANTI-PADDING — seksi panjang (>150 kata) tanpa satu pun angka ditandai
     risiko verbositas (bias panjang-terdokumentasi penilai LLM).

Ini BUKAN skor juri — tidak ada endpoint juri lokal. Ini gerbang bentuk:
berkas yang gagal di sini hampir pasti kehilangan poin kriteria di juri,
berkas yang lolos tetap harus dinilai juri sungguhan.

Pemakaian:
    python -m harness.cermin_rubrik <berkas.docx> <id_tugas>
    python -m harness.cermin_rubrik --semua-dev   # bangun 8 memo dev, periksa
Keluar 0 bila semua kriteria lolos semua cek; 1 bila ada yang gagal.
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

from . import memo_docx

# Penanda putusan = frasa disposisi rekayasa yang menyatakan vonis atas
# kriteria (bukan kata topiknya: "acceptance" adalah TOPIK memo LES, bukan
# putusan — pencocokan substring atas "accept" terbukti positif-palsu pada
# pengukuran pertama gerbang ini, 8 Des 2026; maka semua penanda di sini
# pola regex berbatas kata/frasa utuh).
PENANDA_SIMPULAN = (
    r"therefore", r"thus", r"in conclusion", r"conclusion", r"disposition",
    r"acceptable", r"not acceptable", r"satisfactory", r"unsatisfactory",
    r"meets", r"does not meet", r"not met", r"exceeds", r"falls short",
    r"recommend\w*", r"approved", r"not approved", r"\bpass(?:es|ed)?\b",
    r"\bfail(?:s|ed)?\b", r"complies", r"does not comply",
    r"remains open", r"stays open", r"can be closed", r"cannot be closed",
    r"does not close", r"confirmed", r"not confirmed", r"demonstrated",
    r"not demonstrated", r"\bstands\b", r"\bflagged\b", r"\bwaived\b",
    r"\bsuperseded\b", r"\bwithdrawn\b", r"\breject\w*", r"cannot be evaluated",
    r"can be settled", r"cannot be settled", r"requires no escalation",
)
POLA_PENANDA = re.compile("|".join(PENANDA_SIMPULAN), re.IGNORECASE)
POLA_ANGKA = re.compile(r"\d+(?:[.,]\d+)?")
BATAS_PADDING_KATA = 150


def seksi_dari_docx(path: Path) -> list[dict]:
    """Pecah docx menjadi seksi menurut paragraf Heading 1/2.

    Mengembalikan [{judul, teks}] — teks termasuk isi tabel di dalam seksi
    (tabel ditempel ke seksi berjalan; urutan tabel mengikuti urutan badan
    dokumen sebatas yang python-docx sediakan: paragraf dulu per blok).
    """
    import docx
    from docx.table import Table
    from docx.text.paragraph import Paragraph

    d = docx.Document(str(path))
    seksi: list[dict] = [{"judul": "", "teks": []}]
    for anak in d.element.body.iterchildren():
        if anak.tag.endswith("}p"):
            p = Paragraph(anak, d)
            gaya = (p.style.name or "") if p.style else ""
            if gaya.startswith("Heading"):
                seksi.append({"judul": p.text.strip(), "teks": []})
            else:
                seksi[-1]["teks"].append(p.text)
        elif anak.tag.endswith("}tbl"):
            t = Table(anak, d)
            for row in t.rows:
                seksi[-1]["teks"].append(
                    " | ".join(c.text for c in row.cells))
    return [{"judul": s["judul"], "teks": "\n".join(s["teks"])} for s in seksi]


def _posisi_pertama(teks: str, pola) -> int:
    m = pola.search(teks)
    return m.start() if m else -1


def _posisi_penanda(teks: str, penanda=None) -> int:
    m = POLA_PENANDA.search(teks)
    return m.start() if m else -1


def _kalimat_mengandung(teks: str, posisi: int) -> str:
    """Kalimat (perkiraan batas . ! ? / baris) yang memuat posisi."""
    awal = max(teks.rfind(s, 0, posisi) for s in (". ", "! ", "? ", "\n")) + 1
    akhir = [teks.find(s, posisi) for s in (". ", "! ", "? ", "\n")]
    akhir = [a for a in akhir if a >= 0]
    return teks[awal:min(akhir) if akhir else len(teks)]


STOPKATA = frozenset(
    "states that the a an and or of to in on for with without before after "
    "under over from into is are was were be been has have had not no yes "
    "it its this these those which who whom when where while so as at by "
    "per than then thus such other another any all each both more most "
    "only also must shall should would could can may might do does did "
    "given record stands issued issue issues".split())


def daftar_dari_criteria(akar_tugas: Path) -> list[dict] | None:
    """Daftar periksa OTOMATIS dari tests/grader/criteria.json tugas dev.

    Untuk tugas rubric tanpa DAFTAR_PERIKSA tulisan tangan (gelombang 16).
    Token kunci per kriteria = angka/tanggal/kode + frasa nama diri +
    kata isi langka (frekuensi dokumen rendah di himpunan kriteria tugas
    itu). Mode ini LEBIH LEMAH dari frasa literal tulisan tangan — ia
    memeriksa jejak topik kriteria, bukan kalimatnya — dan dilaporkan
    terpisah sebagai mode "otomatis".
    """
    import json
    from collections import Counter

    berkas = akar_tugas / "tests" / "grader" / "criteria.json"
    if not berkas.exists():
        return None
    try:
        data = json.loads(berkas.read_text())
        kriteria = data["criteria"]
    except Exception:  # noqa: BLE001
        return None
    df: Counter = Counter()
    per: list[tuple[int, float, str]] = []
    for k in kriteria:
        teks = re.sub(r"\(ver_[0-9a-f]+\)", "", k.get("criteria", ""))
        teks = re.sub(r"^\s*States that\s+", "", teks)
        per.append((int(k["index"]), float(k.get("numerical_weight", 1.0)),
                    teks))
        for kata in set(re.findall(r"[a-z]{5,}", teks.lower())):
            if kata not in STOPKATA:
                df[kata] += 1
    hasil = []
    for indeks, bobot, teks in per:
        token: list[str] = []
        token += re.findall(r"\d[\d.,/:-]*\d|\d", teks)          # angka/tanggal
        token += re.findall(r"\b[A-Z][A-Za-z]+(?:\s+[A-Z][A-Za-z]+)+", teks)
        token += re.findall(r"\b[A-Z]{2,}(?:-[A-Z0-9]+)?\b", teks)  # kode
        kata = [w for w in re.findall(r"[a-z]{5,}", teks.lower())
                if w not in STOPKATA]
        kata.sort(key=lambda w: (df[w], -len(w)))
        token += kata[:6]
        token = list(dict.fromkeys(t.lower() for t in token if len(t) >= 2))
        hasil.append({"indeks": indeks, "bobot": bobot, "token": token,
                      "teks_kriteria": teks.strip()})
    return hasil


def teks_dari_berkas(path: Path) -> list[dict]:
    """Seksi dari berkas deliverable: .docx terstruktur; .pdf/.txt/.md
    disegmentasi dari baris mirip judul (bernomor / kapital / Disposition)."""
    if path.suffix.lower() == ".docx":
        return seksi_dari_docx(path)
    if path.suffix.lower() == ".pdf":
        import pdfplumber

        with pdfplumber.open(str(path)) as pdf:
            teks = "\n".join((p.extract_text() or "") for p in pdf.pages)
    else:
        teks = path.read_text(errors="replace")
    seksi: list[dict] = [{"judul": "", "teks": []}]
    for baris in teks.splitlines():
        b = baris.strip()
        if (re.match(r"^\d+[.)]\s+\S", b) or re.match(r"^#{1,3}\s", b)
                or (len(b) > 3 and b.upper() == b and any(c.isalpha() for c in b))
                or b.startswith("Disposition")):
            seksi.append({"judul": b, "teks": []})
        else:
            seksi[-1]["teks"].append(baris)
    return [{"judul": s["judul"], "teks": "\n".join(s["teks"])} for s in seksi]


def periksa(path: Path, tugas_id: str, akar_tugas: Path | None = None) -> dict:
    """Periksa satu berkas deliverable lawan cermin rubrik tugasnya."""
    daftar = memo_docx.DAFTAR_PERIKSA.get(tugas_id)
    if daftar is None and akar_tugas is not None:
        otomatis = daftar_dari_criteria(akar_tugas)
        if otomatis:
            return _periksa_token(path, tugas_id, otomatis)
    if daftar is None:
        return {"tugas": tugas_id, "status": "TANPA_DAFTAR_PERIKSA",
                "persen_bobot_cermin": None, "rincian": []}
    seksi = teks_dari_berkas(path)
    # Teks yang bisa dicari mencakup JUDUL seksi (teks_docx gelombang 16
    # menghitung judul sebagai paragraf; mengecualikannya terbukti membuat
    # kriteria judul-seksi & kriteria "FILE:<nama>" gagal palsu).
    teks_semua = "\n".join(
        (s["judul"] + "\n" + s["teks"]) for s in seksi).lower()
    rincian = []
    bobot_lolos = 0.0
    bobot_total = 0.0
    for indeks, bobot, frasa_list in daftar:
        bobot_total += bobot
        frasa = []
        for f in frasa_list:
            if f.startswith("FILE:"):
                # Kriteria nama berkas: dinilai dari nama berkasnya sendiri.
                if f[5:] != path.name:
                    frasa.append("\x00takada\x00")
            else:
                frasa.append(f.lower())
        hadir = all(f in teks_semua for f in frasa)
        # seksi yang memuat frasa pertama (dan idealnya semua frasa)
        seksi_kena = None
        for s in seksi:
            penuh = (s["judul"] + "\n" + s["teks"]).lower()
            if s["judul"] and all(f in penuh for f in frasa):
                seksi_kena = s
                break
        if seksi_kena is None:
            for s in seksi:
                penuh = (s["judul"] + "\n" + s["teks"]).lower()
                if s["judul"] and frasa and frasa[0] in penuh:
                    seksi_kena = s
                    break
        if seksi_kena is None and frasa:
            # Kriteria bentuk dokumen (mis. kelima judul form hadir):
            # frasanya adalah judul-judul lintas seksi — nilai di tingkat
            # dokumen, bukan satu seksi.
            judul_semua = {s["judul"].lower() for s in seksi}
            if all(any(f in j for j in judul_semua) for f in frasa):
                seksi_kena = {"judul": "(dokumen)",
                              "teks": "\n".join(s["teks"] for s in seksi)}
        cek = {"HADIR": hadir, "SEKSI": seksi_kena is not None,
               "BUKTI": False, "URUTAN": False, "PUTUSAN": False}
        if seksi_kena is not None:
            teks_s = seksi_kena["teks"]
            pos_angka = _posisi_pertama(teks_s, POLA_ANGKA)
            pos_simpul = _posisi_penanda(teks_s)
            # Putusan boleh dinyatakan di JUDUL seksi (struktur BLUF —
            # "Disposition 1 — G-4 cannot be answered ..."): judul adalah
            # permukaan cermin rubrik, jadi ikut dipindai untuk PUTUSAN.
            putusan_di_judul = bool(POLA_PENANDA.search(seksi_kena["judul"]))
            cek["BUKTI"] = pos_angka >= 0
            cek["PUTUSAN"] = pos_simpul >= 0 or putusan_di_judul
            # URUTAN lolos bila: bukti mendahului putusan di badan, ATAU
            # kalimat putusan sendiri memuat angka (vonis berbukti, mis.
            # "is not met (index 29.9)"), ATAU putusan di judul dengan
            # bukti hadir di badan sesudahnya (BLUF). Yang ditolak gerbang
            # ini hanya vonis telanjang: putusan di badan mendahului semua
            # angka dan kalimatnya sendiri tak berangka.
            cek["URUTAN"] = (
                pos_angka >= 0 and cek["PUTUSAN"]
                and (pos_angka < pos_simpul or pos_simpul < 0
                     or putusan_di_judul
                     or bool(POLA_ANGKA.search(
                         _kalimat_mengandung(teks_s, pos_simpul)))))
        lolos = all(cek.values())
        if lolos:
            bobot_lolos += bobot
        rincian.append({"indeks": indeks, "bobot": bobot, "cek": cek,
                        "lolos": lolos,
                        "seksi": seksi_kena["judul"] if seksi_kena else None})
    padding = []
    for s in seksi:
        kata = len(s["teks"].split())
        if kata > BATAS_PADDING_KATA and not POLA_ANGKA.search(s["teks"]):
            padding.append({"judul": s["judul"], "kata": kata})
    return {
        "tugas": tugas_id, "status": "DIPERIKSA",
        "persen_bobot_cermin": (100.0 * bobot_lolos / bobot_total
                                if bobot_total else 0.0),
        "bobot_lolos": bobot_lolos, "bobot_total": bobot_total,
        "rincian": rincian, "padding": padding,
    }


def _periksa_token(path: Path, tugas_id: str, daftar: list[dict]) -> dict:
    """Mode otomatis (token kunci) untuk tugas tanpa daftar tulisan tangan.

    HADIR: >=70% token kriteria ada di teks. SEKSI: ada seksi berjudul
    memuat >=50% token. BUKTI/URUTAN/PUTUSAN dinilai di seksi terbaik itu
    dengan mesin yang sama seperti mode literal.
    """
    seksi = teks_dari_berkas(path)
    teks_semua = "\n".join(
        (s["judul"] + "\n" + s["teks"]) for s in seksi).lower()
    rincian = []
    bobot_lolos = bobot_total = 0.0
    for entri in daftar:
        bobot = entri["bobot"]
        bobot_total += bobot
        token = entri["token"]
        if not token:
            continue
        hadir = (sum(1 for t in token if t in teks_semua) / len(token)) >= 0.7
        seksi_kena, skor_s = None, 0.0
        for s in seksi:
            if not s["judul"]:
                continue
            penuh = (s["judul"] + "\n" + s["teks"]).lower()
            skor = sum(1 for t in token if t in penuh) / len(token)
            if skor > skor_s:
                seksi_kena, skor_s = s, skor
        cek = {"HADIR": hadir, "SEKSI": skor_s >= 0.5,
               "BUKTI": False, "URUTAN": False, "PUTUSAN": False}
        if seksi_kena is not None and skor_s >= 0.5:
            teks_s = seksi_kena["teks"]
            pos_angka = _posisi_pertama(teks_s, POLA_ANGKA)
            pos_simpul = _posisi_penanda(teks_s)
            putusan_di_judul = bool(POLA_PENANDA.search(seksi_kena["judul"]))
            cek["BUKTI"] = pos_angka >= 0
            cek["PUTUSAN"] = pos_simpul >= 0 or putusan_di_judul
            cek["URUTAN"] = (
                pos_angka >= 0 and cek["PUTUSAN"]
                and (pos_angka < pos_simpul or pos_simpul < 0
                     or putusan_di_judul
                     or bool(POLA_ANGKA.search(
                         _kalimat_mengandung(teks_s, pos_simpul)))))
        lolos = all(cek.values())
        if lolos:
            bobot_lolos += bobot
        rincian.append({"indeks": entri["indeks"], "bobot": bobot,
                        "cek": cek, "lolos": lolos,
                        "seksi": seksi_kena["judul"] if seksi_kena else None,
                        "mode": "otomatis"})
    return {"tugas": tugas_id, "status": "DIPERIKSA-OTOMATIS",
            "persen_bobot_cermin": (100.0 * bobot_lolos / bobot_total
                                    if bobot_total else 0.0),
            "bobot_lolos": bobot_lolos, "bobot_total": bobot_total,
            "rincian": rincian, "padding": []}


def main(argv: list[str]) -> int:
    if len(argv) == 2 and argv[1] == "--cakupan-rubric":
        akar = Path(__file__).resolve().parents[2] / "tasks-dev" / "tasks"
        for d in sorted(akar.iterdir()):
            toml = (d / "task.toml").read_text()
            if 'grading = "rubric"' not in toml and 'grading = "checks-judge"' not in toml:
                continue
            tid = d.name
            if tid in memo_docx.DAFTAR_PERIKSA:
                n = len(memo_docx.DAFTAR_PERIKSA[tid])
                print(f"{tid}: mode literal, {n} kriteria")
            else:
                oto = daftar_dari_criteria(d)
                if oto:
                    print(f"{tid}: mode otomatis, {len(oto)} kriteria, "
                          f"bobot total {sum(e['bobot'] for e in oto):.0f}")
                else:
                    print(f"{tid}: TANPA kriteria terbaca")
        return 0
    if len(argv) == 2 and argv[1] == "--semua-dev":
        import tempfile

        akar = Path(__file__).resolve().parents[2] / "tasks-dev" / "tasks"
        gagal = 0
        with tempfile.TemporaryDirectory(prefix="cermin-") as tmp:
            for tugas_id in memo_docx.PEMBANGUN:
                keluar = Path(tmp) / tugas_id
                keluar.mkdir(parents=True, exist_ok=True)
                path, _ = memo_docx.bangun(
                    tugas_id, akar / tugas_id,
                    keluar / memo_docx.NAMA_MEMO[tugas_id])
                h = periksa(path, tugas_id)
                print(f"{tugas_id}: cermin {h['persen_bobot_cermin']:.1f}% "
                      f"({h['bobot_lolos']:.0f}/{h['bobot_total']:.0f} bobot), "
                      f"padding {len(h['padding'])} seksi")
                for r in h["rincian"]:
                    if not r["lolos"]:
                        kurang = [k for k, v in r["cek"].items() if not v]
                        print(f"  kriteria {r['indeks']}: gagal {kurang} "
                              f"(seksi: {r['seksi']})")
                        gagal += 1
        return 1 if gagal else 0
    if len(argv) == 3:
        h = periksa(Path(argv[1]), argv[2])
        print(h)
        return 0 if h.get("persen_bobot_cermin") == 100.0 else 1
    print(__doc__)
    return 2


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))

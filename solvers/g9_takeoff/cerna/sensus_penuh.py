"""Sensus simbol penuh dari PNG mentah (deterministik, tanpa visi/model).

Metode (di atas `sensus.py` gelombang 4 yang membuktikan template legenda
+ NCC eksak untuk glyph garis-penuh di E-211):

- NCC layar-penuh per mark, tetapi dipercepat: gambar diturunkan 2x
  (blok rata-rata), FFT gambar dihitung SEKALI dan dipakai ulang untuk
  semua template (korelasi = irfft2(F_img * conj(F_tpl))); jumlah lokal
  dari citra integral seperti sensus.ncc.  NCC FFT naif terukur 65 dtk
  per mark per lembar; jalur ini menargetkan seluruh folder dalam
  hitungan menit.
- Penugasan global: puncak semua mark digabung, diurutkan menurun, dan
  diterima serakah dengan supresi lintas-mark radius 11 px (setengah
  skala) — satu glyph tidak dihitung dua mark (anti lookalike).
- Pasangan lookalike F4/F5 (solid vs dashed): kandidat dari gabungan
  puncak F4/F5 pada ambang longgar 0,55 dipisah oleh CAKUPAN TINTA
  CINCIN pada krop glyph — glyph dashed mempunyai tinta cincin jauh
  lebih sedikit daripada solid; fase dash tidak relevan bagi ukuran ini.

Kondisi per pasangan:
- Preseden E-002 (deterministik dari tabel jadwal): branch EMERGENCY ->
  EMERGENCY; deskripsi ISOLATED GROUND -> IG; mounting CEILING ->
  CEILING; mounting IN ACCESS FLOOR -> ACCESS-FLOOR; D1 (duct) ->
  CEILING per konvensi tugas.
- Mark dinding lain (R1,R2,R3,R5,J1,P1,F1,F2,F3): kondisi dindingnya
  ditentukan A-102 (konstruksi dinding terdekat / arsir DAMP / rating
  2HR).  Denah A-102 TIDAK sejajar piksel dengan denah E (terukur:
  tumpang-tindih tinta area denah hanya ±11%) dan registrasi grid +
  klasifikasi arsir adalah pekerjaan visi — di luar jalur deterministik
  ini.  Perangkat dinding diberi kondisi CADANGAN 'DRY-STUD' dan
  dicatat sebagai kesenjangan per mark; selisih BOM yang timbul
  dijelaskan per baris oleh tes pembanding.

Kesenjangan lain (jujur, per besaran):
- Perangkat KEYNOTE (C5/E-06): keynote mensyaratkan perangkat yang
  jumlahnya adalah sensus geometri di lembar LAIN; teks keynote ada di
  dalam PNG (perlu OCR) dan sensus geometrinya belum dibangun -> TIDAK
  dihitung di sini.
- Dedupe match-line (C1/E-05): tanpa transformasi lembar->dunia, dedupe
  antar-lembar tidak dilakukan (risiko hitung ganda di pita overlap).
- Glyph tak terdaftar di legenda (C3): tidak dideteksi jalur ini
  (kandidat tak dikenal dari NCC tidak dipisah dari derau garis denah).
- grid_bay locations.csv kosong — registrasi grid struktural belum ada.

HASIL TERUKUR folder ini (lari penuh 3 Des 2026, 562,7 dtk):
- E-211 EKSAK 7/7 mark (F1 0, F2 1, F3 2, F4 6, F5 25, F6 0, D1 25) —
  pasangan lookalike F4/F5 yang GAGAL di gelombang 4 kini tertutup oleh
  klasifikasi cakupan tinta cincin.
- E-201..E-204 dekat (selisih per mark -2..+3; termasuk perangkat yang
  dihapus ADD-02 tetapi masih tergambar, dan pita overlap match-line).
- Set enlarged E-231+E-232+E-233 adalah SATU kesatuan hitungan
  (agregat per mark cocok; mis. F5 5/5, R2 6/6, J1 5/5, D1 2/2), tetapi
  R1 kurang ±2 dan rendering glyph E-231 sebagian tidak tertangkap
  template skala baku (ambang diturunkan tidak menolong; skala 2x juga
  tidak) — sisa miss enlarged dicatat apa adanya.
- Total: 191 perangkat tersensus dari 242 acuan; total BOM $9.469,56
  vs acuan $17.827,22.  Penggerak selisih terbesar, terukur per item:
  keynote belum tersensus (R5 x28 -> DEV-GFCI-20; F1 x12 ->
  APP-STROBE-120) dan split kondisi dinding belum ada (BOX-MAS-4KO 39
  acuan vs 0; ACC-FIRESTOP-PAD 30 vs 0; konversi DAMP -> GFCI).
"""
from __future__ import annotations

import re
from pathlib import Path

import numpy as np

from .. import sensus as sensus_lama

LEMBAR_DENAH = ["E-101", "E-201", "E-202", "E-203", "E-204",
                "E-211", "E-231", "E-232", "E-233"]
AMBANG = 0.75
AMBANG_LONGAR = 0.55  # kandidat gabungan F4/F5
JARAK = 11            # radius supresi pada skala 1/2

KESENJANGAN = [
    "kondisi dinding (DRY-STUD/DRY-MASONRY/RATED-2HR/DAMP) per perangkat "
    "dinding belum dipisah dari A-102 — cadangan DRY-STUD dipakai",
    "perangkat keynote (C5/E-06) tidak tersensus — teks keynote di PNG "
    "butuh OCR dan jumlahnya sensus geometri lembar lain",
    "dedupe match-line antar lembar (C1/E-05) tidak dilakukan — tidak ada "
    "transformasi lembar->dunia",
    "grid_bay locations.csv kosong — registrasi grid struktural belum ada",
    "glyph tak terdaftar di legenda (C3) tidak dideteksi jalur NCC ini",
]


def _turun2(a: np.ndarray) -> np.ndarray:
    h, w = a.shape[0] // 2 * 2, a.shape[1] // 2 * 2
    return a[:h, :w].reshape(h // 2, 2, w // 2, 2).mean(axis=(1, 3)).astype(np.float32)


def _korelasi(f_img, img_shape, tpl: np.ndarray) -> np.ndarray:
    """Korelasi silang mentah tpl di atas img (mode valid) via FFT bersama."""
    th, tw = tpl.shape
    g = np.fft.rfft2(tpl[::-1, ::-1], s=img_shape)
    conv = np.fft.irfft2(f_img * g, s=img_shape)
    h = img_shape[0] - th + 1
    w = img_shape[1] - tw + 1
    return conv[th - 1:th - 1 + h, tw - 1:tw - 1 + w]


def _ncc_dari_korelasi(img: np.ndarray, tpl: np.ndarray, korr: np.ndarray) -> np.ndarray:
    th, tw = tpl.shape
    t = tpl - tpl.mean()
    tn = float(np.sqrt((t * t).sum()))
    cs = np.pad(np.cumsum(np.cumsum(img, 0), 1), ((1, 0), (1, 0)))
    cs2 = np.pad(np.cumsum(np.cumsum(img * img, 0), 1), ((1, 0), (1, 0)))

    def box(a):
        return a[th:, tw:] - a[:-th, tw:] - a[th:, :-tw] + a[:-th, :-tw]

    s, s2 = box(cs), box(cs2)
    num = korr - tpl.mean() * s
    var = np.maximum(s2 - s * s / (th * tw), 0)
    den = np.sqrt(var) * tn
    return np.where(den > 1e-9, num / np.maximum(den, 1e-9), 0)


def sensus_lembar(img2: np.ndarray, templates2: dict) -> dict[str, int]:
    """Sensus satu lembar (citra skala 1/2): {mark: n} penugasan global."""
    f_img = np.fft.rfft2(img2)
    puncak_semua: list[tuple[float, str, int, int]] = []
    peta_ncc: dict[str, np.ndarray] = {}
    for mark, tpl in templates2.items():
        ncc = _ncc_dari_korelasi(img2, tpl, _korelasi(f_img, img2.shape, tpl))
        peta_ncc[mark] = ncc
        amb = AMBANG_LONGAR if mark in ("F4", "F5") else AMBANG
        for v, y, x in sensus_lama.puncak(ncc, amb, JARAK):
            puncak_semua.append((v, mark, y, x))
    puncak_semua.sort(reverse=True)
    diterima: list[tuple[float, str, int, int]] = []
    for v, mark, y, x in puncak_semua:
        if all(abs(y - ky) > JARAK or abs(x - kx) > JARAK
               for _v, _m, ky, kx in diterima):
            diterima.append((v, mark, y, x))
    # klasifikasi ulang F4/F5 dari cakupan tinta cincin pada krop
    th, tw = templates2["F4"].shape
    cincin = templates2["F4"] > 0.5
    hitung: dict[str, int] = {}
    for _v, mark, y, x in diterima:
        if mark in ("F4", "F5"):
            krop = img2[y:y + th, x:x + tw]
            cakupan = float((krop[cincin] > 0.5).mean()) if krop.shape == (th, tw) else 0.0
            mark = "F4" if cakupan >= 0.72 else "F5"
        hitung[mark] = hitung.get(mark, 0) + 1
    return hitung


def kondisi_preseden_e002(path_e002: Path) -> dict[str, str]:
    """Mark -> kondisi preseden dari tabel E-002 (selainnya dinding)."""
    out: dict[str, str] = {}
    for line in Path(path_e002).read_text().splitlines():
        sel = [c.strip() for c in line.strip().strip("|").split("|")]
        if len(sel) >= 7 and re.fullmatch(r"[A-Z]\d", sel[0]):
            mark, desc, mounting, branch = sel[0], sel[1], sel[3], sel[6]
            if branch == "EMERGENCY":
                out[mark] = "EMERGENCY"
            elif "ISOLATED GROUND" in desc:
                out[mark] = "IG"
            elif mounting == "CEILING":
                out[mark] = "CEILING"
            elif mounting == "IN ACCESS FLOOR":
                out[mark] = "ACCESS-FLOOR"
    out["D1"] = "CEILING"  # konvensi tugas: duct detector selalu CEILING
    return out


def sensus_folder(folder_seed) -> dict:
    """Sensus penuh folder seed takeoff.

    Kembalikan {pasangan, lokasi, per_lembar, kesenjangan, mark_dinding}:
    pasangan {(mark, kondisi): n} siap untuk bom.hitung_bom; lokasi
    {(sheet, mark, kondisi): n} (grid bay kosong, lihat kesenjangan).
    """
    seed = Path(folder_seed)
    drawings = seed / "drawings" if (seed / "drawings").is_dir() else seed
    legenda = sensus_lama.muat_biner(next(drawings.glob("E-001*.png")))
    templates = {m: _turun2(t[:, :84]) for m, t in
                 sensus_lama.ekstrak_template(legenda).items()}
    preseden = kondisi_preseden_e002(next(drawings.glob("E-002*.md")))

    pasangan: dict[tuple[str, str], int] = {}
    lokasi: dict[tuple[str, str, str], int] = {}
    per_lembar: dict[str, dict[str, int]] = {}
    mark_dinding: set[str] = set()
    for kode in LEMBAR_DENAH:
        hits = sorted(drawings.glob(f"{kode}*.png"))
        if not hits:
            continue
        img2 = _turun2(sensus_lama.muat_biner(hits[0]))
        hasil = sensus_lembar(img2, templates)
        if not hasil:
            continue
        per_lembar[kode] = hasil
        for mark, n in hasil.items():
            kondisi = preseden.get(mark)
            if kondisi is None:
                kondisi = "DRY-STUD"  # cadangan terdokumentasi (A-102)
                mark_dinding.add(mark)
            pasangan[(mark, kondisi)] = pasangan.get((mark, kondisi), 0) + n
            lokasi[(kode, mark, kondisi)] = n
    return {"pasangan": pasangan, "lokasi": lokasi, "per_lembar": per_lembar,
            "kesenjangan": list(KESENJANGAN),
            "mark_dinding": sorted(mark_dinding)}

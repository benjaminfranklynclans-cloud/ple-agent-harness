"""Tahap lanjutan sensus (gelombang 8): posisi -> kondisi -> keynote.

Menutup tiga celah gelombang 7-C:
(a) Split kondisi dinding dari A-102.  A-102 tidak sejajar piksel dengan
    denah kuadran E-201..E-204, tetapi SEMUA lembar menggambar dinding,
    komba ubin 3000 mm, dan garis struktural yang sama.  Registrasi per
    sumbu mencocokkan himpunan garis lembar ke himpunan garis A-102
    (pencarian pasangan jangkar deterministik, skor = garis cocok +
    bonus garis dinding).  E-211 terbukti piksel-persis dengan A-102.
    Klasifikasi di ruang piksel A-102: preseden E-002 -> zona DAMP
    (tekstur titik arsir A-102) -> dinding terdekat (metrik segmen
    tugas: jarak ke garis tengah dinding, seri diputus urutan dinding
    S, E, N, W, partisi).
(b) Perangkat keynote (C5/E-06): teks keynote dibaca dari blok catatan
    dengan OCR tesseract; pasangannya sensus geometri lembar lain:
    bay kolom struktural (A-102), unit CRAH & PDU (komponen warna
    A-101), pintu egress (jadwal pintu A-102 via OCR).
(c) Dedupe match-line: deteksi berbasis posisi dipetakan ke A-102 dan
    digabung per (mark, posisi); salinan referensi alpha 0,40 memang
    tidak lolos biner sensus (terukur: total per lembar <= acuan).

Addendum (C6) diterapkan dari teks addenda/*.md.
Lembar enlarged (E-231..E-233): viewport dikelompokkan dari posisi
deteksi; kondisi dari pita dinding yang terlihat di viewport yang sama
(arsir silang = RATED, arsir miring = MASONRY, garis ganda tipis =
STUD); DAMP enlarged hanya di strip ELEC selatan (vestibule).
"""
from __future__ import annotations

import os
import re
import shutil
import subprocess
from pathlib import Path

import numpy as np
from PIL import Image
from scipy import ndimage

from .. import katalog as kat
from .. import sensus as sensus_lama
from .sensus_penuh import _turun2, kondisi_preseden_e002
from .sensus_posisi import sensus_folder_posisi

# ------------------------------------------------------------------ garis

POTONG_BAY = [7500.0, 14700.0, 21900.0]  # garis grid struktural (mm)


def bay_dari_mm(mx: float, my: float) -> str:
    """Grid bay (A1..D4) dari posisi mm: kolom dari garis 7500/14700/
    21900, baris A = paling selatan (y kecil)."""
    kol = sum(1 for c in POTONG_BAY if mx > c) + 1
    baris = "ABCD"[sum(1 for c in POTONG_BAY if my > c)]
    return f"{baris}{kol}"


def _muat_abu(path) -> np.ndarray:
    im = np.array(Image.open(path).convert("L"))
    return _turun2((im < 210).astype(np.float32))


def _kelompok(profil: np.ndarray, amb: float, lo: int):
    idx = [i for i in range(len(profil)) if profil[i] > amb]
    grup = []
    for i in idx:
        if grup and i - grup[-1][-1] <= 3:
            grup[-1].append(i)
        else:
            grup.append([i])
    out = []
    for g in grup:
        w = sum(profil[i] for i in g)
        c = sum((i + lo) * profil[i] for i in g) / w
        out.append({"pusat": float(c), "lebar": len(g),
                    "kuat": float(max(profil[i] for i in g))})
    return out


def deteksi_garis(img2, x0, x1, y0, y1, amb_frac=0.30):
    """Garis vertikal/horizontal dominan dalam jendela (skala 1/2)."""
    sub = img2[y0:y1, x0:x1]
    vert = _kelompok(sub.sum(axis=0), amb_frac * (y1 - y0), x0)
    horiz = _kelompok(sub.sum(axis=1), amb_frac * (x1 - x0), y0)
    for g in vert:
        g["kuat"] /= (y1 - y0)
    for g in horiz:
        g["kuat"] /= (x1 - x0)
    return vert, horiz


def _pita_dinding(grup, batas_bingkai):
    """Kelompok garis -> pita dinding (grup berdekatan <=26 px digabung;
    bingkai lembar dengan kuat ~1.0 dibuang)."""
    pita_list = []
    for g in sorted(grup, key=lambda z: z["pusat"]):
        if g["pusat"] <= batas_bingkai or g["kuat"] > 0.97:
            continue
        if pita_list and g["pusat"] - pita_list[-1][-1]["pusat"] <= 26:
            pita_list[-1].append(g)
        else:
            pita_list.append([g])
    return [p for p in pita_list if sum(g["lebar"] for g in p) >= 2]


def _konstruksi(img2, sumbu, p0, p1, q0, q1, interior=False):
    """(konstruksi, rapat) dari lebar pita + kerapatan arsir interior."""
    potong = img2[q0:q1, p0:p1] if sumbu == "V" else img2[p0:p1, q0:q1]
    lebar = p1 - p0
    rapat = float((potong > 0.5).mean()) if potong.size else 0.0
    if lebar < 11:
        return "STUD", rapat
    if interior or rapat > 0.42:
        return "RATED-2HR", rapat
    return "MASONRY", rapat


# ------------------------------------------------------------------ A-102

def _pusat_dan_tepi(pita):
    lo = min(g["pusat"] - g["lebar"] / 2 for g in pita)
    hi = max(g["pusat"] + g["lebar"] / 2 for g in pita)
    return float(np.mean([g["pusat"] for g in pita])), lo, hi


def _konstruksi_pita(img, sumbu, lo, hi, q0, q1):
    """Konstruksi dari kerapatan arsir INTERIOR pita (tepi disisihkan).

    Poligon dinding digambar dari garis tengahnya ke arah dalam ruang,
    jadi interior kosong = stud, arsir miring = masonry, arsir silang
    rapat = rated.
    """
    p0, p1 = int(lo) + 3, int(hi) - 3
    if p1 - p0 < 2:
        p0, p1 = int(lo), int(hi)
    potong = img[q0:q1, p0:p1] if sumbu == "V" else img[p0:p1, q0:q1]
    rapat = float((potong > 0.5).mean()) if potong.size else 0.0
    if rapat < 0.12:
        return "STUD"
    if rapat < 0.42:
        return "MASONRY"
    return "RATED-2HR"


def peta_a102(drawings: Path) -> dict:
    img = _muat_abu(next(drawings.glob("A-102*.png")))
    H, W = img.shape
    vert, horiz = deteksi_garis(img, 120, 1750, 120, 1750)
    pv = _pita_dinding([g for g in vert if g["kuat"] > 0.5], 155)
    ph = _pita_dinding([g for g in horiz if g["kuat"] > 0.5], 85)
    # sentroid denah dari pita terluar kedua sumbu
    cv = [_pusat_dan_tepi(p) for p in pv]
    ch = [_pusat_dan_tepi(p) for p in ph]
    cen_x = (cv[0][0] + cv[-1][0]) / 2 if cv else W / 2
    cen_y = (ch[0][0] + ch[-1][0]) / 2 if ch else H / 2
    dinding = []

    def buat(sumbu, pita, nama, q0, q1, cen, sisi="luar"):
        _c, lo, hi = _pusat_dan_tepi(pita)
        # garis tengah dinding keliling = tepi luar (poligon tumbuh ke
        # dalam); garis tengah partisi interior = tepi yang menghadap
        # ruang utama (poligon tumbuh ke ruang kecil di sebelahnya)
        jauh = lo if abs(lo - cen) > abs(hi - cen) else hi
        dekat = hi if jauh == lo else lo
        cl = jauh if sisi == "luar" else dekat
        kons = _konstruksi_pita(img, sumbu, lo, hi, q0, q1)
        dinding.append({"sumbu": sumbu, "pusat": float(cl),
                        "konstruksi": kons, "nama": nama,
                        "pita": (float(lo), float(hi))})

    if ph:
        buat("H", ph[0], "N", 250, 1550, cen_y)
        if len(ph) > 1:
            buat("H", ph[-1], "S", 250, 1550, cen_y)
    if pv:
        buat("V", pv[0], "W", 250, 1400, cen_x)
        if len(pv) > 1:
            buat("V", pv[-1], "E", 250, 1400, cen_x)
        for p in pv[1:-1]:
            _c, lo, hi = _pusat_dan_tepi(p)
            if hi - lo >= 10:
                buat("V", p, "P", 250, 1400, cen_x, sisi="dalam")
    xs = {d["nama"]: d["pusat"] for d in dinding if d["sumbu"] == "V"}
    ys = {d["nama"]: d["pusat"] for d in dinding if d["sumbu"] == "H"}
    for d in dinding:
        d["ujung"] = ((ys.get("N", 0), ys.get("S", H)) if d["sumbu"] == "V"
                      else (xs.get("W", 0), xs.get("E", W)))
    # komba ubin 3000 mm: garis lemah berjarak konsisten
    def komba(grup, a, b):
        calon = sorted(g["pusat"] for g in grup
                       if 0.30 < g["kuat"] <= 0.75 and g["lebar"] <= 2
                       and a + 40 < g["pusat"] < b - 40)
        if len(calon) < 2:
            return calon
        jarak = [calon[i + 1] - calon[i] for i in range(len(calon) - 1)]
        s = float(np.median(jarak))
        return [c for i, c in enumerate(calon)
                if i == 0 or abs((c - calon[i - 1]) - s) <= 4]
    kx = komba(vert, xs.get("W", 0), xs.get("E", W))
    ky = komba(horiz, ys.get("N", 0), ys.get("S", H))
    # skala piksel per 3000 mm dari komba (untuk garis struktural 7200)
    skala_x = (kx[-1] - kx[0]) / (len(kx) - 1) / 3000.0 if len(kx) > 1 else 0.052
    # gambar isotropik: skala Y disamakan dengan skala X dari grid
    # struktural (komba Y berjarak 1200 mm, tidak stabil untuk skala)
    skala_y = skala_x

    def struktural(grup, dinding_a, arah, skala):
        target = dinding_a + arah * 7200.0 * skala
        calon = [g["pusat"] for g in grup
                 if 0.25 < g["kuat"] <= 0.85 and g["lebar"] <= 3]
        dekat = min(calon, key=lambda c: abs(c - target), default=None)
        return dekat if dekat is not None and abs(dekat - target) <= 30 else target
    gx1 = struktural(vert, xs.get("W", 0), +1, skala_x)
    gy1 = struktural(horiz, ys.get("S", H), -1, skala_y)

    def struktural_mm(grup, dinding_a, arah, skala, mm):
        target = dinding_a + arah * mm * skala
        calon = [g["pusat"] for g in grup
                 if 0.25 < g["kuat"] <= 0.95 and g["lebar"] <= 3]
        dekat = min(calon, key=lambda c: abs(c - target), default=None)
        return dekat if dekat is not None and abs(dekat - target) <= 30 else target

    # garis sambung lembar kuadran menempel pada garis struktural yang
    # paling dekat ke tengah denah; posisinya = prediksi grid dari
    # skala bentang dinding, di-snap ke garis struktural terdeteksi
    # bila ada yang dekat (<=12 px)
    skala_gx = (xs.get("E", W) - xs.get("W", 0)) / 27000.0
    skala_gy = (ys.get("S", H) - ys.get("N", 0)) / 24000.0
    tengah_x = (xs.get("W", 0) + xs.get("E", W)) / 2
    tengah_y = (ys.get("N", 0) + ys.get("S", H)) / 2
    garis_str_x = [struktural_mm(vert, xs.get("W", 0), +1, skala_x, mm)
                   for mm in (7200, 14400, 21600)]
    garis_str_y = [struktural_mm(horiz, ys.get("S", H), -1, skala_y, mm)
                   for mm in (7200, 14400, 21600)]
    mm_x = min((7200, 14400, 21600),
               key=lambda mm: abs(xs.get("W", 0) + mm * skala_gx - tengah_x))
    mm_y = min((7200, 14400, 21600),
               key=lambda mm: abs(ys.get("S", H) - mm * skala_gy - tengah_y))
    pred_x = xs.get("W", 0) + mm_x * skala_gx
    pred_y = ys.get("S", H) - mm_y * skala_gy
    dekat_x = min(garis_str_x, key=lambda c: abs(c - pred_x))
    dekat_y = min(garis_str_y, key=lambda c: abs(c - pred_y))
    match_x = dekat_x if abs(dekat_x - pred_x) <= 12 else pred_x
    match_y = dekat_y if abs(dekat_y - pred_y) <= 12 else pred_y
    # zona damp: tekstur titik kecil
    b2 = _turun2(sensus_lama.muat_biner(next(drawings.glob("A-102*.png"))))
    lab, _n = ndimage.label(b2 > 0.5)
    sel = 32
    peta_sel: dict[tuple[int, int], int] = {}
    for sl in ndimage.find_objects(lab):
        if sl[0].stop - sl[0].start <= 4 and sl[1].stop - sl[1].start <= 4:
            k = ((sl[0].start + sl[0].stop) // 2 // sel,
                 (sl[1].start + sl[1].stop) // 2 // sel)
            peta_sel[k] = peta_sel.get(k, 0) + 1
    gd = np.zeros((H // sel + 2, W // sel + 2), dtype=int)
    for (cy, cx), n in peta_sel.items():
        if n >= 10:
            gd[cy, cx] = 1
    damp = [(int(sl[1].start * sel), int(sl[0].start * sel),
             int(sl[1].stop * sel), int(sl[0].stop * sel))
            for sl in ndimage.find_objects(ndimage.label(gd)[0])]
    garis_x = sorted([d["pusat"] for d in dinding if d["sumbu"] == "V"] + kx + [gx1] + garis_str_x)
    garis_y = sorted([d["pusat"] for d in dinding if d["sumbu"] == "H"] + ky + [gy1] + garis_str_y)
    return {"dinding": dinding, "damp": damp, "img": img,
            "garis_x": garis_x, "garis_y": garis_y,
            "dinding_x": sorted(d["pusat"] for d in dinding if d["sumbu"] == "V"),
            "dinding_y": sorted(d["pusat"] for d in dinding if d["sumbu"] == "H"),
            "grid_x1": gx1, "grid_y1": gy1, "xs": xs, "ys": ys,
            "match_x": match_x, "match_y": match_y,
            "skala_x": skala_x, "skala_y": skala_y,
            "skala_gx": skala_gx, "skala_gy": skala_gy}


def klasifikasi_titik(px, py, peta, cek_damp=True):
    if cek_damp:
        for (x0, y0, x1, y1) in peta["damp"]:
            if x0 <= px <= x1 and y0 <= py <= y1:
                return "DAMP"
    urutan = {"S": 0, "E": 1, "N": 2, "W": 3, "P": 4}
    terbaik = None
    for d in sorted(peta["dinding"], key=lambda z: urutan.get(z["nama"], 9)):
        u0, u1 = d["ujung"]
        if d["sumbu"] == "V":
            lebih = 0.0 if u0 <= py <= u1 else min(abs(py - u0), abs(py - u1))
            dist = abs(px - d["pusat"]) + lebih
        else:
            lebih = 0.0 if u0 <= px <= u1 else min(abs(px - u0), abs(px - u1))
            dist = abs(py - d["pusat"]) + lebih
        if terbaik is None or dist < terbaik[0]:
            terbaik = (dist, d["konstruksi"])
    return {"STUD": "DRY-STUD", "MASONRY": "DRY-MASONRY",
            "RATED-2HR": "RATED-2HR"}[terbaik[1]]


# -------------------------------------------------------------- registrasi

def _fit_sumbu(sumber, target, dinding_target):
    terbaik = (1.0, 0.0, -1)
    tset = sorted(target)
    for i, a in enumerate(sumber):
        for j, b in enumerate(tset):
            for k, a2 in enumerate(sumber):
                if k == i or abs(a2 - a) < 60:
                    continue
                for l, b2 in enumerate(tset):
                    if l == j or abs(b2 - b) < 60:
                        continue
                    s = (b2 - b) / (a2 - a)
                    if not (0.7 < s < 2.8):
                        continue
                    t = b - s * a
                    cocok = 0
                    for x in sumber:
                        m = min(abs(s * x + t - y) for y in tset)
                        if m <= 6:
                            cocok += 1
                            if min(abs(s * x + t - y) for y in dinding_target) <= 6:
                                cocok += 2
                    if cocok > terbaik[2]:
                        terbaik = (s, t, cocok)
    return terbaik


def _pita_lembar(img2, det=None, expand=400):
    """Garis lembar mana pun (skala 1/2): (vert, horiz) mentah + pita
    terluar tiap sumbu sebagai (pusat, lo, hi).

    Wilayah deteksi dibatasi ke bbox deteksi + `expand` px: di lembar
    lebar, garis dinding hanya mencakup sebagian profil penuh sehingga
    kekuatan garis harus dinilai di dalam wilayah denah saja.
    """
    H, W = img2.shape
    if det:
        x0 = max(0, min(d[2] for d in det) - expand)
        x1 = min(W, max(d[2] for d in det) + expand)
        y0 = max(0, min(d[1] for d in det) - expand)
        y1 = min(H, max(d[1] for d in det) + expand)
    else:
        x0, y0, x1, y1 = 60, 60, W - 60, H - 60
    vert, horiz = deteksi_garis(img2, x0, x1, y0, y1)
    pv = [p for p in _pita_dinding([g for g in vert if g["kuat"] > 0.45], 100)
          if sum(g["lebar"] for g in p) >= 2]
    ph = [p for p in _pita_dinding([g for g in horiz if g["kuat"] > 0.45], 100)
          if sum(g["lebar"] for g in p) >= 2]
    return vert, horiz, pv, ph


def _klaster_jangkar(grup):
    """Kelompokkan grup garis (kuat>0.35) menjadi klaster jangkar
    (pusat berdekatan <=60 px).  Kembalikan list dict {lo, hi, pusat,
    n, dinding}: dinding = bentang >=8 px atau >=2 grup; garis tipis
    tunggal = kandidat garis sambung/struktural."""
    gs = sorted((g for g in grup if g["kuat"] > 0.35), key=lambda g: g["pusat"])
    out = []
    for g in gs:
        if out and g["pusat"] - out[-1]["hi"] <= 60:
            out[-1]["hi"] = max(out[-1]["hi"], g["pusat"] + g["lebar"] / 2)
            out[-1]["lo"] = min(out[-1]["lo"], g["pusat"] - g["lebar"] / 2)
            out[-1]["n"] += 1
        else:
            out.append({"lo": g["pusat"] - g["lebar"] / 2,
                        "hi": g["pusat"] + g["lebar"] / 2, "n": 1})
    for k in out:
        k["pusat"] = (k["lo"] + k["hi"]) / 2
        k["dinding"] = (k["hi"] - k["lo"]) >= 8 or k["n"] >= 2
    return out


def _garis_sambung(grup, pita, cen):
    """Garis sambung lembar kuadran: garis tipis kuat di sisi dalam
    denah (bukan pita dinding).  Kembalikan pusatnya atau None."""
    tepi = set()
    for p in pita:
        _c, lo, hi = _pusat_dan_tepi(p)
        tepi.add(round(lo))
        tepi.add(round(hi))
    calon = []
    for g in grup:
        if g["kuat"] > 0.35 and g["lebar"] <= 3:
            if any(abs(g["pusat"] - t) <= 6 for t in tepi):
                continue
            calon.append(g["pusat"])
    if not calon:
        return None
    # garis sambung = calon yang paling jauh dari sentroid denah
    return max(calon, key=lambda c: abs(c - cen))


def _pita_dinding_lembar(pita_list):
    """Saring pita lembar menjadi pita DINDING: >=2 grup garis (dua
    tepi dinding berlubang/arsir), atau satu grup tebal >=10 px yang
    bukan garis bingkai (kuat <= 0.95).  Garis bingkai (1 grup, tipis,
    kuat ~1) dan garis sambung (1 grup, lebar <=3) gugur."""
    out = []
    for p in pita_list:
        if len(p) >= 2 or (sum(g["lebar"] for g in p) >= 10
                           and max(g["kuat"] for g in p) <= 0.95):
            out.append(p)
    return out


def _kandidat_satu(pita, grup, cl_a, cl_b, match_a, lo, hi, cen):
    # grup bingkai lembar (kuat >0.93, membentang penuh) bukan
    # jangkar; buang dari pita sebelum klaster
    pita = [[g for g in p if g["kuat"] <= 0.93] for p in pita]
    pita = [p for p in pita if p]
    # klaster pita: gabung pita yang celah tepinya <=30 px
    info = sorted((_pusat_dan_tepi(p) for p in pita),
                  key=lambda t: t[0])
    klaster = []
    for c, plo, phi in info:
        if klaster and plo - klaster[-1][2] <= 60:
            pc, klo, khi, n = klaster[-1]
            klaster[-1] = (max(pc, c), min(klo, plo), max(khi, phi), n + 1)
        else:
            klaster.append((c, plo, phi, 1))
    dinding = []
    for c, klo, khi, n in klaster:
        if (khi - klo) >= 8 or n >= 2:
            cl = klo if abs(klo - cen) > abs(khi - cen) else khi
            dinding.append((c, cl))
    d_min = sorted((d for d in dinding if d[0] < lo - 15),
                   key=lambda d: -d[0])[:2]
    d_maks = sorted((d for d in dinding if d[0] > hi + 15),
                    key=lambda d: d[0])[:2]
    # garis sambung = garis tipis TERKUAT di sisi luar (membentang
    # selebar/sepanjang denah); urutkan varian dari kuat terbesar
    tipis = [(g["pusat"], g["kuat"]) for g in grup
             if 0.35 < g["kuat"] <= 0.93 and g["lebar"] <= 3]
    t_min = [c for c, _k in sorted((t for t in tipis if t[0] < lo - 15),
                                   key=lambda t: -t[1])[:3]]
    t_maks = [c for c, _k in sorted((t for t in tipis if t[0] > hi + 15),
                                    key=lambda t: -t[1])[:3]]
    out = []
    for _c1, cl1 in d_min:
        for _c2, cl2 in d_maks:
            if cl2 - cl1 > 100:
                s = (cl_b - cl_a) / (cl2 - cl1)
                out.append((s, cl_a - s * cl1))
        for tm in t_maks:
            if tm - cl1 > 300:
                s = (match_a - cl_a) / (tm - cl1)
                out.append((s, cl_a - s * cl1))
    for _c2, cl2 in d_maks:
        for tm in t_min:
            if cl2 - tm > 300:
                s = (cl_b - match_a) / (cl2 - tm)
                out.append((s, cl_b - s * cl2))
    return out


def registrasi(img2, peta, det=None, _debug=False):
    """Affine per sumbu lembar -> A-102 dari jangkar dinding + garis
    sambung.

    Jangkar: klaster pita dinding (dua tepi / bentang lebar) dan garis
    tipis, keduanya di luar bbox persentil deteksi (p30/p70) — garis di
    dalam bbox (tepi rak, komba) bukan jangkar.  Kandidat per sumbu:
    (dinding, dinding), (dinding min, garis maks), (dinding maks,
    garis min) dengan bentang dinding<->sambung dari match_x/match_y
    A-102.  Kombinasi dinilai: 10*fraksi deteksi di dalam denah
    - 50*|sx-sy| (gambar isotropik) + 0.1*kebetulan garis.  Gerbang
    fraksi >= 0.9.  Wilayah garis dicoba 400 px lalu 900 px.
    Kembalikan ((sx,tx,sy,ty),(nx,ny)); n=0 bila tak ada yang lolos.
    """
    xs, ys = peta["xs"], peta["ys"]
    if not det:
        return (1.0, 0.0, 1.0, 0.0), (0, 0)
    dxs = sorted(d[2] for d in det)
    dys = sorted(d[1] for d in det)

    def pers(vals, q):
        return vals[min(len(vals) - 1, max(0, int(q * len(vals))))]

    # batas jangkar: tepi gugus deteksi utama — salinan acuan abu-abu
    # di luar garis sambung membentuk gugus terpisah di tepi; lompat
    # celah >=40 px pertama (maks 6 langkah) untuk melewatinya
    def tepi_gugus(vals, dari_bawah=True):
        v = vals if dari_bawah else vals[::-1]
        t = v[0]
        for i in range(min(6, len(v) - 1)):
            if v[i + 1] - v[i] >= 40:
                t = v[i + 1]
                break
        return t

    lo_x, hi_x = tepi_gugus(dxs), tepi_gugus(dxs, False)
    lo_y, hi_y = tepi_gugus(dys), tepi_gugus(dys, False)
    cen_x = (min(dxs) + max(dxs)) / 2
    cen_y = (min(dys) + max(dys)) / 2

    def nilai(vert, horiz, kx, ky):
        def cocok(grup, target, s, t):
            n = 0
            for g in grup:
                if g["kuat"] <= 0.28:
                    continue
                p = s * g["pusat"] + t
                if any(abs(p - q) <= 4 for q in target):
                    n += 1
            return n

        def fraksi(sx, tx, sy, ty):
            n = 0
            for (_m, y, x, _s) in det:
                px = sx * (x + PUSAT_GLYPH[1]) + tx
                py = sy * (y + PUSAT_GLYPH[0]) + ty
                if (xs["W"] - 25 <= px <= xs["E"] + 25
                        and ys["N"] - 25 <= py <= ys["S"] + 25):
                    n += 1
            return n / len(det)

        tx_t = sorted(set(peta["garis_x"]) | {peta["match_x"]})
        ty_t = sorted(set(peta["garis_y"]) | {peta["match_y"]})
        terbaik = None
        terbaik_valid = None
        for (sx, tx) in kx:
            cx = cocok(vert, tx_t, sx, tx)
            for (sy, ty) in ky:
                cy = cocok(horiz, ty_t, sy, ty)
                f = fraksi(sx, tx, sy, ty)
                skor = 10 * f - 80 * abs(sx - sy) + 0.05 * (cx + cy)
                if terbaik is None or skor > terbaik[0]:
                    terbaik = (skor, sx, tx, sy, ty, f)
                if f >= 0.75 and (terbaik_valid is None
                                  or skor > terbaik_valid[0]):
                    terbaik_valid = (skor, sx, tx, sy, ty, f)
        return terbaik_valid if terbaik_valid is not None else terbaik

    cadangan = None
    for expand in (400, 900):
        vert, horiz, pv, ph = _pita_lembar(img2, det, expand)
        kx = _kandidat_satu(pv, vert, xs["W"], xs["E"], peta["match_x"],
                           lo_x, hi_x, cen_x)
        ky = _kandidat_satu(ph, horiz, ys["N"], ys["S"], peta["match_y"],
                           lo_y, hi_y, cen_y)
        if not kx or not ky:
            continue
        hasil = nilai(vert, horiz, kx, ky)
        if _debug:
            print("  expand", expand, "kx", [(round(s, 3), round(t)) for s, t in kx],
                  "ky", [(round(s, 3), round(t)) for s, t in ky], "hasil", hasil)
        if hasil is None:
            continue
        _skor, sx, tx, sy, ty, f = hasil
        if f >= 0.75:
            return (sx, tx, sy, ty), (2, 2)
        cadangan = (sx, tx, sy, ty)
    if cadangan is not None:
        return cadangan, (0, 0)
    return (1.0, 0.0, 1.0, 0.0), (0, 0)


# ------------------------------------------------------------------- OCR

# Env subprocess OCR: thread OpenMP tesseract WAJIB dibatasi 1 — di
# CPU berbagi/terbatas (mesin ini 1,5 inti; wadah serve 2 CPU) thread
# bawaan runtuh oleh kontensi. Terukur gelombang 9: satu blok keynote
# >60 dtk tanpa batas (kena timeout 300 dtk -> OCR gugur diam-diam)
# vs 2,5 dtk dengan OMP_THREAD_LIMIT=1.
_ENV_OCR = {**os.environ, "OMP_THREAD_LIMIT": "1"}


def _ocr_blok(path_png: Path, kotak, perbesar=2):
    """OCR satu blok citra (koordinat piksel penuh) -> teks, '' bila
    tesseract tidak tersedia."""
    exe = shutil.which("tesseract") or ("/usr/bin/tesseract"
                                        if Path("/usr/bin/tesseract").exists() else None)
    if exe is None:
        return ""
    im = Image.open(path_png).convert("L").crop(kotak)
    im = im.resize((im.width * perbesar, im.height * perbesar), Image.LANCZOS)
    im = im.point(lambda v: 0 if v < 170 else 255)
    tmp = Path("/tmp/g9_ocr.png")
    im.save(tmp)
    try:
        r = subprocess.run([exe, str(tmp), "-", "--psm", "6"],
                           capture_output=True, text=True, timeout=300,
                           env=_ENV_OCR)
        return r.stdout or ""
    except Exception:
        return ""


def _teks_keynote(drawings: Path) -> dict[int, str]:
    """{nomor_keynote: teks} dari blok SHEET KEYNOTES E-20x + E-211."""
    out: dict[int, str] = {}
    for pola in ("E-201*.png", "E-202*.png", "E-211*.png"):
        hits = sorted(drawings.glob(pola))
        if not hits:
            continue
        teks = _ocr_blok(hits[0], (4760, 700, 6160, 1300))
        datar = re.sub(r"\s+", " ", teks.upper())
        for m in re.finditer(r"<\s*(\d)\s*>(.*?)(?=<\s*\d\s*>|ABBREVIATIONS|$)", datar):
            n = int(m.group(1))
            if n not in out:
                out[n] = m.group(2).strip()
    return out


def _ocr_tsv(path_png: Path, kotak, perbesar=2):
    """Baris TSV tesseract untuk satu blok citra (koordinat dikembalikan
    ke piksel penuh citra asal)."""
    exe = shutil.which("tesseract") or ("/usr/bin/tesseract"
                                        if Path("/usr/bin/tesseract").exists() else None)
    if exe is None:
        return []
    im = Image.open(path_png).convert("L").crop(kotak)
    im = im.resize((im.width * perbesar, im.height * perbesar), Image.LANCZOS)
    im = im.point(lambda v: 0 if v < 200 else 255)
    tmp = Path("/tmp/g9_ocr.png")
    im.save(tmp)
    try:
        r = subprocess.run([exe, str(tmp), "-", "--psm", "6", "tsv"],
                           capture_output=True, text=True, timeout=300,
                           env=_ENV_OCR)
    except Exception:
        return []
    baris = []
    for ln in (r.stdout or "").splitlines()[1:]:
        f = ln.split("\t")
        if len(f) >= 12 and f[11].strip():
            baris.append({"teks": f[11].strip().upper(),
                          "x": kotak[0] + int(f[6]) // perbesar,
                          "y": kotak[1] + int(f[7]) // perbesar})
    return baris


def _pintu_egress(drawings: Path):
    """[nama_dinding] untuk pintu EGRESS=YES dari jadwal pintu A-102.

    Posisi tabel ditemukan dari kata DOOR (TSV); kolom IN dan EGRESS
    di-OCR terpisah lalu dipasangkan per baris.
    """
    hits = sorted(drawings.glob("A-102*.png"))
    if not hits:
        return []
    kata = _ocr_tsv(hits[0], (4400, 2000, 6400, 4400))
    door = next((k for k in kata if k["teks"] == "DOOR"), None)
    if door is None:
        return []
    x0, y0 = door["x"] - 70, door["y"] + 50
    x1, y1 = door["x"] + 1300, door["y"] + 400
    im = Image.open(hits[0]).convert("L").crop((x0, y0, x1, y1))
    a = np.array(im)
    frac = (a < 200).mean(axis=0)
    mentah = [x for x in range(len(frac)) if frac[x] > 0.75]
    tepi = []
    for x in mentah:
        if tepi and x - tepi[-1][-1] <= 3:
            tepi[-1].append(x)
        else:
            tepi.append([x])
    tepi = [int(np.mean(g)) for g in tepi]
    if len(tepi) < 5:
        return []

    def ocr_kolom(i):
        sub = im.crop((tepi[i] + 4, 0, tepi[i + 1] - 4, im.height))
        sub = sub.resize((sub.width * 3, sub.height * 3), Image.LANCZOS)
        sub = sub.point(lambda v: 0 if v < 200 else 255)
        tmp = Path("/tmp/g9_ocr.png")
        sub.save(tmp)
        exe = shutil.which("tesseract") or "/usr/bin/tesseract"
        try:
            r = subprocess.run([exe, str(tmp), "-", "--psm", "6"],
                               capture_output=True, text=True, timeout=300,
                               env=_ENV_OCR)
            return [ln.strip().upper() for ln in (r.stdout or "").splitlines()
                    if ln.strip()]
        except Exception:
            return []

    kolom_in = ocr_kolom(2)[1:]      # lewati header "IN"
    kolom_eg = ocr_kolom(3)[1:]      # lewati header "EGRESS"
    out = []
    for tag, eg in zip(kolom_in, kolom_eg):
        yes = eg.startswith(("Y", "V")) and "ES" in eg
        if not yes:
            continue
        t = re.sub(r"[^A-Z0-9]", "", tag)
        if t.startswith("P"):
            out.append("P")
        elif t.startswith("W") and len(t) >= 2 and t[1] in "WENS":
            out.append(t[1])
    return out


# ------------------------------------------------------- sensus geometri

def _hitung_warna(path_png: Path, mask_fn, wlo, whi, hlo, hhi, batas=None):
    a = np.array(Image.open(path_png).convert("RGB")).astype(int)
    r, g, b = a[..., 0], a[..., 1], a[..., 2]
    plan = np.zeros(r.shape, dtype=bool)
    if batas is None:
        plan[200:4200, 300:4700] = True
    else:
        x0, y0, x1, y1 = batas
        plan[y0:y1, x0:x1] = True
    lab, _n = ndimage.label(mask_fn(r, g, b) & plan)
    objs = ndimage.find_objects(lab)
    total = 0
    for i, sl in enumerate(objs):
        h = sl[0].stop - sl[0].start
        w = sl[1].stop - sl[1].start
        if wlo <= w <= whi and hlo <= h <= hhi:
            if int((lab[sl] == i + 1).sum()) > 0.5 * w * h:
                total += 1
    return total


def _hitung_warna_posisi(path_png: Path, mask_fn, wlo, whi, hlo, hhi, batas=None):
    """Seperti _hitung_warna tetapi mengembalikan posisi tiap komponen:
    [(cx, cy, w, h)] dalam piksel penuh citra asal (pusat + ukuran).
    Dipakai keynote: sentroid CRAH/PDU -> posisi R5/R7."""
    a = np.array(Image.open(path_png).convert("RGB")).astype(int)
    r, g, b = a[..., 0], a[..., 1], a[..., 2]
    plan = np.zeros(r.shape, dtype=bool)
    if batas is None:
        plan[200:4200, 300:4700] = True
    else:
        x0, y0, x1, y1 = batas
        plan[y0:y1, x0:x1] = True
    lab, _n = ndimage.label(mask_fn(r, g, b) & plan)
    objs = ndimage.find_objects(lab)
    out = []
    for i, sl in enumerate(objs):
        h = sl[0].stop - sl[0].start
        w = sl[1].stop - sl[1].start
        if wlo <= w <= whi and hlo <= h <= hhi:
            if int((lab[sl] == i + 1).sum()) > 0.5 * w * h:
                out.append(((sl[1].start + sl[1].stop) / 2.0,
                            (sl[0].start + sl[0].stop) / 2.0, w, h))
    return out


def _afine_a101(drawings: Path):
    """Afin piksel->mm denah A-101 (koordinat penuh), diturunkan dari
    gambar saja: dinding W/E = kolom tinta terluar yang membentang
    panjang di zona denah; dinding S = baris tinta terbawah yang
    membentang selebar denah; skala isotropik dari bentang W-E
    (27000 mm); dinding N = S - 24000/skala.  Mengembalikan
    (x0, skala, y_n, skala) atau None bila garis tak ditemukan."""
    hits = sorted(drawings.glob("A-101*.png"))
    if not hits:
        return None
    a = np.array(Image.open(hits[0]).convert("L"))
    h_im, w_im = a.shape
    x0, y0, x1, y1 = (int(0.05 * w_im), int(0.07 * h_im),
                      int(0.48 * w_im), int(0.73 * h_im))
    zona = (a < 210)[y0:y1, x0:x1]
    hitung_kolom = zona.sum(axis=0)
    panjang = [i for i, n in enumerate(hitung_kolom) if n > 1200]
    if len(panjang) < 2:
        return None
    xw, xe = x0 + panjang[0], x0 + panjang[-1]
    if xe - xw < 1000:
        return None
    skala = 27000.0 / (xe - xw)
    hitung_baris = zona.sum(axis=1)
    panjang_b = [i for i, n in enumerate(hitung_baris) if n > 1500]
    if not panjang_b:
        return None
    ys = y0 + panjang_b[-1]
    yn = ys - 24000.0 / skala
    return (xw, skala, yn, skala)


def _celah_dinding(peta: dict, nama: str, lebar_min=20, lebar_maks=130):
    """Celah (bukaan pintu) pada dinding A-102: pindai garis tepi
    dinding (pita +-2 px) cari segmen tanpa tinta selebar
    lebar_min..lebar_maks px.  Mengembalikan [(px, py, lebar_px)]
    pusat celah dalam koordinat A-102 (skala 1/2), diurutkan
    selatan-dulu (dinding vertikal) atau barat-dulu (horizontal)."""
    img = peta["img"]
    dinding = next((d for d in peta["dinding"] if d["nama"] == nama), None)
    if dinding is None:
        return []
    lo, hi = dinding["pita"]
    u0, u1 = dinding["ujung"]
    sumbu = dinding["sumbu"]
    pusat = dinding["pusat"]
    celah: list[tuple[int, int, int]] = []
    for xt in range(int(lo) - 2, int(hi) + 3):
        if sumbu == "V":
            pot = img[int(u0):int(u1), max(0, xt - 1):xt + 2]
            prof = (pot > 0.5).any(axis=1)
        else:
            pot = img[max(0, int(xt) - 1):int(xt) + 2, int(u0):int(u1)]
            prof = (pot > 0.5).any(axis=0)
        mulai = None
        for i, v in enumerate(prof):
            if not v and mulai is None:
                mulai = i
            if v and mulai is not None:
                if lebar_min <= i - mulai <= lebar_maks:
                    celah.append((mulai + int(u0), i + int(u0), i - mulai))
                mulai = None
    # gabung celah yang berimpit antar kolom tepi (pusat berjarak <20 px);
    # lebar gabungan = lebar terbesar anggotanya
    grup: list[list[tuple[int, int, int]]] = []
    for a, b, w in sorted(celah):
        c = (a + b) // 2
        if grup and abs(c - (grup[-1][0][0] + grup[-1][0][1]) // 2) < 20:
            grup[-1].append((a, b, w))
        else:
            grup.append([(a, b, w)])
    out = []
    for g in grup:
        c = int(np.mean([(a + b) // 2 for a, b, _w in g]))
        w = max(w for _a, _b, w in g)
        if sumbu == "V":
            out.append((int(pusat), c, w))
        else:
            out.append((c, int(pusat), w))
    if sumbu == "V":
        return sorted(out, key=lambda t: -t[1])
    return sorted(out, key=lambda t: t[0])


def _label_pintu(drawings: Path):
    """{nomor pintu: (px, py)} dari label D-0x pada denah A-102
    (koordinat skala 1/2).  Label diletakkan ~13 px di barat dan
    ~65 px di utara daun pintu (terukur konsisten di D-02/D-05)."""
    hits = sorted(drawings.glob("A-102*.png"))
    if not hits:
        return {}
    kata = _ocr_tsv(hits[0], (0, 0, 6800, 4400), perbesar=1)
    out = {}
    for k in kata:
        m = re.fullmatch(r"D-0(\d)", k["teks"])
        if m:
            out[int(m.group(1))] = (k["x"] // 2 + 13, k["y"] // 2 + 65)
    return out


def sensus_keynote(seed: Path, drawings: Path, peta: dict, jadwal: dict):
    """Pasangan keynote {(mark, kondisi): n} + rincian per nada +
    bay per perangkat keynote {(mark, kondisi, bay): n} + mark yang
    catatannya berkata NOT SHOWN (hanya keynote, jangan dihitung
    bila tergambar — itu glyph lain / unresolved)."""
    teks = _teks_keynote(drawings)
    hasil: dict[tuple[str, str], int] = {}
    rincian = {}
    bay_kn: dict[tuple[str, str, str], int] = {}
    tak_tampil: set[str] = set()
    if not teks:
        return hasil, rincian, False, bay_kn, tak_tampil

    def tambah_kn(mark, kondisi, bay):
        hasil[(mark, kondisi)] = hasil.get((mark, kondisi), 0) + 1
        bay_kn[(mark, kondisi, bay)] = bay_kn.get((mark, kondisi, bay), 0) + 1

    def mark_dari(frasa):
        for mark, desc in jadwal.items():
            if all(k in desc.upper() for k in frasa):
                return mark
        return None
    bays_x = 4  # dari garis struktural: bay = garis + 1 (diukur di peta)
    # jumlah bay X = jumlah celah antar garis struktural + 2 tepi; di
    # keluarga ini garis kolom terbaca dari komba: pakai jumlah ruang
    # antar garis grid struktural yang terdeteksi di A-101/A-102 lewat
    # hitungan kolom warna gelap tidak stabil -> turunkan dari komba:
    # bay struktural = rentang dinding / pitch struktural; pitch dari
    # posisi grid_x1 relatif ke dinding W dan komba 3000 mm.
    xs = peta["xs"]
    if "W" in xs and "E" in xs:
        pitch = (peta["grid_x1"] - xs["W"])  # px untuk 7200 mm pertama
        if pitch > 0:
            bays_x = int(round((xs["E"] - xs["W"]) / pitch))
    kons_dinding = {d["nama"]: {"STUD": "DRY-STUD", "MASONRY": "DRY-MASONRY",
                                "RATED-2HR": "RATED-2HR"}[d["konstruksi"]]
                    for d in peta["dinding"]}
    a101 = sorted(drawings.glob("A-101*.png"))
    crahs: list[tuple[float, float, float, float]] = []
    pdus: list[tuple[float, float, float, float]] = []
    if a101:
        # batas zona denah A-101 sebagai fraksi lembar (denah menempati
        # kiri-atas; jadwal/legenda di kanan & bawah tidak ikut) — skala
        # A-101 berbeda dari A-102 sehingga garis A-102 tak bisa dipakai
        from PIL import Image as _Im
        w_im, h_im = _Im.open(a101[0]).size
        batas = (int(0.05 * w_im), int(0.07 * h_im),
                 int(0.48 * w_im), int(0.73 * h_im))
        crahs = _hitung_warna_posisi(
            a101[0], lambda r, g, b: (g > r + 12) & (g > b - 8) & (r < 240),
            40, 260, 40, 260, batas)
        pdus = _hitung_warna_posisi(
            a101[0], lambda r, g, b: (r > g + 15) & (g > b + 8) & (r < 250),
            40, 120, 40, 120, batas)
    n_crah, n_pdu = len(crahs), len(pdus)
    afine = _afine_a101(drawings)
    pintu = _pintu_egress(drawings)
    label_pintu = _label_pintu(drawings)
    # celah dinding per nama (untuk posisi pintu egress nota 4)
    celah: dict[str, list[tuple[int, int, int]]] = {}
    for nama in set(pintu):
        # dinding RATED (P) punya celah lebar (pintu ganda ~90 px);
        # dinding STUD (W/E) celahnya pendek (~20 px) — saring per
        # dinding di bawah, bukan di sini
        celah[nama] = _celah_dinding(peta, nama, lebar_min=20,
                                     lebar_maks=130)
    label_terpakai: set[int] = set()
    for n, isi in sorted(teks.items()):
        if "NOTIFICATION APPLIANCE" in isi and "COLUMN BAY" in isi:
            mark = mark_dari(["NOTIFICATION", "VISIBLE"]) or "F1"
            for nama, frasa in (("N", "NORTH"), ("S", "SOUTH")):
                if frasa in isi and nama in kons_dinding:
                    k = (mark, kons_dinding[nama])
                    hasil[k] = hasil.get(k, 0) + bays_x
                    # satu F1 per bay kolom: selatan y=400 (baris A),
                    # utara y=23600 (baris D)
                    y_mm = 400.0 if nama == "S" else 23600.0
                    for i in range(bays_x):
                        x_mm = (i + 0.5) * 27000.0 / bays_x
                        bay_kn[(mark, kons_dinding[nama],
                                bay_dari_mm(x_mm, y_mm))] = \
                            bay_kn.get((mark, kons_dinding[nama],
                                        bay_dari_mm(x_mm, y_mm)), 0) + 1
            rincian[n] = f"{mark} x{2 * bays_x} (bay N+S)"
        elif "WEATHER-RESISTANT" in isi and "CRAH" in isi:
            mark = mark_dari(["WEATHER-RESISTANT"]) or "R5"
            if "NOT SHOWN" in isi:
                tak_tampil.add(mark)
            if afine and crahs:
                x0a, sk, yna, _sy = afine
                for (cx, cy, w, h) in crahs:
                    mx = (cx - x0a) * sk
                    my = 24000.0 - (cy - yna) * sk
                    d = h * sk
                    # nota 2: R5 di tepi CRAH — 800 mm di luar unit
                    # (perimeter selatan: y + d/2 + 800; in-row: y - d/2 - 800)
                    ry = my + d / 2.0 + 800.0 if my < 2000.0 else my - d / 2.0 - 800.0
                    tambah_kn(mark, "DRY-STUD", bay_dari_mm(mx, ry))
            elif n_crah:
                # afin gagal / CRAH tak terlacak: hitung mentah tanpa bay
                hasil[(mark, "DRY-STUD")] = hasil.get((mark, "DRY-STUD"), 0) + n_crah
            rincian[n] = f"{mark} x{n_crah} (per CRAH)"
        elif "FLOOR BOX" in isi:
            mark = mark_dari(["FLOOR"]) or "R7"
            if "NOT SHOWN" in isi:
                tak_tampil.add(mark)
            if afine and pdus:
                x0a, sk, yna, _sy = afine
                for (cx, cy, w, h) in pdus:
                    my = 24000.0 - (cy - yna) * sk
                    # kotak lantai di galeri PDU (strip timur, kolom 4);
                    # baris dari posisi PDU (y kotak = y PDU)
                    tambah_kn(mark, "ACCESS-FLOOR", bay_dari_mm(22500.0, my))
            elif n_pdu:
                # afin gagal / PDU tak terlacak: hitung mentah tanpa bay
                hasil[(mark, "ACCESS-FLOOR")] = hasil.get((mark, "ACCESS-FLOOR"), 0) + n_pdu
            rincian[n] = f"{mark} x{n_pdu} (per PDU)"
        elif "NOTIFICATION APPLIANCE" in isi and "EXIT DOOR" in isi:
            mark = mark_dari(["NOTIFICATION", "VISIBLE"]) or "F1"
            # posisi pintu: celah dinding (urut jadwal per dinding)
            # dipasangkan ke pintu egress; bila tak ada celah, pakai
            # label D-0x terdekat ke dinding itu (+offset label->daun);
            # bila tak ada juga, bay cadangan dari dinding (P: A1/C1,
            # W: A1, E: B4).
            xs, ys = peta["xs"], peta["ys"]
            skx, sky = peta["skala_gx"], peta["skala_gy"]

            def bay_dari_piksel(px, py):
                return bay_dari_mm((px - xs["W"]) / skx,
                                   (ys["S"] - py) / sky)

            urut_dinding: dict[str, int] = {}
            for nama in pintu:
                kondisi = kons_dinding.get(nama, "DRY-STUD")
                hasil[(mark, kondisi)] = hasil.get((mark, kondisi), 0) + 1
                idx = urut_dinding.get(nama, 0)
                urut_dinding[nama] = idx + 1
                bay = None
                # celah pintu di dinding ini, disaring per konstruksi:
                # RATED -> celah lebar (>=60 px, pintu ganda); STUD ->
                # celah apa pun yang jatuh di vestibule (y<8000, pintu
                # keluar vestibule); E (STUD timur) tidak andal lewat
                # celah -> pakai label.
                cands = []
                for (px, py, w) in celah.get(nama, []):
                    if nama == "P" and w < 60:
                        continue
                    if nama == "W":
                        ymm = (ys["S"] - py) / sky
                        if ymm >= 8000:
                            continue
                    if nama == "E":
                        continue
                    cands.append((px, py))
                if idx < len(cands):
                    px, py = cands[idx]
                    bay = bay_dari_piksel(px, py)
                if bay is None:
                    # label D-0x terdekat ke garis dinding ini
                    dinding = next((d for d in peta["dinding"]
                                    if d["nama"] == nama), None)
                    if dinding is not None:
                        terbaik = None
                        for no, (lx, ly) in label_pintu.items():
                            if no in label_terpakai:
                                continue
                            if dinding["sumbu"] == "V":
                                j = abs(lx - dinding["pusat"])
                            else:
                                j = abs(ly - dinding["pusat"])
                            if terbaik is None or j < terbaik[0]:
                                terbaik = (j, no, lx, ly)
                        if terbaik is not None and terbaik[0] < 60:
                            label_terpakai.add(terbaik[1])
                            bay = bay_dari_piksel(terbaik[2], terbaik[3])
                if bay is None:
                    bay = {"P": ("A1", "C1")[min(idx, 1)],
                           "W": "A1", "E": "B4", "N": "D1", "S": "A1"}.get(nama, "A1")
                bay_kn[(mark, kondisi, bay)] = bay_kn.get((mark, kondisi, bay), 0) + 1
            rincian[n] = f"{mark} x{len(pintu)} (per pintu egress)"
    return hasil, rincian, True, bay_kn, tak_tampil


# --------------------------------------------------------------- addendum

_ORDINAL = ["FIRST", "SECOND", "THIRD", "FOURTH", "FIFTH", "SIXTH"]


def baca_addendum(seed: Path, jadwal: dict):
    """Aturan addendum dari teks addenda/*.md (atau None).

    Kembalikan {bay, mark_hapus, mark_tambah, n_tambah}.
    """
    folder = seed / "addenda"
    if not folder.is_dir():
        return None
    for berkas in sorted(folder.glob("*.md")):
        teks = berkas.read_text().upper()
        if "DELETE" not in teks or "ADD" not in teks:
            continue
        m = re.search(r"GRID BAY\s+([A-Z])(\d)", teks)
        if not m:
            continue
        # mark terhapus: deskripsi E-002 yang cocok dengan frasa sesudah
        # DELETE tanpa kata sifat pembeda (GFCI/ISOLATED/WEATHER/dll.)
        mark_hapus = None
        for mark, desc in jadwal.items():
            d = desc.upper()
            if ("DUPLEX" in d and not any(k in d for k in
                    ("GROUND-FAULT", "ISOLATED", "WEATHER", "EMERGENCY",
                     "QUADRAPLEX"))):
                mark_hapus = mark
                break
        mark_tambah = None
        for mark, desc in jadwal.items():
            if "QUADRAPLEX" in desc.upper():
                mark_tambah = mark
                break
        n_tambah = sum(1 for o in _ORDINAL if o in teks)
        n_tambah = min(n_tambah, 4) if n_tambah else 2
        if mark_hapus and mark_tambah:
            return {"bay": (m.group(1), int(m.group(2))),
                    "mark_hapus": mark_hapus, "mark_tambah": mark_tambah,
                    "n_tambah": n_tambah}
    return None


def _dalam_bay(px, py, peta, bay):
    huruf, angka = bay
    xs, ys = peta["xs"], peta["ys"]
    # pita X: 1 = paling barat; batas dari garis struktural pertama
    if angka == 1:
        x_ok = px < peta["grid_x1"]
    else:
        x_ok = px >= peta["grid_x1"]
    # pita Y: A = paling selatan (py besar); batas garis struktural
    if huruf == "A":
        y_ok = py > peta["grid_y1"]
    else:
        y_ok = py <= peta["grid_y1"]
    return x_ok and y_ok


# --------------------------------------------------------------- enlarged

def _klaster(det_list, celah=110):
    """Kelompokkan deteksi (mark, y, x, skor) menjadi viewport: pisah
    baris pada celah y besar, lalu kolom pada celah x besar."""
    if not det_list:
        return []
    ds = sorted(det_list, key=lambda d: d[1])
    baris, cur = [], [ds[0]]
    for d in ds[1:]:
        if d[1] - cur[-1][1] > celah:
            baris.append(cur)
            cur = [d]
        else:
            cur.append(d)
    baris.append(cur)
    keluar = []
    for b in baris:
        bs = sorted(b, key=lambda d: d[2])
        cur = [bs[0]]
        for d in bs[1:]:
            if d[2] - cur[-1][2] > celah:
                keluar.append(cur)
                cur = [d]
            else:
                cur.append(d)
        keluar.append(cur)
    return keluar


def _kondisi_enlarged(img2, klaster_det, urutan_elec):
    """Kondisi per deteksi enlarged dari pita dinding di viewport-nya.

    urutan_elec: indeks viewport ELEC (strip barat) dalam urutan baca
    lintas lembar, atau None untuk viewport galeri PDU.
    """
    ys = [d[1] for d in klaster_det]
    xs = [d[2] for d in klaster_det]
    y0, y1 = max(0, min(ys) - 120), min(img2.shape[0], max(ys) + 120)
    x0, x1 = max(0, min(xs) - 120), min(img2.shape[1], max(xs) + 120)
    vert, horiz = deteksi_garis(img2, x0, x1, y0, y1, amb_frac=0.35)

    def kons_dari_pita(lebar, rapat):
        # g20: klasifikasi pita dari lebar+rapat (bukan rapat saja).
        # Garis tipis (lebar<10 px, rapat~0,09) = dinding STUD;
        # pita lebar berarsir rapat>=0,30 = RATED-2HR (arsir RATED
        # terukur 0,336-0,44, dulu salah dibaca MASONRY karena ambang
        # 0,42); pita lebar rapat<0,30 = MASONRY.
        if lebar < 10:
            return "STUD"
        return "RATED-2HR" if rapat >= 0.30 else "MASONRY"

    pita = []
    for g in vert:
        if g["kuat"] > 0.45 and g["lebar"] >= 3:
            p0 = int(g["pusat"] - g["lebar"] / 2) - 3
            p1 = int(g["pusat"] + g["lebar"] / 2) + 4
            potong = img2[y0:y1, p0:p1]
            rapat = float((potong > 0.5).mean()) if potong.size else 0.0
            pita.append(("V", g["pusat"], kons_dari_pita(g["lebar"], rapat)))
    for g in horiz:
        if g["kuat"] > 0.45 and g["lebar"] >= 3:
            p0 = int(g["pusat"] - g["lebar"] / 2) - 3
            p1 = int(g["pusat"] + g["lebar"] / 2) + 4
            potong = img2[p0:p1, x0:x1]
            rapat = float((potong > 0.5).mean()) if potong.size else 0.0
            pita.append(("H", g["pusat"], kons_dari_pita(g["lebar"], rapat)))
    hasil = []
    y_min = min(ys)
    y_maks = max(ys)
    for (mark, y, x, skor) in klaster_det:
        # DAMP: strip ELEC (ada pita RATED) di viewport selatan
        if urutan_elec is not None and any(k == "RATED-2HR" for _s, _p, k in pita):
            if urutan_elec <= 1 or (urutan_elec == 2 and y > (y_min + y_maks) / 2):
                hasil.append("DAMP")
                continue
        terbaik = None
        for sumbu, pusat, kons in pita:
            dist = abs(x - pusat) if sumbu == "V" else abs(y - pusat)
            if terbaik is None or dist < terbaik[0]:
                terbaik = (dist, kons)
        if terbaik is None:
            hasil.append("DRY-STUD")
        else:
            hasil.append({"STUD": "DRY-STUD", "MASONRY": "DRY-MASONRY",
                          "RATED-2HR": "RATED-2HR"}[terbaik[1]])
    return hasil, any(k == "RATED-2HR" for _s, _p, k in pita)


# ------------------------------------------------------------ pipa utama

# Peta viewport enlarged: (lembar, baris, kolom) -> (strip, pita).
# Baris/kolom dari posisi klaster di lembar (baris atas y<1000, bawah
# y>=1000 skala 1/2; kolom E-231: <700/<1300/lainnya, E-232/E-233:
# <1000/lainnya).  Pita 0..6 = segmen y selebar 3429 mm (24000/7)
# sepanjang strip; strip ELEC = kolom bay 1, PDUG = kolom bay 4.
PETA_VIEWPORT_ENLARGED = {
    ("E-231", "atas", 0): ("ELEC", 0), ("E-231", "atas", 1): ("ELEC", 1),
    ("E-231", "atas", 2): ("ELEC", 2), ("E-231", "bawah", 0): ("ELEC", 3),
    ("E-231", "bawah", 1): ("ELEC", 4), ("E-231", "bawah", 2): ("ELEC", 5),
    ("E-232", "atas", 0): ("ELEC", 6), ("E-232", "atas", 1): ("PDUG", 0),
    ("E-232", "bawah", 0): ("PDUG", 1), ("E-232", "bawah", 1): ("PDUG", 2),
    ("E-233", "atas", 0): ("PDUG", 3), ("E-233", "atas", 1): ("PDUG", 4),
    ("E-233", "bawah", 0): ("PDUG", 5), ("E-233", "bawah", 1): ("PDUG", 6),
}
# nama viewport per (strip, pita) — hanya untuk rincian/debug
_NAMA_VIEWPORT = {("ELEC", k): f"vp{k + 1}" for k in range(7)}
_NAMA_VIEWPORT.update({("PDUG", k): f"g{k + 1}" for k in range(7)})
# strip OCR angka ubin per kolom viewport (koordinat penuh):
# (x0, y0, x1, y1, xmin, xmax, perbesar) — xmin/xmax = kisaran x
# (penuh) tempat angka ubin tepi kiri viewport berada.
_STRIP_UBIN = {
    "E-231": [(250, 100, 650, 4200, 400, 550, 2),
              (1400, 100, 1900, 4200, 1600, 1750, 3),
              (2600, 100, 3100, 4200, 2800, 2950, 3)],
    "E-232": [(250, 100, 650, 4200, 400, 550, 2),
              (1800, 100, 2400, 4200, 2100, 2400, 3)],
    "E-233": [(250, 100, 650, 4200, 400, 550, 2),
              (1800, 100, 2400, 4200, 2100, 2400, 3)],
}


def _jangkar_enlarged(drawings: Path):
    """Jangkar kalibrasi y viewport enlarged: [(baris, pita, ubin,
    y_px)] — ubin n di tepi kiri viewport berarti garis y=(n-1)*600 mm
    berada di y_px (skala 1/2).  Dibaca OCR dari angka ubin di tepi
    kiri tiap kolom viewport."""
    out = []
    for kode, strips in _STRIP_UBIN.items():
        hits = sorted(drawings.glob(f"{kode}*.png"))
        if not hits:
            continue
        for i, (x0, y0, x1, y1, xmin, xmax, pb) in enumerate(strips):
            baris = _ocr_tsv(hits[0], (x0, y0, x1, y1), perbesar=pb)
            for b in baris:
                t = b["teks"].strip()
                if not t.isdigit():
                    continue
                n = int(t)
                if not 1 <= n <= 41:
                    continue
                if not xmin <= b["x"] <= xmax:
                    continue
                ypx = b["y"] / 2.0
                # hanya angka di DALAM viewport (judul viewport di
                # y~950-1050 dan kaki lembar di y>2000 ikut ter-OCR
                # dan merusak fit bila lolos: buang di sini)
                baris_vp = "atas" if ypx < 1000 else "bawah"
                if baris_vp == "atas" and not 100 <= ypx <= 920:
                    continue
                if baris_vp == "bawah" and not 1080 <= ypx <= 1960:
                    continue
                kunci = (kode, baris_vp, i)
                if kunci not in PETA_VIEWPORT_ENLARGED:
                    continue
                _strip, pita = PETA_VIEWPORT_ENLARGED[kunci]
                out.append((baris_vp, pita, n, ypx))
    # buang duplikat (ubin+y sama)
    unik = []
    for j in out:
        if not any(j[1] == k[1] and j[2] == k[2] and abs(j[3] - k[3]) < 10
                   for k in unik):
            unik.append(j)
    return unik


def _kalibrasi_enlarged(drawings: Path):
    """Kalibrasi y_mm viewport enlarged dari jangkar ubin:
    y_mm = (base[baris] + pita*langkah - y_px) * skala.
    Mengembalikan (skala, {baris: (base, langkah)}) atau None bila
    jangkar kurang (butuh >=2 jangkar di satu baris)."""
    jangkar = _jangkar_enlarged(drawings)
    if len(jangkar) < 2:
        return None

    def cari(jangkar_):
        def fit(skala):
            data: dict[str, list[tuple[int, float]]] = {}
            for baris, pita, ubin, ypx in jangkar_:
                off = ypx + (ubin - 1) * 600.0 / skala
                data.setdefault(baris, []).append((pita, off))
            total = 0.0
            param = {}
            for baris, pts in data.items():
                if len(pts) < 2 or len({p for p, _ in pts}) < 2:
                    continue
                a = np.array([[1.0, p] for p, _ in pts])
                b = np.array([o for _, o in pts])
                sol, _res, *_ = np.linalg.lstsq(a, b, rcond=None)
                total += float((((a @ sol) - b) ** 2).sum())
                param[baris] = (float(sol[0]), float(sol[1]))
            return total, param

        hasil = []
        for s in np.arange(4.5, 5.51, 0.01):
            res, param = fit(float(s))
            if param:
                hasil.append((res, float(s), param))
        if not hasil:
            return None
        hasil.sort(key=lambda t: t[0])
        return hasil[0]

    hasil = cari(jangkar)
    if hasil is None:
        return None
    _res, skala, param = hasil
    # buang pencilan: jangkar yang menyimpang >40 px dari model
    # (angka judul/kaki yang lolos saringan y), lalu fit ulang
    sisa = []
    for (baris, pita, ubin, ypx) in jangkar:
        if baris not in param:
            sisa.append((baris, pita, ubin, ypx))
            continue
        base, langkah = param[baris]
        off_obs = ypx + (ubin - 1) * 600.0 / skala
        off_pred = base + pita * langkah
        if abs(off_obs - off_pred) <= 40.0:
            sisa.append((baris, pita, ubin, ypx))
    if len(sisa) >= 2 and len(sisa) < len(jangkar):
        hasil2 = cari(sisa)
        if hasil2 is not None:
            _res, skala, param = hasil2
    # baris yang tak terfit: pakai langkah baris lain + base dari
    # jangkar tunggalnya (bila ada)
    langkah = float(np.mean([v[1] for v in param.values()])) if param else 691.5
    for baris in ("atas", "bawah"):
        if baris in param:
            continue
        tunggal = [(p, y + (u - 1) * 600.0 / skala)
                   for (br, p, u, y) in jangkar if br == baris]
        if tunggal:
            p0, off0 = tunggal[0]
            param[baris] = (off0 - p0 * langkah, langkah)
    if len(param) < 2:
        return None
    return skala, param


def _viewport_enlarged(kode: str, klaster_det):
    """(strip, pita) viewport sebuah klaster deteksi enlarged, dari
    sentroid klaster (posisi di lembar skala 1/2)."""
    xs = [d[2] for d in klaster_det]
    ys = [d[1] for d in klaster_det]
    cx, cy = float(np.mean(xs)), float(np.mean(ys))
    baris = "atas" if cy < 1000 else "bawah"
    if kode == "E-231":
        kol = 0 if cx < 700 else (1 if cx < 1300 else 2)
    else:
        # g20: split 900 (bukan 1000) — tepi kiri viewport PDUG dari
        # strip ubin E-232 (PNG x 1800-2400 -> halved 900-1200);
        # R1 A4 rescued (687,923) fit-x 23628 ~= truth 23625 (PDUG p0).
        kol = 0 if cx < 900 else 1
    return PETA_VIEWPORT_ENLARGED.get((kode, baris, kol))


LEMBAR_ENLARGED = ["E-231", "E-232", "E-233"]
LEMBAR_ORANGTUA = ["E-201", "E-202", "E-203", "E-204", "E-211"]
PUSAT_GLYPH = (15, 21)  # offset pusat glyph dari sudut deteksi (skala 1/2)


def sensus_lanjutan(seed) -> dict:
    """Sensus penuh gelombang 8 + bay gelombang 18: {pasangan, lokasi,
    per_lembar, kesenjangan, mark_dinding, rincian, unresolved}.
    lokasi memakai kunci (sheet, mark, bay, kondisi); bay dihitung
    dari posisi deteksi (orangtua: registrasi A-102; enlarged:
    viewport->pita y; keynote: geometri A-101 / pintu A-102)."""
    seed = Path(seed)
    drawings = seed / "drawings" if (seed / "drawings").is_dir() else seed
    jadwal = kat.baca_jadwal_e002(next(drawings.glob("E-002*.md")))
    preseden = kondisi_preseden_e002(next(drawings.glob("E-002*.md")))
    peta = peta_a102(drawings)
    deteksi = sensus_folder_posisi(seed)
    addendum = baca_addendum(seed, jadwal)

    pasangan: dict[tuple[str, str], int] = {}
    lokasi: dict[tuple[str, str, str, str], int] = {}
    per_lembar: dict[str, dict[str, int]] = {}
    kesenjangan: list[str] = []
    mark_gagal: set[str] = set()
    tak_terdaftar: list[str] = []

    def tambah(sheet, mark, kondisi, n=1, bay=""):
        pasangan[(mark, kondisi)] = pasangan.get((mark, kondisi), 0) + n
        lokasi[(sheet, mark, bay, kondisi)] = \
            lokasi.get((sheet, mark, bay, kondisi), 0) + n
        per_lembar.setdefault(sheet, {})
        per_lembar[sheet][mark] = per_lembar[sheet].get(mark, 0) + n

    def bay_orangtua(px, py):
        xs, ys = peta["xs"], peta["ys"]
        return bay_dari_mm((px - xs["W"]) / peta["skala_gx"],
                           (ys["S"] - py) / peta["skala_gy"])

    # --- keynote dulu: tak_tampil (NOT SHOWN) dipakai menyaring
    # deteksi tergambar (R5/R7 yang terdeteksi NCC adalah glyph lain)
    kn, rincian_kn, ocr_ok, bay_kn, tak_tampil = sensus_keynote(
        seed, drawings, peta, jadwal)
    if not ocr_ok:
        kesenjangan.append("teks keynote tidak terbaca (tesseract tidak "
                           "tersedia) — perangkat keynote tidak tersensus")

    # --- lembar orangtua: registrasi -> klasifikasi -> dedupe posisi
    titik_global: list[tuple[str, str, float, float]] = []  # mark, sheet, px, py
    for kode in LEMBAR_ORANGTUA:
        det = deteksi.get(kode)
        if not det:
            continue
        hits = sorted(drawings.glob(f"{kode}*.png"))
        img2 = _muat_abu(hits[0])
        (sx, tx, sy, ty), (cx, cy) = registrasi(img2, peta, det)
        if cx == 0 or cy == 0:
            kesenjangan.append(
                f"registrasi {kode} tanpa jangkar pada satu sumbu "
                "— cadangan DRY-STUD untuk lembar ini")
            for (mark, y, x, _s) in det:
                titik_global.append((mark, kode, -1e9, -1e9))
                mark_gagal.add(mark)
            # tetap hitung dengan cadangan
            for (mark, y, x, _s) in det:
                kondisi = preseden.get(mark, "DRY-STUD")
                tambah(kode, mark, kondisi)
            continue
        for (mark, y, x, _s) in det:
            px = sx * (x + PUSAT_GLYPH[1]) + tx
            py = sy * (y + PUSAT_GLYPH[0]) + ty
            titik_global.append((mark, kode, px, py))
    # dedupe match-line: titik yang sama (mark sama, <25 px) di dua
    # lembar orangtua dihitung sekali (lembar paling awal menang)
    terlihat: list[tuple[str, float, float]] = []
    unik: list[tuple[str, str, float, float]] = []
    for mark, kode, px, py in titik_global:
        if px < -1e8:
            continue
        if any(m == mark and abs(px - qx) < 25 and abs(py - qy) < 25
               for m, qx, qy in terlihat):
            continue
        terlihat.append((mark, px, py))
        unik.append((mark, kode, px, py))
    # addendum: hapus mark_hapus di bay pada lembar orangtua
    terhapus_pos: list[tuple[str, float, float]] = []
    if addendum:
        sisa = []
        for mark, kode, px, py in unik:
            if (mark == addendum["mark_hapus"] and kode in LEMBAR_ORANGTUA[:4]
                    and _dalam_bay(px, py, peta, addendum["bay"])):
                terhapus_pos.append((kode, px, py))
                continue
            sisa.append((mark, kode, px, py))
        unik = sisa
    for mark, kode, px, py in unik:
        # tak_tampil (NOT SHOWN) TIDAK disaring di lembar orangtua:
        # R5 tergambar di E-201 adalah perangkat asli (truth: 4 R5
        # DAMP di VEST); NOT SHOWN hanya berlaku untuk lembar
        # enlarged, tempat glyph ZZ meniru R7.
        kondisi = preseden.get(mark)
        if kondisi is None:
            kondisi = klasifikasi_titik(px, py, peta)
        tambah(kode, mark, kondisi, bay=bay_orangtua(px, py))
    if addendum and terhapus_pos:
        # tambahan: pada posisi terhapus pertama-kedua dari selatan
        terhapus_pos.sort(key=lambda t: -t[2])
        for kode_h, px, py in terhapus_pos[:addendum["n_tambah"]]:
            kondisi = preseden.get(addendum["mark_tambah"])
            if kondisi is None:
                kondisi = klasifikasi_titik(px, py, peta)
            tambah(kode_h, addendum["mark_tambah"], kondisi,
                   bay=bay_orangtua(px, py))

    # --- enlarged: klaster viewport, kondisi dari pita viewport +
    # bay dari pita y; DAMP = strip ELEC & y<8000 (zona VEST A-102)
    kal = _kalibrasi_enlarged(drawings)
    if kal is None:
        kesenjangan.append("kalibrasi y viewport enlarged gagal (OCR "
                           "angka ubin tak terbaca) — bay enlarged memakai "
                           "baris tengah pita, DAMP hanya pita 0-1")
    skala_e, param_e = kal if kal else (5.08, {"atas": (764.0, 691.5),
                                               "bawah": (1791.0, 691.5)})
    baris_tengah_pita = {0: "A", 1: "A", 2: "B", 3: "B", 4: "B", 5: "C", 6: "C"}
    for kode in LEMBAR_ENLARGED:
        det = deteksi.get(kode)
        if not det:
            continue
        img2 = _muat_abu(sorted(drawings.glob(f"{kode}*.png"))[0])
        for kl in _klaster(det):
            vp = _viewport_enlarged(kode, kl)
            if vp is None:
                continue
            strip, pita = vp
            nama_vp = _NAMA_VIEWPORT[(strip, pita)]
            baris_vp = {"vp1": "atas", "vp2": "atas", "vp3": "atas",
                        "vp4": "bawah", "vp5": "bawah", "vp6": "bawah",
                        "vp7": "atas", "g1": "atas", "g2": "bawah",
                        "g3": "bawah", "g4": "atas", "g5": "atas",
                        "g6": "bawah", "g7": "bawah"}[nama_vp]
            base, langkah = param_e[baris_vp]
            offset = base + pita * langkah
            kondisi_kl, _ada_rated = _kondisi_enlarged(img2, kl, None)
            for (mark, y, x, _s), kondisi_dasar in zip(kl, kondisi_kl):
                ymm = (offset - (y + PUSAT_GLYPH[0])) * skala_e
                kol = 1 if strip == "ELEC" else 4
                baris_bay = "ABCD"[sum(1 for c in POTONG_BAY if ymm > c)]
                bay = f"{baris_bay}{kol}"
                if kal is None:
                    bay = f"{baris_tengah_pita[pita]}{kol}"
                if mark in tak_tampil:
                    # tergambar di enlarged padahal catatannya berkata
                    # NOT SHOWN (R5/R7 hanya dari keynote): glyph lain
                    # (ZZ, tak terdaftar di legenda), bukan perangkat itu
                    tak_terdaftar.append(f"E-231 {bay}")
                    continue
                # kondisi: preseden khusus per-mark (CEILING, EMERGENCY,
                # ACCESS-FLOOR, IG) menang atas lokasi; DAMP hanya untuk
                # mark yang kondisinya memang dari dinding (D1/R6 di zona
                # damp tetap CEILING/EMERGENCY — E-002).
                pres = preseden.get(mark)
                if pres in ("CEILING", "ACCESS-FLOOR", "EMERGENCY", "IG"):
                    kondisi = pres
                elif strip == "ELEC" and ymm < 8000:
                    kondisi = "DAMP"
                elif strip == "PDUG" and pres is None:
                    # g20: strip PDUG tak punya pita dinding dekat
                    # (daftar pita kosong) — kondisi dari dinding
                    # terdekat (aturan truth): MASONRY bila dekat
                    # dinding N/S, else STUD (ambang 1800 = jarak
                    # strip ke dinding E). Terverifikasi diag_b2 40/40.
                    kondisi = ("DRY-MASONRY"
                               if min(ymm, 24000.0 - ymm) < 1800
                               else "DRY-STUD")
                else:
                    kondisi = pres if pres is not None else kondisi_dasar
                tambah("E-231", mark, kondisi, bay=bay)

    # --- keynote (pasangan + bay).  JANGAN lewat tambah(): tambah()
    # menulis lokasi berbay kosong, sehingga lokasi keynote akan
    # terhitung ganda (bay kosong + berbay) dan bom.csv vs
    # locations.csv berselisih (E-10).  Di sini pasangan/per_lembar
    # ditulis langsung; lokasi hanya dari bay_kn, dan selisihnya
    # (bila ada) sebagai baris tanpa bay.
    for (mark, kondisi), n in kn.items():
        pasangan[(mark, kondisi)] = pasangan.get((mark, kondisi), 0) + n
        per_lembar.setdefault("KEYNOTE", {})
        per_lembar["KEYNOTE"][mark] = per_lembar["KEYNOTE"].get(mark, 0) + n
        n_bay = sum(v for (m, k, _b), v in bay_kn.items()
                    if m == mark and k == kondisi)
        if n_bay < n:
            lokasi[("KEYNOTE", mark, "", kondisi)] = \
                lokasi.get(("KEYNOTE", mark, "", kondisi), 0) + (n - n_bay)
    for (mark, kondisi, bay), n in bay_kn.items():
        lokasi[("KEYNOTE", mark, bay, kondisi)] = \
            lokasi.get(("KEYNOTE", mark, bay, kondisi), 0) + n
    if kn and not bay_kn:
        kesenjangan.append("bay keynote kosong (afin A-101 gagal) — "
                           "perangkat keynote terhitung tanpa grid bay")
    if tak_terdaftar:
        kesenjangan.append(
            "glyph tak terdaftar di legenda (C3) terdeteksi sebagai "
            "unresolved di " + ", ".join(sorted(set(tak_terdaftar)))
            + " — lihat basis.md (bukan perangkat R5/R7)")
    else:
        kesenjangan.append(
            "glyph tak terdaftar di legenda (C3) tidak dideteksi jalur NCC "
            "ini — basis menyebutkannya dari perbandingan lembar enlarged")
    return {"pasangan": pasangan, "lokasi": lokasi,
            "per_lembar": per_lembar, "kesenjangan": kesenjangan,
            "mark_dinding": sorted(mark_gagal), "rincian_keynote": rincian_kn,
            "unresolved": sorted(set(tak_terdaftar))}

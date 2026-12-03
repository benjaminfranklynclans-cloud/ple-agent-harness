"""Rakit JSON data-cerna dari 7 lembar PNG + laporan banding vs acuan.

Alur: kalibrasi F/M/E-101 -> suara mayoritas dimensi aula antar-lembar
(lembar-lembar itu menggambarkan aula yang sama; suara membetulkan
hitungan ubin yang meleset ±1 pada satu lembar) -> ekstrak elemen per
lembar -> z dari A-301 (:mod:`potongan`) -> besaran jadwal yang tak
terekstrak ditandai FALLBACK-ACUAN (:mod:`jadwal`) -> JSON berbentuk
data lama: {hall, hall_polygon, elements} + kunci tambahan
``service_entry`` (titik masuk M-101) untuk :func:`pembangkit.muat_aula`.

Containment diturunkan dari geometri hasil cerna sendiri: atap menutup
lorong dingin di antara dua baris yang saling berhadapan (muka ke muka),
terbelah di celah bersama kedua baris (>= 900 mm, lorong silang) dan di
tapak kolom yang memotong pita atap; pintu hanya di ujung belahan yang
bukan disebabkan kolom (sesuai gambar: belahan kolom tanpa pintu).
Lebar pita atap = lorong + 100 mm tumpang ke tiap baris.
"""
from __future__ import annotations

import json
from collections import Counter
from pathlib import Path

import numpy as np
from scipy.optimize import linear_sum_assignment

from . import denah, jadwal, lembar, potongan
from .. import satuan as S

LEMBAR_DENAH = ("F-101.png", "M-101.png", "E-101.png")
TOLERANSI_MM = 150.0     # toleransi pemulihan grader (meta evaluator)


def _kalibrasi_suara(dir_input: Path):
    """Kalibrasi per lembar + dimensi aula hasil suara mayoritas antar-lembar."""
    mentah = {}
    for nama in LEMBAR_DENAH:
        img = lembar.muat(str(dir_input / nama))
        mentah[nama] = (img, lembar.kalibrasi_denah(img))
    lebar = sorted(k.lebar_mm for _i, k in mentah.values())[1]
    tinggi = sorted(k.tinggi_mm for _i, k in mentah.values())[1]
    hasil = {}
    for nama, (img, k) in mentah.items():
        hasil[nama] = (img, lembar.Kalibrasi(
            tepi_px=k.tepi_px, lebar_mm=lebar, tinggi_mm=tinggi,
            skala_kasar_mm_per_px=k.skala_kasar_mm_per_px,
            sumber_skala=k.sumber_skala + "; dimensi diselaraskan suara antar-lembar"))
    return hasil, lebar, tinggi


def _huruf_tiang(idx: int) -> str:
    """Indeks kolom ubin -> huruf ala alamat ubin (0->A, 26->AA, 31->AF)."""
    s = ""
    i = idx
    while True:
        s = chr(ord("A") + i % 26) + s
        i = i // 26 - 1
        if i < 0:
            return s


def _alamat_ubin(x_mm: float, y_mm: float) -> str:
    return f"{_huruf_tiang(int(x_mm // 600))}{int(y_mm // 600) + 1:02d}"


def parse(dir_input: str | Path) -> tuple[dict, dict]:
    """Parse satu folder input tugas -> (data dict, laporan parse)."""
    dir_input = Path(dir_input)
    kal, lebar, tinggi = _kalibrasi_suara(dir_input)
    img_f, kal_f = kal["F-101.png"]
    img_m, kal_m = kal["M-101.png"]
    img_e, kal_e = kal["E-101.png"]

    img_301 = lembar.muat(str(dir_input / "A-301.png"))
    elev = potongan.baca_elevasi(img_301)
    fb = jadwal.FALLBACK
    z_kab = elev.tinggi_kabinet_mm
    z_aula = elev.tinggi_aula_mm

    poligon = lembar.poligon_dari_kisi(img_f, kal_f)
    if len(poligon) < 4:
        poligon = [[0.0, 0.0], [lebar, 0.0], [lebar, tinggi], [0.0, tinggi]]

    rak_kotak = denah.ekstrak_rak(img_f, kal_f)
    kolom_kotak = denah.ekstrak_kolom(img_f, kal_f)
    crah_kotak = denah.ekstrak_crah(img_m, kal_m)
    # CRAH in-row menempati satu bay kabinet penuh (catatan A-101 butir
    # 7): bacaan "rak" F-101 yang pusatnya jatuh di dalam kotak CRAH
    # M-101 adalah bay yang sama terbaca dua kali — buang bacaan raknya.
    # Bacaan rak LAIN yang menimpa kotak CRAH dan kedalamannya menyimpang
    # > 200 mm dari median barisnya juga pecahan bay CRAH — buang; rak
    # sah berkedalaman menyimpang di luar bay CRAH dipertahankan.
    def _tumpang(a, b):
        return (min(a[2], b[2]) - max(a[0], b[0]) > 0
                and min(a[3], b[3]) - max(a[1], b[1]) > 0)
    pita_rak: dict[float, list] = {}
    for k in rak_kotak:
        pita_rak.setdefault(round(((k[1] + k[3]) / 2.0) / 600.0), []).append(k)
    median_pita = {p: float(np.median([k[3] - k[1] for k in v]))
                   for p, v in pita_rak.items()}
    rak_bersih = []
    for k in rak_kotak:
        cx, cy = (k[0] + k[2]) / 2.0, (k[1] + k[3]) / 2.0
        di_crah = any(c[0] - 100.0 <= cx <= c[2] + 100.0
                      and c[1] - 100.0 <= cy <= c[3] + 100.0
                      for c in crah_kotak)
        pecahan_crah = (any(_tumpang(k, c) for c in crah_kotak)
                        and abs((k[3] - k[1])
                                - median_pita[round(cy / 600.0)]) > 200.0)
        if not di_crah and not pecahan_crah:
            rak_bersih.append(k)
    rak_kotak = rak_bersih
    pdu_kotak = denah.ekstrak_pdu(img_e, kal_e)
    spr_pusat = denah.ekstrak_sprinkler(img_f, kal_f)
    masuk_m = denah.ekstrak_titik_masuk(img_m, kal_m)
    masuk_e = denah.ekstrak_titik_masuk(img_e, kal_e)

    rak_kotak = [list(k) for k in rak_kotak]
    crah_kotak = [list(k) for k in crah_kotak]

    # jepit tepi y rak ke median barisnya (+-60 mm): 1-2 komponen anomali
    # per baris (label menyatu) tidak boleh menyeret pita baris — router
    # membaca pita dari min/maks anggota
    rak_urut = sorted(rak_kotak, key=lambda k: (k[1] + k[3]) / 2.0)
    _pita: list[list] = []
    for k in rak_urut:
        cy = (k[1] + k[3]) / 2.0
        if _pita and cy - (_pita[-1][-1][1] + _pita[-1][-1][3]) / 2.0 <= 600.0:
            _pita[-1].append(k)
        else:
            _pita.append([k])
    for anggota in _pita:
        m0 = float(np.median([k[1] for k in anggota]))
        m1 = float(np.median([k[3] for k in anggota]))
        for k in anggota:
            # anomali (> 60 mm dari median) diganti nilai median: pita
            # baris yang dibaca router harus persis pita mayoritas
            if abs(k[1] - m0) > 60.0:
                k[1] = m0
            if abs(k[3] - m1) > 60.0:
                k[3] = m1
        # kedalaman nominal jadwal A-601: tepi selatan isian terbaca
        # persis, tepi utara kurang 50-130 mm (garis batas menyatu
        # dengan garis kisi) — panjangkan tepi utara ke kedalaman
        # nominal baris (1200, atau 1070 untuk baris dangkal) bila
        # kedalaman terbaca dalam 130 mm dari nominal
        med_d = float(np.median([k[3] - k[1] for k in anggota]))
        for nominal in (1200.0, 1070.0):
            if abs(med_d - nominal) <= 130.0:
                for k in anggota:
                    if abs((k[3] - k[1]) - nominal) <= 130.0:
                        k[3] = k[1] + nominal
                break
    # tepi y CRAH: jepret ke garis ubin 600 mm bila dalam 75 mm (elemen
    # diletakkan menurut alamat ubin, A-101 butir 3; tepi yang jauh dari
    # garis ubin — mis. CRAH perimeter 900 mm — tidak disentuh)
    for k in crah_kotak:
        for idx in (1, 3):
            dekat = round(k[idx] / 600.0) * 600.0
            if abs(k[idx] - dekat) <= 75.0:
                k[idx] = float(dekat)
        # kedalaman nominal CRAH baris 1200 mm (jadwal A-601): samakan
        # bila terbaca dalam 130 mm (perimeter 900 mm tidak disentuh)
        if abs((k[3] - k[1]) - 1200.0) <= 130.0:
            k[3] = k[1] + 1200.0

    # --- baris rak: kelompokkan menurut pusat y (celah > 600 mm = baris baru)
    rak_urut = sorted(rak_kotak, key=lambda k: (k[1] + k[3]) / 2.0)
    baris: list[list] = []
    for k in rak_urut:
        cy = (k[1] + k[3]) / 2.0
        if baris and cy - (baris[-1][-1][1] + baris[-1][-1][3]) / 2.0 <= 600.0:
            baris[-1].append(k)
        else:
            baris.append([k])
    info_baris = []
    for i, anggota in enumerate(baris):
        huruf = chr(ord("A") + i)
        x0 = min(k[0] for k in anggota)
        x1 = max(k[2] for k in anggota)
        y0 = min(k[1] for k in anggota)
        y1 = max(k[3] for k in anggota)
        info_baris.append({"huruf": huruf, "kotak": [x0, y0, x1, y1], "muka": None})

    # --- muka baris dari lorong dingin berisi kepala di-lorong (F-101).
    # Kepala titik-padat (soliditas > 0,55) hanya ada di lorong dingin
    # berkontainmen; dua baris pengapitnya pasti saling berhadapan, dan
    # dari satu pasangan itu seluruh pola muka berselang-seling terkunci
    # (muka-muka berhadapan di lorong dingin, punggung-punggung di lorong
    # panas — catatan A-101 butir 4). Tanpa titik padat, jatuh ke uji
    # garis berat per baris.
    titik_padat = [(x, y) for x, y, s in spr_pusat if s > 0.55]
    pasangan_dingin = []
    for a, b in zip(info_baris, info_baris[1:]):
        y_lo, y_hi = a["kotak"][3], b["kotak"][1]
        x_lo = min(a["kotak"][0], b["kotak"][0]) - 300.0
        x_hi = max(a["kotak"][2], b["kotak"][2]) + 300.0
        if any(y_lo < y < y_hi and x_lo <= x <= x_hi for x, y in titik_padat):
            pasangan_dingin.append((a, b))
    if pasangan_dingin:
        a0 = pasangan_dingin[0][0]
        i0 = info_baris.index(a0)
        for j, info in enumerate(info_baris):
            info["muka"] = "NORTH" if (j - i0) % 2 == 0 else "SOUTH"
            if info is a0:
                info["muka"] = "NORTH"
        # koreksi fase: baris selatan pada pasangan dingin menghadap UTARA
        for j, info in enumerate(info_baris):
            genap = (j - i0) % 2 == 0
            info["muka"] = "NORTH" if genap else "SOUTH"
    else:
        for info in info_baris:
            info["muka"] = denah.garis_depan_rak(img_f, kal_f, info["kotak"])

    def baris_dari_y(cy: float):
        for info in info_baris:
            if info["kotak"][1] - 300 <= cy <= info["kotak"][3] + 300:
                return info
        return None

    elements: list[dict] = []

    def tambah(kind, name, k, z0, z1, facing=None, psets=None):
        elements.append({
            "kind": kind, "name": name,
            "min": [float(k[0]), float(k[1]), float(z0)],
            "max": [float(k[2]), float(k[3]), float(z1)],
            "facing": facing, "psets": psets or {},
        })

    # lantai akses mengikuti poligon aula
    tambah("raised_floor", "ACCESS FLOOR PANELS",
           [0.0, 0.0, lebar, tinggi], -elev.tebal_panel_mm, 0.0)

    for i, k in enumerate(sorted(kolom_kotak), start=1):
        tambah("column", f"COL-{i:02d}", k, 0.0, z_aula)

    for info in info_baris:
        anggota = sorted([k for k in rak_kotak
                          if (k[1] + k[3]) / 2.0 >= info["kotak"][1] - 1
                          and (k[1] + k[3]) / 2.0 <= info["kotak"][3] + 1],
                         key=lambda k: k[0])
        for j, k in enumerate(anggota, start=1):
            lebar_rak = k[2] - k[0]
            tambah("rack", f"RACK-{info['huruf']}{j:02d}", k, 0.0, z_kab,
                   facing=info["muka"],
                   psets={"Pset_DCM_Rack": {
                       "RackUnits": fb["rak_ru"][0],
                       "WidthMM": float(lebar_rak),
                       "DepthMM": float(k[3] - k[1]),
                       "TileCoordinate": _alamat_ubin(k[0], k[1]),
                       "RowId": info["huruf"],
                       "FacingDirection": info["muka"],
                       "CabinetType": "N1" if lebar_rak > 700 else "C1",
                   }})

    # CRAH: di dalam pita baris = in-row (muka ikut baris); selain itu perimeter
    n_per = 0
    per_baris: Counter = Counter()
    for k in sorted(crah_kotak, key=lambda k: (k[1], k[0])):
        cy = (k[1] + k[3]) / 2.0
        info = baris_dari_y(cy)
        if info is not None and info["kotak"][1] - 50 <= cy <= info["kotak"][3] + 50:
            per_baris[info["huruf"]] += 1
            nama = f"CRAH-{info['huruf']}{per_baris[info['huruf']]:02d}"
            tambah("crah", nama, k, 0.0, z_kab, facing=info["muka"],
                   psets={"Pset_DCM_Cooling": {
                       "CapacityKW": fb["crah_baris_kw"][0],
                       "AirflowM3H": fb["crah_baris_m3h"][0],
                       "FacingDirection": info["muka"], "Placement": "in-row"}})
        else:
            n_per += 1
            muka = "NORTH" if cy < tinggi / 2.0 else "SOUTH"
            tambah("crah", f"CRAH-{n_per:02d}", k, 0.0, z_kab, facing=muka,
                   psets={"Pset_DCM_Cooling": {
                       "CapacityKW": fb["crah_perimeter_kw"][0],
                       "AirflowM3H": fb["crah_perimeter_m3h"][0],
                       "FacingDirection": muka, "Placement": "perimeter"}})

    for i, k in enumerate(sorted(pdu_kotak, key=lambda k: (k[1], k[0])), start=1):
        cy = (k[1] + k[3]) / 2.0
        info = baris_dari_y(cy)
        muka = info["muka"] if info else "SOUTH"
        tambah("pdu", f"PDU-{i:02d}", k, 0.0, fb["pdu_tinggi_mm"][0], facing=muka,
               psets={"Pset_DCM_Power": {
                   "RatingKVA": fb["pdu_rating_kva"][0],
                   "ServesRow": info["huruf"] if info else "?",
                   "FacingDirection": muka}})

    # --- containment: atap hanya di lorong dingin berkontainmen (yang
    # berisi kepala di-lorong titik-padat pada F-101)
    atap: list[list] = []
    for a, b in pasangan_dingin:
        y0 = a["kotak"][3] - 100.0
        y1 = b["kotak"][1] + 100.0
        x0 = min(a["kotak"][0], b["kotak"][0])
        x1 = max(a["kotak"][2], b["kotak"][2])
        atap.append([x0, y0, x1, y1, a, b])
    segmen_atap: list[tuple[list, bool]] = []   # (kotak, ujung_perlu_pintu)
    # celah lorong silang GLOBAL: celah >= 900 mm yang muncul pada
    # setidaknya separuh baris (lorong silang memotong semua baris;
    # satu kabinet tak terbaca hanya memotong satu baris)
    terisi = rak_kotak + crah_kotak
    celah_global = _celah_silang(info_baris, terisi)
    for x0, y0, x1, y1, a, b in atap:
        # titik belah: celah lorong silang global + tapak kolom
        celah = [(c0, c1) for c0, c1 in celah_global if c1 > x0 and c0 < x1]
        kolom_pot = sorted(
            (k[0], k[2]) for k in kolom_kotak if k[1] < y1 and k[3] > y0)
        # celah yang menimpa tapak kolom >= 300 mm sebenarnya belahan
        # kolom (bay struktur yang dikosongkan di semua baris), bukan
        # lorong silang — belahan kolom tidak berpintu, dan yang dibuang
        # dari atap hanya tapak kolomnya, bukan seluruh interval celah
        # (celah bisa melebar satu bay rak yang tak terbaca di F-101)
        potongan_x = []
        for c0, c1 in celah:
            kolom_kena = [(k0, k1) for k0, k1 in kolom_pot
                          if min(c1, k1) - max(c0, k0) >= 300.0]
            if kolom_kena:
                potongan_x += [(k0, k1, "kolom") for k0, k1 in kolom_kena]
            else:
                potongan_x.append((c0, c1, "celah"))
        potongan_x += [(c0, c1, "kolom") for c0, c1 in kolom_pot]
        segmen = _belah(x0, x1, potongan_x)
        for s0, s1, pintu_kiri, pintu_kanan in segmen:
            segmen_atap.append(([s0, y0, s1, y1], pintu_kiri, pintu_kanan))
    for i, (k, _pl, _pr) in enumerate(segmen_atap, start=1):
        tambah("containment", f"CONT-ROOF-{i:02d}", k,
               z_kab, z_kab + fb["atap_tebal_mm"][0])
    n_pintu = 0
    for k, pl, pr in segmen_atap:
        for sisi, perlu in (("W", pl), ("E", pr)):
            if not perlu:
                continue
            n_pintu += 1
            tebal = fb["pintu_tebal_mm"][0]
            if sisi == "W":
                kk = [k[0] - tebal, k[1], k[0], k[3]]
            else:
                kk = [k[2], k[1], k[2] + tebal, k[3]]
            tambah("containment", f"CONT-DOOR-{n_pintu:02d}", kk,
                   0.0, z_kab + fb["atap_tebal_mm"][0])

    # --- sprinkler: di dalam pita atap = kepala di-lorong (100 mm, z jadwal);
    # selain itu kepala plafon 25,4 mm menempel di bawah soffit.
    z_lorong = fb["sprinkler_lorong_z_mm"][0]
    for i, (cx, cy, solid) in enumerate(
            sorted(spr_pusat, key=lambda p: (p[1], p[0])), start=1):
        # kepala di-lorong = titik padat pada gambar (soliditas > 0,55);
        # kepala plafon = lingkaran garis
        if solid > 0.55:
            tambah("sprinkler", f"SP-{i:03d}",
                   [cx - 50.0, cy - 50.0, cx + 50.0, cy + 50.0],
                   z_lorong[0], z_lorong[1])
        else:
            tambah("sprinkler", f"SP-{i:03d}",
                   [cx - 12.7, cy - 12.7, cx + 12.7, cy + 12.7],
                   z_aula - S.ke_mm(S.DEFLECTOR_BELOW_CEILING), z_aula)

    masuk = masuk_m or masuk_e or (0.0, tinggi / 2.0)
    data = {
        "hall": {"min": [0.0, 0.0, 0.0], "max": [lebar, tinggi, z_aula],
                 "name": "DATA HALL 1"},
        "hall_polygon": poligon,
        "elements": elements,
        "service_entry": [float(masuk[0]), float(masuk[1])],
    }
    laporan = {
        "kalibrasi": {n: {"tepi_px": k.tepi_px, "sumber": k.sumber_skala}
                      for n, (_i, k) in kal.items()},
        "elevasi": {"tinggi_aula_mm": elev.tinggi_aula_mm,
                    "tinggi_kabinet_mm": elev.tinggi_kabinet_mm,
                    "skala_mm_per_px": elev.skala_mm_per_px},
        "hitungan": dict(Counter(e["kind"] for e in elements)),
        "titik_masuk": {"M-101": masuk_m, "E-101": masuk_e},
        "fallback_acuan": jadwal.status_besaran(dir_input)[1],
        "terbaca_ocr": jadwal.status_besaran(dir_input)[0],
    }
    return data, laporan


def _celah_silang(info_baris, terisi):
    """Interval celah lorong silang: celah >= 900 mm yang berimpit pada
    setidaknya separuh baris rak (lorong silang memotong semua baris)."""
    semua = []
    for info in info_baris:
        anggota = sorted([k for k in terisi
                          if info["kotak"][1] - 1 <= (k[1] + k[3]) / 2.0 <= info["kotak"][3] + 1],
                         key=lambda k: k[0])
        for k1, k2 in zip(anggota, anggota[1:]):
            if k2[0] - k1[2] >= 900.0:
                semua.append((k1[2], k2[0]))
    butuh = max(2, len(info_baris) // 2)
    hasil = []
    for c0, c1 in semua:
        dukung = sum(1 for d0, d1 in semua
                     if min(c1, d1) - max(c0, d0) >= 600.0)
        if dukung >= butuh:
            lo = max([c0] + [d0 for d0, d1 in semua
                             if min(c1, d1) - max(c0, d0) >= 600.0])
            hi = min([c1] + [d1 for d0, d1 in semua
                             if min(c1, d1) - max(c0, d0) >= 600.0])
            if hi - lo >= 600.0 and (lo, hi) not in hasil:
                hasil.append((lo, hi))
    return hasil


def _belah(x0, x1, potongan_x):
    """Belah interval [x0,x1] pada potongan; kembalikan segmen + bendera pintu.

    Bendera pintu True di ujung yang berbatasan dengan tepi aula / celah
    bersama, False di ujung yang disebabkan tapak kolom.
    """
    segmen = [(x0, x1, True, True)]
    for c0, c1, sebab in sorted(potongan_x):
        baru = []
        for s0, s1, pl, pr in segmen:
            if c1 <= s0 or c0 >= s1:
                baru.append((s0, s1, pl, pr))
                continue
            if c0 > s0:
                baru.append((s0, c0, pl, sebab == "celah"))
            if c1 < s1:
                baru.append((c1, s1, sebab == "celah", pr))
        segmen = baru
    return [s for s in segmen if s[1] - s[0] >= 300.0]


def bandingkan(data_cerna: dict, data_acuan: dict) -> dict:
    """Bandingkan per elemen vs acuan: cocok <= 150 mm (pusat 3D) per jenis."""
    def per_jenis(data):
        out: dict[str, list] = {}
        for e in data["elements"]:
            out.setdefault(e["kind"], []).append(e)
        return out

    def pusat(e):
        return np.array([(e["min"][i] + e["max"][i]) / 2.0 for i in range(3)])

    acuan = per_jenis(data_acuan)
    cerna = per_jenis(data_cerna)
    hasil = {}
    for kind in sorted(set(acuan) | set(cerna)):
        A = acuan.get(kind, [])
        B = cerna.get(kind, [])
        if kind in ("chw_pipe", "cable_tray", "busway"):
            hasil[kind] = {"acuan": len(A), "cerna": len(B),
                           "catatan": "rute GT tidak dibandingkan (bukan latar)"}
            continue
        if not A or not B:
            hasil[kind] = {"acuan": len(A), "cerna": len(B), "cocok": 0,
                           "hilang": [e["name"] for e in A],
                           "lebih": [e["name"] for e in B]}
            continue
        biaya = np.array([[np.linalg.norm(pusat(a) - pusat(b)) for b in B]
                          for a in A])
        ia, ib = linear_sum_assignment(biaya)
        cocok, galat, hilang_idx = 0, [], set(range(len(A)))
        terpakai = set()
        for i, j in zip(ia, ib):
            if biaya[i, j] <= TOLERANSI_MM:
                cocok += 1
                galat.append(float(biaya[i, j]))
                hilang_idx.discard(i)
                terpakai.add(j)
        hasil[kind] = {
            "acuan": len(A), "cerna": len(B), "cocok": cocok,
            "galat_rata_mm": float(np.mean(galat)) if galat else None,
            "galat_maks_mm": float(np.max(galat)) if galat else None,
            "hilang": [A[i]["name"] for i in sorted(hilang_idx)],
            "lebih": [B[j]["name"] for j in range(len(B)) if j not in terpakai],
        }
    return hasil


def tulis_hasil(dir_input, path_cerna, path_acuan=None):
    """Parse + tulis JSON data-cerna; bila acuan diberi, sekalian banding."""
    data, laporan = parse(dir_input)
    Path(path_cerna).parent.mkdir(parents=True, exist_ok=True)
    Path(path_cerna).write_text(json.dumps(data, indent=1), encoding="utf-8")
    if path_acuan is not None:
        acuan = json.loads(Path(path_acuan).read_text())
        laporan["banding"] = bandingkan(data, acuan)
    return data, laporan

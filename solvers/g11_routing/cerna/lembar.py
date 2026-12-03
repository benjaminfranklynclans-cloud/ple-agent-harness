"""Muat lembar PNG + kalibrasi denah dari gambar itu sendiri (mm).

Kalibrasi TIDAK memakai data luar:
1. Persegi/poligon aula dicari dari garis tepi aula pada zona denah lembar
   (profil piksel gelap; bingkai lembar di x<200 / x>1060 disingkirkan).
2. Skala kasar dari batang skala "0 2 4 6 8 m" di kanan denah (rentang
   piksel batang / 8000 mm), disilangkan dengan periode kisi ubin hasil
   autokorelasi profil garis kisi di dalam aula (periode piksel / 600 mm).
3. Dimensi aula dibulatkan ke kelipatan ubin 600 mm terdekat (kisi ubin
   adalah jangkar desain gambar), lalu skala per sumbu dihitung ulang dari
   dimensi bulat itu — jadi galat tepi piksel tidak menjalar ke koordinat.

Konvensi koordinat: asal (0, 0) mm = sudut barat-daya DALAM aula;
x ke timur, y ke utara (piksel y gambar berjalan ke selatan, dibalik).
"""
from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
from PIL import Image
from scipy import ndimage

UBIN_MM = 600.0          # mm, kisi ubin lantai akses (catatan denah A-101)
# Zona denah pada lembar 1600x1100 (piksel): di antara bingkai lembar dan
# blok judul kanan.
ZONA = (200, 1060, 90, 860)   # x0, x1, y0, y1 piksel


def muat(path: str) -> np.ndarray:
    """Muat PNG sebagai array RGB int (tinggi, lebar, 3)."""
    return np.asarray(Image.open(path).convert("RGB")).astype(int)


def gelap(img: np.ndarray, ambang: int = 380) -> np.ndarray:
    """Masker piksel 'gelap' (garis/teks): jumlah kanal < ambang."""
    return img.sum(axis=2) < ambang


def komponen(masker: np.ndarray, luas_min: int = 50):
    """Komponen terhubung -> daftar (luas, (x0, x1, y0, y1)) kotak piksel."""
    lab, _ = ndimage.label(masker)
    out = []
    for i, s in enumerate(ndimage.find_objects(lab), start=1):
        luas = int((lab[s] == i).sum())
        if luas >= luas_min:
            out.append((luas, (s[1].start, s[1].stop, s[0].start, s[0].stop)))
    return out


def gabung_kotak(kotak: list[tuple[int, int, int, int]],
                 celah_maks: int = 6) -> list[tuple[int, int, int, int]]:
    """Gabung kotak piksel yang tumpang-tindih / berjarak <= celah_maks.

    Arsiran jadwal memecah satu elemen menjadi beberapa komponen isian;
    penggabungan kotak adalah cara memulihkannya sebagai satu elemen.
    """
    kotak = list(kotak)
    berubah = True
    while berubah:
        berubah = False
        hasil: list[tuple[int, int, int, int]] = []
        for k in kotak:
            ketemu = None
            for j, h in enumerate(hasil):
                if (k[0] - celah_maks <= h[1] and h[0] - celah_maks <= k[1]
                        and k[2] - celah_maks <= h[3] and h[2] - celah_maks <= k[3]):
                    ketemu = j
                    break
            if ketemu is None:
                hasil.append(k)
            else:
                h = hasil[ketemu]
                hasil[ketemu] = (min(h[0], k[0]), max(h[1], k[1]),
                                 min(h[2], k[2]), max(h[3], k[3]))
                berubah = True
        kotak = hasil
    return sorted(kotak)


def _kandidat_garis(profil: np.ndarray, ambang_rel: float = 0.18,
                     maks: int = 14) -> list[int]:
    """Posisi garis lurus dari profil jumlah piksel gelap (puncak kelompok)."""
    ambang = ambang_rel * float(profil.max())
    grup, mulai = [], None
    for i, v in enumerate(profil):
        if v >= ambang and mulai is None:
            mulai = i
        elif v < ambang and mulai is not None:
            grup.append(int(np.argmax(profil[mulai:i])) + mulai)
            mulai = None
    grup.sort(key=lambda j: -profil[j])
    return sorted(grup[:maks])


def cari_tepi_aula(img: np.ndarray) -> tuple[int, int, int, int]:
    """Kotak piksel (x0, x1, y0, y1) tepi luar aula pada lembar denah.

    Kandidat garis diambil dari profil piksel gelap zona denah, lalu
    persegi pemenang adalah yang KELILING-nya paling gelap (pecahan
    piksel gelap pada keempat rusuk). Uji keliling menolak garis kotak
    catatan/judul yang panjang sendiri-sendiri tetapi tidak menutup
    persegi bersama garis lainnya.
    """
    x0z, x1z, y0z, y1z = ZONA
    g = gelap(img)
    kx = [c + x0z for c in _kandidat_garis(g[y0z:y1z, x0z:x1z].sum(axis=0),
                                           maks=20)]
    ky = [c + y0z for c in _kandidat_garis(g[y0z:y1z, x0z:x1z].sum(axis=1),
                                           maks=20)]
    # jumlah kumulatif piksel gelap (toleransi +-1 px lewat pelebaran masker)
    gv = ndimage.binary_dilation(g, structure=np.ones((1, 3), bool))
    gh = ndimage.binary_dilation(g, structure=np.ones((3, 1), bool))
    kum_v = np.vstack([np.zeros((1, g.shape[1]), int),
                       np.cumsum(gv, axis=0)])          # per kolom
    kum_h = np.hstack([np.zeros((g.shape[0], 1), int),
                       np.cumsum(gh, axis=1)])          # per baris

    def skor_v(cx, ya, yb):
        return (kum_v[yb + 1, cx] - kum_v[ya, cx]) / (yb - ya + 1)

    def skor_h(cy, xa, xb):
        return (kum_h[cy, xb + 1] - kum_h[cy, xa]) / (xb - xa + 1)

    terbaik = None
    for xa in kx:
        for xb in kx:
            if not (280 <= xb - xa <= 820):
                continue
            for ya in ky:
                for yb in ky:
                    if not (240 <= yb - ya <= 760):
                        continue
                    # skor keliling tertimbang panjang rusuk (rusuk panjang
                    # yang setengah gelap — mis. sisi aula bentuk L — tetap
                    # mengalahkan persegi kecil yang kelilingnya penuh)
                    gelap_rusuk = (
                        skor_v(xa, ya, yb) * (yb - ya + 1)
                        + skor_v(xb, ya, yb) * (yb - ya + 1)
                        + skor_h(ya, xa, xb) * (xb - xa + 1)
                        + skor_h(yb, xa, xb) * (xb - xa + 1)
                    )
                    rusuk = gelap_rusuk / (2 * (yb - ya + 1) + 2 * (xb - xa + 1))
                    # kunci gabungan: skor keliling, lalu luas (pada aula
                    # bentuk L, persegi takik bisa menang tipis lawan kotak
                    # pembungkus aula — yang benar adalah pembungkusnya)
                    kunci = (round(rusuk, 2), (xb - xa) * (yb - ya))
                    if terbaik is None or kunci > terbaik[0]:
                        terbaik = (kunci, xa, xb, ya, yb)
    if terbaik is None or terbaik[0][0] < 0.45:
        raise ValueError("tepi aula tidak ditemukan pada lembar")
    return terbaik[1], terbaik[2], terbaik[3], terbaik[4]


def _perluas_tepi(img: np.ndarray, tepi: tuple[int, int, int, int]):
    """Perluas kotak tepi bila ada rusuk aula lanjutan di luar kotak awal.

    Pada aula bentuk L, rusuk timur hanya menutup sebagian tinggi; uji
    keliling awal dapat berhenti di garis takik. Garis gelap panjang
    (>35% rentang tegak lurusnya) tepat di luar kotak adalah rusuk aula
    yang sebenarnya dan kotak diperluas menutupnya.
    """
    x0z, x1z, y0z, y1z = ZONA
    g = gelap(img)
    x0, x1, y0, y1 = tepi
    for _ in range(4):
        berubah = False
        # vertikal di timur/barat kotak, dinilai pada rentang y kotak
        profil = g[y0:y1 + 1, x0z:x1z].sum(axis=0)
        for c in _kandidat_garis(profil, 0.30):
            cx = c + x0z
            if cx < x0 - 8 and profil[c] > 0.35 * (y1 - y0):
                x0, berubah = cx, True
            if cx > x1 + 8 and profil[c] > 0.35 * (y1 - y0):
                x1, berubah = cx, True
        profil = g[y0z:y1z, x0:x1 + 1].sum(axis=1)
        for c in _kandidat_garis(profil, 0.30):
            cy = c + y0z
            if cy < y0 - 8 and profil[c] > 0.35 * (x1 - x0):
                y0, berubah = cy, True
            if cy > y1 + 8 and profil[c] > 0.35 * (x1 - x0):
                y1, berubah = cy, True
        if not berubah:
            break
    return x0, x1, y0, y1


def skala_batang(img: np.ndarray, tepi: tuple[int, int, int, int]) -> float | None:
    """Skala kasar (mm/piksel) dari batang skala 0-8 m di kanan denah.

    Batang = sederet segmen hitam/putih sejajar; dicari sebagai kelompok
    piksel gelap rapat pada pita di kanan tepi aula. Mengembalikan None
    bila tidak ditemukan (pemanggil memakai jangkar kisi ubin).
    """
    x1 = tepi[1]
    x0c, x1c = x1 + 30, min(img.shape[1] - 60, x1 + 300)
    y0c, y1c = max(0, tepi[2] - 40), tepi[2] + 160
    g = gelap(img[y0c:y1c, x0c:x1c], 300)
    if g.sum() < 200:
        return None
    profil = g.sum(axis=1)
    baris = int(np.argmax(profil))
    deret = g[baris]
    isi = np.where(deret)[0]
    if len(isi) < 40:
        return None
    # rentang batang: dari piksel gelap pertama ke tepi kanan segmen terakhir
    # (segmen putih terakhir dibatasi garis tepi tipis) — ambil kelompok
    # piksel bukan-putih pada baris tengah batang.
    pita = img[y0c + baris - 3:y0c + baris + 4, x0c:x1c]
    bukan_putih = (pita.sum(axis=2) < 720).any(axis=0)
    isi2 = np.where(bukan_putih)[0]
    if len(isi2) < 40:
        return None
    lebar_px = isi2.max() - isi2.min()
    if lebar_px <= 0:
        return None
    return 8000.0 / lebar_px


def periode_ubin_px(img: np.ndarray, tepi: tuple[int, int, int, int]) -> float | None:
    """Periode kisi ubin (piksel) dari puncak FFT profil garis kisi aula.

    Garis kisi berwarna khas (216,220,225); profil kolom + barisnya
    periodik ketat dengan periode = 600 mm dalam piksel. FFT memberi
    taksiran sub-piksel sehingga pembulatan dimensi ke kelipatan ubin
    tidak salah sel.
    """
    x0, x1, y0, y1 = tepi
    sub = img[y0 + 8:y1 - 8, x0 + 8:x1 - 8]
    kisi = (np.abs(sub - np.array([216, 220, 225])).sum(axis=2) < 36)
    taksiran = []
    for profil in (kisi.sum(axis=0), kisi.sum(axis=1)):
        p = profil.astype(float)
        p -= p.mean()
        if len(p) < 64 or not np.any(p):
            continue
        spek = np.abs(np.fft.rfft(p * np.hanning(len(p))))
        freq = np.fft.rfftfreq(len(p))
        # periode 4..40 piksel -> frekuensi 1/40 .. 1/4 per piksel
        sah = (freq >= 1 / 40) & (freq <= 1 / 4)
        if not sah.any():
            continue
        k = int(np.argmax(np.where(sah, spek, 0)))
        if freq[k] > 0:
            taksiran.append(1.0 / freq[k])
    return float(np.median(taksiran)) if taksiran else None


@dataclass
class Kalibrasi:
    """Kalibrasi satu lembar denah: piksel <-> mm aula."""

    tepi_px: tuple[int, int, int, int]        # x0, x1, y0(utara), y1(selatan)
    lebar_mm: float                            # mm, kelipatan ubin 600
    tinggi_mm: float                           # mm, kelipatan ubin 600
    skala_kasar_mm_per_px: float = 0.0
    sumber_skala: str = ""

    @property
    def sx(self) -> float:
        """mm per piksel sumbu x (dari dimensi aula terbulatkan ke ubin)."""
        return self.lebar_mm / (self.tepi_px[1] - self.tepi_px[0])

    @property
    def sy(self) -> float:
        return self.tinggi_mm / (self.tepi_px[3] - self.tepi_px[2])

    def x_mm(self, px: float) -> float:
        return (px - self.tepi_px[0]) * self.sx

    def y_mm(self, py: float) -> float:
        """Piksel y (ke selatan) -> mm dari dinding selatan."""
        return (self.tepi_px[3] - py) * self.sy

    def kotak_mm(self, k: tuple[int, int, int, int], margin_px: float = 0.0):
        """Kotak piksel (x0,x1,y0,y1) -> (minx, miny, maxx, maxy) mm."""
        return (
            self.x_mm(k[0] - margin_px),
            self.y_mm(k[3] + margin_px),
            self.x_mm(k[1] + margin_px),
            self.y_mm(k[2] - margin_px),
        )


def hitung_ubin(img: np.ndarray, tepi: tuple[int, int, int, int]):
    """Hitung jumlah ubin (nx, ny) dari garis kisi di tepi dalam aula.

    Garis kisi ubin 600 mm digambar di seluruh aula; menghitung garis pada
    setrip dekat tepi selatan (untuk garis vertikal) dan tepi barat (untuk
    garis horizontal) memberi jumlah ubin EXACT — tanpa taksiran periode.
    Mengembalikan (nx, ny) atau None bila hitungan tak meyakinkan.
    """
    from scipy.signal import find_peaks
    x0, x1, y0, y1 = tepi
    kisi = (np.abs(img - np.array([216, 220, 225])).sum(axis=2) < 36)

    def calon_hitung(profil):
        """Calon jumlah ubin dari satu profil garis kisi.

        Puncak profil = garis kisi DALAM (tepi aula sendiri adalah garis
        batas, bukan garis kisi berwarna), jadi jumlah ubin = puncak + 1.
        Calon cadangan dari spasi antar-puncak disertakan untuk dipilih
        berpasangan antar-sumbu.
        """
        p = profil.astype(float)
        puncak, _ = find_peaks(p, distance=4, prominence=max(2.0, 0.25 * p.max()))
        if len(puncak) < 5:
            return set()
        calon = {len(puncak) + 1, len(puncak)}
        spasi = np.diff(puncak)
        spasi = spasi[(spasi >= 9) & (spasi <= 24)]
        if len(spasi) >= 4:
            calon.add(int(round((puncak[-1] - puncak[0]) / np.median(spasi))) + 2)
        return calon

    bawah = kisi[max(y0, y1 - 26):y1 - 2, x0 + 4:x1 - 4].sum(axis=0)
    atas = kisi[y0 + 2:min(y1, y0 + 26), x0 + 4:x1 - 4].sum(axis=0)
    kiri = kisi[y0 + 4:y1 - 4, x0 + 2:min(x1, x0 + 26)].sum(axis=1)
    kanan = kisi[y0 + 4:y1 - 4, max(x0, x1 - 26):x1 - 2].sum(axis=1)
    calon_x = calon_hitung(bawah) | calon_hitung(atas)
    calon_y = calon_hitung(kiri) | calon_hitung(kanan)
    if not calon_x or not calon_y:
        return None
    # pilih pasangan yang skala tersiratnya paling cocok antar-sumbu
    best = None
    for nx in calon_x:
        for ny in calon_y:
            beda = abs(nx / (x1 - x0) - ny / (y1 - y0))
            if best is None or beda < best[0]:
                best = (beda, nx, ny)
    if best is None or best[0] > 0.004:
        return None
    return best[1], best[2]


def kalibrasi_denah(img: np.ndarray) -> Kalibrasi:
    """Kalibrasi penuh satu lembar denah dari gambarnya sendiri."""
    tepi = cari_tepi_aula(img)
    hitung = hitung_ubin(img, tepi)
    batang = skala_batang(img, tepi)
    if hitung is not None:
        nx, ny = hitung
        kasar = (nx * UBIN_MM / (tepi[1] - tepi[0])
                 + ny * UBIN_MM / (tepi[3] - tepi[2])) / 2.0
        sumber = f"hitungan garis kisi ubin ({nx} x {ny} ubin)"
        if batang is not None:
            sumber += f"; batang skala cek-silang {batang:.2f} mm/px"
        return Kalibrasi(tepi_px=tepi, lebar_mm=float(nx * UBIN_MM),
                         tinggi_mm=float(ny * UBIN_MM),
                         skala_kasar_mm_per_px=float(kasar), sumber_skala=sumber)
    per = periode_ubin_px(img, tepi)
    if per is None:
        if batang is None:
            raise ValueError("skala tidak dapat dikalibrasi (batang & kisi gagal)")
        kasar, sumber = batang, "batang skala 0-8 m"
    else:
        kasar = UBIN_MM / per
        sumber = "periode kisi ubin 600 mm (FFT)"
        if batang is not None:
            sumber += f"; batang skala cek-silang {batang:.2f} mm/px"
    lebar = round((tepi[1] - tepi[0]) * kasar / UBIN_MM) * UBIN_MM
    tinggi = round((tepi[3] - tepi[2]) * kasar / UBIN_MM) * UBIN_MM
    return Kalibrasi(tepi_px=tepi, lebar_mm=float(lebar), tinggi_mm=float(tinggi),
                     skala_kasar_mm_per_px=float(kasar), sumber_skala=sumber)


def poligon_dari_kisi(img: np.ndarray, kal: Kalibrasi) -> list[list[float]]:
    """Poligon aula (mm) dari sel kisi ubin yang terisi interior aula.

    Interior aula berwarna latar kisi (bukan putih bersih). Tiap sel ubin
    600x600 mm dinyatakan di dalam bila >25% pikselnya bukan putih bersih.
    Poligon ditelusuri dari tepi sel-sel itu (loncatan L pada tugas offset
    tertangkap karena sel takik memang putih).
    """
    x0, x1, y0, y1 = kal.tepi_px
    nx = int(round(kal.lebar_mm / UBIN_MM))
    ny = int(round(kal.tinggi_mm / UBIN_MM))
    sub = img[y0:y1, x0:x1]
    # sel di dalam aula bila garis kisi ubin hadir di dalamnya (kisi hanya
    # digambar di dalam aula; daerah takik pada aula bentuk L putih polos)
    kisi = (np.abs(sub - np.array([216, 220, 225])).sum(axis=2) < 36)
    bukan_putih = sub.sum(axis=2) < 745
    sel = np.zeros((ny, nx), dtype=bool)
    h, w = kisi.shape
    for j in range(ny):                     # j dari selatan
        r0 = int((ny - 1 - j) * h / ny)
        r1 = int((ny - j) * h / ny)
        for i in range(nx):
            c0 = int(i * w / nx)
            c1 = int((i + 1) * w / nx)
            sel[j, i] = (kisi[r0:r1, c0:c1].mean() > 0.02
                         or bukan_putih[r0:r1, c0:c1].mean() > 0.6)
    return _poligon_tangga_kolom(sel)


def _poligon_tangga_kolom(sel: np.ndarray) -> list[list[float]]:
    """Poligon dari profil kolom sel: tiap kolom ubin utuh dari selatan.

    Aula tugas (termasuk bentuk L) monoton per kolom: kolom ubin ke-i
    terisi dari y=0 sampai ketinggian tangga t_i. Poligon = garis tangga
    ketinggian itu dari timur kembali ke barat, ditutup lewat selatan.
    """
    ny, nx = sel.shape
    mentah = []
    for i in range(nx):
        terisi = np.where(sel[:, i])[0]
        mentah.append(int(terisi.max()) + 1 if len(terisi) else 0)
    # kolom tepi (garis batas aula sendiri) tidak andal: samakan tetangga
    if nx >= 3:
        mentah[0] = mentah[1]
        mentah[-1] = mentah[-2]
    # jepret dua tingkat: tingkat barat (median 5 kolom terbarat) dan
    # tingkat timur (median 5 kolom tertimur, = takik pada aula L);
    # tiap kolom dijatuhkan ke tingkat terdekat — menekan derau sel
    barat = int(np.median(mentah[:5]))
    timur = int(np.median(mentah[-5:]))
    if barat == timur:
        tops = [barat] * nx
    else:
        tengah = (barat + timur) / 2.0
        tops = [barat if t > tengah else timur for t in mentah]
        # saring lonjakan satu kolom (sel tepi yang salah baca): mayoritas
        # dari tiga kolom bertetangga menentukan tingkat kolom tengah
        tops = [sorted(tops[max(0, i - 1):i + 2])[len(tops[max(0, i - 1):i + 2]) // 2]
                for i in range(nx)]
    simpul = [[0.0, 0.0], [nx * UBIN_MM, 0.0]]
    # naik di tepi timur sampai tangga kolom terakhir, lalu ke barat
    simpul.append([nx * UBIN_MM, tops[-1] * UBIN_MM])
    for i in range(nx - 2, -1, -1):
        if tops[i] != tops[i + 1]:
            simpul.append([(i + 1) * UBIN_MM, tops[i + 1] * UBIN_MM])
            simpul.append([(i + 1) * UBIN_MM, tops[i] * UBIN_MM])
    simpul.append([0.0, tops[0] * UBIN_MM])
    # buang simpul kolinear berurutan
    bersih = [simpul[0]]
    for p in simpul[1:]:
        if p != bersih[-1]:
            bersih.append(p)
    return bersih

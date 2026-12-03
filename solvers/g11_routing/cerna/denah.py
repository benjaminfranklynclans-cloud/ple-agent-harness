"""Ekstrak elemen denah dari lembar PNG (semua besaran mm).

Metode: segmentasi warna isian khas legenda tiap lembar + komponen
terhubung (scipy.ndimage). Tiap lembar punya warna isian sendiri:

- F-101: kabinet isian (245,247,249) — tiap kabinet satu komponen sesudah
  penutupan vertikal menjembatani garis kisi horizontal; kolom isian navy
  (30,42,58); kepala sprinkler merah (lingkaran plafon + titik padat
  di lorong).
- M-101: CRAH arsir silang hijau tua (29,76,64) — dilasi 2 px menyatukan
  arsir menjadi satu komponen per unit.
- E-101: PDU isian cokelat muda (246,221,196) + arsir cokelat (122,74,23).

Kotak piksel diubah ke mm lewat :class:`lembar.Kalibrasi` lembar itu
sendiri, lalu tepi elemen dirapikan ke kisi 50 mm (elemen gambar memang
digambar pada kelipatan rapi; perapian menekan galat tepi piksel).
"""
from __future__ import annotations

import numpy as np
from scipy import ndimage

from . import lembar
from .lembar import Kalibrasi

WARNA_KABINET = np.array([245, 247, 249])
WARNA_TAN_PDU = np.array([246, 221, 196])


def _dekat(img: np.ndarray, warna: np.ndarray, tol: int) -> np.ndarray:
    return np.abs(img - warna).sum(axis=2) < tol


def _di_dalam(kotak, tepi, longgar=4):
    x0, x1, y0, y1 = kotak
    return (x0 >= tepi[0] - longgar and x1 <= tepi[1] + longgar
            and y0 >= tepi[2] - longgar and y1 <= tepi[3] + longgar)


def _rapikan(v: float, langkah: float = 50.0) -> float:
    """Rapikan koordinat mm ke kisi langkah (bawaan 50 mm)."""
    return round(v / langkah) * langkah


def _kotak_elemen(kal: Kalibrasi, k, margin_px: float = 0.0):
    x0, y0, x1, y1 = kal.kotak_mm(k, margin_px)
    return [_rapikan(x0), _rapikan(y0), _rapikan(x1), _rapikan(y1)]


def ekstrak_kolom(img: np.ndarray, kal: Kalibrasi):
    """Kolom struktur dari F-101: isian navy gelap khas legenda."""
    navy = (img[:, :, 2] > img[:, :, 0] + 12) & (img[:, :, 0] < 80) & (img[:, :, 2] < 110)
    out = []
    for _luas, k in lembar.komponen(navy, 30):
        if _di_dalam(k, kal.tepi_px) and 8 <= k[1] - k[0] <= 26 and 8 <= k[3] - k[2] <= 26:
            out.append(_kotak_elemen(kal, k, margin_px=1.0))
    return out


def ekstrak_rak(img: np.ndarray, kal: Kalibrasi):
    """Kabinet rak dari F-101: isian kabinet, penutupan vertikal (5,1)."""
    # toleransi ketat: warna latar ubin (242,243,244) membentuk halo
    # +-2 px di sekeliling kabinet dan tidak boleh ikut terbaca sebagai
    # badan kabinet (menggelembungkan tapak +-100 mm)
    isi = _dekat(img, WARNA_KABINET, 10)
    tertutup = ndimage.binary_closing(isi, structure=np.ones((5, 1), bool))
    out = []
    for _luas, k in lembar.komponen(tertutup, 150):
        if (_di_dalam(k, kal.tepi_px) and 8 <= k[1] - k[0] <= 32
                and 22 <= k[3] - k[2] <= 50):
            out.append(_kotak_elemen(kal, k, margin_px=0.5))
    # komponen isian sudah utuh per kabinet; penggabungan hanya membuang
    # duplikat persis (kotak yang sama dari pecahan arsir yang menyatu)
    unik = []
    for k in out:
        if k not in unik:
            unik.append(k)
    return unik


def _gabung_tumpang(kotak_mm: list):
    """Gabung kotak mm yang TUMPANG-TINDIH berluasan > 0 (pecahan label).

    Kabinet yang bersebelahan hanya bersentuhan di tepi (luasan tumpang
    nol) dan TIDAK boleh digabung — baris rak memang rapat.
    """
    kotak = [tuple(k) for k in kotak_mm]
    berubah = True
    while berubah:
        berubah = False
        hasil = []
        for k in kotak:
            ketemu = None
            for j, h in enumerate(hasil):
                if (min(k[2], h[2]) - max(k[0], h[0]) > 0
                        and min(k[3], h[3]) - max(k[1], h[1]) > 0):
                    ketemu = j
                    break
            if ketemu is None:
                hasil.append(k)
            else:
                h = hasil[ketemu]
                hasil[ketemu] = (min(h[0], k[0]), min(h[1], k[1]),
                                 max(h[2], k[2]), max(h[3], k[3]))
                berubah = True
        kotak = hasil
    return [list(k) for k in sorted(kotak)]


def ekstrak_crah(img: np.ndarray, kal: Kalibrasi):
    """CRAH dari M-101: arsir hijau tua, dilasi menyatukan arsir silang."""
    hijau_tua = ((img[:, :, 0] < 70) & (img[:, :, 1] > 50) & (img[:, :, 1] < 110)
                 & (img[:, :, 2] > 40) & (img[:, :, 2] < 100))
    lebar = ndimage.binary_dilation(hijau_tua, iterations=2)
    mentah = []
    for _luas, k in lembar.komponen(lebar, 200):
        if _di_dalam(k, kal.tepi_px) and k[1] - k[0] >= 12 and k[3] - k[2] >= 12:
            mentah.append(k)
    mentah = lembar.gabung_kotak(mentah, celah_maks=6)
    out = []
    for k in mentah:
        # pangkas persentil koordinat piksel arsir ASLI di dalam kotak:
        # teks label CRAH berwarna hijau tua sama dan menempel di sebagian
        # unit — persentil 1/99 membuang ekor teks tanpa menggeser badan
        ys, xs = np.where(hijau_tua[k[2]:k[3], k[0]:k[1]])
        if len(xs) < 50:
            continue
        x0p = k[0] + float(np.percentile(xs, 1))
        x1p = k[0] + float(np.percentile(xs, 99)) + 1.0
        y0p = k[2] + float(np.percentile(ys, 1))
        y1p = k[2] + float(np.percentile(ys, 99)) + 1.0
        # snap ke-DALAM ke kisi 50 mm: CRAH rapat dengan bay tetangga,
        # pembulatan keluar pasti menabrak kabinet sebelah
        x0 = np.ceil(kal.x_mm(x0p) / 50.0) * 50.0
        x1 = np.floor(kal.x_mm(x1p) / 50.0) * 50.0
        y0 = np.ceil(kal.y_mm(y1p) / 50.0) * 50.0
        y1 = np.floor(kal.y_mm(y0p) / 50.0) * 50.0
        out.append([float(x0), float(y0), float(x1), float(y1)])
    return out


def ekstrak_pdu(img: np.ndarray, kal: Kalibrasi):
    """PDU dari E-101: isian cokelat muda; pecahan arsir digabung."""
    tan = _dekat(img, WARNA_TAN_PDU, 25)
    mentah = []
    for _luas, k in lembar.komponen(tan, 60):
        if (_di_dalam(k, kal.tepi_px) and 10 <= k[1] - k[0] <= 30
                and 10 <= k[3] - k[2] <= 30):
            mentah.append(k)
    mentah = lembar.gabung_kotak(mentah, celah_maks=5)
    return [_kotak_elemen(kal, k, margin_px=1.0) for k in mentah]


def ekstrak_sprinkler(img: np.ndarray, kal: Kalibrasi):
    """Kepala sprinkler dari F-101: piksel merah, dilasi 1 px.

    Mengembalikan daftar (x_mm, y_mm, soliditas): kepala plafon digambar
    lingkaran garis (soliditas rendah ~0,35), kepala di-lorong titik
    padat (soliditas ~0,78) — soliditas adalah pembeda jenisnya.
    Ukuran & elevasi diputuskan di rakit.
    """
    merah = (img[:, :, 0] > 150) & (img[:, :, 1] < 110) & (img[:, :, 2] < 110)
    lebar = ndimage.binary_dilation(merah, iterations=1)
    lab, _ = ndimage.label(lebar)
    out = []
    for i, s in enumerate(ndimage.find_objects(lab), start=1):
        k = (s[1].start, s[1].stop, s[0].start, s[0].stop)
        luas = int((lab[s] == i).sum())
        if luas < 12:
            continue
        if (_di_dalam(k, kal.tepi_px, longgar=6) and k[1] - k[0] <= 18
                and k[3] - k[2] <= 18):
            cx = (k[0] + k[1]) / 2.0
            cy = (k[2] + k[3]) / 2.0
            # soliditas diukur pada masker ASLI (bukan hasil dilasi):
            # kepala plafon = lingkaran + salib tipis (kepadatan merah
            # jendela 5x5 ~0,48); kepala di-lorong = cakram padat (~1,0)
            cyp, cxp = int(round(cy)), int(round(cx))
            jendela = merah[max(0, cyp - 2):cyp + 3, max(0, cxp - 2):cxp + 3]
            solid = 1.0 if jendela.size and jendela.mean() > 0.75 else 0.0
            out.append((kal.x_mm(cx), kal.y_mm(cy), solid))
    return out


def ekstrak_titik_masuk(img: np.ndarray, kal: Kalibrasi):
    """Titik masuk layanan: lingkaran kuning di dinding barat (M/E-101).

    Lingkaran penanda digambar tepat di luar dinding barat; pusatnya
    diproyeksikan ke x=0 mm, y dibaca dari pusat pikselnya.
    """
    kuning = ((img[:, :, 0] > 240) & (img[:, :, 1] > 225)
              & (img[:, :, 2] > 160) & (img[:, :, 2] < 225)
              & (img[:, :, 0] - img[:, :, 2] > 40))
    x0, _x1, y0, y1 = kal.tepi_px
    for _luas, k in lembar.komponen(kuning, 40):
        cx = (k[0] + k[1]) / 2.0
        cy = (k[2] + k[3]) / 2.0
        if cx < x0 and y0 - 30 <= cy <= y1 + 30:
            return (0.0, kal.y_mm(cy))
    return None


def garis_depan_rak(img: np.ndarray, kal: Kalibrasi, kotak: list) -> str:
    """Sisi muka (facing) satu baris rak dari garis tebal muka kabinet.

    Catatan A-101 butir 4: garis berat pada baris kabinet adalah muka
    depan. Untuk kotak baris (gabungan rak sebaris), hitung kepadatan
    piksel gelap pada setrip 3 px tepat di dalam tepi utara vs selatan
    sepanjang rentang x baris; sisi lebih berat = sisi muka.
    """
    x0p = int(round(kal.tepi_px[0] + kotak[0] / kal.sx))
    x1p = int(round(kal.tepi_px[0] + kotak[2] / kal.sx))
    y_utara = int(round(kal.tepi_px[3] - kotak[3] / kal.sy))   # piksel tepi utara
    y_selatan = int(round(kal.tepi_px[3] - kotak[1] / kal.sy))
    g = lembar.gelap(img, 460)
    utara = g[y_utara:y_utara + 3, x0p:x1p].sum()
    selatan = g[y_selatan - 2:y_selatan + 1, x0p:x1p].sum()
    return "NORTH" if utara >= selatan else "SOUTH"

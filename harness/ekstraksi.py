"""Ekstraksi terkurung model + penerimaan deterministik.

Pola (tambang Kaggle 8 Des 2026): pekerjaan model pada tugas gambar/revisi
DIBATASI menjadi ekstraksi struktur tertutup yang bisa diperiksa mesin —
daftar tepi graf callout dan satu PRIMARY_VIEW per komentar, dipilih dari
himpunan kandidat yang sah. Semua hitungan sesudahnya (closure transitif,
register, optimizer) dikerjakan kode deterministik, dan ekstraksi model
DITOLAK bila melanggar aturan penerimaan di modul ini:

1. Setiap ujung tepi (lembar, view) wajib ada di indeks view yang sah.
2. Tepi tidak boleh menunjuk dirinya sendiri.
3. Setiap komentar wajib punya TEPAT SATU primary view, dan view itu wajib
   ada di indeks; komentar asing di luar daftar ditolak.
4. Closure dihitung ulang oleh kode dari tepi yang lolos — angka model
   tentang lembar terdampak tidak pernah dipercaya langsung.

Bukti asal pola: tugas eor-review-corrections — lapisan teks PDF gambar
hanya memuat blok judul (terukur 1.019–1.373 karakter/lembar, 8 lembar
sampel BP-2), gelembung callout adalah vektor tanpa lapisan teks, jadi
ekstraksi tepi memang jatah model; mesin closure-nya sendiri sudah
deterministik (solvers/g2_eor/graf.py) dan modul ini menyamai hasilnya
(diuji setara pada graf acak berbenih di solvers/tests/).
"""
from __future__ import annotations

View = tuple[str, str]
Tepi = tuple[View, View]


def validasi_tepi(tepi: list[Tepi], indeks_view: set[View]) -> list[str]:
    """Galat penerimaan untuk daftar tepi; kosong = lolos."""
    galat: list[str] = []
    for s, t in tepi:
        if s == t:
            galat.append(f"tepi menunjuk diri sendiri: {s}")
        if s not in indeks_view:
            galat.append(f"ujung sumber di luar indeks: {s}")
        if t not in indeks_view:
            galat.append(f"ujung tujuan di luar indeks: {t}")
    return galat


def validasi_primary_view(
    pilihan: dict[str, View],
    komentar_sah: set[str],
    indeks_view: set[View],
) -> list[str]:
    """Galat penerimaan untuk peta komentar -> primary view; kosong = lolos."""
    galat: list[str] = []
    for kid in sorted(komentar_sah - set(pilihan)):
        galat.append(f"komentar tanpa primary view: {kid}")
    for kid in sorted(set(pilihan) - komentar_sah):
        galat.append(f"komentar asing di luar daftar: {kid}")
    for kid, view in pilihan.items():
        if view not in indeks_view:
            galat.append(f"primary view {kid} di luar indeks: {view}")
    return galat


def closure_terdampak(view_berubah: set[View], tepi: list[Tepi]) -> set[str]:
    """Lembar pemilik view yang merujuk (transitif) ke view berubah.

    Algoritma titik-tetap yang sama dengan solvers/g2_eor/graf.py —
    kesetaraannya diuji otomatis pada graf acak berbenih.
    """
    berubah: set[View] = set(view_berubah)
    while True:
        baru = {s for s, t in tepi if t in berubah and s not in berubah}
        if not baru:
            break
        berubah |= baru
    asal = {s for s, _ in view_berubah}
    return {s for s, _ in berubah} - asal


def terima_ekstraksi(
    tepi: list[Tepi],
    pilihan_primary: dict[str, View],
    komentar_sah: set[str],
    indeks_view: set[View],
    view_berubah: set[View],
) -> dict:
    """Satu gerbang penerimaan: validasi + closure hitung-ulang.

    Mengembalikan {"ok": bool, "galat": [...], "lembar_terdampak": [...]}.
    Bila ada galat, lembar_terdampak kosong — hasil tidak boleh dipakai.
    """
    galat = validasi_tepi(tepi, indeks_view) + validasi_primary_view(
        pilihan_primary, komentar_sah, indeks_view
    )
    if galat:
        return {"ok": False, "galat": galat, "lembar_terdampak": []}
    return {
        "ok": True,
        "galat": [],
        "lembar_terdampak": sorted(closure_terdampak(view_berubah, tepi)),
    }

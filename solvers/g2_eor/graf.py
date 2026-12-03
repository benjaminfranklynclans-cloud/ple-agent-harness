"""Graf callout antar-lembar dan closure transitif lembar terdampak.

Tepi graf berbentuk ((lembar_sumber, view_sumber), (lembar_tujuan, view_tujuan)):
lembar sumber memuat callout yang merujuk view pada lembar tujuan. Bila sebuah
view berubah, setiap view yang merujuknya (langsung atau transitif) ikut
berubah, dan lembar pemilik view-view itu wajib terbit ulang. Bubble callout
digambar di lembar — ekstraksi tepinya dari geometri PDF adalah pekerjaan
penerjemahan (jatah model); mesin ini menerima daftar tepi sebagai masukan
dan mengerjakan closure-nya secara deterministik.
"""
from __future__ import annotations

View = tuple[str, str]
Tepi = tuple[View, View]


def closure_terdampak(
    view_berubah: set[View],
    tepi: list[Tepi],
) -> set[str]:
    """Lembar yang view-nya merujuk (transitif) salah satu view berubah.

    Pengulangan titik-tetap pada graf terbalik: mulai dari himpunan view
    berubah, tambahkan semua view sumber yang menunjuk ke view yang sudah
    berubah, sampai tidak ada tambahan. Hasilnya himpunan LEMBAR pemilik
    view sumber itu (lembar asal view berubah sendiri tidak termasuk —
    pemanggil menggabungkannya dari daftar lembar berubah).
    """
    berubah: set[View] = set(view_berubah)
    while True:
        baru = {s for s, t in tepi if t in berubah and s not in berubah}
        if not baru:
            break
        berubah |= baru
    asal = {s for s, _ in view_berubah}
    return {s for s, _ in berubah} - asal

"""Tabel NEC sebagai DATA LURING tulis-sendiri — REFERENSI, bukan patokan grader.

Sumber: NFPA 70 (National Electrical Code) edisi 2023 (edisi yang diadopsi proyek ini
menurut truth.json codes_of_record), Tabel 310.16 (ampacity konduktor 0-2000 V, Ta 30 C,
maks 3 CCC dalam raceway/kabel/tanah), Tabel 310.15(B)(1) koreksi suhu, Tabel
310.15(C)(1) penyesuaian CCC, dan Tabel 250.122 (EGC tembaga). Nilai di bawah adalah
nilai baku yang tercetak pada tabel-tabel tersebut untuk ukuran yang dipakai proyek.

PERINGATAN PENILAIAN: grader tugas ini TIDAK memakai tabel NEC ini — ia memakai model
proyek nm_model.base_ampacity_table() dan faktor model proyek (group_adjustment =
sqrt(3/N), bukan persentase NEC). Modul ini ada agar penyelesai punya data NEC luring
untuk pemeriksaan kewajaran & register kepatuhan; jangan ganti angka model proyek
dengan angka tabel ini.
"""
from __future__ import annotations

# Tabel 310.16 NFPA 70-2023: (60C, 75C, 90C) ampere. CU: kolom Cu; AL: kolom Al.
NEC_310_16 = {
    # size: {"CU": (60,75,90), "AL": (60,75,90)}
    "12": {"CU": (20, 20, 20), "AL": (15, 15, 15)},
    "10": {"CU": (30, 35, 40), "AL": (25, 30, 35)},
    "8": {"CU": (40, 50, 55), "AL": (35, 40, 45)},
    "6": {"CU": (55, 65, 75), "AL": (40, 50, 55)},
    "4": {"CU": (70, 85, 95), "AL": (55, 65, 75)},
    "3": {"CU": (85, 100, 115), "AL": (65, 75, 85)},
    "2": {"CU": (95, 115, 130), "AL": (75, 90, 100)},
    "1": {"CU": (110, 130, 145), "AL": (85, 100, 115)},
    "1/0": {"CU": (125, 150, 170), "AL": (100, 120, 135)},
    "2/0": {"CU": (145, 175, 195), "AL": (115, 135, 150)},
    "3/0": {"CU": (165, 200, 225), "AL": (130, 155, 175)},
    "4/0": {"CU": (195, 230, 260), "AL": (150, 180, 205)},
    "250 kcmil": {"CU": (215, 255, 290), "AL": (170, 205, 230)},
    "300 kcmil": {"CU": (240, 285, 320), "AL": (190, 230, 255)},
    "350 kcmil": {"CU": (260, 310, 350), "AL": (210, 250, 280)},
    "400 kcmil": {"CU": (280, 335, 380), "AL": (225, 270, 305)},
    "500 kcmil": {"CU": (320, 380, 430), "AL": (260, 310, 350)},
    "600 kcmil": {"CU": (350, 420, 475), "AL": (285, 340, 385)},
    "750 kcmil": {"CU": (400, 475, 535), "AL": (320, 385, 435)},
}

# Tabel 310.15(C)(1) NFPA 70-2023: faktor penyesuaian jumlah CCC.
NEC_GROUP_ADJUSTMENT = [(3, 1.00), (6, 0.80), (9, 0.70), (20, 0.50), (30, 0.45),
                        (40, 0.40), (10**9, 0.35)]


def nec_group_factor(n_ccc: int) -> float:
    """Faktor NEC 310.15(C)(1) untuk n_ccc (referensi saja; grader memakai sqrt(3/N))."""
    for lim, f in NEC_GROUP_ADJUSTMENT:
        if n_ccc <= lim:
            return f
    return 0.35


# Tabel 250.122 NFPA 70-2023 (EGC tembaga) — sama dengan data cek grader di rules.py
# untuk rating <=1600 A yang ada di proyek ini.
NEC_EGC_CU_250_122 = [(15, "14"), (20, "12"), (60, "10"), (100, "8"), (200, "6"),
                      (300, "4"), (400, "3"), (500, "2"), (600, "1"), (800, "1/0"),
                      (1000, "2/0"), (1200, "3/0"), (1600, "4/0"), (2000, "250 kcmil")]

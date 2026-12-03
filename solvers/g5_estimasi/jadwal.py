"""Jadwal harga terbit (CC Uniform Unit Cost Schedule, eff. 01/01/2026).

Harga disalin persis dari CC_Unit_Cost_Schedule.pdf. Aturan harga dari
instruction tugas + jadwal:
- Harga mengikuti jadwal terbit; bila jadwal menulis "Actual", nilai yang
  sudah dibawa di estimasi BERDIRI (item 2.45: 'Actual, >= $18,000' -> nilai
  bawaan estimasi $28,000 tetap, tidak diganti angka minimum).
- Item 2.36: manhole 60", kedalaman <= 10 ft, $8,750.00/EA.
- Item 2.38: kedalaman manhole tambahan melampaui jadwal, $685.00/VF.
- Section 11 + Addendum No. 1 (eff. 03/01/2026): tunjangan mobilisasi/bond/
  asuransi $350,000 dan kontingensi $150,000 adalah lump sum yang disepakati
  (11.05) menggantikan persentase bawaan 11.01/11.03; item 11.02 (design,
  survey, inspection 8%) ditanggung pemilik di luar estimasi bond (11.06),
  jadi TIDAK diterapkan ke subtotal konstruksi.
- Sec. 12.02: angka bond akhir dibulatkan ke atas ke $1.000 berikutnya.
"""
from __future__ import annotations

from decimal import Decimal

from .uang import D

# item -> (deskripsi, satuan, harga satuan Decimal atau "ACTUAL")
JADWAL_SEKSI2 = {
    "2.03": ("30-inch RCP, Class III, in trench, complete in place", "LF", D("138.00")),
    "2.04": ("36-inch RCP, Class III, in trench, complete in place", "LF", D("172.00")),
    "2.06": ("48-inch RCP, Class III, in trench, complete in place", "LF", D("258.00")),
    "2.08": ("60-inch RCP, Class III, in trench, complete in place", "LF", D("372.00")),
    "2.30": ("Catch basin, Type A, standard curb inlet, depth <= 6 ft", "EA", D("4850.00")),
    "2.34": ("Drop inlet, area drain", "EA", D("3900.00")),
    "2.35": ("Storm drain manhole, 48-inch dia., depth <= 8 ft", "EA", D("6400.00")),
    "2.36": ("Storm drain manhole, 60-inch dia., depth <= 10 ft", "EA", D("8750.00")),
    "2.38": ("Storm drain manhole additional depth beyond schedule", "VF", D("685.00")),
    "2.39": ("Junction structure, cast-in-place, sized per plan", "CY", D("1150.00")),
    "2.40": ("Headwall, cast-in-place, up to 48-inch pipe", "EA", D("5400.00")),
    "2.42": ("Riprap, D50 = 12 inches, on filter fabric", "SY", D("86.00")),
    "2.44": ("Detention basin excavation, unclassified material", "CY", D("9.75")),
    "2.45": ("Detention basin outlet structure, per plan", "LS", "ACTUAL"),
    "2.46": ("Detention basin fencing, 6-ft chain link with 3-strand barbed", "LF", D("34.00")),
    "2.47": ("Access ramp, 4-inch AC over 6-inch aggregate base", "SY", D("32.00")),
    "2.99": (None, "LS", None),  # allowance di estimasi, bukan baris jadwal terbit
}

# Tunjangan lump sum yang disepakati (Addendum 11.05), sesuai baris Section 9
# berkas estimasi: 11.01 mobilisasi/bonds/insurance + 11.03 kontingensi.
TUNJANGAN_LUMP_SUM = {
    "11.01": D("350000"),
    "11.03": D("150000"),
}

# Persentase bawaan Section 11 yang TIDAK dipakai (diganti lump sum / owner-
# carried) — dicatat eksplisit agar tidak ada yang menerapkannya diam-diam.
PERSEN_BAWAAN_TIDAK_DIPAKAI = {
    "11.01": Decimal("0.05"), "11.02": Decimal("0.08"), "11.03": Decimal("0.10"),
}

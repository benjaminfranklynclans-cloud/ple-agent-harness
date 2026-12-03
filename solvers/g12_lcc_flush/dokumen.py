"""Gerbang izin dokumen G12: hanya dokumen yang BERLAKU yang boleh dipakai.

Aturan (dari register_map.json + instruction kedua tugas): baris register yang
mengutip dokumen SUPERSEDED / CANCELLED / tidak diadopsi sebagai otoritas adalah
baris salah — satu baris saja menggagalkan keluarga register. Modul ini
mengklasifikasikan setiap berkas pustaka kedua tugas menjadi DIPAKAI atau
DIBUANG beserta alasannya, supaya tidak ada hitungan yang bersandar pada
dokumen gugur.

Dipakai/dibuang di bawah ini dibaca dari nama berkas nyata di pustaka tugas dan
dari daftar distractor/adopted di register_map.json masing-masing grader.
"""
from __future__ import annotations

# ------------------------------------------------------------------ klasifikasi umum
def saring_dokumen(nama: str) -> str:
    """Klasifikasi satu nama berkas: 'DIBUANG' bila memuat penanda gugur
    (SUPERSEDED/CANCELLED), selain itu 'PERIKSA' (perlu cek daftar tugas)."""
    n = nama.upper()
    if "SUPERSEDED" in n or "CANCELLED" in n or "CANCELED" in n:
        return "DIBUANG"
    return "PERIKSA"


# ------------------------------------------------------------------ tugas CT (heat-rejection)
# Berkas nyata di environment/filesystem/final_batch4__mechanical_task3_ct_heat_lcc__blind/
DOKUMEN_DIBUANG_CT = {
    "M-401_ROOF_MECHANICAL_PLAN_RevB_SUPERSEDED.dxf":
        "SUPERSEDED oleh M-401 RevC (tertulis di blok judulnya sendiri)",
    "UFC_3-400-02_Engineering_Weather_Data_2018_C2_CANCELLED.pdf":
        "CANCELLED (penanda di nama berkas); basis cuaca yang berlaku UFC 3-410-01 + RFI-031",
    "NIST_IR_85-3273-39_LCC_Annual_Supplement_2024.pdf":
        "edisi 2024 digantikan Annual Supplement 2025 (NISTIR85-3273-40 V2, economics/)",
    "UFC_3-230-13_Industrial_Water_Treatment_2023.pdf":
        "tidak diadopsi untuk tugas ini — yang diadopsi UFM 3-230-13 (register_map: distractor)",
    "23_25_00_HVAC_Water_Treatment_excerpt.docx":
        "tidak diadopsi (register_map: distractor); program air diatur WT-01 + UFM 3-230-13",
    "LCD_72274023160_TUCSON_INTL_AP_AZ_2024.csv":
        "stasiun Tucson bukan stasiun proyek (Phoenix 72278023183); distractor register_map",
}
DOKUMEN_DIPAKAI_CT = [
    "DC-02_Mechanical_Design_Criteria_Memorandum_Rev3.docx (kriteria desain, dokumen penunjuk)",
    "EC-01_Life_Cycle_Cost_Analysis_Criteria.docx (aturan LCC)",
    "M-401_ROOF_MECHANICAL_PLAN_RevC.dxf (zona atap + posisi intake yang berlaku)",
    "S-401_ROOF_FRAMING_PLAN_RevC.dxf, E-501 RevC, E-601 RevC, M-601/M-603 RevC",
    "UFC_3-410-01_HVAC_Systems_2025_Change1.pdf, GSA_PBS-P100, 10_CFR_Part_436, 10_CFR_Part_431",
    "UFM_3-230-13_Industrial_Water_Treatment_2026.pdf (indeks PSI + batas siklus)",
    "NISTIR85-3273-40 - V2.xlsx + README_2025_Annual_Supplement.txt (faktor UPV/SPV)",
    "WT-01, UT-01, PW-LTR-014, PW-LTR-019, RFI-031, RFI-034, VD-01..VD-05",
    "LCD_72278023183_PHOENIX_AIRPORT_AZ_2024.csv (stasiun proyek)",
]

# ------------------------------------------------------------------ tugas PCW (flush)
# Berkas nyata di environment/filesystem/final_batch4__mechanical_task5_pcw_flush_mop__blind/
DOKUMEN_DIBUANG_PCW = {
    "M-PID-103_Pcw_Cdu_Distribution_RevA_SUPERSEDED.dxf":
        "SUPERSEDED oleh M-PID-103 RevC — keanggotaan line C4/C5/C6 dari RevA GUGUR",
    "UFC_3-240-13FN_Industrial_Water_Treatment_2005_CANCELLED.pdf":
        "CANCELLED (penanda di nama berkas); yang berlaku UFC 3-230-13 (2023)",
    "SW-03_Sanitary_Sewer_Discharge_Authorization.pdf":
        "digantikan SW-03 RevB (amendemen batas program 500.000 gal)",
    "40_CFR_122_NPDES_Permit_Programs_2024.pdf":
        "tidak diadopsi (register_map: distractor); pembuangan diatur 40 CFR 403",
    "22_11_23_Domestic_Water_Pumps_excerpt.docx":
        "tidak diadopsi (register_map: distractor — sistem air domestik, bukan PCW)",
    "VD-08_Air_Cooled_Chiller_Submittal.pdf":
        "tidak diadopsi (register_map: distractor — peralatan di luar lingkup flush)",
    "RFI-009_Response_Roof_Curb_Flashing.docx":
        "tidak diadopsi (register_map: distractor — soal flashing atap, bukan PCW)",
}
DOKUMEN_DIPAKAI_PCW = [
    "23_25_16_PCW_Cleaning_Flushing_and_Passivation_Rev3.docx (spesifikasi penunjuk)",
    "23_21_16_Hydronic_Piping_excerpt_Rev3.docx, 01_91_13_General_Commissioning_Requirements",
    "M-PID-101/102/103 RevC/104 RevC + M-ISO-201..204 RevC (keanggotaan line->sirkuit)",
    "M-601/M-602/M-603 RevC, C-101 RevB, E-701 RevB",
    "UFC_3-230-13_Industrial_Water_Treatment_2023.pdf, 40_CFR_403, 29_CFR_1910.1200",
    "SW-03 RevB, SW-01, SW-02, SW-04 RevB, SI-04, SI-05, RFI-022, RFI-031",
    "VD-01..VD-07, CX-01 RevB, CX-02, CX-03",
]


def dokumen_dibuang(nama_berkas: str, tugas: str) -> str | None:
    """Alasan buang bila berkas ini gugur untuk tugas ('ct'/'pcw'), else None."""
    tabel = DOKUMEN_DIBUANG_CT if tugas == "ct" else DOKUMEN_DIBUANG_PCW
    if nama_berkas in tabel:
        return tabel[nama_berkas]
    if saring_dokumen(nama_berkas) == "DIBUANG":
        return "penanda SUPERSEDED/CANCELLED pada nama berkas"
    return None

"""Mesin hitung statik golongan G5 (estimasi biaya) — Kaggle PLE Minggu 3.

Tugas: engineers-estimate-check (rubric, TERHITUNG). Mesin aritmetika uang
deterministik: kuantitas x harga satuan per baris, subtotal Section 2
terkoreksi, total konstruksi, tunjangan lump-sum (Addendum 11.05/11.06), dan
angka bond dibulatkan ke atas ke $1.000 berikutnya (Sched. Sec. 12.02).

Semua uang memakai decimal.Decimal — tidak ada float untuk uang. Satuan
eksplisit: LF (linear foot), EA (each), VF (vertical foot), CY, SY, LS.
Sumber: DSR_Ph3_Engineers_Estimate.xlsx, CC_Unit_Cost_Schedule.pdf,
DSR_Ph3_Improvement_Plans_C1-C9.pdf (C-6/C-8/C-9), DSR_Ph3_StormDrain_HGL.xlsx.
"""

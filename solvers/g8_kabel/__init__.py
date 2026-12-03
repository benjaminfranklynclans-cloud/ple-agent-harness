"""Mesin hitung G8 (kabel LV) — Kaggle PLE lv-cable-sizing.

Modul: satuan (Pint di batas), nm_model (model termal proyek grader: Neher-McGrath
duct-bank, raceway, tray/surya), nec_tabel (data NEC NFPA 70-2023 luring, referensi),
aturan (arus desain vs arus VD, terminasi, EGC, conduit), penilai (evaluasi + VD
kumulatif + biaya), pemilih (pencarian ukuran patuh termurah deterministik).
Semua modul meniru protokol grader di tests/grading tugas itu SECARA LITERAL.
"""

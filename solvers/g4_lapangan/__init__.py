"""Mesin hitung deterministik golongan G4 (penerimaan lapangan sipil) — Kaggle PLE.

Tiga tugas rubric, semuanya SEBAGIAN (taksonomi minggu 2, baris G4):
- fill-compaction-acceptance  -> modul kompaksi (rasio kompaksi vs Proctor acuan)
- shoring-design-verification -> modul shoring (tekanan lateral tanah + hidrostatik)
- emergency-spillway-check    -> modul spillway (weir ambang lebar Q = C*L*H^1,5)

Mesin ini HANYA memasok angka + status mekanis per butir dari aturan tertulis.
Rumusan putusan akhir rubric — REJECTED sebagai disposisi memo, split
carried-forward, hak discharge, status register — adalah JATAH MODEL dan
SENGAJA tidak dibangun di sini (ditandai JATAH_MODEL di tiap modul).

Satuan kanonik internal: imperial proyek (ft, pcf, psf, lb/ft, cfs, acre-ft).
Pint hanya di batas publik (units.py). Nilai antara TIDAK dibulatkan
(jebakan tercatat spillway: selisih crest 0,71/0,60/0,59 ft hilang bila dibulatkan).
"""

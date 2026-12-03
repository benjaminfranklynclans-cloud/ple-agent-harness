"""Pemeriksa deterministik golongan G13 — disposisi simulasi api/LES (rubric).

Tiga tugas rubric (judge LLM) yang angka intinya terhitung deterministik:
- fire-test-validation-memo  -> validasi_api.py
- fire-solve-convergence     -> solve_konvergensi.py
- les-mesh-resolution        -> les_mesh.py

Prinsip golongan (keputusan taksonomi G13 = SEBAGIAN): modul-modul ini HANYA
mengekstrak & menghitung angka dari berkas masukan NYATA (PDF laporan uji,
CSV hasil simulasi, log solver, controlDict, studi 3-grid) dan memberi status
cocok/selisih atau lolos/gagal per kriteria TERHITUNG. Rumusan vonis/disposisi
naratif (bias bersama, cakupan rework, eskalasi, bahasa stamp, paragraf klien)
adalah JATAH MODEL dan TIDAK dibangun di sini — lihat JATAH_MODEL di tiap modul.
"""

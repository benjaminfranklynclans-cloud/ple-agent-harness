"""Mesin hitung deterministik golongan G3 (fondasi & geoteknik) — Kaggle PLE.

Dua tugas:
- foundation-strategy (checks-judge): modul bearing/settlement/footing/wall/
  strategy meniru protokol grader NYATA di tasks-dev/.../tests/grading/
  (fdn_model.py, fdn_wall.py, fdn_check.py) SECARA LITERAL, termasuk pita
  toleransi satu sisi di fdn_check (kapasitas +6%, demand -15/-20/-10%).
- footing-settlement-verification (rubric, sebagian): modul consolidation
  memasok angka penurunan konsolidasi primer (Cc/Cr, e0, tegangan efektif,
  berlapis) + cek daya dukung + ukuran footing iteratif. PUTUSAN AKHIR atas
  konflik elevasi dokumen (underside El. 740,5 vs El. 746,0 ft, selisih
  5,5 ft) adalah JATAH MODEL: mesin hanya menandai konfliknya (lihat
  consolidation.KONFLIK_ELEVASI), tidak memutuskan disposisi memo.

Satuan kanonik internal (sama dengan grader): kip, ft, ksf, inci untuk
settlement, USD. Pint hanya di batas publik (units.py) — jebakan klasik
psf vs ksf (faktor 1000) dan ft vs in (faktor 12) ditangani di sana.
"""

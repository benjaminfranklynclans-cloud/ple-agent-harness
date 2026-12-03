"""Paket CERNA — parser masukan mentah (7 lembar PNG) untuk solver G11.

Mengubah lembar gambar tugas (A-101, A-301, A-601, A-602, M-101, E-101,
F-101; PNG 1600x1100) menjadi JSON berbentuk sama dengan ekstrak lama
``solvers/g11_routing/data/<tugas>.json`` (``hall``, ``hall_polygon``,
``elements``) TANPA membaca ground_truth.ifc / JSON lama. Semua besaran
dalam milimeter (mm), mengikuti pola ``satuan.py``.

Modul:
- :mod:`lembar`  — muat PNG + kalibrasi skala/origin denah dari gambar itu
  sendiri (batang skala 0-8 m + kisi ubin 600 mm sebagai jangkar silang).
- :mod:`denah`   — ekstrak elemen denah per lembar (warna isian khas legenda).
- :mod:`potongan`— elevasi kunci dari A-301 (skala dari garis dimensi tinggi
  bersih 2600 mm pada potongan itu sendiri).
- :mod:`jadwal`  — struktur tabel A-601/A-602 + besaran yang hanya ada di
  jadwal (ditandai FALLBACK-ACUAN karena OCR tidak tersedia).
- :mod:`rakit`   — rakit JSON data-cerna + laporan banding vs acuan.
"""

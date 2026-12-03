"""Mesin ledger deterministik golongan G2 — tugas eor-review-corrections (Kaggle PLE).

Program menghitung, model menerjemahkan. Mesin ini HANYA mengerjakan bagian
terhitung dari tugas koreksi hasil review EOR (work order 74213, paket BP-2
dan BP-3):

- register 34 komentar dari log markup XML + anotasi nyata pada PDF gambar
  (luas tinta markup dalam in2 dihitung dari rect anotasi, titik / 72);
- tarif dibaca dari jadwal tarif korespondensi (production_rate_schedule.xlsx),
  semua uang decimal.Decimal — tidak ada float untuk uang;
- closure transitif lembar terdampak lewat graf callout (view -> view);
- ledger per paket: bundle, lembar, lembar tambahan, tanda revisi (delta),
  opsi overflow blok revisi, non-concurrence, dan biaya perpanjangan jadwal
  2600*D + 140*D^2 (rumus dari instruction tugas);
- enumerasi rencana: status terbit x himpunan non-concurrence x opsi overflow
  x partisi bundle per disiplin (batas grader: 50 lembar / 50 MB per berkas),
  lalu jalur termurah per paket dipilih dari aritmetika.

JATAH MODEL (tidak diputuskan mesin ini, diterima sebagai masukan):
validitas markup (void/tidak), sifat directive vs boleh-di-non-concur,
konflik standar & preseden dokumen, penamaan lembar tambahan per status,
meta lembar (blok revisi penuh / jumlah blok gambar / ukuran plot MB),
tepi graf callout (geometri bubble di lembar), tanggal yang berlaku bila
dokumen bertentangan, dan 3 narasi design_basis yang dinilai juri.
"""

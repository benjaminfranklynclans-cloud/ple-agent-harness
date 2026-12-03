"""Golongan G10 — memo perizinan DER/solar rubric (tugas
solar-supplemental-review, SEBAGIAN).

Program memeriksa, model menerjemahkan: paket ini adalah MESIN PERIKSA
deterministik atas paket review Bramwick Commons (feeder ALN-214), bukan
penulis memo.  Vonis golongan (taksonomi minggu 2): solar-supplemental =
SEBAGIAN — inti terhitungnya hanya agregasi AMI SRP-3 §4; determinasi
Screen A/B/C/E dan rumusan memo adalah JATAH MODEL.  Empat tugas saudara
(solar-witness-test-package, pre-application-capacity-response,
permission-to-operate-memo, backfeed-energization-reply) = NO-GO jatah
model; untuk mereka paket ini hanya menyediakan pola gerbang izin +
cerna dokumen, BUKAN solver (daftar periksa penerjemah tipisnya ada di
catatan/gelombang-5-bagian-c-g10.md).

Modul:
- ``ami``     — parser XLSX AMI + agregasi minimum siang SRP-3 §4.
- ``cerna``   — pembaca teks DOCX/PDF/XLSX dari berkas mentah tugas.
- ``gerbang`` — gerbang izin aturan (gerbang PERTAMA): angka terlarang +
  daftar butir wajib memo SRP-3 §6.
- ``periksa`` — orkestrator: agregasi + kelengkapan + konsistensi antar-
  dokumen + pindaian angka terlarang atas satu folder paket.
"""

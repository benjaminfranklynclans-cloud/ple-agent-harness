# KONTRAK HARNESS — Paket Gelombang 6 Bagian A

Isi paket: `harness/` (klasifikasi, peta, dispatch, adapter, pesan akhir) +
`solvers/` (salinan solver gelombang 1–5, tanpa `__pycache__`, tanpa folder
`tests`, tanpa berkas hasil_uji/banding JSON besar; yang ikut hanya data
internal kecil yang dirujuk kode saat runtime, mis. `g11_routing/cerna/
ocr_*.json` 2–10 KB). Folder hasil cerna dev (`g11_routing/data/`,
`g11_routing/data-cerna/`, `g11_routing/output/`, `g8_kabel/hasil_opt/`)
TIDAK disalin dan TIDAK boleh menjadi masukan tugas lain: setiap adapter
menjalankan cerna dari berkas folder tugas sasaran.

Impor yang terverifikasi: `PYTHONPATH=<repo>` lalu
`import solvers.<modul>` dan `import harness.<modul>` bekerja
(uji impor 13 modul solver: OK).

## Klasifikasi — `harness/klasifikasi.py`

`klasifikasikan(instruction: str, berkas: list[str], folder: str) -> dict`
mengembalikan `{golongan: "G1".."G13"|"TAK_DIKENAL", tugas_id: str|None,
cara: "id"|"folder"|"isi", alasan: str}`. Deterministik, tiga lapis:
(a) basename folder == id persis dari 29 id dev_set;
(b) pola nama folder seed (di `folder` atau di jalur `berkas`), mis.
`dc_model__hall_*__mep_routing`→G11, `final_batch4__structural_task5_*`→G1,
`electrical__lv_cable_sizing`→G8, `frontier__DCBim`→G6;
(c) kata kunci isi instruction per golongan (batas kata, skor terbanyak,
seri → nomor golongan terkecil).
Catatan: `frame-extension-method` tidak diberi golongan G oleh taksonomi
minggu 2 dan tidak ada solver-nya → `TAK_DIKENAL` secara eksplisit.

Uji (`harness/uji_klasifikasi.py`, atas 29 folder tasks-dev nyata):
mode id 29/29, mode folder (seed) 15/15, mode isi 29/29.

## Peta — `harness/peta.py`

`TUGAS: dict[tugas_id, dict]` untuk ke-29 tugas dev:
`{golongan, penilaian (checks|checks-judge|rubric), seed,
deliverable: [jalur runtime dengan placeholder {seed}],
adapter: nama|None, kebutuhan: [pola glob relatif folder tugas],
alasan_adapter_none?: str}`.
`kebutuhan` dipakai presolve (Anak B) untuk menarik berkas masukan; pola
`environment/tools/files/{seed}/**` (G4) adalah lampiran yang pada runtime
dipetakan ke `/filesystem`.

## Dispatch — `harness/dispatch.py`

CLI: `python -m harness.dispatch --akar <folder tugas> [--id <tugas_id>]`.
Bila `--id` kosong, tugas diklasifikasikan dari `instruction.md` + daftar
berkas folder. Adapter golongan dijalankan atas folder sasaran, deliverable
ditulis DI DALAM folder tugas, lalu `<akar>/harness_report.json` ditulis:
`{tugas_id, golongan, adapter, status: "tertulis"|"sebagian"|"gagal",
berkas_tertulis: [...], angka_kunci: {...}, gerbang_izin: [...],
galat: str|None}` (+ kunci `klasifikasi` bila tanpa --id).
Exit 0 bila tertulis/sebagian; exit 2 bila gagal.

Pemetaan jalur runtime → lokal:
- `/app/files/<seed>/...` → `environment/files/<seed>/...`; tambahan salinan
  ke `environment/filesystem/<seed>/...` bila folder seed lokal memang ada
  di bawah `filesystem/` (kasus routing di cermin tasks-dev).
- `/filesystem/<seed>/...` → `environment/filesystem/<seed>/...`
- `/filesystem/filesystem/<seed>/...` → `environment/filesystem/filesystem/<seed>/...`
  (otomatis dari aturan sebelumnya)
- Adapter rubric tanpa jalur berkas persis menulis angka ke
  `<akar>/harness_output/` dan mencatatnya di `berkas_tertulis`.

## Pesan akhir — `harness/pesan_akhir.py`

`susun_pesan_akhir(report: dict) -> str`: dokumen penilaian 5 bagian
(Keputusan, Metode, Angka+satuan dari `report.angka_kunci`, Kepatuhan dari
`report.gerbang_izin`, Lokasi deliverable). Murni dari report; tanpa angka
karangan.

## Cakupan adapter per golongan

| Golongan/tugas | Adapter | Status | Catatan |
|---|---|---|---|
| G11 routing ×2 | adapter_g11 | tertulis | cerna PNG (`cerna.rakit.parse`) atas folder sasaran → `pembangkit.bangun_solution` → solution.py |
| G6 site-model | adapter_g6 | tertulis | `g6_ifc.jalankan` setara: masukan→tata_letak→tulis_ifc → model.ifc |
| G1 angin/seismik/roof ×3 | adapter_g1 | sebagian | cerna `rakit_*` (TASKS diarahkan ke folder sasaran via struktur symlink) + angka kepala mesin; paket grader persis (xlsx/dxf/pdf + konfigurasi split/bound dari tests/) tidak dibangun solver |
| G2 eor | adapter_g2 | sebagian | register + tarif ter-cerna; optimasi per paket butuh konteks keputusan yang dirakit manual di tes |
| G4 fill-compaction | adapter_g4 | sebagian | parse laporan kepadatan + proctor D1557 → angka penerimaan; memo/aksi register = jatah model. Shoring & spillway: adapter None (parameter angka hasil baca manual di tes, tak ada cerna) |
| G5 estimate | adapter_g5 | sebagian | `estimasi.ringkasan(xlsx sasaran)` → angka terkoreksi + bond; memo rubric = jatah model |
| G10 solar-supplemental | adapter_g10 | sebagian | agregasi AMI + periksa paket → angka; memo + aksi basis data = jatah model. 4 tugas G10 lain: adapter None (jatah model, tak ada mesin angka) |
| G12 LCC & flush | adapter_g12 | sebagian | register line→sirkuit dari DXF (`dxf_register`) → zip; simulasi penuh memakan instance.json grader yang tidak ada di folder tugas |
| G13 api/solve/les ×3 | adapter_g13 | sebagian | ekstraktor `periksa()` dengan `sumber.BERKAS` diarahkan ulang ke folder sasaran → angka; vonis rubric = jatah model |
| G8 div26 (di G9) | adapter_div26 | gagal tercatat | cerna dokumen+IFC jalan, tetapi perakitan `bangun_workbook` butuh baris hitung yang di tes dirakit manual langkah demi langkah |
| G3 foundation & footing | — None | fallback model | solver hanya menerima dict `truth` grader (`tests/grading/data/truth.json`); tidak ada cerna berkas mentah → dispatch dari folder saja tidak jujur |
| G8 lv-cable | — None | fallback model | sama: solver hanya menerima `truth.json`+`optimum.json` grader |
| G8 mv-conveyance | — None | fallback model | tidak ada solver MV |
| G9 takeoff | — None | fallback model | bom butuh sensus simbol visi per (mark,kondisi); di tes dipasok dari ekstrak manual |
| G7 landscape | — None | fallback model | NO-GO taksonomi: jatah model |
| frame-extension | — None | fallback model | tanpa golongan G di taksonomi, tanpa solver |

## Bukti lari (3 Des 2026)

- Klasifikasi: id 29/29, folder 15/15, isi 29/29.
- Asap dispatch `data-hall-mep-routing` atas salinan /tmp: status tertulis,
  exit 0, solution.py tertulis di dua lokasi pemetaan, angka kunci
  panjang_total_mm 260601,6 (= L_opt acuan tes G11), bentrok 0, pelanggaran 0.
- Dispatch `data-center-site-model`: tertulis, model.ifc tertulis,
  objektif_total 383,9.
- Dispatch `wind-diaphragm-shear` tanpa --id (klasifikasi via pola seed):
  sebagian, Ke 0,8671, q_h 28,746 psf, jumlah_pier 73.

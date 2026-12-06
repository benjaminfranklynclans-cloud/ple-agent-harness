# Builder Div26 — porting gelombang 19

Builder deterministik spesifikasi UFGS Division 26: render master `.SEC`
(TAI-aware, satuan ENG) → terapkan tabel keputusan per section (DATA) →
bangun `.docx` → nilai dengan kode grader asli.

## Modul

| Berkas | Isi |
|---|---|
| `render_sec.py` | `render(section_id, ...)` — `.SEC` → list `(kind, text)` paragraf bernomor. TAI `OPT="ARMY"` dipertahankan, non-Army dibuang; `MET` dibuang/`ENG` dipertahankan; NOTE dibuang; kalimat sitasi UFC dibuang; SPT bersarang = sub-paragraf (`PART.ART.SUB`), bukan artikel baru. |
| `bracket.py` | Parser bracket REKURSIF (tumpukan, tanpa batas panjang): `strip_brackets(text, "keep"\|"delete"\|"asis")`, `find_brackets`, `has_bracket_or_blank`. Regex naif maks 400 karakter DILARANG di produksi. |
| `mesin_keputusan.py` | Mesin tabel keputusan: `apply_keputusan(paras, keputusan)`, `load_keputusan(section_id)`. Operasi `replace` (jumlah cocok wajib = `expect`), `set_para`, `del_para` (tepat satu paragraf cocok), `assert_clean` (gagal bila ada sisa bracket/blanko). |
| `keputusan/<section>.py` | DATA tabel keputusan per section, mis. `26_05_73.py` berisi `KEPUTUSAN`. Bukan kode renderer. |
| `bangun_docx.py` | `bangun_docx(section_id, keputusan=None, ...) -> Path` — alur render → keputusan → docx (writer `write_docx` grader asli). `build_submission_zip(docx_paths, workbook, zip_path)`. |
| `grade_loop.py` | `grade_paras` / `grade_docx` (in-memory, kode grader asli) + `run_grade_zip(zip, split)` (verifikasi luar lewat `run_grade.py` asli). |
| `paths.py` | Penemuan jalur master `.SEC` + grading (env `DIV26_TASK_ROOT` / `DIV26_WORKBOOK`, atau telusur leluhur). |

## Cara pakai per section

```python
from solvers.div26 import bangun_docx, grade_docx

docx = bangun_docx("26 05 73")                       # memuat keputusan/26_05_73.py
rec = grade_docx(docx, "26 05 73", "design_basis.xlsx")
print(rec["score"])  # 1.0
```

Verifikasi penuh (heldout) dengan `run_grade.py` asli:

```python
from solvers.div26 import build_submission_zip, run_grade_zip
zip_path = build_submission_zip([docx], "design_basis.xlsx", "submission.zip")
m = run_grade_zip(zip_path, split="heldout", metrics_out="metrics.json")
print(m["per_item"]["26 05 73"]["score"])  # 1.0
```

## Menambah section baru (untuk pekerja berikutnya)

1. Salin `keputusan/26_05_73.py` menjadi `keputusan/<section_baru>.py`
   (nama berkas: spasi → garis bawah, mis. `26_36_23.py`).
2. Isi `"operations"` dari diagnosis assertion section itu (lihat catatan
   gelombang 18 §3/§5 untuk kelas kerja: `forbid`, isi-nilai, ganti-default,
   sisip-kalimat, hapus-artikel, format). Tiap operasi menuntut jumlah cocok
   persis — bila master berubah, mesin GAGAL keras, bukan lolos diam-diam.
   Sumber tiap keputusan WAJIB dokumen proyek/aturan tetap (SOW, IES-26,
   UP-4410, E-601, UFC), bukan frasa grader.
3. Tulis kalimat sisip dari dokumen sumber dulu, lalu nilai; laporkan rasio
   lolos-percobaan-pertama (disiplin gelombang 18 §4).
4. Jalankan: `bangun_docx("<section>")` → `grade_docx(...)` sampai skor 1,0 →
   `run_grade_zip(...)` sebagai vonis akhir.
5. Urutan bangun (gelombang 18 §6): 26 36 23 → 26 24 13 → 26 20 00 →
   26 32 15 (audit 130 blanko dulu) → 26 51 00 (terakhir; skor capped ±0,16
   karena plafon workbook PHOTO_DESIGN + LPD_BUDGET).

## Yang TIDAK di-porting

`diag_assert.py`, `analisis_sec.py`, `klasifikasi_beban.py` gelombang 18
adalah alat diagnosis sekali jalan, bukan infrastruktur builder — tetap di
`hitung/g18/`. Workbook `design_basis.xlsx` bukan bagian repo (dihasilkan
pipa gelombang 15); pemanggil memasok jalurnya.

## Verifikasi porting (gelombang 19)

- Paragraf hasil modul baru IDENTIK dengan paragraf pilot g18
  (`hitung/g18/pilot-260573-paras.json`): 98 paragraf.
- Docx byte-identik ukurannya dengan docx pilot: 42.707 byte.
- In-memory: fidelity 0,913, p 1,0, G 1, A 1, O 1,0, **skor 1,0**.
- `run_grade.py` heldout: item 26 05 73 **skor 1,0** (15/15 family),
  combined 0,25 (3 item heldout lain belum ada) — identik dengan metrik g18.
- Tes: `python -m pytest solvers/tests/test_div26_porting.py -v`

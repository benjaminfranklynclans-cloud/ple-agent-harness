"""Paket cerna: parser masukan mentah untuk penyelesai G1 (diafragma).

Fungsi: membaca dokumen mentah tugas (DXF, PDF, XLSX, CSV, JSON, IFC, DOCX)
lalu merakit dict T yang persis berbentuk truth.json grader, supaya penyelesai
g1_diaphragm (wind.py, seismic.py, roof.py) bisa berjalan TANPA data beku.

Modul:
- dxf.py     : pembaca DXF (teks berposisi, poli-garis, garis, per lapisan).
- dokumen.py : pembaca PDF (dua jalur: pypdf dulu, pdfplumber untuk tabel),
               DOCX, dan gerbang dokumen berlaku vs SUPERSEDED.
- tabel.py   : pembaca XLSX/CSV/JSON + pemilih berkas USGS yang berlaku.
- ifc.py     : pembaca geometri IFC (panel angin; geometri atap roof-deck).
- rakit.py   : perakit dict T per tugas + uji konsistensi data-vs-dokumen.

Satuan: semua besaran keluar dalam satuan kanonik grader (ft, in, kip, psf,
plf, mph) sebagai float polos; konversi di batas memakai Pint lewat
g1_diaphragm.units.to_unit (mm->ft, kg->lb, lb->kip, dst.).
"""

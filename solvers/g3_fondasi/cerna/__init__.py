"""Paket cerna G3: lapisan masukan mentah untuk solver fondasi.

Menutup utang gelombang 2/6: solver g3_fondasi dulu hanya menerima dict
truth.json sisi grader. Modul ini menggali SEMUA masukan itu dari berkas
environment tugas SENDIRI (PDF dua jalur pypdf->pdfplumber, XLSX/CSV
openpyxl/csv, DXF ezdxf, DOCX python-docx) dan menghasilkan dict berbentuk
sama persis dengan yang dimakan strategy.py / footing.py / consolidation.py,
sehingga solver berjalan TANPA truth.json.

- dokumen.py    : pembaca berkas + gerbang SUPERSEDED/CANCELLED.
- foundation.py : cerna_foundation(akar) -> dict foundation-strategy.
- footing.py    : cerna_footing(akar) -> dict footing-settlement-verification.

Kesenjangan yang dinyatakan jujur ada di docstring tiap modul perakit.
"""
from .footing import cerna_footing
from .foundation import cerna_foundation

__all__ = ["cerna_foundation", "cerna_footing"]

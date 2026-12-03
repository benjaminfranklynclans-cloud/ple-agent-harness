"""Mesin hitung deterministik golongan G12 — Kaggle PLE Minggu 3.

Dua tugas checks:
- heat-rejection-life-cycle-cost: ctphys (psikrometri, korelasi approach
  YorkCalc, chiller EIR, indeks PSI/batas COC, simulasi bin tahunan, pompa)
  + econ (LCC federal 10 CFR 436: nilai kini energi/air/perawatan,
  penggantian peralatan, nilai sisa).
- cooling-water-flush-plan: pcwphys (Darcy/Colebrook, head sirkuit, kurva
  skid, bilas pengenceran, dosis) + sirkuit (volume flush/sistem, segmen
  pengatur, durasi tahap, tekanan uji hidrostatik psig).

Pendukung: units (Pint di batas masuk/keluar; selisih suhu tanpa offset),
dxf_register (keanggotaan line->sirkuit dari DXF P&ID yang berlaku saja),
dokumen (gerbang izin: dokumen SUPERSEDED/CANCELLED gugur, dicatat).

Semua modul fisika meniru protokol grader di tests/ masing-masing tugas
SECARA LITERAL — termasuk konvensi grader °C/Pa di tengah proyek °F/gpm.
"""

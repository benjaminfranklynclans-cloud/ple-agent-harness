"""Mesin design basis Division 26 (tugas division-26-specifications).

Menghitung ulang design basis yang oleh grader disimulasi ulang:
feeder (VD/fill/ampacity + pilihan konduktor tembaga minimum), fotometrik
titik-demi-titik dari berkas .ies, step-load generator, dan arus hubung
singkat per bus — semua dari dokumen proyek (FDB-01, PCB-01, GSB-01,
SCB-01, CDS-7, RDS-1, UP-4410 Rev 2, M-601, E-501, E-701, A-601) dan model
koordinasi IFC.  Badan .docx spesifikasi adalah jatah model/dokumen dan
TIDAK dibuat mesin ini; yang dibuat mesin: design_basis.xlsx.
"""

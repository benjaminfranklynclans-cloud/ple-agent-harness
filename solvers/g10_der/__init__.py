"""Mesin saring rekaman G10 DER (putaran tambang 3).

Berbeda dari solvers/g10_solar (yang hanya memasok FAKTA dan menyerahkan
determinasi Screen A/B/C/E ke model): paket ini MEMUTUSKAN determinasi
screen secara deterministik dari keberadaan/ketiadaan rekaman + layar
angka, mengikuti pola kriteria rubric tugas dev G10.
"""
from .indeks import IndeksRekaman, HasilCari
from .layar import agregasi_ami, baris_peta_hosting, LayarAngka
from .mesin import MesinDeterminasi, Determinasi

__all__ = ["IndeksRekaman", "HasilCari", "agregasi_ami", "baris_peta_hosting",
           "LayarAngka", "MesinDeterminasi", "Determinasi"]

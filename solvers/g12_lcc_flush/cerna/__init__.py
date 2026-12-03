"""Cerna G12: folder environment tugas -> instance-equivalent dict.

Dibangun HANYA dari berkas environment tugas sendiri (katalog/submittal PDF,
jadwal XLSX, memo/spek DOCX, register DXF, data iklim LCD, data kualitas air
USGS, tabel NIST, IDF EnergyPlus, standar PDF yang diadopsi). Modul ini TIDAK
pernah membaca tests/ atau instance.json grader; angka pembanding hanya hidup
di solvers/tests/test_g12_cerna.py.

Klasifikasi field (lihat KLASIFIKASI_CT / KLASIFIKASI_PCW dan catatan
gelombang 7-E):
(a) TERDERIVASI  - diekstrak/dihitung dari berkas tugas (sumber disebut);
(b) KONSTANTA    - parameter baku solver/grader yang memang bukan data tugas
                   (toleransi penilaian, konstanta fisika/standar terdokumentasi);
(c) TAK DITEMUKAN - kesenjangan jujur: field dikosongkan/default terdokumentasi
                   dan dampaknya dicatat di laporan cerna.
"""
from __future__ import annotations

from .ct import bangun_instance_ct
from .pcw import bangun_instance_pcw

__all__ = ["bangun_instance_ct", "bangun_instance_pcw"]

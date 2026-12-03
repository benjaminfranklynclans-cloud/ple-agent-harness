"""Paket penyelesai routing MEP G11 (gelombang 1, Minggu 3 PLE).

Modul:
- ``satuan``   : konvensi satuan eksplisit berbasis Pint (mm <-> m).
- ``geometri`` : kotak aksis-sejajar (AABB) dalam mm + uji tumpang-tindih/jarak.
- ``astar``    : pencarian jalur A* deterministik di grid denah.
- ``router``   : optimasi bersama koridor cabang + trunk + riser + spur.
- ``pembangkit``: menulis solution.py mandiri (ifcopenshell) per tugas.
"""

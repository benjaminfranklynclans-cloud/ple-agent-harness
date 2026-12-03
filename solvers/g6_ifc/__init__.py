"""Paket solver G6 — model situs data center sebagai berkas IFC4.

Alur: masukan mentah (agent_view.json + docs/ifc_contract.md) ->
tata letak deterministik (tata_letak.py) -> berkas model.ifc
(tulis_ifc.py, ifcopenshell). Semua satuan SI: meter (m), meter persegi
(m2), desibel (dB). Tidak ada angka yang dikarang model bahasa: batas
aturan dibaca dari prosa brief_document dengan regex, geometri dan
objektif dihitung kode.
"""

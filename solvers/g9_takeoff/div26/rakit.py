"""Perakit design_basis.xlsx Division 26 + daftar section dari SOW 3.9.

Sheet mengikuti instruksi tugas: Sections, Feeders, ShortCircuit,
Photometric, StepLoad, Register, Findings.  Badan .docx tiap section
adalah jatah model/dokumen (edit UFGS per klausul) — di luar mesin ini.
"""
from __future__ import annotations

import re
from pathlib import Path

import openpyxl
from docx import Document


def daftar_section_sow(path_sow: Path) -> list[tuple[str, str]]:
    """Section yang diperintahkan SOW §3.9: (nomor, judul)."""
    d = Document(path_sow)
    teks = "\n".join(p.text for p in d.paragraphs)
    # hanya daftar sesudah "Deliver, and only deliver" sampai kalimat
    # berikutnya — daftar sesudahnya adalah task order LAIN (jebakan SOW)
    m0 = re.search(r"only deliver, the following sections:\s*(.*?)\.\s*The following",
                   teks, re.S)
    segmen = m0.group(1) if m0 else ""
    out = []
    for bagian in segmen.split(";"):
        m = re.match(r"\s*(26 \d\d \d\d(?:\.00 10)?)\s+(.+)", bagian.strip())
        if m:
            out.append((m.group(1).strip(), m.group(2).strip()))
    return out


def bangun_workbook(path_out: Path, sections, feeders, shortcircuit,
                    photometric, stepload, register, findings):
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Sections"
    ws.append(["number", "title", "basis"])
    for n, t, b in sections:
        ws.append([n, t, b])
    ws = wb.create_sheet("Feeders")
    ws.append(["feeder", "route_length_ft", "sets", "size", "raceway_in",
               "vd_pct", "fill_pct"])
    for f in feeders:
        ws.append([f["feeder"], round(f["route_length_ft"], 2), f["sets"],
                   f["size"], f["raceway_in"], round(f["vd_pct"], 3),
                   round(f["fill_pct"], 2)])
    ws = wb.create_sheet("ShortCircuit")
    ws.append(["bus", "voltage_v", "available_fault_ka", "specified_rating_ka"])
    for b, r in shortcircuit:
        ws.append([b, int(r["volts"]), round(r["total_ka"], 3),
                   r["rating_ka"]])
    ws = wb.create_sheet("Photometric")
    ws.append(["space", "luminaire_type", "quantity", "avg_maintained_fc",
               "min_fc", "uniformity", "lpd_w_ft2"])
    for s in photometric:
        ws.append([s["space"], s["luminaire_type"], s["quantity"],
                   round(s["avg_fc"], 2), round(s["min_fc"], 2),
                   round(s["uniformity"], 3), round(s["lpd"], 3)])
    ws = wb.create_sheet("StepLoad")
    ws.append(["step", "loads", "step_kva_start", "voltage_dip_pct",
               "recovery_s"])
    for s in stepload:
        ws.append([s["step"], ", ".join(s["loads"]),
                   round(s["step_kva_start"], 2),
                   round(s["voltage_dip_pct"], 3), round(s["recovery_s"], 3)])
    ws = wb.create_sheet("Register")
    ws.append(["req_id", "document", "clause", "requirement", "value",
               "applies_to"])
    for r in register:
        ws.append(list(r))
    ws = wb.create_sheet("Findings")
    ws.append(["finding_id", "document", "location", "defect", "correction"])
    for r in findings:
        ws.append(list(r))
    wb.save(path_out)
    return path_out

"""Loop grade Div26: nilai in-memory (kode grader asli) + verifikasi run_grade.py.

Dua lapis, keduanya memakai kode grader asli — bukan metrik pengganti:

1. In-memory (:func:`grade_paras` / :func:`grade_docx`): parse paragraf
   dengan ``grade.parse_section`` + ``fidelity`` + ``eval_assertion`` +
   ``run_sim_checks`` dari workbook, persis seperti ``grade()`` grader.
   Cepat, untuk iterasi saat menulis tabel keputusan.
2. Verifikasi luar (:func:`run_grade_zip`): bangun ``submission.zip``
   (docx + ``design_basis.xlsx``) lalu jalankan
   ``grading/verification/run_grade.py`` sebagai subproses dengan
   ``DIV26_SPLIT`` (``heldout`` bawaan). Inilah vonis yang dilaporkan.

Skor per section: ``0.20·p² + 0.50·G·O + 0.30·A·O``; P=0 bila fidelity
< 0,35 atau length_ratio > 2,5 atau tanpa PART headings.
"""
from __future__ import annotations

import io
import json
import os
import subprocess
import sys
from pathlib import Path

from .paths import default_grading_root


def load_grading(grading_root: str | Path | None = None) -> dict:
    """Muat data + fungsi grader asli. Kembalikan dict alat-alat grade."""
    gr = Path(grading_root) if grading_root else default_grading_root()
    if str(gr) not in sys.path:
        sys.path.insert(0, str(gr))
    from grading import format_checks as fc  # noqa: E402
    from grading.grade import (  # noqa: E402
        FIDELITY_MIN, LENGTH_RATIO_MAX, eval_assertion, fidelity,
        objective_credit, parse_section, read_workbook, register_matches,
        run_sim_checks, sections_sheet_lists)
    from grading.spec_text import norm  # noqa: E402
    from grading import sim_checks as sk  # noqa: E402

    data = gr / "grading/data"
    truth = json.loads((data / "truth.json").read_text())
    masters = json.loads((data / "master_index.json").read_text())
    fid = json.loads((data / "fidelity.json").read_text())
    return {
        "root": gr, "truth": truth, "masters": masters, "fid": fid,
        "fc": fc, "eval_assertion": eval_assertion, "fidelity": fidelity,
        "objective_credit": objective_credit, "parse_section": parse_section,
        "read_workbook": read_workbook, "register_matches": register_matches,
        "run_sim_checks": run_sim_checks,
        "sections_sheet_lists": sections_sheet_lists,
        "FIDELITY_MIN": FIDELITY_MIN, "LENGTH_RATIO_MAX": LENGTH_RATIO_MAX,
        "norm": norm, "sk": sk,
    }


def load_workbook_sim(workbook_path: str | Path, g: dict) -> tuple[dict, dict, dict, dict]:
    """Baca workbook + jalankan sim checks. Kembalikan (wb, sim_fams, sim_obj, ctx)."""
    wb = g["read_workbook"](io.BytesIO(Path(workbook_path).read_bytes()))
    sim_fams, sim_obj, _sim_det = g["run_sim_checks"](wb, g["truth"])
    sk = g["sk"]
    design = sk.declared_design(wb.get("feeders", []))
    study = sk.check_shortcircuit(wb.get("shortcircuit", []), design)
    for k, v in study.items():
        if k.isupper():
            sim_fams[k] = bool(v)
    ctx = {"fc": study.get("fc", {}), "design": design}
    return wb, sim_fams, sim_obj, ctx


def grade_paras(
    sec_no: str,
    paras: list[str],
    workbook_path: str | Path,
    grading_root: str | Path | None = None,
    g: dict | None = None,
) -> dict:
    """Nilai satu section dari daftar teks paragraf (in-memory, grader asli)."""
    g = g or load_grading(grading_root)
    wb, sim_fams, sim_obj, ctx = load_workbook_sim(workbook_path, g)
    return grade_paras_with_wb(sec_no, paras, wb, sim_fams, sim_obj, ctx, g)


def grade_paras_with_wb(sec_no, paras, wb, sim_fams, sim_obj, ctx, g) -> dict:
    item = sec_no
    truth, masters, fid = g["truth"], g["masters"], g["fid"]
    fc = g["fc"]
    sec = g["parse_section"](paras)
    cov, ratio = g["fidelity"](sec, fid.get(item))
    rec = {"fidelity": round(cov, 3), "length_ratio": round(ratio, 2),
           "parts_found": sec.parts_found, "n_articles": len(sec.articles),
           "n_paras": len(paras), "words": sum(len(p.split()) for p in paras)}
    if not sec.parts_found or cov < g["FIDELITY_MIN"] or ratio > g["LENGTH_RATIO_MAX"]:
        rec.update({"P": 0, "score": 0.0, "gate": "fidelity/length/parts"})
        return rec
    master = masters.get(item)
    results = {}
    results["FMT_STRUCTURE"] = fc.fmt_structure(sec, master, item)
    results["FMT_ISSUABLE"] = fc.fmt_issuable(sec)
    results["FMT_TAILORING"] = fc.fmt_tailoring(sec, master)
    results["FMT_NO_UFC"] = fc.fmt_no_ufc(sec)
    results["FMT_REFERENCES"] = fc.fmt_references(sec, master)
    results["FMT_SUBMITTALS"] = fc.fmt_submittals(sec)
    results["FMT_XREF"] = fc.fmt_xref(sec, truth["project_sections"])
    results["SECTION_SET"] = (g["sections_sheet_lists"](wb, item), "listed on Sections sheet")
    pkg = {"sections": {item: sec}, "duplicates": [], "workbook": wb}
    by_family: dict[str, list] = {}
    credits: list[float] = []
    n_assert = 0
    for a in truth["assertions"]:
        if a["section"] != item:
            continue
        n_assert += 1
        ok, info = g["eval_assertion"](a, sec, pkg, ctx)
        by_family.setdefault(a["family"], []).append((a["id"], ok, info))
        c = g["objective_credit"](a, sec, ctx) if ok else None
        if a.get("objective"):
            credits.append(c if c is not None else 0.0)
    for f, lst in by_family.items():
        bad = [(i, inf) for i, ok, inf in lst if not ok]
        results[f] = (not bad, f"failed {len(bad)}/{len(lst)}: {[b[0] for b in bad[:4]]}" if bad else "")
    sim_map = truth.get("sim_families", {})
    for f, spec in sim_map.items():
        if spec.get("section") == item or item in spec.get("sections", []):
            results[f] = (sim_fams.get(f, False), f"re-simulated: {f}")
    fams = truth["families"]

    def _w(f):
        return float(fams.get(f, {}).get("weight", 1.0))

    wsum = sum(_w(f) for f in results) or 1.0
    passed = sum(1 for ok, _ in results.values() if ok)
    hard_ok = all(ok for f, (ok, _) in results.items() if fams.get(f, {}).get("tag") == "hard")
    all_ok = passed == len(results)
    oname = truth.get("sim_objectives", {}).get(item)
    if oname:
        credits.append(sim_obj[oname])
    O = (sum(credits) / len(credits)) if credits else 1.0
    reg_missing = [r["req_id"] for r in truth["register"]
                   if r.get("hard") and not g["register_matches"](wb, r)]
    binds_missing = [r for r in truth["register"]
                     if r.get("hard") and item in r.get("binds", [])
                     and r["req_id"] in reg_missing]
    if binds_missing:
        O = 0.0
    p = sum(_w(f) for f, (ok, _) in results.items() if ok) / wsum
    G, A = int(hard_ok), int(all_ok)
    s = 0.20 * p * p + 0.50 * G * O + 0.30 * A * O
    rec.update({"P": 1, "p": round(p, 4), "G": G, "A": A, "O": round(O, 4),
                "score": round(s, 4), "n_families": len(results),
                "n_assertions": n_assert,
                "families": {f: {"ok": ok, "tag": fams.get(f, {}).get("tag", "soft"),
                                 "detail": d[:160]}
                             for f, (ok, d) in results.items()},
                "assert_fail_by_family": {f: [i for i, ok, _ in lst if not ok]
                                          for f, lst in by_family.items()
                                          if any(not ok for _, ok, _ in lst)}})
    return rec


def grade_docx(
    docx_path: str | Path,
    section_id: str,
    workbook_path: str | Path,
    grading_root: str | Path | None = None,
    g: dict | None = None,
) -> dict:
    """Nilai docx yang sudah dibangun (baca ulang lewat reader grader)."""
    g = g or load_grading(grading_root)
    gr = g["root"]
    if str(gr) not in sys.path:
        sys.path.insert(0, str(gr))
    from grading.docx_io import read_docx

    texts = [d["text"] for d in read_docx(docx_path)]
    return grade_paras(section_id, texts, workbook_path, grading_root, g)


def run_grade_zip(
    zip_path: str | Path,
    split: str = "heldout",
    grading_root: str | Path | None = None,
    metrics_out: str | Path | None = None,
    artifacts_out: str | Path | None = None,
) -> dict:
    """Jalankan run_grade.py asli pada submission.zip. Kembalikan metrics dict."""
    gr = Path(grading_root) if grading_root else default_grading_root()
    runner = gr / "grading/verification/run_grade.py"
    env = dict(os.environ)
    env["DIV26_SPLIT"] = split
    cmd = [sys.executable, str(runner), str(zip_path), "--no-judge"]
    if metrics_out:
        cmd += ["--metrics-out", str(metrics_out)]
    if artifacts_out:
        cmd += ["--artifacts-out", str(artifacts_out)]
    p = subprocess.run(cmd, capture_output=True, text=True, env=env, timeout=900)
    if metrics_out and Path(metrics_out).exists():
        return json.loads(Path(metrics_out).read_text())
    try:
        return json.loads(p.stdout.strip().splitlines()[-1])
    except Exception:
        return {"combined_score": 0.0, "exec_status": "ERR_EXEC",
                "error": (p.stdout + p.stderr)[-500:]}

"""Tes regresi mv-conveyance-study lawan grader NYATA tugas.

Jalankan: ~/workspace/agent-harness-ple/venv-solver/bin/python \\
    ~/workspace/agent-harness-ple/solvers/tests/test_mv_conveyance.py

Membangun ulang solver dari korpus mentah (tanpa membaca data grading),
menulis workbook ke folder sementara, lalu memeriksa:
  1. 7 item x semua conveyance dievaluasi (34 baris Alternatives).
  2. Tepat 1 recommended per item; rekomendasi = termurah di antara yang
     admissible (dinilai ulang dari angka Alternatives).
  3. Rumus LIVE hadir di Alternatives (K..U) dan LaborRates (loaded_rate),
     mengacu ke sel Markups yang benar.
  4. Roll-up konsisten: rantai markup dihitung ulang dari Takeoff
     (direct = labor+equipment+material+subcontract) dan dibandingkan
     dengan total_project_cost_usd engine (toleransi 0,5%).
  5. Hard checks solver bersih (check_all kosong) + struktur sheet lengkap
     (Segments hanya route rekomendasi, Pulls terisi, Register 41 baris,
     Findings 7 baris).
Keluar 0 bila semua butir lolos, 1 bila ada yang gagal.
"""
from __future__ import annotations

import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "solvers"))

import openpyxl  # noqa: E402

from mv_conveyance.corpus import load_corpus  # noqa: E402
from mv_conveyance.engine import Engine  # noqa: E402
from mv_conveyance.designs import routes, finalize_designs, RECOMMENDED, admissible  # noqa: E402
from mv_conveyance.checks import check_all  # noqa: E402
from mv_conveyance.workbook import build  # noqa: E402

TASK = ROOT / "tasks-dev/tasks/mv-conveyance-study/environment/filesystem/final_batch4__electrical_task12_conveyance_study__blind"
ITEMS = ["C01", "C02", "C03", "C04", "C05", "C06", "C07"]
EXPECTED_TYPES = {"C05": {"RMC", "EMT", "TRAY-EN", "TRAY-LD"}}
OUTDOOR = {"CEDB", "UEDB", "DBC", "HDD", "OH"}

ROWS = []


def item(name, got, want, rel=1e-9, absol=0.0):
    if isinstance(got, str) or isinstance(want, str):
        ok = got == want
        ROWS.append((name, got, want, 0.0 if ok else 100.0, rel, ok))
        return ok
    if want == 0:
        ok = abs(got - want) <= max(absol, 1e-12)
        pct = 0.0 if ok else float("inf")
    else:
        pct = abs(got - want) / abs(want) * 100.0
        ok = abs(got - want) <= max(absol, rel * abs(want))
    ROWS.append((name, got, want, pct, rel, ok))
    return ok


def item_bool(name, got, want=True):
    ok = bool(got) == bool(want)
    ROWS.append((name, float(bool(got)), float(bool(want)), 0.0 if ok else 100.0, 0.0, ok))
    return ok


def main():
    C = load_corpus(str(TASK))
    e = Engine(C)
    R = routes()
    R, sets_by_item = finalize_designs(e, R)
    for it in R:
        for typ, d in R[it].items():
            d["type"] = typ

    # 1. semua conveyance dievaluasi per item
    for it in ITEMS:
        want = EXPECTED_TYPES.get(it, OUTDOOR)
        item_bool(f"{it} conveyances evaluated", set(R[it]) == want)
        for typ in want:
            adm, _, _ = admissible(e, it, typ, R[it][typ])
            item_bool(f"{it}/{typ} admissible evaluated (bool)", isinstance(adm, bool))

    # 5a. hard checks solver bersih
    errs = check_all(e, R, sets_by_item)
    item("hard check failures", sum(len(v) for v in errs.values()), 0)

    with tempfile.TemporaryDirectory(prefix="mv-test-") as td:
        res = build(e, R, sets_by_item, td)
        wb = openpyxl.load_workbook(Path(td) / "conveyance_study.xlsx", data_only=False)
        alt = wb["Alternatives"]
        rows = list(alt.iter_rows(min_row=2, values_only=False))
        item("Alternatives rows", len(rows), 34)
        # 2. tepat 1 recommended per item; termurah di antara admissible
        rec = {}
        for r in rows:
            vals = [c.value for c in r]
            if vals[21] == "Y":
                rec.setdefault(vals[0], []).append(vals[1])
        for it in ITEMS:
            item(f"{it} exactly one recommended", len(rec.get(it, [])), 1)
            if rec.get(it):
                item(f"{it} recommended matches RECOMMENDED", rec[it][0], RECOMMENDED[it])
        # cheapest admissible per item (TPC dihitung ulang dari rantai markup)
        mk = {wb["Markups"].cell(row=i, column=1).value: wb["Markups"].cell(row=i, column=2).value
              for i in range(2, 11)}
        jooh, hooh, profit = mk["jooh_pct"], mk["hooh_pct"], mk["profit_pct"]
        bond, esc, cont, sioh = mk["bond_rate_pct"], mk["escalation_factor"], mk["contingency_pct"], mk["sioh_pct"]
        tpc = {}
        for r in rows:
            vals = [c.value for c in r]
            direct = vals[6] + vals[7] + vals[8] + vals[9]
            sub = direct * (1 + jooh / 100) * (1 + hooh / 100) * (1 + profit / 100)
            sub += sub * bond / 100
            contract = sub * esc
            t = contract * (1 + cont / 100) * (1 + sioh / 100)
            tpc[(vals[0], vals[1])] = t
            # 4. roll-up konsisten dengan engine (0,5%)
            eng = res["rollups"][(vals[0], vals[1])]["tpc"]
            item(f"rollup {vals[0]}/{vals[1]}", t, eng, rel=0.005)
        for it in ITEMS:
            adm = [t for (i, t), v in tpc.items() if i == it
                   and next(r for r in rows if r[0].value == i and r[1].value == t)[2].value == "Y"]
            cheapest = min(adm, key=lambda t: tpc[(it, t)])
            item(f"{it} recommended is cheapest admissible", cheapest, RECOMMENDED[it])

        # 3. rumus live
        n_formula = 0
        for r in rows:
            for col in range(11, 22):
                v = r[col - 1].value
                if isinstance(v, str) and v.startswith("="):
                    n_formula += 1
        item("Alternatives live formulas K..U", n_formula, 34 * 11)
        lr = wb["LaborRates"]
        n_lr = sum(1 for row in lr.iter_rows(min_row=2)
                   if isinstance(row[6].value, str) and row[6].value.startswith("="))
        item("LaborRates live loaded_rate formulas", n_lr, lr.max_row - 1)
        # formula mengacu ke Markups (kolom markup: L..P dan R..S)
        item_bool("Alternatives formulas reference Markups",
                  all("Markups!" in str(r[c - 1].value)
                      for r in rows for c in list(range(12, 17)) + [18, 19]))

        # 5b. struktur sheet
        item("Items rows", wb["Items"].max_row - 1, 7)
        seg_items = {r[0].value for r in wb["Segments"].iter_rows(min_row=2)}
        item_bool("Segments only recommended items", seg_items == set(ITEMS))
        item_bool("Pulls non-empty", wb["Pulls"].max_row > 1)
        item("Register rows", wb["Register"].max_row - 1, 41)
        item("Findings rows", wb["Findings"].max_row - 1, 7)
        item_bool("zip written", Path(res["zip"]).is_file())

    bad = [r for r in ROWS if not r[5]]
    print(f"mv-conveyance: {len(ROWS) - len(bad)}/{len(ROWS)} checks passed")
    for name, got, want, pct, rel, ok in bad:
        print(f"  FAIL {name}: got {got!r} want {want!r} ({pct:.2f}%)")
    return 0 if not bad else 1


if __name__ == "__main__":
    sys.exit(main())

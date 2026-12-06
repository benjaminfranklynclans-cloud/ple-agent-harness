"""Deterministic solver for mv-conveyance-study.

Usage: python -m solvers.mv_conveyance.solve [--out DIR]
Loads the corpus, builds the designs, verifies them against the hard rules,
writes conveyance_study.xlsx + conveyance_study_report.md + submission.zip.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
WORK = Path(__file__).resolve().parents[2]
TASK = WORK / "tasks-dev/tasks/mv-conveyance-study/environment/filesystem/final_batch4__electrical_task12_conveyance_study__blind"

sys.path.insert(0, str(WORK / "solvers"))

from mv_conveyance.corpus import load_corpus  # noqa: E402
from mv_conveyance.engine import Engine  # noqa: E402
from mv_conveyance.designs import routes, finalize_designs, RECOMMENDED  # noqa: E402
from mv_conveyance.checks import check_all  # noqa: E402
from mv_conveyance.workbook import build  # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=str(WORK / "solvers/mv_conveyance/out"))
    ap.add_argument("--corpus", default=str(TASK))
    args = ap.parse_args()
    C = load_corpus(args.corpus)
    e = Engine(C)
    R = routes()
    R, sets_by_item = finalize_designs(e, R)
    for item in R:
        for typ, d in R[item].items():
            d["type"] = typ
    errs = check_all(e, R, sets_by_item)
    if errs:
        for (item, typ), lst in sorted(errs.items()):
            for rule, detail in lst:
                print(f"CHECK FAIL {item} {typ} {rule}: {detail}")
        print(f"{sum(len(v) for v in errs.values())} check failures; workbook NOT written")
        return 1
    print("checks: all designs clean")
    res = build(e, R, sets_by_item, args.out)
    for item in ["C01", "C02", "C03", "C04", "C05", "C06", "C07"]:
        ru = res["rollups"][(item, RECOMMENDED[item])]
        print(f"{item} {RECOMMENDED[item]} size={R[item][RECOMMENDED[item]]['size_ug']} "
              f"sets={R[item][RECOMMENDED[item]]['sets']} "
              f"oh={R[item][RECOMMENDED[item]].get('size_oh')} "
              f"TPC=${ru['tpc']:,.2f} ${ru['cost_per_lf']:,.2f}/LF")
    print("bond_rate_pct", round(100 * res["bond_rate"], 4))
    print("profit_pct", round(e.profit_pct(), 4), "escalation", round(e.escalation_factor(), 6))
    print("zip:", res["zip"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

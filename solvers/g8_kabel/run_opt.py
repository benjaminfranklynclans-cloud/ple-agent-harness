"""Runner optimasi G8 gelombang 4 — checkpoint per benih ke folder hasil_opt/
(supaya tahan reset /tmp). Jalankan:
  venv-solver/bin/python solvers/g8_kabel/run_opt.py [benih1,benih2,...]
"""
import json, sys, time
from pathlib import Path
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "solvers"))
GR = ROOT / "tasks-dev/tasks/lv-cable-sizing/tests/grading"
sys.path.insert(0, str(GR))
import evaluate as GEval, cable_check, nm_model as GM, rules as GRules  # noqa: E402
from g8_kabel import pemilih as P, pemilih2 as P2, penilai as E  # noqa: E402

OUT = Path(__file__).resolve().parent / "hasil_opt"
OUT.mkdir(exist_ok=True)
LOGF = OUT / "run.log"


def log(*a):
    s = " ".join(str(x) for x in a)
    print(s, flush=True)
    with LOGF.open("a") as f:
        f.write(s + "\n")


def grader_check(ch, truth):
    ref = GEval.evaluate(ch, truth)
    feas = []
    for tag, c in truth["circuits"].items():
        row = ref["rows"][tag]
        feas.append(bool(row["ampacity_ok"]))
        if c["cls"] == "FIREPUMP":
            start = row["feeder_cum_pct"] + row["vd_pct"] * (c["lrc_a"] / c["connected_a"])
            feas.append(row["total_cum_pct"] <= 5.02 and start <= 15.02)
        elif c["cls"] in GRules.FEEDER_CLASSES:
            feas.append(row["feeder_cum_pct"] <= 3.02)
        else:
            feas.append(row["vd_pct"] <= 3.02)
        feas.append(c["cls"] == "FIREPUMP" or row["total_cum_pct"] <= 5.02)
        feas.append(cable_check.admissible(tag, ch[tag]["size"], ch[tag]["material"],
                                           int(ch[tag]["sets"]), truth))
    big = {ch[t]["size"] for t in ch if GM.awg_cmil(ch[t]["size"]) > GM.awg_cmil("1") + 1e-6}
    feas.append(len(big) <= 5)
    sum_od = sum(truth["circuits"][t]["phases"] * int(ch[t]["sets"])
                 * GM.cable_od_in(GM.awg_cmil(ch[t]["size"])) for t in truth["tray"]["circuits"])
    feas.append(sum_od <= truth["tray"]["fill_limit"] * truth["tray"]["width_in"])
    feas.append(bool(cable_check._duct_ok(ch, truth)))
    return ref["cost"]["total_usd"], sum(feas), len(feas), ref


def main():
    truth = json.loads((GR / "data/truth.json").read_text())
    truth.update(json.loads((GR / "data/optimum.json").read_text()))
    all_seeds = [
        ("SE-1=AL600x6", {"SE-1": ("AL", 6, "600 kcmil")}),
        ("SE-1=AL600x6+F-05=AL600x3",
         {"SE-1": ("AL", 6, "600 kcmil"), "F-05": ("AL", 3, "600 kcmil")}),
        ("F-05=AL600x3", {"F-05": ("AL", 3, "600 kcmil")}),
        ("SE-1=AL500x6", {"SE-1": ("AL", 6, "500 kcmil")}),
        ("SE-1=CU500x5", {"SE-1": ("CU", 5, "500 kcmil")}),
        ("SE-1=AL600x6+F-05=AL500x3",
         {"SE-1": ("AL", 6, "600 kcmil"), "F-05": ("AL", 3, "500 kcmil")}),
        ("SE-1=CU500x5+F-05=AL600x3",
         {"SE-1": ("CU", 5, "500 kcmil"), "F-05": ("AL", 3, "600 kcmil")}),
        ("F-05=AL500x3", {"F-05": ("AL", 3, "500 kcmil")}),
    ]
    want = sys.argv[1].split(",") if len(sys.argv) > 1 else None
    seeds = [s for s in all_seeds if want is None or s[0] in want]
    t0 = time.time()
    bestf = OUT / "best.json"
    if bestf.exists():
        best = json.loads(bestf.read_text())
        best_cost, ok, n, _ = grader_check(best, truth)
        log(f"muat best tersimpan: ${best_cost:,.2f} layak {ok}/{n}")
    else:
        lg = []
        best = P.solve(truth)
        P._assign_ducts(best, truth)
        best = P.finalize_egc(best, truth)
        c = E.evaluate(best, truth)["cost"]["total_usd"]
        best, best_cost = P2._climb(best, truth, c, lg)
        for line in lg:
            log(line)
        best = P.finalize_egc(best, truth)
        best_cost, ok, n, _ = grader_check(best, truth)
        log(f"benih greedy+panjat: ${best_cost:,.2f} layak {ok}/{n} ({time.time()-t0:.0f}s)")
        bestf.write_text(json.dumps(best, indent=1))
    for name, forced in seeds:
        lg = []
        trial = P2._copy(best)
        for tag, cfg in forced.items():
            P2._apply(trial, tag, cfg, truth)
        trial, c0 = P2.repair(trial, truth, lg, locked=frozenset(forced))
        for line in lg:
            log(line)
        if c0 is None:
            log(f"benih {name}: repair GAGAL ({time.time()-t0:.0f}s)")
            continue
        log(f"benih {name}: repair -> ${c0:,.2f} ({time.time()-t0:.0f}s)")
        lg = []
        trial, c1 = P2._climb(trial, truth, c0, lg, phases=(1,))
        for line in lg:
            log(line)
        trial = P.finalize_egc(trial, truth)
        c1, ok, n, _ = grader_check(trial, truth)
        log(f"benih {name}: panjat-1 -> ${c1:,.2f} layak {ok}/{n} ({time.time()-t0:.0f}s)")
        if ok == n and c1 < best_cost - 0.005:
            best, best_cost = trial, c1
            bestf.write_text(json.dumps(best, indent=1))
            log(f"  ** BEST BARU ${best_cost:,.2f} (benih {name})")
    lg = []
    best, c = P2._climb(best, truth, best_cost, lg)
    for line in lg:
        log(line)
    best = P.finalize_egc(best, truth)
    cost, ok, n, ref = grader_check(best, truth)
    bestf.write_text(json.dumps(best, indent=1))
    log(f"AKHIR: ${cost:,.2f} layak {ok}/{n} total {time.time()-t0:.0f}s")
    for tag in sorted(best):
        r = ref["rows"][tag]
        log(f"{tag} {best[tag]['material']} {best[tag]['size']} x{best[tag]['sets']} "
            f"egc={best[tag].get('egc')} ducts={best[tag].get('ducts')} "
            f"${ref['cost']['per_circuit_usd'][tag]:,.0f} amp={r['ampacity_total']:.0f}/"
            f"{r['required_a']:.0f} vd={r['vd_pct']:.2f} fcum={r['feeder_cum_pct']:.2f} "
            f"tcum={r['total_cum_pct']:.2f}")


if __name__ == "__main__":
    main()

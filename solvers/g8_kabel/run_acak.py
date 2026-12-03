"""Putaran perturbasi deterministik dari best.json: paksa 1-3 sirkuit mahal ke
konfigurasi acak-lain (seed tetap), repair, panjat fase-1, simpan bila lebih baik."""
import json, random, sys, time
from pathlib import Path
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "solvers"))
GR = ROOT / "tasks-dev/tasks/lv-cable-sizing/tests/grading"
sys.path.insert(0, str(GR))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from g8_kabel import pemilih as P, pemilih2 as P2, penilai as E  # noqa: E402
from run_opt import grader_check, log  # noqa: E402

truth = json.loads((GR / "data/truth.json").read_text())
truth.update(json.loads((GR / "data/optimum.json").read_text()))
OUT = Path(__file__).resolve().parent / "hasil_opt"
best = json.loads((OUT / "best.json").read_text())
best_cost, ok, n, ref = grader_check(best, truth)
log(f"acak mulai: ${best_cost:,.2f} {ok}/{n}")
top = sorted(best, key=lambda t: -ref["cost"]["per_circuit_usd"][t])[:12]
rng = random.Random(20261203)
N = int(sys.argv[1]) if len(sys.argv) > 1 else 12
for it in range(N):
    t0 = time.time()
    trial = P2._copy(best)
    k = rng.choice((1, 2, 2, 3))
    forced = {}
    for tag in rng.sample(top, k):
        cfgs = [c for c in P2._configs(tag, truth)
                if c != (trial[tag]["material"], int(trial[tag]["sets"]), trial[tag]["size"])]
        forced[tag] = rng.choice(cfgs)
        P2._apply(trial, tag, forced[tag], truth)
    lg = []
    trial, c0 = P2.repair(trial, truth, lg)
    if c0 is None:
        log(f"iter {it}: paksa {forced} -> repair gagal ({time.time()-t0:.0f}s)")
        continue
    trial, _ = P2._climb(trial, truth, c0, [], phases=(1,))
    trial = P.finalize_egc(trial, truth)
    c1, ok, n, _ = grader_check(trial, truth)
    log(f"iter {it}: paksa {forced} -> ${c1:,.2f} layak {ok}/{n} ({time.time()-t0:.0f}s)")
    if ok == n and c1 < best_cost - 0.005:
        best, best_cost = trial, c1
        (OUT / "best.json").write_text(json.dumps(best, indent=1))
        log(f"  ** BEST BARU ${best_cost:,.2f}")
log(f"acak selesai: BEST ${best_cost:,.2f}")

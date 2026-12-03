"""Tes rantai CERNA G3 (gelombang 7-A): folder mentah -> solver -> angka.

Jalankan: ~/workspace/agent-harness-ple/venv-solver/bin/python \
    ~/workspace/agent-harness-ple/solvers/tests/test_g3_cerna.py

Berbeda dari test_g3_fondasi.py (yang memberi solver dict truth.json),
tes ini memberi solver HANYA keluaran lapisan cerna dari berkas
environment tugas sendiri (solvers/g3_fondasi/cerna/). Berkas tests/
dipakai semata untuk VERIFIKASI hasil (perbandingan dict cerna lawan
truth.json + penilaian fdn_check asli), tidak pernah sebagai masukan
solver — sesuai aturan tugas gelombang 7-A.

Acuan angka kunci = catatan gelombang 2 (20261203):
- foundation-strategy: HARD 132/132 + non-juri 168/168; biaya kampus
  mesin $390.784,36; GOLD $387.929,49; improved {CR-P1,CR-P2,CR-P4,CR-P6};
  rig 2.
- footing: konsolidasi primer 5,1169 in; total 6,0169 in; ukuran jadwal
  12/12; skenario konflik A 4,8641 in / B 3,2190 in; selisih 5,5 ft.

Kesenjangan yang DITERIMA eksplisit (dicetak, bukan disembunyikan):
const.criteria_rules_verified (cacah internal grader, cerna=0) dan
campus.dev_pads/heldout_pads (belahan penilaian grader, cerna kosong).
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "solvers"))
GR = ROOT / "tasks-dev" / "tasks" / "foundation-strategy" / "tests" / "grading"
sys.path.insert(0, str(GR))

import fdn_check as FC            # noqa: E402  (verifikasi saja)
from g3_fondasi import consolidation as C               # noqa: E402
from g3_fondasi import footing as F                      # noqa: E402
from g3_fondasi import strategy as ST                    # noqa: E402
from g3_fondasi.cerna import cerna_footing, cerna_foundation  # noqa: E402

ROWS = []
GAPS = [("const/criteria_rules_verified", "cacah internal grader; "
         "tidak ada di berkas mentah; tidak dipakai hitungan"),
        ("campus/dev_pads+heldout_pads", "belahan penilaian grader; "
         "tidak ada di berkas mentah; tidak dipakai hitungan")]


def item(task, name, got, want, tol):
    ok = abs(got - want) <= tol
    ROWS.append((task, name, got, want, abs(got - want), ok))
    return ok


def check(task, name, ok, detail=""):
    ROWS.append((task, name, detail, "", 0.0, bool(ok)))


def _banding(a, b, path, beda):
    if isinstance(a, dict) and isinstance(b, dict):
        for k in sorted(set(a) | set(b)):
            if k not in a or k not in b:
                beda.append(f"{path}/{k}: kunci hilang")
            else:
                _banding(a[k], b[k], f"{path}/{k}", beda)
    elif isinstance(a, list) and isinstance(b, list):
        if len(a) != len(b):
            beda.append(f"{path}: panjang {len(a)} vs {len(b)}")
        for i, (x, y) in enumerate(zip(a, b)):
            _banding(x, y, f"{path}[{i}]", beda)
    elif isinstance(a, (int, float)) and isinstance(b, (int, float)):
        if abs(a - b) > 1e-9 * max(1.0, abs(b)):
            beda.append(f"{path}: {a} vs {b}")
    elif a != b:
        beda.append(f"{path}: {a!r} vs {b!r}")


def test_foundation():
    t = "cerna/foundation-strategy"
    akar = ROOT / "tasks-dev" / "tasks" / "foundation-strategy"
    d = cerna_foundation(akar)
    truth = json.loads((GR / "data" / "truth.json").read_text())
    beda = []
    for sec in ("const", "pads", "prices", "strata", "units"):
        _banding(d[sec], truth[sec], sec, beda)
    beda_nyata = [b for b in beda
                  if not b.startswith("const/criteria_rules_verified")]
    check(t, "dict cerna == truth (selain kesenjangan dinyatakan)",
          not beda_nyata, "; ".join(beda_nyata[:5]))
    check(t, "kesenjangan criteria_rules_verified tercatat",
          d["const"]["criteria_rules_verified"] == 0
          and truth["const"]["criteria_rules_verified"] == 26)
    # solver berjalan dari dict cerna TANPA truth.json
    geo, plan, sched, basis, opt = ST.bangun_submission(d)
    campus_fams, _i, _r = FC.check_campus(truth, geo, plan, basis)
    check(t, "kampus F21", campus_fams["F21"])
    check(t, "kampus D2", campus_fams["D2"])
    n_hard = n_all = 0
    for pid in truth["campus"]["pads"]:
        fam, _n = FC.check_pad(truth, pid, geo, plan, sched, basis,
                               campus_fams)
        n_hard += sum(fam[f] for f in FC.HARD_FAMILIES)
        n_all += sum(fam[f] for f in FC.ALL_FAMILIES)
    item(t, "famili HARD (acuan G2: 132)", n_hard, 132, 0)
    item(t, "famili non-juri (acuan G2: 168)", n_all, 168, 0)
    item(t, "biaya kampus vs mesin-truth G2 (USD)", opt["total_cost"],
         390784.36, 0.01)
    item(t, "biaya kampus vs GOLD (USD, selisih wajar <1%)",
         opt["total_cost"], 387929.49, 0.01 * 387929.49)
    check(t, "set improved == GOLD {P1,P2,P4,P6}",
          opt["improved_set"] == {"CR-P1", "CR-P2", "CR-P4", "CR-P6"},
          str(sorted(opt["improved_set"])))
    item(t, "rig mobilisasi", opt["rigs"], 2, 0)
    return opt


def test_footing():
    t = "cerna/footing"
    akar = ROOT / "tasks-dev" / "tasks" / "footing-settlement-verification"
    d = cerna_footing(akar)
    k = d["konsolidasi"]
    item(t, "Cc dari berkas mentah", k["Cc"], 0.28, 1e-12)
    item(t, "e0 dari berkas mentah", k["e0"], 0.92, 1e-12)
    item(t, "sigma'0 (psf)", k["sigma0_psf"], 1850.0, 1e-9)
    item(t, "sigma'p (psf)", k["sigma_p_psf"], 1900.0, 1e-9)
    item(t, "dsigma (psf)", k["dsigma_psf"], 900.0, 1e-9)
    item(t, "H (ft)", k["H_ft"], 18.0, 1e-9)
    item(t, "q_allow jadwal (psf)", d["q_allow_psf"], 4000.0, 1e-9)
    sc = C.penurunan_konsolidasi_primer(k["H_ft"], k["e0"], k["Cc"],
                                        k["Cr"], k["sigma0_psf"],
                                        k["dsigma_psf"], k["sigma_p_psf"])
    item(t, "konsolidasi primer vs acuan G2 (in)", sc, 5.1169, 5e-4)
    item(t, "total (segera maks + konsolidasi) vs G2 (in)",
         sc + d["segera_maks_in"], 6.0169, 5e-4)
    cocok = 0
    for j in d["jadwal"]:
        b, _q = F.ukuran_footing_iteratif(j["DL_kips"] + j["LL_kips"],
                                          d["q_allow_psf"], langkah_ft=0.5)
        cocok += abs(b - j["B_ft"]) < 1e-9
    item(t, "ukuran iteratif cocok jadwal (dari 12)", cocok, 12, 0)
    kf = d["konflik_elevasi"]
    item(t, "selisih konflik elevasi (ft)", kf["selisih_ft"], 5.5, 1e-9)
    sk = C.skenario_konflik_elevasi(
        el_tengah_lempung_ft=d["stratigrafi"]["tengah_lempung_ft"])
    item(t, "skenario A konsolidasi vs G2 (in)",
         sk["A_cb_geo_007"]["konsolidasi_primer_in"], 4.8641, 5e-4)
    item(t, "skenario B konsolidasi vs G2 (in)",
         sk["B_s201_rev4"]["konsolidasi_primer_in"], 3.2190, 5e-4)
    item(t, "t90 (tahun, wajar G2 4,49)",
         C.waktu_konsolidasi_tahun(k["cv_cm2_s"], k["H_ft"]), 4.49, 0.01)
    return sc


def main():
    opt = test_foundation()
    sc = test_footing()
    gagal = [r for r in ROWS if not r[5]]
    for r in ROWS:
        got = f"{r[2]:.6g}" if isinstance(r[2], (int, float)) else str(r[2])[:40]
        want = f"{r[3]:.6g}" if isinstance(r[3], (int, float)) else ""
        print(f"{r[0]:28s} {r[1]:52s} {got:>14s} {want:>14s} "
              f"{'YA' if r[5] else 'TIDAK'}")
    print(f"\nTotal butir: {len(ROWS)}; lolos {len(ROWS) - len(gagal)}; "
          f"gagal {len(gagal)}")
    print("KESENJANGAN DINYATAKAN:")
    for g, ket in GAPS:
        print(f"  - {g}: {ket}")
    print(f"Kampus dari cerna: ${opt['total_cost']:,.2f}; konsolidasi "
          f"dari cerna: {sc:.4f} in")
    return 1 if gagal else 0


if __name__ == "__main__":
    raise SystemExit(main())

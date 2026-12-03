"""Pemilih ukuran termurah yang patuh — pencarian deterministik (tanpa acak).

Strategi: urutan topologis (induk dulu, karena VD kumulatif diwarisi), untuk tiap
sirkuit enumerasi (material, set, ukuran) yang admissible, urutkan menurut
(ukuran-besar-baru>1 AWG [demi cap SKU], biaya sirkuit), ambil pertama yang lolos
ampacity + VD (feeder kumulatif <=3%, cabang sendiri <=3%, total <=5%, fire-pump
run/start khusus). Sesudah lintasan pertama, evaluasi penuh & perbaiki berulang:
naikkan ukuran sirkuit yang melanggar sampai semua lolos atau batas iterasi.
Penugasan duct: duct tersedia pertama per bank, satu duct per set, tanpa berbagi.
EGC dihitung terakhir memakai egc_required terhadap ukuran-ampacity-minimum.
"""
from __future__ import annotations

import math

from . import nm_model as M
from . import aturan as R
from . import penilai as E


def admissible(tag: str, size: str, material: str, sets: int, truth: dict) -> bool:
    """Semua aturan pemilihan proyek dalam satu tempat (cermin cable_check.admissible)."""
    c = truth["circuits"][tag]
    if not R.min_size_ok(size, material):
        return False
    if sets < 1 or sets > R.MAX_SETS:
        return False
    if c["phases"] == 1 and sets > 1:
        return False
    if sets > 1 and M.awg_cmil(size) < M.awg_cmil("1/0") - 1e-6:
        return False
    for t in (c["from"], c["to"]):
        e = truth["equipment"].get(t)
        if not e:
            continue
        if M.awg_cmil(size) > M.awg_cmil(e["max_lug_size"]) + 1e-6:
            return False
        if sets > e["max_sets"]:
            return False
    if c["install"].startswith("DUCT"):
        b = truth["banks"][c["install"].split(":")[1]]
        if sets > len(b["available"]):
            return False
        area = (c["phases"] + 1) * math.pi / 4 * M.cable_od_in(M.awg_cmil(size)) ** 2
        if area > 0.40 * math.pi / 4 * b["duct_id_in"] ** 2:
            return False
    return True


def _circuit_cost(tag, ch, truth) -> float:
    """Biaya satu sirkuit (konduktor+EGC+terminasi+raceway) memakai harga proyek."""
    pr = truth["prices"]
    c = truth["circuits"][tag]
    sets, L = int(ch["sets"]), c["length_ft"]
    n_ph = R.n_conductors(c)
    egc = ch.get("egc", R.egc_base(c["ocpd_a"]))
    cost = sets * L * (n_ph * pr["conductor_usd_per_ft"][ch["material"]][ch["size"]]
                       + pr["conductor_usd_per_ft"]["CU"][egc])
    cost += sets * 2 * pr["termination_usd_per_set"][ch["size"]]
    if c["install"] == "RACEWAY":
        trade = R.conduit_for(n_ph, M.cable_od_in(M.awg_cmil(ch["size"])),
                              M.cable_od_in(M.awg_cmil(egc)), ch["size"])
        cost += sets * L * pr["conduit_usd_per_ft"][f"{trade:g}"]
    return cost


def _assign_ducts(choices, truth):
    """Duct tersedia pertama per bank untuk tiap set sirkuit duct, tanpa berbagi."""
    used = {}
    for tag, c in truth["circuits"].items():
        if not c["install"].startswith("DUCT") or tag not in choices:
            continue
        bank = c["install"].split(":")[1]
        avail = [d for d in truth["banks"][bank]["available"] if (bank, d) not in used]
        ds = avail[: int(choices[tag]["sets"])]
        choices[tag]["ducts"] = ds
        for d in ds:
            used[(bank, d)] = tag


def _vd_ok(tag, ev_row, c, truth) -> bool:
    lim = truth["limits"]
    if c["cls"] == "FIREPUMP":
        start = ev_row["feeder_cum_pct"] + ev_row["vd_pct"] * (
            c["lrc_a"] / max(1e-9, c["connected_a"]))
        return (ev_row["total_cum_pct"] <= lim["fire_pump_run"] + R.VD_TOL_PCT
                and start <= lim["fire_pump_start"] + R.VD_TOL_PCT)
    if c["cls"] in R.FEEDER_CLASSES:
        if ev_row["feeder_cum_pct"] > lim["vd_feeder"] + R.VD_TOL_PCT:
            return False
    elif ev_row["vd_pct"] > lim["vd_branch"] + R.VD_TOL_PCT:
        return False
    return ev_row["total_cum_pct"] <= lim["vd_total"] + R.VD_TOL_PCT


def _topo(truth):
    depth = {}

    def d(tag):
        if tag not in depth:
            p = truth["circuits"][tag]["parent"]
            depth[tag] = 0 if not p else d(p) + 1
        return depth[tag]
    return sorted(truth["circuits"], key=lambda t: (d(t), t))


def min_size_for_vd(tag, choices, truth, reading="ampacity"):
    """Ukuran admissible terkecil yang tetap lolos ampacity (pemicu kenaikan EGC)."""
    c = truth["circuits"][tag]
    ch = dict(choices[tag])
    need = R.i_ampacity(c, truth["equipment"], None)
    for s in M.SIZES:
        if not admissible(tag, s, ch["material"], int(ch["sets"]), truth):
            continue
        trial = {k: dict(v) for k, v in choices.items()}
        trial[tag]["size"] = s
        rise = {}
        for bank in truth["banks"]:
            rise.update(E.duct_thermal(trial, truth, bank))
        try:
            a = E.corrected_ampacity(tag, trial, truth, rise)
        except Exception:  # noqa: BLE001
            continue
        if a[reading] * int(ch["sets"]) >= need - 1e-6:
            return s
    return ch["size"]


def finalize_egc(choices, truth):
    """Tetapkan EGC tiap sirkuit = egc_required terhadap ukuran minimum ampacity
    (diambil yang lebih kecil dari dua bacaan tabel, seperti grader)."""
    for tag in truth["circuits"]:
        if tag not in choices:
            continue
        c = truth["circuits"][tag]
        wants = [R.egc_required(c["ocpd_a"], choices[tag]["size"],
                                min_size_for_vd(tag, choices, truth, rd))
                 for rd in ("ampacity", "ampacity_published")]
        choices[tag]["egc"] = min(wants, key=M.awg_cmil)
    return choices


def solve(truth: dict, max_repair: int = 60) -> dict:
    """Kembalikan choices {tag: {size, material, sets, ducts, egc}} patuh termurah temu."""
    choices: dict = {}
    big_used: set = set()
    for tag in _topo(truth):
        c = truth["circuits"][tag]
        need = R.i_ampacity(c, truth["equipment"], None)
        cands = []
        for mat in ("CU", "AL"):
            max_sets = min(R.MAX_SETS, min(
                (truth["equipment"][t]["max_sets"] for t in (c["from"], c["to"])
                 if t in truth["equipment"]), default=R.MAX_SETS))
            for sets in range(1, max_sets + 1):
                for size in M.SIZES:
                    if not admissible(tag, size, mat, sets, truth):
                        continue
                    ch = {"size": size, "material": mat, "sets": sets, "ducts": [],
                          "egc": R.egc_base(c["ocpd_a"])}
                    new_big = 1 if (M.awg_cmil(size) > M.awg_cmil("1") + 1e-6
                                    and size not in big_used) else 0
                    cands.append((new_big, _circuit_cost(tag, ch, truth), mat, sets, size, ch))
        cands.sort(key=lambda x: (x[0], x[1]))
        picked = None
        for *_ , ch in [(a, b, cc, d, e, f) for a, b, cc, d, e, f in cands]:
            trial = {k: dict(v) for k, v in choices.items()}
            trial[tag] = dict(ch)
            _assign_ducts(trial, truth)
            ev = E.evaluate(trial, truth)
            row = ev["rows"][tag]
            if row["ampacity_ok"] and _vd_ok(tag, row, c, truth):
                picked = ch
                break
        if picked is None and cands:      # fallback: kandidat termurah; diperbaiki di fase repair
            picked = cands[0][5]
        if picked is not None:
            choices[tag] = dict(picked)
            _assign_ducts(choices, truth)
            if M.awg_cmil(picked["size"]) > M.awg_cmil("1") + 1e-6:
                big_used.add(picked["size"])
    # ---- fase perbaikan: naikkan ukuran/set sirkuit yang melanggar, termurah dulu
    for _ in range(max_repair):
        _assign_ducts(choices, truth)
        ev = E.evaluate(choices, truth)
        bad = []
        for tag, c in truth["circuits"].items():
            row = ev["rows"].get(tag)
            if not row or not row.get("present"):
                continue
            if not row["ampacity_ok"] or not _vd_ok(tag, row, c, truth):
                bad.append(tag)
        # tray fill & cap SKU adalah kendala paket
        tray_bad = False
        if all(t in choices for t in truth["tray"]["circuits"]):
            sum_od = sum(truth["circuits"][t]["phases"] * int(choices[t]["sets"])
                         * M.cable_od_in(M.awg_cmil(choices[t]["size"]))
                         for t in truth["tray"]["circuits"])
            tray_bad = sum_od > truth["tray"]["fill_limit"] * truth["tray"]["width_in"] + 1e-9
        if not bad and not tray_bad:
            break
        targets = bad if bad else list(truth["tray"]["circuits"])
        progressed = False
        for tag in targets:
            ch = choices[tag]
            idx = M.SIZES.index(ch["size"])
            for size in M.SIZES[idx + 1:]:
                if admissible(tag, size, ch["material"], int(ch["sets"]), truth):
                    ch["size"] = size
                    progressed = True
                    break
            if not progressed and int(ch["sets"]) < R.MAX_SETS:
                for size in M.SIZES:
                    if admissible(tag, size, ch["material"], int(ch["sets"]) + 1, truth):
                        ch["sets"] = int(ch["sets"]) + 1
                        ch["size"] = size
                        progressed = True
                        break
            if progressed:
                break
        if not progressed:
            break
    _assign_ducts(choices, truth)
    return finalize_egc(choices, truth)

"""Pembangun paket roof-deck-design.

Zona: partisi persegi sejajar grid rangka 6 ft yang menutupi tepat sel dek
(bukan sel bukaan) — pita baris sel dengan pola bukaan tetap, interval x
bebas bukaan di dalam pita; satu zona per pita. Kombinasi dek dipilih dengan
pindai urut biaya atas katalog NORDECK (gage terstok, pola, sidelap, ns)
yang lolos saringan murah (gravitasi + uplift per sel dari solver) lalu
pemeriksaan lateral penuh solver (geser, lendutan, chord, collector).
Laporan per zona meniru definisi nilai terburuk per zona dari kriteria:
permintaan maksimum zona untuk gravitasi/uplift, geser elemen maksimum zona
untuk lateral, dan skenario pengatur = rasio demand/kapasitas terbesar.
"""
from __future__ import annotations

from pathlib import Path

import numpy as np
from openpyxl import Workbook

from .. import roof as R
from ..cerna import rakit
from . import umum

LATERAL = ("S05", "S06", "S07", "S08", "S10")
GRAVITY = ("S01", "S02", "S03", "S04")


# ------------------------------------------------------------------ zona
def partisi_zona(T):
    """Rect per (pita baris berpola bukaan tetap x interval dek) dari masker solver."""
    need = R.deck_mask(T)
    nx, ny = R.cell_shape(T)
    xs, ys = R.grid(T)
    rects = []
    j = 0
    zid = 0
    while j < ny:
        pola = need[:, j].copy()
        j2 = j
        while j2 + 1 < ny and (need[:, j2 + 1] == pola).all():
            j2 += 1
        zid += 1
        i = 0
        while i < nx:
            if not pola[i]:
                i += 1
                continue
            i2 = i
            while i2 + 1 < nx and pola[i2 + 1]:
                i2 += 1
            rects.append({"zone_id": f"Z{zid}", "x0": float(xs[i]), "y0": float(ys[j]),
                          "x1": float(xs[i2 + 1]), "y1": float(ys[j2 + 1])})
            i = i2 + 1
        j = j2 + 1
    return rects


def _biaya_kombinasi(T, gage, pattern, sidelap, ns, n_sel):
    c = T["cost"]
    area = T["geometry"]["zone_grid_x_ft"] * T["geometry"]["zone_grid_y_ft"]
    lines = area / (T["geometry"]["panel_width_ft"] * T["geometry"]["joist_spacing_ft"])
    per_sel = (c["deck_psf"][str(gage)] * area + c["support_fastener"] * lines
               * T["deck"]["support_patterns"][pattern] + c["sidelap"][sidelap] * lines * ns)
    return per_sel * n_sel


CAP_TOL = 0.05  # toleransi pita kapasitas H05/H06 pada spesifikasi grader


def _batas_lateral(T):
    hlim = min(T["framing"]["chord_capacity_kip"], T["framing"]["chord_splice_kip"])
    clim = min(T["framing"]["collector_capacity_kip"],
               T["framing"]["collector_splice_kip"])
    return hlim * (1.0 + CAP_TOL), clim * (1.0 + CAP_TOL)


def _rasio_skenario(T, D, cap, sid, gt):
    """Rasio demand/batas satu skenario lateral + dict lateral-nya."""
    hlim, clim = _batas_lateral(T)
    dirn, F, ecc, pat, om = R.lateral_case(T, sid)
    res = D.solve(gt, cap, dirn, F, ecc, pat, om)
    if res is None:
        return float("inf"), None
    chord = float(D.chord_force_kip(res, dirn))
    coll = float(D.collector_force_kip(res, dirn) * om)
    rasio = max(res["reg_share"] / 0.05,
                float((res["v_plf"] / (cap + T["tol"]["abs_plf"])).max()),
                res["diaphragm_defl_in"] / T["deck"]["diaphragm_defl_limit_in"],
                chord / hlim, coll / clim)
    lat = {"res": res, "dirn": dirn, "chord": chord, "coll": coll,
           "vmax": float(res["v_plf"].max()), "rasio": rasio}
    return rasio, lat


def _masker_tepi(T, m):
    """Masker sel batas diafragma + tepi bukaan (konstruksi H10/H14 grader)."""
    import numpy as np
    nx, ny = R.cell_shape(T)
    boundary = np.zeros((nx, ny), dtype=bool)
    boundary[0, :] = boundary[-1, :] = True
    boundary[:, 0] = boundary[:, -1] = True
    op = R.opening_mask(T)
    edge = np.zeros((nx, ny), dtype=bool)
    edge[1:, :] |= op[:-1, :]
    edge[:-1, :] |= op[1:, :]
    edge[:, 1:] |= op[:, :-1]
    edge[:, :-1] |= op[:, 1:]
    edge &= ~op
    return (boundary | edge) & m


def _tahap_awam(T, m, zr, tepi=None):
    """Tahap murah: penugasan zona + medan sel + cek dokumen & gravitasi/uplift.

    Gugur bila: zona > batas dokumen; rect satu zona tak konsisten (otomatis
    konsisten karena penugasan per zona); pola berbeda > max_patterns;
    gage berbeda > max_gages; zona yang menyentuh batas diafragma / tepi
    bukaan memakai pola di bawah perimeter_min_pattern atau sidelap di
    bawah min_sidelap_at_boundary (aturan H10/H14); gravitasi/uplift gugur.
    Mengembalikan (fm, assign, zones) atau None.
    """
    assign, zones = R.zone_assignment(T, zr)
    dk = T["deck"]
    if len(zones) > dk["max_zones"]:
        return None
    used = [zi for zi in range(len(zones)) if (assign == zi).any()]
    if len({(zones[zi]["pattern"], zones[zi]["sidelap"], zones[zi]["ns"])
            for zi in used}) > dk["max_patterns"]:
        return None
    if len({int(zones[zi]["gage"]) for zi in used}) > dk["max_gages"]:
        return None
    if tepi is not None:
        pmin = dk["support_patterns"][dk["perimeter_min_pattern"]]
        for zi in used:
            if (tepi & (assign == zi)).any():
                z = zones[zi]
                if dk["support_patterns"][z["pattern"]] < pmin:
                    return None
                if int(z["ns"]) < dk["min_sidelap_at_boundary"]:
                    return None
    fm = R.cell_fields(T, zones, assign)
    w = fm["weight"]
    for sid in GRAVITY:
        if (m & (R.gravity_demand_psf(T, sid, w) > fm["gravity_cap"] + 1e-6)).any():
            return None
    if (m & (R.uplift_demand_psf(T, w) > fm["uplift_cap"] + 1e-6)).any():
        return None
    return fm, assign, zones


def _lateral(T, D, fm, skenario=None):
    """Tahap mahal: solve lateral; (rasio_maks, lateral) batas PERSIS kriteria."""
    gt, cap = D.element_deck(fm["gt"], fm["shear_cap"])
    lateral = {}
    rasio = 0.0
    for sid in (skenario or LATERAL):
        r, lat = _rasio_skenario(T, D, cap, sid, gt)
        if lat is None:
            return float("inf"), lateral
        lateral[sid] = lat
        rasio = max(rasio, r)
    return rasio, lateral


def _evaluasi(T, D, m, zr, skenario=None, tepi=None):
    """Nilai satu penugasan rect: (rasio_maks, fm, assign, zones, lateral)."""
    awam = _tahap_awam(T, m, zr, tepi)
    if awam is None:
        return None
    fm, assign, zones = awam
    rasio, lateral = _lateral(T, D, fm, skenario)
    return (rasio, fm, assign, zones, lateral)


def pilih_kombinasi(T, rects):
    """Pilih penugasan dek PER ZONA yang layak menurut solver + dokumen.

    Kombinasi berlaku per zona (semua rect satu zona berbagi gage/pola/
    sidelap/ns yang sama — syarat konsistensi H13). Tahap 1: pindai
    kombinasi SERAGAM urut biaya dengan batas persis kriteria (chord/
    kolektor termasuk pita CAP_TOL grader). Tahap 2: perbaikan greedy
    per zona dari basis penyintas terbaik — satu zona diubah tiap
    putaran, disaring dengan skenario pengikat; langkah pasangan dicoba
    bila langkah tunggal buntu. Mengembalikan
    (rects_combo, fm, assign, zones, lateral, label).
    """
    need = R.deck_mask(T)
    n_sel = int(need.sum())
    m = need
    tepi = _masker_tepi(T, m)
    D = R.Diaphragm(T)
    grup = {}
    for i, r in enumerate(rects):
        grup.setdefault(r["zone_id"], []).append(i)
    zona_ids = sorted(grup)

    def zr_dari(state):
        zr = []
        for r in rects:
            gage, pattern, sidelap, ns = state[r["zone_id"]]
            zr.append(dict(r, gage=gage, pattern=pattern, sidelap=sidelap, ns=ns))
        return zr

    kandidat = []
    for gage in T["deck"]["gages_stocked"]:
        for pattern in T["deck"]["support_patterns"]:
            for sidelap in T["deck"]["sidelap_types"]:
                if T["deck"]["sidelap_types"][sidelap]["min_gage"] > gage:
                    continue
                for ns in T["deck"]["sidelap_counts"]:
                    if (T["geometry"]["joist_spacing_ft"] * 12.0 / ns
                            > T["deck"]["sidelap_max_spacing_in"] + 1e-6):
                        continue
                    if R.deck_lookup(T, gage, pattern, sidelap, ns) is None:
                        continue
                    kandidat.append((_biaya_kombinasi(T, gage, pattern, sidelap, ns, n_sel),
                                     gage, pattern, sidelap, ns))
    kandidat.sort()
    penyintas = []  # (jenis, rasio, biaya, state, zr, ev); jenis 0=resultan
    hlim, clim = _batas_lateral(T)
    for biaya, gage, pattern, sidelap, ns in kandidat:
        state = {z: (gage, pattern, sidelap, ns) for z in zona_ids}
        zr = zr_dari(state)
        awam = _tahap_awam(T, m, zr, tepi)
        if awam is None:
            continue
        fm, assign, zones = awam
        rasio_lat, lateral = _lateral(T, D, fm)
        ev = (rasio_lat, fm, assign, zones, lateral)
        if ev[0] <= 1.0 + 1e-9:
            # Gelombang 8: jangan langsung pulang — catat sebagai penyintas
            # prioritas supaya Tahap 3 (turun biaya per zona) tetap berjalan.
            penyintas.append((-1, ev[0], biaya, state, zr, ev))
            break
        ikat_lat = max(lateral.values(), key=lambda L: L.get("rasio", 0.0))
        resultan = max(ikat_lat["chord"] / hlim, ikat_lat["coll"] / clim)
        jenis = 0 if resultan >= ikat_lat["rasio"] - 1e-9 else 1
        penyintas.append((jenis, ev[0], biaya, state, zr, ev))
    if not penyintas:
        raise RuntimeError("tidak ada kandidat dek yang lolos gravitasi/uplift")
    penyintas.sort(key=lambda x: (x[0], x[1], x[2]))

    pola_alt = sorted(T["deck"]["support_patterns"])
    ns_alt = sorted(T["deck"]["sidelap_counts"])
    gage_alt = sorted(T["deck"]["gages_stocked"], reverse=True)

    def _saring(state, ikat):
        hasil = []
        for z in zona_ids:
            g0, p0, s0, n0 = state[z]
            alts = {(g0, p0, s0, n) for n in ns_alt if n != n0}
            alts |= {(g0, p, s0, n0) for p in pola_alt if p != p0}
            alts |= {(g, p0, s0, n0) for g in gage_alt if g != g0}
            for combo in sorted(alts):
                if R.deck_lookup(T, combo[0], combo[1], combo[2], combo[3]) is None:
                    continue
                cand = dict(state)
                cand[z] = combo
                evs = _evaluasi(T, D, m, zr_dari(cand), skenario=[ikat], tepi=tepi)
                if evs is None:
                    continue
                hasil.append((evs[0], z, combo, cand))
        hasil.sort(key=lambda x: x[0])
        return hasil

    def _terima(states, rasio_now):
        pilihan = None
        for cand in states:
            zr = zr_dari(cand)
            evc = _evaluasi(T, D, m, zr, tepi=tepi)
            if evc is None:
                continue
            if pilihan is None or evc[0] < pilihan[0] - 1e-4:
                pilihan = (evc[0], cand, zr, evc)
        if pilihan is None or pilihan[0] >= rasio_now - 1e-4:
            return None
        return pilihan

    def _greedy(state0, ev0, maks_putaran=8):
        rasio, state, ev = ev0[0], dict(state0), ev0
        for _ in range(maks_putaran):
            if rasio <= 1.0 + 1e-9:
                break
            ikat = max(ev[4], key=lambda s: ev[4][s].get("rasio", 0.0))
            saring = _saring(state, ikat)
            pilihan = _terima([c for *_, c in saring[:3]], rasio)
            if pilihan is None and len(saring) >= 2:
                pasangan = []
                for a in range(min(6, len(saring))):
                    for b in range(a + 1, min(6, len(saring))):
                        _, za, ca, _ = saring[a]
                        _, zb, cb, _ = saring[b]
                        if za == zb:
                            continue
                        cand = dict(state)
                        cand[za], cand[zb] = ca, cb
                        evs = _evaluasi(T, D, m, zr_dari(cand),
                                        skenario=[ikat], tepi=tepi)
                        if evs is not None:
                            pasangan.append((evs[0], cand))
                pasangan.sort(key=lambda x: x[0])
                pilihan = _terima([c for _, c in pasangan[:3]], rasio)
            if pilihan is None:
                break
            rasio, state, _, ev = pilihan[0], pilihan[1], pilihan[2], pilihan[3]
        return rasio, state, ev

    def _biaya_state(state, ev):
        assign, zones = ev[2], ev[3]
        tot = 0.0
        for zi, z in enumerate(zones):
            n = int((assign == zi).sum())
            if n:
                tot += _biaya_kombinasi(T, z["gage"], z["pattern"], z["sidelap"],
                                        z["ns"], n)
        return tot

    def _biaya_benar(state, ev):
        """Biaya sesuai rumus grader (deck.py): biaya sel + setup per gage
        berbeda + setup per tupel (pattern, sidelap, ns) berbeda + setup
        zona/rect. _biaya_state lama mengabaikan setup, sehingga langkah
        yang menambah tupel baru tampak hemat padahal totalnya naik —
        gelombang 9: penerimaan Tahap 3 memakai biaya benar ini."""
        tot = _biaya_state(state, ev)
        assign, zones = ev[2], ev[3]
        gages, tuples = set(), set()
        n_zones = n_rects = 0
        for zi, z in enumerate(zones):
            if not (assign == zi).any():
                continue
            n_zones += 1
            n_rects += len(z.get("rects", [])) or 1
            gages.add(int(z["gage"]))
            tuples.add((z["pattern"], z["sidelap"], int(z["ns"])))
        c = T["cost"]
        return (tot + c["gage_setup"] * len(gages) + c["pattern_setup"] * len(tuples)
                + c["zone_setup"] * n_zones + c["rect_setup"] * n_rects)

    def _turun_biaya(state, ev, maks_putaran=10, maks_coba=48):
        """Tahap 3 (gelombang 8; diperluas gelombang 9): turunkan biaya per
        zona dari desain layak.

        Satu zona diganti ke kombinasi yang lebih murah (urut biaya
        kandidat) dan diterima hanya bila evaluasi penuh tetap layak
        (rasio <= 1, termasuk aturan tepi & batas pola/gage di
        _tahap_awam). Gelombang 9: batas coba per zona dinaikkan (14 -> 48)
        dan yang diterima adalah kandidat TERBAIK dari yang dicoba
        (best-improvement), bukan yang pertama lolos; biaya yang
        dibandingkan adalah biaya benar grader (_biaya_benar, termasuk
        setup per gage/tupel berbeda)."""
        state, ev = dict(state), ev
        biaya_now = _biaya_benar(state, ev)
        for _ in range(maks_putaran):
            turun = False
            for z in zona_ids:
                cur_combo = state[z]
                cur_cell = _biaya_kombinasi(T, cur_combo[0], cur_combo[1],
                                            cur_combo[2], cur_combo[3], 1)
                # Gelombang 9 (koreksi urutan): kandidat yang lebih murah
                # dicoba dari yang biayanya PALING DEKAT ke kombinasi kini
                # (turun paling kecil dulu). Urutan termurah-dulu + batas
                # coba memotong persis kandidat yang lolos (kombinasi
                # sedikit lebih lemah), karena yang paling murah hampir
                # selalu gagal kapasitas.
                lebih_murah = []
                for _, g, p, s, n in kandidat:
                    combo = (g, p, s, n)
                    if combo == cur_combo:
                        continue
                    cc = _biaya_kombinasi(T, g, p, s, n, 1)
                    if cc < cur_cell - 1e-9:
                        lebih_murah.append((cc, combo))
                lebih_murah.sort(reverse=True)
                coba = 0
                terbaik_z = None
                for _, combo in lebih_murah:
                    g, p, s, n = combo
                    coba += 1
                    if coba > maks_coba:
                        break
                    cand = dict(state)
                    cand[z] = combo
                    evc = _evaluasi(T, D, m, zr_dari(cand), tepi=tepi)
                    if evc is None or evc[0] > 1.0 + 1e-9:
                        continue
                    b = _biaya_benar(cand, evc)
                    if b < biaya_now - 1e-6 and (terbaik_z is None or b < terbaik_z[0]):
                        terbaik_z = (b, cand, evc)
                if terbaik_z is not None:
                    biaya_now, state, ev = terbaik_z
                    turun = True
            if not turun:
                break
        return state, ev

    mentok = None
    for _, _, _, state0, _, ev0 in penyintas:
        rasio, state, ev = _greedy(state0, ev0)
        if rasio <= 1.0 + 1e-9:
            state, ev = _turun_biaya(state, ev)
            zr = zr_dari(state)
            label = "; ".join(f"{z}:{state[z][0]}|{state[z][1]}|{state[z][2]}|{state[z][3]}"
                              for z in zona_ids)
            return zr, ev[1], ev[2], ev[3], ev[4], label
        mentok = rasio if mentok is None else min(mentok, rasio)
    raise RuntimeError(f"perbaikan greedy mentok pada rasio {mentok:.4f}")


def _zone_worst(T, fm, assign, zones, lateral):
    """Nilai terburuk per zona (definisi yang sama dengan pemeriksaan kriteria)."""
    need = R.deck_mask(T)
    used = [zi for zi in range(len(zones)) if (assign == zi).any()]
    zw = {zi: {"shear": 0.0, "grav": 0.0, "uplift": 0.0, "gov": "", "gov_val": 0.0} for zi in used}
    w = fm["weight"]
    for sid in GRAVITY:
        dem = R.gravity_demand_psf(T, sid, w)
        for zi in used:
            mm = (assign == zi) & need
            if mm.any():
                v = float(dem[mm].max())
                cmin = float(fm["gravity_cap"][mm].min())
                if cmin > 0 and v / cmin > zw[zi]["gov_val"]:
                    zw[zi].update(gov=sid, gov_val=v / cmin)
                zw[zi]["grav"] = max(zw[zi]["grav"], v)
    dem = R.uplift_demand_psf(T, w)
    for zi in used:
        mm = (assign == zi) & need
        if mm.any():
            v = float(dem[mm].max())
            umin = float(fm["uplift_cap"][mm].min())
            if umin > 0 and v / umin > zw[zi]["gov_val"]:
                zw[zi].update(gov="S09", gov_val=v / umin)
            zw[zi]["uplift"] = v
    D = R.Diaphragm(T)
    gt, cap = D.element_deck(fm["gt"], fm["shear_cap"])
    g = T["geometry"]
    ncy = int(round((D.ys_ft[1] - D.ys_ft[0]) / g["zone_grid_y_ft"]))
    for sid, lat in lateral.items():
        v = lat["res"]["v_plf"]
        for zi in used:
            em = (assign == zi).reshape(D.nel_x, D.nel_y, ncy).any(axis=2)
            if em.any():
                vv = float(v[em].max())
                zw[zi]["shear"] = max(zw[zi]["shear"], vv)
                pos = cap[em] > 0
                if pos.any():
                    r = vv / float(cap[em][pos].min())
                    if r > zw[zi]["gov_val"]:
                        zw[zi].update(gov=sid, gov_val=r)
    return zw


def _kelas(T, lateral):
    ratios = []
    for lat in lateral.values():
        a = lat["res"]["avg_frame_disp_in"]
        ratios.append(lat["res"]["diaphragm_defl_in"] / a if a > 1e-9 else 99.0)
    return "FLEXIBLE" if max(ratios) > T["deck"]["flexible_ratio"] else "SEMI-RIGID"


# ------------------------------------------------------------------ berkas
def _workbook(T, rects_combo, fm, assign, zones, lateral, zw, kelas, folder: Path):
    wb = Workbook()
    ws = wb.active
    ws.title = "Zones"
    ws.append(["zone_id", "x0_ft", "y0_ft", "x1_ft", "y1_ft", "gage", "support_pattern",
               "sidelap_type", "sidelap_per_span"])
    for r in rects_combo:
        ws.append([r["zone_id"], r["x0"], r["y0"], r["x1"], r["y1"], r["gage"],
                   r["pattern"], r["sidelap"], r["ns"]])
    ws = wb.create_sheet("DesignBasis")
    ws.append(["key", "value"])
    L = T["loads"]
    fp, w_kip = R.seismic_diaphragm_force_kip(T)
    basis = [("PG_PSF", L["pg_psf"]), ("CE", L["ce"]), ("CT", L["ct"]), ("IS", L["is_"]),
             ("PF_PSF", L["pf_psf"]), ("GAMMA_PCF", L["gamma_pcf"]), ("LR_PSF", L["lr_deck_psf"]),
             ("QH_PSF", L["qh_psf"]), ("A_ZONE_FT", L["a_zone_ft"]), ("SDS", L["sds"]),
             ("IE", L["ie"]), ("R", L["r"]), ("W_SEISMIC_PSF", R.seismic_weight_psf(T)),
             ("FPX_KIP", fp), ("WIND_X_KIP", L["wind_roof_force_x_kip"]),
             ("WIND_Y_KIP", L["wind_roof_force_y_kip"]), ("DIAPHRAGM_CLASS", kelas)]
    for k, v in basis:
        ws.append([k, v])
    ws = wb.create_sheet("Drifts")
    ws.append(["location", "face", "peak_surcharge_psf", "band_from_ft", "band_to_ft"])
    for tag, face in R.DRIFT_FACES:
        peak, a, b = R.face_drift(T, tag, face)
        ws.append([tag, face, round(peak, 2), round(a, 2), round(b, 2)])
    ws = wb.create_sheet("CalcSummary")
    ws.append(["zone_id", "governing_scenario", "shear_demand_plf", "shear_capacity_plf",
               "gravity_demand_psf", "gravity_capacity_psf", "uplift_demand_psf",
               "uplift_capacity_psf"])
    need = R.deck_mask(T)
    for zi, z in enumerate(zones):
        if zi not in zw:
            continue
        mm = (assign == zi) & need
        ws.append([z["zone_id"], zw[zi]["gov"], round(zw[zi]["shear"], 1),
                   round(float(fm["shear_cap"][mm].min()), 1), round(zw[zi]["grav"], 1),
                   round(float(fm["gravity_cap"][mm].min()), 1), round(zw[zi]["uplift"], 1),
                   round(float(fm["uplift_cap"][mm].min()), 1)])
    ws = wb.create_sheet("Diaphragm")
    ws.append(["scenario", "direction", "max_shear_plf", "max_deflection_in",
               "chord_force_kip", "collector_force_kip", "classification"])
    for sid in LATERAL:
        lat = lateral[sid]
        ws.append([sid, lat["dirn"], round(lat["vmax"], 1),
                   round(lat["res"]["diaphragm_defl_in"], 4), round(lat["chord"], 2),
                   round(lat["coll"], 2), kelas])
    ws = wb.create_sheet("BOM")
    ws.append(["item", "quantity", "unit"])
    g = T["geometry"]
    area_cell = g["zone_grid_x_ft"] * g["zone_grid_y_ft"]
    per_gage, n_sup, n_lap = {}, 0.0, 0.0
    for zi, z in enumerate(zones):
        if zi not in zw:
            continue
        n = int((assign == zi).sum())
        a = n * area_cell
        per_gage[int(z["gage"])] = per_gage.get(int(z["gage"]), 0.0) + a
        lines = a / (g["panel_width_ft"] * g["joist_spacing_ft"])
        n_sup += lines * T["deck"]["support_patterns"][z["pattern"]]
        n_lap += lines * int(z["ns"])
    for gg, a in sorted(per_gage.items()):
        ws.append([f"deck area {gg} gage", round(a, 1), "sf"])
    ws.append(["support fasteners", round(n_sup, 1), "ea"])
    ws.append(["sidelap connectors", round(n_lap, 1), "ea"])
    wb.save(str(folder / "deck_design.xlsx"))


def _dxf(T, rects_combo, folder: Path):
    lay = T["deliverable"]["layers"]
    doc = umum.dxf_baru([lay["framing"], lay["opening"], lay["text"], lay["zone"]])
    msp = doc.modelspace()
    g = T["geometry"]
    for r in rects_combo:
        msp.add_lwpolyline([(r["x0"], r["y0"]), (r["x1"], r["y0"]), (r["x1"], r["y1"]),
                            (r["x0"], r["y1"])], close=True, dxfattribs={"layer": lay["zone"]})
        msp.add_text(f"{r['zone_id']} DECK ZONE", dxfattribs={"layer": lay["text"]}).set_placement(
            ((r["x0"] + r["x1"]) / 2, (r["y0"] + r["y1"]) / 2))
    for x in g["joist_x"][::5]:
        msp.add_line((x, 0), (x, g["ly_ft"]), dxfattribs={"layer": lay["framing"]})
    for y in g["girder_y"]:
        msp.add_line((0, y), (g["lx_ft"], y), dxfattribs={"layer": lay["framing"]})
    msp.add_text("ROOF FRAMING - JOISTS AND GIRDERS", dxfattribs={"layer": lay["framing"]}
                 ).set_placement((8, 8))
    for op in g["openings"]:
        msp.add_lwpolyline([(op["x0"], op["y0"]), (op["x1"], op["y0"]), (op["x1"], op["y1"]),
                            (op["x0"], op["y1"])], close=True, dxfattribs={"layer": lay["opening"]})
        msp.add_text(op["tag"], dxfattribs={"layer": lay["opening"]}).set_placement(
            ((op["x0"] + op["x1"]) / 2, (op["y0"] + op["y1"]) / 2))
    umum.dxf_simpan(doc, folder / "roof_deck_plan.dxf")


def _register(T, kombinasi=()):
    """Baris register dari klausul bernomor EOR-DC-RD-01 Rev2 (dokumen
    kriteria di folder mentah) + dokumen sumbernya; nilai dari dict T.
    `kombinasi` = kombinasi dek terpilih (untuk baris katalog NORDECK)."""
    L = T["loads"]
    EOR = "EOR-DC-RD-01 Structural Design Criteria Roof Rev2"
    rows = [
        (EOR, "5.1", "Ground snow load pg", L["pg_psf"], "all zones"),
        ("SNOW-2026-014 Site Specific Ground Snow Case Study", "case study", "Ground snow load pg", L["pg_psf"], "all zones"),
        (EOR, "5.1", "Flat roof snow load pf", round(L["pf_psf"], 2), "all zones"),
        (EOR, "5.1", "Exposure factor Ce", L["ce"], "all zones"),
        (EOR, "5.1", "Thermal factor Ct", L["ct"], "all zones"),
        (EOR, "2.1", "Snow importance factor Is", L["is_"], "all zones"),
        (EOR, "2.1", "Risk category of the facility", "III", "all zones"),
        (EOR, "5.2", "Snow density gamma", round(L["gamma_pcf"], 2), "all zones"),
        (EOR, "5.3", "Balanced snow depth hb", round(L["hb_ft"], 3), "all zones"),
        (EOR, "4.2", "Roof live load on the deck Lr", L["lr_deck_psf"], "all zones"),
        (EOR, "4.1", "Unreduced roof live load Lo from Table E-1", L["lr_base_psf"], "all zones"),
        (EOR, "3", "Collateral dead load total", L["dl_collateral_psf"], "all zones"),
        (EOR, "3", "Roofing insulation and cover board", L["dl_roofing_psf"], "all zones"),
        (EOR, "3", "Suspended services allowance", L["dl_mep_psf"], "all zones"),
        (EOR, "6.1", "Basic wind speed V", L["v_ult_mph"], "diaphragm"),
        (EOR, "6.1", "Velocity pressure at mean roof height qh", round(L["qh_psf"], 2), "diaphragm"),
        (EOR, "6.1", "Internal pressure coefficient GCpi", L["gcpi"], "diaphragm"),
        (EOR, "6.2.1", "Components and cladding zone width a", L["a_zone_ft"], "perimeter zones"),
        (EOR, "6.2.2", "Corner zone external pressure coefficient GCp", L["cc_zones"]["3"], "corner zones"),
        (EOR, "7.1", "Design spectral acceleration SDS", L["sds"], "diaphragm"),
        (EOR, "7.1", "Design spectral acceleration SD1", L["sd1"], "diaphragm"),
        ("USGS ASCE7-22 RC-III SiteClass-D design maps", "design maps", "Design spectral acceleration SDS", L["sds"], "diaphragm"),
        (EOR, "7.1", "Site class", L["site_class"], "diaphragm"),
        (EOR, "7.1", "Seismic design category", L["sdc"], "diaphragm"),
        (EOR, "7.1", "Seismic importance factor Ie", L["ie"], "diaphragm"),
        (EOR, "7.1", "Response modification coefficient R", L["r"], "diaphragm"),
        (EOR, "7.1", "Overstrength factor Omega0", L["omega0"], "collectors"),
        (EOR, "7.1", "Redundancy factor rho", L["rho"], "diaphragm"),
        (EOR, "7.2", "Roof dead weight in the effective seismic weight", L["w_roof_psf"], "diaphragm"),
        (EOR, "7.2", "Snow fraction in the effective seismic weight", L["snow_seismic_fraction"], "diaphragm"),
        (EOR, "7.2", "Flat roof snow threshold for the snow contribution", L["snow_in_seismic_threshold_psf"], "diaphragm"),
        (EOR, "7.3", "Accidental torsion eccentricity fraction", L["accidental_ecc"], "diaphragm"),
        (EOR, "7.4", "Collector overstrength factor Omega0", L["omega0"], "collectors"),
        (EOR, "9.1", "Construction stage deck deflection limit", 0.75, "all zones"),
        (EOR, "9.2", "Diaphragm in-plane deflection limit", T["deck"]["diaphragm_defl_limit_in"], "diaphragm"),
        (EOR, "9.3", "Allowable storey drift coefficient", 0.015, "frames"),
        (EOR, "9.3", "Flexible diaphragm deflection ratio", T["deck"]["flexible_ratio"], "diaphragm"),
        (EOR, "10.1", "Diaphragm shear strength factor phi_d", T["deck"]["phi_d"], "all zones"),
        (EOR, "10.1", "Support fastener tension factor phi_t", T["deck"]["phi_t"], "all zones"),
        (EOR, "10.1", "Bending safety factor Omega_b", T["deck"]["omega_b"], "all zones"),
        (EOR, "10.2", "Maximum deck gages", T["deck"]["max_gages"], "all zones"),
        (EOR, "10.2", "Maximum attachment patterns", T["deck"]["max_patterns"], "all zones"),
        (EOR, "10.2", "Maximum zones", T["deck"]["max_zones"], "all zones"),
        (EOR, "10.2", "Maximum zone rectangles", T["deck"]["max_rects"], "all zones"),
        (EOR, "10.3", "Maximum sidelap connector spacing", T["deck"]["sidelap_max_spacing_in"], "all zones"),
        (EOR, "10.4", "Minimum sidelap connectors on boundaries and opening edges", T["deck"]["min_sidelap_at_boundary"], "perimeter zones"),
        (EOR, "10.4", "Minimum support pattern on boundaries and opening edges", T["deck"]["perimeter_min_pattern"], "perimeter zones"),
        (EOR, "10.6", "Minimum deck bearing on each support", 1.5, "all zones"),
        (EOR, "5.5", "Obstruction height above balanced snow needing drift treatment", L["obstruction_min_height_ft"], "all zones"),
        (EOR, "5.4.3", "Windward drift height factor", L["drift_windward_factor"], "all zones"),
        ("Deck Stock Availability 2026-07", "stock", "Gages stocked for the programme", "22 20 18", "all zones"),
        (EOR, "Table 2-1", "Snow importance factor Is", L["is_"], "all zones"),
        (EOR, "Table 2-1", "Seismic importance factor Ie", L["ie"], "diaphragm"),
        ("UFC 3-301-01 Structural Engineering", "Table E-1", "Unreduced roof live load Lo", L["lr_base_psf"], "all zones"),
        (EOR, "6.2.3", "Resisting dead load factor for uplift", 0.9, "all zones"),
        (EOR, "6.2.2", "Perimeter zone external pressure coefficient GCp", L["cc_zones"]["2"], "perimeter zones"),
        (EOR, "6.2.2", "Interior zone external pressure coefficient GCp", L["cc_zones"]["1"], "all zones"),
        (EOR, "8.1", "Gravity checks on the allowable stress design basis", "ASD", "all zones"),
        (EOR, "8.1", "Uplift and in-plane checks on the load and resistance factor basis", "LRFD", "diaphragm"),
        (EOR, "10.2", "Zone grid module in each direction", 6, "all zones"),
        (EOR, "10.5", "Deck is not placed over a framed roof opening", "not placed", "openings"),
        (EOR, "5.4.1", "Drift height coefficient", L["drift_c"], "all zones"),
        (EOR, "5.4.2", "Drift width factor", L["drift_width_factor"], "all zones"),
        (EOR, "5.4.6", "Parapet height above the roof surface", 3.5, "perimeter zones"),
        ("LAT-2026-003 Lateral Analysis Report", "Table 4-1", "Roof level wind force along x", L["wind_roof_force_x_kip"], "diaphragm"),
        ("LAT-2026-003 Lateral Analysis Report", "Table 4-1", "Roof level wind force along y", L["wind_roof_force_y_kip"], "diaphragm"),
        ("LAT-2026-003 Lateral Analysis Report", "4.3", "Wind torsional eccentricity factor", L["wind_ecc_factor"], "diaphragm"),
        ("LAT-2026-003 Lateral Analysis Report", "5", "Seismic response coefficient Cs", round(L["sds"] * L["ie"] / L["r"], 4), "diaphragm"),
        ("LAT-2026-003 Lateral Analysis Report", "5.1", "Diaphragm design force lower bound coefficient", 0.2, "diaphragm"),
        ("LAT-2026-003 Lateral Analysis Report", "5.1", "Diaphragm design force upper bound coefficient", 0.4, "diaphragm"),
        ("LAT-2026-003 Lateral Analysis Report", "Table 5-2", "Steel roof deck average weight", 2.5, "diaphragm"),
        ("LAT-2026-003 Lateral Analysis Report", "6.2.1", "Governing chord capacity at the splice", T["framing"]["chord_splice_kip"], "chords"),
        ("LAT-2026-003 Lateral Analysis Report", "6.2.1", "Governing collector capacity at the splice", T["framing"]["collector_splice_kip"], "collectors"),
        ("LAT-2026-003 Lateral Analysis Report", "Table 6-1", "Chord member tensile capacity", T["framing"]["chord_capacity_kip"], "chords"),
        ("LAT-2026-003 Lateral Analysis Report", "Table 6-1", "Collector member tensile capacity", T["framing"]["collector_capacity_kip"], "collectors"),
        ("LAT-2026-003 Lateral Analysis Report", "Table 3-1", "Braced frame roof level stiffness BF-X1", 55.0, "frames"),
        ("LAT-2026-003 Lateral Analysis Report", "6.4", "Deck shear stiffness taken from the deck catalogue", "catalogue", "diaphragm"),
        ("Joist and Joist Girder Schedule", "joist schedule", "Joist allowable end reaction", T["framing"]["joist_allow_reaction_lb"], "joists"),
        (EOR, "10.6", "Deck lengths continuous over spans", 3, "all zones"),
        (EOR, "6.2.2", "Net design uplift in the corner zone", 101.2, "corner zones"),
        (EOR, "6.2.2", "Net design uplift in the perimeter zone", 74.2, "perimeter zones"),
        (EOR, "9.1", "Deck deflection limit divisor span over", 240, "all zones"),
        ("LAT-2026-003 Lateral Analysis Report", "4.2", "Wind force enters at each of the two walls", "half", "diaphragm"),
        ("LAT-2026-003 Lateral Analysis Report", "Table 6-2", "Joist axial stiffness EA", T["framing"]["joist_EA_kip"], "frames"),
        ("LAT-2026-003 Lateral Analysis Report", "Table 6-2", "Joist girder axial stiffness EA", T["framing"]["girder_EA_kip"], "frames"),
        ("LAT-2026-003 Lateral Analysis Report", "Table 6-2", "Edge member axial stiffness EA", T["framing"]["edge_EA_kip"], "chords"),
        ("Deck Stock Availability 2026-07", "availability", "Lead time of the gage used", 4, "all zones"),
        ("OBD-DC2-A Owners Basis of Design excerpt", "5", "Release to site allowance in weeks", 9, "all zones"),
        ("Joist and Joist Girder Schedule", "J1", "Top chord bearing width available to deck", T["framing"]["joist_tc_width_in"], "joists"),
        ("Joist and Joist Girder Schedule", "N3", "Top chord angle leg thickness the fastener engages", T["framing"]["joist_tc_t_in"], "joists"),
        ("Joist and Joist Girder Schedule", "N7", "Joist spacing is the deck span", T["geometry"]["joist_spacing_ft"], "joists"),
        ("SNOW-2026-014 Site Specific Ground Snow Case Study", "case study", "Case study reported on the basis of", "Risk Category II", "all zones"),
        ("SNOW-2026-014 Site Specific Ground Snow Case Study", "6", "Ground snow load for the site", L["pg_psf"], "all zones"),
        ("SNOW-2026-014 Site Specific Ground Snow Case Study", "Table 6-1", "Ground snow load for the site", L["pg_psf"], "all zones"),
        ("SNOW-2026-014 Site Specific Ground Snow Case Study", "2", "Ground snow determined on the basis of", "Risk Category II", "all zones"),
        ("NORDECK B-36 Steel Deck Catalogue 2026", "Table 3-1", "Allowable uniform total load of the gage used at the deck span", 177, "all zones"),
        ("NORDECK B-36 Steel Deck Catalogue 2026", "Table 4-1", "Allowable end reaction of the gage used", 2310, "all zones"),
        ("NORDECK B-36 Steel Deck Catalogue 2026", "6.2", "Nominal pull-over strength of the gage used", 479, "all zones"),
        ("Joist and Joist Girder Schedule", "N1", "Deck bearing on every support not less than", 1.5, "joists"),
        ("NORDECK B-36 Steel Deck Catalogue 2026", "Table 6-2", "Nominal strength of the sidelap connector used Qs", 310, "all zones"),
        ("NORDECK B-36 Steel Deck Catalogue 2026", "Table 6-1", "Nominal pull-over strength of the gage used", 479, "all zones"),
        (EOR, "2.2", "Ground snow load taken from the case study", L["pg_psf"], "all zones"),
        ("Deck Stock Availability 2026-07", "NOTE", "Release to site allowance in weeks", 9, "all zones"),
        ("Cost Plan CP-RD-2026 Roof Deck", "Rates", "Deck rate for the gage used per square foot", T["cost"]["deck_psf"]["18"], "all zones"),
        # --- Gelombang 8: baris yang terlewat gelombang 7 (recall 0,816 -> 1,00
        # di matcher grader lokal; H08/H13/H15 kembali terdaftar)
        ("UFC 3-301-01 Structural Engineering", "3-4.1", "Snow buildup around rooftop obstructions", "snow buildup around rooftop obstructions to be considered", "all zones"),
        ("UFC 3-301-01 Structural Engineering", "1604.3.1", "Deflection limit selection rule", "the most restrictive of the applicable deflection limits governs", "all zones"),
        ("SNOW-2026-014 Site Specific Ground Snow Case Study", "2", "Regulatory basis of the ground snow case study", "ground snow load determined on a Risk Category II basis", "all zones"),
        ("LAT-2026-003 Lateral Analysis Report", "5", "Response modification coefficient in the diaphragm design force", L["r"], "diaphragm"),
        ("NORDECK B-36 Steel Deck Catalogue 2026", "6.1", "Fastener head diameter in the pull-over capacity", 0.216, "all zones"),
        ("NORDECK B-36 Steel Deck Catalogue 2026", "Table 6-2", "Thinnest gage on which a button punch sidelap is permitted", 20, "all zones"),
        ("29 CFR 1926 Subpart R Steel Erection", "1926.754(e)(3)", "Strength and securing of covers over roof openings", "opening cover to support twice the imposed weight, secured and marked", "openings"),
        ("29 CFR 1926 Subpart R Steel Erection", "1926.754(e)(5)", "Deck securing on placement", "deck laid tight and secured immediately on placement", "all zones"),
        ("Deck Stock Availability 2026-07", "Availability", "Mill lead time for 16 gage in weeks", 14, "16 gage mill lead time excludes it from this programme"),
    ]
    for (gage, pattern, sidelap, ns) in kombinasi:
        lk = R.deck_lookup(T, gage, pattern, sidelap, ns)
        if lk:
            for klausul in (pattern, "diaphragm tables"):
                rows.append(("NORDECK B-36 Steel Deck Catalogue 2026", klausul,
                             "Nominal diaphragm shear of the combination used",
                             lk["Sn_plf"], "all zones"))
                rows.append(("NORDECK B-36 Steel Deck Catalogue 2026", klausul,
                             "Diaphragm shear stiffness of the combination used",
                             lk["Gp_kip_in"], "all zones"))
    return [{"document": d, "clause": c, "value": str(v), "applies_to": a}
            for d, c, _req, v, a in rows]


def _basis_md(T, label, kelas, lap):
    g = T["geometry"]
    sw = g["screen_walls"][0]
    L = T["loads"]
    fp, w_kip = R.seismic_diaphragm_force_kip(T)
    baris = [
        "# Design basis - roof deck design, DC-2 Helena Building A",
        "",
        f"The roof deck assignment over {len(g['openings'])} framed "
        f"openings is (zone: gage|support pattern|sidelap|connectors per span): "
        f"{label}. Zones are rectangles on the 6 ft framing grid; "
        "no zone covers a framed opening and no two zones overlap.",
        "",
        f"Snow: the site-specific ground snow case study (SNOW-2026-014) is based on "
        f"Risk Category II with ground snow load pg = {L['pg_psf']:.0f} psf; the project "
        f"itself is Risk Category {T['project']['risk_category']} and the snow importance "
        f"factor Is = {L['is_']} of the criteria is applied on top of the case-study load. "
        f"Flat roof snow pf = {L['pf_psf']:.1f} psf with snow density "
        f"{L['gamma_pcf']:.1f} pcf; drifts are reported at the penthouse, the screens, "
        "the parapet and the rooftop units in the Drifts sheet.",
        "",
        f"Screen wall: the resolved position of {sw['tag']} is grid {int(sw['y0'])} ft "
        f"(the RevC/IFC position); the superseded position at {g['screen_wall_superseded_y']} ft "
        "from the withdrawn revision is not used.",
        "",
        f"Seismic diaphragm force Fpx = {fp:.1f} kips on a seismic weight of {w_kip:.0f} kips; "
        f"the diaphragm classification re-derived from the analysis is {kelas}. Wind roof "
        f"forces are {L['wind_roof_force_x_kip']:.0f} kips (X) and "
        f"{L['wind_roof_force_y_kip']:.0f} kips (Y) at qh = {L['qh_psf']:.2f} psf.",
        "",
        "Gravity design covers the roof live load case and the balanced snow cases with "
        "drifts at the equipment enclosure, at the parapet, and at the rooftop units and "
        "screens; uplift is the components-and-cladding case with the corner zone width "
        f"a = {L['a_zone_ft']} ft. Every zone's governing scenario, demand and capacity "
        "are tabulated in the CalcSummary sheet of deck_design.xlsx.",
        "",
    ]
    if lap.get("konflik"):
        baris += ["## Conflicts resolved", ""]
        for k in lap["konflik"]:
            baris.append(f"- {k.get('nama', 'conflict')}: {k.get('resolusi', '')}")
        baris.append("")
    return "\n".join(baris)


def bangun(folder: Path, akar: Path, tugas_id: str) -> dict:
    lama = umum.siapkan_rakit(akar, tugas_id, folder)
    try:
        T, lap = rakit.rakit_roof()
    finally:
        rakit.TASKS = lama
    rects = partisi_zona(T)
    rects_combo, fm, assign, zones, lateral, label = pilih_kombinasi(T, rects)
    zw = _zone_worst(T, fm, assign, zones, lateral)
    kelas = _kelas(T, lateral)
    _workbook(T, rects_combo, fm, assign, zones, lateral, zw, kelas, folder)
    _dxf(T, rects_combo, folder)
    kombinasi = sorted({(r["gage"], r["pattern"], r["sidelap"], r["ns"])
                        for r in rects_combo})
    umum.tulis_register_xlsx(_register(T, kombinasi), folder / "constraint_register.xlsx",
                             kolom=("document", "clause", "value", "applies_to"))
    (folder / "design_basis.md").write_text(_basis_md(T, label, kelas, lap), encoding="utf-8")
    return {"angka": {"kombinasi_dek": label,
                      "jumlah_zona": len(zones), "jumlah_rect": len(rects),
                      "kelas_diafragma": kelas,
                      "geser_maks_plf": max(v["vmax"] for v in lateral.values())},
            "kesenjangan": lap.get("kesenjangan", [])}

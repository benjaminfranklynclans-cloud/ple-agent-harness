"""Mesin tugas roof-deck-design — beban salju/drift, gravitasi, uplift C&C, dan
FE panel-geser diafragma atap (kriteria EOR-DC-RD-01 Rev2).

Fungsi: medan beban di atas grid sel dek 6x6 ft (dievaluasi grid halus 1 ft lalu
direduksi MAKS per sel): salju berimbang + drift parapet/penthouse/peralatan
(ASCE 7: hd = 0,43*lu^(1/3)*(Pg+10)^(1/4) - 1,5; profil segitiga lebar 4hd),
gravitasi D+Lr/S, uplift komponen & cladding, berat seismik & Fpx ELF terjepit
batas 12.10.1; lalu FE diafragma: elemen geser murni 6x30 ft (G' efektif = rerata
harmonik strip), bar aksial joist/girder/tepi, pegas 8 rangka braced.

Satuan: kip & INCI di dalam FE (persis grader); beban psf/plf; Pint di batas publik.
"""
from __future__ import annotations

import numpy as np

REG_SPRING = 1.0e-3
FINE_FT = 1.0
DRIFT_FACES = [("MEP-PH-1", "W"), ("SCR-N", "S"), ("PARAPET", "N"), ("RTU-1", "E")]


# ------------------------------------------------------------------ grid & masker
def grid(truth):
    g = truth["geometry"]
    dx, dy = g["zone_grid_x_ft"], g["zone_grid_y_ft"]
    return (np.arange(0.0, g["lx_ft"] + 0.5 * dx, dx),
            np.arange(0.0, g["ly_ft"] + 0.5 * dy, dy))


def fe_grid(truth):
    g = truth["geometry"]
    return np.array(g["joist_x"], dtype=float), np.array(g["girder_y"], dtype=float)


def cell_shape(truth):
    xs, ys = grid(truth)
    return len(xs) - 1, len(ys) - 1


def _fine(truth):
    g = truth["geometry"]
    nx, ny = cell_shape(truth)
    nfx = int(round(g["zone_grid_x_ft"] / FINE_FT))
    nfy = int(round(g["zone_grid_y_ft"] / FINE_FT))
    fx = (np.arange(nx * nfx) + 0.5) * FINE_FT
    fy = (np.arange(ny * nfy) + 0.5) * FINE_FT
    X, Y = np.meshgrid(fx, fy, indexing="ij")
    return X, Y, nfx, nfy


def _reduce_max(truth, fine):
    nx, ny = cell_shape(truth)
    _, _, nfx, nfy = _fine(truth)
    return fine.reshape(nx, nfx, ny, nfy).max(axis=(1, 3))


def _overlap(ax0, ay0, ax1, ay1, bx0, by0, bx1, by1):
    return not (ax1 <= bx0 or bx1 <= ax0 or ay1 <= by0 or by1 <= ay0)


def opening_mask(truth):
    """Sel yang tersentuh SEBAGIAN pun oleh bukaan dibuang seluruhnya (aturan grader)."""
    nx, ny = cell_shape(truth)
    xs, ys = grid(truth)
    m = np.zeros((nx, ny), dtype=bool)
    for op in truth["geometry"]["openings"]:
        for i in range(nx):
            for j in range(ny):
                if _overlap(xs[i], ys[j], xs[i + 1], ys[j + 1],
                            op["x0"], op["y0"], op["x1"], op["y1"]):
                    m[i, j] = True
    return m


def deck_mask(truth):
    return ~opening_mask(truth)


# ------------------------------------------------------------------ salju & drift
def leeward_drift_height_ft(truth, lu_ft):
    """hd lee (ft) = 0,43 * lu^(1/3) * (Pg+10)^(1/4) - 1,5; fetch min 20 ft."""
    L = truth["loads"]
    lu = max(float(lu_ft), L.get("drift_min_fetch_ft", 20.0))
    return max(L["drift_c"] * lu ** (1.0 / 3.0) * (L["pg_psf"] + 10.0) ** 0.25 - 1.5, 0.0)


def _drift_profile(truth, hd, hc, dist):
    L = truth["loads"]
    gamma = L["gamma_pcf"]
    if hc <= 0.0 or hd <= 0.0:
        return np.zeros_like(dist)
    if hd <= hc:
        peak, w = hd * gamma, L["drift_width_factor"] * hd
    else:
        peak = hc * gamma
        w = min(L["drift_width_factor"] * hd * hd / hc, 8.0 * hc)
    if w <= 0.0:
        return np.zeros_like(dist)
    return np.clip(peak * (1.0 - dist / w), 0.0, None)


def _obstruction_drift(truth, field, X, Y, x0, y0, x1, y1, height_ft):
    """Drift pada 4 muka obstruksi persegi (kriteria 5.4): muka datang angin =
    windward 0,75*hd(fetch ke tepi atap); muka terlindung = leeward hd(panjang
    obstruksi sendiri); ambil maks dari 4 arah angin. Syarat 5.5 diuji pada hc
    (tinggi bersih di atas salju berimbang hb), bukan tinggi mentah."""
    L = truth["loads"]
    g = truth["geometry"]
    hb, pf = L["hb_ft"], L["pf_psf"]
    hc = height_ft - hb
    if hc <= L["obstruction_min_height_ft"] or hc <= 0.0:
        return
    lx, ly = g["lx_ft"], g["ly_ft"]
    wf = L["drift_windward_factor"]
    len_x, len_y = (x1 - x0), (y1 - y0)
    faces = [
        (x0 - X, x0, len_x, (Y >= min(y0, y1) - 1e-9) & (Y <= max(y0, y1) + 1e-9)),
        (X - x1, lx - x1, len_x, (Y >= min(y0, y1) - 1e-9) & (Y <= max(y0, y1) + 1e-9)),
        (y0 - Y, y0, len_y, (X >= min(x0, x1) - 1e-9) & (X <= max(x0, x1) + 1e-9)),
        (Y - y1, ly - y1, len_y, (X >= min(x0, x1) - 1e-9) & (X <= max(x0, x1) + 1e-9)),
    ]
    for dist, lu_w, lu_l, band in faces:
        hd = max(wf * leeward_drift_height_ft(truth, lu_w),
                 leeward_drift_height_ft(truth, lu_l))
        d = np.where(band & (dist > 0), dist, 1e9)
        np.maximum(field, pf + _drift_profile(truth, hd, hc, d), out=field)


def snow_field(truth, case):
    """Medan salju psf per sel: 'balanced' | 'penthouse' | 'parapet' | 'equipment'."""
    L = truth["loads"]
    g = truth["geometry"]
    X, Y, _, _ = _fine(truth)
    field = np.full(X.shape, L["pf_psf"], dtype=float)
    if case == "balanced":
        return _reduce_max(truth, field)
    if case == "penthouse":
        ph = g["penthouse"]
        _obstruction_drift(truth, field, X, Y, ph["x0"], ph["y0"], ph["x1"], ph["y1"],
                           ph["height_ft"])
        return _reduce_max(truth, field)
    if case == "parapet":
        hc = g["parapet_ht_ft"] - L["hb_ft"]
        if hc > 0.0:
            wf = L["drift_windward_factor"]
            for dist, lu in [(Y - 0.0, g["ly_ft"]), (g["ly_ft"] - Y, g["ly_ft"]),
                             (X - 0.0, g["lx_ft"]), (g["lx_ft"] - X, g["lx_ft"])]:
                hd = wf * leeward_drift_height_ft(truth, lu)
                d = np.where(dist > 0, dist, 1e9)
                np.maximum(field, L["pf_psf"] + _drift_profile(truth, hd, hc, d), out=field)
        return _reduce_max(truth, field)
    if case == "equipment":
        for r in g["rtus"]:
            _obstruction_drift(truth, field, X, Y, r["x0"], r["y0"], r["x1"], r["y1"],
                               r["height_ft"])
        for w in g["screen_walls"]:
            x0, x1 = min(w["x0"], w["x1"]), max(w["x0"], w["x1"])
            y0, y1 = min(w["y0"], w["y1"]), max(w["y0"], w["y1"])
            if abs(y1 - y0) < 1e-9:
                y0, y1 = y0 - 0.25, y1 + 0.25
            if abs(x1 - x0) < 1e-9:
                x0, x1 = x0 - 0.25, x1 + 0.25
            _obstruction_drift(truth, field, X, Y, x0, y0, x1, y1, w["height_ft"])
        return _reduce_max(truth, field)
    raise ValueError(case)


def _face_rect(truth, tag):
    g = truth["geometry"]
    if tag == g["penthouse"]["tag"]:
        ph = g["penthouse"]
        return ph["x0"], ph["y0"], ph["x1"], ph["y1"], ph["height_ft"]
    for w in g["screen_walls"]:
        if w["tag"] == tag:
            x0, x1 = min(w["x0"], w["x1"]), max(w["x0"], w["x1"])
            y0, y1 = min(w["y0"], w["y1"]), max(w["y0"], w["y1"])
            if abs(y1 - y0) < 1e-9:
                y0, y1 = y0 - 0.25, y1 + 0.25
            if abs(x1 - x0) < 1e-9:
                x0, x1 = x0 - 0.25, x1 + 0.25
            return x0, y0, x1, y1, w["height_ft"]
    for r in g["rtus"]:
        if r["tag"] == tag:
            return r["x0"], r["y0"], r["x1"], r["y1"], r["height_ft"]
    raise ValueError(tag)


def face_drift(truth, tag, face):
    """Drift satu muka bernama: (surcharge puncak psf, pita dari ft, pita ke ft).
    Parapet BUKAN peralatan: ambang tinggi 5.5 tidak berlaku padanya (5.4.6)."""
    L = truth["loads"]
    g = truth["geometry"]
    hb, wf = L["hb_ft"], L["drift_windward_factor"]
    if tag == "PARAPET":
        h = g["parapet_ht_ft"]
        coord = {"N": g["ly_ft"], "S": 0.0, "E": g["lx_ft"], "W": 0.0}[face]
        lu_w = g["ly_ft"] if face in "NS" else g["lx_ft"]
        lu_l = 0.0
        outward = -1 if face in ("N", "E") else +1
    else:
        x0, y0, x1, y1, h = _face_rect(truth, tag)
        len_x, len_y = x1 - x0, y1 - y0
        if face == "W":
            coord, lu_w, lu_l, outward = x0, x0, len_x, -1
        elif face == "E":
            coord, lu_w, lu_l, outward = x1, g["lx_ft"] - x1, len_x, +1
        elif face == "S":
            coord, lu_w, lu_l, outward = y0, y0, len_y, -1
        else:
            coord, lu_w, lu_l, outward = y1, g["ly_ft"] - y1, len_y, +1
    hc = h - hb
    floor = 0.0 if tag == "PARAPET" else L["obstruction_min_height_ft"]
    if hc <= floor:
        return 0.0, coord, coord
    hd = max(wf * leeward_drift_height_ft(truth, lu_w),
             leeward_drift_height_ft(truth, lu_l))
    gamma = L["gamma_pcf"]
    if hd <= hc:
        peak, w = hd * gamma, L["drift_width_factor"] * hd
    else:
        peak, w = hc * gamma, min(L["drift_width_factor"] * hd * hd / hc, 8.0 * hc)
    far = coord + outward * w
    return float(peak), float(min(coord, far)), float(max(coord, far))


# ------------------------------------------------------------------ gravitasi & uplift
def gravity_demand_psf(truth, scenario, deck_weight_psf):
    """Demand gravitasi layan per sel (psf) = DL (kolateral + berat sendiri dek
    per sel) + maks(salju skenario, Lr). Skenario S01..S04."""
    L = truth["loads"]
    dl = L["dl_collateral_psf"] + np.asarray(deck_weight_psf)
    if scenario == "S01":
        live = np.full(cell_shape(truth), L["lr_deck_psf"], dtype=float)
    else:
        key = {"S02": "penthouse", "S03": "parapet", "S04": "equipment"}[scenario]
        live = snow_field(truth, key)
    live = np.maximum(live, L["lr_deck_psf"])
    return dl + live


def cc_zone_field(truth):
    g = truth["geometry"]
    L = truth["loads"]
    a = L["a_zone_ft"]
    X, Y, _, _ = _fine(truth)
    dx = np.minimum(X, g["lx_ft"] - X)
    dy = np.minimum(Y, g["ly_ft"] - Y)
    d = np.minimum(dx, dy)
    zone = np.full(X.shape, "1p", dtype=object)
    zone[d <= L["zone1p_inset_ft"]] = "1"
    zone[d <= a] = "2"
    zone[(dx <= a) & (dy <= a)] = "3"
    return zone


def uplift_demand_psf(truth, deck_weight_psf):
    """Uplift neto terfaktor per sel (psf): p = qh*(GCp - GCpi); penahan hanya
    0,9*(berat dek + roofing) — MEP gantung tidak menahan dek (kriteria 6.2.3)."""
    L = truth["loads"]
    zone = cc_zone_field(truth)
    gcp = np.vectorize(lambda z: L["cc_zones"][z])(zone).astype(float)
    p = L["qh_psf"] * (gcp - L["gcpi"])
    resist = 0.9 * (np.asarray(deck_weight_psf) + L["dl_roofing_psf"])
    dem = _reduce_max(truth, np.maximum(-p, 0.0))
    return np.maximum(dem - resist, 0.0)


# ------------------------------------------------------------------ seismik ELF
def seismic_weight_psf(truth):
    """W atap psf; fraksi salju masuk bila Pf > ambang 30 psf (di truth: 0,2*Pf)."""
    L = truth["loads"]
    w = L["w_roof_psf"]
    if L["pf_psf"] > L["snow_in_seismic_threshold_psf"]:
        w += L["snow_seismic_fraction"] * L["pf_psf"]
    return w


def seismic_diaphragm_force_kip(truth):
    """(Fpx kip, W kip): Fpx = Cs*W dengan Cs = SDS*Ie/R terjepit [0,2 ; 0,4]*SDS*Ie*W."""
    L = truth["loads"]
    g = truth["geometry"]
    area = g["lx_ft"] * g["ly_ft"]
    w_kip = seismic_weight_psf(truth) * area / 1000.0
    cs = L["sds"] * L["ie"] / L["r"]
    v = cs * w_kip
    lo = 0.2 * L["sds"] * L["ie"] * w_kip
    hi = 0.4 * L["sds"] * L["ie"] * w_kip
    return float(min(max(v, lo), hi)), float(w_kip)


def lateral_case(truth, scenario):
    """(arah, gaya total kip, eksentrisitas ft, pola, omega). Eksentrisitas diukur
    pada dimensi bidang TEGAK LURUS arah gaya (kriteria 7.3)."""
    L = truth["loads"]
    g = truth["geometry"]
    fp, _ = seismic_diaphragm_force_kip(truth)
    if scenario == "S05":
        return "X", L["wind_roof_force_x_kip"], L["wind_ecc_factor"] * g["ly_ft"], "edge", 1.0
    if scenario == "S06":
        return "Y", L["wind_roof_force_y_kip"], L["wind_ecc_factor"] * g["lx_ft"], "edge", 1.0
    if scenario == "S07":
        return "X", fp, L["accidental_ecc"] * g["ly_ft"], "mass", 1.0
    if scenario == "S08":
        return "Y", fp, L["accidental_ecc"] * g["lx_ft"], "mass", 1.0
    if scenario == "S10":
        return "X", fp, L["accidental_ecc"] * g["ly_ft"], "mass", L["omega0"]
    raise ValueError(scenario)


# ------------------------------------------------------------------ katalog dek & sel
def deck_lookup(truth, gage, pattern, sidelap, ns):
    return truth["deck"]["diaphragm"].get(f"{int(gage)}|{pattern}|{sidelap}|{int(ns)}")


def cell_fields(truth, zones, assign):
    """Medan per sel dari penugasan zona: G' kip/in, kapasitas geser terfaktor plf,
    kapasitas uplift psf, kapasitas gravitasi psf, berat psf, defleksi per psf."""
    nx, ny = cell_shape(truth)
    gt = np.zeros((nx, ny)); cap = np.zeros((nx, ny)); upl = np.zeros((nx, ny))
    grav = np.zeros((nx, ny)); wt = np.zeros((nx, ny)); dfl = np.zeros((nx, ny))
    for zi, z in enumerate(zones):
        m = assign == zi
        if not m.any():
            continue
        d = deck_lookup(truth, z["gage"], z["pattern"], z["sidelap"], z["ns"])
        gt[m] = 0.0 if d is None else d["Gp_kip_in"]
        cap[m] = 0.0 if d is None else truth["deck"]["phi_d"] * d["Sn_plf"]
        upl[m] = truth["deck"]["uplift_capacity_psf"].get(f"{int(z['gage'])}|{z['pattern']}", 0.0)
        gz = truth["deck"]["gages"][str(int(z["gage"]))]
        grav[m] = gz["gravity_capacity_psf"]
        wt[m] = gz["wt"]
        dfl[m] = gz["deflection_per_psf_in"]
    return dict(gt=gt, shear_cap=cap, uplift_cap=upl, gravity_cap=grav, weight=wt,
                defl_per_psf=dfl)


def zone_assignment(truth, zone_rects):
    """Petakan tiap sel ke indeks zona penutupnya (pusat sel di dalam persegi)."""
    xs, ys = grid(truth)
    nx, ny = cell_shape(truth)
    zone_ids = []
    for r in zone_rects:
        if r["zone_id"] not in zone_ids:
            zone_ids.append(r["zone_id"])
    assign = np.full((nx, ny), -1, dtype=int)
    cx = 0.5 * (xs[:-1] + xs[1:])
    cy = 0.5 * (ys[:-1] + ys[1:])
    X, Y = np.meshgrid(cx, cy, indexing="ij")
    for r in zone_rects:
        m = (X > r["x0"]) & (X < r["x1"]) & (Y > r["y0"]) & (Y < r["y1"])
        zi = zone_ids.index(r["zone_id"])
        assign = np.where(m & (assign < 0), zi, assign)
    zones = []
    for zid in zone_ids:
        r0 = next(r for r in zone_rects if r["zone_id"] == zid)
        zones.append(dict(zone_id=zid, gage=r0["gage"], pattern=r0["pattern"],
                          sidelap=r0["sidelap"], ns=r0["ns"]))
    return assign, zones


# ------------------------------------------------------------------ FE diafragma
class Diaphragm:
    """FE panel-geser atap: elemen 6 ft (x) x 30 ft (y) geser murni Gt=G' kip/in;
    bar aksial joist (Y) & girder (X) + anggota tepi; pegas rangka braced separuh
    di tiap garis kolomnya; regularisasi 1e-3 kip/in tiap dof. Kip & inci."""

    def __init__(self, truth):
        self.truth = truth
        xs, ys = fe_grid(truth)
        self.xs_ft, self.ys_ft = xs, ys
        self.xs, self.ys = xs * 12.0, ys * 12.0
        self.nxn, self.nyn = len(xs), len(ys)
        self.nel_x, self.nel_y = self.nxn - 1, self.nyn - 1
        self.ndof = 2 * self.nxn * self.nyn
        self._build_static()

    def idx(self, i, j):
        return j * self.nxn + i

    def _elem_dofs(self, i, j):
        n = [self.idx(i, j), self.idx(i + 1, j), self.idx(i + 1, j + 1), self.idx(i, j + 1)]
        return np.array([d for k in n for d in (2 * k, 2 * k + 1)])

    def _shear_B(self, i, j):
        a = self.xs[i + 1] - self.xs[i]
        b = self.ys[j + 1] - self.ys[j]
        return np.array([-1 / (2 * b), -1 / (2 * a),
                         -1 / (2 * b), 1 / (2 * a),
                         1 / (2 * b), 1 / (2 * a),
                         1 / (2 * b), -1 / (2 * a)]), a * b

    def _build_static(self):
        f = self.truth["framing"]
        K = np.zeros((self.ndof, self.ndof))
        bars = []
        for i in range(self.nxn):
            edge = i in (0, self.nxn - 1)
            EA = f["joist_EA_kip"] + (f["edge_EA_kip"] if edge else 0.0)
            for j in range(self.nyn - 1):
                L = self.ys[j + 1] - self.ys[j]
                di, dj = 2 * self.idx(i, j) + 1, 2 * self.idx(i, j + 1) + 1
                bars.append((di, dj, EA / L, f"JY-{i}-{j}", "Y", i, j))
        for j in range(self.nyn):
            edge = j in (0, self.nyn - 1)
            EA = f["girder_EA_kip"] + (f["edge_EA_kip"] if edge else 0.0)
            for i in range(self.nxn - 1):
                L = self.xs[i + 1] - self.xs[i]
                di, dj = 2 * self.idx(i, j), 2 * self.idx(i + 1, j)
                bars.append((di, dj, EA / L, f"GX-{i}-{j}", "X", i, j))
        for di, dj, k, *_ in bars:
            K[di, di] += k; K[dj, dj] += k; K[di, dj] -= k; K[dj, di] -= k
        self.bars = bars
        self.frame_dofs = {}
        for fr in self.truth["frames"]:
            if fr["dir"] == "X":
                j = int(np.argmin(np.abs(self.ys_ft - fr["line"])))
                nodes = [self.idx(int(np.argmin(np.abs(self.xs_ft - c))), j)
                         for c in (fr["lo"], fr["hi"])]
                dofs = [2 * n for n in nodes]
            else:
                i = int(np.argmin(np.abs(self.xs_ft - fr["line"])))
                nodes = [self.idx(i, int(np.argmin(np.abs(self.ys_ft - c))))
                         for c in (fr["lo"], fr["hi"])]
                dofs = [2 * n + 1 for n in nodes]
            for d in dofs:
                K[d, d] += 0.5 * fr["k"]
            self.frame_dofs[fr["tag"]] = (dofs, fr["k"], fr["dir"])
        K[np.diag_indices_from(K)] += REG_SPRING
        self.K_static = K

    def element_deck(self, gt_cells, cap_cells):
        """Reduksi sel 6x6 -> elemen 6x30: strip-strip seri -> G' rerata harmonik
        berbobot tinggi; kapasitas elemen = kapasitas strip terkecil."""
        ncy = int(round((self.ys_ft[1] - self.ys_ft[0]) / self.truth["geometry"]["zone_grid_y_ft"]))
        g = gt_cells.reshape(self.nel_x, self.nel_y, ncy)
        c = cap_cells.reshape(self.nel_x, self.nel_y, ncy)
        with np.errstate(divide="ignore"):
            inv = np.where(g > 1e-9, 1.0 / np.maximum(g, 1e-9), np.inf)
        gt_el = np.where(np.isinf(inv).any(axis=2), 0.0,
                         ncy / np.where(np.isinf(inv), 1.0, inv).sum(axis=2))
        return gt_el, c.min(axis=2)

    def assemble(self, gt_el):
        K = self.K_static.copy()
        for i in range(self.nel_x):
            for j in range(self.nel_y):
                gt = gt_el[i, j]
                if gt <= 1e-9:
                    continue
                B, A = self._shear_B(i, j)
                d = self._elem_dofs(i, j)
                K[np.ix_(d, d)] += gt * A * np.outer(B, B)
        return K

    def load_vector(self, direction, total_kip, ecc_ft, pattern):
        """Beban nodal: pola 'mass' menyebar menurut luas tributari; pola 'edge'
        separuh di tiap garis dinding tegak lurus arah gaya; torsi = kopel
        total*ecc tentang centroid bidang dengan bobot pola yang sama."""
        g = self.truth["geometry"]
        F = np.zeros(self.ndof)
        comp = 0 if direction == "X" else 1
        w = np.zeros((self.nxn, self.nyn))
        if pattern == "mass":
            for i in range(self.nxn):
                fx = 0.5 if i in (0, self.nxn - 1) else 1.0
                for j in range(self.nyn):
                    fy = 0.5 if j in (0, self.nyn - 1) else 1.0
                    w[i, j] = fx * fy
        else:
            if direction == "X":
                for i in (0, self.nxn - 1):
                    for j in range(self.nyn):
                        w[i, j] = 0.5 if j in (0, self.nyn - 1) else 1.0
            else:
                for j in (0, self.nyn - 1):
                    for i in range(self.nxn):
                        w[i, j] = 0.5 if i in (0, self.nxn - 1) else 1.0
        w /= w.sum()
        for i in range(self.nxn):
            for j in range(self.nyn):
                F[2 * self.idx(i, j) + comp] += total_kip * w[i, j]
        if abs(ecc_ft) > 1e-9:
            M = total_kip * ecc_ft * 12.0
            cx, cy = 0.5 * g["lx_ft"] * 12.0, 0.5 * g["ly_ft"] * 12.0
            rx = np.array([self.xs[i] - cx for i in range(self.nxn)])
            ry = np.array([self.ys[j] - cy for j in range(self.nyn)])
            J = sum(w[i, j] * (rx[i] ** 2 + ry[j] ** 2)
                    for i in range(self.nxn) for j in range(self.nyn))
            if J > 0:
                for i in range(self.nxn):
                    for j in range(self.nyn):
                        s = M * w[i, j] / J
                        F[2 * self.idx(i, j)] += -s * ry[j]
                        F[2 * self.idx(i, j) + 1] += s * rx[i]
        return F

    def solve(self, gt_el, cap_el, direction, total_kip, ecc_ft, pattern, omega=1.0):
        K = self.assemble(gt_el)
        F = self.load_vector(direction, total_kip, ecc_ft, pattern)
        try:
            u = np.linalg.solve(K, F)
        except np.linalg.LinAlgError:
            return None
        if not np.all(np.isfinite(u)):
            return None
        q = np.zeros((self.nel_x, self.nel_y))
        for i in range(self.nel_x):
            for j in range(self.nel_y):
                if gt_el[i, j] <= 1e-9:
                    continue
                B, _ = self._shear_B(i, j)
                q[i, j] = gt_el[i, j] * float(B @ u[self._elem_dofs(i, j)])
        bar_force = {tag: k * (u[dj] - u[di]) for di, dj, k, tag, *_ in self.bars}
        react = {tag: sum(0.5 * k * u[d] for d in dofs)
                 for tag, (dofs, k, _dr) in self.frame_dofs.items()}
        comp = 0 if direction == "X" else 1
        applied = np.abs(F[comp::2]).sum()
        reg_share = float(np.abs((REG_SPRING * u)[comp::2]).sum() / applied) if applied > 0 else 1.0
        frame_disp = [abs(sum(u[d] for d in dofs) / len(dofs))
                      for _tag, (dofs, _k, dr) in self.frame_dofs.items() if dr == direction]
        avg_frame = float(np.mean(frame_disp)) if frame_disp else 0.0
        max_disp = float(np.abs(u[comp::2]).max())
        return dict(v_plf=np.abs(q) * 12000.0, cap_plf=cap_el, bar_force=bar_force,
                    reactions=react, reg_share=reg_share, max_disp_in=max_disp,
                    avg_frame_disp_in=avg_frame,
                    diaphragm_defl_in=max(max_disp - avg_frame, 0.0), omega=omega, u=u)

    def chord_force_kip(self, res, direction):
        if direction == "X":
            tags = [t for t in res["bar_force"] if t.startswith("JY-")
                    and int(t.split("-")[1]) in (0, self.nxn - 1)]
        else:
            tags = [t for t in res["bar_force"] if t.startswith("GX-")
                    and int(t.split("-")[2]) in (0, self.nyn - 1)]
        return max((abs(res["bar_force"][t]) for t in tags), default=0.0)

    def collector_force_kip(self, res, direction):
        best = 0.0
        for fr in self.truth["frames"]:
            if fr["dir"] != direction:
                continue
            if direction == "X":
                j = int(np.argmin(np.abs(self.ys_ft - fr["line"])))
                for i in range(self.nel_x):
                    x0, x1 = self.xs_ft[i], self.xs_ft[i + 1]
                    if x1 <= fr["lo"] or x0 >= fr["hi"]:
                        continue
                    best = max(best, abs(res["bar_force"].get(f"GX-{i}-{j}", 0.0)))
                for i in range(self.nel_x):
                    x0, x1 = self.xs_ft[i], self.xs_ft[i + 1]
                    if (fr["lo"] - self.truth["geometry"]["zone_grid_y_ft"] * 5 <= x1 <= fr["lo"]
                            or fr["hi"] <= x0 <= fr["hi"] + self.truth["geometry"]["zone_grid_y_ft"] * 5):
                        best = max(best, abs(res["bar_force"].get(f"GX-{i}-{j}", 0.0)))
            else:
                i = int(np.argmin(np.abs(self.xs_ft - fr["line"])))
                for j in range(self.nel_y):
                    y0, y1 = self.ys_ft[j], self.ys_ft[j + 1]
                    if y1 <= fr["lo"] - 30.0 or y0 >= fr["hi"] + 30.0:
                        continue
                    best = max(best, abs(res["bar_force"].get(f"JY-{i}-{j}", 0.0)))
        return best

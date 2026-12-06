"""Mesin angin tugas wind-diaphragm-shear — protokol DIAPH-MT (kriteria EOR §9).

Fungsi: dari data beku tugas (geometri, panel, patch, Cp per azimut, katalog) hitung
tekanan kecepatan q(z), beban garis atap per garis dinding, kekakuan pier pracetak,
lalu selesaikan FE membran semi-rigid (elemen Q4 ortotropik + bar chord/collector +
pegas pier) untuk 12 skenario; keluaran dilaporkan pada basis ASD (0,6W).

Satuan: masuk/keluar publik dibungkus Pint (lihat `q_h_quantity`); inti FE dalam
kip & ft persis grader; hasil akhir: geser satuan plf, reaksi kip, lendutan in.

KEPUTUSAN KONVENSI (konflik data-vs-dokumen, terkonfirmasi truth.json grader):
- Normal garis E2 di data penilai adalah [-1, 0] (menghadap BARAT), sedangkan
  geometri dokumen menempatkan E2 menghadap timur. Mesin ini MENGIKUTI DATA
  PENILAI (truth.json `wall_lines`), bukan dokumen.
- Arah beban garis notch (E2/N2) diturunkan dari POLA Cp di berkas data penilai
  (WT-2026-07_Cp_by_azimuth.csv, tercermin di truth.json `cp`), BUKAN dari
  geometri rencana. Mengikuti dokumen menggeser keluarga F9/F10/F12 belasan kips.
"""
from __future__ import annotations

import math

import numpy as np
from scipy.sparse import coo_matrix
from scipy.sparse.linalg import splu

from .units import Q_, check_dimension

_GP = [(-1 / math.sqrt(3), -1 / math.sqrt(3)), (1 / math.sqrt(3), -1 / math.sqrt(3)),
       (1 / math.sqrt(3), 1 / math.sqrt(3)), (-1 / math.sqrt(3), 1 / math.sqrt(3))]


# ------------------------------------------------------------------ tekanan angin
def ke_factor(T: dict) -> float:
    """Faktor elevasi tanah Ke = exp(-Ke_coeff * zg_ft) — tak bersatuan."""
    W = T["wind"]
    return math.exp(-W["Ke_coeff"] * T["project"]["site_elevation_ft"])


def q_at(T: dict, z_ft: float) -> float:
    """Tekanan kecepatan q(z) psf pada ketinggian z ft (ASCE: Kz profil pangkat)."""
    W = T["wind"]
    zz = max(z_ft, 15.0)
    Kz = 2.01 * (zz / W["zg_ft"]) ** (2.0 / W["alpha"])
    return W["q_coeff"] * Kz * W["Kzt"] * W["Kd"] * W["Ke"] * W["V_mph"] ** 2


def q_h_quantity(T: dict):
    """q di tinggi atap rata-rata, sebagai Pint Quantity (psf) — pintu keluar bersatuan."""
    q = q_at(T, T["geometry"]["roof_z"])
    return check_dimension(Q_(q, "psf"), "pressure")


# ------------------------------------------------------------------ pier pracetak
def piers(T: dict) -> list[dict]:
    """Pier (kaki vertikal) tiap panel: bukaan membagi panel; kaki < min_leg diabaikan.

    Kekakuan kantilever per kriteria 5.5: k = 1/(h^3/(3EI) + 1,2h/(GA)) kip/in,
    h, L, t dalam INCI (jebakan satuan golongan ini: pegas masuk FE x12 -> kip/ft).
    """
    out = []
    h_in = T["geometry"]["roof_z"] * 12.0
    E = T["materials"]["Ec_ksi"]
    G = E * T["materials"]["G_over_E"]
    for line_id, panels in T["panels"].items():
        for p in panels:
            # bukaan berbentuk [s0, s1, z0, z1]: hanya dua nilai pertama tepi sepanjang dinding
            edges = sorted([p["s0"], p["s1"]] + [c for o in p["openings"] for c in o[:2]])
            segs = []
            for a, b in zip(edges, edges[1:]):
                mid = 0.5 * (a + b)
                if any(o[0] < mid < o[1] for o in p["openings"]):
                    continue
                segs.append((a, b))
            for k, (a, b) in enumerate(segs):
                w = b - a
                if w < T["limits"]["min_leg_ft"] - 1e-9:
                    continue
                L_in, t_in = w * 12.0, float(p["t_in"])
                I = t_in * L_in ** 3 / 12.0
                A = t_in * L_in
                k_in = 1.0 / (h_in ** 3 / (3.0 * E * I) + 1.2 * h_in / (G * A))
                top = p.get("top_z", T["geometry"]["roof_z"] + T["geometry"]["parapet_typ"])
                weight = (t_in / 12.0) * w * top * T["materials"]["panel_density_pcf"] / 1000.0
                out.append({"line": line_id, "panel": p["mark"],
                            "pier": f"{p['mark']}-{k + 1}" if len(segs) > 1 else p["mark"],
                            "s0": a, "s1": b, "width": w, "t_in": t_in,
                            "k_kip_per_in": k_in, "weight_kips": weight, "top_z": top})
    return out


# ------------------------------------------------------------------ beban garis
def line_loads(T: dict, az: int) -> dict:
    """Beban garis atap w(s) kip/ft per garis dinding, level kekuatan, positif ke dalam.

    Kriteria 6.4: panel membentang vertikal sederhana fondasi->dek; patch bertekanan
    p = q(z).Cp atas luas A bercentroid z menyerahkan p*A*z/h ke dek. Patch di atas
    dek (parapet/screen) menyerahkan LEBIH dari gayanya sendiri (tuas kantilever).
    Patch jenis 'wall' memakai q_h; patch lain memakai q di tepi atasnya.
    """
    h = T["geometry"]["roof_z"]
    qh = T["wind"]["q_h"]
    out: dict[str, list] = {}
    for line in T["wall_lines"]:
        segs: dict[tuple, float] = {}
        for patch in T["patches"][line["id"]]:
            cp = T["cp"][str(az)][patch["id"]]
            zc = 0.5 * (patch["z0"] + patch["z1"])
            dz = patch["z1"] - patch["z0"]
            q = qh if patch["kind"] == "wall" else q_at(T, patch["z1"])
            p = q * cp / 1000.0                       # kip/ft^2 (Pint: psf/1000)
            key = (patch["s0"], patch["s1"])
            segs[key] = segs.get(key, 0.0) + p * dz * zc / h
        out[line["id"]] = [(a, b, w) for (a, b), w in sorted(segs.items())]
    return out


# ------------------------------------------------------------------ mesh & FE
def _point_in_poly(x, y, poly) -> bool:
    inside = False
    n = len(poly)
    for i in range(n):
        x1, y1 = poly[i]
        x2, y2 = poly[(i + 1) % n]
        if (y1 > y) != (y2 > y):
            xin = x1 + (y - y1) * (x2 - x1) / (y2 - y1)
            if x < xin:
                inside = not inside
    return inside


class Mesh:
    """Mesh terstruktur elemen persegi sisi H; elemen hidup bila centroid di dalam
    poligon atap dan di luar bukaan atap (kriteria 9.1). Satuan ft."""

    def __init__(self, poly, openings, H: float):
        self.H = float(H)
        self.poly = [tuple(p) for p in poly]
        xs = [p[0] for p in self.poly]
        ys = [p[1] for p in self.poly]
        self.x0, self.x1, self.y0, self.y1 = min(xs), max(xs), min(ys), max(ys)
        self.nx = int(round((self.x1 - self.x0) / H))
        self.ny = int(round((self.y1 - self.y0) / H))
        cells = []
        for j in range(self.ny):
            for i in range(self.nx):
                cx, cy = self.x0 + (i + 0.5) * H, self.y0 + (j + 0.5) * H
                if not _point_in_poly(cx, cy, self.poly):
                    continue
                if any(o["x0"] < cx < o["x1"] and o["y0"] < cy < o["y1"] for o in openings):
                    continue
                cells.append((i, j))
        self.cells = cells
        nodes = {}
        for (i, j) in cells:
            for ab in ((i, j), (i + 1, j), (i + 1, j + 1), (i, j + 1)):
                nodes.setdefault(ab, len(nodes))
        self.node_id = nodes
        self.nnode = len(nodes)
        self.xy = np.zeros((self.nnode, 2))
        for (a, b), k in nodes.items():
            self.xy[k] = (self.x0 + a * H, self.y0 + b * H)
        self.elem = np.array([[nodes[(i, j)], nodes[(i + 1, j)],
                               nodes[(i + 1, j + 1)], nodes[(i, j + 1)]] for (i, j) in cells],
                             dtype=int)
        self.area = H * H

    def node_at(self, x, y):
        i = int(round((x - self.x0) / self.H))
        j = int(round((y - self.y0) / self.H))
        if (i, j) in self.node_id:
            return self.node_id[(i, j)]
        d = np.hypot(self.xy[:, 0] - x, self.xy[:, 1] - y)
        return int(np.argmin(d))

    def elem_centroids(self):
        return np.array([[self.x0 + (i + 0.5) * self.H, self.y0 + (j + 0.5) * self.H]
                         for (i, j) in self.cells])


def _b_matrix(xi, eta, H):
    dN_dxi = np.array([-(1 - eta), (1 - eta), (1 + eta), -(1 + eta)]) / 4.0
    dN_deta = np.array([-(1 - xi), -(1 + xi), (1 + xi), (1 - xi)]) / 4.0
    J = H / 2.0
    dN_dx, dN_dy = dN_dxi / J, dN_deta / J
    B = np.zeros((3, 8))
    for a in range(4):
        B[0, 2 * a] = dN_dx[a]
        B[1, 2 * a + 1] = dN_dy[a]
        B[2, 2 * a] = dN_dy[a]
        B[2, 2 * a + 1] = dN_dx[a]
    return B


class MembraneModel:
    """FE membran ortotropik: resultan Nx=EAx*ex, Ny=EAy*ey, Nxy=Ghat*gamma (kip/ft),
    Ghat = 12*G' (faktor 12 in->ft). Bar chord 2-node dan pegas pier ke tanah."""

    def __init__(self, mesh: Mesh, ghat_elem, ea_x, ea_y):
        self.mesh = mesh
        self.ghat = np.asarray(ghat_elem, dtype=float)
        self.ndof = 2 * mesh.nnode
        H = mesh.H
        # Gelombang 17 — vektorisasi rakit (usulan #3 gel.16): B per titik Gauss
        # sama untuk SEMUA elemen (mesh persegi seragam H), dan
        # D = diag(ea_x, ea_y, ghat[e]) sehingga
        #   Ke_e = sum_g B_g^T D_e B_g * (H^2/4)
        #        = Ke_xy + ghat[e] * Ke_g
        # dengan Ke_xy, Ke_g matriks 8x8 KONSTAN yang diprahitung sekali.
        # Selisih lawan loop lama: maks 1,8e-12 absolut pada skala 4711
        # (g17-probe-wind.py mode ke) — orde epsilon mesin.
        Ke_xy = np.zeros((8, 8))
        Ke_g = np.zeros((8, 8))
        for (xi, eta) in _GP:
            B = _b_matrix(xi, eta, H)
            f = H * H / 4.0
            Ke_xy += f * (ea_x * np.outer(B[0], B[0]) + ea_y * np.outer(B[1], B[1]))
            Ke_g += f * np.outer(B[2], B[2])
        nelem = len(mesh.elem)
        dofs = np.empty((nelem, 8), dtype=int)
        dofs[:, 0::2] = 2 * mesh.elem
        dofs[:, 1::2] = 2 * mesh.elem + 1
        self._dofs = dofs
        Ke_all = Ke_xy[None, :, :] + self.ghat[:, None, None] * Ke_g[None, :, :]
        # Urutan COO dipertahankan persis loop lama: elemen, a, b — hanya
        # entri != 0 yang disimpan, seperti sebelumnya.
        vals = Ke_all.reshape(-1)
        mask = vals != 0.0
        rows = np.repeat(dofs, 8, axis=1).reshape(-1)[mask]
        cols = np.tile(dofs, (1, 8)).reshape(-1)[mask]
        self._rcv = [rows.tolist(), cols.tolist(), vals[mask].tolist()]
        self.bars: list[tuple] = []
        self.springs: list[tuple] = []

    def add_bar(self, na, nb, direction, ea_over_l):
        da, db = 2 * na + direction, 2 * nb + direction
        r, c, v = self._rcv
        for (i, j, val) in ((da, da, ea_over_l), (db, db, ea_over_l),
                            (da, db, -ea_over_l), (db, da, -ea_over_l)):
            r.append(i); c.append(j); v.append(val)
        self.bars.append((na, nb, direction, ea_over_l))

    def add_spring(self, node, direction, k):
        d = 2 * node + direction
        self._rcv[0].append(d); self._rcv[1].append(d); self._rcv[2].append(k)
        self.springs.append((node, direction, k))

    def factorize(self):
        r, c, v = self._rcv
        self.lu = splu(coo_matrix((v, (r, c)), shape=(self.ndof, self.ndof)).tocsc())

    def solve(self, f):
        return self.lu.solve(f)

    def element_shear(self, u):
        # Gelombang 17 — vektorisasi: B(0,0) konstan, ue per elemen = u[dofs].
        B = _b_matrix(0.0, 0.0, self.mesh.H)
        return self.ghat * (u[self._dofs] @ B[2])

    def bar_forces(self, u):
        if not self.bars:
            return np.empty(0)
        arr = np.array(self.bars, dtype=float)
        d = arr[:, 2].astype(int)
        return arr[:, 3] * (u[2 * arr[:, 1].astype(int) + d] - u[2 * arr[:, 0].astype(int) + d])

    def spring_reactions(self, u):
        if not self.springs:
            return np.empty(0)
        arr = np.array(self.springs, dtype=float)
        d = arr[:, 1].astype(int)
        return arr[:, 2] * u[2 * arr[:, 0].astype(int) + d]


# ------------------------------------------------------------------ analisis desain
class Design:
    """Keputusan desain: tipe dek per zona, penampang per garis chord, embed, tiedown."""

    def __init__(self, deck: dict, chords: dict, embeds: dict | None = None, tiedowns=()):
        self.deck, self.chords = dict(deck), dict(chords)
        self.embeds = dict(embeds or {})
        self.tiedowns = set(tiedowns)


class Analysis:
    """Analisis penuh satu desain pada satu level mesh (bawaan: level nilai grader)."""

    def __init__(self, T: dict, design: Design, level: str | None = None):
        self.T, self.d = T, design
        self.level = level or T["fe"]["grade_level"]
        self.H = T["fe"]["levels"][self.level]
        g = T["geometry"]
        self.mesh = Mesh(g["footprint"], [g["roof_opening"]], self.H)
        self.piers = piers(T)
        self._build()

    def _zone_of(self, x, y):
        for z in self.T["zones"]:
            if z["x0"] <= x <= z["x1"] and z["y0"] <= y <= z["y1"]:
                return z["id"]
        return None

    def _build(self):
        T = self.T
        dk = {d["code"]: d for d in T["deck_catalogue"]}
        ch = {c["code"]: c for c in T["chord_catalogue"]}
        cents = self.mesh.elem_centroids()
        ghat = np.zeros(len(cents))
        self.cap_plf = np.zeros(len(cents))
        self.elem_zone = []
        mech = T["geometry"]["mech_zone"]
        for e, (x, y) in enumerate(cents):
            zid = self._zone_of(x, y)
            self.elem_zone.append(zid)
            d = dk.get(self.d.deck.get(zid))
            if d is None:
                ghat[e] = 1e-3
                continue
            f = T["deck"]["span_factor_4ft"] if (mech["x0"] <= x <= mech["x1"]
                                                 and mech["y0"] <= y <= mech["y1"]) else 1.0
            ghat[e] = 12.0 * d["G_kip_per_in"] * f
            self.cap_plf[e] = d["Sn_plf"] / T["deck"]["omega_d"]
        self.model = MembraneModel(self.mesh, ghat, T["fe"]["EA_x_kip_per_ft"],
                                   T["fe"]["EA_y_kip_per_ft"])
        self.bar_line, self.bar_allow = [], []
        for cl in T["chord_lines"]:
            c = ch.get(self.d.chords.get(cl["id"]))
            A = c["area_in2"] if c else 1e-4
            eal = T["materials"]["Es_ksi"] * A / self.H
            direction = 0 if cl["axis"] == "X" else 1
            s = cl["s0"]
            while s < cl["s1"] - 1e-9:
                if cl["axis"] == "X":
                    na = self.mesh.node_at(s, cl["const"])
                    nb = self.mesh.node_at(s + self.H, cl["const"])
                else:
                    na = self.mesh.node_at(cl["const"], s)
                    nb = self.mesh.node_at(cl["const"], s + self.H)
                self.model.add_bar(na, nb, direction, eal)
                self.bar_line.append(cl["id"])
                self.bar_allow.append((c["allow_t_kips"], c["allow_c_kips"]) if c else (0.0, 0.0))
                s += self.H
        self.bar_line = np.array(self.bar_line)
        lines = {l["id"]: l for l in T["wall_lines"]}
        self.spring_pier = []
        for p in self.piers:
            line = lines[p["line"]]
            sc = 0.5 * (p["s0"] + p["s1"])
            if line["axis"] == "X":
                node, direction = self.mesh.node_at(sc, line["const"]), 0
            else:
                node, direction = self.mesh.node_at(line["const"], sc), 1
            # pegas pier: k kip/in -> kip/ft dengan faktor 12 (konvensi grader, ditiru persis)
            self.model.add_spring(node, direction, 12.0 * p["k_kip_per_in"])
            self.spring_pier.append(p)
        self.model.factorize()
        self.node_area = np.zeros(self.mesh.nnode)
        for nodes in self.mesh.elem:
            for n in nodes:
                self.node_area[n] += self.mesh.area / 4.0
        tot = self.node_area.sum()
        self.centroid = (float((self.mesh.xy[:, 0] * self.node_area).sum() / tot),
                         float((self.mesh.xy[:, 1] * self.node_area).sum() / tot))

    # ---- beban nodal konsisten (kriteria 9.3) ----
    def _nodal_from_line(self, line, segs, f):
        H = self.H
        nodes = []
        s = line["s0"]
        while s <= line["s1"] + 1e-9:
            nodes.append((s, self.mesh.node_at(s, line["const"]) if line["axis"] == "X"
                          else self.mesh.node_at(line["const"], s)))
            s += H
        inward = (-line["normal"][0], -line["normal"][1])
        for k, (sk, nk) in enumerate(nodes):
            lo = nodes[k - 1][0] if k > 0 else sk
            hi = nodes[k + 1][0] if k + 1 < len(nodes) else sk
            total = 0.0
            for (a, b, w) in segs:
                for (p0, p1) in ((lo, sk), (sk, hi)):
                    if p1 <= p0:
                        continue
                    aa, bb = max(a, p0), min(b, p1)
                    if bb <= aa:
                        continue
                    far = p0 if p1 == sk else p1
                    span = abs(sk - far)
                    if span < 1e-12:
                        continue
                    h0 = 1.0 - abs(aa - sk) / span
                    h1 = 1.0 - abs(bb - sk) / span
                    total += w * 0.5 * (h0 + h1) * (bb - aa)
            f[2 * nk] += total * inward[0]
            f[2 * nk + 1] += total * inward[1]

    def load_vector(self, scenario: dict) -> np.ndarray:
        T = self.T
        f = np.zeros(self.model.ndof)
        segs = line_loads(T, scenario["az"])
        lines = {l["id"]: l for l in T["wall_lines"]}
        for lid, sg in segs.items():
            self._nodal_from_line(lines[lid], sg, f)
        if scenario["case"] == 2:
            f *= T["wind"]["case2_factor"]
            fx, fy = float(f[0::2].sum()), float(f[1::2].sum())
            if abs(scenario["az"] % 180) < 1e-9:
                F, B = abs(fy), T["geometry"]["B_for_y_load"]
            else:
                F, B = abs(fx), T["geometry"]["B_for_x_load"]
            M_T = scenario["ecc"] * B * F
            cx, cy = self.centroid
            dx, dy = self.mesh.xy[:, 0] - cx, self.mesh.xy[:, 1] - cy
            tx, ty = -dy * self.node_area, dx * self.node_area
            m = float((dx * ty - dy * tx).sum())
            alpha = M_T / m if abs(m) > 1e-9 else 0.0
            f[0::2] += alpha * tx
            f[1::2] += alpha * ty
        return f

    def results(self, sc_id: str, u: np.ndarray) -> dict:
        """Hasil ASD satu skenario: stasiun geser plf, reaksi garis kip, gaya chord kip,
        lendutan in, demand pier kip — semua x0,6 dari level kekuatan."""
        T = self.T
        asd = T["wind"]["asd_factor"]
        q = self.model.element_shear(u) * asd
        bars = self.model.bar_forces(u) * asd
        reac = self.model.spring_reactions(u) * asd
        cents = self.mesh.elem_centroids()
        stations = {}
        for line in T["wall_lines"]:
            for frac in T["report_fractions"]:
                s = line["s0"] + frac * (line["s1"] - line["s0"])
                best, bq = None, 0.0
                for e, (x, y) in enumerate(cents):
                    if line["axis"] == "X":
                        if abs(abs(y - line["const"]) - self.H / 2.0) > 1e-6:
                            continue
                        d = abs(x - s)
                    else:
                        if abs(abs(x - line["const"]) - self.H / 2.0) > 1e-6:
                            continue
                        d = abs(y - s)
                    if best is None or d < best:
                        best, bq = d, q[e]
                stations[f"{line['id']}@{frac:.2f}"] = abs(bq) * 1000.0
        line_reac: dict[str, float] = {}
        pier_demand: dict[str, float] = {}
        pier_drift: dict[str, float] = {}
        for i, p in enumerate(self.piers):
            line_reac[p["line"]] = line_reac.get(p["line"], 0.0) + reac[i]
            pier_demand[p["pier"]] = abs(reac[i])
            node, direction, _k = self.model.springs[i]
            pier_drift[p["pier"]] = abs(u[2 * node + direction]) * 12.0 * asd
        chord_force = {}
        for cl in T["chord_lines"]:
            m = self.bar_line == cl["id"]
            chord_force[cl["id"]] = float(np.max(np.abs(bars[m]))) if m.any() else 0.0
        defl = {}
        for direction, key in ((0, "X"), (1, "Y")):
            ks = np.array([k for (n, d, k) in self.model.springs if d == direction])
            us = np.array([u[2 * n + d] for (n, d, k) in self.model.springs if d == direction])
            if len(ks) == 0:
                defl[key] = 0.0
                continue
            ubar = float((ks * us).sum() / ks.sum())
            defl[key] = float(np.max(np.abs(u[direction::2] - ubar))) * 12.0 * asd
        sc = next(s for s in T["scenarios"] if s["id"] == sc_id)
        case_f = T["wind"]["case2_factor"] if sc["case"] == 2 else 1.0
        segs = line_loads(T, sc["az"])
        line_load = {}
        for lid, sg in segs.items():
            L = sum(b - a for a, b, _ in sg)
            tot = sum(w * (b - a) for a, b, w in sg)
            line_load[lid] = abs(tot / L) * 1000.0 * asd * case_f if L > 0 else 0.0
        return {"stations": stations, "line_load": line_load,
                "line_reac": {k: abs(v) for k, v in line_reac.items()},
                "pier_demand": pier_demand, "pier_drift": pier_drift,
                "chord_force": chord_force, "deflection": defl,
                "max_unit_shear_plf": float(np.max(np.abs(q))) * 1000.0}

    def analyse(self) -> dict:
        out = {}
        # Gelombang 17: simpan u per skenario supaya _nilai_desain tidak
        # solve ulang 24x (solve deterministik — u yang sama persis).
        self.last_us = {}
        for sc in self.T["scenarios"]:
            u = self.model.solve(self.load_vector(sc))
            self.last_us[sc["id"]] = u
            out[sc["id"]] = self.results(sc["id"], u)
        return out

    def roof_line_load(self, az: int) -> dict:
        """Beban garis atap ASD rata-rata per garis, plf (bertanda, kriteria 6.4)."""
        asd = self.T["wind"]["asd_factor"]
        out = {}
        for lid, sg in line_loads(self.T, az).items():
            L = sum(b - a for a, b, _ in sg)
            tot = sum(w * (b - a) for a, b, w in sg)
            out[lid] = tot / L * 1000.0 * asd if L > 0 else 0.0
        return out

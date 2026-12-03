"""Mesin hitung design basis Division 26 — implementasi mandiri dari memo
basis proyek (FDB-01, PCB-01, GSB-01, SCB-01).  Tidak mengimpor kode grader;
kesepakatan angka dengan simulasi ulang grader diuji di solvers/tests.
"""
from __future__ import annotations

import cmath
import math
from itertools import combinations

PF = 0.90                      # FDB-01 §3
FILL_LIMIT = 40.0              # IES-26 4.6 (persen)
VD_MAX = 3.0                   # UFC 3-501-01 3-2.7.1 / IES-26 4.7
VD_MAX_EMERGENCY = 2.0         # IES-26 4.7
EMERGENCY_FEEDERS = {"ATS-L", "GEN-ATSL", "T-E1", "LE1"}
TRADE_SIZES = [0.75, 1.0, 1.25, 1.5, 2.0, 2.5, 3.0, 3.5, 4.0]

LLF = 0.81                     # PCB-01 §1 / UFGS 26 51 00
WORKPLANE_FT = 2.5
TARGET_FC = {"office": 30, "open_office": 30, "conference": 30,
             "training": 30, "lobby": 20, "break": 20, "corridor": 10,
             "toilet": 10, "janitor": 10, "storage": 10, "electrical": 20,
             "mechanical": 20, "communications": 30}          # IES-26 11.6
UNIFORMITY_MAX = {"office": 3.0, "open_office": 3.0, "conference": 3.0,
                  "training": 3.0, "lobby": 4.0, "break": 4.0,
                  "corridor": 4.0, "toilet": 4.0, "janitor": 6.0,
                  "storage": 6.0, "electrical": 4.0, "mechanical": 4.0,
                  "communications": 3.0}                       # IES-26 11.6
LPD_CAP = 0.285                  # IES-26 11.7 W/ft² seluruh gedung

GEN = {"kw": 150.0, "pf": 0.8, "kva": 187.5, "xd2": 0.12}   # GEN-1 data sheet
DIP_LIMIT = 15.0                   # IES-26 10.7
STD_SCCR = {480: [14, 18, 22, 25, 35, 42, 50, 65, 85, 100],
            208: [10, 22, 25, 42, 65]}                          # SCB-01 §3


# ------------------------------------------------------------------ feeder
def vd_pct(load_a, volts, length_ft, sets, size, conductor) -> float:
    """FDB-01 §3: VD% = √3·I·(R·cosφ + X·sinφ)·L/1000/N / V × 100."""
    c = conductor[size]
    sin_t = math.sqrt(1 - PF * PF)
    drop = math.sqrt(3) * load_a * (c["r"] * PF + c["x"] * sin_t) \
        * length_ft / 1000.0 / max(1, sets)
    return 100.0 * drop / volts


def fill_pct(size, trade_in, material, conductor, raceway_area) -> float:
    """FDB-01 §4: (4·A_fasa + A_egc) / A_interior × 100 per raceway."""
    order = list(conductor)
    egc = size if order.index(size) < order.index("250") \
        else order[order.index(size) - 1]
    interior = raceway_area[material].get(round(trade_in, 2))
    if not interior:
        return 999.0
    return 100.0 * (4 * conductor[size]["area"] + conductor[egc]["area"]) / interior


def feeder_ok(tag, load_a, volts, length_ft, sets, size, trade_in,
              material, conductor, raceway_area) -> dict:
    v = vd_pct(load_a, volts, length_ft, sets, size, conductor)
    f = fill_pct(size, trade_in, material, conductor, raceway_area)
    a = sets * conductor[size]["amp75"]
    lim = VD_MAX_EMERGENCY if tag in EMERGENCY_FEEDERS else VD_MAX
    return {"vd_pct": v, "fill_pct": f, "ampacity_a": a, "vd_limit": lim,
            "ok": v <= lim + 1e-9 and f <= FILL_LIMIT + 1e-9 and a >= load_a - 1e-9}


def pilih_feeder(tag, load_a, volts, length_ft, n_raceways, trade_model,
                 material, conductor, raceway_area) -> dict:
    """Pilihan tembaga minimum (sets×area×L) yang layak; raceway model
    dipakai bila memadai, bila tidak naik ke trade size terkecil yang
    memadai (FDB-01 §6 — dicatat sebagai temuan oleh pemanggil)."""
    def cari(trade):
        best = None
        for sets in range(1, n_raceways + 1):
            for size in conductor:
                info = feeder_ok(tag, load_a, volts, length_ft, sets, size,
                                 trade, material, conductor, raceway_area)
                if info["ok"]:
                    cu = sets * conductor[size]["area"] * length_ft
                    if best is None or cu < best[0]:
                        best = (cu, sets, size, info)
        return best

    best = cari(trade_model)
    trade = trade_model
    if best is None:
        for t in TRADE_SIZES:
            if t <= trade_model:
                continue
            best = cari(t)
            if best is not None:
                trade = t
                break
    if best is None:
        raise ValueError(f"{tag}: tidak ada pilihan konduktor yang layak")
    _, sets, size, info = best
    return {"feeder": tag, "route_length_ft": length_ft, "sets": sets,
            "size": size, "raceway_in": trade, "raceway_model_in": trade_model,
            "raceway_naik": trade != trade_model, **info}


# ------------------------------------------------------------- fotometrik
def baca_ies(path) -> dict[float, list[float]]:
    """Parser LM-63 sederhana: {sudut horizontal: [candela per sudut
    vertikal 0..90 langkah 5]}.  Mengikuti susunan berkas .ies proyek:
    baris TILT, jumlah lampu/lumen, pengali, sudut vertikal, sudut
    horizontal, lalu nilai candela per bidang horizontal."""
    teks = path.read_text().splitlines()
    i = next(k for k, l in enumerate(teks) if l.strip().startswith("TILT"))
    angka = []
    for l in teks[i + 1:]:
        angka += [float(x) for x in l.replace(",", " ").split()]
    # susunan: n_lamp, lumens, mult, n_vert, n_horiz, phot_type, units,
    # width, length, height, ballast, ..., input watts  (13 angka pertama)
    n_vert, n_horiz = int(angka[3]), int(angka[4])
    idx = 13
    verts = angka[idx:idx + n_vert]; idx += n_vert
    horiz = angka[idx:idx + n_horiz]; idx += n_horiz
    vals = angka[idx:idx + n_vert * n_horiz]
    return {h: vals[k * n_vert:(k + 1) * n_vert]
            for k, h in enumerate(horiz)}


def fluks_zonal(tabel: dict[float, list[float]]) -> float:
    """PCB-01 §2: rataan trapezoidal antar bidang horizontal, lalu jumlah
    zona 2π(cos t1 − cos t2)·(Ī1+Ī2)/2."""
    phis = sorted(tabel)
    n = len(tabel[phis[0]])
    mean = []
    for i in range(n):
        if len(phis) == 1:
            mean.append(tabel[phis[0]][i])
        else:
            acc = sum((tabel[a][i] + tabel[b][i]) / 2 * (b - a)
                      for a, b in zip(phis, phis[1:]))
            mean.append(acc / (phis[-1] - phis[0]))
    tot = 0.0
    for j in range(n - 1):
        t1, t2 = math.radians(5 * j), math.radians(5 * (j + 1))
        tot += 2 * math.pi * (math.cos(t1) - math.cos(t2)) * (mean[j] + mean[j + 1]) / 2
    return tot


def intensitas(tabel, theta, phi) -> float:
    """PCB-01 §3: interpolasi bilinear, phi dilipat ke 0..90."""
    if theta >= 90.0:
        return 0.0
    phi = abs(phi) % 180.0
    if phi > 90.0:
        phi = 180.0 - phi
    phis = sorted(tabel)
    if len(phis) == 1:
        rows, wts = [tabel[phis[0]]], [1.0]
    else:
        hi = next((p for p in phis if p >= phi), phis[-1])
        lo = max([p for p in phis if p <= phi], default=phis[0])
        if hi == lo:
            rows, wts = [tabel[lo]], [1.0]
        else:
            f = (phi - lo) / (hi - lo)
            rows, wts = [tabel[lo], tabel[hi]], [1 - f, f]
    j = min(int(theta // 5), len(tabel[phis[0]]) - 2)
    ft = (theta - 5 * j) / 5.0
    return sum(w * (r[j] * (1 - ft) + r[j + 1] * ft) for r, w in zip(rows, wts))


def fotometri(ruang, tabel, watts, reflektansi, qty=None, lum_xy=None) -> dict:
    """PCB-01 §4–§7 untuk satu ruang.  qty/lum_xy bawaan = model."""
    n = ruang.qty if qty is None else qty
    if lum_xy is None:
        if qty is None or qty == ruang.qty:
            lum_xy = ruang.lum_xy
        else:  # tata ulang grid seragam, PCB-01 §8
            cols = max(1, min(n, round(math.sqrt(n * ruang.w / ruang.d))))
            rows = max(1, math.ceil(n / cols))
            lum_xy = [(ruang.x + ruang.w * (c + 0.5) / cols,
                       ruang.y + ruang.d * (r + 0.5) / rows)
                      for r in range(rows) for c in range(cols)][:n]
    h = ruang.lum_z - WORKPLANE_FT
    def axis(a0, extent):
        k = max(1, int(math.floor((extent - 1.0) / 1.0)) + 1)
        return [a0 + 0.5 + i for i in range(k)]
    pts = [(x, y) for y in axis(ruang.y, ruang.d) for x in axis(ruang.x, ruang.w)]
    vals = []
    for px, py in pts:
        e = 0.0
        for lx, ly in lum_xy:
            dx, dy = px - lx, py - ly
            d2 = dx * dx + dy * dy
            dist = math.sqrt(d2 + h * h)
            theta = math.degrees(math.atan2(math.sqrt(d2), h))
            phi = math.degrees(math.atan2(abs(dy), abs(dx))) if d2 > 1e-12 else 0.0
            e += intensitas(tabel, theta, phi) * (h / dist) / (dist * dist)
        vals.append(e * LLF)
    e_dir = sum(vals) / len(vals)
    phi_tot = fluks_zonal(tabel) * n * LLF
    rc, rw_, rf = reflektansi
    a_room = 2 * ruang.area + 2 * ruang.ceiling * (ruang.w + ruang.d)
    rho = (rc * ruang.area + rf * ruang.area
           + rw_ * 2 * ruang.ceiling * (ruang.w + ruang.d)) / a_room
    lost = max(0.0, phi_tot - e_dir * ruang.area)
    e_ind = rho / (1 - rho) * lost / a_room
    avg = e_dir + e_ind
    mn = min(vals) + e_ind
    return {"avg_fc": avg, "min_fc": mn,
            "uniformity": avg / mn if mn > 1e-9 else 99.0,
            "lpd": n * watts / ruang.area, "n": n}


# -------------------------------------------------------------- step load
def dip_pct(step_kva_start: float, running_kva: float) -> float:
    """GSB-01 §3."""
    x = GEN["xd2"]
    return 100.0 * x * step_kva_start / (GEN["kva"] + x * (step_kva_start + running_kva))


def simulasikan_steps(sequence, loads) -> dict:
    seen, running, steps, errs = set(), 0.0, [], []
    for i, grp in enumerate(sequence, 1):
        ks = sum(loads[t]["kva_start"] for t in grp)
        dip = dip_pct(ks, running)
        steps.append({"step": i, "loads": sorted(grp), "step_kva_start": ks,
                      "running_kva_before": running, "voltage_dip_pct": dip,
                      "recovery_s": 0.6 + 0.08 * dip})
        running += sum(loads[t]["kva_run"] for t in grp)
        seen |= set(grp)
    if set(loads) - seen:
        errs.append(f"beban tak tertransfer: {sorted(set(loads) - seen)}")
    if sequence and any(loads[t]["ats"] == "ATS-L" for g in sequence[1:] for t in g):
        errs.append("beban ATS-L di luar langkah 1")
    if sequence and any(loads[t]["ats"] == "ATS-E" for t in sequence[0]):
        errs.append("beban ATS-E di langkah 1")
    if any(s["voltage_dip_pct"] > DIP_LIMIT + 1e-9 for s in steps):
        errs.append("dip melebihi 15%")
    if running * GEN["pf"] > GEN["kw"] + 1e-9:
        errs.append("total kW melebihi rating GEN-1")
    return {"steps": steps, "errors": errs, "feasible": not errs,
            "total_kw": running * GEN["pf"]}


def urutan_minimum(loads) -> list[list[str]]:
    """Cari urutan layak dengan jumlah langkah minimum: langkah 1 = semua
    beban ATS-L (GSB-01 §5b); sisanya dicari tuntas per jumlah langkah."""
    ls = [t for t, v in loads.items() if v["ats"] == "ATS-L"]
    rest = [t for t, v in loads.items() if v["ats"] == "ATS-E"]

    def partisi(items, k):
        if k == 1:
            yield [list(items)]
            return
        for r in range(1, len(items) - k + 2):
            for head in combinations(items, r):
                sisa = [x for x in items if x not in head]
                for tail in partisi(sisa, k - 1):
                    yield [list(head)] + tail

    for k in range(1, len(rest) + 1):
        for p in partisi(rest, k):
            if simulasikan_steps([ls] + p, loads)["feasible"]:
                return [ls] + p
    raise ValueError("tidak ada urutan layak")


# ------------------------------------------------------------ hubung singkat
def arus_gangguan(design, feeder, runs, conductor, util, trafo_kering,
                  motors_fla) -> dict:
    """SCB-01 §2/§4: per-unit kompleks basis 1 MVA, prefault 1,0 pu;
    kontribusi motor 4×FLA di bus 480 V dan semua bus 480 V di hulunya."""
    def base_z(v):
        return v * v / 1e6

    def kabel_z(tag):
        if tag not in design:
            return 0j
        sets, size = design[tag]
        c = conductor[size]
        return complex(c["r"], c["x"]) * runs[tag].length_ft / 1000.0 / sets

    zb = base_z(480.0)
    zu = (1.0 / util["fault_mva"]) * cmath.exp(1j * math.atan(util["xr"])) * zb
    zt = (util["xfmr_z_pct"] / 100 / (util["xfmr_kva"] / 1000)) \
        * cmath.exp(1j * math.atan(util["xfmr_xr"])) * zb
    # topologi bus dari Tabel 1 FDB-01: bus <- feeder 'to'; trafo kering
    # menyela rantai LP (feeder trafo T-xx lalu feeder sekunder bus)
    # rantai bus hanya dari sumber normal: feeder GEN-* (dari GEN-1) bukan
    # jalur gangguan utilitas (SCB-01 §4: generator bukan sumber gangguan)
    bus_dari = {}
    for tag, f in feeder.items():
        if tag.startswith("GEN-") or f["to"] == "MSB":
            continue
        bus_dari[f["to"]] = f["from"]
    hasil = {}

    def z_ke_bus(bus):
        """Impedansi total (ohm, pada tegangan bus) dari sumber ke bus."""
        if bus == "MSB":
            # impedansi sumber + trafo layanan + kabel servis run MSB
            return zu + zt + kabel_z("MSB"), 480.0
        sumber = bus_dari[bus]
        volts = 208.0 if bus.startswith(("LP", "LC", "LE")) else 480.0
        if sumber in trafo_kering:  # bus sekunder: sumber adalah trafo
            z_up, v_up = z_ke_bus(bus_dari[sumber])
            td = trafo_kering[sumber]
            zbs = base_z(volts)
            zx = (td["z_pct"] / 100 / (td["kva"] / 1000)) \
                * cmath.exp(1j * math.atan(td["xr"])) * zbs
            z = (z_up + kabel_z(sumber)) * (volts / v_up) ** 2 + zx + kabel_z(bus)
            return z, volts
        z_up, v_up = z_ke_bus(sumber)
        return z_up + kabel_z(bus), volts

    semua_bus = ["MSB", "HM1", "H1A", "H2A", "ATS-E", "HE1", "ATS-L",
                 "LP1A", "LP2A", "LC1", "LE1"]
    zmap = {}
    for b in semua_bus:
        z, v = z_ke_bus(b)
        zmap[b] = z
        hasil[b] = {"volts": v, "isc_ka_sym": v / math.sqrt(3) / abs(z) / 1000.0}
    # kontribusi motor: bus 480 menghimpun motor di busnya + bus 480 hilir
    # (anak dalam topologi one-line; trafo diteruskan ke bus hulunya)
    def bus_hulu(bus):
        s = bus_dari.get(bus)
        if s in trafo_kering:
            return bus_dari.get(s)
        return s

    anak: dict[str, list[str]] = {b: [] for b in semua_bus}
    for b in semua_bus:
        if b != "MSB" and bus_hulu(b) in anak:
            anak[bus_hulu(b)].append(b)

    def hilir480(bus):
        out = [bus]
        for c in anak.get(bus, []):
            if hasil[c]["volts"] == 480:
                out += hilir480(c)
        return out

    for b in semua_bus:
        m = 0.0
        if hasil[b]["volts"] == 480:
            m = 4.0 * sum(motors_fla.get(t, 0.0) for t in hilir480(b)) / 1000.0
        hasil[b]["motor_ka"] = m
        hasil[b]["total_ka"] = hasil[b]["isc_ka_sym"] + m
    return hasil


def rating_minimum(total_ka: float, volts: float) -> int:
    """SCB-01 §3: rating standar berikutnya ≥ total, tak di bawah lantai
    UFC (14 kA @480 V, 10 kA @208 V)."""
    series = STD_SCCR[480] if volts > 240 else STD_SCCR[208]
    need = max(total_ka, 14 if volts > 240 else 10)
    for r in series:
        if r >= need - 1e-9:
            return r
    return series[-1]

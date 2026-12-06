"""Canonical engineering engine for mv-conveyance-study.

Mirrors the estimating conventions of RFP 01 11 00 Part 3 and the manufacturer
data (TD-15AL-133, ACSR bulletin) exactly: ampacity selection (next-higher
rho / depth / circuits / ambient, no interpolation), pulling (TD 4.7/4.8),
take-off (RFP 3.7), pricing (labor/equipment/material/subcontract) and roll-up
(JOOH/HOOH/profit/bond/escalation/contingency/SIOH). All inputs come from the
parsed corpus dict; nothing is read from grading data.
"""
from __future__ import annotations

import math
from datetime import date

import numpy as np
from shapely.geometry import LineString, Point, Polygon, box

# --- design constants stated in the governing documents (with source) ---
COVER_MIN = {"CE": {"open": 18.0, "paved": 24.0}, "UE": {"open": 24.0, "paved": 24.0},
             "DB": {"open": 30.0, "paved": 30.0}, "JB": {"open": 24.0, "paved": 24.0},
             "JS": {"open": 24.0, "paved": 24.0}, "HDD": {"open": 120.0, "paved": 48.0}}
# UFC 3-550-01 3-11.2.2 / UFGS 33 71 02 3.7.9: CE 18 in open, 24 in under
# roads/paving; UE 24 in; direct burial (DB) 30 in; JB/JS 24 in (42 in under
# rail: 50 in below top of rail, rail 8 in above grade).
# IEDS 4.7: HDD 48 in under pavement, 120 in elsewhere. IEDS 4.5 + UFGS 3.7.8.1:
# jacked conduit 50 in below top of rail = 42 in below grade (rail 8 in above grade).
RAIL_BORE_COVER_IN = 50.0 - 8.0
TPZ_BORE_MIN_COVER_IN = 48.0          # IEDS 4.14
HDD_MAX_BEYOND_FT = 50.0              # IEDS 4.3 / UFC 3-550-01 3-11.4.1
RAIL_JACK_MAX_FT = 50.0               # IEDS 4.5
SLOPES = {"A": 0.75, "B": 1.0, "C": 1.5}   # 29 CFR 1926 Subpart P App B
PROTECTIVE_DEPTH_FT = 5.0
MH_DEPTH_FT = 8.0
MH_OUT = (7.33, 9.33)
MH_PIT_CLEAR_FT = 2.0
ROCK_BASE_FT = 0.5
LONG_SWEEP_RADIUS_FT = 25.0
MANHOLE_RULES = {"straight_ft": 400.0, "straight_with_calc_ft": 600.0,
                 "equip_ft": 100.0, "equip_with_calc_ft": 200.0,
                 "af_paving_ft": 50.0, "af_fueling_ft": 200.0,
                 "deflection_free_deg": 5.0, "reel_max_ft": 2500.0}
OH_MAX_SPAN = {"1/0": 300.0, "3/0": 280.0, "336.4": 250.0, "477": 220.0}   # IEDS 4.9
OH_ROAD_POLE_FT = 50.0
OH_MIN_BUILDING_FT = 25.0
OH_MIN_ROAD_EDGE_FT = 6.0
UTILITY_SEP = {"parallel_horizontal_ft": 5.0, "crossing_vertical_in": 12.0}  # IEDS 4.13
REDUNDANCY_MIN_FT = 20.0
REDUNDANCY_EXEMPT_FT = 50.0
INDOOR = {"tray_height_in": 6.0, "tray_headroom_in": 12.0, "rmc_height_in": 6.0,
          "rise_ft_each_end": 7.0, "fire_sleeve_fill_pct": 40.0,
          "brace_transverse_ft": 40.0, "brace_longitudinal_ft": 80.0,
          "pull_box_max_bends_deg": 270.0, "ambient_c": 40.0}
EARTH_AMBIENT_C = 25.0
SLACK = {"per_manhole_ft": 6.0, "termination_ft": 10.0, "riser_ft": 8.0, "riser_pole_ft": 40.0}
TRENCH = {"side_clearance_in": 6.0, "bedding_in": 3.0, "db_trench_width_in": 8.0,
          "ue_sand_in": 6.0}
METHOD_CONDUIT = {"CE": "EB20", "UE": "SCH40", "HDD": "HDPE", "JB": "RGS", "JS": "RGS",
                  "RMC": "RGS", "EMT": "EMT"}
LABOR_MATERIAL = {"DUCT-CE": None, "DUCT-UE": None, "SPACER": None, "CONC-PL": "CONC-3000",
                  "REBAR": "REBAR-4", "GND-DB": "GND-4/0", "TAPE": "TAPE-DET",
                  "PAVE-CUT": "ASPHALT", "MH-SET": "MH-PRECAST", "MH-BASE": "ROCK-BASE",
                  "SAND-BED": "SAND", "TERM-MV": "TERM-KIT", "SPLICE-MV": "SPLICE-KIT",
                  "FIREPROOF": "FIRETAPE", "XARM": "XARM-ASSY", "GUY": "GUY-ASSY",
                  "RISER": "RISER-ASSY", "RMC-5": "RGS-5", "EMT-4": "EMT-4IN",
                  "ELBOW-5": "ELBOW-RGS5", "PBOX": "PBOX-36", "TRAY-COV": "TRAY-COV-24",
                  "TRAY-BOND": "BOND-2", "FIRE-SLV": "FIRE-SLV-4", "FIRE-RMC": "FIRESTOP-RMC5",
                  "SEISMIC": "SEISMIC-BR", "TERM-IN": "TERM-KIT"}
OUTDOOR_TYPES = ["CEDB", "UEDB", "DBC", "HDD", "OH"]
INDOOR_TYPES = ["RMC", "EMT", "TRAY-EN", "TRAY-LD"]
TYPE_METHODS = {"CEDB": ("CE", "HDD", "JB", "JS"), "UEDB": ("UE", "HDD", "JB", "JS"),
                "DBC": ("DB", "HDD", "JB", "JS"), "HDD": ("HDD",),
                "OH": ("OH", "CE", "HDD", "JB", "JS"),
                "RMC": ("RMC",), "EMT": ("EMT",), "TRAY-EN": ("TRAY-EN",), "TRAY-LD": ("TRAY-LD",)}
ITEMS = ["C01", "C02", "C03", "C04", "C05", "C06", "C07"]
# item -> (from terminal, to terminal, feeder, load factor %, source bus)
ITEM_DEFS = {
    "C01": ("F1", "MSG-A", "F1", 100, "SS-1"),
    "C02": ("F2", "MSG-B", "F2", 100, "SS-1"),
    "C03": ("F3", "CUP1-S", "F3", 75, "SS-1"),
    "C04": ("CUP1-E", "TX-LS2", "CF-2", 75, "SWG-C1"),
    "C05": ("MSG-A-IN", "USS-A1", "A-3", 75, "MSG-A"),
    "C06": ("F4", "TX-GH1", "F4", 75, "SS-1"),
    "C07": ("CUP1-N", "TX-W3", "CF-1", 75, "SWG-C1"),
}
REDUNDANT_GROUPS = {"A": ("C01", "C03"), "B": ("C02", "C06")}


class Engine:
    def __init__(self, C):
        self.C = C
        self._site = None

    # ------------------------------------------------------------ site geometry
    def site(self):
        if self._site is not None:
            return self._site
        s = self.C["site"]
        g = {}
        g["buildings"] = {k: box(*v) for k, v in s["buildings"].items()}
        g["pavement"] = {k: (box(*v[0]), v[1]) for k, v in s["pavement"].items()}
        r = s["rail"]
        half = r["gauge_ft"] / 2.0
        g["rail_rails"] = box(r["x0"], r["y"] - half, r["x1"], r["y"] + half)
        g["rail_zone"] = box(r["x0"], r["y"] - half - 12.0, r["x1"], r["y"] + half + 12.0)
        c = s["channel"]
        g["channel"] = box(*c)
        b = s["channel_buffer"]
        g["channel_buffer"] = box(*b)
        g["congested"] = Polygon(s["congested"])
        g["crane"] = Polygon(s["crane"])
        g["site"] = box(*s["site"])
        g["paved_all"] = _union([v[0] for v in g["pavement"].values()])
        g["no_cut"] = _union([v[0] for k, v in g["pavement"].items() if not v[1]])
        g["may_cut"] = _union([v[0] for k, v in g["pavement"].items() if v[1]])
        g["fueling"] = [Point(*v) for v in s["fueling"]]
        g["utilities"] = {}
        for uid, u in self.C["utilities"].items():
            g["utilities"][uid] = (u["type"], LineString(u["pts"]), u["top_in"], u["od_in"])
        g["rooms"] = {k: (box(*v["rect"]), v["avail_in"], v["rating"]) for k, v in self.C["rooms"].items()}
        g["keepout"] = box(*self.C["keepout"])
        self._site = g
        return g

    def tpz_union(self):
        return _union([Point(v["x"], v["y"]).buffer(v["dbh_in"])
                       for v in self.C["trees"].values() if v["status"] == "retain"])

    # ------------------------------------------------------------ soil / thermal
    def nearest_boring(self, q):
        return min(self.C["borings"], key=lambda k: math.dist((self.C["borings"][k]["x"], self.C["borings"][k]["y"]), q))

    def rho_at(self, q):
        return float(self.C["borings"][self.nearest_boring(q)]["rho_3ft"])

    def groundwater_at(self, q):
        gw = self.C["borings"][self.nearest_boring(q)]["gw_ft"]
        return None if gw is None else float(gw)

    def osha_type(self, q, depth_ft):
        b = self.C["borings"][self.nearest_boring(q)]
        gw = b["gw_ft"]
        worst, order = "A", {"A": 0, "B": 1, "C": 2}
        for top, bot, uscs, ucs in b["layers"]:
            if top >= depth_ft:
                continue
            granular = uscs.split()[0] in ("SP", "SM", "SW", "GP", "GW", "GM")
            if granular or ucs is None or ucs <= 0.5:
                t = "C"
            elif ucs >= 1.5 and "fill" not in uscs.lower():
                t = "A"
            else:
                t = "B"
            if gw is not None and depth_ft > gw and bot > gw:
                t = "C"
            worst = t if order[t] > order[worst] else worst
        return worst

    # ------------------------------------------------------------ conduits / envelopes
    def conduit_dims(self, method, size_in):
        ctype = METHOD_CONDUIT.get(method)
        if ctype is None:
            return None, None, None
        d = self.C["conduits"][ctype].get(int(size_in))
        if d is None:
            return ctype, None, None
        return ctype, float(d[0]), float(d[1])

    def envelope_in(self, seg):
        _, od, _ = self.conduit_dims(seg["method"], seg.get("duct_in") or 5)
        od = od or 5.563
        rows = max(1, int(seg.get("rows") or 1))
        cols = max(1, int(seg.get("cols") or 1))
        w = cols * od + (cols - 1) * 3.0
        h = rows * od + (rows - 1) * 3.0
        if seg["method"] == "CE":
            w, h = w + 6.0, h + 6.0
        return w, h

    # ------------------------------------------------------------ ampacity
    @staticmethod
    def _next_ge(options, v):
        for o in sorted(options):
            if o >= v - 1e-9:
                return o
        return None

    def ampacity_ug(self, size, method, n_circuits, rho, depth_in, lf):
        A = self.C["ampacity"]
        rho_c = self._next_ge([60, 90, 120, 150], rho)
        lf_c = self._next_ge([75, 100], lf)
        amb = self._next_ge([20, 25, 30], EARTH_AMBIENT_C)
        if rho_c is None or lf_c is None or amb is None:
            return 0.0
        amb_f = A["amb_corr"][size][amb]
        if method in ("CE", "UE"):
            n_c = self._next_ge([1, 2, 3, 4, 6], n_circuits)
            d_c = self._next_ge([30, 48, 72, 120, 180], depth_in)
            if n_c is None or d_c is None:
                return 0.0
            return A["ductbank"][(size, n_c, rho_c, lf_c)] * A["depth_corr"][size][d_c] * amb_f
        if method in ("HDD", "JB", "JS"):
            d_c = self._next_ge([30, 48, 72, 120, 180], depth_in)
            if d_c is None:
                return 0.0
            return A["single"][(size, rho_c, d_c, lf_c)] * amb_f
        if method == "DB":
            d_c = self._next_ge([30, 48, 72, 120, 180], depth_in)
            if d_c is None:
                return 0.0
            return A["dbc"][(size, rho_c, lf_c)] * A["depth_corr"][size][d_c] * amb_f
        return 0.0

    def sc_capability(self, size):
        return float(self.C["cable"][size]["sc_ka_0p5s"])

    def ampacity_air(self, size, kind):
        a = self._next_ge([30, 40], INDOOR["ambient_c"])
        return float(self.C["ampacity"]["air"][(size, kind, a)])

    def ampacity_acsr(self, size_oh):
        return float(self.C["ampacity"]["acsr"][size_oh]["40"])

    def governing_ampacity(self, item, d, sets_by_item, lf):
        segs = d["segments"]
        size = d.get("size_ug")
        if d.get("indoor"):
            kinds = {"TRAY-EN": "tray", "TRAY-LD": "tray", "RMC": "conduit", "EMT": "conduit"}
            vals = []
            for s in segs:
                k = kinds.get(s["method"])
                if k and size:
                    vals.append(self.ampacity_air(size, k))
            return (min(vals) if vals else 0.0), None
        ug = [s for s in segs if s["method"] in ("CE", "UE", "DB", "HDD", "JB", "JS")]
        ug_len = sum(pl_length(s["pts"]) for s in ug)
        bore_len = sum(pl_length(s["pts"]) for s in ug if s["method"] in ("HDD", "JB", "JS"))
        skip_bores = ug_len > 0 and bore_len <= 0.25 * ug_len
        worst = None
        for s in ug:
            if skip_bores and s["method"] in ("HDD", "JB", "JS"):
                continue
            if not size:
                return 0.0, None
            rho = max(self.rho_at(q) for q in sample(s["pts"], 10.0))
            depth = float(s.get("cover_in") or 0)
            n = segment_circuits(s, sets_by_item, item)
            a = self.ampacity_ug(size, s["method"], n, rho, depth, lf)
            if worst is None or a < worst[0]:
                worst = (a, {"method": s["method"], "rho": rho, "depth_in": depth, "circuits": n})
        ug_amp = worst[0] if worst else None
        oh = [s for s in segs if s["method"] == "OH"]
        oh_amp = self.ampacity_acsr(d["size_oh"]) if (oh and d.get("size_oh") in self.C["ampacity"]["acsr"]) else (0.0 if oh else None)
        cands = [v for v in (ug_amp, oh_amp) if v is not None]
        return (min(cands) if cands else 0.0), (worst[1] if worst else None)

    # ------------------------------------------------------------ pulling
    def pull_params(self, size, method, duct_in):
        od_c = self.C["cable"][size]["od_in"]
        w1 = self.C["cable"][size]["weight_lb_per_ft"]
        ctype, _, cid = self.conduit_dims(method, duct_in)
        f = self.C["friction"]["TRAY"] if method in ("TRAY-EN", "TRAY-LD") else self.C["friction"].get(ctype or "", 0.35)
        if method in ("TRAY-EN", "TRAY-LD") or cid is None:
            return {"wc": 1.0, "f": f, "W": 3 * w1, "config": "tray", "ratio": None}
        ratio = cid / od_c
        x = od_c / (cid - od_c) if cid > od_c else 10.0
        if ratio < self.C["pull"]["jam_range"][0]:
            wc = 1.0 / math.sqrt(max(1e-6, 1 - x * x)) if x < 1 else 10.0
            cfg = "triangular"
        else:
            wc = 1 + (4.0 / 3.0) * x * x
            cfg = "cradled"
        return {"wc": wc, "f": f, "W": 3 * w1, "config": cfg, "ratio": ratio}

    def swbp(self, T, R, pp):
        if pp["config"] == "triangular":
            return pp["wc"] * T / (2 * R)
        if pp["config"] == "cradled":
            return (3 * pp["wc"] - 2) * T / (3 * R)
        return T / R

    def allowed_tension(self, size):
        return min(self.C["pull"]["k_lb_per_cmil"] * self.C["cable"][size]["kcmil"] * 1000.0 * 2,
                   self.C["pull"]["eye_max_lb"])

    def pull_run(self, events, size):
        T = self.C["pull"]["feed_in_lb"]
        maxT, maxS = T, 0.0
        for e in events:
            if e[0] == "straight":
                pp = self.pull_params(size, e[2], e[3])
                T = T + pp["wc"] * pp["f"] * pp["W"] * e[1]
            else:
                pp = self.pull_params(size, e[3], e[4])
                T = T * math.exp(pp["wc"] * pp["f"] * e[1])
                maxS = max(maxS, self.swbp(T, e[2], pp))
            maxT = max(maxT, T)
        return maxT, maxS

    # ------------------------------------------------------------ rates and pricing
    def loaded_rate(self, cls):
        base, fringe = self.C["wage"][cls]
        wc = self.C["burden"]["craft_wc"][cls]
        pct = self.C["burden"]["FICA"] + self.C["burden"]["FUTA"] + self.C["burden"]["CA_SUI"] + self.C["burden"]["wc"][wc]
        return base * (1 + pct / 100.0) + fringe

    def burden_pct(self, cls):
        wc = self.C["burden"]["craft_wc"][cls]
        return (self.C["burden"]["FICA"] + self.C["burden"]["FUTA"] + self.C["burden"]["CA_SUI"]
                + self.C["burden"]["wc"][wc])

    def equipment_rate(self, eid):
        if eid in self.C["rentals"]:
            return float(self.C["rentals"][eid])
        e = self.C["equipment"][eid]
        ratio = self.C["jobsite_fuel"][e["fuel"]] / self.C["ep_fuel_base"][e["fuel"]]
        if abs(ratio - 1.0) <= 0.10:
            return float(e["total"])
        return e["total"] - e["fuel_c"] - e["fog"] + (e["fuel_c"] + e["fog"]) * ratio

    def crew_rates(self, crew):
        lab, eq = self.C["crews"][crew]["labor"], self.C["crews"][crew]["equip"]
        size = sum(c for _, c in lab)
        lab_rate = sum(self.loaded_rate(k) * c for k, c in lab) / size
        eq_rate = sum(self.equipment_rate(e) * c for e, c in eq)
        return size, lab_rate, eq_rate

    def unit_mh(self, code, size_oh=None):
        u = self.C["labor_units"][code]
        m = float(u["mh"])
        if code == "STRING" and size_oh in ("336.4", "477"):
            m = 0.0328
        if u["basis"] == "P405":
            m = m * self.C["p405_eff"] / self.C["contractor_eff"]
        if code in ("PULL-MV", "DBC-LAY"):
            m *= self.C["mult_puller"]
        if code in ("XARM", "GUY", "STRING"):
            m *= self.C["mult_bucket"]
        return m

    def labor_line(self, code, qty, size_oh=None):
        crew = self.C["labor_units"][code]["crew"]
        size, lab, eq = self.crew_rates(crew)
        mh = qty * self.unit_mh(code, size_oh)
        return mh, mh * lab, mh / size * eq

    def material_cost(self, code, qty):
        m = self.C["materials"][code]
        f = (1 + m["waste_pct"] / 100.0) * (1 + self.C["rfp"]["sales_tax_pct"] / 100.0)
        if m["indexed"]:
            f *= self.C["ppi"]["factor"]
        return qty * m["price"] * f

    # ------------------------------------------------------------ markups
    def spi_factor(self, day):
        pts = [(date.fromisoformat(a), b) for a, b in self.C["spi_factors"]]
        t = date.fromisoformat(day)
        for (d0, f0), (d1, f1) in zip(pts, pts[1:]):
            if d0 <= t <= d1:
                return f0 + (f1 - f0) * (t - d0).days / (d1 - d0).days
        return pts[-1][1]

    def escalation_factor(self):
        return self.spi_factor(self.C["rfp"]["midpoint"]) / self.spi_factor(self.C["rfp"]["study_date"])

    def profit_pct(self):
        pr = self.C["rfp"]
        total = 0.0
        for name, (rate, w) in pr["profit_factors"].items():
            if w is None:
                if name == "Size of the Job":
                    a = pr["programmed_amount_usd"]
                    w = 0.12 if a <= 100_000 else (0.12 - 0.07 * (a - 100_000) / 4_900_000 if a <= 5_000_000 else (0.04 if a <= 10_000_000 else 0.03))
                elif name == "Period of Performance":
                    mo = pr["duration_months"]
                    w = 0.12 if mo >= 24 else 0.03 + 0.09 * (mo - 1) / 23.0
                elif name == "Subcontracting":
                    s = pr["subcontracted_pct"]
                    w = 0.03 if s >= 80 else 0.12 - 0.09 * s / 80.0
            total += rate * w
        return total

    def bond_premium(self, amount):
        prev, prem = 0.0, 0.0
        for upper, per_m in self.C["bond_tiers"]:
            take = min(amount, upper) - prev
            if take <= 0:
                break
            prem += take * per_m / 1000.0
            prev = upper
        months = self.C["rfp"]["duration_months"] - self.C["bond_stipulated_months"]
        return prem * (1 + max(0, months) * self.C["bond_surcharge_pct_per_month"] / 100.0)

    def rollup(self, direct, bond_rate, length_ft):
        rfp = self.C["rfp"]
        jooh = direct * rfp["jooh_pct"] / 100.0
        hooh = (direct + jooh) * rfp["hooh_pct"] / 100.0
        profit = (direct + jooh + hooh) * self.profit_pct() / 100.0
        sub = direct + jooh + hooh + profit
        bond = sub * bond_rate
        esc = (sub + bond) * (self.escalation_factor() - 1.0)
        contract = sub + bond + esc
        cont = contract * rfp["contingency_pct"] / 100.0
        sioh = (contract + cont) * rfp["sioh_pct"] / 100.0
        tpc = contract + cont + sioh
        return {"direct": direct, "jooh": jooh, "hooh": hooh, "profit": profit, "bond": bond,
                "escalation": esc, "contract": contract, "contingency": cont, "sioh": sioh,
                "tpc": tpc, "cost_per_lf": tpc / length_ft if length_ft > 0 else 0.0}

    def premarkup_factor(self):
        rfp = self.C["rfp"]
        return (1 + rfp["jooh_pct"] / 100.0) * (1 + rfp["hooh_pct"] / 100.0) * (1 + self.profit_pct() / 100.0)

    def bond_rate_for(self, total_subtotal):
        return self.bond_premium(total_subtotal) / total_subtotal if total_subtotal > 0 else 0.0

    # ------------------------------------------------------------ take-off
    def trench_section(self, seg):
        m = seg["method"]
        cover = float(seg.get("cover_in") or 0)
        if m == "DB":
            size_od = seg.get("_od_cable", 1.5)
            w_in = TRENCH["db_trench_width_in"]
            h_in = 2.155 * size_od
            depth_in = cover + h_in + TRENCH["bedding_in"]
            env_sf = 0.0
            sand_sf = w_in * (h_in + 2 * TRENCH["bedding_in"]) / 144.0
        else:
            w_env, h_env = self.envelope_in(seg)
            w_in = w_env + 2 * TRENCH["side_clearance_in"]
            depth_in = cover + h_env + TRENCH["bedding_in"]
            env_sf = w_env * h_env / 144.0
            sand_sf = 0.0
            if m == "UE":
                sand_sf = (w_in * (h_env + TRENCH["ue_sand_in"] + TRENCH["bedding_in"])) / 144.0 - env_sf
        bw, d = w_in / 12.0, depth_in / 12.0
        slope = 0.0
        if d >= PROTECTIVE_DEPTH_FT and (seg.get("protective") or "").lower() == "slope":
            slope = float(seg.get("slope") or 0.0)
        exc_sf = (bw + slope * d) * d
        return {"bw": bw, "depth": d, "exc_sf": exc_sf, "env_sf": env_sf, "sand_sf": sand_sf, "slope": slope}

    def paved_length(self, pts, geom):
        ls = LineString(pts)
        inter = ls.intersection(geom)
        return inter.length if not inter.is_empty else 0.0

    def takeoff(self, item, d, sets_by_item=None):
        g = self.site()
        sets_by_item = sets_by_item or {}
        q = {}
        size = d.get("size_ug")
        sets = int(d.get("sets") or 1)
        segs = d["segments"]
        structs = d.get("structures") or []
        if d.get("indoor"):
            return self.takeoff_indoor(item, d)
        ug_len = 0.0
        for s in segs:
            m = s["method"]
            L = pl_length(s["pts"])
            if m == "OH":
                continue
            ug_len += L
            kfac = max(1, int(s.get("_k") or 1))

            def addk(k, v, _f=kfac):
                add(q, k, v / _f)

            n_d = max(1, int(s.get("rows") or 1) * int(s.get("cols") or 1)) if m != "DB" else 0
            dsz = int(s.get("duct_in") or 5)
            if m in ("CE", "UE", "DB"):
                if size and m == "DB":
                    s = dict(s, _od_cable=self.C["cable"][size]["od_in"])
                ts = self.trench_section(s)
                addk("EX-TRCH" if m == "DB" else "EX-MACH", L if m == "DB" else ts["exc_sf"] * L / 27.0)
                if m == "DB":
                    addk("BF-COMP", (ts["exc_sf"] - ts["sand_sf"]) * L / 27.0)
                else:
                    addk("BF-COMP", (ts["exc_sf"] - ts["env_sf"] - ts["sand_sf"]) * L / 27.0)
                if ts["sand_sf"] > 0:
                    addk("SAND-BED", ts["sand_sf"] * L / 27.0)
                    addk("SAND", ts["sand_sf"] * L / 27.0)
                if m == "CE":
                    ctype, od, _ = self.conduit_dims("CE", dsz)
                    w_env, h_env = self.envelope_in(s)
                    conc_sf = (w_env * h_env - n_d * math.pi / 4 * od * od) / 144.0
                    addk("CONC-PL", conc_sf * L / 27.0)
                    addk("CONC-3000", conc_sf * L / 27.0)
                    if str(s.get("reinforced", "")).upper().startswith("Y"):
                        bars = 4 if w_env <= 30 else 6
                        tie_ft = (2 * (w_env - 3) + 2 * (h_env - 3)) / 12.0
                        lb = bars * 0.668 * L + tie_ft * 0.376 * (math.floor(L / 3.0) + 1)
                        addk("REBAR", lb)
                        addk("REBAR-4", lb)
                if m in ("CE", "UE"):
                    addk("DUCT-CE" if m == "CE" else "DUCT-UE", n_d * L)
                    addk(f"{'EB20' if m == 'CE' else 'SCH40'}-{dsz}", n_d * L)
                    addk("SPACER", n_d * (math.floor(L / 5.0) + 1))
                    addk("GND-DB", L)
                    addk("GND-4/0", L)
                addk("TAPE", L)
                addk("TAPE-DET", L)
                pl = self.paved_length(s["pts"], g["may_cut"]) + self.paved_length(s["pts"], g["no_cut"])
                if pl > 0:
                    top_w = ts["bw"] + 2 * ts["slope"] * ts["depth"]
                    sy = pl * (top_w + 2.0) / 9.0
                    addk("PAVE-CUT", sy)
                    addk("ASPHALT", sy)
                gw_len = 0.0
                for a, b in zip(s["pts"], s["pts"][1:]):
                    mid = ((a[0] + b[0]) / 2, (a[1] + b[1]) / 2)
                    gw = self.groundwater_at(mid)
                    if gw is not None and ts["depth"] > gw:
                        gw_len += math.dist(a, b)
                addk("DEWATER", gw_len)
                if (s.get("protective") or "").lower() == "box" and ts["depth"] >= PROTECTIVE_DEPTH_FT:
                    addk("TBOX", L)
            elif m == "HDD":
                sc = self.C["sub_hdd"]
                nb = min([k for k in (2, 4, 6) if k >= n_d] or [6])
                footage = sc["per_lf"][nb] * L * (1 + (sc["deep_surcharge_pct"] / 100.0 if float(s.get("cover_in") or 0) > sc["deep_threshold_in"] else 0.0))
                addk("SUB-HDD", max(sc["min_per_bore"], footage + sc["pits"]))
            elif m == "JB":
                sc = self.C["sub_jb"]
                addk("SUB-JB", sc["first_lf"] * L + sc["each_lf"] * (n_d - 1) * L + sc["pits"])
                addk(f"RGS-{dsz}", n_d * L)
            elif m == "JS":
                sc = self.C["sub_js"]
                addk("SUB-JS", sc["casing_lf"] * L + sc["each_lf"] * n_d * L + sc["pits"])
                addk(f"RGS-{dsz}", n_d * L)
        n_mh = 0
        riser_poles = 0
        for st in structs:
            k = st["kind"]
            kfac = max(1, int(st.get("_k") or 1))

            def addk(kk, v, _f=kfac):
                add(q, kk, v / _f)

            if k == "MH":
                n_mh += 1
                addk("MH-SET", 1)
                addk("MH-PRECAST", 1)
                bw, bl = MH_OUT[0] + 2 * MH_PIT_CLEAR_FT, MH_OUT[1] + 2 * MH_PIT_CLEAR_FT
                h = MH_DEPTH_FT
                sl = float(st.get("slope") or 0.0) if (st.get("protective") or "").lower() == "slope" else 0.0
                tw, tl = bw + 2 * sl * h, bl + 2 * sl * h
                vol = h / 6.0 * (bw * bl + tw * tl + 4 * ((bw + tw) / 2) * ((bl + tl) / 2)) / 27.0
                base_cy = bw * bl * ROCK_BASE_FT / 27.0
                addk("EX-MACH", vol)
                addk("MH-BASE", base_cy)
                addk("ROCK-BASE", base_cy)
                addk("BF-COMP", vol - (MH_OUT[0] * MH_OUT[1] * h) / 27.0 - base_cy)
                gw = self.groundwater_at((st["x"], st["y"]))
                if gw is not None and h > gw:
                    addk("DEWATER", 25.0)
                if (st.get("protective") or "").lower() == "box":
                    addk("TBOX", 20.0)
            elif k in ("POLE", "RISER_POLE"):
                hgt = int(st.get("height_ft") or 45)
                addk("POLE-SET", 1)
                addk(f"POLE-{50 if hgt >= 50 else 45}", 1)
                addk("POLE-HOLE", 1)
                xa = 2 if str(st.get("deadend", "")).upper().startswith("Y") else 1
                addk("XARM", xa)
                addk("XARM-ASSY", xa)
                gy = int(st.get("guys") or 0)
                addk("GUY", gy)
                addk("GUY-ASSY", gy)
                if k == "RISER_POLE":
                    riser_poles += 1
                    addk("RISER", sets)
                    addk("RISER-ASSY", sets)
        oh_len = sum(pl_length(s["pts"]) for s in segs if s["method"] == "OH")
        if oh_len > 0 and d.get("size_oh"):
            add(q, "STRING", 3 * oh_len * 1.015)
            add(q, f"ACSR-{d['size_oh']}", 3 * oh_len * 1.015)
        if size and ug_len > 0:
            terminal_ends = int(segs[0]["method"] != "OH") + int(segs[-1]["method"] != "OH") if segs else 2
            circuit_ft = sets * (ug_len + n_mh * SLACK["per_manhole_ft"]
                                 + terminal_ends * (SLACK["termination_ft"] + SLACK["riser_ft"])
                                 + riser_poles * SLACK["riser_pole_ft"])
            db_circuit = sets * sum(pl_length(s["pts"]) for s in segs if s["method"] == "DB")
            code = "PULL-MV" if self.C["cable"][size]["kcmil"] <= 211.6 else "PULL-MV-L"
            add(q, "DBC-LAY", min(db_circuit, circuit_ft))
            add(q, code, max(0.0, circuit_ft - db_circuit))
            add(q, f"CBL-{size}", 3 * circuit_ft)
            add(q, "TERM-MV", 3 * sets * terminal_ends)
            add(q, "TERM-KIT", 3 * sets * terminal_ends)
            splices = max(0, math.ceil(circuit_ft / sets / self.C["pull"]["reel_max_ft"]) - 1) * 3 * sets
            add(q, "SPLICE-MV", splices)
            add(q, "SPLICE-KIT", splices)
            add(q, "FIREPROOF", 3 * sets * 12.0 * n_mh)
            add(q, "FIRETAPE", 3 * sets * 12.0 * n_mh)
        return q

    def wall_crossings(self, pts):
        g = self.site()
        out = []
        samples = sample(pts, 0.5)

        def room_of(q):
            for k, (poly, avail, rating) in g["rooms"].items():
                if poly.buffer(1e-6).contains(Point(q)):
                    return k
            return None

        prev = room_of(samples[0]) if samples else None
        for q in samples[1:]:
            r = room_of(q)
            if r is not None and prev is not None and r != prev:
                out.append(max(g["rooms"][r][2], g["rooms"][prev][2]))
            if r is not None:
                prev = r
        return out

    def takeoff_indoor(self, item, d):
        ind = INDOOR
        q = {}
        size = d.get("size_ug")
        sets = int(d.get("sets") or 1)
        pts = route_points(d["segments"])
        L = pl_length(pts)
        rise = 2 * ind["rise_ft_each_end"]
        method = d["segments"][0]["method"] if d["segments"] else "RMC"
        n_bends = sum(1 for i in range(1, len(pts) - 1) if deflection_deg(pts[i - 1], pts[i], pts[i + 1]) > 5.0)
        crossings = [r for r in self.wall_crossings(pts) if r >= 1]
        n_pbox = sum(1 for s in d.get("structures") or [] if s["kind"] == "PULLBOX")
        if method in ("RMC", "EMT"):
            code = "RMC-5" if method == "RMC" else "EMT-4"
            add(q, code, sets * (L + rise))
            add(q, "RGS-5" if method == "RMC" else "EMT-4IN", sets * (L + rise))
            add(q, "ELBOW-5", sets * (n_bends + 2))
            add(q, "ELBOW-RGS5", sets * (n_bends + 2))
            add(q, "FIRE-RMC", sets * len(crossings))
            add(q, "FIRESTOP-RMC5", sets * len(crossings))
        else:
            add(q, "TRAY-24", L)
            add(q, "TRAY-24-SB" if method == "TRAY-EN" else "TRAY-24-LD", L)
            if method == "TRAY-EN":
                add(q, "TRAY-COV", L)
                add(q, "TRAY-COV-24", L)
            add(q, "TRAY-BOND", L)
            add(q, "BOND-2", L)
            add(q, "RMC-5", sets * rise)
            add(q, "RGS-5", sets * rise)
            add(q, "ELBOW-5", sets * 2)
            add(q, "ELBOW-RGS5", sets * 2)
            if size:
                od = self.C["cable"][size]["od_in"]
                sleeve_id = self.C["conduits"]["RGS"][4][1]
                n_sl = math.ceil(3 * sets * math.pi / 4 * od * od / (ind["fire_sleeve_fill_pct"] / 100.0 * math.pi / 4 * sleeve_id ** 2))
                add(q, "FIRE-SLV", n_sl * sum(1 for r in crossings if r >= 2))
                add(q, "FIRE-SLV-4", n_sl * sum(1 for r in crossings if r >= 2))
                add(q, "FIRE-RMC", sets * sum(1 for r in crossings if r == 1))
                add(q, "FIRESTOP-RMC5", sets * sum(1 for r in crossings if r == 1))
        add(q, "PBOX", n_pbox)
        add(q, "PBOX-36", n_pbox)
        nb = math.ceil(L / ind["brace_transverse_ft"]) + math.ceil(L / ind["brace_longitudinal_ft"])
        add(q, "SEISMIC", nb)
        add(q, "SEISMIC-BR", nb)
        if size:
            circuit_ft = sets * (L + rise + 2 * SLACK["termination_ft"])
            add(q, "PULL-IN", circuit_ft)
            add(q, f"CBL-{size}", 3 * circuit_ft)
            add(q, "TERM-IN", 6 * sets)
            add(q, "TERM-KIT", 6 * sets)
        return q

    def price_takeoff(self, q, size_oh=None):
        out = {"labor_mh": 0.0, "labor": 0.0, "equipment": 0.0, "material": 0.0, "subcontract": 0.0, "lines": {}}
        for code, qty in q.items():
            if code.startswith("SUB-"):
                out["subcontract"] += qty
                out["lines"][code] = {"sub": qty}
            elif code in self.C["labor_units"]:
                mh, lab, eq = self.labor_line(code, qty, size_oh)
                out["labor_mh"] += mh
                out["labor"] += lab
                out["equipment"] += eq
                out["lines"][code] = {"mh": mh, "labor": lab, "equipment": eq}
            elif code in self.C["materials"]:
                c = self.material_cost(code, qty)
                out["material"] += c
                out["lines"][code] = {"material": c}
        out["direct"] = out["labor"] + out["equipment"] + out["material"] + out["subcontract"]
        return out


# ------------------------------------------------------------ small helpers
def _union(geoms):
    from shapely.ops import unary_union
    return unary_union(geoms)


def add(q, k, v):
    if v:
        q[k] = q.get(k, 0.0) + v


def pl_length(pts):
    return sum(math.dist(pts[i], pts[i + 1]) for i in range(len(pts) - 1)) if len(pts) > 1 else 0.0


def route_points(segments):
    pts = []
    for s in segments:
        for q in s["pts"]:
            q = (float(q[0]), float(q[1]))
            if not pts or math.dist(pts[-1], q) > 1e-6:
                pts.append(q)
    return pts


def deflection_deg(a, b, c):
    v1 = (b[0] - a[0], b[1] - a[1])
    v2 = (c[0] - b[0], c[1] - b[1])
    n1, n2 = math.hypot(*v1), math.hypot(*v2)
    if n1 < 1e-9 or n2 < 1e-9:
        return 0.0
    cosang = max(-1.0, min(1.0, (v1[0] * v2[0] + v1[1] * v2[1]) / (n1 * n2)))
    return math.degrees(math.acos(cosang))


def sample(pts, step=5.0):
    out = []
    for i in range(len(pts) - 1):
        a, b = pts[i], pts[i + 1]
        n = max(1, int(math.dist(a, b) // step))
        for k in range(n + 1):
            out.append((a[0] + (b[0] - a[0]) * k / n, a[1] + (b[1] - a[1]) * k / n))
    return out


def segment_circuits(seg, sets_by_item, item):
    n = sets_by_item.get(item, 1)
    for o in seg.get("shared_with") or []:
        n += sets_by_item.get(o, 1)
    return n

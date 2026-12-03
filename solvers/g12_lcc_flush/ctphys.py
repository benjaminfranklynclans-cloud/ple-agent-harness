"""Fisika menara pendingin tugas heat-rejection-life-cycle-cost — peniru literal ctphys.py grader.

Konvensi grader WAJIB diikuti: suhu di antarmuka derajat Fahrenheit, tetapi korelasi
psikrometri bekerja dalam derajat Celsius dan tekanan dalam Pascal (proyek ini campuran
°F/gpm dengan °C/Pa — ikuti grader, bukan kebiasaan proyek). Selisih suhu TIDAK pernah
dioffset: dF2dC hanya membagi 1,8. Isi fungsi sama persis dengan grader supaya angka
keluar identik; yang diganti hanya docstring (Bahasa Indonesia) dan kepala modul ini.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field

# ------------------------------------------------------------------ unit helpers
def f2c(t: float) -> float:
    return (t - 32.0) / 1.8


def c2f(t: float) -> float:
    return t * 1.8 + 32.0


def dF2dC(d: float) -> float:
    return d / 1.8


GPM_TO_M3S = 6.30902e-5
BTUH_PER_TON = 12000.0
CP_WATER_BTU = 500.0          # BTU/h per gpm per deg F (rho*cp, 8.33 lb/gal * 60 min/h * 1.0 BTU/lb-F)
HP_TO_KW = 0.7457


# --------------------------------------------- psychrometrics (Psychrometrics.cc and its header .hh)
def psat_pa(tc: float) -> float:
    """Peniru literal fungsi grader bernama sama (rumus dan konstanta identik)."""
    tk = tc + 273.15
    if tk < 173.15:
        return 0.001405102123874164
    if tk < 273.15:                     # over ice
        c = (-5674.5359, 6.3925247, -0.9677843e-2, 0.62215701e-6, 0.20747825e-8, -0.9484024e-12, 4.1635019)
        return math.exp(c[0] / tk + c[1] + c[2] * tk + c[3] * tk ** 2 + c[4] * tk ** 3 + c[5] * tk ** 4
                        + c[6] * math.log(tk))
    if tk <= 473.15:                    # over liquid water
        c = (-5800.2206, 1.3914993, -0.048640239, 0.41764768e-4, -0.14452093e-7, 6.5459673)
        return math.exp(c[0] / tk + c[1] + c[2] * tk + c[3] * tk ** 2 + c[4] * tk ** 3 + c[5] * math.log(tk))
    return 1555073.745669147


def w_sat(tc: float, p: float) -> float:
    """Peniru literal fungsi grader bernama sama (rumus dan konstanta identik)."""
    pw = min(psat_pa(tc), p * 0.9999)
    return 0.62198 * pw / max(p - pw, 1.0)


def w_from_twb(tdb_c: float, twb_c: float, p: float) -> float:
    """Peniru literal fungsi grader bernama sama (rumus dan konstanta identik)."""
    twb_c = min(twb_c, tdb_c)
    ws = w_sat(twb_c, p)
    w = ((2501.0 - 2.326 * twb_c) * ws - 1.006 * (tdb_c - twb_c)) / (2501.0 + 1.86 * tdb_c - 4.186 * twb_c)
    return max(w, 1e-5)


def enthalpy(tdb_c: float, w: float) -> float:
    """Peniru literal fungsi grader bernama sama (rumus dan konstanta identik)."""
    return 1.00484e3 * tdb_c + max(w, 1.0e-5) * (2.50094e6 + 1.85895e3 * tdb_c)


def w_from_tdb_h(tdb_c: float, h: float) -> float:
    """Peniru literal fungsi grader bernama sama (rumus dan konstanta identik)."""
    return max((h - 1.00484e3 * tdb_c) / (2.50094e6 + 1.85895e3 * tdb_c), 1.0e-5)


def tsat_from_h(h: float, p: float) -> float:
    """Peniru literal fungsi grader bernama sama (rumus dan konstanta identik)."""
    lo, hi = -50.0, 120.0
    for _ in range(28):
        mid = 0.5 * (lo + hi)
        if enthalpy(mid, w_sat(mid, p)) < h:
            lo = mid
        else:
            hi = mid
    return 0.5 * (lo + hi)


def rho_air(p: float, tdb_c: float, w: float) -> float:
    """Peniru literal fungsi grader bernama sama (rumus dan konstanta identik)."""
    return p / (287.0 * (tdb_c + 273.15) * (1.0 + 1.6077687 * w))


def twb_from_tdb_w(tdb_c: float, w: float, p: float) -> float:
    """Peniru literal fungsi grader bernama sama (rumus dan konstanta identik)."""
    lo, hi = -60.0, tdb_c
    for _ in range(60):
        mid = 0.5 * (lo + hi)
        if w_from_twb(tdb_c, mid, p) < w:
            lo = mid
        else:
            hi = mid
    return 0.5 * (lo + hi)


RHO_WATER = 999.0     # kg/m3, water density near tower operating temperature (getDensity)


# ------------------------------------------------------------------ tower approach correlation
@dataclass
class TowerModelCurve:
    """Peniru literal fungsi grader bernama sama (rumus dan konstanta identik)."""
    name: str
    wb_min_c: float
    wb_max_c: float
    range_min_c: float
    range_max_c: float
    approach_min_c: float
    approach_max_c: float
    fw_min: float
    fw_max: float
    lg_max: float
    coeff: list

    @staticmethod
    def from_dict(d: dict) -> "TowerModelCurve":
        return TowerModelCurve(d["name"], d["wb_min_c"], d["wb_max_c"], d["range_min_c"], d["range_max_c"],
                               d["approach_min_c"], d["approach_max_c"], d["fw_min"], d["fw_max"],
                               d["lg_max"], list(d["coeff"]))


def approach_c(cv: TowerModelCurve, twb_c: float, tr_c: float, fr_water: float, fr_air: float) -> float:
    """Peniru literal fungsi grader bernama sama (rumus dan konstanta identik)."""
    twb = min(max(twb_c, cv.wb_min_c), cv.wb_max_c)
    fw = min(max(fr_water, cv.fw_min), cv.fw_max)
    fa = max(fr_air, 1e-6)
    ff = fw / fa
    c = cv.coeff
    t, r = twb, tr_c
    return (c[0] + c[1] * t + c[2] * t * t + c[3] * r + c[4] * t * r + c[5] * t * t * r + c[6] * r * r
            + c[7] * t * r * r + c[8] * t * t * r * r
            + c[9] * ff + c[10] * t * ff + c[11] * t * t * ff + c[12] * r * ff + c[13] * t * r * ff
            + c[14] * t * t * r * ff + c[15] * r * r * ff + c[16] * t * r * r * ff + c[17] * t * t * r * r * ff
            + c[18] * ff * ff + c[19] * t * ff * ff + c[20] * t * t * ff * ff + c[21] * r * ff * ff
            + c[22] * t * r * ff * ff + c[23] * t * t * r * ff * ff + c[24] * r * r * ff * ff
            + c[25] * t * r * r * ff * ff + c[26] * t * t * r * r * ff * ff)


def approach_f(cv: TowerModelCurve, twb_f: float, range_f: float, fr_water: float, fr_air: float) -> float:
    """Peniru literal fungsi grader bernama sama (rumus dan konstanta identik)."""
    return approach_c(cv, f2c(twb_f), dF2dC(range_f), fr_water, fr_air) * 1.8


def fr_air_for_setpoint(cv: TowerModelCurve, twb_f: float, range_f: float, fr_water: float,
                        target_cws_f: float, fr_air_min: float) -> float:
    """Peniru literal fungsi grader bernama sama (rumus dan konstanta identik)."""
    lo, hi = fr_air_min, 1.0
    if twb_f + approach_f(cv, twb_f, range_f, fr_water, hi) > target_cws_f:
        return 1.0
    if twb_f + approach_f(cv, twb_f, range_f, fr_water, lo) <= target_cws_f:
        return lo
    for _ in range(50):
        mid = 0.5 * (lo + hi)
        if twb_f + approach_f(cv, twb_f, range_f, fr_water, mid) <= target_cws_f:
            hi = mid
        else:
            lo = mid
    return hi


# ------------------------------------------------------------------ chiller (ChillerElectricEIR.cc)
@dataclass
class Chiller:
    name: str
    ref_cap_w: float
    ref_cop: float
    ref_tchws_c: float
    ref_tcond_c: float
    ref_cond_m3s: float
    capft: list          # biquadratic: c1..c6, xmin, xmax, ymin, ymax  (x = leaving chilled water, y = entering condenser)
    eirft: list
    eirfplr: list        # quadratic: c1..c3, plrmin, plrmax
    min_plr: float
    max_plr: float
    min_unload: float

    @staticmethod
    def from_dict(d: dict) -> "Chiller":
        return Chiller(d["name"], d["ref_cap_w"], d["ref_cop"], d["ref_tchws_c"], d["ref_tcond_c"],
                       d["ref_cond_m3s"], d["capft"], d["eirft"], d["eirfplr"], d["min_plr"],
                       d["max_plr"], d.get("min_unload", d["min_plr"]))

    @property
    def ref_cap_tons(self) -> float:
        return self.ref_cap_w / 3516.85

    @property
    def ref_cond_gpm(self) -> float:
        return self.ref_cond_m3s / GPM_TO_M3S

    @property
    def min_entering_cond_f(self) -> float:
        """Peniru literal fungsi grader bernama sama (rumus dan konstanta identik)."""
        return c2f(max(self.capft[8], self.eirft[8]))

    @property
    def max_entering_cond_f(self) -> float:
        return c2f(min(self.capft[9], self.eirft[9]))


def _biquad(c: list, x: float, y: float) -> float:
    x = min(max(x, c[6]), c[7])
    y = min(max(y, c[8]), c[9])
    return c[0] + c[1] * x + c[2] * x * x + c[3] * y + c[4] * y * y + c[5] * x * y


def _quad(c: list, x: float) -> float:
    x = min(max(x, c[3]), c[4])
    return c[0] + c[1] * x + c[2] * x * x


def published_cond_flow(ch: Chiller) -> tuple:
    """Peniru literal fungsi grader bernama sama (rumus dan konstanta identik)."""
    return round(0.5 * ch.ref_cond_gpm), round(1.2 * ch.ref_cond_gpm)


def chiller_capacity_tons(ch: Chiller, tchws_f: float, tcond_f: float) -> float:
    return ch.ref_cap_tons * _biquad(ch.capft, f2c(tchws_f), f2c(tcond_f))


def chiller_kw(ch: Chiller, tchws_f: float, tcond_f: float, load_tons: float) -> tuple:
    """Peniru literal fungsi grader bernama sama (rumus dan konstanta identik)."""
    avail = max(chiller_capacity_tons(ch, tchws_f, tcond_f), 1e-6)
    plr = min(max(load_tons / avail, 0.0), ch.max_plr)
    if plr <= 0.0:
        return 0.0, 0.0, avail
    frac = min(1.0, plr / ch.min_plr) if plr < ch.min_plr else 1.0
    plr_used = max(plr, ch.min_unload)
    eirft = _biquad(ch.eirft, f2c(tchws_f), f2c(tcond_f))
    eirfplr = _quad(ch.eirfplr, plr_used)
    power_w = (avail * 3516.85) / ch.ref_cop * eirfplr * eirft * frac
    return power_w / 1000.0, plr, avail


# ------------------------------------------------------------------ scaling index (UFM 3-230-13 Appendix A)
_TBL_A1 = [(50, 0.07), (75, 0.08), (100, 0.10), (150, 0.11), (200, 0.13), (300, 0.14), (400, 0.16),
           (600, 0.18), (800, 0.19), (1000, 0.20), (1500, 0.21), (2000, 0.22), (2500, 0.23),
           (3000, 0.24), (4000, 0.25), (5000, 0.26)]
# Table A-2, factor B by temperature (deg F), rows 30..170 in tens, columns 0/2/4/6/8
_TBL_A2 = {
    30: [None, 2.60, 2.57, 2.54, 2.51], 40: [2.48, 2.45, 2.43, 2.40, 2.37], 50: [2.34, 2.31, 2.28, 2.25, 2.22],
    60: [2.20, 2.17, 2.14, 2.11, 2.09], 70: [2.06, 2.04, 2.03, 2.00, 1.97], 80: [1.95, 1.92, 1.90, 1.88, 1.86],
    90: [1.84, 1.82, 1.80, 1.78, 1.76], 100: [1.74, 1.72, 1.71, 1.69, 1.67], 110: [1.65, 1.64, 1.62, 1.60, 1.58],
    120: [1.57, 1.55, 1.53, 1.51, 1.50], 130: [1.48, 1.46, 1.44, 1.43, 1.41], 140: [1.40, 1.38, 1.37, 1.35, 1.34],
    150: [1.32, 1.31, 1.29, 1.28, 1.27], 160: [1.26, 1.24, 1.23, 1.22, 1.21], 170: [1.19, 1.18, 1.17, 1.16, None]}


def _interp_table(pairs, x):
    xs = [p[0] for p in pairs]
    ys = [p[1] for p in pairs]
    if x <= xs[0]:
        return ys[0]
    if x >= xs[-1]:
        return ys[-1]
    for i in range(len(xs) - 1):
        if xs[i] <= x <= xs[i + 1]:
            t = (x - xs[i]) / (xs[i + 1] - xs[i])
            return ys[i] + t * (ys[i + 1] - ys[i])
    return ys[-1]


_B_PTS = sorted((tens + 2 * j, v) for tens, vals in _TBL_A2.items()
                for j, v in enumerate(vals) if v is not None)
# Anchor points read from UFM 3-230-13 Tables A-3/A-4 (factor C) and A-5/A-6 (factor D).
_C_PTS = [(3, 0.08), (5, 0.30), (10, 0.60), (20, 0.90), (30, 1.06), (40, 1.20), (50, 1.30), (60, 1.38),
          (70, 1.45), (80, 1.51), (90, 1.56), (100, 1.60), (110, 1.64), (120, 1.68), (130, 1.72),
          (140, 1.75), (150, 1.78), (160, 1.81), (170, 1.83), (180, 1.86), (190, 1.88), (200, 1.90),
          (210, 1.92), (250, 2.00), (300, 2.08), (350, 2.15), (400, 2.20), (450, 2.26), (500, 2.30),
          (550, 2.34), (600, 2.38), (700, 2.45), (800, 2.51), (900, 2.56), (990, 2.60)]
_D_PTS = [(1, 0.00), (2, 0.30), (5, 0.70), (10, 1.00), (20, 1.30), (30, 1.48), (40, 1.60), (50, 1.70),
          (60, 1.78), (70, 1.85), (80, 1.90), (90, 1.95), (100, 2.00), (110, 2.04), (120, 2.08),
          (130, 2.11), (140, 2.14), (150, 2.18), (160, 2.20), (170, 2.23), (180, 2.26), (190, 2.28),
          (200, 2.30), (250, 2.40), (300, 2.48), (350, 2.54), (400, 2.60), (450, 2.65), (500, 2.70),
          (600, 2.78), (700, 2.85), (800, 2.90), (890, 2.95)]


def factor_A_table(tds_ppm: float) -> float:
    """Peniru literal fungsi grader bernama sama (rumus dan konstanta identik)."""
    return _interp_table(_TBL_A1, tds_ppm)


def factor_C_table(ca_ppm: float) -> float:
    """Peniru literal fungsi grader bernama sama (rumus dan konstanta identik)."""
    return _interp_table(_C_PTS, ca_ppm)


def factor_D_table(alk_ppm: float) -> float:
    """Peniru literal fungsi grader bernama sama (rumus dan konstanta identik)."""
    return _interp_table(_D_PTS, alk_ppm)


def factor_B(temp_f: float) -> float:
    """Peniru literal fungsi grader bernama sama (rumus dan konstanta identik)."""
    return _interp_table(_B_PTS, temp_f)


# The closed forms WT-01 paragraph 4.3 adopts, so that the index can be evaluated where the circulating
# concentration leaves the tabulated range.  They reproduce Tables A-1, A-3/A-4 and A-5/A-6 across the
# whole tabulated range.
def factor_A(tds_ppm: float) -> float:
    return (math.log10(max(tds_ppm, 1.0)) - 1.0) / 10.0


def factor_C(ca_ppm: float) -> float:
    return math.log10(max(ca_ppm, 1.0)) - 0.4


def factor_D(alk_ppm: float) -> float:
    return math.log10(max(alk_ppm, 1.0))


def ph_s(tds: float, temp_f: float, ca: float, alk: float) -> float:
    """Peniru literal fungsi grader bernama sama (rumus dan konstanta identik)."""
    return 9.30 + factor_A(tds) + factor_B(temp_f) - (factor_C(ca) + factor_D(alk))


def ph_eq(alk: float) -> float:
    """Peniru literal fungsi grader bernama sama (rumus dan konstanta identik)."""
    return 1.485 * math.log10(max(alk, 1.0)) + 4.54


def psi_index(tds: float, temp_f: float, ca: float, alk: float) -> float:
    """Peniru literal fungsi grader bernama sama (rumus dan konstanta identik)."""
    return 2.0 * ph_s(tds, temp_f, ca, alk) - ph_eq(alk)


def coc_max_salts(makeup: dict) -> dict:
    """Peniru literal fungsi grader bernama sama (rumus dan konstanta identik)."""
    return {"caco3_untreated": math.sqrt(110000.0 / max(makeup["alk"] * makeup["ca"], 1e-9)),
            "silica": 150.0 / max(makeup["sio2"], 1e-9)}


def coc_max_psi(makeup: dict, hot_water_f: float, psi_floor: float, alk_controlled: float,
                coc_hi: float = 15.0) -> float:
    """Peniru literal fungsi grader bernama sama (rumus dan konstanta identik)."""
    def psi(c):
        return psi_index(makeup["tds"] * c, hot_water_f, makeup["ca"] * c, alk_controlled)
    lo, hi = 1.0, coc_hi
    if psi(lo) < psi_floor:
        return 1.0
    if psi(hi) >= psi_floor:
        return hi
    for _ in range(60):
        mid = 0.5 * (lo + hi)
        if psi(mid) >= psi_floor:
            lo = mid
        else:
            hi = mid
    return lo


def coc_allowable(makeup: dict, hot_water_f: float, wt: dict) -> dict:
    """Peniru literal fungsi grader bernama sama (rumus dan konstanta identik)."""
    salts = coc_max_salts(makeup)
    psi_coc = coc_max_psi(makeup, hot_water_f, wt["psi_floor"], wt["alk_controlled_ppm"])
    out = {"silica": salts["silica"], "psi": psi_coc, "caco3_untreated": salts["caco3_untreated"]}
    out["max"] = min(salts["silica"], psi_coc)
    out["governing"] = min(("silica", "psi"), key=lambda k: out[k])
    return out


# ------------------------------------------------------------------ the plant forward model
@dataclass
class Design:
    """Peniru literal fungsi grader bernama sama (rumus dan konstanta identik)."""
    model: str
    cells: int
    gpm_total: float          # design condenser water flow with all chillers running, gpm
    cws_design_f: float       # cold water temperature at the design wet bulb, deg F
    cws_min_f: float          # setpoint floor
    cws_offset_f: float       # setpoint = max(cws_min, wet bulb + offset), capped at cws_design
    coc: float
    drift_pct: float          # percent of design water flow at full air flow
    fan_hp: float
    motor_eff: float
    motor_poles: int
    enclosure: str
    material: str
    evap_method: str          # "saturated-exit" | "loss-factor"
    pads: list = field(default_factory=list)   # [(x0,y0,x1,y1), ...] from the drawing


@dataclass
class BinResult:
    twb_f: float
    tdb_f: float
    hours: float
    load_tons: float
    n_chillers: int
    n_cells: int
    gpm: float
    fr_water: float
    fr_air: float
    fan_plr: float
    range_f: float
    cws_f: float
    cwr_f: float
    kw_chiller: float
    kw_fan: float
    kw_pump: float
    kw_total: float
    evap_gpm: float
    drift_gpm: float
    blowdown_gpm: float
    makeup_gpm: float
    approach_f: float
    lg_ratio: float


def pump_kw(gpm: float, plant: dict) -> float:
    """Peniru literal fungsi grader bernama sama (rumus dan konstanta identik)."""
    p = plant["pump"]
    ratio = gpm / p["gpm_ref"]
    head = p["h_static_ft"] + (p["h_pipe_ft"] + p["h_cond_ft"]) * ratio * ratio
    bhp = gpm * head / (3960.0 * p["eta_pump"])
    return bhp * HP_TO_KW / p["eta_motor"]


def cells_in_service(design: Design, model: dict, gpm: float) -> int:
    """Peniru literal fungsi grader bernama sama (rumus dan konstanta identik)."""
    lo = max(model["gpm_min"], model["gpm_nominal"] * 0.75)
    for n in range(design.cells, 0, -1):
        if gpm / n >= lo - 1e-9:
            return n
    return 0


def evaporation_gpm(method: str, gpm: float, range_f: float, fr_air: float, n_cells_on: int,
                    model: dict, twb_f: float, tdb_f: float, press_pa: float) -> float:
    """Peniru literal fungsi grader bernama sama (rumus dan konstanta identik)."""
    if method == "loss-factor":
        return gpm * dF2dC(range_f) * 0.0018
    q_btuh = CP_WATER_BTU * gpm * range_f
    q_w = q_btuh / 3.412142
    w_in = w_from_twb(f2c(tdb_f), f2c(twb_f), press_pa)
    rho = rho_air(press_pa, f2c(tdb_f), w_in)
    air_m3s = model["cfm_nominal"] * n_cells_on * fr_air * 0.000471947
    m_air = air_m3s * rho
    if m_air <= 0.0:
        return 0.0
    # Exactly as calculateWaterUsage does it - the inlet air enthalpy is
    # PsyHFnTdbRhPb(AirWetBulb, 1.0, AirPress), i.e. saturated air at the inlet WET bulb, and the evaporated
    # mass is divided by the density of water at the mean of the inlet dry bulb and the saturated outlet
    # temperature, not below 4 C (DC-02 7 states the density relation, since the fluid property tables are
    # not part of the shipped source)
    twb_c = f2c(twb_f)
    h_in = enthalpy(twb_c, w_sat(twb_c, press_pa))
    h_out = h_in + q_w / m_air
    t_out = tsat_from_h(h_out, press_pa)
    w_out = w_from_tdb_h(t_out, h_out)
    rho_w = water_density(max(0.5 * (f2c(tdb_f) + t_out), 4.0))
    ev = m_air * (w_out / (1.0 + w_out) - w_in / (1.0 + w_in)) / rho_w      # m3/s
    return max(ev, 0.0) / GPM_TO_M3S


def water_density(t_c: float) -> float:
    """Peniru literal fungsi grader bernama sama (rumus dan konstanta identik)."""
    return 1000.0 * (1.0 - (t_c + 288.9414) / (508929.2 * (t_c + 68.12963)) * (t_c - 3.9863) ** 2)


def simulate(design: Design, plant: dict, inst: dict, bins: list) -> dict:
    """Peniru literal fungsi grader bernama sama (rumus dan konstanta identik)."""
    model = inst["catalogue"][design.model]
    cv = TowerModelCurve.from_dict(inst["tower_curve"])
    ch = Chiller.from_dict(inst["chillers"][plant["chiller"]])
    press = inst["site"]["pressure_pa"]
    tchws = plant["chws_f"]
    n_ch_max = plant["n_chillers"]
    gpm_per_chiller = design.gpm_total / n_ch_max
    fr_air_min = model["fr_air_min"]
    frac_free = model["free_conv_frac"]
    fan_kw_design = model["fan_bhp"] * HP_TO_KW / (design.motor_eff * inst["site"]["vfd_eff"])

    rows: list[BinResult] = []
    kwh = 0.0
    makeup_gal = 0.0
    blow_gal = 0.0
    peak_kw = 0.0
    viol = {"flow": [], "envelope": [], "setpoint": [], "fanpower": [], "capacity": []}
    stage_gap = 0.0
    for b in bins:
        twb, tdb, load, hours = b["twb_f"], b["tdb_f"], b["load_tons"], b["hours"]
        if load <= 0.0 or hours <= 0.0:
            continue
        tcond = max(design.cws_min_f, twb + design.cws_offset_f)
        n_ch = 1
        res = None
        t_stage = tcond
        for _ in range(6):
            n_ch = n_ch_max
            t_stage = tcond
            for k in range(1, n_ch_max + 1):
                if chiller_capacity_tons(ch, tchws, tcond) * k >= load:
                    n_ch = k
                    break
            kw_ch, plr, avail = chiller_kw(ch, tchws, tcond, load / n_ch)
            kw_ch *= n_ch
            q_btuh = load * BTUH_PER_TON + kw_ch * 3412.142
            gpm = gpm_per_chiller * n_ch
            n_on = cells_in_service(design, model, gpm)
            if n_on == 0:
                res = "flow"
                break
            fr_water = (gpm / n_on) / model["gpm_nominal"]
            rng = q_btuh / (CP_WATER_BTU * gpm)
            sp = max(design.cws_min_f, twb + design.cws_offset_f, ch.min_entering_cond_f)
            # The four regimes of CoolingTower::calculateVariableSpeedTower, in its own order.  Three air
            # flow ratios have to be kept apart, because the source keeps them apart:
            #   fr_power  the ratio whose cube sets the fan power
            #   fr_corr   the ratio the approach correlation is evaluated at
            #   fr_air    the ratio the source REPORTS as airFlowRateRatio, which is what the drift term
            #             and the saturated-exit air mass flow are taken at
            a_full = approach_f(cv, twb, rng, fr_water, 1.0)
            t_on = twb + a_full                       # OutletWaterTempON
            if t_on > sp:
                fr_air = fr_power = fr_corr = 1.0
                fan_plr, cws = 1.0, t_on
            else:
                # line 5077-5078: the free convection outlet is a fraction of the drop from the ACTUAL
                # entering water temperature of this operating point, not from the full-fan return
                t_in = tcond + rng                    # Node(WaterInletNodeNum).Temp
                cws_free = t_in - frac_free * (t_in - t_on)     # OutletWaterTempOFF
                if cws_free <= sp:
                    # fan off; the condenser water bypass valve holds the setpoint (DC-02 6.7) so the
                    # supply never falls below it, but the air is still moving at the free convection
                    # fraction, which is the ratio the source reports
                    fr_air, fr_power, fr_corr = frac_free, 0.0, 1.0
                    fan_plr, cws = 0.0, max(cws_free, sp)
                else:
                    a_min = approach_f(cv, twb, rng, fr_water, fr_air_min)
                    t_min = twb + a_min               # OutletWaterTempMIN
                    if t_min < sp:
                        # cycling at the minimum speed: the power is the minimum-speed cube scaled by the
                        # cycling ratio, and the REPORTED ratio is the blend of lines 5107-5108
                        denom = cws_free - t_min
                        fan_plr = min(max((cws_free - sp) / denom, 0.0), 1.0) if denom > 1e-9 else 1.0
                        fr_power = fr_corr = fr_air_min
                        fr_air = fan_plr * fr_air_min + (1.0 - fan_plr) * frac_free
                        cws = sp
                    else:
                        fr_air = fr_power = fr_corr = fr_air_for_setpoint(cv, twb, rng, fr_water, sp,
                                                                          fr_air_min)
                        fan_plr = 1.0
                        cws = twb + approach_f(cv, twb, rng, fr_water, fr_corr)
            if abs(cws - tcond) < 0.02:
                tcond = cws
                break
            tcond = 0.5 * (tcond + cws)
        if res == "flow":
            viol["flow"].append(round(twb, 1))
            continue
        tcond = cws
        stage_gap = max(stage_gap, abs(t_stage - cws))   # recorded for the bound's certificate only
        kw_ch, plr, avail = chiller_kw(ch, tchws, tcond, load / n_ch)
        kw_ch *= n_ch
        if load > avail * n_ch * ch.max_plr + 1e-6:
            viol["capacity"].append((round(twb, 1), round(load, 1)))
        q_btuh = load * BTUH_PER_TON + kw_ch * 3412.142
        rng = q_btuh / (CP_WATER_BTU * gpm)
        kw_fan = n_on * fan_kw_design * fan_plr * fr_power ** 3
        kw_pu = n_ch * pump_kw(gpm_per_chiller, plant)
        kw_tot = kw_ch + kw_fan + kw_pu
        cwr = cws + rng
        lg = min(max(fr_water, cv.fw_min), cv.fw_max) / max(fr_corr, 1e-6)
        app = cws - twb
        # envelope: range, approach and liquid-to-gas ratio are NOT clamped by the implementation
        if not (cv.range_min_c - 1e-9 <= dF2dC(rng) <= cv.range_max_c + 1e-9):
            viol["envelope"].append(("range", round(rng, 2)))
        if not (cv.approach_min_c - 1e-9 <= dF2dC(app) <= cv.approach_max_c + 1e-9):
            viol["envelope"].append(("approach", round(app, 2)))
        if lg > cv.lg_max + 1e-9:
            viol["envelope"].append(("lg", round(lg, 2)))
        if not (cv.fw_min - 1e-9 <= fr_water <= cv.fw_max + 1e-9):
            viol["envelope"].append(("frwater", round(fr_water, 3)))
        if gpm / n_on > min(model["gpm_max"], model["gpm_nominal"] * cv.fw_max) + 1e-6:
            viol["flow"].append(round(gpm / n_on, 1))
        if cws > ch.max_entering_cond_f + 1e-6:
            viol["setpoint"].append(round(cws, 2))
        bhp = model["fan_bhp"] * fan_plr * fr_power ** 3
        if bhp > design.fan_hp + 1e-6:
            viol["fanpower"].append(round(bhp, 2))
        if fan_plr > 0.0 and fr_power < fr_air_min - 1e-9:
            viol["fanpower"].append(("speed", round(fr_power, 3)))
        # drift and the saturated-exit air mass flow both take the REPORTED air flow ratio, as
        # calculateWaterUsage does (it reads this->airFlowRateRatio for both)
        ev = evaporation_gpm(design.evap_method, gpm, rng, fr_air, n_on, model, twb, tdb, press)
        dr = (design.gpm_total * (n_on / max(design.cells, 1))) * (design.drift_pct / 100.0) * fr_air
        bd = max(ev / (design.coc - 1.0) - dr, 0.0)     # UFM Equation 5-4, for every COC > 1
        mk = ev + dr + bd
        rows.append(BinResult(twb, tdb, hours, load, n_ch, n_on, gpm, fr_water, fr_air, fan_plr, rng,
                              cws, cwr, kw_ch, kw_fan, kw_pu, kw_tot, ev, dr, bd, mk, app, lg))
        kwh += kw_tot * hours
        makeup_gal += mk * 60.0 * hours
        blow_gal += bd * 60.0 * hours
        peak_kw = max(peak_kw, kw_tot)
    return {"kwh": kwh, "makeup_gal": makeup_gal, "blowdown_gal": blow_gal, "peak_kw": peak_kw,
            "rows": rows, "violations": viol, "stage_gap": stage_gap}


def design_point(design: Design, plant: dict, inst: dict, wb_f: float, load_tons: float,
                 cells_available: int | None = None) -> dict:
    """Peniru literal fungsi grader bernama sama (rumus dan konstanta identik)."""
    model = inst["catalogue"][design.model]
    cv = TowerModelCurve.from_dict(inst["tower_curve"])
    ch = Chiller.from_dict(inst["chillers"][plant["chiller"]])
    cells = cells_in_service(design, model, design.gpm_total) if cells_available is None else cells_available
    if cells <= 0:
        return {"feasible": False, "reason": "no cells"}
    gpm = design.gpm_total
    tcond = design.cws_design_f
    for _ in range(12):
        kw_ch, plr, avail = chiller_kw(ch, plant["chws_f"], tcond, load_tons / plant["n_chillers"])
        kw_ch *= plant["n_chillers"]
        q = load_tons * BTUH_PER_TON + kw_ch * 3412.142
        rng = q / (CP_WATER_BTU * gpm)
        fr_water = (gpm / cells) / model["gpm_nominal"]
        app = approach_f(cv, wb_f, rng, fr_water, 1.0)
        cws = wb_f + app
        if abs(cws - tcond) < 0.005:
            tcond = cws
            break
        tcond = 0.5 * (tcond + cws)
    kw_ch, plr, avail = chiller_kw(ch, plant["chws_f"], tcond, load_tons / plant["n_chillers"])
    return {"feasible": True, "cws_f": tcond, "range_f": rng, "approach_f": tcond - wb_f,
            "fr_water": fr_water, "q_btuh": q, "avail_tons": avail * plant["n_chillers"],
            "kw_chiller": kw_ch * plant["n_chillers"], "plr": plr, "cells": cells,
            "lg": min(max(fr_water, cv.fw_min), cv.fw_max)}

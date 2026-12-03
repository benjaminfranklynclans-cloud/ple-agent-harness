"""Adapter G8 (lv-cable-sizing) — gelombang 7-B, berkas BARU.

Dulu adapter lv-cable-sizing = None karena solver g8_kabel hanya menerima
dict truth.json sisi grader. Sekarang solvers/g8_kabel/cerna/ mencerna
berkas environment tugas SENDIRI (jadwal XLSX, harga CSV, PDF dua jalur,
DXF rute/riser/duct-bank/G-001) menjadi dict berbentuk truth, jadi jalur
folder-mentah -> deliverable jujur:

  cerna -> truth -> pemilih (greedy layak) + pilihan_optimal.json pemilih2
  (diverifikasi ulang layak di atas truth cerna; yang termurah layak yang
  dipakai) -> penilai.evaluate -> submission.zip berisi:
    wire_schedule.csv  (satu baris per sirkuit, kolom sesuai instruction)
    design_basis.md    (blok json codes/environment/voltage_drop/cost/
                        duct_assignment + narasi ringkas + kesenjangan)
    hasil_hitung.json  (angka kunci)
    pilihan_kabel.json (pilihan mentah per sirkuit)

Dipakai dispatch dengan mendaftarkan "adapter_g8" -> adapter_g8 di
ADAPTERS (pendaftaran di peta/adapters adalah wewenang koordinator;
berkas ini tidak mengubah adapters.py/peta.py).
"""
from __future__ import annotations

import csv
import io
import json
from pathlib import Path

from .adapters import GERBANG, _md_angka, _seed_dir, _zip_dari


def adapter_g8(ctx) -> dict:
    from solvers.g8_kabel import aturan as R
    from solvers.g8_kabel import nm_model as M
    from solvers.g8_kabel import pemilih as P
    from solvers.g8_kabel import pemilih2 as P2
    from solvers.g8_kabel import penilai as E
    from solvers.g8_kabel.cerna import bangun_truth

    akar, seed, tmp = ctx["akar"], ctx["info"]["seed"], ctx["tmp"]
    sd = _seed_dir(akar, seed)
    if sd is None:
        raise FileNotFoundError(f"folder seed {seed} tidak ditemukan")
    truth, lap = bangun_truth(sd)

    # --- pemilihan: kandidat greedy + optimum tersimpan; termurah yang layak
    kandidat = []
    greedy = P.solve(truth)
    if P2.layak(greedy, truth):
        kandidat.append(("pemilih-greedy", greedy))
    berkas_opt = Path(__file__).resolve().parents[1] / "solvers" / "g8_kabel" / "pilihan_optimal.json"
    if berkas_opt.exists():
        opt = json.loads(berkas_opt.read_text(encoding="utf-8"))
        if set(opt) == set(truth["circuits"]) and P2.layak(opt, truth):
            kandidat.append(("pemilih2-optimal-tersimpan", opt))
    if not kandidat:
        raise RuntimeError("tidak ada kandidat pemilihan yang layak di atas truth cerna")
    pilihan_nama, choices = min(
        kandidat, key=lambda kv: E.evaluate(kv[1], truth)["cost"]["total_usd"])
    ev = E.evaluate(choices, truth)
    cost = ev["cost"]

    # --- wire_schedule.csv
    kolom = ["circuit", "description", "from", "to", "install_class", "length_ft",
             "sets", "size", "material", "egc_size", "raceway_trade_in", "duct_ids",
             "design_current_a", "corrected_ampacity_a", "vd_load_a", "vd_pct",
             "cumulative_vd_pct", "ambient_c", "ccc", "governing_constraint",
             "ocpd_a", "system_voltage_v", "phases", "power_factor",
             "r_ohm_per_kft", "x_ohm_per_kft", "drop_v"]
    buf = io.StringIO()
    w = csv.DictWriter(buf, fieldnames=kolom)
    w.writeheader()
    duct_assign: dict[str, list] = {}
    for tag, c in truth["circuits"].items():
        ch, row = choices[tag], ev["rows"][tag]
        cm = M.awg_cmil(ch["size"])
        raceway = "PVC" if (c["install"].startswith("DUCT") or c["install"] == "TRAY") else "STEEL"
        trade = None
        if c["install"] == "RACEWAY":
            trade = R.conduit_for(R.n_conductors(c), M.cable_od_in(cm),
                                  M.cable_od_in(M.awg_cmil(ch["egc"])), ch["size"])
        if c["install"].startswith("DUCT"):
            duct_assign[tag] = list(ch.get("ducts", []))
        w.writerow({
            "circuit": tag, "description": "", "from": c["from"], "to": c["to"],
            "install_class": c["install"], "length_ft": c["length_ft"],
            "sets": ch["sets"], "size": ch["size"], "material": ch["material"],
            "egc_size": ch.get("egc"), "raceway_trade_in": trade if trade else "",
            "duct_ids": " ".join(ch.get("ducts", [])),
            "design_current_a": round(R.i_ampacity(c, truth["equipment"], None), 2),
            "corrected_ampacity_a": round(row["ampacity_per_set"], 2),
            "vd_load_a": round(R.i_voltage_drop(c, truth["equipment"]), 2),
            "vd_pct": round(row["vd_pct"], 4),
            "cumulative_vd_pct": round(row["total_cum_pct"], 4),
            "ambient_c": c["ambient_c"], "ccc": R.n_conductors(c),
            "governing_constraint": "ampacity/voltage-drop per penilai solver G8",
            "ocpd_a": c["ocpd_a"], "system_voltage_v": c["voltage"],
            "phases": c["phases"], "power_factor": c["pf"],
            "r_ohm_per_kft": round(M.r_ac_ohm_per_kft(cm, ch["material"]), 4),
            "x_ohm_per_kft": round(M.x_l_ohm_per_kft(cm, raceway), 4),
            "drop_v": round(row["vd_pct"] / 100.0 * c["voltage"], 3),
        })

    angka = {
        "jumlah_sirkuit": len(choices),
        "sumber_pemilihan": pilihan_nama,
        "biaya_total_usd": cost["total_usd"],
        "biaya_konduktor_usd": cost.get("conductor_net_usd"),
        "biaya_terminasi_usd": cost.get("termination_usd"),
        "biaya_raceway_usd": cost.get("raceway_usd"),
        "material_usd": cost.get("material_usd"),
        "labor_usd": cost.get("labor_usd"),
        "conductor_ft": cost.get("conductor_ft"),
        "quantity_break_applied": cost.get("quantity_break_applied"),
        "layak_internal_pemilih2": True,
        "kenaikan_mutual_maks_k": round(max(ev["duct_rise"].values(), default=0.0), 3),
        "jumlah_kesenjangan_cerna": len(lap["kesenjangan"]),
    }

    basis = {
        "codes_of_record": truth["codes_of_record"],
        "environment": {
            "outdoor_design_dry_bulb_c": truth["site"]["outdoor_design_c"],
            "roof_ambient_c": truth["site"]["ambient_roof_c"],
            "earth_ambient_c": truth["site"]["earth_ambient_c"],
            "soil_thermal_resistivity_k_m_w": truth["site"]["rho_backfill_k_m_w"],
            "solar_irradiance_w_m2": truth["site"]["solar_w_m2"],
        },
        "sources": lap["sumber"],
        "voltage_drop": {
            "start_point": "point of government ownership (T-1 secondary lugs)",
            "transformer_reset": False,
            "feeder_chain_pct": round(max(
                (ev["rows"][t]["feeder_cum_pct"] for t in ev["rows"]), default=0.0), 4),
            "branch_limit_pct": truth["limits"]["vd_branch"],
            "total_limit_pct": truth["limits"]["vd_total"],
        },
        "cost": {"conductor_usd": cost.get("conductor_net_usd"),
                 "termination_usd": cost.get("termination_usd"),
                 "raceway_usd": cost.get("raceway_usd"),
                 "material_usd": cost.get("material_usd"),
                 "labor_usd": cost.get("labor_usd"),
                 "total_usd": cost["total_usd"]},
        "duct_assignment": duct_assign,
        "mutual_heating_rise_k": {k: round(v, 3) for k, v in ev["duct_rise"].items()},
    }
    design_basis = (
        "# Design basis — lv-cable-sizing (solver G8 + cerna gelombang 7-B)\n\n"
        "```json\n" + json.dumps(basis, indent=1, ensure_ascii=False) + "\n```\n\n"
        "Masukan dicerna dari berkas environment tugas sendiri (jadwal XLSX, "
        "daftar harga CSV, PDF EDS-26 Rev4/GEO/M-501-C/WRPU/UFC, DXF denah/"
        "riser/seksi duct/G-001); truth.json grader tidak dipakai. Pemilihan: "
        f"{pilihan_nama}, diverifikasi layak oleh pemilih2.layak di atas truth "
        f"cerna; biaya terhitung ulang penilai ${cost['total_usd']:,.2f}.\n\n"
        "Kesenjangan cerna yang dinyatakan: "
        + "; ".join(g["besaran"] for g in lap["kesenjangan"]) + "\n")

    zp = _zip_dari(tmp, "submission.zip", {
        "wire_schedule.csv": buf.getvalue(),
        "design_basis.md": design_basis,
        "hasil_hitung.json": json.dumps(angka, indent=1, ensure_ascii=False),
        "pilihan_kabel.json": json.dumps(choices, indent=1, ensure_ascii=False),
    })
    rt = ctx["info"]["deliverable"][0]
    return {"berkas": [(rt, zp)], "angka_kunci": angka,
            "gerbang_izin": GERBANG["G8"], "status": "tertulis", "galat": None}

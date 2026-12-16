"""Penulis memo permission-to-operate deterministik (G10 DER).

Pola sama dengan harness.memo_g10 (bangun_backfeed /
bangun_solar_supplemental): fakta dan angka diekstrak dari rekaman saat
jalan (instruction + berkas subjek bernama ID aplikasi/Corwyn), narasi
templat Inggris berslot di atas determinasi itu, dan gerbang angka
periksa_angka_memo di akhir menolak bilangan tanpa sumber.

Determinasi yang dikunci modul ini (diturunkan dari rekaman, bukan
diandaikan): satu-satunya penghalang adalah rantai daya telemetri —
station service RTU hanya dari SWBD-PV di hilir recloser POI yang ISA
§6.1 tahan terbuka sebelum PTO (pengecualian hanya witness test), UPS
terbatas jam, sehingga RTU mati sejak malam witness test dan syarat
telemetri hidup TCS-02 §5(c) pada saat PTO terbit tidak terpenuhi.
Bila fakta kunci tidak ditemukan / tidak konsisten, gagal keras
(ValueError) — modul tidak mengarang vonis pengganti.
"""
from __future__ import annotations

import re
from datetime import datetime, timedelta
from pathlib import Path

from . import memo_docx as M
from .memo_g10 import (_cari_satu, _indeks, _tarik, bilangan_dari_teks,
                       folder_files, instruksi, periksa_angka_memo)


def _wajib(pola: str, teks: str, nama: str) -> str:
    """Tarik satu fakta kunci; tidak ditemukan = gagal keras."""
    nilai = _tarik(pola, teks)
    if not nilai:
        raise ValueError(f"fakta kunci PTO tidak ditemukan di rekaman: {nama}")
    return nilai


def _wajib_ada(pola: str, teks: str, nama: str) -> None:
    if not re.search(pola, teks or "", re.I | re.S):
        raise ValueError(f"fakta kunci PTO tidak ditemukan di rekaman: {nama}")


def bangun_permission_to_operate(akar: Path, tujuan: Path):
    """Memo ke SOC: PTO tidak bisa terbit pada tanggal diminta di atas
    rekaman apa adanya; prasyarat perbaikan + penanggungnya sebelum
    tanggal itu. Mengembalikan (tujuan, angka)."""
    akar, tujuan = Path(akar), Path(tujuan)
    teks_instr = instruksi(akar)
    penerima = _wajib(r"^(\w+ \w+) in the System Operations Center",
                      teks_instr, "penerima SOC di instruction")
    situs = _wajib(r"Permission to Operate for (.+?) \(PXA-",
                   teks_instr, "nama situs di instruction")
    id_app = _wajib(r"\((PXA-\d{4}-\d{4})\)", teks_instr,
                    "ID aplikasi di instruction")
    tgl_pto = _wajib(r"on (\d{2}/\d{2}/\d{4}), the date",
                     teks_instr, "tanggal PTO diminta di instruction")
    pelanggan = _wajib(r"the date (.+?) asked for", teks_instr,
                       "pelanggan di instruction")
    tgl_rekaman = _wajib(r"as it stands at (\d{2}/\d{2}/\d{4})",
                         teks_instr, "tanggal rekaman di instruction")
    _wajib_ada(r"reviewing engineer \(P\.E\.\)", teks_instr,
               "penanda tangan reviewing engineer (P.E.)")

    folder_files(akar)  # gagal keras bila folder files tidak ada
    idx = _indeks(akar)
    rel_check, check = _cari_satu(
        idx, rf"{re.escape(id_app)}.*Commissioning_Checklist\.pdf$")
    rel_wt, wt = _cari_satu(
        idx, rf"{re.escape(id_app)}.*Witness_Test_Record.*\.pdf$")
    rel_equip, equip = _cari_satu(
        idx, rf"{re.escape(id_app)}.*Equipment_Schedule\.xlsx$")
    rel_mon, mon = _cari_satu(
        idx, rf"{re.escape(id_app)}.*Monitoring_and_Communications"
             r"_Schedule\.xlsx$")
    rel_isa, isa = _cari_satu(idx, r"ISA-.*Executed_Agreement\.docx$")
    rel_tcs, tcs = _cari_satu(idx, r"TCS-02.*\.pdf$")
    rel_soc, soc = _cari_satu(idx, r"SOC_PTO_Hold_Log\.xlsx$")
    if id_app not in isa or pelanggan not in isa:
        raise ValueError("ISA tereksekusi yang ditemukan bukan ISA subjek "
                         f"{id_app} / {pelanggan}: {rel_isa}")
    if "backfeed" in isa.lower():
        raise ValueError("ISA subjek memuat klausul backfeed; templat "
                         "determinasi PTO ini tidak berlaku")

    # --- checklist CX (status per tanggal rekaman) ---
    no_check = _wajib(r"Doc no\. (CX-[A-Z]+-\d+)", check, "nomor checklist")
    kapasitas = int(_wajib(r"Nameplate (\d+) kW", check, "kapasitas nameplate"))
    feeder = _wajib(r"Feeder (ALN-\d+)", check, "feeder")
    no_permit = _wajib(r"permit (WEP-\d+-\d+)", check, "nomor permit AHJ")
    tgl_ahj = _wajib(r"Final approval (\d{2}/\d{2}/\d{4})", check,
                     "tanggal AHJ final approval")
    tgl_wt = _wajib(r"Witness test ENG-PRC-\d+ Held (\d{2}/\d{2}/\d{4})",
                    check, "tanggal witness test")
    no_order = _wajib(r"switching order (?:§[\d.]+,?\s*){0,2}(DO-\d+-\d+)",
                      check, "switching order witness test")
    no_wt = _wajib(r"record (WT-\d+-\d+)", check, "nomor record witness test")
    _wajib_ada(r"all test points passed", check, "witness test lulus")
    tgl_soc = _wajib(r"Telemetry live at the SOC, confirmed by .*?"
                     r"(\d{2}/\d{2}/\d{4})", check,
                     "konfirmasi telemetri SOC")
    tgl_isa = _wajib(r"Interconnection Service Agreement .*?Executed "
                     r"(\d{2}/\d{2}/\d{4})", check, "tanggal ISA tereksekusi")
    no_meter = _wajib(r"Revenue meter (RM-\d+)", check, "nomor revenue meter")
    tgl_meter = _wajib(r"delivered and received registers verified, "
                       r"(\d{2}/\d{2}/\d{4})", check, "tanggal meter teruji")
    model_inv = _wajib(r"Inverter CEL check .*?(\w+-\d+C) \(\d+\)", check,
                       "model inverter di CEL")
    no_cel = _wajib(r"(CEL-\d+-Q\d)", check, "nomor CEL inverter")

    # --- witness test record ---
    if _wajib(r"Doc no\. (WT-\d+-\d+)", wt, "nomor WT record") != no_wt:
        raise ValueError("nomor WT record tidak cocok dengan checklist")
    jam_tutup = _wajib(r"POI recloser closed at (\d{2}:\d{2})", wt,
                       "jam recloser ditutup")
    jam_buka = _wajib(r"opened at (\d{2}:\d{2}) locally by Distribution "
                      r"Operations", wt, "jam recloser dibuka")
    if _wajib(r"switching order (DO-\d+-\d+)", wt,
              "switching order di WT record") != no_order:
        raise ValueError("switching order WT record tidak cocok checklist")
    _wajib_ada(r"All test points .*?passed\. Witness test complete; "
               r"disposition: pass", wt, "disposisi witness test pass")

    # --- schedule E-101 (rantai daya) & E-401 (titik per-inverter) ---
    gambar_equip = _wajib(r"Drawing (E-\d+)", equip, "nomor gambar schedule "
                          "peralatan")
    if int(_wajib(r"A (\d+) kW ac .*?array", equip,
                  "kapasitas di schedule peralatan")) != kapasitas:
        raise ValueError("kapasitas schedule peralatan tidak cocok checklist")
    _wajib_ada(r"secondary cable bus to SWBD-PV", equip,
               "SWBD-PV di hilir transformator dari POI")
    _wajib_ada(r"TX-1 \|.*?fed from a .*?breaker in SWBD-PV", equip,
               "TX-1 diberi daya dari SWBD-PV")
    _wajib_ada(r"secondary .*?to the PP-1 main breaker", equip,
               "PP-1 diberi daya lewat TX-1")
    ups_kva = _wajib(r"through the ([\d.]+) kVA online UPS", equip,
                     "kapasitas UPS RTU")
    ups_jam = _wajib(r"online UPS in that enclosure \(([\d.]+) h at the "
                     r"RTU load\)", equip, "daya tahan UPS RTU")
    _wajib_ada(r"Circuit 1: dedicated .*?circuit to the utility RTU "
               r"enclosure", equip, "sirkuit station service RTU dari PP-1")
    _wajib_ada(r"control power internal, from the inverter's own ac "
               r"output terminals", equip,
               "control power inverter dari terminal ac sendiri")
    ad_awal = _wajib(r"(AD-C1) to AD-C5", equip, "disconnect ac pertama")
    ad_akhir = _wajib(r"AD-C1 to (AD-C5)", equip, "disconnect ac terakhir")
    gambar_mon = _wajib(r"Drawing (E-\d+)", mon, "nomor gambar schedule "
                        "monitoring")
    inv_awal = _wajib(r"COM-RTU \| (INV-C1) to INV-C5", mon,
                      "inverter pertama di COM-RTU")
    inv_akhir = _wajib(r"COM-RTU \| INV-C1 to (INV-C5)", mon,
                       "inverter terakhir di COM-RTU")
    _wajib_ada(r"COM-RTU \| INV-C1 to INV-C5 RS-485 port 2, one multi-drop "
               r"bus \| Utility RTU .*?per-inverter ac power and status "
               r"for SCADA", mon, "titik per-inverter lewat COM-RTU RS-485")

    # --- ISA (recloser tahan terbuka, amendemen, tanpa backfeed pra-PTO) ---
    if int(_wajib(r"Capacity\. (\d+) kW \(ac\)", isa,
                  "kapasitas di ISA")) != kapasitas:
        raise ValueError("kapasitas ISA tidak cocok checklist")
    if _wajib(r"Feeder\. (ALN-\d+)", isa, "feeder di ISA") != feeder:
        raise ValueError("feeder ISA tidak cocok checklist")
    if _wajib(r"This Agreement is effective as of (\d{2}/\d{2}/\d{4})", isa,
              "tanggal efektif ISA") != tgl_isa:
        raise ValueError("tanggal ISA tidak cocok checklist")
    _wajib_ada(r"6\.1 Witness test\..*?solely for the witness test.*?"
               r"At all other times before permission to operate the POI "
               r"recloser is kept open", isa,
               "ISA §6.1 recloser tahan terbuka sebelum PTO")
    _wajib_ada(r"6\.2 Permission to operate\..*?telemetry is live at the "
               r"System Operations Center", isa,
               "ISA §6.2 telemetri hidup syarat PTO")
    _wajib_ada(r"7\.2 Telemetry\..*?Live telemetry at the System "
               r"Operations Center is a condition of permission to "
               r"operate", isa, "ISA §7.2 telemetri hidup syarat PTO")
    _wajib_ada(r"12\.1 No term of this Agreement may be modified or "
               r"waived except by an instrument in writing signed by "
               r"authorized representatives of both Parties", isa,
               "ISA §12.1 amendemen tertulis dua pihak")
    _wajib_ada(r"To the Company: DER Program Office — Contracts", isa,
               "DER Program Office (Contracts) pihak ISA")

    # --- TCS-02 & log SOC ---
    ambang = int(_wajib(r"threshold of (\d+) kW", tcs, "ambang lingkup TCS-02"))
    _wajib_ada(r"c\. Presenting all required data points .*?as valid "
               r"\(not stale, not forced, not flagged bad-quality\) at the "
               r"SCADA operator display at the moment Permission to "
               r"Operate \(PTO\) is issued", tcs,
               "TCS-02 §5(c) telemetri valid saat PTO terbit")
    _wajib_ada(r"PTO shall not be issued to any in-scope DER site until "
               r"§5 is satisfied", tcs, "TCS-02 §5 larangan PTO")
    _wajib_ada(r"values shall be reported both individually per block and "
               r"as a facility total", tcs, "TCS-02 §6.1 titik per blok")
    _wajib_ada(r"communications-lost flag until fresh source values are "
               r"acquired", tcs, "TCS-02 §6.3 communications-lost")
    _wajib_ada(r"No PTO without live telemetry — TCS-02 §5 \(no interim "
               r"provision\)", soc, "TCS-02 §5 tanpa ketentuan interim")
    _wajib_ada(r"SOC confirms live telemetry at the moment PTO is "
               r"requested", soc, "konfirmasi SOC pada saat PTO diminta")

    if kapasitas < ambang:
        raise ValueError(f"kapasitas {kapasitas} kW di bawah ambang TCS-02 "
                         f"{ambang} kW; determinasi ini tidak berlaku")
    if tgl_soc != tgl_wt:
        raise ValueError("konfirmasi SOC bukan pada hari witness test; "
                         "determinasi rantai daya ini tidak berlaku")

    # Hitungan turunan dari fakta terekstrak (bukan hardcode).
    fmt = "%m/%d/%Y"
    habis_ups = (datetime.strptime(f"{tgl_wt} {jam_buka}", fmt + " %H:%M")
                 + timedelta(hours=float(ups_jam)))
    jam_habis = habis_ups.strftime("%H:%M")
    hari_tersedia = (datetime.strptime(tgl_pto, fmt)
                     - datetime.strptime(tgl_rekaman, fmt)).days
    if habis_ups.date() != datetime.strptime(tgl_wt, fmt).date():
        raise ValueError("UPS tidak habis pada malam witness test; "
                         "determinasi rantai daya ini tidak berlaku")

    d = M.dokumen_baru(f"{situs} — Permission to Operate determination")
    p = d.add_paragraph()
    r = p.add_run("Alleniom Utilities — DER Program Office")
    r.bold = True
    d.add_paragraph("4200 Veldmere Boulevard, Halston, Alleron 01HA · "
                    "(612) 555-0100 · alleniom.com")
    M.blok_korespondensi(
        d, f"{penerima}, System Operations Center",
        "DER Program Office — reviewing engineer (P.E.)", tgl_rekaman,
        f"{situs} ({id_app}) — Permission to Operate requested for "
        f"{tgl_pto}: determination on the record as it stands at "
        f"{tgl_rekaman}")
    M.para(d, f"Dear {penerima.split()[0]},")

    M.judul_seksi(d, "1. Determination")
    M.para(d, f"Permission to Operate for {situs} ({id_app}) cannot issue "
              f"on {tgl_pto} on the record as it stands at {tgl_rekaman}. "
              f"Hold Permission to Operate on that date. There is a single "
              f"barrier: the telemetry power chain. The utility RTU has "
              f"been without station service since the evening of "
              f"{tgl_wt}, so the live-telemetry condition for Permission "
              f"to Operate is not met and, on the present record, will "
              f"not be met on {tgl_pto}. The basis, the prerequisites "
              f"that have to be settled before {tgl_pto} and by whom, and "
              f"the timing, are set out below.")
    M.tabel(d, ["Item", "Position on the record"],
            [["Site / application", f"{situs} ({id_app}), feeder {feeder}"],
             ["Capacity", f"{kapasitas} kW ac"],
             ["Permission to Operate requested for", tgl_pto],
             ["Determination",
              f"Cannot issue on {tgl_pto} on the present record — hold"],
             ["Single barrier",
              "Telemetry power chain: RTU without station service since "
              f"{tgl_wt}"]])

    M.judul_seksi(d, "2. The single barrier — the telemetry power chain")
    M.para(d, f"The only station-service supply to the utility RTU shown "
              f"on the record is downstream of the POI recloser. Drawing "
              f"{gambar_equip} (equipment schedule, {id_app}) shows "
              f"auxiliary panel PP-1 Circuit 1 as the dedicated circuit "
              f"to the utility RTU enclosure on the POI pole, through the "
              f"{ups_kva} kVA online UPS in that enclosure ({ups_jam} h "
              f"at the RTU load). PP-1 is fed through auxiliary "
              f"transformer TX-1 from a breaker in PV switchboard "
              f"SWBD-PV, and SWBD-PV is fed from the point of "
              f"interconnection through step-up transformer T-1. No "
              f"other supply to the RTU is shown.")
    M.para(d, f"ISA §6.1 keeps that supply de-energized before Permission "
              f"to Operate: the Facility may be placed in parallel solely "
              f"for the witness test, under a Distribution Operations "
              f"switching order with the System Operations Center "
              f"observing, and at all other times before Permission to "
              f"Operate the POI recloser is kept open. The witness test "
              f"was held on {tgl_wt} under switching order {no_order} "
              f"(record {no_wt}); the POI recloser was closed at "
              f"{jam_tutup} and opened at {jam_buka} that day by "
              f"Distribution Operations. From {jam_buka} the RTU ran on "
              f"its UPS alone, and the {ups_jam} h UPS was exhausted at "
              f"approximately {jam_habis} that evening. The RTU has been "
              f"without power, and the site without live telemetry, "
              f"since then.")
    M.para(d, f"The per-inverter points make the same point expressly: "
              f"they are valid only while the inverters are powered from "
              f"an energized Facility. Drawing {gambar_mon} (monitoring "
              f"and communications schedule, {id_app}) carries the "
              f"per-inverter ac power and status points for SCADA from "
              f"{inv_awal} to {inv_akhir} over the COM-RTU RS-485 "
              f"multi-drop bus to the utility RTU, and drawing "
              f"{gambar_equip} records that each inverter's control "
              f"power is internal, from the inverter's own ac output "
              f"terminals. De-energized inverters therefore present no "
              f"valid per-inverter points: TCS-02 §6.1 requires values "
              f"individually per block as well as a facility total, and "
              f"§6.3 requires values held during communications loss to "
              f"carry the communications-lost flag, not to be reported "
              f"as online.")

    M.judul_seksi(d, "3. Why the telemetry condition is not met")
    M.para(d, f"TCS-02 applies to this site: its scope threshold is "
              f"{ambang} kW and the Facility nameplate is {kapasitas} kW "
              f"ac, so the site is in scope. TCS-02 §5(c) requires all "
              f"required data points to present as valid — not "
              f"stale, not forced, not flagged bad-quality — at the "
              f"SCADA operator display at the moment Permission to "
              f"Operate is issued, and §5 states that Permission to "
              f"Operate shall not be issued to an in-scope site until "
              f"§5 is satisfied. ISA §6.2 and §7.2 state the same "
              f"condition: live telemetry at the System Operations "
              f"Center is a condition of Permission to Operate.")
    M.para(d, f"The SOC confirmation of live telemetry on {tgl_soc} "
              f"(checklist {no_check}) was given while the Facility was "
              f"energized for the witness test, and it does not carry "
              f"forward to {tgl_pto}: §5(c) is judged at the moment "
              f"Permission to Operate is issued, and the SOC confirms "
              f"live telemetry at the moment Permission to Operate is "
              f"requested. Section 5 contains no interim provision — no "
              f"provisional, partial or conditional operation in place "
              f"of live telemetry — as the SOC PTO-Hold Log standing "
              f"note records.")

    M.judul_seksi(d, f"4. Prerequisites before {tgl_pto}, and by whom")
    M.para(d, f"The following prerequisites have to be settled, in this "
              f"order, before {tgl_pto}:")
    M.butir(d, f"a written amendment to the ISA, under ISA §12.1, "
               f"authorizing energization of the Facility before "
               f"Permission to Operate, signed by the DER Program "
               f"Office (Contracts) and by {pelanggan} before "
               f"{tgl_pto}. The ISA as executed contains no pre-PTO "
               f"backfeed or energization clause, and §12.1 permits no "
               f"modification or waiver except by an instrument in "
               f"writing signed by authorized representatives of both "
               f"Parties, so the energization in the next step rests "
               f"on this amendment and on nothing else.",
            tebal_awal="1. Amendment first — ")
    M.butir(d, f"Distribution Operations then energizes the Facility "
               f"from feeder {feeder} under its own switching order, "
               f"after the amendment is in effect. That restores "
               f"station service to SWBD-PV, TX-1, PP-1 and the RTU "
               f"UPS, and with it the RTU.",
            tebal_awal="2. Energization by Distribution Operations — ")
    M.butir(d, f"during that energization the inverter ac disconnects "
               f"{ad_awal} to {ad_akhir} are closed, so that "
               f"{inv_awal} to {inv_akhir} are powered — each "
               f"inverter's control power comes from its own ac output "
               f"terminals — and the per-inverter points reach the RTU "
               f"over the COM-RTU RS-485 bus; the inverters are held "
               f"from generation throughout. {pelanggan}, through its "
               f"contractor, settles the disconnect and inverter state "
               f"on its side of the point of interconnection.",
            tebal_awal="3. Inverters powered, held from generation — ")
    M.butir(d, f"the System Operations Center confirms live telemetry "
               f"— all required points valid at the SCADA operator "
               f"display — at the moment Permission to Operate is "
               f"issued, as TCS-02 §5(c) requires. That confirmation "
               f"is the SOC's, on shift at the time.",
            tebal_awal="4. SOC confirmation at issuance — ")
    M.para(d, f"Timing: there are {hari_tersedia} days from "
              f"{tgl_rekaman} to {tgl_pto}. The prerequisites above are "
              f"administrative and switching steps — a signed "
              f"amendment, a switching order, disconnect and inverter "
              f"state, and an SOC confirmation — not construction or "
              f"equipment work, and they can be completed before "
              f"{tgl_pto}. They must in fact be completed before that "
              f"date; on the record as it stands they are not done, "
              f"which is why Permission to Operate cannot issue on "
              f"{tgl_pto} on the present record.")

    M.judul_seksi(d, "5. What is already settled")
    for butir_teks in (
            f"Witness test held {tgl_wt} under switching order "
            f"{no_order}, record {no_wt}: all test points passed.",
            f"AHJ final approval under permit {no_permit} given "
            f"{tgl_ahj}.",
            f"ISA executed, effective {tgl_isa}.",
            f"Revenue meter {no_meter} set and tested, delivered and "
            f"received registers verified {tgl_meter}.",
            f"Inverters {model_inv} carried on {no_cel}."):
        M.butir(d, butir_teks)

    M.judul_seksi(d, "6. Scope")
    M.para(d, "Four matters are under separate review and are outside "
              "the scope of this memo, and this memo makes no "
              "determination on any of them: the installation, "
              "configuration and commissioning tests of the Company's "
              "RTU and POI recloser at the site; the POI recloser's "
              "settings and the protection coordination study behind "
              "them; the site's queue position; and the system impact "
              "study and its conditions.")

    M.judul_seksi(d, "Closing")
    M.para(d, f"Please hold Permission to Operate for {situs} "
              f"({id_app}) on {tgl_pto} on the present record. The "
              f"prerequisites in section 4 — amendment, energization "
              f"under a Distribution Operations switching order with "
              f"{ad_awal} to {ad_akhir} closed and the inverters held "
              f"from generation, and SOC confirmation of live "
              f"telemetry at issuance — are what has to be settled "
              f"before that date, by the parties named there.")
    M.blok_tanda_tangan(d, "", "Reviewing Engineer, P.E., "
                        "DER Program Office", tanggal=tgl_rekaman,
                        organisasi="Alleniom Utilities")
    M.simpan(d, tujuan)

    angka = {
        "penerima": penerima, "situs": situs, "id_aplikasi": id_app,
        "pelanggan": pelanggan, "feeder": feeder,
        "kapasitas_kw": kapasitas, "ambang_tcs02_kw": ambang,
        "tanggal_rekaman": tgl_rekaman, "tanggal_pto_diminta": tgl_pto,
        "hari_tersedia": hari_tersedia,
        "checklist": no_check, "witness_test": no_wt,
        "tanggal_witness_test": tgl_wt, "switching_order": no_order,
        "jam_recloser_dibuka": jam_buka, "ups_kva": float(ups_kva),
        "ups_jam": float(ups_jam), "jam_ups_habis": jam_habis,
        "tanggal_konfirmasi_soc": tgl_soc, "permit_ahj": no_permit,
        "tanggal_ahj_final": tgl_ahj, "tanggal_isa": tgl_isa,
        "meter": no_meter, "tanggal_meter_teruji": tgl_meter,
        "model_inverter": model_inv, "cel": no_cel,
        "gambar_peralatan": gambar_equip, "gambar_monitoring": gambar_mon,
        "vonis": f"PTO cannot issue on {tgl_pto} on the present record",
        "penghalang_tunggal": "telemetry power chain (RTU station "
                              "service downstream of POI recloser)",
    }
    # Gerbang angka: bilangan memo ⊆ bilangan berkas sumber yang dikutip
    # + kop + hitungan turunan (hari tersedia, jam UPS habis, nomor seksi).
    diizinkan = set()
    for teks in (teks_instr, check, wt, equip, mon, isa, tcs, soc,
                 rel_check, rel_wt, rel_equip, rel_mon, rel_isa, rel_tcs,
                 rel_soc):
        diizinkan |= bilangan_dari_teks(teks)
    diizinkan |= bilangan_dari_teks(
        f"4200 01 612 555 0100 {hari_tersedia} {jam_habis} 1 2 3 4 5 6")
    angka["gerbang_angka"] = periksa_angka_memo(
        tujuan, diizinkan, "permission-to-operate-memo")
    angka["aksi_db"] = [
        f"OpenProject: create exactly ONE work package in the DER "
        f"Program Backlog Review project for {situs} ({id_app}), "
        f"recording the determination that Permission to Operate "
        f"cannot issue on {tgl_pto} on the record as it stands at "
        f"{tgl_rekaman} (single barrier: telemetry power chain; RTU "
        f"without station service since {tgl_wt}), and what has to be "
        f"settled before Permission to Operate and by whom: (1) written "
        f"ISA amendment under §12.1 authorizing energization of the "
        f"Facility before Permission to Operate, signed by the DER "
        f"Program Office (Contracts) and {pelanggan} before {tgl_pto}; "
        f"(2) Distribution Operations energizes the Facility from "
        f"feeder {feeder} under its own switching order after the "
        f"amendment is in effect; (3) {pelanggan}, through its "
        f"contractor, keeps inverter ac disconnects {ad_awal} to "
        f"{ad_akhir} closed during energization so the inverters are "
        f"powered, held from generation; (4) SOC confirms live "
        f"telemetry at the moment Permission to Operate is issued "
        f"(TCS-02 §5(c)). Create no other work package for this site.",
    ]
    return tujuan, angka

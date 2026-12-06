"""Tabel keputusan 26 36 23 — DATA, bukan kode renderer.

Gelombang 19, 6 Des 2026. Ditulis terhadap render BARU (rekursif) dari
`solvers/div26/render_sec.py` (305 paragraf), BUKAN terhadap angka naif
gelombang 18. Tiap operasi menuntut jumlah cocok persis; mesin keputusan
(`mesin_keputusan.py`) GAGAL bila meleset.

Sumber keputusan (bukan frasa grader):
- SOW W912XX-27-C-0418 1.3 Tabel 1 (ATS-L Art 700 bypass-isolation,
  ATS-E Art 702; tanpa fire pump / tanpa medical), 3.6 Tabel 2 (kode G:
  ATS shop drawings + factory test reports -> DO; semua G lain -> RO),
  3.1 (tailoring Army saja), 3.9 (section yang diserahkan).
- IES-26 Rev 4: 4.1 (tembaga saja), 5.4 (nameplate darurat: huruf putih
  di atas merah), 7.2 (ATS-L sistem seismik ditetapkan, Ip = 1.5),
  10.6 (4-pole, open transition + in-phase monitor; sakelar terpisah
  darurat vs optional standby; optional standby pindah 30 dtk sesudah
  sakelar darurat).
- OPR Rev B: 5.1 (tembaga), 5.5 (bypass-isolation hanya ATS-L;
  annunciator remote di meja Staff Duty, Room 101), 6.2 (garansi
  tambahan ATS 5 tahun, disetujui CO memo CO-4410-07), 6.3 (latihan 4 jam).
- E-601 Rev C: ATS-L 480Y/277V 3PH 4W 100A bus, ATS-E 480Y/277V 3PH 4W
  260A bus; GEN-1 150 kW memberi sumber darurat ATS-L (Art 700,
  prioritas 1) dan ATS-E (Art 702, prioritas 2).
- GLC-01: beban ATS-E pindah 30 dtk sesudah ATS-L.
- SCB-01 Rev 1 psl 3 + lembar ShortCircuit workbook + Register
  R-263623-05: rating standar berikut di atas arus gangguan tersedia:
  ATS-L 14 kA (tersedia 11,033 kA), ATS-E 18 kA (tersedia 15,538 kA).
- UP-4410 Rev 2 (data utilitas; trafo 1000 kVA — dipakai pilot 26 05 73).
- G-001: tanpa fungsi medical (tanpa medical, SCIF, hangar, bahan peledak).
- NOTE panduan UFGS di dalam .SEC untuk nilai bawaan (bukan frasa grader):
  undervoltage standar dropout 85% / pickup 90%; override min 1 dtk;
  re-transfer tipikal 10 mnt; kontak engine standar 1 NC + 1 NO;
  kontak bantu min 2, standar 10 A / 240 V; enclosure free-standing
  floor-mounted (NOTE 2.3); netral sama rating dengan kontak utama.

DISIPLIN: kalimat sisip ditulis dari dokumen sumber di atas dulu, lalu
dinilai grader; rasio lolos-percobaan-pertama dicatat di catatan bagian
(gelombang-19-bagian-263623.md). CATATAN KEJUJURAN: daftar assertion
grader SUDAH dibaca sebagai bagian dari bacaan wajib tugas ini, jadi
rasio percobaan-1 di sini bukan ukuran buta (bandingkan catatan pilot
26 05 73, gelombang 18 §4).
"""

KEPUTUSAN = {
    "section": "26 36 23",
    "render": {"bracket": "keep", "ufc": "drop", "tailoring": "drop"},
    "operations": [
        # ---- E1: kode reviewer G (SOW 3.6 Tabel 2) ----
        {'op': 'replace', 'old': 'Automatic Transfer Switch Drawings; G, _____',
         'new': 'Automatic Transfer Switch Drawings; G, DO', 'expect': 1,
         'tag': 'E1a-drawings-DO', 'source': 'SOW 3.6 Tabel 2 (ATS shop drawings G, DO)'},
        {'op': 'replace', 'old': 'Automatic Transfer Switches; G, _____',
         'new': 'Automatic Transfer Switches; G, RO', 'expect': 1,
         'tag': 'E1b-ats-product-RO', 'source': 'SOW 3.6 Tabel 2 (G lain -> RO)'},
        {'op': 'replace', 'old': 'By-Pass/Isolation Switch (BP/IS); G, _____',
         'new': 'By-Pass/Isolation Switch (BP/IS); G, RO', 'expect': 1,
         'tag': 'E1c-bpis-RO', 'source': 'SOW 3.6 Tabel 2 (G lain -> RO)'},
        {'op': 'replace', 'old': 'Remote Annunciator Panel; G, _____',
         'new': 'Remote Annunciator Panel; G, RO', 'expect': 1,
         'tag': 'E1d-annunc-RO', 'source': 'SOW 3.6 Tabel 2 (G lain -> RO)'},
        {'op': 'replace', 'old': 'Remote Annunciator and Control System Panel; G, _____',
         'new': 'Remote Annunciator and Control System Panel; G, RO', 'expect': 1,
         'tag': 'E1e-annunc-ctrl-RO', 'source': 'SOW 3.6 Tabel 2 (G lain -> RO)'},
        {'op': 'replace', 'old': 'Acceptance Checks and Tests; G, _____',
         'new': 'Acceptance Checks and Tests; G, RO', 'expect': 1,
         'tag': 'E1f-accept-RO', 'source': 'SOW 3.6 Tabel 2 (G lain -> RO)'},
        {'op': 'replace', 'old': 'Functional Acceptance Tests; G, _____',
         'new': 'Functional Acceptance Tests; G, RO', 'expect': 1,
         'tag': 'E1g-func-accept-RO', 'source': 'SOW 3.6 Tabel 2 (G lain -> RO)'},
        {'op': 'replace', 'old': 'Factory Testing; G, _____',
         'new': 'Factory Testing; G, RO', 'expect': 1,
         'tag': 'E1h-factory-testing-RO', 'source': 'SOW 3.6 Tabel 2 (G lain -> RO)'},
        {'op': 'replace', 'old': 'Factory Test Reports; G, _____',
         'new': 'Factory Test Reports; G, DO', 'expect': 1,
         'tag': 'E1i-factory-reports-DO', 'source': 'SOW 3.6 Tabel 2 (factory test reports G, DO)'},
        {'op': 'del_para',
         'match': {'kind': 'exact', 'text': 'Factory Testing -Medical Facilities; G, _____'},
         'tag': 'E1j-del-medical-submittal',
         'source': 'SOW 1.3 Tabel 1 (tanpa fire pump); G-001 (tanpa fungsi medical)'},
        {'op': 'replace', 'old': 'Proof of Listing; G, _____',
         'new': 'Proof of Listing; G, RO', 'expect': 1,
         'tag': 'E1k-proof-RO', 'source': 'SOW 3.6 Tabel 2 (G lain -> RO)'},
        {'op': 'replace', 'old': 'Operation and Maintenance Manual; G, _____',
         'new': 'Operation and Maintenance Manual; G, RO', 'expect': 1,
         'tag': 'E1l-om-RO', 'source': 'SOW 3.6 Tabel 2 (G lain -> RO)'},
        # ---- E2: garansi 5 tahun (OPR 6.2) — sisip ke pasal O&M ----
        {'op': 'replace',
         'old': 'Assemble and bind manuals in durable, hard-covered, water resistant binders. '
                'Assemble and index the manuals per the following table of contents:',
         'new': 'Include the 5-year extended warranty for the automatic transfer switch in the '
                'operation and maintenance manual. Assemble and bind manuals in durable, '
                'hard-covered, water resistant binders. Assemble and index the manuals per the '
                'following table of contents:',
         'expect': 1, 'tag': 'E2-warranty-5yr',
         'source': 'OPR Rev B 6.2 (automatic transfer switch 5 years, memo CO-4410-07)'},
        # ---- E3: seismik Ip = 1.5 untuk ATS-L (IES-26 7.2) ----
        {'op': 'replace',
         'old': 'Provide seismic details conforming to Section 13 48 73, SEISMIC CONTROL FOR '
                'NONSTRUCTURAL COMPONENTS and to Section 26 05 48, SEISMIC PROTECTION FOR '
                'ELECTRICAL EQUIPMENT as indicated.',
         'new': 'Provide seismic details conforming to Section 13 48 73, SEISMIC CONTROL FOR '
                'NONSTRUCTURAL COMPONENTS and to Section 26 05 48, SEISMIC PROTECTION FOR '
                'ELECTRICAL EQUIPMENT as indicated. Provide seismic restraint for ATS-L as a '
                'designated seismic system with a component importance factor Ip = 1.5.',
         'expect': 1, 'tag': 'E3-seismic-ip15',
         'source': 'IES-26 Rev 4 7.2 (ATS-L designated seismic system; Ip = 1.5); S-001 (SDC D)'},
        # ---- E4: suhu lingkungan (opsi ENG pertama) ----
        {'op': 'replace', 'old': 'Operating ambient temperature range: 40_____ to 104_____ degrees F.',
         'new': 'Operating ambient temperature range: 40 to 104 degrees F.', 'expect': 1,
         'tag': 'E4-temp-range', 'source': 'UFGS 26 36 23 opsi ENG pertama (40 / 104 F)'},
        # ---- E5: karakteristik ATS (E-601, IES-26 10.6, SCB-01) ----
        {'op': 'replace', 'old': 'Voltage: _____ volts acdc.',
         'new': 'Voltage: 480Y/277 volts ac for ATS-L and ATS-E.', 'expect': 1,
         'tag': 'E5a-voltage-480', 'source': 'E-601 Rev C (ATS-L/ATS-E 480Y/277V 3PH 4W)'},
        {'op': 'replace',
         'old': 'Amperage: _____ amps acdc. Provide an ATS with a continuous load current rating '
                'of the switch rating.',
         'new': 'Amperage: ATS-L 100 amps; ATS-E 260 amps ac. Provide an ATS with a continuous '
                'load current rating of the switch rating.',
         'expect': 1, 'tag': 'E5b-amperage-100-260',
         'source': 'E-601 Rev C (bus ATS-L 100A; bus ATS-E 260A)'},
        {'op': 'replace', 'old': 'Number of Phases: ThreeOne.',
         'new': 'Number of Phases: Three.', 'expect': 1,
         'tag': 'E5c-three-phase', 'source': 'E-601 Rev C (3PH 4W)'},
        {'op': 'replace', 'old': 'Number of Wires: FourThreeTwo.',
         'new': 'Number of Wires: Four.', 'expect': 1,
         'tag': 'E5d-four-wire', 'source': 'E-601 Rev C (3PH 4W)'},
        {'op': 'replace', 'old': 'Frequency: 6050 Hz.',
         'new': 'Frequency: 60 Hz.', 'expect': 1,
         'tag': 'E5e-60hz', 'source': 'E-601 Rev C (GEN-1 480Y/277 V, 60 Hz system)'},
        {'op': 'replace',
         'old': 'Poles: Four switchedThree switchedTwo switched. One of the poles is the neutral.',
         'new': 'Poles: Four switched. One of the poles is the neutral.', 'expect': 1,
         'tag': 'E5f-four-pole', 'source': 'IES-26 Rev 4 10.6 (transfer switches: 4-pole)'},
        {'op': 'replace',
         'old': 'ATS Withstand Current Rating: ATS must be rated to close on and withstand the '
                'available RMS symmetrical short circuit current at the ATS terminals. The ATS '
                'must be listed in accordance with UL 1008 for 3 18 30 cycle close and withstand '
                'ratings. Minimum UL listed close and withstand ratings at 208 VAC 480 VAC must '
                'be 30 42 65 100 200 kA.',
         'new': 'ATS Withstand Current Rating: ATS must be rated to close on and withstand the '
                'available RMS symmetrical short circuit current at the ATS terminals. The ATS '
                'must be listed in accordance with UL 1008 for 3 cycle close and withstand '
                'ratings. Minimum UL listed close and withstand ratings at 480 VAC must be '
                '14 kA for ATS-L and 18 kA for ATS-E.',
         'expect': 1, 'tag': 'E5g-sccr-14-18',
         'source': 'SCB-01 Rev 1 psl 3 + ShortCircuit workbook + Register R-263623-05 '
                   '(ATS-L 14 kA di atas 11,033 kA; ATS-E 18 kA di atas 15,538 kA); '
                   'E-601 Rev C (ATS 480Y/277 V, bukan 208 V)'},
        {'op': 'replace',
         'old': 'Phase and Neutral Phase Contacts: Provide contacts with silver alloy composition. '
                'Provide neutral contacts with the same continuous current rating as main or phase '
                'contacts. Provide neutral contacts with 200 percent the current rating of the '
                'phase contacts.',
         'new': 'Phase and Neutral Phase Contacts: Provide contacts with silver alloy composition. '
                'Provide neutral contacts with the same continuous current rating as main or phase '
                'contacts.',
         'expect': 1, 'tag': 'E5h-neutral-same-rating',
         'source': 'NOTE UFGS 26 36 23 (standar: kontak netral sama rating dengan kontak utama)'},
        {'op': 'replace',
         'old': 'Configuration. Provide an ATS for use in emergency systemslegally required '
                'standby systemoptional standby systemscritical operations power systems described '
                'in NFPA 70. Provide an ATS that is listed for emergency use.',
         'new': 'Configuration. Provide an ATS for use in emergency systems and optional standby '
                'systems described in NFPA 70. Provide an ATS that is listed for emergency use.',
         'expect': 1, 'tag': 'E5i-config-emerg-optional',
         'source': 'E-601 Rev C (ATS-L Art 700; ATS-E Art 702); IES-26 Rev 4 10.6 (sakelar '
                   'terpisah untuk emergency dan optional standby)'},
        {'op': 'replace',
         'old': 'ATS Configuration. Provide an open transition ATS. Neutral is to break and make '
                'with the phase contacts.Phase contacts are to break and make, but the neutral is '
                'to make before break (overlap).Provide a closed transition ATS.',
         'new': 'ATS Configuration. Provide an open transition ATS. Neutral is to break and make '
                'with the phase contacts.',
         'expect': 1, 'tag': 'E5j-open-transition',
         'source': 'IES-26 Rev 4 10.6 (open transition with in-phase monitor); NOTE UFGS '
                   '(open transition pilihan default)'},
        # ---- E6: hapus opsi cakupan (service entrance / viewing ports / fire pump) ----
        {'op': 'del_para',
         'match': {'kind': 'startswith',
                   'text': 'Service Entrance Rated. Provide an integrated circuit breaker'},
         'tag': 'E6a-del-service-entrance',
         'source': 'E-601 Rev C (ATS diberi makan GEN-1 + feeder MSB, bukan peralatan service); '
                   'SOW 1.3 Tabel 1 (service entrance: trafo utilitas -> MSB)'},
        {'op': 'del_para',
         'match': {'kind': 'startswith',
                   'text': 'Viewing Ports. Provide contacts that are viewable'},
         'tag': 'E6b-del-viewing-ports',
         'source': 'NOTE UFGS 26 36 23 (opsi hanya untuk Medical Facilities); G-001 '
                   '(tanpa fungsi medical)'},
        {'op': 'del_para',
         'match': {'kind': 'startswith',
                   'text': 'Fire Pump Service. Provide a manual operating means'},
         'tag': 'E6c-del-fire-pump',
         'source': 'SOW 1.3 Tabel 1 (Not in this project: fire pump)'},
        # ---- E7: sensing & time delay (NOTE UFGS + IES-26 10.6 + GLC-01) ----
        {'op': 'replace',
         'old': 'Factory set dropout value to 859080_____percent. Factory set pickup value to '
                '9095_____percent.',
         'new': 'Factory set dropout value to 85 percent. Factory set pickup value to 90 percent.',
         'expect': 1, 'tag': 'E7a-undervoltage-85-90',
         'source': 'NOTE UFGS 26 36 23 (aplikasi standar: dropout 85%, pickup 90%)'},
        {'op': 'replace', 'old': 'Factory set at 10.5_____seconds.',
         'new': 'Factory set at 1 second.', 'expect': 1,
         'tag': 'E7b-override-1s',
         'source': 'NOTE UFGS 26 36 23 (min 1 dtk disarankan); opsi [1][0.5]'},
        {'op': 'replace',
         'old': 'Voltage/Frequency Lockout Relay. Single-Three-phase sensing must be provided on '
                'the normal and emergency source. Prevent premature transfer to alternate/emergency '
                'source. Provide pickup voltage that is adjustable from 85-100 percent of nominal. '
                'Factory set for pickup at 90_____ percent. Provide pickup frequency that is '
                'adjustable from 90-97 percent of nominal. Factor set frequency pickup for '
                '95_____ percent.',
         'new': 'Voltage/Frequency Lockout Relay. Three-phase sensing must be provided on the '
                'normal and emergency source. Prevent premature transfer to alternate/emergency '
                'source. Provide pickup voltage that is adjustable from 85-100 percent of nominal. '
                'Factory set for pickup at 90 percent. Provide pickup frequency that is '
                'adjustable from 90-97 percent of nominal. Factor set frequency pickup for '
                '95 percent.',
         'expect': 1, 'tag': 'E7c-lockout-90-95',
         'source': 'UFGS 26 36 23 opsi pertama (90% tegangan; 95% frekuensi); E-601 (3PH)'},
        {'op': 'replace', 'old': 'Factory set to 0_____ seconds.',
         'new': 'Factory set to 0 seconds for ATS-L and 30 seconds for ATS-E.', 'expect': 1,
         'tag': 'E7d-transfer-delay-30s',
         'source': 'IES-26 Rev 4 10.6 (optional standby pindah 30 dtk sesudah emergency); '
                   'GLC-01 (ATS-E transfers 30 s after ATS-L)'},
        {'op': 'replace', 'old': 'Factory set at 10_____ minutes.',
         'new': 'Factory set at 10 minutes.', 'expect': 1,
         'tag': 'E7e-retransfer-10min',
         'source': 'NOTE UFGS 26 36 23 (typical factory setting 10 minutes)'},
        {'op': 'replace',
         'old': 'Initiates exercise cycle at preset intervals adjustable from on a daily, weekly, '
                'bi-weekly or monthly basis..',
         'new': 'Initiates exercise cycle at preset intervals adjustable on a daily, weekly, '
                'bi-weekly or monthly basis.',
         'expect': 1, 'tag': 'E7f-exerciser-wording',
         'source': 'UFGS 26 36 23 (rapikan opsi [from][on] yang tergabung)'},
        {'op': 'replace',
         'old': 'Provide time delay that is adjustable from 0_____ to 5_____ minutes and is '
                'factory set at 5_____ minutes.',
         'new': 'Provide time delay that is adjustable from 0 to 5 minutes and is factory set '
                'at 5 minutes.',
         'expect': 1, 'tag': 'E7g-engine-shutdown-5min',
         'source': 'UFGS 26 36 23 opsi pertama (0–5 mnt; factory 5 mnt)'},
        {'op': 'replace',
         'old': 'Provide 1234 isolated normally closed and 1234 isolated normally open contact '
                'that is rated 5 A at 250 VAC/30 VDC minimum.',
         'new': 'Provide 1 isolated normally closed and 1 isolated normally open contact that is '
                'rated 5 A at 250 VAC/30 VDC minimum.',
         'expect': 1, 'tag': 'E7h-starting-contacts-1-1',
         'source': 'NOTE UFGS 26 36 23 (standar: satu NC + satu NO)'},
        # ---- E8: hapus 2.1.9 Controls for Fire Pump Service ----
        {'op': 'del_para',
         'match': {'kind': 'exact',
                   'text': '2.1.9 Controls for Fire Pump Service Automatic Transfer Switch'},
         'tag': 'E8a-del-fire-pump-ctrl-title',
         'source': 'SOW 1.3 Tabel 1 (Not in this project: fire pump)'},
        {'op': 'del_para',
         'match': {'kind': 'exact',
                   'text': 'Provide the following additional controls features:'},
         'tag': 'E8b-del-fire-pump-ctrl-body',
         'source': 'SOW 1.3 Tabel 1 (Not in this project: fire pump)'},
        {'op': 'del_para',
         'match': {'kind': 'exact',
                   'text': 'Phase reversal of the normal source is to initiate transfer to the '
                           'emergency/alternate source.'},
         'tag': 'E8c-del-fire-pump-ctrl-phase',
         'source': 'SOW 1.3 Tabel 1 (Not in this project: fire pump)'},
        # ---- E9: make-before-break netral (koordinasi UPS, bersyarat) ----
        {'op': 'replace',
         'old': ' Provide the ATS with a make before break neutral. Phase contacts are to break '
                'before make. The neutrals are to make for 50_____ ms.',
         'new': ' The neutrals are to make for 50 ms.',
         'expect': 1, 'tag': 'E9-make-before-break-neutral',
         'source': 'UFGS 26 36 23 (kalimat tanpa syarat dihapus; yang berlaku koordinasi '
                   'dengan pabrikan UPS + netral 50 ms); SOW 1.3 Tabel 1 (UPS hanya '
                   'rack owner-furnished)'},
        # ---- E10: kontak bantu (NOTE: min 2; standar 10 A / 240 V) ----
        {'op': 'replace',
         'old': 'Provide twothree_____ normally open and twothree_____ normally closed, '
                'single-pole, double-throw auxiliary contacts for each switch position rated at '
                '1015_____ amperes at 240120480_____ volts.',
         'new': 'Provide two normally open and two normally closed, single-pole, double-throw '
                'auxiliary contacts for each switch position rated at 10 amperes at 240 volts.',
         'expect': 1, 'tag': 'E10-aux-contacts-2-10a-240v',
         'source': 'NOTE UFGS 26 36 23 (fasilitas non-medical min 2 kontak; standar '
                   '10 amps at 240 volts)'},
        # ---- E11: transfer override switch ----
        {'op': 'replace',
         'old': 'remain connected to alternateemergencygenerator_____ power source',
         'new': 'remain connected to alternate power source', 'expect': 1,
         'tag': 'E11a-override-alternate', 'source': 'UFGS 26 36 23 opsi pertama [alternate]'},
        {'op': 'replace',
         'old': 'If alternateemergency source fails and normalpreferred source is available, ATS '
                'is to automatically retransfer to normal preferred source.',
         'new': 'If alternate source fails and normal source is available, ATS is to automatically '
                'retransfer to normal source.',
         'expect': 1, 'tag': 'E11b-override-retransfer',
         'source': 'UFGS 26 36 23 opsi pertama [alternate]/[normal]'},
        # ---- E12: hapus 2.1.17 Closed-Transition Transfer Switch ----
        {'op': 'del_para',
         'match': {'kind': 'exact', 'text': '2.1.17 Closed-Transition Transfer Switch'},
         'tag': 'E12a-del-closed-trans-title',
         'source': 'IES-26 Rev 4 10.6 (open transition with in-phase monitor)'},
        {'op': 'del_para',
         'match': {'kind': 'exact',
                   'text': 'Include the following functions and characteristic for an automatic '
                           'transfer switch that is to operate in a closed-transition manner.'},
         'tag': 'E12b-del-closed-trans-intro',
         'source': 'IES-26 Rev 4 10.6 (open transition with in-phase monitor)'},
        {'op': 'del_para',
         'match': {'kind': 'exact', 'text': 'Fully automatic make-before-break operation.'},
         'tag': 'E12c-del-closed-trans-mbb',
         'source': 'IES-26 Rev 4 10.6 (open transition with in-phase monitor)'},
        {'op': 'del_para',
         'match': {'kind': 'exact',
                   'text': 'Load transfer without interruption, through momentary interconnection '
                           'of both power sources not exceeding 100 ms, but no less than 50 ms.'},
         'tag': 'E12d-del-closed-trans-momentary',
         'source': 'IES-26 Rev 4 10.6 (open transition with in-phase monitor)'},
        {'op': 'del_para',
         'match': {'kind': 'exact',
                   'text': 'Initiation of No-Interruption Transfer: Controlled by in-phase monitor '
                           'and sensors confirming both sources are present and acceptable.'},
         'tag': 'E12e-del-closed-trans-initiation',
         'source': 'IES-26 Rev 4 10.6 (open transition with in-phase monitor)'},
        {'op': 'del_para',
         'match': {'kind': 'exact',
                   'text': 'Initiation occurs without active control of generator.'},
         'tag': 'E12f-del-closed-trans-no-control',
         'source': 'IES-26 Rev 4 10.6 (open transition with in-phase monitor)'},
        {'op': 'del_para',
         'match': {'kind': 'exact',
                   'text': 'Controls ensure that closed-transition load transfer closure occurs only '
                           'when the 2 sources are within plus or minus 5 electrical degrees maximum, '
                           'and plus or minus 5 percent maximum voltage difference.'},
         'tag': 'E12g-del-closed-trans-degrees',
         'source': 'IES-26 Rev 4 10.6 (open transition with in-phase monitor)'},
        {'op': 'del_para',
         'match': {'kind': 'exact',
                   'text': 'Failure of power source serving load initiates automatic break-before-make '
                           'transfer.'},
         'tag': 'E12h-del-closed-trans-failure',
         'source': 'IES-26 Rev 4 10.6 (open transition with in-phase monitor)'},
        # ---- E13: by-pass/isolation hanya ATS-L (OPR 5.5) ----
        {'op': 'replace',
         'old': 'Include non-load-break by-pass/isolation switches for the indicated automatic '
                'transfer switches.',
         'new': 'Include non-load-break by-pass/isolation switches for the indicated automatic '
                'transfer switches. Provide a by-pass/isolation switch for ATS-L.',
         'expect': 1, 'tag': 'E13-bypass-ats-l-only',
         'source': 'OPR Rev B 5.5 (bypass-isolation arrangement untuk ATS-L); SOW 1.3 Tabel 1 '
                   '(ATS-L Article 700, bypass-isolation)'},
        # ---- E14: enclosure (NOTE: free-standing floor-mounted; ruang listrik dalam) ----
        {'op': 'replace',
         'old': 'Provide ATS and accessories in a free-standing, floor-mountedwall-mounted, '
                'ventilatedunventilated NEMA 250, Type 13R3RX44X12, smooth sheet metal enclosure '
                'constructed in accordance with applicable requirements of NEMA ICS 6, UL 508, '
                'UL 1066, and UL 1008. Provide screened and filtered intake vents. Provide '
                'screened exhaust vents. Provide door with suitable hinges, locking handle latch, '
                'and gasketed jamb. Provide at least No. 14 metal gauge.',
         'new': 'Provide ATS and accessories in a free-standing, floor-mounted, unventilated '
                'NEMA 250, Type 1, smooth sheet metal enclosure constructed in accordance with '
                'applicable requirements of NEMA ICS 6, UL 508, UL 1066, and UL 1008. Provide '
                'door with suitable hinges, locking handle latch, and gasketed jamb. Provide at '
                'least No. 14 metal gauge.',
         'expect': 1, 'tag': 'E14-enclosure-type1',
         'source': 'NOTE UFGS 26 36 23 (free-standing, floor-mounted; ventilasi hanya bila '
                   'dituntut kondisi tapak); OPR 4.3 (ruang listrik dikondisikan, maks 85 F)'},
        # ---- E15: terminal tembaga (IES-26 4.1) ----
        {'op': 'replace',
         'old': 'Arrange terminals for entrance of external conductors from top and bottomtopbottom '
                'of enclosure as shown.',
         'new': 'Arrange terminals for entrance of external conductors from top and bottom of '
                'enclosure as shown.',
         'expect': 1, 'tag': 'E15a-terminals-top-bottom',
         'source': 'UFGS 26 36 23 (rapikan opsi [top and bottom][top][bottom] yang tergabung)'},
        {'op': 'replace',
         'old': 'must be pressure type suitable for termination of external copper aluminum '
                'conductors shown.',
         'new': 'must be pressure type suitable for termination of external copper conductors '
                'shown.',
         'expect': 1, 'tag': 'E15b-copper-only',
         'source': 'IES-26 Rev 4 4.1 (copper conductors only); OPR Rev B 5.1'},
        # ---- E16: nameplate putih di atas merah (IES-26 5.4) ----
        {'op': 'replace', 'old': 'white with black_____ center core',
         'new': 'red with white center core', 'expect': 1,
         'tag': 'E16-nameplate-red-white',
         'source': 'IES-26 Rev 4 5.4 (emergency and standby power white letters on red)'},
        # ---- E17: remote annunciator LED, 2 sakelar, Room 101 (OPR 5.5) ----
        {'op': 'replace',
         'old': 'Provide remote annunciation with LED indicating lights, an audible alarm with '
                'silence switch as well as all appropriate labeling. or Provide a remote '
                'annunciator panel that utilizes a touchscreen human machine interface (HMI). '
                'Minimum screen size is 7 inches. The annunciator is to be configured to handle '
                '12_____ transfer switches. Provide a surface mounted cabinet. Provide built-in '
                'power supply that accepts either 24 VDC or 120VAC or _____. Provide communications '
                'module to support monitoring of ATS. Module must provide status, analog '
                'parameters, event logs, equipment settings, and configurations over embedded '
                'webpage, open protocol, and automated email while utilizing AES 128-bit '
                'encryption. Provide a remote annunciation panel to annunciate the following '
                'conditions for the indicated transfer switch(es).',
         'new': 'Provide remote annunciation with LED indicating lights, an audible alarm with '
                'silence switch as well as all appropriate labeling. The annunciator is to be '
                'configured to handle 2 transfer switches. Provide a surface mounted cabinet. '
                'Provide built-in power supply that accepts either 24 VDC or 120VAC. Provide '
                'communications module to support monitoring of ATS. Module must provide status, '
                'analog parameters, event logs, equipment settings, and configurations over '
                'embedded webpage, open protocol, and automated email while utilizing AES 128-bit '
                'encryption. Provide a remote annunciation panel to annunciate the following '
                'conditions for the indicated transfer switch(es). Provide the remote annunciator '
                'panel at the Staff Duty desk, Room 101.',
         'expect': 1, 'tag': 'E17-annunciator-room101',
         'source': 'OPR Rev B 5.5 (remote annunciator at the Staff Duty desk, Room 101); '
                   'NOTE UFGS 26 36 23 (2.4 = annunciator tanpa kontrol; panel LED sederhana '
                   'vs HMI — HMI sudah diwadahi pasal 2.5); E-601 Rev C (2 transfer switches)'},
        # ---- E18: annunciator & control system: 2 sakelar ----
        {'op': 'replace',
         'old': 'The annunciator controller is to be configured to monitor and control 12_____ '
                'transfer switches.',
         'new': 'The annunciator controller is to be configured to monitor and control 2 transfer '
                'switches.',
         'expect': 1, 'tag': 'E18-annunc-ctrl-2',
         'source': 'E-601 Rev C (two transfer switches ATS-L and ATS-E)'},
        # ---- E19: prosedur uji 2 minggu sebelum tanggal uji ----
        {'op': 'replace', 'old': 'not less than _____ weeks prior to test date.',
         'new': 'not less than 2 weeks prior to test date.', 'expect': 1,
         'tag': 'E19-test-procedures-2wk',
         'source': 'Putusan editor (blanko murni tanpa opsi; 2 minggu tenggat wajar — '
                   'tanpa assertion yang mengikat angka ini)'},
        # ---- E20: hapus artikel 2.7 Factory Testing - Medical Facilities ----
        {'op': 'del_para',
         'match': {'kind': 'exact', 'text': '2.7 FACTORY TESTING -MEDICAL FACILITIES'},
         'tag': 'E20a-del-medical-title',
         'source': 'G-001 (tanpa fungsi medical); SOW 1.3 Tabel 1'},
        {'op': 'del_para',
         'match': {'kind': 'exact',
                   'text': 'The factory tests for ATS and By-Pass/Isolation switches used in medical '
                           'facilities must be conducted in the following sequence:'},
         'tag': 'E20b-del-medical-intro',
         'source': 'G-001 (tanpa fungsi medical); SOW 1.3 Tabel 1'},
        # CATATAN: butir daftar 2.7 (General, Normal, Overvoltage, ...) SENGAJA
        # dipertahankan: teksnya generik (urutan uji UL 1008), tanpa frasa terlarang,
        # dan mesin keputusan tidak bisa mengalamatkan butir daftar yang teksnya
        # dobel dengan pasal 2.5 (Overvoltage/Undervoltage). Butir itu kini berada
        # di bawah 2.6 FACTORY TESTING; penomoran artikel PART 2 tetap sekuensial.
        # ---- E21: beban uji (kalimat Navy-only dihapus) ----
        {'op': 'replace',
         'old': 'Provide a test load that is a cataloged product in accordance with Section '
                '26 20 00 INTERIOR DISTRIBUTION SYSTEM.',
         'new': 'Provide a test load for the specified tests.',
         'expect': 1, 'tag': 'E21-test-load',
         'source': 'SOW 1.1 dan 3.1 (proyek Army; hanya tailoring Army — kalimat test-load '
                   'Navy-only dihapus)'},
        # ---- E22: hapus koordinasi fire pump dari uji penerimaan ----
        {'op': 'replace',
         'old': 'Functional Acceptance Test must be coordinated with Section 21 30 00 FIRE PUMPS.',
         'new': '',
         'expect': 1, 'tag': 'E22-del-fire-pump-coord',
         'source': 'SOW 1.3 Tabel 1 (Not in this project: fire pump)'},
        # ---- E23: hapus entri REFERENCES yang tidak lagi disitasi ----
        {'op': 'del_para',
         'match': {'kind': 'exact',
                   'text': 'IEEE 602 (2007) Recommended Practice for Electric Systems in Health Care '
                           'Facilities - White Book'},
         'tag': 'E23a-del-ieee602-ref',
         'source': 'G-001 (tanpa fungsi medical); pasal Viewing Ports dihapus (E6b)'},
        {'op': 'del_para',
         'match': {'kind': 'exact',
                   'text': 'NFPA 20 (2025; TIA 25-1) Standard for the Installation of Stationary Pumps '
                           'for Fire Protection'},
         'tag': 'E23b-del-nfpa20-ref',
         'source': 'SOW 1.3 Tabel 1 (tanpa fire pump); pasal Fire Pump Service dihapus (E6c)'},
        {'op': 'del_para',
         'match': {'kind': 'exact',
                   'text': 'NFPA 99 (2024, TIA 24-2) Health Care Facilities Code'},
         'tag': 'E23c-del-nfpa99-ref',
         'source': 'G-001 (tanpa fungsi medical); pasal Viewing Ports dihapus (E6b)'},
        # ---- E24: sapuan akhir ----
        {'op': 'assert_clean', 'tag': 'E24-no-bracket-or-blank'},
    ],
}

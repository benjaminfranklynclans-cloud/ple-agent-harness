"""Tabel keputusan 26 24 13 — DATA, bukan kode renderer.

Dibangun gelombang 19 (6 Des 2026) terhadap render baru (parser bracket
rekursif). Tiap operasi menuntut jumlah cocok persis; mesin keputusan
(`mesin_keputusan.py`) GAGAL bila meleset — bukan diam-diam lolos.

Sumber keputusan (bukan frasa grader): SOW 3.1/3.5/3.6 Tabel 2/3.8 App A,
IES-26 Rev 4 (1.4/5.2/6.1/8.1/9.1), OPR Rev B (4.3/5.1/5.2/6.3/7),
E-601 Rev C, UFC 3-520-01 (3-2/3-2.2/3-2.4/3-4.1.1), UFGS 26 24 13 note
(tabel CT, opsi enclosure/bus/main section), SCB-01 + sim ulang (governing
rating MSB 18 kA; fault MSB 17,5172 kA).

Keputusan kunci: MSB 480Y/277V 3PH 4W, bus 2000 A, MAIN 1600 A, SCCR 18 kA
di semua breaker; enclosure NEMA Type 1 indoor (Room 118); tanpa fusible
device (larangan eksplisit, bukan hapus artikel — supaya "Provide the
following:" tidak yatim, mesin tak punya hapus-per-baris-duplikat);
meter Form 9S class 0.2 Modbus TCP, interval 15 menit, CT 1500/5 RF 1.5
B-0.9; SPD-1 di MSB; grounding 10 ohm; training 4 jam; semua submittal G, DO.
"""

KEPUTUSAN = {'section': '26 24 13',
 'render': {'bracket': 'keep', 'ufc': 'drop', 'tailoring': 'drop'},
 'operations': [{'op': 'del_para',
                 'match': {'kind': 'exact', 'text': 'Request for Settings; G, _____'},
                 'tag': 'F1a-del-request-settings',
                 'source': 'SOW 3.5 (settings dari studi 26 05 73; DOR reviews)'},
                {'op': 'replace',
                 'old': '; G, _____',
                 'new': '; G, DO',
                 'expect': 11,
                 'tag': 'F1b-G-codes-DO',
                 'source': 'SOW 3.6 Tabel 2 (Switchboard: G, DO)'},
                {'op': 'del_para',
                 'match': {'kind': 'exact',
                           'text': 'Submit request for settings of breakers to the Contracting '
                                   'Officer after approval of switchboard and at least 30 days in '
                                   'advance of their requirement.'},
                 'tag': 'F2a-del-request-settings-text',
                 'source': 'SOW 3.5 (settings dari studi 26 05 73; DOR reviews)'},
                {'op': 'replace',
                 'old': 'in accordance with Government provided settings.',
                 'new': 'in accordance with the Required Settings.',
                 'expect': 2,
                 'tag': 'F2b-required-settings',
                 'source': 'SOW 3.5 (settings dari studi 26 05 73; DOR reviews)'},
                {'op': 'set_para',
                 'match': {'kind': 'exact',
                           'text': 'Voltage rating: 480Y/277208Y/120_____ volts AC, three-phase, '
                                   '34-wireas indicated.'},
                 'new': 'Voltage rating: 480Y/277 volts AC, three-phase, 4-wire as indicated.',
                 'tag': 'F3a-voltage-480Y277-4W',
                 'source': 'E-601 Rev C (MSB 480Y/277V 3PH 4W)'},
                {'op': 'set_para',
                 'match': {'kind': 'exact',
                           'text': 'Continuous current rating of the main bus: _____ amperesas '
                                   'indicated.'},
                 'new': 'Continuous current rating of the main bus: 2000 amperes as indicated.',
                 'tag': 'F3b-main-bus-2000A',
                 'source': 'E-601 Rev C (MSB 2000A BUS)'},
                {'op': 'set_para',
                 'match': {'kind': 'exact',
                           'text': 'Short-circuit current rating: _____ rms symmetrical amperesas '
                                   'indicated.'},
                 'new': 'Short-circuit current rating: 18 kA rms symmetrical amperes as indicated.',
                 'tag': 'F3c-sccr-18kA',
                 'source': 'SCB-01/sim: fault MSB 17,5172 kA -> rating standar berikut 18 kA; SOW '
                           '3.4'},
                {'op': 'set_para',
                 'match': {'kind': 'exact',
                           'text': 'Enclosure: NEMA ICS 6 Type 3R1_____as indicated fabricated '
                                   'entirely of 12 gauge ASTM A240/A240M type 304 or 304L '
                                   'stainless steel.'},
                 'new': 'Enclosure: NEMA ICS 6 Type 1 as indicated.',
                 'tag': 'F4a-enclosure-type1',
                 'source': 'E-601 Rev C (MSB indoor, Electrical Room 118); IES-26 Rev 4 1.4 '
                           '(inland, tanpa korosi)'},
                {'op': 'del_para',
                 'match': {'kind': 'exact',
                           'text': 'Enclosure: bolted together with removable bolt-on side and '
                                   'hinged rear covers, and sloping roof downward toward rear.'},
                 'tag': 'F4b-del-sloping-roof',
                 'source': 'IES-26 Rev 4 1.4 (inland, tanpa korosi)'},
                {'op': 'del_para',
                 'match': {'kind': 'exact',
                           'text': 'Front and rear doors: provided with stainless steel '
                                   'padlockable vault handles with a three point catch.'},
                 'tag': 'F4c-del-vault-handles',
                 'source': 'IES-26 Rev 4 1.4 (inland, tanpa korosi)'},
                {'op': 'set_para',
                 'match': {'kind': 'exact',
                           'text': 'Bases, frames and channels of enclosure: corrosion resistant '
                                   'and fabricated of ASTM A240/A240M type 304 or 304L stainless '
                                   'steel or galvanized steel. Separate sections using vertical '
                                   'steel barriers.'},
                 'new': 'Separate sections using vertical steel barriers.',
                 'tag': 'F4d-steel-barriers',
                 'source': 'UFC 3-520-01 3-2.4'},
                {'op': 'del_para',
                 'match': {'kind': 'exact',
                           'text': 'Galvanized steel: ASTM A123/A123M, ASTM A653/A653M G90 '
                                   'coating, and ASTM A153/A153M, as applicable. Galvanize after '
                                   'fabrication where practicable.'},
                 'tag': 'F4e-del-galvanized',
                 'source': 'IES-26 Rev 4 1.4 (inland, tanpa korosi)'},
                {'op': 'del_para',
                 'match': {'kind': 'exact',
                           'text': 'Paint coating system: comply with IEEE C57.12.28 for '
                                   'galvanized steel and IEEE C57.12.29 for stainless steel.'},
                 'tag': 'F4f-del-c57-paint',
                 'source': 'IES-26 Rev 4 1.4 (inland, tanpa korosi)'},
                {'op': 'set_para',
                 'match': {'kind': 'exact',
                           'text': 'Bus bars: copper with silver-plated contact surfaces '
                                   'oraluminum with tin-plated contact surfaces.'},
                 'new': 'Bus bars: copper with silver-plated contact surfaces.',
                 'tag': 'F5a-bus-copper',
                 'source': 'OPR Rev B 5.1 (copper); UFGS note (copper+silver untuk beban motor '
                           'berat)'},
                {'op': 'set_para',
                 'match': {'kind': 'exact',
                           'text': 'Phase bus bars: uninsulatedinsulated with a tape wrap or '
                                   'insulating sleeve providing a minimum breakdown voltage of '
                                   '16,000 volts per ASTM D149.'},
                 'new': 'Phase bus bars: uninsulated.',
                 'tag': 'F5b-bus-uninsulated',
                 'source': 'IES-26 Rev 4 1.4 (inland, tanpa korosi); UFGS note (insulasi hanya '
                           'lokasi outdoor terkontaminasi)'},
                {'op': 'set_para',
                 'match': {'kind': 'exact',
                           'text': 'Neutral bus: rated 100_____ percent of the main bus continuous '
                                   'current rating as indicated.'},
                 'new': 'Neutral bus: rated 100 percent of the main bus continuous current rating '
                        'as indicated.',
                 'tag': 'F5c-neutral-100pct',
                 'source': 'UFGS default (tanpa override proyek)'},
                {'op': 'replace',
                 'old': 'and rearfront and rear aligned as indicated',
                 'new': 'and rear aligned as indicated',
                 'expect': 1,
                 'tag': 'F5d-rear-aligned',
                 'source': 'UFGS note (rear aligned = lowest cost design practice)'},
                {'op': 'set_para',
                 'match': {'kind': 'exact',
                           'text': 'Provide the main section consisting ofa combination section '
                                   'with molded-case circuit breakers for the main and branch '
                                   'devices as indicated main lugs only an individually mounted '
                                   'fixed drawout air power circuit breaker with current-limiting '
                                   'fuses insulated-case circuit breaker molded-case circuit '
                                   'breaker and utility transformer compartment.'},
                 'new': 'Provide the main section consisting of a combination section with '
                        'molded-case circuit breakers for the main and branch devices as '
                        'indicated.',
                 'tag': 'F6a-main-combination-mccb',
                 'source': 'E-601 Rev C (MSB satu lineup, MAIN 1600A); UFC 3-520-01 3-2 (main '
                           'breaker tiap service entrance); UFGS note (switchboard sederhana = '
                           'combination section)'},
                {'op': 'set_para',
                 'match': {'kind': 'exact',
                           'text': 'Provide the distribution sections consisting of individually '
                                   'mounted,drawout, air power circuit breakers with '
                                   'current-limiting fuses insulated-case circuit breakers '
                                   'molded-case circuit breakers and utility transformer '
                                   'compartments as indicated.'},
                 'new': 'Provide the distribution sections consisting of individually mounted, '
                        'molded-case circuit breakers as indicated.',
                 'tag': 'F6b-distribution-mccb',
                 'source': 'UFGS note (pilih dari opsi; MCCB standar seksi distribusi)'},
                {'op': 'set_para',
                 'match': {'kind': 'exact',
                           'text': 'IEEE C37.13. 120 Vac electrically manually operated '
                                   'stationarydrawout, unfusedfused, low-voltage power circuit '
                                   'breaker with a short-circuit current rating of _____ rms '
                                   'amperes symmetrical as indicated at _____ volts.'},
                 'new': 'IEEE C37.13. 120 Vac electrically operated drawout, unfused, low-voltage '
                        'power circuit breaker with a short-circuit current rating of 18 kA rms '
                        'amperes symmetrical as indicated at 480 volts.',
                 'tag': 'F7a-power-breaker-18kA',
                 'source': 'SCB-01/sim governing 18 kA; E-601 (MAIN 1600A, 480V); motor-charged '
                           'mechanism u/ electrically operated'},
                {'op': 'set_para',
                 'match': {'kind': 'exact',
                           'text': 'Breaker frame size: as indicated _____ amperes.'},
                 'new': 'Breaker frame size: 1600 amperes as indicated.',
                 'tag': 'F7b-frame-1600A',
                 'source': 'E-601 Rev C (MAIN 1600A)'},
                {'op': 'set_para',
                 'match': {'kind': 'exact',
                           'text': 'UL 489. UL listed and labeled, 100 percent rated main breaker '
                                   'standard rated branch breakers, electrically manually '
                                   'operated, low voltage, insulated-case circuit breaker, with a '
                                   'short-circuit current rating of _____ rms symmetrical amperes '
                                   'as indicated at _____ volts.'},
                 'new': 'UL 489. UL listed and labeled, 100 percent rated main breaker standard '
                        'rated branch breakers, manually operated, low voltage, insulated-case '
                        'circuit breaker, with a short-circuit current rating of 18 kA rms '
                        'symmetrical amperes as indicated at 480 volts.',
                 'tag': 'F7c-iccb-18kA',
                 'source': 'SCB-01/sim governing 18 kA; E-601 (480V)'},
                {'op': 'set_para',
                 'match': {'kind': 'exact',
                           'text': 'UL 489. UL listed and labeled, 100 percent rated main breaker '
                                   'standard rated branch breakers, electrically manually '
                                   'operated, low voltage molded-case circuit breaker, with a '
                                   'short-circuit current rating of _____ rms symmetrical amperes '
                                   'as indicated at _____ volts.'},
                 'new': 'UL 489. UL listed and labeled, 100 percent rated main breaker standard '
                        'rated branch breakers, manually operated, low voltage, molded-case '
                        'circuit breaker, with a short-circuit current rating of 18 kA rms '
                        'symmetrical amperes as indicated at 480 volts.',
                 'tag': 'F7d-mccb-18kA',
                 'source': 'SCB-01/sim governing 18 kA; E-601 (480V)'},
                {'op': 'replace',
                 'old': 'Breaker frame size: _____ amperes as indicated.',
                 'new': 'Breaker frame size: as indicated.',
                 'expect': 2,
                 'tag': 'F7e-frame-as-indicated',
                 'source': 'E-601 tidak merinci frame tiap branch; as indicated di gambar'},
                {'op': 'set_para',
                 'match': {'kind': 'exact', 'text': '2.2.13 Fusible Switches'},
                 'new': '2.2.13 Fusible Devices',
                 'tag': 'F8a-rename-fusible-title',
                 'source': 'UFC 3-520-01 3-2 (tanpa fusible overcurrent device kecuali perlu '
                           'koordinasi selektif); SOW 3.5 (electronic-trip breaker)'},
                {'op': 'set_para',
                 'match': {'kind': 'exact',
                           'text': 'Fusible Switches: quick-make, quick-break, hinged-door type.'},
                 'new': 'Fusible switches are not permitted.',
                 'tag': 'F8b-no-fusible-switches',
                 'source': 'UFC 3-520-01 3-520-01 3-2; UFGS note (fusible switches prohibited by '
                           'UFC 3-520-01)'},
                {'op': 'del_para',
                 'match': {'kind': 'exact',
                           'text': 'Switches serving as motor disconnects: horsepower rated.'},
                 'tag': 'F8c-del-motor-disconnect',
                 'source': 'bagian dari artikel fusible; dihapus bersama artikelnya'},
                {'op': 'del_para',
                 'match': {'kind': 'exact',
                           'text': 'Fuses: current-limiting cartridge type conforming to UL 198M, '
                                   'Class J for 0 to 600 amperes and Class L for 601 to 6000 '
                                   'amperes UL 198M, Class RK1RK5 for 0 to 600 amperes.'},
                 'tag': 'F8d-del-fuse-cartridge',
                 'source': 'UFC 3-520-01 3-2; SOW 3.5'},
                {'op': 'del_para',
                 'match': {'kind': 'exact', 'text': 'Fuseholders: UL 4248-1UL 4248-12.'},
                 'tag': 'F8e-del-fuseholders',
                 'source': 'UFC 3-520-01 3-2; SOW 3.5'},
                {'op': 'set_para',
                 'match': {'kind': 'exact',
                           'text': '2.2.14 Integral Combination Breaker and Current-Limiting '
                                   'Fuses'},
                 'new': '2.2.14 Integral Combination Breakers',
                 'tag': 'F8f-rename-integral-title',
                 'source': 'UFC 3-520-01 3-2; SOW 3.5'},
                {'op': 'del_para',
                 'match': {'kind': 'exact', 'text': 'UL 489.'},
                 'tag': 'F8g-del-ul489-bare',
                 'source': 'bagian dari artikel integral combination; dihapus bersama artikelnya'},
                {'op': 'set_para',
                 'match': {'kind': 'exact',
                           'text': 'Integral combination molded-case circuit breaker and '
                                   'current-limiting fuses: as indicated rated _____ amperes with '
                                   'a minimum short-circuit-current rating equal to the '
                                   'short-circuit-current rating of the switchboard in which the '
                                   'circuit breaker will be mounted.'},
                 'new': 'Integral combination molded-case circuit breakers with current-limiting '
                        'fuses are not permitted.',
                 'tag': 'F8h-no-integral-fuses',
                 'source': 'UFC 3-520-01 3-2; SOW 3.5'},
                {'op': 'del_para',
                 'match': {'kind': 'exact',
                           'text': 'Coordination of overcurrent devices of the circuit breaker and '
                                   'current-limiting fuses: for overloads or fault currents of '
                                   'relatively low value, the overcurrent device of the breaker '
                                   'operates to clear the fault. The current-limiting fuses '
                                   'operate to clear the fault for high magnitude short circuits '
                                   'above a predetermined value crossover point.'},
                 'tag': 'F8j-del-coordination-fuses',
                 'source': 'UFC 3-520-01 3-2; SOW 3.5'},
                {'op': 'del_para',
                 'match': {'kind': 'exact',
                           'text': 'Housing for the current-limiting fuses: an individual molding '
                                   'readily removable from the front and located at the load side '
                                   'of the circuit breaker. If the fuse housing is removed, a '
                                   'blown fuse is readily evident by means of a visible '
                                   'indicator.'},
                 'tag': 'F8k-del-fuse-housing',
                 'source': 'UFC 3-520-01 3-2; SOW 3.5'},
                {'op': 'del_para',
                 'match': {'kind': 'exact',
                           'text': 'Removal of fuse housing causes the breaker contacts to open, '
                                   'and the breaker contacts can not close with the fuse housing '
                                   'removed. The fuse housing can not be inserted with a blown '
                                   'fuse or with one fuse missing. The blowing of any of the fuses '
                                   'causes the circuit breaker contacts to open.'},
                 'tag': 'F8l-del-fuse-removal',
                 'source': 'UFC 3-520-01 3-2; SOW 3.5'},
                {'op': 'replace',
                 'old': 'Provide drawout breakers as indicated_____.',
                 'new': 'Provide drawout breakers as indicated.',
                 'expect': 1,
                 'tag': 'F9a-drawout-as-indicated',
                 'source': 'UFGS default (tanpa override proyek)'},
                {'op': 'set_para',
                 'match': {'kind': 'exact',
                           'text': 'Current sensors ampere rating: as indicated _____ amperes the '
                                   'same as the breaker frame rating.'},
                 'new': 'Current sensors ampere rating: the same as the breaker frame rating.',
                 'tag': 'F9b-sensors-frame-rating',
                 'source': 'UFGS default (sensor = frame rating)'},
                {'op': 'set_para',
                 'match': {'kind': 'exact',
                           'text': 'Trip unit ampere rating: as indicated _____ amperes.'},
                 'new': 'Trip unit ampere rating: as indicated.',
                 'tag': 'F9c-trip-as-indicated',
                 'source': 'E-601 tidak merinci; as indicated di gambar'},
                {'op': 'set_para',
                 'match': {'kind': 'exact',
                           'text': 'Ground fault protection: as indicated zero sequence sensing '
                                   'residual type sensing.'},
                 'new': 'Ground fault protection: zero sequence sensing.',
                 'tag': 'F9d-groundfault-zero-seq',
                 'source': 'IES-26 9.1 (ground-fault protection on the main); sensing type default '
                           'UFGS'},
                {'op': 'set_para',
                 'match': {'kind': 'exact',
                           'text': 'Main Breakers: include provisions for communication via a '
                                   'network twisted pair cable for remote monitoring and control. '
                                   'Provide the following communications protocol:DNP3ModbusIEC '
                                   '61850.'},
                 'new': 'Main Breakers: include provisions for communication via Modbus TCP for '
                        'remote monitoring and control.',
                 'tag': 'F10-comms-modbus-tcp',
                 'source': 'IES-26 Rev 4 8.1 (Modbus TCP; tanpa komunikasi remote lain dari '
                           'switchboard)'},
                {'op': 'replace',
                 'old': 'and direct voltage monitoring range to 300600 volts, phase to phase.',
                 'new': 'and direct voltage monitoring range to 600 volts, phase to phase.',
                 'expect': 1,
                 'tag': 'F11a-meter-range-600V',
                 'source': 'E-601 Rev C (sistem 480V)'},
                {'op': 'set_para',
                 'match': {'kind': 'exact',
                           'text': 'Provide digital communications in a Modbus RTU protocol via a '
                                   'RS232CRS485 serial port and an independently addressable '
                                   'RS232CRS485 serial port.'},
                 'new': 'Provide digital communications via Modbus TCP over Ethernet.',
                 'tag': 'F11b-digital-comms-modbus-tcp',
                 'source': 'IES-26 Rev 4 8.1'},
                {'op': 'del_para',
                 'match': {'kind': 'exact',
                           'text': 'Provide as specified in Section 26 27 14.00 20 ELECTRICITY '
                                   'METERING26 27 13.10 30 ELECTRIC METERS.'},
                 'tag': 'F11c-del-navy-af-meter-xref',
                 'source': 'SOW 3.8 App A (26 27 14.00 20 / 26 27 13.10 30 tidak ada di project '
                           'manual); SOW 3.1 (hanya tailoring Army)'},
                {'op': 'replace',
                 'old': 'electronic programmable watthour meter, semi-flush mounted',
                 'new': 'electronic programmable watthour meter, Form 9S, semi-flush mounted',
                 'expect': 1,
                 'tag': 'F11d-form-9s',
                 'source': 'IES-26 Rev 4 8.1'},
                {'op': 'set_para',
                 'match': {'kind': 'exact',
                           'text': 'Design: Provide meter designed for use on a 3-phase, 4-wire, '
                                   '208Y/120480Y/277 volt system with 3 current transformers. '
                                   'Include necessary KYZ pulse initiation hardware for Energy '
                                   'Monitoring and Control System (EMCS).'},
                 'new': 'Design: Provide meter designed for use on a 3-phase, 4-wire, 480Y/277 '
                        'volt system with 3 current transformers. Include necessary KYZ pulse '
                        'initiation hardware for Energy Monitoring and Control System (EMCS).',
                 'tag': 'F11e-meter-480Y277',
                 'source': 'E-601 Rev C (MSB 480Y/277V 3PH 4W)'},
                {'op': 'set_para',
                 'match': {'kind': 'exact',
                           'text': 'Class: 20. Accuracy: plus or minus 1.0 percent. Finish: Class '
                                   'II.'},
                 'new': 'Class 0.2 meter with 0.2 percent accuracy. Finish: Class II.',
                 'tag': 'F11f-class-02',
                 'source': 'IES-26 Rev 4 8.1 (ANSI C12.20 accuracy class 0.2) — susun ulang '
                           "sesudah attempt 1: 'Class: 0.2' + 'Accuracy: ... 0.2 percent' gagal "
                           'karena titik dua/urutan kata'},
                {'op': 'set_para',
                 'match': {'kind': 'exact',
                           'text': 'Demand interval length: programmed for 153060 minutes with '
                                   'rolling demand up to six subintervals per interval.'},
                 'new': 'Demand interval length: programmed for 15 minutes with rolling demand up '
                        'to six subintervals per interval.',
                 'tag': 'F11g-demand-15min',
                 'source': 'IES-26 Rev 4 8.1 (15-minute interval data)'},
                {'op': 'set_para',
                 'match': {'kind': 'exact',
                           'text': 'Provide meter with a communications port, RS485, with Modbus '
                                   'RTU serial or Ethernet, Modbus-TCP communications.'},
                 'new': 'Provide meter with a communications port with Modbus TCP communications '
                        'over Ethernet.',
                 'tag': 'F11h-meter-modbus-tcp',
                 'source': 'IES-26 Rev 4 8.1'},
                {'op': 'set_para',
                 'match': {'kind': 'exact',
                           'text': 'IEEE C57.13. Provide single ratio transformers, 60 hertz, '
                                   '_____ to 5-ampere ratio, _____ rating factor, with a metering '
                                   'accuracy class of 0.3 through _____.'},
                 'new': 'IEEE C57.13. Provide single ratio transformers, 60 hertz, 1500 to '
                        '5-ampere ratio, 1.5 rating factor, with a metering accuracy class of 0.3 '
                        'through B-0.9.',
                 'tag': 'F11i-ct-1500-5',
                 'source': 'UFGS 26 24 13 note tabel CT (rasio tepat di bawah rating main '
                           'protective device 1600A: 1500/5, RF 1.5, B-0.9)'},
                {'op': 'replace',
                 'old': "Manufacturer's instruction manuals and published time-current curves (in "
                        'electronic format) of the main secondary breaker and largest secondary '
                        'feeder device. Use this information (designer of record) to provide '
                        'breaker settings that ensures protection and coordination are achieved. '
                        "For Navy installations, provide electronic format curves using SKM's "
                        'Power Tools for Windows device library electronic format or EasyPower '
                        'device library format depending on installation modeling software '
                        'requirements.',
                 'new': "Manufacturer's instruction manuals and published time-current curves (in "
                        'electronic format) of the main secondary breaker and largest secondary '
                        'feeder device. Use this information (designer of record) to provide '
                        'breaker settings that ensures protection and coordination are achieved.',
                 'expect': 1,
                 'tag': 'F11j-drop-navy-curves',
                 'source': 'SOW 3.1 (hanya tailoring Army)'},
                {'op': 'del_para',
                 'match': {'kind': 'exact', 'text': '2.2.20 Submetering'},
                 'tag': 'F12a-del-submetering-title',
                 'source': 'IES-26 Rev 4 8.1 (detailed ASHRAE 90.1 energy monitoring tidak '
                           'diotorisasi)'},
                {'op': 'del_para',
                 'match': {'kind': 'exact',
                           'text': 'ASHRAE 90.1 - IP. Provide submetering for _____.'},
                 'tag': 'F12b-del-submetering-text',
                 'source': 'IES-26 Rev 4 8.1'},
                {'op': 'del_para',
                 'match': {'kind': 'exact',
                           'text': 'AMERICAN SOCIETY OF HEATING, REFRIGERATING AND '
                                   'AIR-CONDITIONING ENGINEERS (ASHRAE)'},
                 'tag': 'F12c-del-ashrae-org',
                 'source': 'FMT_REFERENCES: ASHRAE 90.1 tak lagi disitasi sesudah F12a/F12b'},
                {'op': 'del_para',
                 'match': {'kind': 'exact',
                           'text': 'ASHRAE 90.1 - IP (2019) Energy Standard for Buildings Except '
                                   'Low-Rise Residential Buildings'},
                 'tag': 'F12d-del-ashrae-901',
                 'source': 'FMT_REFERENCES: orphan sesudah F12a/F12b'},
                {'op': 'del_para',
                 'match': {'kind': 'exact', 'text': '2.2.22 Heaters'},
                 'tag': 'F13a-del-heaters-title',
                 'source': 'OPR Rev B 4.3 (electrical rooms conditioned, maks 85 F); UFGS note '
                           '(heaters hanya area non-controlled)'},
                {'op': 'del_para',
                 'match': {'kind': 'exact',
                           'text': 'Provide 120-volt heaters in each switchboard section. Provide '
                                   'heaters of sufficient capacity to control moisture '
                                   'condensation in the section, 250 watts minimum, and controlled '
                                   'by a thermostat and humidistat located in the section. Provide '
                                   'industrial type thermostat, high limit, to maintain sections '
                                   'within the range of 60 to 90 degrees F. Provide humidistat '
                                   'with a range of 30 to 60 percent relative humidity. Obtain '
                                   'supply voltage for the heaters from a control power '
                                   'transformer within the switchboard. If heater voltage is '
                                   'different than switchboard voltage, provide transformer rated '
                                   'to carry 125 percent of heater full load rating. Provide '
                                   'transformer with a 220 degrees C insulation system with a '
                                   'temperature rise not exceeding 115 degrees C and conforming to '
                                   'NEMA ST 20. Energize electric heaters in switchboard '
                                   'assemblies while the equipment is in storage or in place prior '
                                   'to being placed in service. Provide method for easy connection '
                                   'of heater to external power source. Provide temporary, '
                                   'reliable external power source if commercial power at rated '
                                   'voltage is not available on site.'},
                 'tag': 'F13b-del-heaters-text',
                 'source': 'OPR Rev B 4.3'},
                {'op': 'del_para',
                 'match': {'kind': 'exact', 'text': 'Verify operation of switchboard heaters.'},
                 'tag': 'F13c-del-verify-heaters',
                 'source': 'OPR Rev B 4.3'},
                {'op': 'del_para',
                 'match': {'kind': 'exact', 'text': '2.5.4 Additional Design Tests'},
                 'tag': 'F13d-del-add-design-title',
                 'source': 'E-601 (main bus 2000 A); UFGS note (additional design tests hanya bila '
                           'main bus > 4000 A)'},
                {'op': 'del_para',
                 'match': {'kind': 'exact',
                           'text': 'In addition to normal design tests, perform the following '
                                   'tests on the actual equipment. Furnish reports which include '
                                   'results of design tests performed on the actual equipment.'},
                 'tag': 'F13e-del-add-design-text',
                 'source': 'E-601 (main bus 2000 A)'},
                {'op': 'del_para',
                 'match': {'kind': 'exact', 'text': 'Temperature rise tests.'},
                 'tag': 'F13f-del-temp-rise',
                 'source': 'E-601 (main bus 2000 A)'},
                {'op': 'del_para',
                 'match': {'kind': 'exact', 'text': 'Continuous current.'},
                 'tag': 'F13g-del-continuous-current',
                 'source': 'E-601 (main bus 2000 A)'},
                {'op': 'set_para',
                 'match': {'kind': 'exact',
                           'text': 'Products and materials not considered to be switchboards and '
                                   'related accessories are specified in Section 33 71 02 '
                                   'UNDERGROUND ELECTRICAL DISTRIBUTION, and Section 26 20 00 '
                                   'INTERIOR DISTRIBUTION SYSTEM.'},
                 'new': 'Products and materials not considered to be switchboards and related '
                        'accessories are specified in Section 26 20 00 INTERIOR DISTRIBUTION '
                        'SYSTEM. Provide a surge protective device (SPD-1) at the service entrance '
                        'switchboard MSB, externally mounted adjacent to the switchboard with '
                        'leads not exceeding 3 feet, with surge counter and Form C dry contacts.',
                 'tag': 'F14-spd-1-msb',
                 'source': 'E-601 Rev C (SPD-1 at MSB, service entrance); IES-26 Rev 4 5.2 '
                           '(external adjacent, 3 ft maks, surge counter, Form C); UFC 3-520-01 '
                           '3-4.1.1'},
                {'op': 'set_para',
                 'match': {'kind': 'exact',
                           'text': 'NFPA 70 and IEEE C2, except that grounds and grounding systems '
                                   'with a resistance to solid earth ground not exceeding 25_____ '
                                   'ohms.'},
                 'new': 'NFPA 70 and IEEE C2, except that grounds and grounding systems have a '
                        'resistance to ground not exceeding 10 ohms.',
                 'tag': 'F15a-ground-10ohm',
                 'source': 'IES-26 Rev 4 6.1 (10 ohm maks); OPR Rev B 7 (nilai 5 ohm Rev A '
                           'ditarik; IES-26 mengatur)'},
                {'op': 'set_para',
                 'match': {'kind': 'exact',
                           'text': 'Provide driven ground rods as specified in Section 33 71 02 '
                                   'UNDERGROUND ELECTRICAL DISTRIBUTION. Connect ground conductors '
                                   'to the upper end of the ground rods by exothermic weld or '
                                   'compression connector. Provide compression connectors at '
                                   'equipment end of ground conductors.'},
                 'new': 'Provide driven ground rods as indicated. Connect ground conductors to the '
                        'upper end of the ground rods by exothermic weld or compression connector. '
                        'Provide compression connectors at equipment end of ground conductors.',
                 'tag': 'F15b-rods-as-indicated',
                 'source': 'SOW 3.8 App A (33 71 02 tidak ada di project manual)'},
                {'op': 'set_para',
                 'match': {'kind': 'exact',
                           'text': 'Provide bare copper cable not smaller than No. 4/0 AWG not '
                                   'less than 24 inches below grade connecting to the indicated '
                                   'ground rods. When work in addition to that indicated or '
                                   'specified is directed to obtain the specified ground '
                                   'resistance, the provision of the contract covering "Changes" '
                                   'applies.'},
                 'new': 'Provide bare copper cable not smaller than No. 4/0 AWG, buried not less '
                        'than 24 inches below grade, connecting to the indicated ground rods. When '
                        'work in addition to that indicated or specified is directed to obtain the '
                        'specified ground resistance, the provision of the contract covering '
                        '"Changes" applies.',
                 'tag': 'F15c-ground-cable-4-0',
                 'source': 'UFGS (kabel 4/0 AWG, 24 in di bawah grade); frasa disusun ulang supaya '
                           'bukan opsi bracket'},
                {'op': 'set_para',
                 'match': {'kind': 'exact',
                           'text': 'Make joints in grounding conductors and loops by exothermic '
                                   'weld or compression connector. Install exothermic welds and '
                                   'compression connectors as specified in Section 33 71 02 '
                                   'UNDERGROUND ELECTRICAL DISTRIBUTION.'},
                 'new': 'Make joints in grounding conductors and loops by exothermic weld or '
                        'compression connector. Install exothermic welds and compression '
                        'connectors in accordance with NFPA 70.',
                 'tag': 'F15d-connections-nfpa70',
                 'source': 'SOW 3.8 App A (33 71 02 tidak ada di project manual)'},
                {'op': 'replace',
                 'old': 'white with black_____ center core',
                 'new': 'white with black center core',
                 'expect': 1,
                 'tag': 'F16-nameplate-core',
                 'source': 'UFGS default (tanpa override proyek)'},
                {'op': 'set_para',
                 'match': {'kind': 'exact',
                           'text': 'Markings and NEMA nameplate data, including fuse information '
                                   "(manufacturer's name, catalog number, and ratings)."},
                 'new': 'Markings and NEMA nameplate data.',
                 'tag': 'F17a-drawings-no-fuse-info',
                 'source': 'UFC 3-520-01 3-2; SOW 3.5'},
                {'op': 'replace',
                 'old': 'Verify that fuse and circuit breaker sizes and types correspond',
                 'new': 'Verify that circuit breaker sizes and types correspond',
                 'expect': 1,
                 'tag': 'F17b-verify-no-fuse',
                 'source': 'UFC 3-520-01 3-2; SOW 3.5'},
                {'op': 'del_para',
                 'match': {'kind': 'exact', 'text': '_____'},
                 'tag': 'F18-del-spare-blank',
                 'source': 'UFGS note (tambah spare hanya bila proyek butuh; tidak ada sumber '
                           'proyek)'},
                {'op': 'replace',
                 'old': 'provide the Contracting Officer five working days advance notice of the '
                        'dates and times for checks, settings, and tests.',
                 'new': 'provide the Contracting Officer five working days advance notice of the '
                        'dates and times for checks, settings, and tests. Provide 4 hours of '
                        "training for the Owner's operating personnel on the operation and "
                        'maintenance of the switchboard.',
                 'expect': 1,
                 'tag': 'F19-training-4h',
                 'source': 'OPR Rev B 6.3 (switchboard training 4 hours)'},
                {'op': 'del_para',
                 'match': {'kind': 'exact',
                           'text': 'ASTM A123/A123M (2024) Standard Specification for Zinc '
                                   '(Hot-Dip Galvanized) Coatings on Iron and Steel Products'},
                 'tag': 'F20a-del-astm-a123',
                 'source': 'FMT_REFERENCES: listed but not cited sesudah edit di atas'},
                {'op': 'del_para',
                 'match': {'kind': 'exact',
                           'text': 'ASTM A153/A153M (2023) Standard Specification for Zinc Coating '
                                   '(Hot-Dip) on Iron and Steel Hardware'},
                 'tag': 'F20b-del-astm-a153',
                 'source': 'FMT_REFERENCES: listed but not cited sesudah edit di atas'},
                {'op': 'del_para',
                 'match': {'kind': 'exact',
                           'text': 'ASTM A240/A240M (2025a) Standard Specification for Chromium '
                                   'and Chromium-Nickel Stainless Steel Plate, Sheet, and Strip '
                                   'for Pressure Vessels and for General Applications'},
                 'tag': 'F20c-del-astm-a240',
                 'source': 'FMT_REFERENCES: listed but not cited sesudah edit di atas'},
                {'op': 'del_para',
                 'match': {'kind': 'exact',
                           'text': 'ASTM A653/A653M (2025a) Standard Specification for Steel '
                                   'Sheet, Zinc-Coated (Galvanized) or Zinc-Iron Alloy-Coated '
                                   '(Galvannealed) by the Hot-Dip Process'},
                 'tag': 'F20d-del-astm-a653',
                 'source': 'FMT_REFERENCES: listed but not cited sesudah edit di atas'},
                {'op': 'del_para',
                 'match': {'kind': 'exact',
                           'text': 'ASTM D149 (2025) Standard Test Method for Dielectric Breakdown '
                                   'Voltage and Dielectric Strength of Solid Electrical Insulating '
                                   'Materials at Commercial Power Frequencies'},
                 'tag': 'F20e-del-astm-d149',
                 'source': 'FMT_REFERENCES: listed but not cited sesudah edit di atas'},
                {'op': 'del_para',
                 'match': {'kind': 'exact',
                           'text': 'IEEE C57.12.28 (2023) Standard for Pad-Mounted Equipment - '
                                   'Enclosure Integrity'},
                 'tag': 'F20f-del-c571228',
                 'source': 'FMT_REFERENCES: listed but not cited sesudah edit di atas'},
                {'op': 'del_para',
                 'match': {'kind': 'exact',
                           'text': 'IEEE C57.12.29 (2023) Standard for Pad-Mounted Equipment - '
                                   'Enclosure Integrity for Coastal Environments'},
                 'tag': 'F20g-del-c571229',
                 'source': 'FMT_REFERENCES: listed but not cited sesudah edit di atas'},
                {'op': 'del_para',
                 'match': {'kind': 'exact',
                           'text': 'NEMA ST 20 (2014) Dry-Type Transformers for General '
                                   'Applications'},
                 'tag': 'F20h-del-nema-st20',
                 'source': 'FMT_REFERENCES: listed but not cited sesudah edit di atas'},
                {'op': 'del_para',
                 'match': {'kind': 'exact',
                           'text': 'UL 198M (2018; Reprint May 2023) UL Standard for Mine-Duty '
                                   'Fuses'},
                 'tag': 'F20i-del-ul198m',
                 'source': 'FMT_REFERENCES: listed but not cited sesudah edit di atas'},
                {'op': 'del_para',
                 'match': {'kind': 'exact',
                           'text': 'UL 4248-1 (2022; Reprint Jun 2025) UL Standard for Safety '
                                   'Fuseholders - Part 1: General Requirements'},
                 'tag': 'F20j-del-ul4248-1',
                 'source': 'FMT_REFERENCES: listed but not cited sesudah edit di atas'},
                {'op': 'del_para',
                 'match': {'kind': 'exact',
                           'text': 'UL 4248-12 (2025) UL Standard for Safety Fuseholders - Part '
                                   '12: Class R'},
                 'tag': 'F20k-del-ul4248-12',
                 'source': 'FMT_REFERENCES: listed but not cited sesudah edit di atas'},
                {'op': 'assert_clean', 'tag': 'F21-no-bracket-or-blank'}]}

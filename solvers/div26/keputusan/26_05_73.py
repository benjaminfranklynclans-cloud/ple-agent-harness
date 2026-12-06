"""Tabel keputusan 26 05 73 — DATA, bukan kode renderer.

Disalin eksak (AST) dari pilot gelombang 18 (`hitung/g18/pilot_260573.py`).
Tiap operasi menuntut jumlah cocok persis; mesin keputusan (`mesin_keputusan.py`)
GAGAL bila meleset — bukan diam-diam lolos.

Sumber keputusan (bukan frasa grader): SOW 3.1/3.5/3.6 Tabel 2, IES-26 Rev 4
9.2, UP-4410 Rev 2, DD-03, E-601 Rev C, UFC 3-501-01 3-2.6 h, SOW 1.1/1.3.
Lihat catatan gelombang 18 §4 untuk alasan tiap kelompok edit (E1–E16).
"""

# CATATAN PORTING GELOMBANG 19: render kini memakai parser bracket REKURSIF
# (bracket.py), bukan regex maks 400 karakter. Akibatnya 4 operasi pilot
# berubah bentuk (hasil akhir SAMA — diverifikasi identik dengan paragraf
# pilot g18): E6a DIHAPUS karena bracket panjang 3.2 sudah dibuka render;
# old E6b/E8b/E11 tanpa tanda "[" / "]" karena render sudah menghapusnya.
# Jumlah operasi kini 27 edit + 1 sapuan akhir E16 (pilot: 28 edit + E16).

KEPUTUSAN = {
    "section": "26 05 73",
    "render": {"bracket": "keep", "ufc": "drop", "tailoring": "drop"},
    "operations": [
        {'op': 'replace',
         'old': 'The power system covered by this specification consists of: _____.',
         'new': 'The power system covered by this specification consists of: the 480Y/277 V and 208Y/120 V '
                'electrical distribution system of Building 4410, from the utility service transformer '
                'secondary through every 480 V and 208 V bus, including standby generator GEN-1 and '
                'automatic transfer switches ATS-L and ATS-E.',
         'expect': 1,
         'tag': 'E1-system-description'},
        {'op': 'replace', 'old': '; G, _____', 'new': '; G, AE', 'expect': 8, 'tag': 'E2-G-codes'},
        {'op': 'replace',
         'old': 'with a minimum of 3 _____ years of experience',
         'new': 'with a minimum of 5 years of experience',
         'expect': 1,
         'tag': 'E3-5-years'},
        {'op': 'replace',
         'old': 'at least 10_____ business days',
         'new': 'at least 10 business days',
         'expect': 1,
         'tag': 'E5a-10-days'},
        {'op': 'replace',
         'old': 'at least 5_____ business days',
         'new': 'at least 5 business days',
         'expect': 1,
         'tag': 'E5b-5-days'},
        {'op': 'replace',
         'old': ' before approval of the study. Perform power system studies to demonstrate the system '
                'operation with regard to ratings, coordination, protection, and Arc Flash Hazard.',
         'new': ' before approval of the study.',
         'expect': 1,
         'tag': 'E6b-drop-periodic-purpose'},
        {'op': 'set_para',
         'match': {'kind': 'exact', 'text': '____'},
         'new': 'The scope of the studies must begin at the utility service entrance of Building 4410 and '
                'extend through the service transformer secondary to every 480 V and 208 V bus and '
                'panelboard, including panelboards LE1, LC1, LP1A, and LP2A, and must include the standby '
                'generator GEN-1 and automatic transfer switches ATS-L and ATS-E in both normal (utility) '
                'and generator operating modes.',
         'tag': 'E7-scope-sentence'},
        {'op': 'set_para',
         'match': {'kind': 'startswith', 'text': 'The scope of the studies must begin at the source bus'},
         'new': 'The scope of the studies must begin at the utility service entrance of a building and '
                'extend down to load buses/panels where the fault current is 2,000 amperes or less '
                '(symmetrical) for distribution buses nominally operating at 208 volt AC and above.',
         'tag': 'E7-scope-208-only'},
        {'op': 'replace',
         'old': 'In the systems model for the studies, incorporate all existing and new equipment within '
                'the scope of the studies.',
         'new': 'In the systems model for the studies, incorporate all new equipment within the scope of '
                'the studies.',
         'expect': 1,
         'tag': 'E7-model-new-only'},
        {'op': 'replace',
         'old': 'on the system.[ The primary modes of operation are listed below.',
         'new': 'on the system. The primary modes of operation are listed below.',
         'expect': 1,
         'tag': 'E7-modes-open'},
        {'op': 'set_para',
         'match': {'kind': 'exact', 'text': '1. _____'},
         'new': '1. Normal operation on the utility source.',
         'tag': 'E7-mode-1'},
        {'op': 'set_para',
         'match': {'kind': 'exact', 'text': '2. _____'},
         'new': '2. Emergency operation with standby generator GEN-1 supplying automatic transfer switches '
                'ATS-L and ATS-E.',
         'tag': 'E7-mode-2'},
        {'op': 'replace',
         'old': 'for each existing protective device, electrical equipment, and feeder cables.',
         'new': 'for each protective device, electrical equipment, and feeder cables.',
         'expect': 1,
         'tag': 'E8a-no-existing'},
        {'op': 'replace',
         'old': 'Obtain the available fault current from the owner of the source bus_____. Utilize the '
                'indicated available fault current.',
         'new': 'Obtain the available fault current from the utility service data in UP-4410 Rev 2. The '
                'service transformer is 1000 kVA, 480Y/277 V, with 250 MVA available three-phase fault at '
                'the transformer primary.',
         'expect': 1,
         'tag': 'E8b-utility-data'},
        {'op': 'replace',
         'old': 'The naming of existing components within the system model and single line diagram must '
                'match existing installed equipment names. ',
         'new': '',
         'expect': 1,
         'tag': 'E9-drop-existing-naming'},
        {'op': 'replace',
         'old': 'Where the arc flash energies exceed 1.2 cal/cm24 cal/cm28 cal/cm2 provide recommendations '
                'to reduce the arc flash energy to 1.2 cal/cm24 cal/cm2.',
         'new': 'Where the arc flash energies exceed 8 cal/cm2 provide recommendations to reduce the arc '
                'flash energy to 8 cal/cm2 or less.',
         'expect': 1,
         'tag': 'E11-arc-flash-8cal'},
        {'op': 'replace',
         'old': ' Where the AC system voltage is 208 volts or less with an available short-circuit current '
                'less than 2000 A, an arc flash hazard study is not required.',
         'new': '',
         'expect': 1,
         'tag': 'E11-drop-208-exemption'},
        {'op': 'replace',
         'old': 'Include descriptive and technical data for existing devices and new protective devices '
                'proposed.',
         'new': 'Include descriptive and technical data for new protective devices proposed.',
         'expect': 1,
         'tag': 'E12a-new-only'},
        {'op': 'replace',
         'old': ' For existing devices, included statements on the condition of the equipment based upon '
                "field inspections and owner's statements and reports.",
         'new': '',
         'expect': 1,
         'tag': 'E12b-drop-existing-condition'},
        {'op': 'replace',
         'old': 'Document utility company data including system voltages, fault MVA, system X/R ratio, '
                'time-current characteristic curves, current transformer ratios, and relay device numbers '
                'and settings;generator resistance and reactance values, and time constants; and existing '
                'power system data including time-current characteristic curves and protective device '
                'ratings and settings.',
         'new': 'Document utility company data including system voltages, fault MVA, system X/R ratio, '
                'time-current characteristic curves, current transformer ratios, and relay device numbers '
                'and settings; generator resistance and reactance values, and time constants.',
         'expect': 1,
         'tag': 'E12c-study-report-data'},
        {'op': 'replace',
         'old': 'provide existing and recommended ratings and settings',
         'new': 'provide recommended ratings and settings',
         'expect': 1,
         'tag': 'E12d-recommended-only'},
        {'op': 'replace',
         'old': '3.5 inch x 5 inch to 4 inch x 6 inch____ thermal transfer type label',
         'new': '3.5 inch x 5 inch to 4 inch x 6 inch thermal transfer type label',
         'expect': 1,
         'tag': 'E13-label-size'},
        {'op': 'replace',
         'old': 'Use the latest version of SKM PowerTools(TM)EasyPower(TM)ETAP(TM)_____.',
         'new': 'Use the latest version of SKM PowerTools(TM).',
         'expect': 1,
         'tag': 'E14a-skm-only'},
        {'op': 'replace',
         'old': 'Model existing electrical equipment, machines, devices, and conductors',
         'new': 'Model electrical equipment, machines, devices, and conductors',
         'expect': 1,
         'tag': 'E14b-model-no-existing'},
        {'op': 'replace',
         'old': 'and otherwise document the existing equipment.',
         'new': 'and otherwise document the equipment.',
         'expect': 1,
         'tag': 'E15b-verifier-no-existing'},
        {'op': 'replace',
         'old': 'definition of the fixed or adjustable features of the existing or new protective devices.',
         'new': 'definition of the fixed or adjustable features of the new protective devices.',
         'expect': 1,
         'tag': 'E15c-features-new-only'},
        {'op': 'del_para',
         'match': {'kind': 'startswith', 'text': 'UFM 3-560-01'},
         'tag': 'E15-drop-ufm-ref'},
        {'op': 'assert_clean', 'tag': 'E16-no-bracket-or-blank'},
    ],
}

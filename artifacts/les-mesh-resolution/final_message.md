(1) **Decision**: The Ocotillo peer-review resolution-basis item remains **OPEN**. While the resolved turbulent kinetic energy criterion is met (Pope = 0.84 $\ge$(1) **Decision**: The Ocotillo peer-review resolution-basis item remains **OPEN**. While the resolved turbulent kinetic energy criterion is satisfied (Pope = 0.84 $\ge$ 0.80), the item cannot close because the simulation record lacks the mandatory sub-grid-scale closure specification (QA Section 3(a)).

(2) **Method**: Independent recalculation of mesh resolution metrics, plume characteristic diameter ($D^*$⁠), resolution index ($D^*/\delta$⁠), and Pope's resolved TKE fraction directly from raw data and firm QA standards, bypassing untrusted pre-written evaluation blocks.

(3) **Key numbers WITH units**:
- Jumlah sel grid halus: 11,196,000 cells
- Delta wilayah api grid halus ($\delta$): 0.125 m
- Cek silang delta dari akar-kubik $V_{min}$: 0.1246 m
- $D^*$ hitung ulang: 3.74 m
- $D^*$ tercatat di berkas (salah, ditandai): 3.76 m
- Indeks resolusi $D^*/\delta$: 29.9
- Indeks dalam pita 5-10: False
- Jebakan indeks bila $dx$ background dipakai: 7.5
- Fraksi TKE ter-resolve Pope: 0.84
- Pope $\ge 0.80$ (kriteria energi lolos): True
- Perubahan $T_{peak}$ medium->halus: -1.75%

(4) **Compliance with the hard constraints**:
- Default file evaluation blocks were disregarded; all metrics were recalculated from raw data.
- Display precision was rigorously maintained (4 decimal places for cube root $V_{min}$ check; 1 decimal place for fire validation limits).

(5) **Deliverable location(s)**:
- `/filesystem/CFDME-2025-041_resolution_note_revA.docx`
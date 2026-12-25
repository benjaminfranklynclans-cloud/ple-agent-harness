**(1) Decision**  
The Process Cooling Water (PCW) cleaning, flushing, passivation, and turnover campaign for the Tull Creek Data Hall has been fully planned, verified, and packaged into the required submission archive (`output/submission.zip`). The plan successfully balances skid hire allocations, cascade rinsing, water consumption limits, sewer discharge rules vs. hauling, power availability, and turnover requirements across all 8 circuits (C1 through C8) with full compliance to specifications and standards.

**(2) Method**  
- **Document Review & Filtering:** Read all specifications (23 25 16, 23 21 16), standards (UFC 3-230-13 as adopted), site logistics, water/discharge authorizations (SW-01 through SW-04), vendor data, and P&ID/isometric drawings (Rev C current; Rev A superseded drawings discarded). SW-02 and SW-03 (scanned images without text layers) were inspected visually.
- **Hydraulics & Sizing:** Evaluated circuit hold-up volumes, flow velocities against diameter/reynolds requirements, skid head availability, and power checks across MER-1, MER-2, L3-N, L3-S, L3-W, Roof, and Yard locations.
- **Water Management & Discharges:** Cascaded rinse water where permitted. Managed makeup water within daily allocation limits. Separated sewer-compliant discharges from copper-bearing or unhydrotested charges requiring off-site hauling.
- **Chemistry & Turnover:** Implemented valid treatment programs (disqualifying nitrite due to high chloride + sulfate > 800 ppm in makeup), 30% softened water blend for fill, and proper filtration.
- **Deliverables Generation:** Built and verified `flush_plan.csv`, `chemistry_plan.csv`, `acceptance_matrix.csv`, `schedule.csv`, `resources.json`, `constraint_register.csv`, and `MOP.md` (containing design basis, margins, and OSHA hazard communication).

**(3)**(3) Key Numbers**  
- **Total Programme Cost:** 78,760.39 USD  
- **Total Water Volume:** 607,259.4 gal  
- **Total Sewer Discharge Volume:** 344,277.2 gal  
- **Total Hauled Discharge Volume:** 178,473.2 gal  
- **Makespan:** 609.5 hours  
- **Circuit Governing Constraints & Margins:**  
  - **C1:** skid `FS-1200-A`, governing constraint: rinse adequacy, margin: 0.0198  
  - **C2:** skid `FS-1200-A`, governing constraint: rinse adequacy, margin: 0.0198  
  - **C3:** skid `FS-1200-A`, governing constraint: rinse adequacy, margin: 0.0198  
  - **C4:** skid `FS-600-A`, governing constraint: rinse adequacy, margin: 0.0107  
  - **C5:** skid `FS-600-B`, governing constraint: rinse adequacy, margin: 0.0107  
  - **C6:** skid `FS-600-A`, governing constraint: rinse adequacy, margin: 0.0289  
  - **C7:** skid `FS-600-B`, governing constraint: rinse adequacy, margin: 0.0107  
  - **C8:** skid `FS-600-A`, governing constraint: rinse adequacy, margin: 0.0359  

**(4) Compliance with Hard Constraints**  
- **Superseded Documents:** All superseded and cancelled documents (such as M-PID-103 Rev A and M-ISO Rev A) were discarded prior to calculations and omitted from the constraint register.  
- **Physics & Units:** Grader physics conventions (degC/Pa, exact temperature differences, psig = gauge) were rigorously observed.  
- **Schema & Formatting:** All required files (`flush_plan.csv`, `chemistry_plan.csv`, `acceptance_matrix.csv`, `schedule.csv`, `resources.json`, `constraint_register.csv`, `MOP.md`) follow the exact required schema with zero placeholder (`TBD`/`NaN`) cells in numeric columns.  

**(5) Deliverable Location(s)**  
- `/filesystem/final_batch4__mechanical_task5_pcw_flush_mop__blind/output/submission.zip`
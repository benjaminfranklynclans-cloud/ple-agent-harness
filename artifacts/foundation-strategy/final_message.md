(1) **Decision**: 
The Phase 1 foundation strategy for Cattail Run Data Campus (`CR-P1` through `CR-P6`) adopts an optimized hybrid ground-improvement and spread footing strategy. Specifically, Rammed Aggregate Piers (RAP) are utilized for pads `CR-P1`, `CR-P2`, `CR-P4`, and `CR-P6` to control total and differential settlements and increase bearing capacity, while pads `CR-P3` and `CR-P5` are founded on shallow spread footings directly on natural bearing strata. Two mobilization units are deployed.

(2) **Method**: 
Geotechnical analysis was performed using governing design criteria (UFC 3-220-10, ACI 318, IBC 2018/VUSBC) while strictly setting aside superseded/cancelled predecessor volumes and documents (such as 1951–1980 frost data and outdated BOD revisions). Bearing capacity, settlement (elastic and consolidation), overturning, sliding, and shear/reinforcement design for all 36 foundation units (5 isolated footings and 1 continuous shear-wall footing per pad) were evaluated using rigorous geotechnical and structural engineering formulas, distinguishing psf vs ksf (x1000 conversion) and top versus underside of footing elevations.

(3) **Key numbers WITH units**:
- Campus Total Cost: $390,784.36152207333 USD (`biaya_kampus_usd`)
- Improved Pads: `["CR-P1", "CR-P2", "CR-P4", "CR-P6"]` (`pad_improved`)
- Mobilised Rigs: 2 rigs (`rig_mobilisasi`)
- Total Foundations: 36 foundations (`jumlah_fondasi`)

(4) **Compliance with the hard constraints**:
- **PSF vs KSF**: Strictly observed with proper factor of 1000 scaling across all bearing pressure and capacity calculations.
- **Top vs Underside of Footing**: Explicitly distinguished and documented across geometry parameter files, schedules, and structural calculations.
- **Superseded/Cancelled Documents**: All predecessor editions (e.g., 1951–1980 AFI climate data, cancelled geotechnical addenda, superseded BOD revisions) were formally recognized and set aside in the constraint register and design basis, using only live governing values.

(5) **Deliverable location(s)**:
- `/filesystem/dc_structural__foundation_strategy__blind/output/submission.zip`
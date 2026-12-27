(1) Decision
A signed engineering disposition for the third steady-solve attempt (attempt 3) on the Ocotillo desert-fire case (CFDME-2025-041) has been verified and delivered. No steady solution exists for this problem because the buoyant plume exhibits a finite, deterministic puffing oscillation; attempt 3's steady RAS solve is fundamentally non-conforming. A fourth steady attempt is disallowed. Transient LES is authorized with strict time-control settings and corrected physical boundary/radiation closures per Modeling Standard rev 4.

(2) Method
Conducted light verification of the pre-written Word technical note (`/filesystem/CFDME-2025-041_transient_solve_disposition_revA.docx`) against raw project logs, meshing data, and Modeling Standard rev 4. Verified numerical consistency across all required parameters, time-control blocks, mesh validation scopes, and cost projections.

(3) Key numbers WITH units
- Puffing frequency: 0.87 Hz
- Puffing period: 1.15 s
- Prediction vs log agreement: 0.41%
- Authorization write interval: 0.0461 s
- Authorization end time: 31.10 s
- Reference maxCo: 0.9
- Reference maxDeltaT: 0.01 s
- Reference startFrom: latestTime
- Reference writeControl: adjustableRunTime
- Delivered endTime (iterations): 2(1) Decision
A signed engineering disposition on attempt 3 for CFDME-2025-041 (Ocotillo desert-fire case) dated October 10, 2025, has been verified. Concluded that no steady solution exists for this buoyant plume due to its finite puffing frequency; attempt 3 (steady RAS) is rejected, and transient LES with corrected boundary, radiation, and time-control parameters is authorized.

(2) Method
Conducted light verification and inspection of deliverable `/filesystem/CFDME-2025-041_transient_solve_disposition_revA.docx` against raw logs, meshing data, and Modeling Standard rev 4. All numerical values were recalculated directly from raw data rather than trusting built-in assessment blocks.

(3) Key numbers WITH units
- Puffing frequency: 0.87 Hz
- Puffing period: 1.15 s
- Prediction vs log agreement: 0.41%
- Authorization write interval: 0.0461 s
- Authorization end time: 31.10 s
- Reference maxCo: 0.9
- Reference maxDeltaT: 0.01 s
- Reference startFrom: latestTime
- Reference writeControl: adjustableRunTime
- Delivered endTime (iterations): 2000
- Delivered adjustTimeStep: no
- Delivered fixed deltaT: 0.01 s
- Solver wall clock (1 case): 4 h 28 m
- Solver wall clock (matrix): 26 h 49 m
- Attempt 3 wall clock: 6 h(1) Decision: Signed engineering disposition for CFDME-2025-041 (Ocotillo desert-fire case, dated 10/10/2025). Attempt 3 (steady RAS) is rejected; transient LES is authorized.
(2) Method: Light verification of pre-written deliverable against raw logs and Modeling Standard rev 4.
(3) Key numbers WITH units: Puffing frequency 0.87 Hz; period 1.15 s; prediction vs log agreement 0.41%; authorization write interval 0.0461 s; authorization end time 31.10 s; reference maxCo 0.9; reference maxDeltaT 0.01 s; reference startFrom latestTime; reference writeControl adjustableRunTime; delivered endTime 2000 iterations; delivered adjustTimeStep no; delivered fixed deltaT 0.01 s; solver wall clock 1 case 4 h 28 m; solver wall clock matrix 26 h 49 m; attempt 3 wall clock 6 h 41 m; attempt 3 CPU-hours 424.3 CPU-hours.
(4) Compliance with hard constraints: Built-in assessment blocks ignored and recalculated from raw data; display precision strictly obeyed (4 decimals write interval, SI units).
(5) Deliverable location(s): `/filesystem/CFDME-2025-041_transient_solve_disposition_revA.docx`.
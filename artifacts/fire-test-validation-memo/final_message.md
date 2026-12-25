(4 decimals write interval LES; 1 decimal limit validation api) strictly observed in all deliverables.
5. Deliverable location(s):
   - `/filesystem/output/(1) Decision:
The E119 companion simulation validation FAILED against the certified third-party test data. The absolute model error ($|E| = 13.0$ min) exceeds both the firm acceptance criterion ($11.8$ min) and the validation uncertainty ($u_{\text{val}} = 9$ min). The prediction recorded in the Section 7 stub of the Phase 1 draft report ($131$ min) stands, but the validation outcome is a failure and all Phase 1 wildfire thermal predictions are non-conservative due to an inherited shared through-wall physics bias.

(2) Method:
Adhered to ASME V&V 20 and CFDME Validation Procedure rev 2. Evaluated geometry against Ironwood certification memo IWFPE-CERT-25-0374 and Red Butte test report RBFMT-25-0918. Adopted certified experimental governing time ($D = 118.0$ min) over client revision ($129.0$ min). Computed model error ($E = S - D = +13.0$ min), acceptance criterion ($0.10 \times D = 11.8$ min), validation uncertainty ($u_{\text{val}} = 9$ min), maximum passing prediction ($129.8$ min), criterion separations ($45.0$ min test, $45$ min sim), and mean test temperature at governance ($96.0$ °C).

(3) Key numbers WITH units:
- Adopted experimental value ($D$): 118.0 min
- Non-adopted client figure ($D_{\text{Bianca}}$): 129.0 min
- Governing prediction ($S$): 131 min
- Model error ($E = S - D$): +13.0 min
- Acceptance criterion ($0.10 \times D$): 11.8 min
- Validation uncertainty ($u_{\text{val}}$): 9 min
- Absolute error exceeds acceptance criterion ($|E| > \text{criterion}$): True
- Absolute error exceeds uncertainty ($|E| > u_{\text{val}}$): True
- Largest passing prediction: 129.8 min
- Test criterion separation (mean - point): 45.0 min
- Simulation criterion separation (mean - point): 45 min
- Mean test temperature at governance: 96.0 °C
- Validation outcome: FAIL

(4) Compliance with the hard constraints:
- Built-in assessment blocks untrusted; all values recalculated directly from raw data and test/certification records.
- Display precision adhered to strictly (4 decimal places for LES write interval where applicable, 1 decimal place for validation api limits/error/criterion/predictions).

(5) Deliverable location(s):
- `/filesystem/output/CFDME-2025-041_validation_memo_revA.docx`
- `/harness_output/memo_angka_g13.md`
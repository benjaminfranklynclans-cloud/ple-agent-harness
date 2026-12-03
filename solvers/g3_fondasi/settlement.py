"""Settlement elastis berlapis + settlement fondasi di atas pier agregat (RAP).

Meniru grader foundation-strategy (fdn_model) secara literal:
- distribusi tegangan pendekatan 2:1 di bawah footing persegi (UFC 3-220-20 §5-4);
- kompresi elastis berlapis s = Sigma dq H / E (FHWA GEC 13 Eq. 5-14), irisan
  0,25 ft, kedalaman pengaruh maks(4B, 40 ft) di bawah permukaan dukung (RFI-019);
- pier agregat: tegangan puncak pier Eq. 5-12, settlement zona diperkuat
  s_uz = q_g/k_g (Eq. 5-13, konversi ksf -> psi -> inci lewat pci), zona bawah
  tetap kompresi elastis berlapis dari dasar zona perlakuan.
Satuan: q ksf, panjang ft, settlement INCI.
"""
from __future__ import annotations

DZ = 0.25                   # tebal irisan integral, ft (grader)


def dsigma(q_net, B, L, z):
    """Kenaikan tegangan pada kedalaman z di bawah dasar footing (2:1), ksf."""
    return q_net * (B * L) / ((B + z) * (L + z))


def z_max_for(B):
    """Kedalaman pengaruh integral: 4B, tidak kurang dari 40 ft."""
    return max(4.0 * B, 40.0)


def settle_kernel(B, L, Df, strata):
    """Jumlah sufiks (dsigma/q_net) dz / E per irisan; settlement(z) = q_net*sufiks."""
    from .bearing import stratum_at  # hindari duplikasi logika lapisan
    n = int(z_max_for(B) / DZ)
    contrib = []
    for j in range(n):
        zc = (j + 0.5) * DZ
        lay = stratum_at(strata, Df + zc)
        contrib.append((B * L) / ((B + zc) * (L + zc)) * DZ / lay["es_ksf"] * 12.0)
    suf = [0.0] * (n + 1)
    for j in range(n - 1, -1, -1):
        suf[j] = suf[j + 1] + contrib[j]
    return suf


def settlement_unimproved(q_net, B, L, Df, strata, z_start=0.0):
    """Settlement elastis berlapis (inci) mulai kedalaman z_start di bawah dasar."""
    suf = settle_kernel(B, L, Df, strata)
    j = min(len(suf) - 1, int(round(z_start / DZ)))
    return q_net * suf[j]


def rap_top_of_pier_stress(q_net, ns, ra):
    """Tegangan puncak pier q_g (ksf) — FHWA GEC 13 Eq. 5-12."""
    return q_net * ns / (ns * ra - ra + 1.0)


def settlement_improved(q_net, B, L, Df, strata, ns, ra, kg_pci, treat_ft):
    """(s_total, q_g ksf, s_uz, s_lz) dalam inci — GEC 13 Eq. 5-11/5-13/5-14.

    Jebakan satuan: q_g ksf -> psi harus x1000/144 sebelum dibagi kg (pci);
    di sinilah kesalahan x1000 psf/ksf paling sering bersembunyi.
    """
    qg = rap_top_of_pier_stress(q_net, ns, ra)
    s_uz = (qg * 1000.0 / 144.0) / kg_pci
    s_lz = settlement_unimproved(q_net, B, L, Df, strata, z_start=treat_ft)
    return s_uz + s_lz, qg, s_uz, s_lz

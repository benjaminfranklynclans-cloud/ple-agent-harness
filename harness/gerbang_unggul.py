"""Gerbang unggul lawan model frontier berbayar (tambang 13 Des 2026).

Teknik yang dipasang (bukti literatur + skills.sh, diadaptasi):
1. Eskalasi hanya saat verifikator deterministik gagal (FrugalGPT tanpa
   penilai terpelajar: penilainya cek solver kita sendiri, gratis & pasti).
2. Buku besar kendala di luar konteks + pinning + margin + uji perturbasi
   (kendala keras gagal = skor tugas mentok 0,4p; jangan mepet ambang,
   jawaban wajib berubah saat masukan diubah -> anti hardcode/karangan).
3. Pagu token keluaran penerjemah (keluaran Neon 5x harga masukan).
4. Ledger biaya immutable + cek over_budget SEBELUM panggilan + retry
   sempit hanya error transien maks 3x backoff 2^n (cost-aware-llm-pipeline,
   affaan-m/ecc MIT, 13.831 installs, diadaptasi tanpa kredensial).
5. Prefiks stabil: volatil (timestamp/id) dilarang di prefiks; prefiks
   <1.024 token = cache provider kemungkinan tidak menyala (peringatan,
   bukan padding membabi buta).
6. Preflight cap-0,4: kelengkapan register vs syarat keras + sitasi
   dokumen superseded -> estimasi p/h + vonis tolak sebelum kirim.
7. Kerangka memo generik fail-closed untuk keluarga tak dikenal:
   indeks bukti bersitasi + determinasi tidak-konklusif bersitasi
   ketiadaan; deliverable selalu lahir walau model gagal.
8. Ledger token per tugas (masuk/cache/keluar) untuk grafik skor-vs-biaya.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field, replace

# --- angka baku (terkunci di skill rekayasa_harness_agen) ---
MAKS_RETRY_TRANSIEN = 3
PAGU_TOKEN_KELUARAN_PENERJEMAH = 1024
AMBANG_CACHE_PREFIX_TOKEN = 1024
PLAFON_PREFIX_TOKEN = 1000
MARGIN_KENDALA_MIN = 0.02  # 2% dari batas: jangan mepet ambang
AMBANG_REGISTER_RECALL = 0.90


# 1 --- eskalasi berbasis kegagalan verifikator ---
@dataclass(frozen=True)
class VonisEskalasi:
    eskalasi: bool
    sebab: str


def putuskan_eskalasi(*, solver_gagal: bool = False,
                      cek_silang_beda: bool = False,
                      cermin_rubrik_tolak: bool = False,
                      determinasi_tidak_konklusif: bool = False) -> VonisEskalasi:
    """Model mahal hanya dipanggil bila verifikator deterministik gagal."""
    if solver_gagal:
        return VonisEskalasi(True, "solver gagal/tidak konvergen")
    if cek_silang_beda:
        return VonisEskalasi(True, "cek silang 2-3 cara berbeda hasil")
    if cermin_rubrik_tolak:
        return VonisEskalasi(True, "gerbang cermin rubrik menolak deliverable")
    if determinasi_tidak_konklusif:
        return VonisEskalasi(True, "determinasi tidak-konklusif: butuh penalaran model")
    return VonisEskalasi(False, "verifikator lulus: jalur murah cukup")


# 2 --- buku besar kendala + margin + perturbasi ---
@dataclass(frozen=True)
class Kendala:
    nama: str
    nilai: float
    batas: float
    arah: str  # "<=" atau ">="


def cek_kendala(daftar: list[Kendala]) -> list[str]:
    """Kembalikan pelanggaran: gagal keras ATAU lulus tapi mepet ambang."""
    masalah = []
    for k in daftar:
        if k.arah == "<=":
            if k.nilai > k.batas:
                masalah.append(f"{k.nama}: {k.nilai} > batas {k.batas} (GAGAL KERAS)")
            elif k.batas and k.nilai > k.batas * (1 - MARGIN_KENDALA_MIN):
                masalah.append(f"{k.nama}: lulus tapi margin <2% dari batas {k.batas}")
        elif k.arah == ">=":
            if k.nilai < k.batas:
                masalah.append(f"{k.nama}: {k.nilai} < batas {k.batas} (GAGAL KERAS)")
            elif k.batas and k.nilai < k.batas * (1 + MARGIN_KENDALA_MIN):
                masalah.append(f"{k.nama}: lulus tapi margin <2% dari batas {k.batas}")
        else:
            masalah.append(f"{k.nama}: arah tidak dikenal {k.arah!r}")
    return masalah


def pin_kendala(daftar: list[Kendala]) -> str:
    """Pinning: kendala ditempel ulang ringkas di tiap panggilan eskalasi."""
    isi = "; ".join(f"{k.nama}{k.arah}{k.batas}" for k in daftar)
    return f"KENDALA KERAS (wajib dipenuhi semua): {isi}"


def uji_perturbasi(jawaban_awal: float, jawaban_terperturbasi: float,
                   *, toleransi: float = 1e-9) -> bool:
    """True = sehat (jawaban berubah saat masukan diubah)."""
    return abs(jawaban_awal - jawaban_terperturbasi) > toleransi


# 3 --- pagu token keluaran ---
def potong_keluaran(teks: str, pagu_token: int = PAGU_TOKEN_KELUARAN_PENERJEMAH) -> tuple[str, bool]:
    """Perkiraan token ~4 karakter; kembalikan (teks, terpotong?)."""
    batas_karakter = pagu_token * 4
    if len(teks) <= batas_karakter:
        return teks, False
    return teks[:batas_karakter], True


# 4 --- ledger biaya immutable + retry sempit ---
@dataclass(frozen=True)
class LedgerBiaya:
    pagu_usd: float
    terpakai_usd: float = 0.0
    panggilan: int = 0

    def over_budget(self, estimasi_usd: float) -> bool:
        return self.terpakai_usd + estimasi_usd > self.pagu_usd

    def catat(self, biaya_usd: float) -> "LedgerBiaya":
        return replace(self, terpakai_usd=self.terpakai_usd + biaya_usd,
                       panggilan=self.panggilan + 1)


_TRANSIEN = ("timeout", "timed out", "connection", "rate limit", "429",
             "500", "502", "503", "overloaded")


def boleh_retry(pesan_error: str, percobaan_ke: int) -> tuple[bool, float]:
    """Hanya error transien, maks 3x, backoff 2^n detik. Auth/bad-request: tidak."""
    if percobaan_ke >= MAKS_RETRY_TRANSIEN:
        return False, 0.0
    rendah = pesan_error.lower()
    if any(k in rendah for k in ("401", "403", "400", "auth", "invalid")):
        return False, 0.0
    if any(k in rendah for k in _TRANSIEN):
        return True, float(2 ** percobaan_ke)
    return False, 0.0


# 5 --- prefiks stabil ---
_VOLATIL = re.compile(r"\b\d{4}-\d{2}-\d{2}([T ]\d{2}:\d{2})?\b|\b[0-9a-f]{8}-[0-9a-f]{4}-", re.I)


def cek_prefiks(prefiks: str) -> list[str]:
    masalah = []
    if _VOLATIL.search(prefiks):
        masalah.append("prefiks memuat volatil (tanggal/id): cache tidak akan kena, pindahkan ke akhir")
    token = max(1, len(prefiks) // 4)
    if token > PLAFON_PREFIX_TOKEN:
        masalah.append(f"prefiks ~{token} token > plafon {PLAFON_PREFIX_TOKEN}")
    if token < AMBANG_CACHE_PREFIX_TOKEN:
        masalah.append(f"prefiks ~{token} token < ambang cache {AMBANG_CACHE_PREFIX_TOKEN}: "
                       "cache provider kemungkinan tidak menyala (jangan padding sebelum rumus biaya sponsor terverifikasi)")
    return masalah


# 6 --- preflight cap-0,4 ---
@dataclass
class HasilPreflight:
    p_estimasi: float
    h_lulus: bool
    masalah: list[str] = field(default_factory=list)

    @property
    def skor_maks(self) -> float:
        return 0.4 * self.p_estimasi + (0.6 if self.h_lulus else 0.0)

    @property
    def tolak(self) -> bool:
        return bool(self.masalah)


def preflight_cap04(*, syarat_keras: list[str], register: list[str],
                    sitasi: list[str], dokumen_superseded: list[str]) -> HasilPreflight:
    masalah = []
    terdaftar = set(register)
    hilang = [s for s in syarat_keras if s not in terdaftar]
    recall = 1.0 - (len(hilang) / len(syarat_keras)) if syarat_keras else 1.0
    if hilang:
        masalah.append(f"register kurang {len(hilang)}/{len(syarat_keras)} syarat keras: {hilang[:5]}")
    if recall < AMBANG_REGISTER_RECALL:
        masalah.append(f"recall register {recall:.2f} < {AMBANG_REGISTER_RECALL}: keluarga register gugur")
    buruk = [s for s in sitasi if s in set(dokumen_superseded)]
    if buruk:
        masalah.append(f"sitasi dokumen superseded: {buruk} (keluarga register gugur)")
    h = not hilang and not buruk
    return HasilPreflight(p_estimasi=recall, h_lulus=h, masalah=masalah)


# 7 --- kerangka memo generik fail-closed ---
def kerangka_memo_generik(judul: str, bukti: list[tuple[str, str]],
                          determinasi: list[tuple[str, str]]) -> str:
    """Deliverable selalu lahir: indeks bukti bersitasi + determinasi;
    yang belum bisa diputuskan dinyatakan tidak-konklusif bersitasi
    ketiadaan, bukan dikarang."""
    baris = [f"# {judul}", "", "## Indeks bukti"]
    if bukti:
        baris += [f"- {nama}: {sitasi}" for nama, sitasi in bukti]
    else:
        baris.append("- Tidak ada bukti terekstrak dari rekaman tugas.")
    baris += ["", "## Determinasi"]
    if determinasi:
        baris += [f"- {kriteria}: {vonis}" for kriteria, vonis in determinasi]
    else:
        baris.append("- TIDAK-KONKLUSIF: rekaman tidak memuat data penentu; "
                     "angka ambang dunia nyata tidak diimpor.")
    return "\n".join(baris) + "\n"


# 8 --- ledger token per tugas ---
@dataclass
class LedgerToken:
    per_tugas: dict[str, dict[str, int]] = field(default_factory=dict)

    def catat(self, tugas: str, masuk: int, cache: int, keluar: int) -> None:
        d = self.per_tugas.setdefault(tugas, {"masuk": 0, "cache": 0, "keluar": 0})
        d["masuk"] += masuk
        d["cache"] += cache
        d["keluar"] += keluar

    def persen_cache(self, tugas: str) -> float:
        d = self.per_tugas.get(tugas)
        if not d or not d["masuk"]:
            return 0.0
        return d["cache"] / d["masuk"]

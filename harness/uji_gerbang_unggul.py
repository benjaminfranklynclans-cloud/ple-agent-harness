"""Uji otomatis gerbang_unggul: gagal tanpanya, lulus dengannya."""
import sys, pathlib
sys.path.insert(0, str(pathlib.Path(__file__).parent))
from gerbang_unggul import *

n = 0
def cek(kondisi, pesan):
    global n
    assert kondisi, pesan
    n += 1

# 1 eskalasi: bersih tidak eskalasi, rusak wajib eskalasi
cek(not putuskan_eskalasi().eskalasi, "bersih jangan eskalasi")
cek(putuskan_eskalasi(solver_gagal=True).eskalasi, "solver gagal wajib eskalasi")
cek(putuskan_eskalasi(cek_silang_beda=True).eskalasi, "cek silang beda wajib eskalasi")
cek(putuskan_eskalasi(cermin_rubrik_tolak=True).eskalasi, "cermin tolak wajib eskalasi")

# 2 kendala: gagal keras + mepet + pinning + perturbasi
cek(cek_kendala([Kendala("arus", 120, 100, "<=")]), "gagal keras terdeteksi")
cek(cek_kendala([Kendala("arus", 99, 100, "<=")]), "mepet margin terdeteksi")
cek(not cek_kendala([Kendala("arus", 90, 100, "<=")]), "aman lolos")
cek("arus<=100" in pin_kendala([Kendala("arus", 90, 100, "<=")]), "pinning memuat kendala")
cek(uji_perturbasi(100.0, 110.0), "jawaban berubah = sehat")
cek(not uji_perturbasi(100.0, 100.0), "jawaban diam = hardcode terdeteksi")

# 3 pagu keluaran
t, potong = potong_keluaran("x" * 10000)
cek(potong and len(t) == 4096, "keluaran dipotong di pagu")
cek(not potong_keluaran("pendek")[1], "pendek tidak dipotong")

# 4 ledger biaya immutable + retry sempit
led = LedgerBiaya(pagu_usd=1.0)
cek(led.over_budget(1.5), "over budget sebelum panggilan")
led2 = led.catat(0.4)
cek(led.terpakai_usd == 0.0 and led2.terpakai_usd == 0.4, "ledger immutable")
cek(boleh_retry("503 overloaded", 0) == (True, 1.0), "transien retry backoff 2^0")
cek(boleh_retry("rate limit 429", 2) == (True, 4.0), "backoff 2^2")
cek(not boleh_retry("503", 3)[0], "maks 3 retry")
cek(not boleh_retry("401 auth invalid", 0)[0], "auth tidak retry")

# 5 prefiks stabil
cek(any("volatil" in m for m in cek_prefiks("Instruksi 2026-12-13 tetap")), "volatil ditolak")
cek(any("ambang cache" in m for m in cek_prefiks("instruksi pendek")), "peringatan ambang cache")

# 6 preflight cap-0,4
h = preflight_cap04(syarat_keras=["a", "b"], register=["a", "b"],
                    sitasi=["doc1"], dokumen_superseded=["doc0"])
cek(h.h_lulus and not h.tolak and abs(h.skor_maks - 1.0) < 1e-9, "preflight bersih skor maks 1")
h2 = preflight_cap04(syarat_keras=["a", "b"], register=["a"],
                     sitasi=["doc0"], dokumen_superseded=["doc0"])
cek(h2.tolak and not h2.h_lulus and h2.skor_maks <= 0.4, "cap 0,4 terdeteksi sebelum kirim")

# 7 kerangka memo fail-closed selalu lahir
memo = kerangka_memo_generik("Memo X", [], [])
cek("TIDAK-KONKLUSIF" in memo and "Indeks bukti" in memo, "kerangka lahir walau bukti kosong")
memo2 = kerangka_memo_generik("Memo Y", [("surat", "hal.2")], [("kriteria A", "lolos")])
cek("hal.2" in memo2 and "lolos" in memo2, "bukti+determinasi masuk")

# 8 ledger token
lt = LedgerToken()
lt.catat("t1", 1000, 800, 100)
cek(abs(lt.persen_cache("t1") - 0.8) < 1e-9, "persen cache terhitung")

print(f"uji_gerbang_unggul: {n}/{n} LULUS")

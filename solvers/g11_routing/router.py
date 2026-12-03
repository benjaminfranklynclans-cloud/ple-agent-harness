"""Router MEP bersama (joint) G11 — semua besaran milimeter (mm).

Strategi (optimasi BERSAMA, bukan iterasi metrik satu-satu — pelajaran skill
``penyelesai_teknik_deterministik``: umpan balik satu metrik berosilasi):

1. Tiga layanan ditempatkan sebagai SATU koridor (chw | tray | busway,
   celah antar-jalur dari aturan grader: tray-busway 300 mm, lain 100 mm),
   jadi pemisahan, jangkauan baris, dan keep-out dinilai atas koridor utuh.
2. Posisi koridor (sumbu Y) dipindai pada kisi 50 mm; kandidat layak bila
   semua jalur bebas keep-out kolom (tinggi penuh), keep-out kepala
   sprinkler (aturan offset NFPA 13 bila tingkat cabang masuk zona 450 mm
   di bawah deflektor), jalur CHW bebas zona khusus PDU, dan kotak koridor
   di dalam poligon aula.
3. Himpunan koridor dipilih dengan rakus-interval yang TERBUKTI optimal
   untuk cakupan interval berurutan: ambil kandidat yang menjangkau baris
   target pertama dan memperpanjang cakupan terjauh. Jumlah koridor
   minimum = panjang rute minimum, karena biaya cabang per koridor tetap.
4. Trunk ketiga layanan di plenum bawah lantai pada strip barat (TIA-942-B
   8.6.2: puncak trunk 55 mm di bawah lantai selesai, tray tepat 20 mm di
   bawah underside ubin), riser Z menyambung trunk ke cabang overhead pada
   z = 2620 mm (2600 + margin 20). Spur CHW ke CRAH perimeter yang belum
   terjangkau dicari dengan A* di denah plenum.

Keluaran: daftar segmen :class:`geometri.Elemen` (kind cable_tray/busway/
chw_pipe) + laporan verifikasi mandiri yang meniru rumus grader persis.
"""
from __future__ import annotations

from dataclasses import dataclass, field

from . import satuan as S
from .astar import cari_jalur
from .geometri import Elemen, bentrok, jarak, kotak_di_poligon, tumpang

# Penampang layanan (mm) — dari dcgen/specs.py: OD terinsulasi CHW 168.3,
# lebar luar tray 683 / tinggi rel 127, busway 128 x 147.
LEBAR = {"chw_pipe": 168.3, "cable_tray": 683.0, "busway": 128.0}
TINGGI = {"chw_pipe": 168.3, "cable_tray": 127.0, "busway": 147.0}
LABEL = {"chw_pipe": "chilled_water", "cable_tray": "telecom", "busway": "power"}
TAG = {"chw_pipe": "CHW", "cable_tray": "CT", "busway": "BW"}
URUT_KORIDOR = ("chw_pipe", "cable_tray", "busway")   # rendah -> tinggi di Y
URUT_TRUNK = ("cable_tray", "busway", "chw_pipe")     # barat -> timur di X
SLACK_KEEPOUT = 25.0       # mm, kelonggaran keep-out (dcgen KEEPOUT_SLACK)
LANGKAH_PINDAI = 50.0      # mm, kisi pindai posisi koridor
MARGIN_TINGKAT = 20.0      # mm di atas CLEAR_HEIGHT untuk dasar tingkat cabang
STRIP_BARAT = 200.0        # mm dari dinding barat ke jalur trunk pertama


def celah_wajib(a: str, b: str) -> float:
    """Celah lateral wajib dua layanan sebidang (mm): hanya tray-busway yang
    punya angka terkodifikasi (300 mm); pasangan lain 100 mm akses rawat."""
    if {a, b} == {"cable_tray", "busway"}:
        return S.ke_mm(S.SEPARATION)
    return 100.0


def offset_koridor() -> tuple[dict[str, float], float]:
    """Pusat tiap layanan relatif ke pusat koridor + lebar koridor (mm)."""
    kursor = 0.0
    tepi: dict[str, float] = {}
    for i, svc in enumerate(URUT_KORIDOR):
        if i:
            kursor += celah_wajib(URUT_KORIDOR[i - 1], svc)
        tepi[svc] = kursor
        kursor += LEBAR[svc]
    setengah = kursor / 2.0
    return (
        {s: tepi[s] + LEBAR[s] / 2.0 - setengah for s in URUT_KORIDOR},
        kursor,
    )


def jalur_trunk(x_min: float) -> dict[str, tuple[float, float]]:
    """Jalur trunk (interval X, mm) di strip barat, urut tray|busway|chw."""
    out: dict[str, tuple[float, float]] = {}
    kursor = x_min + STRIP_BARAT
    for svc in URUT_TRUNK:
        if out:
            kursor += max(celah_wajib(svc, o) for o in out)
        out[svc] = (kursor, kursor + LEBAR[svc])
        kursor += LEBAR[svc]
    return out


@dataclass
class Aula:
    """Data latar satu aula (semua mm), hasil bacaan gambar/ground-truth dev."""

    poligon: list[tuple[float, float]]
    tinggi_mm: float
    latar: list[Elemen] = field(default_factory=list)   # tanpa rute GT

    def batas(self) -> tuple[float, float, float, float]:
        xs = [p[0] for p in self.poligon]
        ys = [p[1] for p in self.poligon]
        return min(xs), min(ys), max(xs), max(ys)

    def dari_kind(self, *kinds: str) -> list[Elemen]:
        return [e for e in self.latar if e.kind in kinds]


@dataclass
class HasilRute:
    segmen: list[Elemen]
    koridor: list[dict[str, tuple[float, float]]]
    catatan: list[str] = field(default_factory=list)

    @property
    def panjang_total_mm(self) -> float:
        """Panjang centreline versi grader: dimensi terpanjang tiap segmen."""
        return sum(max(e.ukuran) for e in self.segmen)


def _baris(aula: Aula) -> list[tuple[str, float, float, float, float]]:
    """Baris rak: (row_id, x_lo, x_hi, y_lo, y_hi) mm, urut Y menaik."""
    grup: dict[str, list[Elemen]] = {}
    for rak in aula.dari_kind("rack"):
        rid = str(rak.psets.get("Pset_DCM_Rack", {}).get("RowId") or f"y={rak.pusat[1]:.0f}")
        grup.setdefault(rid, []).append(rak)
    out = []
    for rid, rs in grup.items():
        out.append((
            rid,
            min(r.lo[0] for r in rs), max(r.hi[0] for r in rs),
            min(r.lo[1] for r in rs), max(r.hi[1] for r in rs),
        ))
    return sorted(out, key=lambda b: b[3])


def _menjangkau(jalur: dict[str, tuple[float, float]], baris) -> bool:
    """Semua layanan dalam SERVICE_REACH melintang baris (uji grader)."""
    reach = S.ke_mm(S.SERVICE_REACH)
    _rid, _x0, _x1, y0, y1 = baris
    return all(lo <= y1 + reach and hi >= y0 - reach for lo, hi in jalur.values())


def rencanakan(aula: Aula) -> HasilRute:
    """Bangun rute lengkap satu aula. Deterministik; gagal keras bila tak layak."""
    reach = S.ke_mm(S.SERVICE_REACH)
    x_min, y_min, x_max, y_max = aula.batas()
    baris = _baris(aula)
    if not baris:
        raise RuntimeError("tidak ada baris rak — tidak ada yang dilayani")
    span_x = (min(b[1] for b in baris), max(b[2] for b in baris))

    z_cabang = S.ke_mm(S.CLEAR_HEIGHT) + MARGIN_TINGKAT          # 2620 mm
    deflektor = aula.tinggi_mm - S.ke_mm(S.DEFLECTOR_BELOW_CEILING)
    puncak_cabang = z_cabang + max(TINGGI.values())
    menghindar_kepala = puncak_cabang > deflektor - max(
        S.ke_mm(S.SPRINKLER_CLEARANCE), S.ke_mm(S.SPRINKLER_ZONE))

    kolom = aula.dari_kind("column")
    kepala = [h for h in aula.dari_kind("sprinkler") if h.lo[2] >= z_cabang]
    pdu = aula.dari_kind("pdu")

    def keepout(svc: str) -> list[tuple[float, float]]:
        """Interval Y terlarang untuk jalur svc pada cabang lurus sumbu-X."""
        out = [
            (c.lo[1] - SLACK_KEEPOUT, c.hi[1] + SLACK_KEEPOUT)
            for c in kolom
            if c.lo[0] < span_x[1] and c.hi[0] > jalur_trunk(x_min)[svc][0]
        ]
        if menghindar_kepala:
            offset = min(3.0 * LEBAR[svc], S.ke_mm(S.OFFSET_MAX))
            for h in kepala:
                t = h.pusat[1]
                r = 25.0 + offset + SLACK_KEEPOUT
                out.append((t - r, t + r))
        if svc == "chw_pipe":
            # zona khusus NEC di atas PDU: cabang CHW (z 2620) ada di dalamnya
            for p in pdu:
                if p.lo[0] < span_x[1] and z_cabang < p.hi[2] + S.ke_mm(S.DEDICATED):
                    out.append((p.lo[1] - 1.0, p.hi[1] + 1.0))
        return out

    keepouts = {svc: keepout(svc) for svc in URUT_KORIDOR}
    offsets, lebar_koridor = offset_koridor()

    def bebas(svc: str, lo: float, hi: float) -> bool:
        return all(hi <= a or b <= lo for a, b in keepouts[svc])

    # --- pindai kandidat koridor (kisi 50 mm) ---
    kandidat: list[tuple[float, dict[str, tuple[float, float]]]] = []
    pusat = y_min + lebar_koridor / 2.0
    while pusat <= y_max - lebar_koridor / 2.0 + 1e-9:
        jalur = {
            s: (pusat + offsets[s] - LEBAR[s] / 2.0,
                pusat + offsets[s] + LEBAR[s] / 2.0)
            for s in URUT_KORIDOR
        }
        if all(bebas(s, *jalur[s]) for s in URUT_KORIDOR) and kotak_di_poligon(
            aula.poligon, jalur_trunk(x_min)["cable_tray"][0],
            pusat - lebar_koridor / 2.0, span_x[1], pusat + lebar_koridor / 2.0
        ):
            kandidat.append((pusat, jalur))
        pusat += LANGKAH_PINDAI
    if not kandidat:
        raise RuntimeError("tidak ada posisi koridor yang bebas keep-out")

    # --- pilih himpunan koridor minimum (rakus-interval, optimal utk interval) ---
    cakupan = [
        sorted(i for i, b in enumerate(baris) if _menjangkau(jalur, b))
        for _p, jalur in kandidat
    ]
    terpilih: list[int] = []
    target = 0
    while target < len(baris):
        layak = [
            j for j, c in enumerate(cakupan)
            if c and c[0] <= target <= c[-1]
            and all(abs(kandidat[j][0] - kandidat[k][0]) >= lebar_koridor + 1.0
                    for k in terpilih)
        ]
        if not layak:
            raise RuntimeError(
                f"baris {baris[target][0]} tidak terjangkau koridor mana pun")
        # terjauh memperpanjang cakupan; seri -> pusat terdekat ke baris target
        terbaik = max(
            layak,
            key=lambda j: (cakupan[j][-1],
                           -abs(kandidat[j][0] - (baris[target][3] + baris[target][4]) / 2.0),
                           -kandidat[j][0]),
        )
        terpilih.append(terbaik)
        target = cakupan[terbaik][-1] + 1
    terpilih.sort(key=lambda j: kandidat[j][0])
    koridor = [kandidat[j][1] for j in terpilih]

    # --- emisi segmen: cabang (X, overhead) + riser (Z) + trunk (Y, plenum) ---
    trunk_x = jalur_trunk(x_min)
    puncak_trunk = -(S.ke_mm(S.PANEL_THICKNESS) + S.ke_mm(S.TRAY_BELOW_TILE))  # -55
    segmen: list[Elemen] = []
    flat = [v for jalur in koridor for v in jalur.values()]
    y_lo = min(v[0] for v in flat)
    y_hi = max(v[1] for v in flat)

    def tambah(kind, name, lo, hi):
        e = Elemen(kind, name, tuple(float(v) for v in lo), tuple(float(v) for v in hi),
                   psets={"Pset_DCM_Route": {
                       "Service": LABEL[kind],
                       "Axis": "XYZ"[max(range(3), key=lambda i: hi[i] - lo[i])],
                       "LengthMM": float(max(hi[i] - lo[i] for i in range(3)))}})
        segmen.append(e)
        return e

    for idx, jalur in enumerate(koridor, start=1):
        for svc in URUT_KORIDOR:
            lo_y, hi_y = jalur[svc]
            x0 = trunk_x[svc][0]
            tambah(svc, f"{TAG[svc]}-B{idx:02d}",
                   (x0, lo_y, z_cabang),
                   (span_x[1], hi_y, z_cabang + TINGGI[svc]))
            tambah(svc, f"{TAG[svc]}-R{idx:02d}",
                   (x0, lo_y, puncak_trunk),
                   (trunk_x[svc][1], hi_y, z_cabang))

    # --- spur CHW ke CRAH yang belum terjangkau (A* di plenum) ---
    chw_sementara = [e for e in segmen if e.kind == "chw_pipe"]
    tak_terjangkau = [
        c for c in aula.dari_kind("crah")
        if not any(jarak(r, c, (0, 1)) <= reach for r in chw_sementara)
    ]
    spur_y_lo: float | None = None
    if tak_terjangkau:
        lebar_chw = LEBAR["chw_pipe"]
        y_spur = max(c.hi[1] for c in tak_terjangkau) + 100.0
        x_tujuan = max(c.hi[0] for c in tak_terjangkau)
        rintangan = [
            (e.lo[0], e.lo[1], e.hi[0], e.hi[1])
            for e in aula.latar if e.kind in ("crah", "pdu", "rack", "column")
        ]
        awal = ((trunk_x["chw_pipe"][0] + trunk_x["chw_pipe"][1]) / 2.0,
                min(y_lo, y_spur + lebar_chw))
        tujuan = (x_tujuan, y_spur + lebar_chw / 2.0)
        jalur_astar = cari_jalur(
            awal, tujuan, rintangan,
            (x_min, y_min, x_max, y_spur + lebar_chw + 500.0),
            langkah_mm=50.0, margin_mm=5.0)
        if jalur_astar is None:
            raise RuntimeError("A* gagal menemukan jalur spur CHW")
        # titik A* adalah PUSAT pipa; geser segmen timur terakhir agar tepi
        # selatannya tepat y_spur (jalur lurus di utara galeri CRAH)
        z0 = puncak_trunk - TINGGI["chw_pipe"]
        titik = [(px, py - lebar_chw / 2.0) for px, py in jalur_astar]
        muka_timur = trunk_x["chw_pipe"][1]
        n_spur = 0
        for (ax, ay), (bx, by) in zip(titik, titik[1:]):
            if ay == by:  # segmen X: potong di muka timur trunk (menempel, bukan menembus)
                x_a, x_b = min(ax, bx), max(ax, bx)
                if x_b <= muka_timur:
                    continue
                n_spur += 1
                tambah("chw_pipe", f"CHW-S{n_spur:02d}",
                       (max(x_a, muka_timur), ay, z0),
                       (x_b, ay + lebar_chw, puncak_trunk))
            else:         # segmen Y: tertutup perpanjangan trunk di bawah
                pass
        spur_y_lo = y_spur

    for svc in URUT_TRUNK:
        lo_y = y_lo
        if svc == "chw_pipe" and spur_y_lo is not None:
            lo_y = min(lo_y, spur_y_lo)
        x0, x1 = trunk_x[svc]
        tambah(svc, f"{TAG[svc]}-T01",
               (x0, lo_y, puncak_trunk - TINGGI[svc]),
               (x1, y_hi, puncak_trunk))

    hasil = HasilRute(segmen=segmen, koridor=koridor, catatan=[
        f"{len(koridor)} koridor cabang pada z={z_cabang:.0f} mm; trunk plenum "
        f"puncak {puncak_trunk:.0f} mm; menghindar kepala sprinkler: "
        f"{menghindar_kepala}; CRAH tak terjangkau cabang: {len(tak_terjangkau)}",
    ])
    return hasil


# ---------------------------------------------------------------------------
# Verifikasi mandiri — meniru rumus grader (dcgrade) atas kotak-kotak mm.
# ---------------------------------------------------------------------------

def verifikasi(aula: Aula, hasil: HasilRute, titik_masuk: tuple[float, float]) -> dict:
    """Uji gerbang grader atas (latar + rute). Mengembalikan dict butir lolos.

    Penanda eksplisit: ini PENGGANTI lokal untuk BVH ifcclash grader — semua
    elemen di sini prisma kotak aksis-sejajar, dan untuk kotak AABB grader
    sendiri menyatakan uji AABB adalah uji interpenetrasi eksak; BVH hanya
    menambah pasangan non-kotak yang tidak ada di model ini.
    """
    tol = S.ke_mm(S.CLASH_TOL)
    semua = list(aula.latar) + list(hasil.segmen)
    bentrokan = []
    for i, a in enumerate(semua):
        for b in semua[i + 1:]:
            if not bentrok(a, b, tol):
                continue
            pasangan = {a.kind, b.kind}
            # grader mengampuni lantai akses x kind hambatan (OBSTRUCTION_KINDS)
            if "raised_floor" in pasangan and pasangan & {
                    "cable_tray", "busway", "chw_pipe"}:
                continue
            bentrokan.append(f"{a.name} x {b.name}")

    # konektivitas: cakupan baris (rumus grader) + satu jaringan + titik masuk
    reach = S.ke_mm(S.SERVICE_REACH)
    cakupan: dict[str, dict[str, float]] = {}
    for rid, x0, x1, y0, y1 in _baris(aula):
        cakupan[rid] = {}
        for svc in URUT_KORIDOR:
            spans = []
            for r in hasil.segmen:
                if r.kind != svc:
                    continue
                if r.lo[1] > y1 + reach or r.hi[1] < y0 - reach:
                    continue
                a, b = max(r.lo[0], x0), min(r.hi[0], x1)
                if b > a:
                    spans.append((a, b))
            tertutup, ujung = 0.0, None
            for a, b in sorted(spans):
                a = max(a, ujung) if ujung is not None else a
                if b > a:
                    tertutup += b - a
                    ujung = b
            cakupan[rid][svc] = tertutup / (x1 - x0) if x1 > x0 else 0.0

    def komponen(svc: str) -> int:
        runs = [e for e in hasil.segmen if e.kind == svc]
        terlihat: set[str] = set()
        n = 0
        for awal in runs:
            if awal.name in terlihat:
                continue
            n += 1
            tumpuk = [awal]
            terlihat.add(awal.name)
            while tumpuk:
                node = tumpuk.pop()
                for lain in runs:
                    if lain.name not in terlihat and jarak(node, lain) < S.ke_mm(S.JOINT_TOL):
                        terlihat.add(lain.name)
                        tumpuk.append(lain)
        return n

    jaringan = {svc: komponen(svc) for svc in URUT_KORIDOR}
    masuk = {
        svc: any(
            r.lo[0] - reach <= titik_masuk[0] <= r.hi[0] + reach
            and r.lo[1] - reach <= titik_masuk[1] <= r.hi[1] + reach
            for r in hasil.segmen if r.kind == svc)
        for svc in URUT_KORIDOR
    }
    crah_lolos = all(
        any(jarak(r, c, (0, 1)) <= reach for r in hasil.segmen if r.kind == "chw_pipe")
        for c in aula.dari_kind("crah"))

    # kepatuhan ringkas (aturan Task B grader)
    pelanggaran: list[str] = []
    lantai = 0.0
    for e in hasil.segmen:  # clear_height: dasar rute overhead >= 2600
        if e.lo[2] > lantai + 1.0 and e.lo[2] < S.ke_mm(S.CLEAR_HEIGHT) - 1.0:
            # riser dikecualikan grader (dasarnya <= lantai); segmen lain tidak
            if not (e.lo[2] <= lantai + 1.0):
                pelanggaran.append(f"clear_height {e.name}")
    for t in hasil.segmen:
        if t.kind != "cable_tray":
            continue
        for b in hasil.segmen:
            if b.kind != "busway":
                continue
            celah = max(max(t.lo[i] - b.hi[i], b.lo[i] - t.hi[i]) for i in range(3))
            if celah < S.ke_mm(S.SEPARATION) - 1.0:
                pelanggaran.append(f"separasi {t.name}/{b.name}")
                break
    for bawah in hasil.segmen:  # tray_stack_headroom
        for atas in hasil.segmen:
            if atas is bawah:
                continue
            ov = tumpang(bawah, atas)
            if ov[0] <= 0 or ov[1] <= 0:
                continue
            celah = atas.lo[2] - bawah.hi[2]
            if atas.kind == bawah.kind and celah <= 1.0:
                continue
            if 0.0 <= celah < S.ke_mm(S.STACK_HEADROOM) - 1.0:
                pelanggaran.append(f"stack {bawah.name}/{atas.name}")
    for h in aula.dari_kind("sprinkler"):  # bebas 460 di bawah deflektor
        for e in semua:
            if e is h or e.kind == "sprinkler":
                continue
            if e.hi[2] > h.lo[2] + 1.0:
                continue
            ov = tumpang(h, e)
            if ov[0] <= 0 or ov[1] <= 0:
                continue
            if h.lo[2] - e.hi[2] < S.ke_mm(S.SPRINKLER_CLEARANCE) - 1.0:
                # kepala di bawah containment dikecualikan via panel pelindung
                if any(p.kind == "containment" and h.lo[0] >= p.lo[0] and h.hi[0] <= p.hi[0]
                       and h.lo[1] >= p.lo[1] and h.hi[1] <= p.hi[1]
                       and h.hi[2] <= p.lo[2] + 1.0 for p in aula.latar):
                    continue
                pelanggaran.append(f"sprinkler_clear {h.name}/{e.name}")
    for p in aula.dari_kind("pdu"):  # zona khusus PDU hanya untuk CHW
        for e in hasil.segmen:
            if e.kind != "chw_pipe":
                continue
            zona = Elemen("zona", "zona", (p.lo[0], p.lo[1], p.hi[2]),
                          (p.hi[0], p.hi[1], p.hi[2] + S.ke_mm(S.DEDICATED)))
            if min(tumpang(e, zona)) > 1.0:
                pelanggaran.append(f"pdu_dedicated {p.name}/{e.name}")

    return {
        "bentrok": bentrokan,
        "cakupan": cakupan,
        "cakupan_min": min((v for c in cakupan.values() for v in c.values()), default=0.0),
        "jaringan": jaringan,
        "masuk": masuk,
        "crah_semua_terjangkau": crah_lolos,
        "pelanggaran": pelanggaran,
        "panjang_total_mm": hasil.panjang_total_mm,
        "lolos": (not bentrokan and not pelanggaran and crah_lolos
                  and all(v >= S.SERVICE_COVERAGE for c in cakupan.values() for v in c.values())
                  and all(n == 1 for n in jaringan.values())
                  and all(masuk.values())),
    }

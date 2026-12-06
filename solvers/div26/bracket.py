"""Parser bracket REKURSIF untuk builder Div26.

Aturan produksi (gelombang 18 risiko #4): regex naif ``\\[[^\\]]{0,400}\\]``
DILARANG di produksi — ia gagal pada bracket bersarang dan bracket lebih
panjang dari 400 karakter, dan keduanya ada di master UFGS. Parser di sini
menghitung kedalaman kurung dengan tumpukan (stack) eksplisit, tanpa batas
panjang.

Konvensi UFGS: ``[teks]`` = pilihan editor; isi di dalam bracket dipertahankan
bila dipilih (mode "keep") atau dibuang utuh bila tidak dipilih ("delete").
Bracket boleh bersarang, mis. ``[A [B] C]`` — isi luar mencakup isi dalam.
"""
from __future__ import annotations

OPEN, CLOSE = "[", "]"


def find_brackets(text: str) -> list[tuple[int, int, int]]:
    """Kembalikan [(start, end, depth)] untuk tiap bracket TINGKAT ATAS.

    ``start``/``end`` adalah indeks iris (end eksklusif, menunjuk sesudah
    ``]`` penutup). ``depth`` = kedalaman bersarang maksimum di dalam span
    itu (1 = tanpa sarang). Kurung ``[`` tanpa pasangan penutup diabaikan
    (bukan bracket) dan tidak dilaporkan — pemanggil yang memutuskan apakah
    itu kesalahan, lewat :func:`has_unbalanced`.
    """
    spans: list[tuple[int, int, int]] = []
    stack: list[int] = []
    max_depth = 0
    for i, ch in enumerate(text):
        if ch == OPEN:
            stack.append(i)
            max_depth = max(max_depth, len(stack))
        elif ch == CLOSE and stack:
            start = stack.pop()
            if not stack:
                spans.append((start, i + 1, max_depth))
                max_depth = 0
    return spans


def has_unbalanced(text: str) -> bool:
    """True bila ada ``[`` tanpa penutup atau ``]`` tanpa pembuka."""
    depth = 0
    for ch in text:
        if ch == OPEN:
            depth += 1
        elif ch == CLOSE:
            depth -= 1
            if depth < 0:
                return True
    return depth != 0


def strip_brackets(text: str, mode: str = "keep") -> str:
    """Buang tanda bracket dari ``text``.

    - ``"keep"``: tanda ``[``/``]`` dihapus, isinya dipertahankan (termasuk
      isi bracket bersarang — semua tingkat tanda dihapus).
    - ``"delete"``: tiap bracket tingkat atas beserta seluruh isinya dibuang.
    - ``"asis"``: teks dikembalikan apa adanya (untuk diagnosis saja).

    Kurung tanpa pasangan dibiarkan apa adanya supaya tidak ada teks yang
    hilang diam-diam.
    """
    if mode == "asis":
        return text
    if mode not in ("keep", "delete"):
        raise ValueError(f"mode bracket tak dikenal: {mode!r} (keep/delete/asis)")
    if mode == "keep":
        # Hapus hanya tanda kurung yang berpasangan; kurung yatim dipertahankan.
        paired = set()
        stack: list[int] = []
        for i, ch in enumerate(text):
            if ch == OPEN:
                stack.append(i)
            elif ch == CLOSE and stack:
                paired.add(stack.pop())
                paired.add(i)
        return "".join(c for i, c in enumerate(text) if i not in paired)
    # delete: buang span tingkat atas beserta isinya.
    out: list[str] = []
    pos = 0
    for start, end, _ in find_brackets(text):
        out.append(text[pos:start])
        pos = end
    out.append(text[pos:])
    return "".join(out)


def has_bracket_or_blank(text: str) -> list[str]:
    """Daftar sisa bracket / blanko (``_____``) dalam teks — kosong = bersih.

    Dipakai sapuan akhir (E16 pilot): dokumen issuable tidak boleh memuat
    satu pun bracket pilihan atau blanko nilai yang belum diisi.
    """
    import re

    left = [text[s:e] for s, e, _ in find_brackets(text)]
    if has_unbalanced(text):
        left.append("[kurung-tak-berpasangan]")
    left += re.findall(r"_{3,}", text)
    return left

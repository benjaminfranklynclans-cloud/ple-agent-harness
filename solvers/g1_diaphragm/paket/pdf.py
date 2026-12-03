"""Penulis PDF minimal yang sah: Letter 8.5x11 in (612x792 pt), teks Helvetica.

Dipakai untuk calculations.pdf tugas angin: grader membaca bytes PDF dengan
pymupdf (ukuran halaman, jumlah halaman, kata per bagian). PDF ditulis manual
(tanpa reportlab — tidak ada di venv-solver) dengan objek xref yang benar.
"""
from __future__ import annotations


def _esc(s: str) -> str:
    return s.replace("\\", r"\\").replace("(", r"\(").replace(")", r"\)")


def buat_pdf(pages: list[list[str]], path) -> None:
    """pages: daftar halaman, tiap halaman daftar baris teks (ASCII)."""
    objs: list[bytes] = []
    # 1: catalog, 2: pages, 3: font; halaman mulai objek 4
    page_ids = []
    content_ids = []
    n = 4
    for _ in pages:
        page_ids.append(n)
        content_ids.append(n + 1)
        n += 2
    objs.append(b"<< /Type /Catalog /Pages 2 0 R >>")
    kids = " ".join(f"{i} 0 R" for i in page_ids)
    objs.append(f"<< /Type /Pages /Kids [{kids}] /Count {len(pages)} >>".encode())
    objs.append(b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>")
    for lines, pid, cid in zip(pages, page_ids, content_ids):
        objs.append((f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] "
                     f"/Resources << /Font << /F1 3 0 R >> >> /Contents {cid} 0 R >>").encode())
        stream = ["BT /F1 10 Tf 14 TL 48 744 Td"]
        for ln in lines:
            stream.append(f"({_esc(str(ln)[:110])}) Tj T*")
        stream.append("ET")
        data = "\n".join(stream).encode("latin-1", "replace")
        objs.append(b"<< /Length " + str(len(data)).encode() + b" >>\nstream\n" + data + b"\nendstream")
    out = bytearray(b"%PDF-1.4\n")
    offsets = []
    for i, body in enumerate(objs, start=1):
        offsets.append(len(out))
        out += f"{i} 0 obj\n".encode() + body + b"\nendobj\n"
    xref = len(out)
    out += f"xref\n0 {len(objs) + 1}\n".encode()
    out += b"0000000000 65535 f \n"
    for off in offsets:
        out += f"{off:010d} 00000 n \n".encode()
    out += (f"trailer\n<< /Size {len(objs) + 1} /Root 1 0 R >>\n"
            f"startxref\n{xref}\n%%EOF\n").encode()
    with open(path, "wb") as f:
        f.write(bytes(out))

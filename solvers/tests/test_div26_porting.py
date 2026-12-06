"""Tes porting Div26 (gelombang 19).

Jalankan dari root repo:  ``python -m pytest solvers/tests/test_div26_porting.py -v``
Tes grade penuh butuh master .SEC + workbook gelombang 15; bila tidak ada,
tes itu dilewati (skip) — bukan gagal.
"""
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO))

from solvers.div26 import (  # noqa: E402
    KeputusanError, apply_keputusan, find_brackets, has_bracket_or_blank,
    strip_brackets)
from solvers.div26.paths import default_workbook  # noqa: E402

WB = default_workbook()


def test_bracket_bersarang_keep():
    assert strip_brackets("A [B [C] D] E") == "A B C D E"
    assert strip_brackets("A [B [C] D] E", "delete") == "A  E"


def test_bracket_panjang_lebih_400_karakter():
    # Regex naif maks 400 karakter GAGAL di sini; parser rekursif wajib lolos.
    inner = "x" * 600
    assert strip_brackets(f"[{inner}]") == inner
    assert strip_brackets(f"awalan [{inner}] akhir", "delete") == "awalan  akhir"
    spans = find_brackets(f"[{inner}]")
    assert spans == [(0, 602, 1)]


def test_bracket_tak_berpasangan_dibiarkan():
    assert strip_brackets("teks [ tanpa tutup") == "teks [ tanpa tutup"
    assert has_bracket_or_blank("teks [ tanpa tutup")


def test_bracket_sisa_terdeteksi():
    assert has_bracket_or_blank("bersih") == []
    assert has_bracket_or_blank("isi [pilihan]") == ["[pilihan]"]
    assert has_bracket_or_blank("nilai _____") == ["_____"]


def test_keputusan_replace_menuntut_jumlah_cocok():
    paras = [("txt", "a X b X c")]
    out, _ = apply_keputusan(paras, {"operations": [
        {"op": "replace", "old": "X", "new": "Y", "expect": 2, "tag": "t"}]})
    assert out == [("txt", "a Y b Y c")]
    with pytest.raises(KeputusanError):
        apply_keputusan(paras, {"operations": [
            {"op": "replace", "old": "X", "new": "Y", "expect": 1, "tag": "t"}]})


def test_keputusan_set_dan_del_para():
    paras = [("txt", "____"), ("txt", "UFM 3-560-01 judul"), ("txt", "tetap")]
    out, _ = apply_keputusan(paras, {"operations": [
        {"op": "set_para", "match": {"kind": "exact", "text": "____"},
         "new": "kalimat baru", "tag": "s"},
        {"op": "del_para", "match": {"kind": "startswith", "text": "UFM 3-560-01"},
         "tag": "d"},
        {"op": "assert_clean", "tag": "bersih"}]})
    assert out == [("txt", "kalimat baru"), ("txt", "tetap")]


def test_keputusan_set_para_gagal_bila_bukan_satu():
    with pytest.raises(KeputusanError):
        apply_keputusan([("txt", "a"), ("txt", "a")], {"operations": [
            {"op": "set_para", "match": {"kind": "exact", "text": "a"},
             "new": "b", "tag": "s"}]})


def test_keputusan_del_empty_hanya_kosong():
    """del_empty (baru gelombang 19, 26 20 00): hapus semua paragraf kosong,
    jangan sentuh paragraf berisi — termasuk yang hanya spasi."""
    paras = [("txt", "a"), ("li", ""), ("txt", "   "), ("txt", "b"), ("li", "")]
    out, log = apply_keputusan(paras, {"operations": [
        {"op": "del_empty", "tag": "e"}]})
    assert out == [("txt", "a"), ("txt", "b")]
    assert "3" in log[0]


def test_keputusan_occurrence_pilih_salinan():
    """occurrence (baru gelombang 19, 26 32 15): del_para/set_para boleh
    menunjuk salinan ke-N dari paragraf yang teksnya identik (butir uji
    yang sama di uji pabrik dan uji lapangan); tanpa occurrence tetap
    gagal bila cocok >1."""
    paras = [("li", "X"), ("txt", "tengah"), ("li", "X"), ("li", "X")]
    out, _ = apply_keputusan(paras, {"operations": [
        {"op": "del_para", "match": {"kind": "exact", "text": "X",
                                     "occurrence": 1}, "tag": "d"}]})
    assert out == [("li", "X"), ("txt", "tengah"), ("li", "X")]
    with pytest.raises(KeputusanError):
        apply_keputusan(paras, {"operations": [
            {"op": "del_para", "match": {"kind": "exact", "text": "X"},
             "tag": "d"}]})
    with pytest.raises(KeputusanError):
        apply_keputusan(paras, {"operations": [
            {"op": "del_para", "match": {"kind": "exact", "text": "X",
                                         "occurrence": 3}, "tag": "d"}]})



def test_render_260573_jumlah_paragraf():
    from solvers.div26.paths import default_grading_root

    gr = str(default_grading_root())
    if gr not in sys.path:
        sys.path.insert(0, gr)
    pytest.importorskip("grading.spec_text", reason="butuh kode grader di sys.path")
    from solvers.div26 import render

    paras = render("26 05 73")
    assert len(paras) == 99  # sebelum keputusan: 98 akhir + 1 paragraf UFM yang dihapus
    assert paras[0] == ("scn", "SECTION 26 05 73")
    assert paras[1] == ("stl", "POWER SYSTEM STUDIES")


@pytest.mark.skipif(WB is None or not WB.exists(),
                    reason="workbook gelombang 15 tidak ada")
def test_pilot_260573_tetap_skor_1(tmp_path):
    """Regresi utama: bangun ulang 26 05 73 dari modul baru -> skor 1,0."""
    from solvers.div26 import bangun_docx, grade_docx

    docx = bangun_docx("26 05 73", out_dir=tmp_path)
    rec = grade_docx(docx, "26 05 73", WB)
    assert rec["score"] == 1.0
    assert (rec["p"], rec["G"], rec["A"], rec["O"]) == (1.0, 1, 1, 1.0)
    assert rec["fidelity"] >= 0.9 and rec["length_ratio"] <= 1.1

"""H3a 第 4 条：通用文本读入的容错——分隔符、注释行、Fortran 指数、编码。合成数据只测解析规则。"""
from xafsmith.readers import _head
from xafsmith.readers.base import header_names, read_text, split_table


def test_semicolon_and_comma_and_tab_separators():
    for sep in (",", ";", "\t", " ", ", "):
        text = "\n".join(sep.join(str(v) for v in row) for row in ([1, 2, 3], [4, 5, 6], [7, 8, 9]))
        pre, data = split_table(text)
        assert data.shape == (3, 3) and data[2, 2] == 9, sep


def test_header_names_split_by_all_separators():
    for sep in (",", ";", "\t"):
        text = f"energy{sep}i0{sep}it\n1{sep}2{sep}3\n4{sep}5{sep}6\n"
        pre, data = split_table(text)
        names, _ = header_names(pre, data.shape[1])
        assert names == ["energy", "i0", "it"], sep


def test_comment_prefixes_are_not_data():
    for pfx in "#!;%*":
        text = f"{pfx} 9 9 9\n{pfx} energy mu\n1 2\n3 4\n5 6\n"
        pre, data = split_table(text)
        assert data.shape == (3, 2), pfx
        names, _ = header_names(pre, 2)
        assert names == ["energy", "mu"], pfx


def test_comment_line_in_the_middle_is_skipped():
    pre, data = split_table("1 2\n; 7 8\n3 4\n")
    assert data.tolist() == [[1, 2], [3, 4]]


def test_fortran_exponent():
    pre, data = split_table("1.0D-03 2.5d+01\n3.0D+00 4.0E+00\n")
    assert data.tolist() == [[1e-3, 25.0], [3.0, 4.0]]


def test_utf8_bom_is_stripped(tmp_path):
    p = tmp_path / "a.txt"
    p.write_bytes(b"\xef\xbb\xbf" + b"energy mu\n1 2\n")
    assert read_text(p).startswith("energy")


def test_utf16_with_bom(tmp_path):
    for enc in ("utf-16", "utf-16-be"):
        p = tmp_path / "b.txt"
        raw = "能量 energy mu\n1 2\n3 4\n".encode(enc)
        if enc == "utf-16-be":
            raw = b"\xfe\xff" + raw
        p.write_bytes(raw)
        assert "能量" in read_text(p) and "1 2" in read_text(p), enc
        assert "能量" in _head(p)


def test_gbk_when_utf8_fails(tmp_path):
    p = tmp_path / "c.txt"
    p.write_bytes("# 样品：铱箔 能量 吸收\n1 2\n3 4\n".encode("gbk"))
    t = read_text(p)
    assert "样品" in t and "铱箔" in t
    assert "样品" in _head(p)


def test_utf8_with_few_bad_bytes_keeps_old_behaviour(tmp_path):
    p = tmp_path / "d.txt"
    p.write_bytes(b"# x\n" + b"1 2\n" * 400 + b"\xff\n")      # 1 个坏字节 ≪ 1%
    t = read_text(p)
    assert "�" not in t and t.count("1 2") == 400


def test_nbytes_cut_does_not_break_utf8(tmp_path):
    p = tmp_path / "e.txt"
    p.write_text("# " + "样" * 100 + "\n1 2\n", encoding="utf-8")
    assert isinstance(read_text(p, 5), str)

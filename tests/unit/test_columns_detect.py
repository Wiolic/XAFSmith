"""H3a 第 3 条：通用列文本 ColumnsReader.detect 放宽到 30 分（自动识别）。合成数据。"""
import numpy as np

from xafsmith.readers import detect_format, read_scan


def _edge(n=120, e0=8979.0):
    e = np.linspace(e0 - 60, e0 + 200, n)
    mu = 0.3 + 0.8 / (1 + np.exp(-(e - e0) / 2.0))
    return e, mu


def _w(path, rows, header=None):
    lines = ([header] if header else []) + [" ".join(f"{v:.8g}" for v in r) for r in rows]
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return path


def test_named_energy_mu_is_detected(tmp_path):
    e, mu = _edge()
    p = _w(tmp_path / "a.dat", zip(e, mu, strict=True), "energy mu")
    assert detect_format(p) == ("columns", 30)
    assert read_scan(p).element == "Cu"


def test_named_i0_it_and_i0_if(tmp_path):
    e, mu = _edge()
    i0 = np.full_like(e, 1e5)
    assert detect_format(_w(tmp_path / "b.dat", zip(e, i0, i0 * np.exp(-mu), strict=True), "# E I0 It"))[0] == "columns"
    assert detect_format(_w(tmp_path / "c.dat", zip(e, i0, i0 * mu, strict=True), "# E I0 If"))[0] == "columns"


def test_comma_separated_named(tmp_path):
    e, mu = _edge()
    p = tmp_path / "d.csv"
    p.write_text("energy,mu\n" + "\n".join(f"{a:.8g},{b:.8g}" for a, b in zip(e, mu, strict=True)) + "\n", encoding="utf-8")
    assert detect_format(p) == ("columns", 30)
    assert read_scan(p).element == "Cu"


def test_headerless_numeric_is_detected(tmp_path):
    e, mu = _edge()
    assert detect_format(_w(tmp_path / "e.dat", zip(e, mu, strict=True)))[0] == "columns"
    assert detect_format(_w(tmp_path / "f.dat", zip(e, mu, mu, strict=True)))[0] == "columns"


def test_named_without_usable_roles_stays_unknown(tmp_path):
    k = np.linspace(0, 14, 50)
    p = _w(tmp_path / "g.dat", zip(k, k, strict=True), "# k chi")
    assert detect_format(p)[0] is None


def test_too_few_rows_stays_unknown(tmp_path):
    assert detect_format(_w(tmp_path / "h.dat", [(8900, 1), (8901, 1)]))[0] is None


def test_truncated_last_line_is_ignored(tmp_path):
    e = np.linspace(8000, 9000, 2000)
    p = _w(tmp_path / "i.dat", zip(e, np.sin(e), strict=True), "energy mu")
    assert p.stat().st_size > 4096
    assert detect_format(p) == ("columns", 30)

"""H3a 第 1、2 条：无列名文本——两列读作 能量、μ(E)（有接受条件），其余抛 NoColumnNamesError。合成数据。"""
import numpy as np
import pytest

from xafsmith.readers import ReadError, read_scan
from xafsmith.readers.base import NoColumnNamesError


def _edge(n=120, e0=8979.0):
    e = np.linspace(e0 - 60, e0 + 200, n)
    return e, 0.3 + 0.8 / (1 + np.exp(-(e - e0) / 2.0))


def _w(path, cols, sep=" "):
    path.write_text("\n".join(sep.join(f"{v:.8g}" for v in row) for row in zip(*cols, strict=True)) + "\n", encoding="utf-8")
    return path


def test_two_columns_ev(tmp_path):
    e, mu = _edge()
    g = read_scan(_w(tmp_path / "a.dat", [e, mu]), fmt="columns")
    assert len(g.energy) == 120 and np.allclose(g.energy, e, atol=1e-6)
    assert (g.element, g.edge) == ("Cu", "K")
    assert g.mode is None and g.mu_from == "file"
    assert "columns" in g.meta_guessed and "element" in g.meta_guessed
    assert any("没有列名" in w and "no column names" in w for w in g.read_warnings)
    assert np.allclose(g.mu, mu, atol=1e-7)


def test_two_columns_kev(tmp_path):
    e, mu = _edge()
    g = read_scan(_w(tmp_path / "b.dat", [e / 1000, mu]), fmt="columns")
    assert "energy_unit" in g.meta_guessed and abs(g.energy[0] - e[0]) < 1e-3
    assert g.element == "Cu"


def test_two_columns_given_element_must_have_edge(tmp_path):
    e, mu = _edge()
    p = _w(tmp_path / "c.dat", [e, mu])
    with pytest.raises(NoColumnNamesError):
        _read_with_element(p, "Fe")


def _read_with_element(p, element):
    from xafsmith.readers.base import header_names, read_text, split_table, table_to_group
    pre, data = split_table(read_text(p))
    names, units = header_names(pre, 2)
    return table_to_group(p, "columns", pre, data, names, units, element=element)


def test_k_chi_two_columns_rejected(tmp_path):
    k = np.linspace(0, 14, 200)
    with pytest.raises(NoColumnNamesError, match="列映射向导"):
        read_scan(_w(tmp_path / "d.dat", [k, np.sin(2 * k) * 0.1]), fmt="columns")


def test_wide_span_rejected(tmp_path):
    e = np.linspace(8000, 12500, 300)                    # 跨度 4500 eV > 3000
    with pytest.raises(NoColumnNamesError):
        read_scan(_w(tmp_path / "e.dat", [e, np.linspace(0, 1, 300)]), fmt="columns")


def test_no_edge_candidate_rejected(tmp_path):
    e = np.linspace(2900, 3100, 100)                     # 平坦、无吸收边候选
    with pytest.raises(NoColumnNamesError):
        read_scan(_w(tmp_path / "f.dat", [e, 2 - np.linspace(0, 1, 100)]), fmt="columns")


def test_non_monotonic_energy_rejected(tmp_path):
    e, mu = _edge()
    shuffled = np.where(np.arange(120) % 2 == 0, e, e[::-1])      # 上升与下降交替
    with pytest.raises(ReadError):
        read_scan(_w(tmp_path / "g.dat", [shuffled, mu]), fmt="columns")


def test_three_columns_no_names(tmp_path):
    e, mu = _edge()
    with pytest.raises(NoColumnNamesError, match="column wizard"):
        read_scan(_w(tmp_path / "h.dat", [e, mu, mu]), fmt="columns")
    assert issubclass(NoColumnNamesError, ReadError)


def test_user_columns_still_work_without_names(tmp_path):
    e, mu = _edge()
    g = read_scan(_w(tmp_path / "i.dat", [e, mu, mu]), fmt="columns", columns={"energy": 0, "mu": 2})
    assert g.element == "Cu" and "columns" not in g.meta_guessed

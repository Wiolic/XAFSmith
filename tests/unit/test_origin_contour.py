"""H5：小波等高线图的 Origin 导出——pubfig 挂的数据、figure_spec 的 contour graph、builder 的 contour 分支（假 originpro）、
曲线图 spec 与改动前逐字相同。真 Origin 的导出在 tests/local/test_origin_contour_real.py。"""
from unittest.mock import MagicMock

import matplotlib

matplotlib.use("Agg")

import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pytest  # noqa: E402

from xafsmith import origin_export as oe  # noqa: E402
from xafsmith import origin_builder as ob  # noqa: E402
from xafsmith import pubfig as pf  # noqa: E402
from test_wavelet_fig import _item  # noqa: E402


def _spec(tmp_path, items, **kw):
    fig, _ = pf.wavelet_fig(items, **kw)
    try:
        return oe.figure_spec(fig, tmp_path, "wt", kind="wavelet")
    finally:
        plt.close(fig)


def test_pubfig_attaches_contour_data():
    a = _item("A")
    fig, _ = pf.wavelet_fig([a], maxima=[[(7.0, 2.0)]])
    c = fig.axes[0]._xafsmith_contour
    assert np.array_equal(c["W"], a["W"]) and np.array_equal(c["k"], a["k"]) and np.array_equal(c["r"], a["r"])
    cs = fig.axes[0].collections[0]
    from matplotlib.colors import to_hex
    assert c["levels"] == [float(v) for v in cs.levels]
    assert len(c["colors"]) == len(c["levels"]) - 1
    assert c["colors"] == [to_hex(cs.cmap(cs.norm(v))).upper() for v in cs.layers]      # 逐级颜色 = 图上每个色带的颜色
    assert c["maxima"] == [(7.0, 2.0)] and c["label"] == "A" and c["rmax"] == 6.0
    assert not hasattr(fig.axes[1], "_xafsmith_contour")                       # 色标坐标轴不挂
    plt.close(fig)


def test_single_spec(tmp_path):
    a = _item("A")
    sp = _spec(tmp_path, [a], maxima=[[(7.0, 2.0)]], rmax=5.0)
    assert len(sp["graphs"]) == 1
    g = sp["graphs"][0]
    assert g["type"] == "contour" and g["label"] == "A" and g["png"] is None
    assert g["xymap"] == [a["k"][0], a["k"][-1], a["r"][0], a["r"][-1]]
    assert g["ylim"] == [a["r"][0], 5.0] and g["xlim"] == [a["k"][0], a["k"][-1]]
    mat = np.loadtxt(g["matrix_csv"], delimiter=",")
    assert mat.shape == (len(a["r"]), len(a["k"])) == a["W"].shape
    assert mat == pytest.approx(a["W"], rel=1e-12)
    assert len(g["colors"]) == len(g["levels"]) - 1 and g["maxima"] == [[7.0, 2.0]]
    assert g["levels"] == pytest.approx(np.linspace(g["levels"][0], g["levels"][-1], len(g["levels"])))      # 等间距
    assert "x(00C5)" in g["xlabel"] and g["ylabel"] == "R (\\x(00C5))"
    assert sp["out"].endswith("wt.opju")


def test_two_shared_and_separate(tmp_path):
    a, b = _item("A", 2.0, 1.0), _item("B", 2.5, 3.0)
    sh = _spec(tmp_path, [a, b], shared=True)
    assert [g["label"] for g in sh["graphs"]] == ["A", "B"] and len(sh["graphs"]) == 2
    assert sh["graphs"][0]["levels"] == sh["graphs"][1]["levels"]
    assert sh["graphs"][0]["levels"][0] == 0.0
    assert sh["graphs"][0]["levels"][-1] == pytest.approx(max(a["W"].max(), b["W"].max()))
    assert sh["graphs"][0]["matrix_csv"] != sh["graphs"][1]["matrix_csv"]
    se = _spec(tmp_path, [a, b], shared=False)
    assert se["graphs"][0]["levels"] != se["graphs"][1]["levels"]
    assert se["graphs"][0]["levels"][-1] >= a["W"].max() and len(se["graphs"][0]["colors"]) == len(se["graphs"][0]["levels"]) - 1
    assert len(sh["graphs"][0]["levels"]) == 41
    assert [g["maxima"] for g in se["graphs"]] == [[], []]


def test_uneven_grid_is_refused(tmp_path):
    a = _item("A")
    a["k"] = a["k"] ** 1.1
    fig, _ = pf.wavelet_fig([a])
    with pytest.raises(ValueError, match="不等间距"):
        oe.figure_spec(fig, tmp_path, "wt", kind="wavelet")
    plt.close(fig)


def test_kind_tag_and_stem():
    assert oe.export_stem("fig", "wavelet", ["IrO2"]) == "fig_WT_IrO2"


def test_plain_line_spec_verbatim(tmp_path):
    """改动前（HEAD~：H5 之前）算出的曲线图 spec，逐字相同（路径除外）"""
    fig, ax = plt.subplots()
    x = np.linspace(0, 5, 30)
    ax.plot(x, x, color="#1F77B4", label="a")
    ax.plot(x, x ** 2, "--", color="#FF7F0E", label="b")
    ax.set_xlabel("k (Å$^{-1}$)")
    ax.set_ylabel("y")
    sp = oe.figure_spec(fig, tmp_path, "plain")
    plt.close(fig)
    for g in sp["graphs"]:
        g.pop("csv")
        g.pop("png")
    sp.pop("out")
    assert sp == {
        'style': {'layer_w': 25.0, 'layer_h': 19.0, 'left': 4.8, 'top': 1.25, 'font': 'Arial', 'fsize': 32, 'axis_w': 2,
                  'tick_len': 6, 'lw_main': 3.5, 'lw_other': 3.0, 'symbol_size': 14, 'symbol_kind': 2,
                  'symbol_interior': 0, 'errbar_w': 2, 'cap_w': 16},
        'graphs': [{'book': 'plain',
                    'columns': [{'name': 'X1', 'long': 'k (\\x(00C5)\\+(-1))'}, {'name': 'Y1', 'long': 'a'},
                                {'name': 'X2', 'long': 'k (\\x(00C5)\\+(-1))'}, {'name': 'Y2', 'long': 'b'}],
                    'lines': [{'x': 0, 'y': 1, 'color': '#1F77B4', 'dash': 0, 'legend': 'a', 'width': 3.5},
                              {'x': 2, 'y': 3, 'color': '#FF7F0E', 'dash': 1, 'legend': 'b', 'width': 3.0}],
                    'xlabel': 'k (\\x(00C5)\\+(-1))', 'ylabel': 'y', 'xlim': [-0.25, 5.25], 'ylim': [-1.25, 26.25],
                    'xinc': 1.0, 'yinc': 5.0, 'hide_y': False, 'legend_pos': 'tl'}]}


def test_builder_contour_branch_emits_colours_and_lines(tmp_path):
    a = _item("A")
    sp = _spec(tmp_path, [a], maxima=[[(7.0, 2.0)]], rmax=5.0)
    sp["out"] = str(tmp_path / "x.opju")
    op = MagicMock()
    ob.build(sp, op)
    g = sp["graphs"][0]
    lay = op.new_graph.return_value.__getitem__.return_value
    assert op.new_graph.call_args.kwargs == dict(lname="A", template="contour")
    assert op.new_sheet.call_args_list[0].args == ("m",)
    assert op.new_sheet.return_value.xymap == tuple(g["xymap"])
    assert lay.add_plot.call_args_list[0].kwargs == dict(colz=0, type="contour")
    assert lay.add_plot.call_args_list[1].kwargs == dict(coly=1, colx=0, type="s")          # 极大值点
    p = lay.add_plot.return_value
    nb = len(g["colors"])
    mn = ob._minors(nb)
    assert mn > 0 and p.zlevels == {"minors": mn, "levels": g["levels"][::mn + 1]}
    cmd = "".join(c.args[0] for c in lay.lt_exec.call_args_list)
    for i, col in enumerate(g["colors"]):
        c3 = tuple(int(col[j:j + 2], 16) for j in (1, 3, 5))
        assert f"layer.plot1.cmap.color{i + 1}=color({c3[0]},{c3[1]},{c3[2]});" in cmd
        assert f"layer.plot1.cmap.line{i + 1}=0;" in cmd and f"layer.plot1.cmap.label{i + 1}=0;" in cmd
    def rgb(col):
        return "color({},{},{})".format(*(int(col[j:j + 2], 16) for j in (1, 3, 5)))
    assert f"layer.plot1.cmap.line{nb + 1}=0;" in cmd
    assert f"colorBelow={rgb(g['colors'][0])}" in cmd and f"colorAbove={rgb(g['colors'][-1])}" in cmd
    assert 'Spectrum1.title$=""' in cmd and "label -r legend" in cmd and "type -b" not in cmd
    assert "layer.x.from=" in cmd and "layer.x.thickness=2" in cmd
    op.save.assert_called_once_with(sp["out"])


def test_builder_has_no_matplotlib():
    import ast
    import inspect
    mods = {(n.module or "") if isinstance(n, ast.ImportFrom) else a.name
            for n in ast.walk(ast.parse(inspect.getsource(ob))) if isinstance(n, (ast.Import, ast.ImportFrom))
            for a in (n.names if isinstance(n, ast.Import) else [n])}
    assert not any(m.split(".")[0] == "matplotlib" for m in mods)


@pytest.mark.parametrize("nb,expect", [(40, 4), (20, 4), (30, 4), (12, 3), (50, 4), (60, 0), (7, 0), (8, 3)])
def test_minors(nb, expect):
    assert ob._minors(nb) == expect


def test_long_name_two_panels_keep_distinct_books(tmp_path):
    # H9 审查：名字长于 28 字符时两图不能截成同一个工作簿名（否则矩阵 CSV 互相覆盖）
    a, b = _item("A", 2.0, 1.0), _item("B", 2.5, 3.0)
    fig, _ = pf.wavelet_fig([a, b])
    try:
        sp = oe.figure_spec(fig, tmp_path, "pubfig_WT_IrTa50_insitu-IrTa200_A", kind="wavelet")
    finally:
        plt.close(fig)
    books = [g["book"] for g in sp["graphs"]]
    assert len(set(books)) == 2 and all(len(x) <= 28 for x in books)
    m0, m1 = (np.loadtxt(g["matrix_csv"], delimiter=",") for g in sp["graphs"])
    assert m0 == pytest.approx(a["W"], rel=1e-12) and m1 == pytest.approx(b["W"], rel=1e-12)

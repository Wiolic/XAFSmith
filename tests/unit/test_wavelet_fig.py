"""H4：图片导出的“小波”图种——pubfig.wavelet_fig、旧 wavelet() 不变、xafsmith figure --kind wavelet"""
import argparse

import matplotlib

matplotlib.use("Agg")

import numpy as np  # noqa: E402
import pytest  # noqa: E402

from xafsmith import defaults, pubfig as pf, wavelet as xwav  # noqa: E402


def _chi(k, r0=2.0, amp=1.0):
    return amp * np.sin(2 * r0 * k + 0.5) * np.exp(-0.02 * k ** 2) / (k + 0.5)


def _item(label="A", r0=2.0, amp=1.0):
    k = np.arange(0, 14.01, 0.05)
    kk, rr, W = xwav.compute(k, _chi(k, r0, amp), kind="Morlet", kweight=2, rmax=5.0, eta=10.0, sigma=1.0, kmax=12.0)
    return dict(k=kk, r=rr, W=W, label=label)


def test_defaults_constants():
    assert defaults.WAVELET == dict(kind="Morlet", kweight=2, eta=10.0, sigma=1.0, rmax=5.0, windows="1.0-2.0; 2.0-3.6")
    assert defaults.WAVELET_CMAPS == ("viridis", "plasma", "inferno", "magma", "cividis", "jet", "hot", "gray")


def test_matrix_is_wavelet_compute_bitwise():
    """页面与导出同一函数、同参数 → 同矩阵（wavelet_fig 画的就是传入的矩阵）"""
    it = _item()
    k = np.arange(0, 14.01, 0.05)
    kk, rr, W = xwav.compute(k, _chi(k), kind="Morlet", kweight=2, rmax=5.0, eta=10.0, sigma=1.0, kmax=12.0)
    assert np.array_equal(it["W"], W) and np.array_equal(it["k"], kk) and np.array_equal(it["r"], rr)


def test_old_wavelet_equals_direct_contourf():
    """小波页输出不变：旧 wavelet() 的 contourf levels / 路径与旧实现（直接 contourf(…, 40, viridis)）一致"""
    it = _item()
    fig_old, cap_old = pf.wavelet(it["k"], it["r"], it["W"], label="A", rmax=5.0, kweight=2)
    import matplotlib.pyplot as plt
    ref, ax = plt.subplots()
    m = ax.contourf(it["k"], it["r"], it["W"], 40, cmap="viridis")
    a = fig_old.axes[0].collections[0]
    assert np.array_equal(a.levels, m.levels)
    assert a.get_cmap().name == "viridis"
    assert np.array_equal(np.asarray(a.get_array()), np.asarray(m.get_array()))
    assert len(a.get_paths()) == len(m.get_paths())
    for p, q in zip(a.get_paths(), m.get_paths()):
        assert np.array_equal(p.vertices, q.vertices)
    assert fig_old.axes[0].get_ylim() == (it["r"][0], 5.0)
    assert cap_old == "Wavelet transform (k$^2$-weighted) of A; R not phase-corrected."
    plt.close("all")


@pytest.mark.parametrize("cmap", defaults.WAVELET_CMAPS)
@pytest.mark.parametrize("reverse", [False, True])
def test_all_cmaps_draw(cmap, reverse):
    fig, cap = pf.wavelet_fig([_item()], cmap=cmap, reverse=reverse)
    name = fig.axes[0].collections[0].get_cmap().name
    assert name == (cmap + "_r" if reverse else cmap)
    import matplotlib.pyplot as plt
    plt.close(fig)


def test_default_sizes_one_and_two():
    f1, _ = pf.wavelet_fig([_item()])
    assert tuple(f1.get_size_inches()) == pytest.approx((pf.SIZES["单栏 85 mm"]["w"], pf.SIZES["单栏 85 mm"]["h"]))
    f2, _ = pf.wavelet_fig([_item("A"), _item("B", 2.5)])
    assert f2.get_size_inches()[0] == pytest.approx(pf.SIZES["双栏 178 mm"]["w"])
    f3, _ = pf.wavelet_fig([_item("A"), _item("B")], size="1.5 栏 120 mm")
    assert f3.get_size_inches()[0] == pytest.approx(pf.SIZES["1.5 栏 120 mm"]["w"])
    with pytest.raises(ValueError):
        pf.wavelet_fig([_item()] * 3)


def test_shared_colour_scale_same_levels_one_colorbar():
    a, b = _item("A", 2.0, 1.0), _item("B", 2.5, 3.0)
    fig, cap = pf.wavelet_fig([a, b], shared=True)
    plots = [ax for ax in fig.axes if ax.collections and getattr(ax.collections[0], "levels", None) is not None
             and ax.get_xlabel()]
    assert len(plots) == 2
    l0, l1 = (np.asarray(ax.collections[0].levels) for ax in plots)
    assert np.array_equal(l0, l1) and len(l0) == 41 and l0[0] == 0.0
    assert l0[-1] == pytest.approx(max(a["W"].max(), b["W"].max()))
    assert len(fig.axes) == 3                       # 两个图 + 一个色标
    assert "share one colour scale" in cap
    fig2, _ = pf.wavelet_fig([a, b], shared=False)
    assert len(fig2.axes) == 4                      # 各自色标
    fig3, _ = pf.wavelet_fig([a], shared=True)      # 一个谱：共用无意义，仍是自己的色标
    assert len(fig3.axes) == 2


def test_maxima_markers_and_caption():
    a = _item()
    pts = pf.wavelet_maxima(a["k"], a["r"], a["W"], pf.parse_windows("1.0-2.0; 2.0-3.6"))
    assert len(pts) >= 1
    fig, cap = pf.wavelet_fig([a], maxima=[pts], kind="Morlet", eta=10.0, sigma=1.0)
    ax = fig.axes[0]
    line = ax.lines[0]
    assert line.get_marker() == "+" and line.get_color() == "white" and line.get_path_effects()
    assert list(line.get_xdata()) == [p[0] for p in pts]
    assert "Morlet mother wavelet" in cap and "η = 10" in cap and "σ = 1" in cap and "+ marks" in cap
    fig0, cap0 = pf.wavelet_fig([a], maxima=None)
    assert not fig0.axes[0].lines and "+ marks" not in cap0


def test_parse_windows():
    assert pf.parse_windows("1-2;2-3.6") == [[1.0, 2.0], [2.0, 3.6]]
    assert pf.parse_windows("3–1") == [[1.0, 3.0]] and pf.parse_windows("") == []
    with pytest.raises(ValueError):
        pf.parse_windows("abc")


@pytest.mark.parametrize("n", [1, 2])
def test_save_all_formats(tmp_path, n):
    items = [_item("A"), _item("B", 2.5)][:n]
    fig, cap = pf.wavelet_fig(items, shared=n == 2)
    res = pf.save(fig, cap, tmp_path / "w", ("tiff", "png", "svg", "pdf"), dpi=60)
    assert res.failed == []
    for ext in ("tiff", "png", "svg", "pdf", "txt"):
        assert (tmp_path / f"w.{ext}").stat().st_size > 0


# ------------------------------------------------------------------ CLI
class _G:
    edge_key = "X_K"

    def __init__(self):
        self.k = np.arange(0, 14.01, 0.05)
        self.chi = _chi(self.k)


def _ns(**kw):
    d = dict(kind="wavelet", samples=["A"], size=None, kweight=None, offset=0, name="t", formats=["png"], model=None,
             dataset=None, rmax=None, emin=-20, emax=60, re=False, wavelet=None, eta=None, sigma=None, cmap="viridis",
             reverse=False, shared=False, maxima=False, windows=None)
    d.update(kw)
    return argparse.Namespace(**d)


@pytest.fixture
def cli_env(tmp_path, monkeypatch):
    from xafsmith import paths, pipeline
    monkeypatch.setattr(pipeline, "build_sample", lambda s, cfg=None, *a, **k: (_G(), None))
    monkeypatch.setattr(pipeline, "load_config", lambda: {"edges": {"X_K": {"norm": {}, "bkg": {}, "ft": {"kmax": 12.0}}}})
    monkeypatch.setattr(paths, "PUBFIGS", tmp_path, raising=False)
    return tmp_path


def test_cli_one_and_two_samples(cli_env):
    from xafsmith import cli
    cli.cmd_figure(_ns(name="one"))
    cli.cmd_figure(_ns(name="two", samples=["A", "B"], shared=True, maxima=True, cmap="plasma", reverse=True, formats=["png", "svg"]))
    assert (cli_env / "one.png").is_file() and (cli_env / "two.png").is_file() and (cli_env / "two.svg").is_file()
    txt = (cli_env / "two.txt").read_text(encoding="utf-8")
    assert "A and B" in txt and "colour scale" in txt and "+ marks" in txt and "Morlet" in txt


def test_cli_rejects_bad_input(cli_env):
    from xafsmith import cli
    for kw in (dict(samples=["A", "B", "C"]), dict(cmap="rainbow"), dict(windows="x")):
        with pytest.raises(SystemExit):
            cli.cmd_figure(_ns(**kw))


def test_cli_parser_accepts_wavelet_options():
    from xafsmith import cli
    a = cli.build_parser().parse_args(["figure", "--kind", "wavelet", "--samples", "A", "B", "--wavelet", "cauchy", "--eta", "8",
                                       "--sigma", "1.2", "--kweight", "3", "--rmax", "4", "--cmap", "gray", "--reverse",
                                       "--shared", "--maxima", "--windows", "1-2;2-3"])
    assert a.kind == "wavelet" and a.wavelet == "cauchy" and a.shared and a.maxima and a.reverse and a.cmap == "gray"
    b = cli.build_parser().parse_args(["figure", "--kind", "chik", "--samples", "A"])
    assert b.size is None and b.kweight is None


def test_cli_origin_flag_script_mode(cli_env, monkeypatch, capsys):
    """--origin：走 origin_export.export（没有 originpro 时 script 模式），工程文件夹在 PUBFIGS/origin/ 下；每个谱一个 contour graph"""
    import json

    from xafsmith import cli, origin_export as oe
    monkeypatch.setattr(oe, "originpro_available", lambda: False)
    cli.cmd_figure(_ns(name="o", samples=["A", "B"], shared=True, maxima=True, origin=True))
    out = capsys.readouterr().out
    assert "Origin: mode=script" in out and "build_origin.py" in out
    d = cli_env / "origin" / "o_WT_A-B"
    sp = json.loads((d / "spec.json").read_text(encoding="utf-8"))
    assert [g["type"] for g in sp["graphs"]] == ["contour", "contour"]
    assert sp["graphs"][0]["levels"] == sp["graphs"][1]["levels"]
    assert (d / "build_origin.py").is_file()
    a = cli.build_parser().parse_args(["figure", "--kind", "chik", "--samples", "A", "--origin"])
    assert a.origin is True and cli.build_parser().parse_args(["figure", "--kind", "chik", "--samples", "A"]).origin is False


def test_cli_origin_flag_other_kind(cli_env, monkeypatch):
    """--origin 对曲线图种同样可用（这里 mock 掉 export，只看调用参数）"""
    from unittest.mock import MagicMock

    from xafsmith import cli, origin_export as oe
    ex = MagicMock(return_value=dict(mode="script", opju=None, script=str(cli_env / "x.py"), folder=str(cli_env), reason=None))
    monkeypatch.setattr(oe, "export", ex)
    cli.cmd_figure(_ns(name="o2", origin=True))
    assert ex.call_args.kwargs == dict(kind="wavelet") and ex.call_args.args[1].parent == cli_env / "origin"

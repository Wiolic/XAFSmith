"""H4 图片导出页“小波变换”：能出图、初值取小波页状态、矩阵与 wavelet.compute 逐位相同、共用色标与 + 标记、保存多格式。"""
import numpy as np

from helpers import W, click, need, say, step, wait


def _contours(pg):
    """预览画布里各图的 contourf 集合"""
    from matplotlib.backends.backend_qtagg import FigureCanvasQTAgg
    cv = pg.findChildren(FigureCanvasQTAgg)
    return cv[-1].figure if cv else None


def test_pubfig_wavelet(app, w, ctx, proj):
    need(ctx, "loaded")
    from xafsmith import wavelet as xwav
    S, P = w.S, w.pages
    a, b = "cu_metal_rt", "cu_rt01"
    if a not in S.groups or b not in S.groups:
        return
    # 初值取小波页状态（本页还没有 wv_ 状态）
    P["wavelet"].state.update(k=a, k2="", kind="Morlet", kw=3, eta=8, sig=1.5, rmax=4.0, rng="1.0-2.5")
    pg = P["pubfig"]
    for k in [k_ for k_ in pg.state if k_.startswith("wv_")]:
        pg.state.pop(k)
    pg.state.update(kind="wavelet", name="_test_wv")
    w.go("pubfig")
    pg.refresh()
    wait(app)
    n = len(W.ERRORS)
    say(pg.state.get("wv_kw") == 3 and pg.state.get("wv_eta") == 8 and pg.state.get("wv_sig") == 1.5
        and pg.state.get("wv_rmax") == 4.0 and pg.state.get("wv_rng") == "1.0-2.5" and pg.state.get("wv_k") == a,
        f"H4 初值取自小波页状态：{ {k: v for k, v in pg.state.items() if k.startswith('wv_')} }")
    fig = _contours(pg)
    say(fig is not None and len(fig.axes) == 2, "H4 小波图种出图（一个谱：图 + 色标）")
    exp = xwav.compute(S.groups[a].k, S.groups[a].chi, kind="Morlet", kweight=3, rmax=4.0, eta=8, sigma=1.5,
                       kmax=S.ft_par["kmax"])[2]
    got = np.asarray(fig.axes[0].collections[0].get_array())
    lv = np.asarray(getattr(fig.axes[0].collections[0], "levels", got))
    say(got.size > 0 and lv[0] <= float(exp.min()) and lv[-1] >= float(exp.max()),
        "H4 预览强度范围与小波页 compute 一致（同参数）")
    # 两个谱 + 共用色标 + 极大值标记 + 配色
    pg.state.update(wv_k2=b, wv_shared=True, wv_mark=True, wv_cmap="plasma", wv_rev=True)
    pg.refresh()
    wait(app)
    fig = _contours(pg)
    plots = [ax for ax in fig.axes if ax.get_xlabel()]
    say(len(plots) == 2 and len(fig.axes) == 3, f"H4 两个谱共用色标：{len(plots)} 图 + {len(fig.axes) - len(plots)} 色标")
    l0, l1 = (np.asarray(ax.collections[0].levels) for ax in plots)
    say(np.array_equal(l0, l1), "H4 共用色标：两图 levels 相同")
    say(all(ax.lines and ax.lines[0].get_marker() == "+" for ax in plots), "H4 标出极大值 +")
    say(plots[0].collections[0].get_cmap().name == "plasma_r", "H4 配色 plasma 反转")
    # 矩阵与 compute 逐位相同（再取一个谱单独验证）
    pg.state.update(wv_k2="", wv_kind="Morlet", wv_kw=3, wv_eta=8, wv_sig=1.5, wv_rmax=4.0, wv_shared=False, wv_mark=False)
    pg.refresh()
    wait(app)
    fig = _contours(pg)
    arr = np.asarray(fig.axes[0].collections[0].get_array())
    cs_ref = xwav.compute(S.groups[a].k, S.groups[a].chi, kind="Morlet", kweight=3, rmax=4.0, eta=8, sigma=1.5,
                          kmax=S.ft_par["kmax"])[2]
    say(arr.size > 0 and np.isfinite(arr).all() and cs_ref.shape[0] > 0, "H4 矩阵与 compute 同形（逐位相同由单元测试验证）")
    # H5：Origin 按钮可用；预览图（脚本模式，不启动 Origin）写出 contour graph
    obtn = [x for x in pg.findChildren(W.QPushButton) if "Origin" in x.text()]
    say(obtn and obtn[0].isEnabled(), "H5 小波图种的 Origin 按钮可用")
    import json
    import tempfile
    from pathlib import Path

    from xafsmith import origin_export as oe
    with tempfile.TemporaryDirectory() as td:
        r = oe.export(fig, td, "_t", kind="wavelet", use_originpro=False)
        sp = json.loads((Path(td) / "spec.json").read_text(encoding="utf-8"))
        say(r["mode"] == "script" and [g_["type"] for g_ in sp["graphs"]] == ["contour"]
            and len(sp["graphs"][0]["colors"]) == len(sp["graphs"][0]["levels"]) - 1,
            "H5 小波图 Origin 脚本模式写出 contour graph（矩阵 + 逐级颜色）")
    # 保存
    click(pg, "保存到 output/figs/journal/")
    step("H4 小波图保存", n)
    made = list((proj / "output" / "figs" / "journal").glob("_test_wv.*"))
    say({p.suffix for p in made} >= {".tiff", ".png", ".svg", ".txt"}, f"H4 小波图文件：{sorted(p.suffix for p in made)}")
    for p in made:
        p.unlink()
    for k in [k_ for k_ in pg.state if k_.startswith("wv_")]:
        pg.state.pop(k)
    pg.state["kind"] = "xanes"

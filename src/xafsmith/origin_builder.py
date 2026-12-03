"""由 JSON 说明生成 Origin 工程（.opju）。故意写成独立文件（只需要 originpro 与 pandas），同一份代码可以：
  * 由 XAFSmith 通过外部 Python 的 originpro 调用（本机装有 Origin 2021 及以上）；或
  * 在 Origin 内置 Python 中运行：脚本窗口输入  run -pyf "<导出目录>/build_origin.py"
    （XAFSmith 找不到 originpro 时，只写出数据与这个脚本）。

图层格式参照作者的 Origin 工程（IrCoOx_Ir_XANES.opju）：图层 25 × 19 cm、Arial 32 pt（坐标轴标题、刻度、图例）、
坐标轴 2 pt、四边框（上、右框线无刻度、无数字）、开启抗锯齿、刻度朝外、主刻度间一个次刻度、数据线 3.5 pt（其余 3 pt）、图例无边框。

spec = {"out": ".../xxx.opju", "style": {...}, "graphs": [{
    "book": "fig_xanes", "csv": ".../fig_xanes.csv",
    "columns": [{"name", "long", "units", "axis"}],  # 依次 X1, Y1, X2, Y2 …；趋势图每条曲线 X、Y、E 三列（axis="E" = y 误差）
    "lines": [{"x": 0, "y": 1, "color": "#1E5FBF", "width": 3.5, "dash": 0, "legend": "IrO\\-(2)"}],
               # 趋势图另有 "symbol": true（线 + 符号）与 "yerr": 误差列序号（0 起）
    "xlabel": "...", "ylabel": "...",                 # Origin 富文本（\\+() 上标、\\-() 下标、\\x(hhhh) 字符）
    "xlim": [lo, hi], "ylim": [lo, hi], "xinc": 10, "yinc": 0.5,
    "hide_y": false, "legend_pos": "tl" | "tr", "png": null | ".../xxx.png"}]}
"""
from __future__ import annotations

from xafsmith import logs
import json
import os
import sys


def _lt(op, lay, expr):
    lay.lt_exec(f"double __xs = {expr};")
    return float(op.lt_float("__xs"))


def _minors(nb):
    """色标的次级数：nb（色带数）能被 m+1 整除且主级数 nb/(m+1) ≤ 10 的第一个 m（4、3、2、1），否则 0"""
    return next((m for m in (4, 3, 2, 1) if nb % (m + 1) == 0 and nb // (m + 1) <= 10), 0)


def _rgb(hex_):
    h = hex_.lstrip("#")
    return f"color({int(h[0:2], 16)},{int(h[2:4], 16)},{int(h[4:6], 16)})"


def _build_contour(g, op, st, font, fs, W, H, left, top):
    """矩阵等高线图（H5）。g：type="contour"、matrix_csv（行 = R、列 = k，无表头）、xymap = [k0, k1, r0, r1]、
    levels（等间距边界）、colors（每个色带一个 #RRGGBB，数量 = len(levels) − 1）、maxima（[[k, R], …]，可空）、
    label、xlabel / ylabel（Origin 富文本）、xlim / ylim、png。数值与颜色全部来自 matplotlib 图，Origin 不另算。
    不用会弹对话框的 LabTalk（如 type -b）：隐藏的 Origin 会卡死。"""
    import numpy as np
    import pandas as pd
    mat = np.loadtxt(g["matrix_csv"], delimiter=",", ndmin=2, encoding="utf-8")
    ms = op.new_sheet("m", lname=g["label"])
    ms.from_np(mat)
    ms.xymap = tuple(float(v) for v in g["xymap"])
    gp = op.new_graph(lname=g["label"], template="contour")
    gp.lt_exec("page.aa=1;")
    lay = gp[0]
    p = lay.add_plot(ms, colz=0, type="contour")
    lay.rescale()
    levels, cols = list(g["levels"]), list(g["colors"])
    nb = len(levels) - 1
    mn = _minors(nb)
    p.zlevels = {"minors": mn, "levels": levels[::mn + 1]}
    cmds = [f"layer.plot1.cmap.color{i + 1}={_rgb(c)}; layer.plot1.cmap.line{i + 1}=0; layer.plot1.cmap.label{i + 1}=0;"
            for i, c in enumerate(cols)]
    cmds.append(f"layer.plot1.cmap.line{nb + 1}=0; layer.plot1.cmap.label{nb + 1}=0;"
                f"layer.plot1.cmap.colorBelow={_rgb(cols[0])}; layer.plot1.cmap.colorAbove={_rgb(cols[-1])};")
    lay.lt_exec("".join(cmds))
    if g.get("maxima"):
        mx = op.new_sheet("w", lname=f"{g['label']} maxima")
        mx.from_df(pd.DataFrame({"k": [q[0] for q in g["maxima"]], "R": [q[1] for q in g["maxima"]]}))
        mx.cols_axis("XY")
        q = lay.add_plot(mx, coly=1, colx=0, type="s")
        q.color = "#FFFFFF"
        q.symbol_kind = st.get("contour_max_kind", 6)         # 6 = +
        q.symbol_size = st.get("contour_max_size", 24)
    (x0, x1), (y0, y1) = g["xlim"], g["ylim"]
    lay.lt_exec(f"layer.x.from={x0}; layer.x.to={x1}; layer.y.from={y0}; layer.y.to={y1};")
    lw_ax = st.get("axis_w", 2)
    tl = st.get("tick_len", 6)
    lay.lt_exec(
        f"layer.x.thickness={lw_ax}; layer.y.thickness={lw_ax}; layer.x2.thickness={lw_ax}; layer.y2.thickness={lw_ax};"
        f"layer.x.ticklength={tl}; layer.y.ticklength={tl}; layer.x2.ticklength={tl}; layer.y2.ticklength={tl};"
        "layer.x.minorTicks=1; layer.y.minorTicks=1;"
        "layer.x.showAxes=3; layer.y.showAxes=3; layer.x.showLabels=1; layer.y.showLabels=1;"
        "layer.x.ticks=10; layer.y.ticks=10; layer.x2.ticks=0; layer.y2.ticks=0;"
        f"layer.x.label.pt={fs}; layer.y.label.pt={fs};"
        f"layer.x.label.font=font({font}); layer.y.label.font=font({font});")
    xl = g.get("xlabel", "").replace('"', "'")
    yl = g.get("ylabel", "").replace('"', "'")
    lay.lt_exec(f'xb.text$="{xl}"; yl.text$="{yl}"; xb.fsize={fs}; yl.fsize={fs};'
                f"xb.font=font({font}); yl.font=font({font});")
    lay.lt_exec(f'Spectrum1.title$=""; Spectrum1.labels.size={fs}; Spectrum1.labels.font=font({font});')
    # 页面与色标：位置单位是页面像素（page.resx 像素 / 英寸）；页面右侧留出色标与数字的位置
    gap, right = st.get("contour_cb_gap", 0.8), st.get("contour_right", 9.5)
    res = _lt(op, lay, "page.resx") or 600.0
    pw, ph = (left + W + right) / 2.54 * res, (top + H + 4.2) / 2.54 * res
    # 图形页的宽高比被锁定（改宽度会按比例改高度）：先改宽度读出比例，高度不够时按比例加宽，只用宽度定页面
    gp.lt_exec(f"page.width={int(pw)};")
    ratio = _lt(op, lay, "page.height") / _lt(op, lay, "page.width")
    if ratio > 0 and ph / ratio > pw:
        gp.lt_exec(f"page.width={int(ph / ratio) + 1};")
    extra = max(0.0, _lt(op, lay, "page.height") / res * 2.54 - (top + H + 4.2))     # 比例锁定时页面偏高：多出的空白上下均分
    top += extra / 2
    lay.lt_exec(f"layer.unit=3; layer.left={left}; layer.top={top}; layer.width={W}; layer.height={H};")
    sl, st_, sh = int((left + W + gap) / 2.54 * res), int(top / 2.54 * res), int(H / 2.54 * res)
    for _ in range(3):                      # 页面 / 图层改动后色标位置会被 Origin 挪动：设置后读回，对不上就再设
        lay.lt_exec(f"Spectrum1.left={sl}; Spectrum1.top={st_}; Spectrum1.height={sh};")
        if abs(_lt(op, lay, "Spectrum1.left") - sl) < 2:
            break
    lay.lt_exec("label -r legend;")
    if g.get("png"):
        try:
            gp.save_fig(g["png"], width=1600)
        except Exception:  # noqa: BLE001
            logs.log.warning("origin_builder._build_contour 出错（已忽略或已提示）：%s", g.get("png"), exc_info=True)


def build(spec, op=None, show=False):
    import pandas as pd
    if op is None:
        import originpro as op
    if getattr(op, "oext", False):
        op.set_show(show)
    op.new()
    st = spec.get("style", {})
    font = st.get("font", "Arial")
    fs = st.get("fsize", 32)
    W, H = st.get("layer_w", 25.0), st.get("layer_h", 19.0)
    left, top = st.get("left", 4.8), st.get("top", 1.25)
    for g in spec["graphs"]:
        if g.get("type") == "contour":          # H5：小波等高线图（矩阵 + 逐级颜色），见 _build_contour
            _build_contour(g, op, st, font, fs, W, H, left, top)
            continue
        df = pd.read_csv(g["csv"])
        wb = op.new_book("w", lname=g["book"])
        wks = wb[0]
        wks.name = g["book"][:31]
        wks.from_df(df)
        for i, c in enumerate(g["columns"]):
            wks.set_label(i, c.get("long", ""), "L")
            if c.get("units"):
                wks.set_label(i, c["units"], "U")
        wks.cols_axis("".join(c.get("axis") or ("X" if c["name"].startswith("X") else "Y") for c in g["columns"]))
        gp = op.new_graph(lname=g["book"], template="line")
        gp.lt_exec("page.aa=1;")                 # 抗锯齿（曲线与文字平滑）
        lay = gp[0]
        entries = []
        for ln in g["lines"]:
            if ln.get("symbol"):                 # C2 趋势图：线 + 符号，可带 y 误差列
                kw = dict(colyerr=ln["yerr"]) if ln.get("yerr") is not None else {}
                p = lay.add_plot(wks, coly=ln["y"], colx=ln["x"], type="y", **kw)
                p.symbol_size = st.get("symbol_size", 14)
                p.symbol_kind = st.get("symbol_kind", 2)         # 2 = 圆点
                # Origin 10.4 实测：0 = 实心（与线同色）、1 = 空心；originpro 文档写的 “1 = solid” 不对
                p.symbol_interior = st.get("symbol_interior", 0)
                # 误差棒线宽（st["errbar_w"]）与端帽宽（st["cap_w"]）：LabTalk / originpro 写法未能查证，这里不改格式（未验证）
            else:
                p = lay.add_plot(wks, coly=ln["y"], colx=ln["x"], type="l")
            p.color = ln["color"]
            sname = lay.obj.GetStrProp(p._format_property("name"))
            lay.lt_exec(f"set {sname} -w {int(round(ln.get('width', 3.0) * 500))}; set {sname} -d {int(ln.get('dash', 0))};")
            if ln.get("legend"):
                # \l(i) 是图层里数据图的序号：带 y 误差列的曲线另占一个误差棒图，不能用曲线序号
                entries.append(f"\\l({p.index() + 1}) {ln['legend']}")
        # 图层尺寸与位置（cm），页面贴合图层
        lay.lt_exec(f"layer.unit=3; layer.left={left}; layer.top={top}; layer.width={W}; layer.height={H};")
        (x0, x1), (y0, y1) = g["xlim"], g["ylim"]
        lay.lt_exec(f"layer.x.from={x0}; layer.x.to={x1}; layer.y.from={y0}; layer.y.to={y1};")
        if g.get("xinc"):
            lay.lt_exec(f"layer.x.inc={g['xinc']};")
        if g.get("yinc"):
            lay.lt_exec(f"layer.y.inc={g['yinc']};")
        lw_ax = st.get("axis_w", 2)
        tl = st.get("tick_len", 6)
        lay.lt_exec(
            f"layer.x.thickness={lw_ax}; layer.y.thickness={lw_ax}; layer.x2.thickness={lw_ax}; layer.y2.thickness={lw_ax};"
            f"layer.x.ticklength={tl}; layer.y.ticklength={tl}; layer.x2.ticklength={tl}; layer.y2.ticklength={tl};"
            "layer.x.minorTicks=1; layer.y.minorTicks=1;"
            "layer.x.showAxes=3; layer.y.showAxes=3; layer.x.showLabels=1; layer.y.showLabels=1;"
            "layer.x.ticks=10; layer.y.ticks=10; layer.x2.ticks=0; layer.y2.ticks=0;"
            f"layer.x.label.pt={fs}; layer.y.label.pt={fs};"
            f"layer.x.label.font=font({font}); layer.y.label.font=font({font});")
        if g.get("hide_y"):
            lay.lt_exec("layer.y.showLabels=0; layer.y.ticks=0;")
        xl = g.get("xlabel", "").replace('"', "'")
        yl = g.get("ylabel", "").replace('"', "'")
        lay.lt_exec(f'xb.text$="{xl}"; yl.text$="{yl}"; xb.fsize={fs}; yl.fsize={fs};'
                    f"xb.font=font({font}); yl.font=font({font});")
        if entries:
            leg = "%(CRLF)".join(e.replace('"', "'") for e in entries)
            lay.lt_exec(f'legend -r; legend.text$="{leg}"; legend.fsize={fs}; legend.font=font({font}); legend.showframe=0;')
            # legend.x / legend.y 是中心，legend.dx / legend.dy 是宽高（坐标轴单位）
            w_, h_ = abs(_lt(op, lay, "legend.dx")), abs(_lt(op, lay, "legend.dy"))
            mx, my = 0.035 * (x1 - x0), 0.035 * (y1 - y0)
            cx = x0 + mx + w_ / 2 if g.get("legend_pos", "tr") == "tl" else x1 - mx - w_ / 2
            lay.lt_exec(f"legend.x={cx}; legend.y={y1 - my - h_ / 2};")
        else:                                    # 没有图例文字时删掉 Origin 自动生成的 “line 1 …” 图例
            lay.lt_exec("label -r legend;")
        # 页面大小：图层四周留出坐标轴标题的位置（与参照工程相同：约 A4 横向宽）
        try:
            res = _lt(op, lay, "page.resx") or 600.0
            pw = (left + W + 1.6) / 2.54 * res
            ph = (top + H + 4.2) / 2.54 * res
            gp.lt_exec(f"page.width={int(pw)}; page.height={int(ph)};")
            lay.lt_exec(f"layer.unit=3; layer.left={left}; layer.top={top}; layer.width={W}; layer.height={H};")
        except Exception:      # noqa: BLE001
            logs.log.warning("origin_builder.build 出错（已忽略或已提示）：%s", g.get("png"), exc_info=True)
        if g.get("png"):
            try:
                gp.save_fig(g["png"], width=1600)
            except Exception:  # noqa: BLE001
                logs.log.warning("origin_builder.build 出错（已忽略或已提示）：%s", g.get("png"), exc_info=True)
    op.save(spec["out"])
    return spec["out"]


if __name__ == "__main__":
    # Origin 内置 Python：run -pyf "path/build_origin.py"（spec.json 在同一文件夹）
    here = os.path.dirname(os.path.abspath(__file__ if "__file__" in globals() else sys.argv[0]))
    with open(os.path.join(here, "spec.json"), encoding="utf-8") as f:
        build(json.load(f))

"""把“图片导出”中的图写成 Origin 工程（.opju）。

做法同 PeakForge：先写数据（CSV，每条曲线一对 X/Y 列）与说明（spec.json），再用 originpro 生成 .opju
（这些中间文件写在临时文件夹，完成后删除，导出文件夹里只留 .opju）；本机没有 originpro（或没装 Origin）时，只写出数据与 build_origin.py，在 Origin 的脚本窗口运行
    run -pyf "<导出目录>/build_origin.py"
即可得到同样的工程。曲线、颜色、线型、坐标轴范围与标题都取自当前预览的图；字号、线宽、图层尺寸按参照工程统一设置
（见 origin_builder.py 开头）。
"""
from __future__ import annotations

from xafsmith import logs
import json
import re
import shutil
from pathlib import Path

import numpy as np
import pandas as pd

STYLE = dict(layer_w=25.0, layer_h=19.0, left=4.8, top=1.25, font="Arial", fsize=32, axis_w=2, tick_len=6,
             lw_main=3.5, lw_other=3.0,
             # C2 趋势图（误差棒线 = 坐标轴线宽 2 pt；端帽总宽 16 pt；符号 14 pt 实心同色）。
             # 符号大小 / 形状 / 实心用 originpro 文档里的 Plot 属性；误差棒线宽与端帽宽的 LabTalk 写法未能查证 → 只记录在 spec 里，
             # origin_builder 不据此改格式（未验证，见 origin_builder 的说明）
             symbol_size=14, symbol_kind=2, symbol_interior=0, errbar_w=2, cap_w=16)

_SUB = str.maketrans("₀₁₂₃₄₅₆₇₈₉₊₋", "0123456789+-")
_SUP = str.maketrans("⁰¹²³⁴⁵⁶⁷⁸⁹⁺⁻", "0123456789+-")


def originpro_available() -> bool:
    try:
        import originpro  # noqa: F401
        return True
    except Exception:       # noqa: BLE001
        logs.log.debug("origin_export.originpro_available 出错（已忽略或已提示）", exc_info=True)
        return False


def _uni(s):
    """非 ASCII 字符写成 Origin 的 \\x(hhhh)（避免经 COM 传递时的编码问题）"""
    return "".join(c if ord(c) < 128 else f"\\x({ord(c):04X})" for c in s)


def origin_text(s: str) -> str:
    """matplotlib 文本 → Origin 富文本：$^{..}$ → \\+(..)，$_{..}$ → \\-(..)，Unicode 上下标同样处理"""
    s = str(s)

    def math(m):
        t = m.group(1)
        t = re.sub(r"\^\{([^}]*)\}", lambda x: "\\+(" + x.group(1) + ")", t)
        t = re.sub(r"_\{([^}]*)\}", lambda x: "\\-(" + x.group(1) + ")", t)
        t = re.sub(r"\^(\w)", lambda x: "\\+(" + x.group(1) + ")", t)
        t = re.sub(r"_(\w)", lambda x: "\\-(" + x.group(1) + ")", t)
        return t.replace("\\mathrm", "").replace("{", "").replace("}", "")
    s = re.sub(r"\$([^$]*)\$", math, s)
    s = re.sub(r"[₀-₉₊₋]+", lambda m: "\\-(" + m.group(0).translate(_SUB) + ")", s)
    s = re.sub(r"[⁰-⁹⁺⁻¹²³]+", lambda m: "\\+(" + m.group(0).translate(_SUP) + ")", s)
    return _uni(s)


def _hex(c):
    from matplotlib.colors import to_hex
    return to_hex(c).upper()


def _inc(ax, which):
    t = ax.get_xticks() if which == "x" else ax.get_yticks()
    t = np.asarray(t, float)
    if len(t) < 2:
        return None
    inc = float(np.round(np.median(np.diff(t)), 10))
    # Origin 图层上刻度数字是 32 pt，横轴最多放约 6 个主刻度（4–5 位数字的能量轴否则会互相重叠）
    lo, hi = ax.get_xlim() if which == "x" else ax.get_ylim()
    maxn = 6 if which == "x" else 8
    for mult in (2, 2.5, 2, 2):
        if inc > 0 and abs(hi - lo) / inc > maxn:
            inc = float(np.round(inc * mult, 10))
    return inc


def _legend_side(ax, lines):
    """图例放在左上还是右上：取两侧（各占横轴 35%）中曲线最高点较低的一侧，避免压住白线 / 主峰"""
    x0, x1 = ax.get_xlim()
    w = 0.35 * (x1 - x0)
    tops = []
    for lo, hi in ((x0, x0 + w), (x1 - w, x1)):
        m = -np.inf
        for ln in lines:
            x = np.asarray(ln.get_xdata(), float)
            y = np.asarray(ln.get_ydata(), float)
            sel = (x >= lo) & (x <= hi) & np.isfinite(y)
            if sel.any():
                m = max(m, float(y[sel].max()))
        tops.append(m)
    return "tl" if tops[0] < tops[1] else "tr"


def _errorbar_parts(ax):
    """ErrorbarContainer → ({数据线 id: yerr 数组或 None}, {端帽线 id}, {数据线 id: 图例文字})。
    errorbar 的 label 在容器上，数据线本身是 “_” 开头的名字，图例文字要从容器取。
    yerr 由误差棒竖线段还原：(上端 − 下端) / 2（对称误差；没有竖线 = 该线无误差棒）。点数对不上时不给 yerr。"""
    from matplotlib.container import ErrorbarContainer
    data, caps, labels = {}, set(), {}
    for c in ax.containers:
        if not isinstance(c, ErrorbarContainer):
            continue
        ln = c.lines[0]
        if ln is None:
            continue
        caps.update(id(x) for x in (c.lines[1] or ()))
        yerr = None
        bars = c.lines[2] or ()
        if len(bars):
            seg = bars[0].get_segments()
            if len(seg) == len(np.atleast_1d(ln.get_xdata())):
                yerr = np.array([(s[1][1] - s[0][1]) / 2 if len(s) >= 2 else np.nan for s in seg], float)
                if not np.isfinite(yerr).any():
                    yerr = None
        data[id(ln)] = yerr
        lab = c.get_label()
        if lab and not str(lab).startswith("_"):
            labels[id(ln)] = str(lab)
    return data, caps, labels


def _even(v, what):
    v = np.asarray(v, float)
    d = np.diff(v)
    if len(v) < 2 or not np.allclose(d, d[0], rtol=1e-9, atol=0):
        raise ValueError(f"{what}网格不等间距，Origin 矩阵等高线需要等间距 / the {what} grid is not evenly spaced")
    return float(v[0]), float(v[-1])


def _contour_graph(cont, out_dir, book, ax, png):
    """pubfig.wavelet_fig 给等高线坐标轴挂的数据 → contour graph 说明；矩阵（行 = R、列 = k，无表头）写成 CSV"""
    k, r, W = cont["k"], cont["r"], cont["W"]
    k0, k1 = _even(k, "k ")
    r0, r1 = _even(r, "R ")
    if W.shape != (len(r), len(k)):
        raise ValueError(f"小波矩阵形状 {W.shape} 与网格 ({len(r)}, {len(k)}) 不符 / wavelet matrix shape does not match the grid")
    csv = Path(out_dir) / f"{book}_matrix.csv"
    np.savetxt(csv, W, delimiter=",", encoding="utf-8")
    return dict(type="contour", book=book, label=cont.get("label") or book, matrix_csv=str(csv.resolve()),
                xymap=[k0, k1, r0, r1], levels=list(cont["levels"]), colors=list(cont["colors"]),
                maxima=[list(p) for p in cont.get("maxima", [])],
                xlabel=origin_text(ax.get_xlabel()), ylabel=origin_text("R (Å)"),
                xlim=[k0, k1], ylim=[r0, float(cont["rmax"])],
                png=str((Path(out_dir) / f"{book}_origin.png").resolve()) if png else None)


def _book(name, ai, n):
    """工作簿 / 矩阵 CSV 名（≤ 28 字符）：多图时先截名字再加 _序号，长名字下各图不会截成同一个名字"""
    base = re.sub(r"[^\w]+", "_", name)
    if n == 1:
        return base[:28]
    sfx = f"_{ai + 1}"
    return base[:28 - len(sfx)] + sfx


def figure_spec(fig, out_dir, name, kind="", png=False):
    """从 matplotlib 图取曲线与坐标轴，写 CSV，返回 builder 用的说明（每个坐标轴一张 Origin 图）"""
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    graphs = []
    axes = [a for a in fig.axes if a.get_label() != "<colorbar>"]
    for ai, ax in enumerate(axes):
        cont = getattr(ax, "_xafsmith_contour", None)
        if cont is not None:                      # H5：小波等高线图 → 一张 Origin 等高线图（矩阵 + 逐级颜色）
            book = _book(name, ai, len(axes))
            graphs.append(_contour_graph(cont, out_dir, book, ax, png))
            continue
        ebar, caps, ebar_labels = _errorbar_parts(ax)          # C2：误差棒图的端帽线不是曲线；数据线即使只有 2 个点也保留
        lines = [ln for ln in ax.get_lines()
                 if id(ln) not in caps and (len(np.atleast_1d(ln.get_xdata())) > 2 or id(ln) in ebar)]
        if not lines:
            continue
        book = _book(name, ai, len(axes))
        cols, data, spec_lines = [], {}, []
        # XANES：预览图横轴是 E − E0，Origin 工程里一律用能量 E（eV）
        shift = 0.0
        m = re.match(r"^E\s*[−-]\s*([\d.]+)\s*\(eV\)", ax.get_xlabel())
        if kind in ("xanes", "deriv") and m:
            shift = float(m.group(1))
            xlab = "Energy (eV)"
        else:
            xl = ax.get_xlabel()
            if not xl and kind == "trend":       # 趋势图共用横轴，只有最下面的面板有横轴标题；Origin 里每张图都要
                xl = next((a.get_xlabel() for a in axes if a.get_xlabel()), "")
            xlab = origin_text(xl)
        for i, ln in enumerate(lines):
            x = np.asarray(ln.get_xdata(), float) + shift
            y = np.asarray(ln.get_ydata(), float)
            lab = ln.get_label()
            if lab.startswith("_") and id(ln) in ebar_labels:
                lab = ebar_labels[id(ln)]
            legend = "" if lab.startswith("_") else origin_text(lab)
            cx, cy = f"X{i + 1}", f"Y{i + 1}"
            data[cx], data[cy] = pd.Series(x), pd.Series(y)
            ix = len(cols)                     # 无误差棒的图：x = 2i、y = 2i+1（与 C2 之前相同）
            cols += [dict(name=cx, long=xlab), dict(name=cy, long=legend or f"line {i + 1}")]
            extra = {}
            if ebar.get(id(ln)) is not None:
                ce = f"E{i + 1}"
                data[ce] = pd.Series(ebar[id(ln)])
                cols.append(dict(name=ce, long=(legend or f"line {i + 1}") + " yErr", axis="E"))
                extra["yerr"] = ix + 2
            if id(ln) in ebar:                  # 误差棒图：点 + 线（实心同色符号）
                extra["symbol"] = True
            ls = ln.get_linestyle()
            dash = {"--": 1, ":": 2, "-.": 3}.get(ls, 0)
            main = ls in ("-", "solid") and ln.get_linewidth() >= 0.9 * max(l_.get_linewidth() for l_ in lines)
            spec_lines.append(dict(x=ix, y=ix + 1, color=_hex(ln.get_color()), dash=dash, legend=legend,
                                   width=STYLE["lw_main"] if main else STYLE["lw_other"], **extra))
        df = pd.DataFrame(data)
        csv = out_dir / f"{book}.csv"
        df.to_csv(csv, index=False, encoding="utf-8")
        # 归一化 XANES：纵轴不画刻度与刻度数字（保留轴线与轴标题）；导数图只在错开时隐藏（数值无意义）
        hide_y = kind == "xanes" or (kind == "deriv" and "offset" in ax.get_ylabel())
        xlim = [float(v) + shift for v in ax.get_xlim()]
        xinc = _inc(ax, "x")
        if shift and xinc:          # 能量轴范围取整到刻度间隔的整数倍
            step = xinc / 2
            xlim = [float(np.floor(xlim[0] / step) * step), float(np.ceil(xlim[1] / step) * step)]
        graphs.append(dict(book=book, csv=str(csv.resolve()), columns=cols, lines=spec_lines,
                           xlabel=xlab, ylabel=origin_text(ax.get_ylabel().replace(" (offset)", "")),
                           xlim=xlim, ylim=[float(v) for v in ax.get_ylim()],
                           xinc=xinc, yinc=_inc(ax, "y"), hide_y=hide_y,
                           legend_pos=_legend_side(ax, lines),
                           png=str((out_dir / f"{book}_origin.png").resolve()) if png else None))
    return dict(out=str((out_dir / f"{name}.opju").resolve()), style=STYLE, graphs=graphs)


def write_script(spec, out_dir):
    out_dir = Path(out_dir)
    (out_dir / "spec.json").write_text(json.dumps(spec, ensure_ascii=False, indent=1), encoding="utf-8")
    dst = out_dir / "build_origin.py"
    shutil.copy(Path(__file__).with_name("origin_builder.py"), dst)
    (out_dir / "README_Origin.txt").write_text(
        "在 Origin 中打开脚本窗口（窗口 → 脚本窗口 / Window > Script Window），输入并回车：\n"
        f'    run -pyf "{dst.resolve()}"\n'
        f"生成的工程：{spec['out']}\n\n"
        "Open Origin, then in the Script Window run:\n"
        f'    run -pyf "{dst.resolve()}"\n'
        f"The project is saved to: {spec['out']}\n", encoding="utf-8")
    return dst


KIND_TAG = {"xanes": "XANES", "deriv": "dXANES", "chik": "chik", "chir": "chiR", "trend": "trend", "wavelet": "WT"}


def export_stem(name, kind="", samples=()):
    """Origin 工程（与所在文件夹）的名字：文件名 + 图的种类 + 样品（最多 3 个，其余记为 +n），经 services.safe 清洗。
    换一种图或另一组样品再导出时名字不同，不会覆盖前一次的导出。"""
    from xafsmith.services import safe
    samples = [safe(s_) for s_ in samples]
    samples = [s_ for s_ in samples if s_]
    part = "-".join(samples[:3]) + (f"+{len(samples) - 3}" if len(samples) > 3 else "")
    bits = [safe(name) or "figure", KIND_TAG.get(kind, safe(kind)), part]
    return "_".join(b for b in bits if b)[:80].rstrip("_.-")


def unique_dir(root, stem):
    """root/stem；已存在时依次试 stem_2、stem_3 …（不覆盖已有的导出）"""
    root = Path(root)
    d, n = root / stem, 2
    while d.exists():
        d, n = root / f"{stem}_{n}", n + 1
    return d


def _export_script(fig, out_dir, name, kind, png, reason=None):
    spec = figure_spec(fig, out_dir, name, kind, png)
    if not spec["graphs"]:
        raise ValueError("图中没有可导出的曲线")
    script = write_script(spec, out_dir)
    return dict(mode="script", opju=None, script=str(script), folder=str(out_dir.resolve()), reason=reason)


def export(fig, out_dir, name, kind="", use_originpro=None, png=False):
    """返回 dict(mode="originpro"|"script", opju, script, folder, reason)。
    originpro 模式：数据 CSV、spec.json 与 build_origin.py 写在临时文件夹，工程建好后删除，out_dir 里只留 <name>.opju
    （png=True 时另有 <book>_origin.png）。script 模式（没有 originpro）：数据与脚本写在 out_dir，在 Origin 里运行后生成工程，reason 为 None。
    use_originpro=None（自动判断）时，originpro 路线建工程失败（例如 Origin 没装或启动不了）会回退到 script 模式，
    reason 为 “类型名: 消息”；调用方显式传 use_originpro=True 时照旧抛出。"""
    out_dir = Path(out_dir)
    auto = use_originpro is None
    if auto:
        use_originpro = originpro_available()
    if not use_originpro:
        return _export_script(fig, out_dir, name, kind, png)
    import tempfile
    work = Path(tempfile.mkdtemp(prefix="xafsmith_origin_"))
    fallback = None
    try:
        spec = figure_spec(fig, work, name, kind, False)
        if not spec["graphs"]:
            raise ValueError("图中没有可导出的曲线")
        out_dir.mkdir(parents=True, exist_ok=True)
        spec["out"] = str((out_dir / f"{name}.opju").resolve())
        if png:
            for g in spec["graphs"]:
                g["png"] = str((out_dir / f"{g['book']}_origin.png").resolve())
        try:
            import originpro as op
            from . import origin_builder
            try:
                origin_builder.build(spec, op)
            finally:
                try:
                    op.exit()
                except Exception:   # noqa: BLE001
                    logs.log.debug("origin_export.export 出错（已忽略或已提示）", exc_info=True)
        except Exception as ex:     # noqa: BLE001  自动判断时回退到 script 模式
            if not auto:
                raise
            logs.log.warning("origin_export.export：建 Origin 工程失败，回退为数据与脚本：%s", name, exc_info=True)
            fallback = f"{type(ex).__name__}: {ex}"
    except BaseException:
        if out_dir.is_dir() and not any(out_dir.iterdir()):
            out_dir.rmdir()                      # 失败时不留空文件夹
        raise
    finally:
        shutil.rmtree(work, ignore_errors=True)
    if fallback is not None:
        Path(spec["out"]).unlink(missing_ok=True)      # 半成品工程不留（只删本次的，不动文件夹里别的工程）
        return _export_script(fig, out_dir, name, kind, png, reason=fallback)
    return dict(mode="originpro", opju=spec["out"], script=None, folder=str(out_dir.resolve()), reason=None)

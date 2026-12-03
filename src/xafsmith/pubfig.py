"""pubfig —— 期刊风格出图：统一字体、线宽、尺寸与配色，导出 600 dpi TIFF/PNG 与矢量 SVG/PDF。

尺寸（宽 × 高，英寸）：单栏 85 mm、1.5 栏 120 mm、双栏 178 mm；另有 16:9 汇报尺寸（2666×1500 像素）。
字体 Arial（无则 DejaVu Sans）；配色为色盲友好的 Okabe–Ito 色板；坐标轴标签用英文（期刊通用）。
R 空间图的横轴一律注明 “not phase-corrected”。每张图同时写出一个 .txt 图注（样品、边、模式、处理参数）。
"""
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt      # noqa: E402
import numpy as np                   # noqa: E402

from . import defaults               # noqa: E402

SIZES = {
    "单栏 85 mm": dict(w=3.35, h=2.6, font=8, lw=1.0),
    "1.5 栏 120 mm": dict(w=4.72, h=3.3, font=8, lw=1.0),
    "双栏 178 mm": dict(w=7.0, h=3.0, font=8, lw=1.0),
    "汇报 16:9": dict(w=13.333, h=7.5, font=18, lw=2.2),
}
SLIDE_SIZE = "汇报 16:9"            # SIZES 的键（语言无关；界面显示名另行翻译）
COLORS = ["#000000", "#0072B2", "#D55E00", "#009E73", "#CC79A7", "#E69F00", "#56B4E9", "#F0E442"]
RLABEL = "R (Å, not phase-corrected)"

# 配色方案（命名与配色同 PeakForge：六个风景家族，每族四种）。
# mono：同一色相由深到浅，适合同一系列样品（如不同价态、不同时间点）；poly：色相分明；soft：低饱和、适合印刷；
# cvd：色盲友好。refs：参比 / 标样（金属箔等）的颜色——参照作者 Origin 工程：样品用彩色，标样用灰色。
_GREY = ["#808080", "#C0C0C0", "#A0A0A0", "#606060"]
FAMILIES = {"waters": ("水域", "Waters"), "forests": ("森林", "Forests"), "earth": ("大地", "Earth"),
            "skies": ("天穹", "Skies"), "stone": ("山岩", "Stone"), "fields": ("原野", "Fields")}
KIND_NAMES = {"mono": ("单色渐变", "monochrome"), "poly": ("多色对比", "contrast"), "soft": ("柔和", "soft"),
              "cvd": ("色盲友好", "colour-blind safe")}


def _m(stops):
    """单色：取深到浅的中间 5 档"""
    return stops[1:6]


_RAW = [  # (键, 家族, 类型, 中文, 英文, 颜色)
    ("glacier", "waters", "mono", "冰川", "Glacier", ["#1E5FBF", "#4F83CF", "#709BD9", "#92B3E4", "#B3CCEF"]),
    ("fjord", "waters", "mono", "峡湾", "Fjord", _m(["#0F3D56", "#1F5673", "#2E6F8E", "#5FA3BF", "#A9D3E2", "#DCEFF5"])),
    ("lagoon", "waters", "mono", "泻湖", "Lagoon", _m(["#0B4F4C", "#126B67", "#2A9D8F", "#76C7B7", "#B8E3D6", "#E3F4EE"])),
    ("abyss", "waters", "mono", "深海", "Abyss", _m(["#141E46", "#22306A", "#3B4E92", "#6878B8", "#A3AEDB", "#D6DBF1"])),
    ("moss", "forests", "mono", "苔原", "Moss", _m(["#2E3820", "#4A5A30", "#6B7D45", "#9AAA68", "#C6D09A", "#E6EBCF"])),
    ("pinewood", "forests", "mono", "松林", "Pinewood", _m(["#16301F", "#244A33", "#3A6B4F", "#6E9C80", "#A8C8B3", "#DCEBE1"])),
    ("bamboo", "forests", "soft", "竹林", "Bamboo", ["#4E8B57", "#2F6B6B", "#A8C686", "#D9C77A", "#7FA7A0", "#6B7F3A", "#8C6F4E"]),
    ("rainforest", "forests", "poly", "雨林", "Rainforest", ["#1B6E58", "#D08C2E", "#3E7CB1", "#A2456E", "#6A994E", "#C25B3F", "#4C9A9A", "#8F7FC0"]),
    ("desert", "earth", "mono", "沙漠", "Desert", _m(["#5A3A20", "#7A4E2D", "#B07A45", "#D4A373", "#E9C99A", "#F5E6CA"])),
    ("canyon", "earth", "mono", "峡谷", "Canyon", _m(["#4F2116", "#6B2E1F", "#A4452C", "#CF7445", "#E4A47C", "#F3D3BC"])),
    ("loess", "earth", "soft", "黄土", "Loess", ["#A07A3B", "#7B6A4F", "#C9B07A", "#D9A066", "#8C8C5A", "#B5835A", "#6E5B44"]),
    ("badlands", "earth", "poly", "恶地", "Badlands", ["#A4452C", "#4F6D7A", "#C6893F", "#7E6B8F", "#A9A34E", "#5C4033", "#D28A7C", "#3F5E5A"]),
    ("dawn", "skies", "soft", "晨曦", "Dawn", ["#E08E6D", "#9AA8D8", "#E59BAA", "#F2C38F", "#B79CCF", "#7FB3C8", "#F0A9A0", "#C9B6E4"]),
    ("dusk", "skies", "poly", "暮色", "Dusk", ["#3B2C5A", "#D56E6B", "#6D3F79", "#EDA06A", "#A5507A", "#F4C987", "#4E5D94", "#C98BB0"]),
    ("aurora", "skies", "poly", "极光", "Aurora", ["#1F9E89", "#3E4A89", "#6CCE59", "#7B4FA8", "#2C728E", "#B4DE2C", "#482878", "#35B779"]),
    ("twilight", "skies", "mono", "薄暮", "Twilight", _m(["#1E2540", "#2E3A59", "#4F5D85", "#7F86B0", "#A9A6CC", "#DCD7EC"])),
    ("basalt", "stone", "mono", "玄武（灰度）", "Basalt (greyscale)", ["#000000", "#4F555C", "#7B8189", "#AEB2B8", "#C8CBD0"]),
    ("granite", "stone", "mono", "花岗", "Granite", _m(["#3A3331", "#4A4341", "#7A6E6A", "#A8988F", "#C9B9AF", "#EAE0DA"])),
    ("slate", "stone", "mono", "板岩", "Slate", _m(["#1C262B", "#263238", "#455A64", "#607D8B", "#90A4AE", "#D5DEE2"])),
    ("highland", "stone", "soft", "高地（Tol 柔和）", "Highland (Tol muted)", ["#332288", "#88CCEE", "#44AA99", "#117733", "#999933", "#DDCC77", "#CC6677", "#882255"]),
    ("lavender", "fields", "mono", "薰衣草田", "Lavender", _m(["#2E1F47", "#3E2A5C", "#6A4C93", "#9A7BC2", "#C5B3E0", "#ECE5F6"])),
    ("meadow", "fields", "soft", "草甸", "Meadow", ["#5B8E7D", "#F4A259", "#8CB369", "#BC4B51", "#E9D16B", "#6C91BF", "#A27EA8", "#E0A890"]),
    ("autumn", "fields", "poly", "秋野", "Autumn", ["#9C2C2C", "#E09F3E", "#3E5641", "#D1603D", "#A3A847", "#7B4B3A", "#C9A66B", "#5E7B8C"]),
    ("prairie", "fields", "cvd", "草原（Okabe–Ito）", "Prairie (Okabe–Ito)", ["#000000", "#0072B2", "#D55E00", "#009E73", "#CC79A7", "#E69F00", "#56B4E9"]),
]
PALETTES = {}
for _k, _fam, _kind, _zh, _en, _cs in _RAW:
    _fz, _fe = FAMILIES[_fam]
    PALETTES[_k] = dict(zh=f"{_fz} · {_zh}（{KIND_NAMES[_kind][0]}）", en=f"{_fe} · {_en} ({KIND_NAMES[_kind][1]})",
                        family=_fam, kind=_kind, colors=_cs, ramp=_kind == "mono",
                        refs=None if _k == "basalt" else _GREY)
DEFAULT_PALETTE = "glacier"
REF_PATTERN = r"foil|powder|metal|箔|标样|std|standard"


def default_refs(labels):
    """名称像参比 / 标样的谱（foil、powder、metal …）"""
    import re
    return [x for x in labels if re.search(REF_PATTERN, str(x), re.I)]


def series_colors(labels, palette="glacier", refs=()):
    """每条谱的 (颜色, 是否标样)。渐变色板按样品数在色带上均匀取色；有 refs 色的方案把标样画成灰色"""
    P = PALETTES.get(palette, PALETTES[DEFAULT_PALETTE])
    refs = set(refs or ())
    has_ref = bool(P.get("refs"))
    smp = [x for x in labels if not (has_ref and x in refs)]
    cs = P["colors"]
    if P.get("ramp") and 1 < len(smp) <= len(cs):
        idx = np.round(np.linspace(0, len(cs) - 1, len(smp))).astype(int)
        pick = [cs[i] for i in idx]
    else:
        pick = [cs[i % len(cs)] for i in range(len(smp))]
    out, i_s, i_r = [], 0, 0
    for x in labels:
        if has_ref and x in refs:
            out.append((P["refs"][i_r % len(P["refs"])], True))
            i_r += 1
        else:
            out.append((pick[i_s], False))
            i_s += 1
    return out


_ELEMENTS = set("""H He Li Be B C N O F Ne Na Mg Al Si P S Cl Ar K Ca Sc Ti V Cr Mn Fe Co Ni Cu Zn Ga Ge As Se Br Kr
Rb Sr Y Zr Nb Mo Tc Ru Rh Pd Ag Cd In Sn Sb Te I Xe Cs Ba La Ce Pr Nd Pm Sm Eu Gd Tb Dy Ho Er Tm Yb Lu Hf Ta W Re Os
Ir Pt Au Hg Tl Pb Bi Po At Rn Fr Ra Ac Th Pa U Np Pu Am Cm""".split())


def _is_formula(tok):
    """tok 是否像化学式（IrO2、Ta2O5、Co3O4、(NH4)2SO4、IrOx）：由元素符号、数字、x/δ、括号组成，且至少两个元素或带数字"""
    import re
    parts = re.findall(r"[A-Z][a-z]?|\d+(?:\.\d+)?|[xδ()]", tok)
    if "".join(parts) != tok or not tok[:1].isupper() and not tok.startswith("("):
        return False
    syms = [p for p in parts if p[:1].isupper()]
    return bool(syms) and all(p in _ELEMENTS for p in syms) and any(p[0].isdigit() for p in parts)


def chem(label, on=True):
    """化学式数字下标：IrO2 → IrO$_2$。按 空格 / - / _ 拆成词，只处理"像化学式"的词
    （IrO2 Batch 1 → IrO$_2$ Batch 1；Ir foil 1W1B、IrTa-100 不变）。"""
    import re
    label = str(label)
    if not on:
        return label

    def one(tok):
        if not _is_formula(tok):
            return tok
        return re.sub(r"(?<=[A-Za-z)])(\d+(?:\.\d+)?)", lambda m: "$_{" + m.group(1) + "}$", tok)
    return "".join(one(t) for t in re.split(r"([-_\s]+)", label))


def style(size="单栏 85 mm"):
    s = SIZES[size]
    plt.rcParams.update({
        "font.family": "sans-serif", "font.sans-serif": ["Arial", "Helvetica", "DejaVu Sans"],
        "font.size": s["font"], "axes.labelsize": s["font"], "xtick.labelsize": s["font"] - 1,
        "ytick.labelsize": s["font"] - 1, "legend.fontsize": s["font"], "axes.linewidth": 0.8 * s["lw"],
        "lines.linewidth": s["lw"],
        # 与导出的 Origin 工程一致：四边框线，刻度只在左、下（朝外），上、右框线无刻度，带次刻度
        "xtick.direction": "out", "ytick.direction": "out", "xtick.top": False, "ytick.right": False,
        "xtick.bottom": True, "ytick.left": True, "xtick.minor.visible": True, "ytick.minor.visible": True,
        "xtick.major.size": 0.4 * s["font"], "ytick.major.size": 0.4 * s["font"],
        "xtick.minor.size": 0.2 * s["font"], "ytick.minor.size": 0.2 * s["font"],
        "xtick.major.width": 0.8 * s["lw"], "ytick.major.width": 0.8 * s["lw"],
        "xtick.minor.width": 0.6 * s["lw"], "ytick.minor.width": 0.6 * s["lw"],
        "legend.frameon": False, "axes.prop_cycle": plt.cycler(color=COLORS), "axes.unicode_minus": False,
        "savefig.bbox": "tight", "savefig.pad_inches": 0.03, "mathtext.default": "regular",
    })
    return s


def _fig(size, ncols=1):
    s = style(size)
    # constrained 布局：坐标轴标题、图例都落在图内（预览按图尺寸显示，不再被裁切；导出尺寸即期刊栏宽）
    fig, axs = plt.subplots(1, ncols, figsize=(s["w"], s["h"]), layout="constrained")
    return fig, np.atleast_1d(axs), s


def _caption_group(g):
    fp = getattr(g, "ft_params", {}) or {}
    bp = getattr(g, "bkg_params", {}) or {}
    s = f"{g.label}: {g.element} {g.edge}-edge, {g.mode}, {getattr(g, 'nscans', 1)} scan(s)"
    if hasattr(g, "e0"):
        s += f", E0 = {g.e0:.2f} eV (max. of first derivative; calibration shift {getattr(g, 'e_shift', 0):+.2f} eV)"
    if bp:
        s += f", Rbkg = {bp.get('rbkg')} Å"
    if fp:
        s += (f", FT over k = {fp.get('kmin')}–{fp.get('kmax')} Å⁻¹ ({fp.get('window')} window, dk = {fp.get('dk')}),"
              f" k-weight {fp.get('kweight')}")
    return s


def _style_of(i, s, colors):
    """colors: series_colors() 的结果；标样线稍细（参照工程：样品 3.5 pt、标样 3 pt）"""
    if not colors:
        return {}
    c, ref = colors[i]
    return dict(color=c, lw=s["lw"] * (0.85 if ref else 1.0))


def xanes(groups, size="单栏 85 mm", xlim=(-20, 60), offset=0.0, relative=True, deriv=False, sub=True, colors=None):
    """归一化 XANES 叠加图（可错开）。relative=True 时横轴为 E − E0(第一条谱)。"""
    fig, (ax,), s = _fig(size)
    e_ref = groups[0].e0
    for i, g in enumerate(groups):
        x = g.energy - (e_ref if relative else 0)
        y = np.gradient(g.flat, g.energy) if deriv else g.flat
        ax.plot(x, y + i * offset, label=chem(g.label, sub), **_style_of(i, s, colors))
    x0 = (0 if relative else e_ref)
    ax.set_xlim(x0 + xlim[0], x0 + xlim[1])
    ax.set_xlabel(f"E − {e_ref:.1f} (eV)" if relative else "Energy (eV)")
    ax.set_ylabel("d(norm. μ)/dE" if deriv else "Normalized μ(E)" + (" (offset)" if offset else ""))
    ax.legend(loc="best")
    cap = "Normalized XANES. " + "; ".join(_caption_group(g) for g in groups)
    return fig, cap


def _fit_color(c, single=False):
    """拟合虚线的颜色逻辑：只有一条谱叠加拟合时用红色（数据黑/蓝，拟合红，最易分辨）；
    多条谱时每条拟合取"自己数据色加深"，一眼看出哪条拟合属于哪条数据；数据为黑 / 灰色时用红色。"""
    import colorsys
    from matplotlib.colors import to_rgb, to_hex
    rgb = to_rgb(c)
    h, l, sat = colorsys.rgb_to_hls(*rgb)
    if single or sat < 0.1:           # 单谱，或数据是黑 / 灰（参比）：拟合用红色
        return COLORS[2]
    return to_hex(colorsys.hls_to_rgb(h, max(0.0, l * 0.6), min(1.0, sat * 1.1)))


def _headroom(ax, fits, n):
    """叠加拟合后图例条目翻倍：上方留出空白，避免图例压住曲线"""
    if fits:
        lo, hi = ax.get_ylim()
        ax.set_ylim(lo, hi + (hi - lo) * 0.11 * (n + len(fits)))


def _fit_caption(groups, fits):
    out = ""
    for g in groups:
        f = (fits or {}).get(g.label)
        if f is not None:
            m = f["summ"]
            out += (f" Fit of {g.label} (model {m['model']}): k = {m['kmin']}–{m['kmax']} Å⁻¹, R = {m['rmin']}–{m['rmax']} Å,"
                    f" R-factor = {m['rfactor']:.4f}, N_idp = {m['n_idp']:.1f}, {m['nvarys']} variables.")
    return out


def chik(groups, size="单栏 85 mm", kweight=2, offset=0.0, kmax=None, sub=True, colors=None, fits=None):
    """fits: {谱名: 拟合 dict(curves, summ, model)}；给出时在对应谱上叠加拟合曲线（虚线）"""
    fig, (ax,), s = _fig(size)
    for i, g in enumerate(groups):
        line, = ax.plot(g.k, g.chi * g.k ** kweight + i * offset, label=chem(g.label, sub), **_style_of(i, s, colors))
        f = (fits or {}).get(g.label)
        if f is not None:
            c = f["curves"]
            ax.plot(c["kfit"], c["chifit"] * c["kfit"] ** kweight + i * offset, color=_fit_color(line.get_color(), len(fits) == 1),
                    ls="--", lw=0.9 * s["lw"], label=chem(g.label, sub) + " fit")
    if kmax:
        ax.set_xlim(0, kmax)
    ax.set_xlabel("k (Å$^{-1}$)")
    ax.set_ylabel(f"k$^{kweight}$χ(k) (Å$^{{-{kweight}}}$)" + (" (offset)" if offset else ""))
    ax.axhline(0, color="0.6", lw=0.5 * s["lw"])
    _headroom(ax, fits, len(groups))
    ax.legend(loc="best")
    return fig, (f"k$^{kweight}$-weighted EXAFS" + ("; dashed: EXAFS fit" if fits else "") + ". "
                 + "; ".join(_caption_group(g) for g in groups) + _fit_caption(groups, fits))


def chir(groups, size="单栏 85 mm", kweight=2, rmax=6.0, offset=0.0, show_re=False, sub=True, colors=None, fits=None):
    from larch import Group
    from larch.xafs import xftf
    fig, (ax,), s = _fig(size)
    for i, g in enumerate(groups):
        fp = dict(getattr(g, "ft_params", {}) or {})
        f = (fits or {}).get(g.label)
        if f is not None:        # 叠加拟合时，数据与拟合用同一套 FT 参数（拟合的 k 范围、窗口），否则两条曲线振幅不可比
            fp.update(kmin=f["summ"]["kmin"], kmax=f["summ"]["kmax"], dk=(f.get("model") or {}).get("dk", fp.get("dk", 1)),
                      window=(f.get("model") or {}).get("window", fp.get("window", defaults.FT["window"])))
        t = Group(k=g.k, chi=g.chi)
        xftf(t, kmin=fp.get("kmin", 3), kmax=fp.get("kmax", 12), dk=fp.get("dk", 1),
             window=fp.get("window", defaults.FT["window"]), kweight=kweight)
        line, = ax.plot(t.r, t.chir_mag + i * offset, label=chem(g.label, sub), **_style_of(i, s, colors))
        if show_re:
            ax.plot(t.r, t.chir_re + i * offset, color=line.get_color(), lw=0.6 * s["lw"], ls="--" if not fits else "-")
        if f is not None:
            c, md, sm = f["curves"], f.get("model") or {}, f["summ"]
            tf = Group(k=c["kfit"], chi=c["chifit"])
            xftf(tf, kmin=sm["kmin"], kmax=sm["kmax"], dk=md.get("dk", fp.get("dk", 1)),
                 window=md.get("window", fp.get("window", defaults.FT["window"])), kweight=kweight)
            fc = _fit_color(line.get_color(), len(fits) == 1)
            ax.plot(tf.r, tf.chir_mag + i * offset, color=fc, ls="--", lw=0.9 * s["lw"], label=chem(g.label, sub) + " fit")
            if show_re:
                ax.plot(tf.r, tf.chir_re + i * offset, color=fc, lw=0.6 * s["lw"], ls="--")
            ax.axvspan(sm["rmin"], sm["rmax"], color="0.93", lw=0, zorder=0)
    ax.set_xlim(0, rmax)
    _headroom(ax, fits, len(groups))
    ax.set_xlabel(RLABEL)
    ax.set_ylabel(f"|χ(R)| (Å$^{{-{kweight + 1}}}$)" + (" (offset)" if offset else ""))
    ax.legend(loc="best")
    return fig, (f"Fourier-transformed EXAFS (k$^{kweight}$-weighted, not phase-corrected"
                 + ("; thin lines: real part" if show_re else "")
                 + ("; dashed: EXAFS fit, shaded: fit window" if fits else "") + "). "
                 + "; ".join(_caption_group(g) for g in groups) + _fit_caption(groups, fits))


def fit(curves, summ, size="双栏 178 mm", kweight=2, rmax=6.0, model=None):
    """拟合图：左 k^n χ(k)，右 |χ(R)| 与 Re χ(R)，标出拟合窗口"""
    from larch import Group
    from larch.xafs import xftf
    fig, (a1, a2), s = _fig(size, 2)
    c = curves
    a1.plot(c["k"], c["chi"] * c["k"] ** kweight, color="k", label="data")
    a1.plot(c["kfit"], c["chifit"] * c["kfit"] ** kweight, color=COLORS[2], ls="--", label="fit")
    a1.set_xlim(max(0, summ["kmin"] - 0.5), summ["kmax"] + 0.5)
    a1.set_xlabel("k (Å$^{-1}$)"); a1.set_ylabel(f"k$^{kweight}$χ(k) (Å$^{{-{kweight}}}$)")
    a1.legend(loc="best")
    md = model or {}
    gd, gf = Group(k=c["k"], chi=c["chi"]), Group(k=c["kfit"], chi=c["chifit"])
    for gg in (gd, gf):
        xftf(gg, kmin=summ["kmin"], kmax=summ["kmax"], dk=md.get("dk", 1), window=md.get("window", defaults.FT["window"]),
             kweight=kweight)
    a2.axvspan(summ["rmin"], summ["rmax"], color="0.92", lw=0)
    a2.plot(gd.r, gd.chir_mag, color="k", label="|χ(R)| data")
    a2.plot(gf.r, gf.chir_mag, color=COLORS[2], ls="--", label="|χ(R)| fit")
    a2.plot(gd.r, gd.chir_re, color=COLORS[1], lw=0.6 * s["lw"], label="Re data")
    a2.plot(gf.r, gf.chir_re, color=COLORS[4], lw=0.6 * s["lw"], ls="--", label="Re fit")
    a2.set_xlim(0, rmax); a2.set_xlabel(RLABEL); a2.set_ylabel(f"χ(R) (Å$^{{-{kweight + 1}}}$)")
    a2.legend(loc="best", ncol=2)
    cap = (f"EXAFS fit of {summ['sample']} (model {summ['model']}): k = {summ['kmin']}–{summ['kmax']} Å⁻¹, "
           f"R = {summ['rmin']}–{summ['rmax']} Å (shaded), k-weights {summ['kweight']}, "
           f"R-factor = {summ['rfactor']:.4f}, reduced χ² = {summ['chi2_reduced']:.1f}, "
           f"N_idp = {summ['n_idp']:.1f}, {summ['nvarys']} variables; R axis not phase-corrected.")
    if summ.get("joint"):          # 多数据集拟合中的一个数据集（fit_exafs.dataset_view）
        j = summ["joint"]
        cap += (f" Joint fit of {j['n_datasets']} datasets with shared parameters: R-factor and N_idp above are for "
                f"this dataset; reduced χ² and the number of variables are for the joint fit "
                f"(total R-factor = {j['rfactor']:.4f}, total N_idp = {j['n_idp']:.1f}).")
    return fig, cap


def _hex_color(c):
    from matplotlib.colors import to_hex
    return to_hex(c).upper()


def wavelet_fig(items, size=None, rmax=6.0, kweight=2, cmap="viridis", reverse=False, shared=False, maxima=None,
                kind=None, eta=None, sigma=None):
    """小波强度图（contourf）。items：1–2 个 dict(k, r, W, label)；1 个 → 单栏 85 mm，2 个 → 双栏 178 mm 并排（给了 size 就用 size）。
    reverse：配色取反；shared（两图时）：两图 levels 相同（0…两者最大值，41 个边界）、只放一个色标；
    maxima：每图一组 [(k, r), …]，画白色带黑描边的“+”。kind / eta / sigma 只用于图注（给了才写母小波）。"""
    import matplotlib.patheffects as pe
    items = list(items)
    if not 1 <= len(items) <= 2:
        raise ValueError("wavelet_fig 需要 1–2 个谱 / wavelet_fig takes 1 or 2 spectra")
    n = len(items)
    fig, axs, s = _fig(size or ("单栏 85 mm" if n == 1 else "双栏 178 mm"), n)
    cm = cmap + "_r" if reverse else cmap
    share = bool(shared) and n == 2
    levels = np.linspace(0.0, max(float(np.max(d["W"])) for d in items), 41) if share else 40
    last = None
    for i, (ax, d) in enumerate(zip(axs, items)):
        m = ax.contourf(d["k"], d["r"], d["W"], levels, cmap=cm)
        last = m
        if not share:
            cb = fig.colorbar(m, ax=ax)
            cb.ax.tick_params(direction="out")
        ax.set_ylim(d["r"][0], rmax)
        ax.set_xlabel("k (Å$^{-1}$)")
        if i == 0 or n == 1:
            ax.set_ylabel(RLABEL)
        if d.get("label"):
            ax.set_title(chem(d["label"]), fontsize=plt.rcParams["font.size"])
        pts = (maxima[i] if maxima is not None and i < len(maxima) else None) or []
        # H5：Origin 导出读这里的数据（矩阵、levels、逐级颜色）；图像本身不受影响
        ax._xafsmith_contour = dict(  # type: ignore[attr-defined]
            k=np.asarray(d["k"], float), r=np.asarray(d["r"], float), W=np.asarray(d["W"], float),
            levels=[float(v) for v in m.levels], colors=[_hex_color(c) for c in m.get_facecolor()],
            maxima=[(float(p[0]), float(p[1])) for p in pts], label=str(d.get("label", "")), rmax=float(rmax))
        if len(pts):
            ax.plot([p[0] for p in pts], [p[1] for p in pts], "+", color="white", ms=1.1 * s["font"], mew=0.15 * s["font"],
                    path_effects=[pe.withStroke(linewidth=0.3 * s["font"], foreground="black")], zorder=5)
    if share:
        cb = fig.colorbar(last, ax=list(axs))
        from matplotlib.ticker import MaxNLocator
        cb.locator = MaxNLocator(nbins=5)          # 显式 levels 时刻度会落在 1.170、1.024 这类边界上：改为整齐刻度
        cb.update_ticks()
        cb.ax.tick_params(direction="out")
    labels = " and ".join(str(d.get("label", "")) for d in items if d.get("label"))
    cap = f"Wavelet transform (k$^{kweight}$-weighted" + (f", {kind} mother wavelet" if kind else "")
    if kind == "Morlet" and eta is not None and sigma is not None:
        cap += f", η = {eta:g}, σ = {sigma:g}"
    cap += ")" + (f" of {labels}" if labels else "")
    cap += "; R not phase-corrected"
    if share:
        cap += "; both panels share one colour scale (absolute |W|)"
    if maxima is not None and any(len(x) for x in maxima):
        cap += "; + marks the maximum of |W| in each R window"
    return fig, cap + "."


def parse_windows(txt):
    """'1.0-2.0; 2.0-3.6' → [[1.0, 2.0], [2.0, 3.6]]（R 区间；分隔符 ; , 换行；无法识别抛 ValueError）"""
    import re
    out = []
    for part in re.split(r"[;；,，\n]+", txt or ""):
        part = part.strip()
        if not part:
            continue
        m = re.match(r"^\s*([0-9.]+)\s*[-–~～]\s*([0-9.]+)\s*$", part)
        if not m:
            raise ValueError(f"无法识别“{part}”，格式为 起始-结束，如 1.0-2.0 / cannot parse “{part}”; use start-end")
        out.append(sorted((float(m.group(1)), float(m.group(2)))))
    return out


def wavelet_maxima(kk, rr, W, windows):
    """各 R 区间 |W| 极大值的 (k, R) 点（来自 wavelet.maxima，与小波页的极大值表一致）"""
    from . import wavelet as xwav
    return [(m["k_max"], m["r_max"]) for m in xwav.maxima(kk, rr, W, windows)]


def wavelet(k, r, W, label="", size="单栏 85 mm", rmax=6.0, kweight=2):
    """小波页导出用（单谱、viridis）：等价于 wavelet_fig 的一项"""
    return wavelet_fig([dict(k=k, r=r, W=W, label=label)], size=size, rmax=rmax, kweight=kweight)


# ------------------------------------------------------------------ C2：序列趋势图
# 面板键 → (值列, 误差列, 纵轴标题)；E0 面板是实测边位置（归一化定义），不是拟合量，不画误差棒
TREND_PANELS = {"N": ("N", "N_err", "N"), "R": ("R", "R_err", "R (Å)"), "sigma2": ("sigma2", "sigma2_err", "σ² (Å$^2$)"),
                "dE0": ("dE0", "dE0_err", "ΔE$_0$ (eV)"), "E0": ("E0_edge", None, "Edge position E$_0$ (eV)")}
TREND_DEFAULT_PANELS = ("N", "R", "sigma2", "E0")
_SHARED_COL = {"N": "shared_N", "R": "shared_R", "sigma2": "shared_sigma2", "dE0": "shared_dE0"}


def trend_xlabel(table, xlabel=None):
    """横轴标题：用户给的优先，否则按序列来源取缺省（trend.SEQ_LABELS）。"""
    from .trend import SEQ_LABELS
    if table.attrs.get("custom_order"):
        return xlabel or SEQ_LABELS["custom"]
    return xlabel or SEQ_LABELS.get(table.attrs.get("seq_source", "order"), "Sequence")


def trend(table, size="单栏 85 mm", panels=TREND_DEFAULT_PANELS, paths=None, xlabel=None, colors=None, model="", edge=""):
    """联合拟合的序列趋势图：每个面板一个参数，横轴共享；每条路径一种颜色，点 + 连线 + 1σ 误差棒。
    table：trend.trend_table 的结果；paths：要画的路径（缺省全部）；colors：与 paths 同序的颜色（缺省色板顺序）。
    误差棒样式（设计 6.4，已确定）：elinewidth = capthick = 0.7·lw，capsize = 0.3·font，圆点 ms = 0.5·font，实心同色。
    N 固定（无 N_err）的路径不画误差棒。返回 (fig, 英文图注)。"""
    import math
    panels = [p for p in panels if p in TREND_PANELS]
    if not panels:
        raise ValueError("至少选一个面板 / select at least one panel")
    all_paths = list(dict.fromkeys(table["path"]))
    paths = [p for p in (paths or all_paths) if p in all_paths]
    if not paths and any(p != "E0" for p in panels):
        raise ValueError("没有可画的路径 / no path to plot")
    cols = list(colors) if colors else [COLORS[(i + 1) % len(COLORS)] for i in range(len(paths))]
    cols = [cols[i % len(cols)] for i in range(len(paths))]
    s = style(size)
    n = len(panels)
    slide = size == SLIDE_SIZE
    nc = 2 if slide and n > 1 else 1
    nr = math.ceil(n / nc)
    figsize = (s["w"], s["h"]) if slide else (s["w"], s["h"] * 0.6 * n)
    fig, axs = plt.subplots(nr, nc, figsize=figsize, sharex=True, layout="constrained", squeeze=False)
    axl = axs.ravel()
    for ax in axl[n:]:
        ax.set_visible(False)
    kw = dict(lw=s["lw"], elinewidth=0.7 * s["lw"], capthick=0.7 * s["lw"], capsize=0.3 * s["font"], ms=0.5 * s["font"],
              marker="o", ls="-")
    from .trend import axis_of
    xc, ticks = axis_of(table)
    first = True
    for ax, pk in zip(axl, panels):
        vcol, ecol, ylab = TREND_PANELS[pk]
        if pk == "E0":
            d = table.drop_duplicates("dataset").sort_values(xc)
            if d[vcol].notna().any():
                ax.errorbar(d[xc], d[vcol], yerr=None, color="k", **kw)
        else:
            for pth, c in zip(paths, cols):
                d = table[table["path"] == pth].sort_values(xc)
                if d[vcol].notna().any():
                    err = None
                    if d[ecol].notna().any():
                        err = d[ecol].to_numpy(float)
                    ax.errorbar(d[xc], d[vcol], yerr=err, color=c, label=chem(pth), **kw)
        ax.set_ylabel(ylab)
        ax.ticklabel_format(axis="y", useOffset=False)      # E0 约 1e4 eV：不要 “+1.121e4” 偏移记法
        if first and paths and pk != "E0":       # 只有一条路径也给图例：否则看不出画的是哪条
            ax.legend(loc="best")
            first = False
    for ax in axl[:n][-nc:]:                      # 每列最下面的面板：横轴标题与刻度标签（共享横轴默认只在最后一行显示）
        ax.set_xlabel(trend_xlabel(table, xlabel))
        ax.tick_params(labelbottom=True)
    if ticks is not None:
        for ax in axl[:n][-nc:]:
            ax.set_xticks(ticks[0])
            ax.set_xticklabels([chem(x) for x in ticks[1]], rotation=30 if len(ticks[0]) > 3 else 0,
                               ha="right" if len(ticks[0]) > 3 else "center")
    return fig, trend_caption(table, panels, paths, xlabel, model, edge or table.attrs.get("edge", ""))


def trend_caption(table, panels, paths, xlabel=None, model="", edge=""):
    """英文图注：模型、数据集数、边、序列来源、误差棒含义、固定 N、共享参数、E0 的含义、“拟合结果、依赖模型”。"""
    nds = table["dataset"].nunique()
    srcname = {"seq": "meta.csv column 'seq'", "time": "measurement time (hours after the earliest dataset)",
               "order": "dataset order (no 'seq' or time for every dataset)"}[table.attrs.get("seq_source", "order")]
    if table.attrs.get("custom_order"):
        srcname = "samples in a user-defined order, evenly spaced"
    c = f"Trend of fitted structural parameters across {nds} datasets"
    c += f" (joint fit, model {model}" if model else " (joint fit"
    c += f"; {edge}" if edge else ""
    c += f"). Abscissa: {trend_xlabel(table, xlabel)}; source: {srcname}."
    if any(p != "E0" for p in panels):
        c += " Error bars: 1σ from the covariance matrix scaled by √χ²_ν (Larch)."
    if "N" in panels:
        comp = [p for p in table.attrs.get("n_composite", []) if p in paths]
        fixed = [p for p in paths if p not in comp and table[table["path"] == p]["N_err"].isna().all()]
        if fixed:
            c += f" N is fixed (no error bar) for {', '.join(fixed)}."
        if comp:
            c += f" N of {', '.join(comp)} is a composite expression; no error is given."
    shared = [f"{k} of {p}" for k in ("N", "R", "sigma2", "dE0") if k in panels
              for p in paths if table[table["path"] == p][_SHARED_COL[k]].any()]
    if shared:
        c += f" Parameters shared between datasets (one fitted value): {', '.join(shared)}."
    if "E0" in panels:
        c += " E$_0$ is the measured edge position from the normalization (not a fitted quantity)."
    return c + " Fit results are model-dependent."


class SaveResult(list):
    """pubfig.save 的返回值：照旧是写出的文件列表；failed 为 [(格式, "类型名: 消息")]，一种格式失败不影响其余。"""
    failed: list

    def __init__(self, files=(), failed=()):
        super().__init__(files)
        self.failed = list(failed)

    def failed_text(self, lang="zh"):
        """“以下格式未保存：svg（原因）…”；没有失败则返回空串"""
        from .errors import failed_text
        return failed_text(self.failed, lang)


def save(fig, caption, base, formats=("tiff", "png", "svg"), dpi=600):
    """保存到 base.<fmt>（TIFF 用 LZW 压缩），并写 base.txt 图注；返回 SaveResult（写出的文件列表，.failed 为失败的格式）。
    一种格式失败不中断其余；全部格式都失败才抛 ExportError。"""
    from . import logs
    from .errors import ExportError
    base = Path(base)
    base.parent.mkdir(parents=True, exist_ok=True)
    out = SaveResult()
    try:
        for f in formats:
            p = base.with_suffix("." + f)
            kw = dict(dpi=dpi)
            if f == "tiff":
                kw["pil_kwargs"] = {"compression": "tiff_lzw"}
            try:
                fig.savefig(p, **kw)
            except Exception as exc:      # noqa: BLE001  一种格式失败不影响其余
                logs.log.warning("pubfig.save：%s 未保存", f, exc_info=True)
                out.failed.append((f, f"{type(exc).__name__}: {exc}"))
                continue
            out.append(p)
        t = base.with_suffix(".txt")
        t.write_text(caption, encoding="utf-8")
        out.append(t)
    finally:
        plt.close(fig)
    if formats and out.failed and len(out.failed) == len(formats):
        raise ExportError("所有格式都保存失败 / All formats failed: " + "; ".join(f"{f}: {w}" for f, w in out.failed))
    return out

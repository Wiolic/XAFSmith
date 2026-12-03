"""pathpreview —— FEFF 路径预览的计算层（无 Qt，CLI 与界面共用）。

按名义参数（S0² = 1、N = 简并度、ΔE0 = ΔR = 0、可改的 σ²）画出所选 FEFF 路径及其和的理论 χ(k) / χ(R)，
可叠加“参照样品”的实验 |χ(R)|（用同一组 FT 设置，不缩放）。R 空间未做相移校正。
"""
import re
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
import pandas as pd

from . import defaults

_FT_KEYS = ("kmin", "kmax", "dk", "window", "kweight")


# ------------------------------------------------------------------ 参照样品
def reference_candidates(absorber: str, edge: str, meta: pd.DataFrame) -> list[str]:
    """meta.csv 里 edge_key == "<吸收原子>_<边>" 的样品（按出现顺序去重；use 为 0 的行不计）"""
    key = f"{absorber}_{edge}"
    out: list[str] = []
    for _, r in meta.iterrows():
        if r["edge_key"] == key and str(r.get("use", "1")).strip() != "0" and r["sample"] not in out:
            out.append(r["sample"])
    return out


def default_reference(absorber: str, edge: str, meta: pd.DataFrame) -> str | None:
    c = reference_candidates(absorber, edge, meta)
    return c[0] if c else None


def reference_ft(sample: str | None, cfg: dict | None, meta: pd.DataFrame | None = None) -> tuple[dict, str]:
    """参照样品的 FT 设置 (kmin、kmax、dk、window、kweight) 与来源说明。
    sample 为 None → PATH_PREVIEW_FT、"default"；某项缺 → 该项用默认值并在来源里注明。"""
    ft = dict(defaults.PATH_PREVIEW_FT)
    if sample is None:
        return ft, "default"
    from . import pipeline
    got: dict = {}
    try:
        if meta is None:
            meta = pipeline.load_meta()
        rows = meta[meta["sample"] == sample]
        got = pipeline.edge_cfg(cfg or {}, rows.edge_key.iloc[0], sample)["ft"]
    except (KeyError, IndexError, TypeError, AttributeError):
        got = {}
    missing = []
    for k in _FT_KEYS:
        v = got.get(k)
        if isinstance(v, (list, tuple)):
            v = v[0] if len(v) else None
        if v is None:
            missing.append(k)
        else:
            ft[k] = v
    src = f"sample:{sample}" + (f"（缺 {', '.join(missing)} 用默认）" if missing else "")
    return ft, src


# ------------------------------------------------------------------ 计算
@dataclass
class PathPreview:
    k: np.ndarray
    chi: dict[str, np.ndarray]
    chi_sum: np.ndarray
    kchi: dict[str, np.ndarray]
    kchi_sum: np.ndarray
    r: np.ndarray
    chir_mag: dict[str, np.ndarray]
    chir_re: dict[str, np.ndarray]
    chir_mag_sum: np.ndarray
    chir_re_sum: np.ndarray
    reff: dict[str, float]
    labels: list[str]
    ft: dict
    ft_source: str
    ss2: float
    exp: tuple[np.ndarray, np.ndarray] | None = None
    notes: list[str] = field(default_factory=list)


def _available(feff_dir: Path) -> list[int]:
    out = []
    for f in sorted(feff_dir.glob("feff[0-9]*.dat")):
        m = re.fullmatch(r"feff(\d+)\.dat", f.name)
        if m:
            out.append(int(m.group(1)))
    return out


def _resolve(feff_dir: Path, p) -> tuple[Path, str]:
    """路径编号（int 或数字字符串）或文件名 → (文件, 编号文字)"""
    if isinstance(p, str) and p.strip().isdigit():
        p = int(p)
    if isinstance(p, (int, np.integer)):
        f = feff_dir / f"feff{int(p):04d}.dat"
        num = str(int(p))
    else:
        f = Path(p)
        if not f.is_absolute():
            f = feff_dir / f
        m = re.fullmatch(r"feff(\d+)\.dat", f.name)
        num = str(int(m.group(1))) if m else f.stem
    if not f.exists():
        av = _available(feff_dir)
        raise ValueError(f"路径 {p} 不存在；{feff_dir} 中可用编号：{av[0]}–{av[-1]}（共 {len(av)} 条） / "
                         f"path {p} not found; available numbers in {feff_dir}: {av[0]}–{av[-1]} ({len(av)})"
                         if av else f"路径 {p} 不存在，{feff_dir} 中没有 feffNNNN.dat / "
                                    f"path {p} not found; no feffNNNN.dat in {feff_dir}")
    return f, num


def _ft(k, chi, ft):
    from larch import Group
    from larch.xafs import xftf
    g = Group(k=np.array(k, dtype=float), chi=np.array(chi, dtype=float))
    xftf(g, kmin=ft["kmin"], kmax=ft["kmax"], dk=ft["dk"], window=ft["window"],
         kweight=ft["kweight"], rmax_out=ft.get("rmax_out", defaults.FT["rmax_out"]))
    return g.r.copy(), g.chir_mag.copy(), g.chir_re.copy()


def reference_exp(reference: str, ft: dict, cfg: dict | None = None,
                  meta: pd.DataFrame | None = None) -> tuple[tuple[np.ndarray, np.ndarray] | None, str | None]:
    """参照样品的实验 (r, |χ(R)|)（同一组 FT 设置，不缩放）；读不出时返回 (None, 原因)，不抛。
    耗时（要读谱并处理），界面放后台线程。"""
    try:
        from . import ft as xft
        from . import pipeline
        g, _ = pipeline.build_sample(reference, cfg, meta)
        xft.forward(g, **ft)
        return (np.array(g.r), np.array(g.chir_mag)), None
    except Exception as ex:                 # noqa: BLE001  参照样品读不出不应中断预览
        return None, (f"参照样品 {reference} 的实验谱未能载入：{type(ex).__name__}: {ex} / "
                      f"experimental spectrum of reference {reference} could not be built")


def preview(feff_dir, paths, ss2: float | None = None, ft: dict | None = None, reference: str | None = None,
            cfg: dict | None = None, meta: pd.DataFrame | None = None) -> PathPreview:
    """所选 FEFF 路径（编号 1 起，或文件名）的理论 χ(k)、χ(R) 及其和。
    ft 给定则直接用（ft_source="user"）；否则取参照样品的 FT 设置，无参照样品用默认。"""
    from larch.xafs import feffpath, path2chi
    from .feff_wrap import list_paths
    feff_dir = Path(feff_dir)
    if not len(paths):
        raise ValueError("没有选择路径 / no path selected")
    cst = defaults.PATH_PREVIEW
    ss2 = float(cst["sigma2"] if ss2 is None else ss2)
    files = [_resolve(feff_dir, p) for p in paths]
    notes: list[str] = []

    if reference is not None and (cfg is None or meta is None):
        from . import pipeline
        cfg = cfg if cfg is not None else pipeline.load_config()
        meta = meta if meta is not None else pipeline.load_meta()
    if ft is not None:
        ftp, source = dict(ft), "user"
        for kk in _FT_KEYS:
            ftp.setdefault(kk, defaults.PATH_PREVIEW_FT[kk])
        if isinstance(ftp["kweight"], (list, tuple)):
            ftp["kweight"] = ftp["kweight"][0]
    else:
        ftp, source = reference_ft(reference, cfg, meta)
    ftp.setdefault("rmax_out", defaults.FT["rmax_out"])

    info = list_paths(feff_dir) if _available(feff_dir) else pd.DataFrame()
    k = np.arange(0, cst["kmax_calc"] + cst["kstep"] / 2, cst["kstep"])
    w = ftp["kweight"]
    chi, kchi, mag, re_, reff, labels = {}, {}, {}, {}, {}, []
    r = None
    for f, num in files:
        p = feffpath(str(f), s02=1.0, degen=None, e0=0.0, deltar=0.0, sigma2=ss2)
        path2chi(p, k=k)
        geo = [a[0] for a in p.geom]
        lab = "-".join(geo) + ("-" + geo[0] if p.nleg > 2 else "")
        if len(info) and (info["name"] == f.name).any():
            lab = str(info.loc[info["name"] == f.name, "label"].iloc[0])
        label = f"#{num} {lab} (R_eff {p.reff:.2f} Å, N {p.degen:g})"
        chi[label] = np.array(p.chi, dtype=float)
        kchi[label] = k ** w * chi[label]
        r, mag[label], re_[label] = _ft(k, chi[label], ftp)
        reff[label] = float(p.reff)
        labels.append(label)
    chi_sum = np.zeros_like(k)
    for c in chi.values():                      # 与 ff2chi 相同的逐条累加顺序
        chi_sum = chi_sum + c
    r, mag_sum, re_sum = _ft(k, chi_sum, ftp)

    exp = None
    if reference is not None:
        exp, note = reference_exp(reference, ftp, cfg, meta)
        if note:
            notes.append(note)
    return PathPreview(k=k, chi=chi, chi_sum=chi_sum, kchi=kchi, kchi_sum=k ** w * chi_sum, r=r,
                       chir_mag=mag, chir_re=re_, chir_mag_sum=mag_sum, chir_re_sum=re_sum,
                       reff=reff, labels=labels, ft=ftp, ft_source=source, ss2=ss2, exp=exp, notes=notes)


def to_frames(pv: PathPreview) -> tuple[pd.DataFrame, pd.DataFrame]:
    """(k 表, R 表)：每条路径一列 + sum（+ exp，插值到理论 r 网格；R 空间未做相移校正）"""
    w = pv.ft["kweight"]
    kd: dict = {"k": pv.k}
    for lab in pv.labels:
        kd[f"chi {lab}"] = pv.chi[lab]
    kd["chi sum"] = pv.chi_sum
    for lab in pv.labels:
        kd[f"k^{w}*chi {lab}"] = pv.kchi[lab]
    kd[f"k^{w}*chi sum"] = pv.kchi_sum
    rd: dict = {"r": pv.r}
    for lab in pv.labels:
        rd[f"|chi(R)| {lab}"] = pv.chir_mag[lab]
    rd["|chi(R)| sum"] = pv.chir_mag_sum
    for lab in pv.labels:
        rd[f"Re chi(R) {lab}"] = pv.chir_re[lab]
    rd["Re chi(R) sum"] = pv.chir_re_sum
    if pv.exp is not None:
        rd["|chi(R)| exp"] = np.interp(pv.r, pv.exp[0], pv.exp[1])
    return pd.DataFrame(kd), pd.DataFrame(rd)


# ------------------------------------------------------------------ 界面与命令行共用
_HOLE_EDGE = {1: "K", 2: "L1", 3: "L2", 4: "L3", 5: "M1", 6: "M2", 7: "M3", 8: "M4", 9: "M5"}


def feff_absorber_edge(feff_dir) -> tuple[str | None, str | None]:
    """FEFF 目录的吸收原子与边：吸收原子取 feff0001.dat 里的 absorbing atom 行，边取 feff.inp 的 HOLE / EDGE；读不到为 None。"""
    d = Path(feff_dir)
    ab = edge = None
    f1 = d / "feff0001.dat"
    if f1.exists():
        for ln in f1.read_text(errors="ignore", encoding="utf-8").splitlines():
            if "absorbing atom" in ln:
                parts = ln.split()
                if len(parts) >= 6:
                    ab = parts[5]
                break
    inp = d / "feff.inp"
    if inp.exists():
        txt = inp.read_text(errors="ignore", encoding="utf-8")
        m = re.search(r"^\s*EDGE\s+(\w+)", txt, re.M | re.I)
        if m:
            edge = m.group(1).upper()
        else:
            m = re.search(r"^\s*HOLE\s+(\d+)", txt, re.M | re.I)
            if m:
                edge = _HOLE_EDGE.get(int(m.group(1)))
    return ab, edge


def ft_source_text(pv: PathPreview, zh: bool = True) -> str:
    """来源说明（界面与命令行同一写法）"""
    s = pv.ft_source
    if s == "default":
        return "默认" if zh else "default"
    if s.startswith("sample:"):
        body = s[len("sample:"):]
        return ("参照样品 " if zh else "reference sample ") + body
    return s


def info_text(pv: PathPreview, zh: bool = True) -> str:
    """图下方的一行说明：名义参数 + FT 设置与来源"""
    f = pv.ft
    if zh:
        return (f"S0²=1、N=简并度、ΔE0=ΔR=0、σ²={pv.ss2:g}；FT：k {f['kmin']:g}–{f['kmax']:g} Å⁻¹、kw {f['kweight']:g}、"
                f"窗 {f['window']}、dk {f['dk']:g}（来源：{ft_source_text(pv)}）")
    return (f"S0²=1, N=degeneracy, ΔE0=ΔR=0, σ²={pv.ss2:g}; FT: k {f['kmin']:g}–{f['kmax']:g} Å⁻¹, kw {f['kweight']:g}, "
            f"window {f['window']}, dk {f['dk']:g} (source: {ft_source_text(pv, False)})")


def draw_preview(ax, pv: PathPreview, view: str = "mag", overlay_exp: bool = True, zh: bool = True) -> None:
    """把 PathPreview 画到 ax 上（界面与命令行共用）。view: "mag" |χ(R)|、"re" Re χ(R)、"k" k^w·χ(k)"""
    from matplotlib import rcParams
    cyc = rcParams["axes.prop_cycle"].by_key()["color"]
    w = pv.ft["kweight"]
    if view == "k":
        x, ys, ysum = pv.k, pv.kchi, pv.kchi_sum
        xl, yl = "k (Å⁻¹)", f"k^{w:g}·χ(k)"
    else:
        x = pv.r
        ys, ysum = (pv.chir_mag, pv.chir_mag_sum) if view == "mag" else (pv.chir_re, pv.chir_re_sum)
        xl = "R (Å) — 未相移校正" if zh else "R (Å) — not phase-corrected"
        yl = "|χ(R)|" if view == "mag" else "Re χ(R)"
    for i, lab in enumerate(pv.labels):
        c = cyc[i % len(cyc)]
        ax.plot(x, ys[lab], color=c, lw=1.3, label=lab)
        if view != "k":
            ax.axvline(pv.reff[lab], color=c, ls="--", lw=0.9, alpha=0.8)
    if len(pv.labels) >= 2:
        ax.plot(x, ysum, color="black", lw=2.4, label="Σ " + ("和" if zh else "sum"))
    if view == "mag" and overlay_exp and pv.exp is not None:
        ref = pv.ft_source[len("sample:"):].split("（")[0].strip() if pv.ft_source.startswith("sample:") else ""
        ax.plot(pv.exp[0], pv.exp[1], color="0.55", lw=1.4,
                label=(("实验 " if zh else "exp. ") + ref) if ref else ("实验" if zh else "exp."))
    if view != "k":
        ax.set_xlim(0, 6)
    ax.set_xlabel(xl)
    ax.set_ylabel(yl)


def _stem(feff_dir, nums) -> str:
    d = Path(feff_dir)
    base = f"{d.parent.name}_{d.name}" if re.fullmatch(r"site\d+", d.name) else d.name
    nums = [str(n) for n in nums]
    tail = "_".join(nums) if len(nums) <= 6 else f"{nums[0]}-{nums[-1]}_n{len(nums)}"
    return f"{base}_{tail}"


def preview_nums(pv: PathPreview) -> list[str]:
    return [re.match(r"#(\S+)", lab).group(1) for lab in pv.labels]


def write_exports(pv: PathPreview, feff_dir, out_dir) -> list[Path]:
    """to_frames 的两张表写成 <目录名>_<路径编号>_k.csv / _r.csv（界面与命令行共用）"""
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    kdf, rdf = to_frames(pv)
    stem = _stem(feff_dir, preview_nums(pv))
    fk, fr = out_dir / f"{stem}_k.csv", out_dir / f"{stem}_r.csv"
    kdf.to_csv(fk, index=False, encoding="utf-8-sig")
    rdf.to_csv(fr, index=False, encoding="utf-8-sig")
    return [fk, fr]

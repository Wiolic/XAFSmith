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
        try:
            from . import ft as xft
            from . import pipeline
            g, _ = pipeline.build_sample(reference, cfg, meta)
            xft.forward(g, **ftp)
            exp = (np.array(g.r), np.array(g.chir_mag))
        except Exception as ex:                 # noqa: BLE001  参照样品读不出不应中断预览
            notes.append(f"参照样品 {reference} 的实验谱未能载入：{type(ex).__name__}: {ex} / "
                         f"experimental spectrum of reference {reference} could not be built")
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

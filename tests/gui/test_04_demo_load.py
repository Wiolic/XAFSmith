"""演示项目：载入谱（按样品 / 直接读文件）与逐页构建（原 demo_suite 前三段）。"""
import time
from pathlib import Path

from helpers import W, click, need, pump, say, step, wait


def test_load_samples(app, w, ctx, proj):
    """载入谱：按样品（参比随样品一起载入）"""
    S, P = w.S, w.pages
    w.go("load")
    n = len(W.ERRORS)
    P["load"].state["samples"] = ["cu_metal_rt", "Fe_foil", "feo_rt1", "fe3c_rt"]
    P["load"].refresh()
    click(P["load"], "载入")
    wait(app)
    step("载入样品", n)
    G = S.groups
    say({"cu_metal_rt", "Fe_foil", "feo_rt1", "fe3c_rt"} <= set(G), f"已载入：{list(G)}")
    say(G["feo_rt1"].calib_ref == "data/raw/public/fe.060" and G["feo_rt1"].format == "xdi",
        f"feo_rt1：参比 {G['feo_rt1'].calib_ref}，格式 {G['feo_rt1'].format}")
    ctx["loaded"] = True


def test_direct_read(app, w, ctx, proj):
    """载入谱：直接读文件（自动识别格式，默认同批次参比）"""
    need(ctx, "loaded")
    S, P = w.S, w.pages
    f, ref = "data/raw/public/ni_metal_rt.xdi", "data/raw/public/ni_metal_rt.xdi"
    n = len(W.ERRORS)
    W.find(P["load"], "imp_files").set_value([f], emit=True)
    r = W.find(P["load"], "imp_ref").value()
    say(r == ref, f"默认参比：{r}")
    click(P["load"], "读入")
    pump(app)
    step(f"读入 {f}", n)
    G = S.groups
    say(f in G and G[f].format == "xdi" and G[f].element == "Ni" and abs(G[f].e_shift - S.calib[ref]["delta_e"]) < 1e-9,
        f"{f}：{G[f].element} {G[f].edge}，ΔE={G[f].e_shift:+.3f}")


def test_all_pages(app, w, ctx, proj):
    """逐页构建"""
    need(ctx, "loaded")
    P = w.pages
    for key in list(P):
        n = len(W.ERRORS)
        t = time.time()
        w.go(key)
        pump(app)
        step(f"页面 {key}（{time.time() - t:.1f} s）", n)


def test_headerless_files(app, w, ctx, proj, monkeypatch):
    """载入谱：无列名两列文件直接读入；无列名三列文件读入失败后自动打开列映射向导（H3a）"""
    need(ctx, "loaded")
    import numpy as np

    from xafsmith import paths
    from xafsmith.qt.colwizard import ColumnWizard
    from xafsmith.readers import read_scan
    S, P = w.S, w.pages
    ref = "data/raw/public/ni_metal_rt.xdi"
    g0 = read_scan(paths.ROOT / ref)
    two, three = "data/raw/public/h3a_two_col.dat", "data/raw/public/h3a_three_col.dat"
    np.savetxt(paths.ROOT / two, np.column_stack([g0.energy, g0.mu]), fmt="%.8g")
    np.savetxt(paths.ROOT / three, np.column_stack([g0.energy, g0.mu, g0.mu]), fmt="%.8g")
    opened = []
    monkeypatch.setattr(ColumnWizard, "exec", lambda self: opened.append(Path(self.path).name) or 0)
    try:
        P["load"].refresh()
        n = len(W.ERRORS)
        W.find(P["load"], "imp_files").set_value([two], emit=True)
        click(P["load"], "读入")
        pump(app)
        step("读入无列名两列文件", n)
        say(two in S.groups and S.groups[two].element == "Ni" and "columns" in S.groups[two].meta_guessed and not opened,
            f"两列文件读入：{S.groups.get(two) and (S.groups[two].element, S.groups[two].edge)}，向导未打开")
        n = len(W.ERRORS)
        W.find(P["load"], "imp_files").set_value([three], emit=True)
        click(P["load"], "读入")
        pump(app)
        step("读入无列名三列文件", n)
        say(three not in S.groups and opened == ["h3a_three_col.dat"], f"三列文件未读入，向导已打开：{opened}")
    finally:
        for lab in (two, three):
            S.groups.pop(lab, None)
            f = paths.ROOT / lab
            if f.exists():
                f.unlink()
        S.emit("groups")
        P["load"].clear_notice()
        P["load"].refresh()


def test_athena_multicolumn(app, w, ctx, proj):
    """载入谱：Athena 多列导出一个文件读出多条谱（H3b）"""
    need(ctx, "loaded")
    from xafsmith import paths
    from xafsmith.readers import read_scan
    S, P = w.S, w.pages
    ref = "data/raw/public/ni_metal_rt.xdi"
    g0 = read_scan(paths.ROOT / ref)
    names = ["h3b_a", "h3b_b", "h3b_c"]
    rel = "data/raw/public/h3b_multi.txt"
    head = ["# XDI/1.0 Demeter/0.9.26", "# Demeter.output_filetype: multicolumn normalized mu(E)", "# Element.symbol: Ni",
            "# Element.edge: K", "# Column.1: energy eV"] + [f"# Column.{i + 2}: {n}" for i, n in enumerate(names)] + [
            "#------------------------", "#  energy  " + "  ".join(names)]
    rows = [f"{e:.4f} " + " ".join(f"{m * (1 + 0.1 * i):.8E}" for i in range(3)) for e, m in zip(g0.energy, g0.mu, strict=True)]
    (paths.ROOT / rel).write_text("\n".join(head + rows) + "\n", encoding="utf-8")
    labs = [f"h3b_multi:{n}" for n in names]
    try:
        P["load"].refresh()
        n = len(W.ERRORS)
        W.find(P["load"], "imp_files").set_value([rel], emit=True)
        click(P["load"], "读入")
        pump(app)
        step("读入 Athena 多列导出", n)
        say(all(lab in S.groups for lab in labs) and all(S.groups[lab].e_shift == 0.0 for lab in labs),
            f"多列导出读出 {sum(lab in S.groups for lab in labs)} 条谱：{[lab for lab in labs if lab in S.groups]}")
    finally:
        for lab in labs:
            S.groups.pop(lab, None)
        f = paths.ROOT / rel
        if f.exists():
            f.unlink()
        S.emit("groups")
        P["load"].clear_notice()
        P["load"].refresh()

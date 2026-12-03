"""H7 FEFF 页路径预览：选一条 / 两条（出现“和”）、改 σ² 重画、切视图、参照“无”时 FT 来源为默认、导出两个 csv。
FEFF 目录在项目临时副本里用基准测试的 Cu 路径文件建（演示项目没有 FEFF 目录）。"""
import shutil
from pathlib import Path

from helpers import pump, say, wait

BENCH = Path(__file__).resolve().parents[1] / "data" / "benchmark"


def _titles(ax):
    return list(ax.get_legend_handles_labels()[1])


def test_path_preview(app, w, proj):
    from xafsmith import paths
    fd = paths.FEFF / "Cu_CuK" / "site0"
    fd.mkdir(parents=True, exist_ok=True)
    shutil.copy(BENCH / "feffcu01.dat", fd / "feff0001.dat")
    shutil.copy(BENCH / "feffcu01.dat", fd / "feff0002.dat")
    (fd / "feff.inp").write_text("TITLE Cu Cu K\nHOLE 1 1.0\n", encoding="utf-8")
    w.go("feff")
    pg = w.pages["feff"]
    pg.state["dir"] = str(fd)
    pg.refresh()
    pump(app, 0.3)
    pv = pg._pv
    tab, plot = pv["table"], pv["plot"]
    say(pv["ref"].value() is not None, "H7 参照样品默认选第一个 Cu_K 样品：" + str(pv["ref"].value()))
    say("在上表中单击" in "".join(t.get_text() for t in plot.ax.texts), "H7 没有选中路径：提示文字")
    tab.selectRow(0)
    wait(app, 60)
    say(len(pv["last"]["pv"].labels) == 1 and len(_titles(plot.ax)) >= 1, "H7 选一条：一条线（可能加实验曲线）")
    say(not any("Σ" in t for t in _titles(plot.ax)), "H7 选一条：没有和")
    from PySide6.QtCore import QItemSelectionModel as QSM
    tab.selectionModel().select(tab.model().index(1, 0), QSM.SelectionFlag.Select | QSM.SelectionFlag.Rows)
    pump(app, 0.3)
    say(len(pv["last"]["pv"].labels) == 2 and any("Σ" in t for t in _titles(plot.ax)), "H7 选两条：出现和")
    a = pv["last"]["pv"].chir_mag_sum.max()
    pv["ss2"].setValue(0.02)
    pv["redraw"]()
    say(pv["last"]["pv"].chir_mag_sum.max() < a and abs(pv["last"]["pv"].ss2 - 0.02) < 1e-12, "H7 σ² 改大：峰变低")
    pv["view"].set("re", emit=True)
    say(plot.ax.get_ylabel() == "Re χ(R)", "H7 切到 Re χ(R)")
    pv["view"].set("k", emit=True)
    say("k^" in plot.ax.get_ylabel(), "H7 切到 k^w·χ(k)")
    pv["view"].set("mag", emit=True)
    pv["ref"].setCurrentIndex(0)
    pump(app, 0.3)
    say(pv["last"]["pv"].ft_source == "default" and pv["last"]["pv"].exp is None, "H7 参照选“无”：FT 来源为默认，无实验曲线")
    say(not pv["ovl"].isEnabled(), "H7 参照选“无”：叠加勾选不可用")
    pv["ref"].setCurrentIndex(1)
    wait(app, 60)
    say(pv["last"]["pv"].ft_source.startswith("sample:") and pv["last"]["pv"].exp is not None, "H7 参照样品：实验 |χ(R)| 叠加")
    out = paths.GUI / "path_preview"
    for f in out.glob("*.csv") if out.exists() else []:
        f.unlink()
    pv["export"]()
    fs = sorted(p.name for p in out.glob("*.csv"))
    say(len(fs) == 2 and fs[0].endswith("_k.csv") and fs[1].endswith("_r.csv"), "H7 导出两个 csv：" + str(fs))

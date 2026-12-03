"""H3b：Athena（Demeter）多列导出、“不是谱”的文件提示。合成文件，头部结构照真实样例写，数据取合成 Ir L3 边。"""
import shutil
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from xafsmith import io as xio, paths, pipeline as pl
from xafsmith.readers import ReadError, detect_format, read_file, read_scan
from xafsmith.readers.base import NoColumnNamesError

DEMO = Path(__file__).resolve().parents[1] / "data" / "demo_project"
NAMES = ["A_1_0v", "B_1_3v", "C_foil"]


def _multicolumn(path, kind="multicolumn normalized mu(E)", names=NAMES, n=150, e0=11215.0, xcol="energy eV"):
    e = np.linspace(e0 - 100, e0 + 400, n)
    cols = [0.01 + (0.9 + 0.05 * i) / (1 + np.exp(-(e - e0) / 3.0)) for i in range(len(names))]
    lines = ["# XDI/1.0 Demeter/0.9.26", f"# Demeter.output_filetype: {kind}", "# Element.symbol: Ir", "# Element.edge: L3",
             f"# Column.1: {xcol}"] + [f"# Column.{i + 2}: {nm}" for i, nm in enumerate(names)] + [
             "#------------------------", "#  energy  " + "  ".join(names)]
    for i in range(n):
        lines.append(f"  {e[i]:.3f}  " + "  ".join(f"{c[i]:.8E}" for c in cols))
    Path(path).write_text("\n".join(lines) + "\n", encoding="utf-8")
    return e, cols


def test_multicolumn_mu_gives_one_group_per_column(tmp_path):
    p = tmp_path / "x.txt"
    e, cols = _multicolumn(p)
    assert detect_format(p)[0] == "xdi"
    gs = read_file(p)
    assert [g.group_name for g in gs] == NAMES and [g.label for g in gs] == NAMES
    for g, c in zip(gs, cols, strict=True):
        assert (g.element, g.edge, g.mode, g.mu_from, g.format) == ("Ir", "L3", None, "file", "xdi")
        assert np.allclose(g.energy, e, atol=1e-3) and np.allclose(g.mu, c, rtol=1e-7)
        assert any("重新归一化" in w and "normalizes it again" in w for w in g.read_warnings)


def test_group_argument_selects_one_or_fails(tmp_path):
    p = tmp_path / "x.txt"
    _multicolumn(p)
    g = read_scan(p, group="B_1_3v")
    assert g.group_name == "B_1_3v"
    with pytest.raises(ReadError, match="No group"):
        read_scan(p, group="nope")
    with pytest.raises(ReadError, match="含 3 组"):
        read_scan(p)


def test_unnormalized_has_no_normalized_warning(tmp_path):
    p = tmp_path / "x.txt"
    _multicolumn(p, kind="multicolumn mu(E)")
    assert not any("归一化" in w for g in read_file(p) for w in g.read_warnings)


@pytest.mark.parametrize("kind", ["multicolumn magnitude of chi(R)", "multicolumn derivative of normalized mu(E)",
                                  "multicolumn k-weighted chi(k)"])
def test_other_multicolumn_types_are_refused(tmp_path, kind):
    p = tmp_path / "x.txt"
    _multicolumn(p, kind=kind, xcol="R Angstrom")
    with pytest.raises(ReadError) as ei:
        read_file(p)
    assert not isinstance(ei.value, NoColumnNamesError)
    assert kind.replace("multicolumn ", "") in ei.value.zh and "not μ(E)" in ei.value.en


def test_plain_xdi_unchanged():
    g = read_scan(DEMO / "data" / "raw" / "public" / "cu_metal_rt.xdi")
    assert g.element == "Cu" and g.mode == "trans" and not hasattr(g, "group_name")


# ------------------------------------------------------------------ read_direct / init 登记
def test_read_direct_multicolumn_labels_and_no_calibration(tmp_path, monkeypatch):
    monkeypatch.setattr(paths, "ROOT", tmp_path)
    p = tmp_path / "ir.txt"
    _multicolumn(p)
    got = xio.read_direct(p, fmt="auto", mode="auto", element="Ta")
    assert [lab for lab, _ in got] == [f"ir:{n}" for n in NAMES]
    assert all(g.element == "Ir" and g.e_shift == 0.0 for _, g in got)       # 与 .prj 一样保持原样（不覆盖元素）


@pytest.fixture
def proj(tmp_path):
    dst = tmp_path / "p"
    shutil.copytree(DEMO, dst, ignore=shutil.ignore_patterns("output"))
    old = paths.ROOT
    paths.set_root(dst)
    yield dst
    paths.set_root(old)


def test_init_registers_each_column_and_meta_row_reads_it_back(proj):
    raw = proj / "data" / "raw" / "h3b"
    raw.mkdir(parents=True)
    _multicolumn(raw / "multi.txt")
    pl.scan_raw()
    m = pd.read_csv(proj / "data" / "meta.csv", dtype=str, encoding="utf-8-sig").fillna("")
    sub = m[m.file == "data/raw/h3b/multi.txt"]
    assert list(sub.group) == NAMES and set(sub.edge_key) == {"Ir_L3"}
    for _, row in sub.iterrows():
        g = pl.read_meta_row(row.to_dict())
        assert g.group_name == row.group and len(g.energy) == 150

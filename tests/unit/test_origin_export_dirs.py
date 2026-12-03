"""Origin 导出：每次导出的文件夹名不重复（不覆盖）、originpro 模式下文件夹里只有 .opju、归一化 XANES 纵轴不画刻度。
originpro 用假模块代替（不启动 Origin）。"""
import sys
from unittest.mock import MagicMock

import matplotlib

matplotlib.use("Agg")

import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402

from xafsmith import origin_export as oe  # noqa: E402


def _fig(ylabel="Normalized μ(E)"):
    fig, ax = plt.subplots()
    e = np.linspace(-20, 60, 50)
    ax.plot(e, np.tanh(e / 5) + 1, label="A")
    ax.set_xlabel("E − 11215 (eV)")
    ax.set_ylabel(ylabel)
    return fig


def test_stem_differs_by_kind_and_samples():
    a = oe.export_stem("fig", "xanes", ["IrO2", "Ir foil"])
    b = oe.export_stem("fig", "chir", ["IrO2", "Ir foil"])
    c = oe.export_stem("fig", "xanes", ["IrTa-50"])
    assert len({a, b, c}) == 3
    assert a.startswith("fig_XANES_")
    assert oe.export_stem("fig", "xanes", list("ABCDE")).endswith("+2")


def test_unique_dir_never_reuses(tmp_path):
    d1 = oe.unique_dir(tmp_path, "x")
    d1.mkdir()
    d2 = oe.unique_dir(tmp_path, "x")
    d2.mkdir()
    assert d1.name == "x" and d2.name == "x_2" and oe.unique_dir(tmp_path, "x").name == "x_3"


def test_normalized_xanes_hides_y_without_offset(tmp_path):
    fig = _fig()
    try:
        assert oe.figure_spec(fig, tmp_path, "t", kind="xanes")["graphs"][0]["hide_y"]
        assert not oe.figure_spec(fig, tmp_path, "t", kind="chik")["graphs"][0]["hide_y"]
    finally:
        plt.close(fig)


def test_originpro_mode_leaves_only_opju(tmp_path, monkeypatch):
    fake = MagicMock()
    monkeypatch.setitem(sys.modules, "originpro", fake)
    built = {}

    def build(spec, op):
        built.update(spec)
        open(spec["out"], "w").close()                   # 假装 Origin 存了工程

    from xafsmith import origin_builder
    monkeypatch.setattr(origin_builder, "build", build)
    fig = _fig()
    try:
        od = tmp_path / "out"
        r = oe.export(fig, od, "fig_XANES_A", kind="xanes", use_originpro=True)
    finally:
        plt.close(fig)
    assert r["mode"] == "originpro"
    assert [p.name for p in od.iterdir()] == ["fig_XANES_A.opju"]
    assert not any(str(od) in g["csv"] for g in built["graphs"])   # CSV 写在临时文件夹


def _fake_origin(monkeypatch, exc):
    import types
    fake = types.ModuleType("originpro")
    fake.exit = lambda: None                              # 假 originpro：不启动 Origin
    monkeypatch.setitem(sys.modules, "originpro", fake)
    monkeypatch.setattr(oe, "originpro_available", lambda: True)
    from xafsmith import origin_builder

    def build(spec, op):
        raise exc
    monkeypatch.setattr(origin_builder, "build", build)


def test_auto_mode_falls_back_to_script_when_origin_fails(tmp_path, monkeypatch):
    _fake_origin(monkeypatch, RuntimeError("no Origin"))
    fig = _fig()
    try:
        od = tmp_path / "out"
        r = oe.export(fig, od, "fig_XANES_A", kind="xanes")           # use_originpro=None：自动判断
    finally:
        plt.close(fig)
    assert r["mode"] == "script" and r["opju"] is None
    assert "RuntimeError" in r["reason"] and "no Origin" in r["reason"]
    names = {p.name for p in od.iterdir()}
    assert {"build_origin.py", "spec.json"} <= names and any(n.endswith(".csv") for n in names)
    assert r["script"] == str((od / "build_origin.py").resolve())


def test_explicit_origin_failure_still_raises(tmp_path, monkeypatch):
    import pytest
    _fake_origin(monkeypatch, RuntimeError("no Origin"))
    fig = _fig()
    try:
        with pytest.raises(RuntimeError, match="no Origin"):
            oe.export(fig, tmp_path / "out", "fig", kind="xanes", use_originpro=True)
    finally:
        plt.close(fig)
    assert not (tmp_path / "out").exists()                # 失败不留空文件夹


def test_script_mode_reason_is_none(tmp_path, monkeypatch):
    monkeypatch.setattr(oe, "originpro_available", lambda: False)
    fig = _fig()
    try:
        r = oe.export(fig, tmp_path / "o", "fig", kind="xanes")
    finally:
        plt.close(fig)
    assert r["mode"] == "script" and r["reason"] is None

"""H2：多格式导出一种失败不中断，其余照存；全部失败才抛 ExportError"""
import matplotlib

matplotlib.use("Agg")

import matplotlib.pyplot as plt  # noqa: E402
import pytest  # noqa: E402
from matplotlib.figure import Figure  # noqa: E402

from xafsmith import pubfig  # noqa: E402
from xafsmith.errors import ExportError, XafsmithError  # noqa: E402


def _fig():
    fig = plt.figure(figsize=(2, 2))
    fig.add_subplot(1, 1, 1).plot([0, 1], [0, 1])
    return fig


def _break(monkeypatch, bad):
    orig = Figure.savefig

    def sv(self, fname, *a, **kw):
        if str(fname).lower().endswith(tuple("." + b for b in bad)):
            raise ModuleNotFoundError("No module named 'matplotlib.backends.backend_svg'")
        return orig(self, fname, *a, **kw)
    monkeypatch.setattr(Figure, "savefig", sv)


def test_svg_failure_keeps_other_formats(tmp_path, monkeypatch):
    _break(monkeypatch, ["svg"])
    r = pubfig.save(_fig(), "cap", tmp_path / "f", formats=("tiff", "png", "svg"), dpi=50)
    assert (tmp_path / "f.tiff").is_file() and (tmp_path / "f.png").is_file() and (tmp_path / "f.txt").read_text(encoding="utf-8") == "cap"
    assert not (tmp_path / "f.svg").exists()
    assert [p.name for p in r] == ["f.tiff", "f.png", "f.txt"]
    assert len(r.failed) == 1 and r.failed[0][0] == "svg" and "ModuleNotFoundError" in r.failed[0][1]
    assert "svg" in r.failed_text("zh") and "backend_svg" in r.failed_text("zh") and "were not saved" in r.failed_text("en")


def test_no_failure_has_empty_failed(tmp_path):
    r = pubfig.save(_fig(), "cap", tmp_path / "g", formats=("png",), dpi=50)
    assert r.failed == [] and r.failed_text() == "" and (tmp_path / "g.png").is_file()


def test_all_formats_failed_raises_export_error(tmp_path, monkeypatch):
    _break(monkeypatch, ["svg", "png"])
    with pytest.raises(ExportError) as ei:
        pubfig.save(_fig(), "cap", tmp_path / "h", formats=("png", "svg"), dpi=50)
    assert isinstance(ei.value, XafsmithError) and isinstance(ei.value, RuntimeError)
    assert "png" in str(ei.value) and "svg" in str(ei.value) and "ModuleNotFoundError" in str(ei.value)


def test_cli_figure_partial_failure_exit_1(tmp_path, monkeypatch, capsys):
    """xafsmith figure：svg 失败 → 其余文件保留、stderr 写明原因、退出码 1"""
    import argparse

    from xafsmith import cli, paths, pipeline

    _break(monkeypatch, ["svg"])
    monkeypatch.setattr(pipeline, "build_sample", lambda s: (object(), None))
    monkeypatch.setattr(pubfig, "chik", lambda gs, size, kw, off: (_fig(), "cap"))
    monkeypatch.setattr(paths, "PUBFIGS", tmp_path, raising=False)
    a = argparse.Namespace(kind="chik", samples=["A"], size="single", kweight=2, offset=0, name="t",
                           formats=["png", "svg"], model=None, dataset=None, rmax=6.0, emin=-20, emax=60, re=False)
    with pytest.raises(SystemExit) as e:
        cli.cmd_figure(a)
    assert e.value.code == 1
    cap = capsys.readouterr()
    assert (tmp_path / "t.png").is_file() and (tmp_path / "t.txt").is_file() and not (tmp_path / "t.svg").exists()
    assert "未保存 / not saved: svg" in cap.err and "ModuleNotFoundError" in cap.err


def test_report_layout_error_is_recorded_not_raised(tmp_path, monkeypatch):
    # H9 审查：tight_layout（渲染全部文字）出错也只记在 fig.save_error，不中断整批
    from xafsmith import report

    def boom(self, *a, **k):
        raise ValueError("bad mathtext")
    monkeypatch.setattr(Figure, "tight_layout", boom)
    fig = report._save(Figure(), tmp_path / "x.png")
    assert fig.save_error == "ValueError: bad mathtext" and not (tmp_path / "x.png").exists()

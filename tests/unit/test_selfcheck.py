"""自检（selfcheck）：五种图片格式、originpro 导入、命令行退出码、诊断包里的 selfcheck.json。不启动 Origin。"""
import json
import zipfile

from xafsmith import cli, logs, selfcheck


def test_run_all_formats_ok():
    r = selfcheck.run()
    assert set(r) >= {"formats", "originpro", "ok_all_formats"}
    assert list(r["formats"]) == ["png", "tiff", "svg", "pdf", "eps"]
    for fmt, v in r["formats"].items():
        assert v == {"ok": True, "error": None}, (fmt, v)
    assert r["ok_all_formats"] is True
    assert set(r["originpro"]) >= {"ok", "version", "error"}


def test_format_failure_is_recorded(monkeypatch):
    from matplotlib.figure import Figure
    real = Figure.savefig

    def bad(self, fname, *a, format=None, **k):
        if format == "svg":
            raise ModuleNotFoundError("No module named 'matplotlib.backends.backend_svg'")
        return real(self, fname, *a, format=format, **k)
    monkeypatch.setattr(Figure, "savefig", bad)
    r = selfcheck.run()
    assert r["formats"]["svg"]["ok"] is False
    assert r["formats"]["svg"]["error"].startswith("ModuleNotFoundError: ")
    assert r["formats"]["png"]["ok"] is True
    assert r["ok_all_formats"] is False


def test_cli_selfcheck_exit_code(capsys, monkeypatch):
    cli.main(["selfcheck"])           # 通过时不抛 SystemExit
    out = capsys.readouterr().out
    for fmt in ("png", "tiff", "svg", "pdf", "eps"):
        assert fmt in out
    monkeypatch.setattr(selfcheck, "check_originpro", lambda: {"ok": False, "version": None, "error": "ImportError: x"})
    cli.main(["selfcheck"])           # 不要求 Origin：仍通过
    try:
        cli.main(["selfcheck", "--require-origin"])
    except SystemExit as e:
        assert e.code == 1
    else:
        raise AssertionError("--require-origin 在 originpro 不可导入时应退出码 1")


def test_diagnostics_zip_has_selfcheck(tmp_path):
    z = logs.diagnostics_zip(tmp_path / "d.zip", root=tmp_path)
    with zipfile.ZipFile(z) as f:
        d = json.loads(f.read("selfcheck.json"))
        env = json.loads(f.read("environment.json"))
    assert d["ok_all_formats"] is True
    assert "originpro" in env and "OriginExt" in env

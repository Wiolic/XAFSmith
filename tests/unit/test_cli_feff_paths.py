"""H7：xafsmith feff-paths（列表 / --plot 写 csv 与 png / 错误退出码）。tmp 项目 + 基准测试的 Cu 路径文件。"""
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pandas as pd
import pytest

_TESTS = Path(__file__).resolve().parents[1]
_DEMO = _TESTS / "data" / "demo_project"
_CU = _TESTS / "data" / "benchmark" / "feffcu01.dat"


@pytest.fixture
def proj(tmp_path):
    d = tmp_path / "proj"
    d.mkdir()
    shutil.copy2(_DEMO / "xafsmith.json", d / "xafsmith.json")
    shutil.copytree(_DEMO / "data", d / "data")
    site = d / "output" / "feff" / "Cu_CuK" / "site0"
    site.mkdir(parents=True)
    shutil.copy2(_CU, site / "feff0001.dat")
    shutil.copy2(_CU, site / "feff0002.dat")
    (site / "feff.inp").write_text("TITLE Cu Cu K\nHOLE 1 1.0\n", encoding="utf-8")
    return d


def _run(proj, *args):
    env = dict(os.environ, PYTHONIOENCODING="utf-8")
    env.pop("XAFSMITH_PROJECT", None)
    return subprocess.run([sys.executable, "-m", "xafsmith.cli", "--project", str(proj), "feff-paths", *args],
                          capture_output=True, text=True, encoding="utf-8", env=env)


def test_list_paths_and_site_autodescend(proj):
    r = _run(proj, "output/feff/Cu_CuK")          # 只有一个 site 子目录：自动进入
    assert r.returncode == 0, r.stderr
    assert "feff0001.dat" in r.stdout and "feff0002.dat" in r.stdout and "reff" in r.stdout
    assert not (proj / "output" / "feff_preview").exists()


def test_plot_writes_files(proj):
    r = _run(proj, "output/feff/Cu_CuK", "--plot", "1,2", "--reference", "none", "--sigma2", "0.005")
    assert r.returncode == 0, r.stderr
    out = proj / "output" / "feff_preview"
    names = sorted(p.name for p in out.iterdir())
    assert names == ["Cu_CuK_site0_1_2_k.csv", "Cu_CuK_site0_1_2_mag.png", "Cu_CuK_site0_1_2_r.csv"]
    assert (out / names[1]).stat().st_size > 1000
    rdf = pd.read_csv(out / "Cu_CuK_site0_1_2_r.csv")
    assert "|chi(R)| sum" in rdf.columns and "|chi(R)| exp" not in rdf.columns
    assert "default" in r.stdout and "σ²=0.005" in r.stdout


def test_plot_default_reference_is_sample(proj):
    r = _run(proj, "output/feff/Cu_CuK", "--plot", "1", "--view", "re")
    assert r.returncode == 0, r.stderr
    assert "sample:" in r.stdout or "参照样品" in r.stdout
    assert (proj / "output" / "feff_preview" / "Cu_CuK_site0_1_re.png").exists()


def test_errors_exit_code(proj):
    r = _run(proj, "output/feff/Cu_CuK", "--plot", "9")
    assert r.returncode != 0 and "9" in (r.stderr + r.stdout)
    r = _run(proj, "output/feff/NoSuch")
    assert r.returncode != 0
    r = _run(proj, "output/feff/Cu_CuK", "--plot", "a")
    assert r.returncode != 0

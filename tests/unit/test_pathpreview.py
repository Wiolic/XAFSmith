"""H6 pathpreview：计算层（FEFF 路径预览）。"""
import json
import shutil
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from xafsmith import defaults, paths, pathpreview as pp

_TESTS = Path(__file__).resolve().parents[1]
_DEMO = _TESTS / "data" / "demo_project"
_CU = _TESTS / "data" / "benchmark" / "feffcu01.dat"


@pytest.fixture
def feffdir(tmp_path):
    d = tmp_path / "feff"
    d.mkdir()
    shutil.copy2(_CU, d / "feff0001.dat")
    shutil.copy2(_CU, d / "feff0002.dat")        # 同一文件当第二条路径，只测加和与选择
    return d


@pytest.fixture
def demo_proj(tmp_path):
    d = tmp_path / "proj"
    d.mkdir()
    shutil.copy2(_DEMO / "xafsmith.json", d / "xafsmith.json")
    shutil.copytree(_DEMO / "data", d / "data")
    old = paths.ROOT
    paths.set_root(d)
    try:
        yield d
    finally:
        paths.set_root(old)


def test_constants():
    assert defaults.PATH_PREVIEW == dict(sigma2=0.003, kstep=0.05, kmax_calc=20.0)
    assert defaults.PATH_PREVIEW_FT == dict(kmin=3.0, kmax=12.0, kweight=2, window="hanning", dk=1.0)


def test_sum_matches_ff2chi():
    from larch.xafs import feffpath, ff2chi
    from lmfit import Parameters
    pv = pp.preview(_CU.parent, [_CU.name])
    p = feffpath(str(_CU), s02=1.0, degen=None, e0=0.0, deltar=0.0, sigma2=0.003)
    g = ff2chi([p], k=pv.k, params=Parameters())
    np.testing.assert_allclose(pv.chi_sum, g.chi, rtol=1e-12, atol=0)
    assert pv.ft_source == "default" and pv.ss2 == 0.003 and pv.exp is None
    assert pv.k[0] == 0 and abs(pv.k[-1] - 20.0) < 1e-9


def test_single_path_peak_position():
    pv = pp.preview(_CU.parent, [_CU.name])
    lab = pv.labels[0]
    assert "R_eff 2.55" in lab and "N 12" in lab
    peak = float(pv.r[np.argmax(pv.chir_mag[lab])])
    print("peak R =", peak, "R_eff =", pv.reff[lab])
    assert pv.reff[lab] - 0.5 <= peak <= pv.reff[lab] - 0.15


def test_two_paths_sum_and_numbering(feffdir):
    pv = pp.preview(feffdir, [1, "2"])
    assert pv.labels[0].startswith("#1 ") and pv.labels[1].startswith("#2 ")
    np.testing.assert_array_equal(pv.chi_sum, pv.chi[pv.labels[0]] + pv.chi[pv.labels[1]])
    one = pp.preview(feffdir, [1])
    np.testing.assert_allclose(pv.chi_sum, 2 * one.chi_sum, rtol=1e-14)
    np.testing.assert_allclose(pv.kchi_sum, pv.k ** 2 * pv.chi_sum)
    assert pv.chir_mag_sum.max() > 1.9 * one.chir_mag_sum.max()


def test_missing_path_lists_available(feffdir):
    with pytest.raises(ValueError, match="1–2"):
        pp.preview(feffdir, [5])


def test_larger_ss2_lowers_peak():
    a = pp.preview(_CU.parent, [_CU.name], ss2=0.003)
    b = pp.preview(_CU.parent, [_CU.name], ss2=0.02)
    assert b.chir_mag_sum.max() < a.chir_mag_sum.max()
    assert b.ss2 == 0.02


def test_ft_user_and_kweight_list():
    pv = pp.preview(_CU.parent, [_CU.name], ft=dict(kmin=2, kmax=10, kweight=[3, 1]))
    assert pv.ft_source == "user" and pv.ft["kweight"] == 3 and pv.ft["dk"] == 1.0


def test_reference_candidates_and_default():
    meta = pd.DataFrame(dict(sample=["a", "b", "a", "c", "d"], edge_key=["Ir_L3", "Ir_L3", "Ir_L3", "Ta_L3", "Ir_L3"],
                             use=["0", "1", "1", "1", ""]))
    assert pp.reference_candidates("Ir", "L3", meta) == ["b", "a", "d"]
    assert pp.default_reference("Ir", "L3", meta) == "b"
    assert pp.default_reference("Ta", "L3", meta) == "c"
    assert pp.default_reference("Co", "K", meta) is None


def test_reference_ft_fallbacks():
    meta = pd.DataFrame(dict(sample=["s"], edge_key=["Cu_K"], use=["1"]))
    cfg = {"edges": {"Cu_K": {"norm": {}, "bkg": {}, "ft": dict(kmin=2.5, kmax=14, kweight=[3, 2])}}}
    ft, src = pp.reference_ft("s", cfg, meta)
    assert ft == dict(kmin=2.5, kmax=14, kweight=3, window="hanning", dk=1.0)
    assert src == "sample:s（缺 dk, window 用默认）"
    assert pp.reference_ft(None, cfg, meta) == (defaults.PATH_PREVIEW_FT, "default")


def test_reference_sample_demo(demo_proj):
    from xafsmith import pipeline
    cfg, meta = pipeline.load_config(), pipeline.load_meta()
    ref = pp.default_reference("Cu", "K", meta)
    assert ref == "cu_metal_rt"
    ft, src = pp.reference_ft(ref, cfg, meta)
    assert src == "sample:cu_metal_rt" and ft["kweight"] == 2
    pipeline.run_calib(cfg, meta)
    pv = pp.preview(_CU.parent, [_CU.name], reference=ref, cfg=cfg, meta=meta)
    assert pv.exp is not None and pv.ft_source == src and not pv.notes
    r, mag = pv.exp
    assert 2.0 < r[np.argmax(mag)] < 2.6
    kf, rf = pp.to_frames(pv)
    assert "|chi(R)| exp" in rf.columns and len(rf) == len(pv.r) and list(kf.columns)[0] == "k"


def test_reference_failure_noted(demo_proj):
    from xafsmith import pipeline
    cfg, meta = pipeline.load_config(), pipeline.load_meta()
    pv = pp.preview(_CU.parent, [_CU.name], reference="no_such_sample", cfg=cfg, meta=meta)
    assert pv.exp is None and len(pv.notes) == 1 and "no_such_sample" in pv.notes[0]
    json.dumps(pv.notes)


def test_feff_absorber_edge(feffdir):
    assert pp.feff_absorber_edge(feffdir) == ("Cu", None)           # 没有 feff.inp：只知道吸收原子
    (feffdir / "feff.inp").write_text("TITLE x\nHOLE 4 1.0\n", encoding="utf-8")
    assert pp.feff_absorber_edge(feffdir) == ("Cu", "L3")
    (feffdir / "feff.inp").write_text("TITLE x\nEDGE K\nS02 1.0\n", encoding="utf-8")
    assert pp.feff_absorber_edge(feffdir) == ("Cu", "K")


def test_write_exports_names_and_frames(feffdir, tmp_path):
    site = feffdir.parent / "Cu_CuK" / "site0"
    site.mkdir(parents=True)
    shutil.copy2(_CU, site / "feff0001.dat")
    shutil.copy2(_CU, site / "feff0003.dat")
    pv = pp.preview(site, [1, 3])
    fs = pp.write_exports(pv, site, tmp_path / "out")
    assert [f.name for f in fs] == ["Cu_CuK_site0_1_3_k.csv", "Cu_CuK_site0_1_3_r.csv"]
    kdf, rdf = pp.to_frames(pv)
    assert list(pd.read_csv(fs[1]).columns) == list(rdf.columns)
    assert len(pd.read_csv(fs[0])) == len(kdf)


def test_draw_preview_views(feffdir):
    from matplotlib.figure import Figure
    pv = pp.preview(feffdir, [1, 2])
    for view in ("mag", "re", "k"):
        ax = Figure().subplots()
        pp.draw_preview(ax, pv, view)
        assert len(ax.get_legend_handles_labels()[1]) == 3          # 两条路径 + 和
    assert "σ²=0.003" in pp.info_text(pv) and "默认" in pp.info_text(pv)

"""H3b：“不是谱”的文件给明确提示（FEFF 路径文件、XAFSmith 的 .chik / .chir）。合成文件，头部结构照真实样例写。"""

import numpy as np
import pytest

from xafsmith.readers import ReadError, read_file, read_scan
from xafsmith.readers.base import NoColumnNamesError

FEFF6 = """ IrO2 Ir L3 site 0                                      Feff 6L.02  potph 4.12
 Abs   Z=77 Rmt= 1.120 Rnm= 1.386 LIII shell
 Pot 1 Z= 8 Rmt= 0.856 Rnm= 1.066
 Gam_ch=4.739E+00 H-L exch
 Mu=-8.883E-01 kf=2.410E+00 Vint=-2.301E+01 Rs_int= 1.505
 Path    1      icalc       2                           Feff 6L.02  genfmt 1.44
 -------------------------------------------------------------------------------
   2   2.000   1.9575    2.2819   -0.88827 nleg, deg, reff, rnrmav(bohr), edge
        x         y         z   pot at#
     0.0000    0.0000    0.0000  0  77 Ir       absorbing atom
    -1.3841   -1.3841   -0.0000  1   8 O
    k   real[2*phc]   mag[feff]  phase[feff] red factor   lambda      real[p]@#
"""
FEFF8 = FEFF6.replace("Feff 6L.02  potph 4.12", "Feff8L (EXAFS)       0.1").replace("Feff 6L.02  genfmt 1.44", "")


@pytest.mark.parametrize("head", [FEFF6, FEFF8])
def test_feff_path_file_is_refused(tmp_path, head):
    p = tmp_path / "feff0001.dat"
    p.write_text(head + "".join(f"  {0.1 * i:.3f}  4.5594E+00  0.0000E+00 -1.6739E+00  0.9789E+00  7.7596E+00  2.4132E+00\n"
                                for i in range(30)), encoding="utf-8")
    with pytest.raises(ReadError) as ei:
        read_file(p)
    assert "FEFF" in ei.value.zh and "not a spectrum" in ei.value.en and not isinstance(ei.value, NoColumnNamesError)


def test_xafsmith_result_files_are_refused(tmp_path):
    for name, first in (("a.chik", "# k chi chi*k^2"), ("a.chir", "# R(Å) mag re im")):
        p = tmp_path / name
        p.write_text(first + "\n" + "\n".join(f"{0.05 * i} 0.5 0.1 0.2" for i in range(40)) + "\n", encoding="utf-8")
        with pytest.raises(ReadError, match="XAFSmith"):
            read_file(p)
        with pytest.raises(ReadError) as ei:                       # 指定格式时不拦：错误来自读入本身
            read_file(p, fmt="columns")
        assert "XAFSmith" not in ei.value.zh


def test_nor_file_is_not_blocked(tmp_path):
    e = np.linspace(8900, 9100, 60)
    p = tmp_path / "a.nor"
    p.write_text("# energy mu norm flat dmude\n" + "\n".join(f"{a} {0.1 + (a > 9000)} 0 0 0" for a in e) + "\n", encoding="utf-8")
    assert read_scan(p).element == "Cu"


def test_specified_format_bypasses_not_spectrum(tmp_path):
    p = tmp_path / "feff0001.dat"
    p.write_text(FEFF6, encoding="utf-8")
    with pytest.raises(ReadError) as ei:                           # 指定格式后按该格式读：错误来自读入本身，不是“不是谱”提示
        read_file(p, fmt="xdi")
    assert "FEFF" not in ei.value.zh



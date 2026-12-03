"""自检：图片导出的五种格式能否写出、originpro 能否导入（安装包与开发环境通用）。

- formats：png / tiff / svg / pdf / eps 各画一张小图写到内存，记录成功或错误（类型名: 消息）。
  用 matplotlib.figure.Figure 直接建图，不碰 pyplot 的全局状态。
- originpro：只 import originpro / OriginExt 并读版本号。import 不会启动 Origin（Origin 在第一次建工程时才启动），
  所以没装 Origin 的电脑上这一项也可能是 ok。
命令行：xafsmith selfcheck [--require-origin]；诊断包里的 selfcheck.json 也来自这里。
"""
from __future__ import annotations

import io

FORMATS = ("png", "tiff", "svg", "pdf", "eps")


def _err(ex: BaseException) -> str:
    return f"{type(ex).__name__}: {ex}"


def check_formats() -> dict:
    from matplotlib.backends.backend_agg import FigureCanvasAgg
    from matplotlib.figure import Figure
    out = {}
    for fmt in FORMATS:
        try:
            fig = Figure(figsize=(2, 1.5))
            FigureCanvasAgg(fig)
            ax = fig.add_subplot()
            ax.plot([0, 1, 2], [0, 1, 0.5], label="selfcheck")
            ax.set_xlabel("k (Å⁻¹)")
            buf = io.BytesIO()
            fig.savefig(buf, format=fmt, dpi=72)
            if buf.tell() == 0:
                raise RuntimeError("写出 0 字节")
            out[fmt] = {"ok": True, "error": None}
        except Exception as ex:   # noqa: BLE001  自检要记录任何失败原因
            out[fmt] = {"ok": False, "error": _err(ex)}
    return out


def _version(mod_name: str, mod) -> str:
    v = getattr(mod, "__version__", None)
    if v:
        return str(v)
    try:
        from importlib import metadata
        return metadata.version(mod_name)
    except Exception:   # noqa: BLE001
        return "?"


def check_originpro() -> dict:
    """只 import，不调用任何会启动 Origin 的东西"""
    res = {"ok": False, "version": None, "originext_version": None, "error": None}
    try:
        import originpro
        res["version"] = _version("originpro", originpro)
        import OriginExt
        res["originext_version"] = _version("OriginExt", OriginExt)
        res["ok"] = True
    except Exception as ex:   # noqa: BLE001
        res["error"] = _err(ex)
    return res


def run() -> dict:
    formats = check_formats()
    return {"formats": formats, "originpro": check_originpro(),
            "ok_all_formats": all(v["ok"] for v in formats.values())}

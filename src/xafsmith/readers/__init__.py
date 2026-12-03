"""readers —— 数据读入的格式插件。入口：detect_format / read_file / read_scan。

pipeline 与图形界面统一只调用 read_scan（见 docs/dev/io_readers.md）。
"""
import importlib.metadata
import re
from pathlib import Path

from xafsmith import logs
from .base import ReadError, Reader, guess_element_edge, read_text     # noqa: F401
from .formats import (AthenaXmuReader, BsrfReader, ColumnsReader, PrjReader, XdacReader,  # noqa: F401
                      XdiReader)

REGISTRY = [BsrfReader(), XdiReader(), AthenaXmuReader(), XdacReader(), PrjReader(), ColumnsReader()]
BY_NAME = {r.name: r for r in REGISTRY}
ENTRY_POINT_GROUP = "xafsmith.readers"
_PLUGINS: list = []          # 由 load_plugins 加入的 reader（detect 出错时只跳过它们，内置 reader 行为不变）


def load_plugins():
    """加载第三方读入格式：entry point 组 “xafsmith.readers”，每项给出 Reader 子类或实例。
    插件追加在内置之后（同分时内置优先）；非 Reader、重名、加载出错都只记日志并跳过，绝不影响启动。
    Load third-party readers from the "xafsmith.readers" entry-point group; bad ones are logged and skipped.
    → 新加入的 reader 名列表。"""
    added = []
    try:
        eps = list(importlib.metadata.entry_points(group=ENTRY_POINT_GROUP))
    except Exception:
        logs.log.warning("readers.load_plugins 无法枚举 entry points，已忽略 / cannot enumerate entry points, ignored",
                         exc_info=True)
        return added
    for ep in eps:
        ep_name = getattr(ep, "name", "?")
        try:
            obj = ep.load()
            if isinstance(obj, type) and issubclass(obj, Reader):
                obj = obj()
        except Exception:
            logs.log.warning("读入格式插件“%s”加载失败，已跳过 / reader plugin '%s' failed to load, skipped",
                             ep_name, ep_name, exc_info=True)
            continue
        if not isinstance(obj, Reader):
            logs.log.warning("读入格式插件“%s”不是 Reader 实例，已跳过 / reader plugin '%s' is not a Reader, skipped",
                             ep_name, ep_name)
            continue
        if not obj.name or obj.name in BY_NAME:
            logs.log.warning("读入格式插件“%s”的格式名“%s”为空或重名，已跳过 / reader plugin '%s' has an empty or "
                             "duplicate name '%s', skipped", ep_name, obj.name, ep_name, obj.name)
            continue
        REGISTRY.append(obj)
        BY_NAME[obj.name] = obj
        _PLUGINS.append(obj)
        added.append(obj.name)
    return added


def list_formats():
    """[(名称, 中文说明, English)]，用于 `xafsmith formats` 与界面。"""
    return [(r.name, r.label[0], r.label[1]) for r in REGISTRY]


def _head(path, n=4096):
    return read_text(path, n)


def detect_format(path):
    """→ (reader 名, 置信度)；置信度 < 30 视为未知格式（返回 (None, score)）。"""
    path = Path(path)
    try:
        head = _head(path)
    except OSError as ex:
        raise ReadError(f"无法打开 {path.name}：{ex}", f"Cannot open {path.name}: {ex}") from ex
    best, score = None, 0
    for r in REGISTRY:
        if any(r is p for p in _PLUGINS):
            try:
                s = r.detect(path, head)
            except Exception:                      # 插件出错不能让所有文件都无法识别
                logs.log.warning("读入格式插件“%s”识别 %s 时出错，已跳过 / reader plugin '%s' failed on %s, skipped",
                                 r.name, path.name, r.name, path.name, exc_info=True)
                continue
        else:
            s = r.detect(path, head)
        # 插件与内置 reader 同分时插件优先（通用列文本对数值表格给 30，不能压过专门的插件）
        if s > score or (s == score and s > 0 and any(r is p for p in _PLUGINS)):
            best, score = r.name, s
    return (best, score) if score >= 30 else (None, score)


def resolve_format(fmt, templates=None, columns=None, mode=None):
    """fmt 可以是 reader 名，也可以是 xafsmith.json "formats" 中的模板名 → (reader 名, 列映射, 模式)。"""
    templates = templates or {}
    if fmt in templates:
        tpl = dict(templates[fmt])
        base = tpl.pop("base", "columns")
        tmode = tpl.pop("mode", None)
        columns = {**tpl, **(columns or {})}
        return base, columns, mode or tmode
    return fmt, columns, mode


_FEFF_PATH = re.compile(r"^\s*Path\s+\d+\s+icalc\s+\d+", re.M)


def not_spectrum(path, head):
    """认得出的“不是实验谱”的文件 → (中文, English)，否则 None。只看文件头：
    FEFF 路径文件（feff0001.dat；FEFF6L 与 FEFF8L 的头部都有 “Path n icalc m”、“nleg, deg, reff” 与 “real[2*phc]” 三行）；
    XAFSmith 自己的 .chik / .chir 输出（首行以 “# k ” / “# R” 开头）。"""
    if _FEFF_PATH.search(head) and "nleg, deg, reff" in head and "real[2*phc]" in head:
        return ("这是 FEFF 散射路径文件，不是实验谱：在 FEFF / 拟合页使用",
                "This is a FEFF scattering-path file, not a spectrum; use it on the FEFF / Fit pages")
    first = head.lstrip("﻿").splitlines()[0] if head.strip() else ""
    suffix = Path(path).suffix.lower()
    if suffix == ".chik" and first.startswith("# k "):
        return ("这是 XAFSmith 的处理结果（χ(k)），不是原始谱", "This is an XAFSmith result file (χ(k)), not a raw spectrum")
    if suffix == ".chir" and first.startswith("# R"):
        return ("这是 XAFSmith 的处理结果（χ(R)），不是原始谱", "This is an XAFSmith result file (χ(R)), not a raw spectrum")
    return None


def read_file(path, fmt=None, mode=None, columns=None, group=None, templates=None):
    """读入一个文件，返回 Group 列表（.prj 与 Athena 多列导出可含多组）。fmt 为空时自动识别。"""
    path = Path(path)
    fmt, columns, mode = resolve_format(fmt or None, templates, columns, mode)
    if not fmt:
        try:
            msg = not_spectrum(path, _head(path))
        except OSError:
            msg = None
        if msg:
            raise ReadError(*msg)
        fmt, score = detect_format(path)
        if not fmt:
            raise ReadError(f"{path.name}：无法识别文件格式（置信度 {score}）。可在“格式”中指定，或保存列映射模板",
                            f"{path.name}: unknown file format (score {score}); choose a format or save a column template")
    if fmt not in BY_NAME:
        raise ReadError(f"未知的格式名“{fmt}”，可用：{', '.join(BY_NAME)}",
                        f"Unknown format '{fmt}'; available: {', '.join(BY_NAME)}")
    return BY_NAME[fmt].read(path, mode=mode, columns=columns, group=group)


def read_scan(path, fmt=None, mode=None, columns=None, group=None, templates=None):
    """读入一条谱 → 单个 Group。多组文件（.prj）必须用 group 指定组名。"""
    gs = read_file(path, fmt=fmt, mode=mode, columns=columns, group=group, templates=templates)
    if len(gs) == 1:
        return gs[0]
    names = [getattr(g, "group_name", g.label) for g in gs]
    raise ReadError(f"{Path(path).name} 含 {len(gs)} 组谱，请指定 group：{names}",
                    f"{Path(path).name} has {len(gs)} groups; specify one: {names}")


load_plugins()

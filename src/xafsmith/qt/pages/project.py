"""项目：首页（打开 / 新建、流程进度、输出）、数据登记、一键处理（含处理参数）"""
from __future__ import annotations

from xafsmith import logs
import shutil
from pathlib import Path

import pandas as pd
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QFileDialog, QListWidget, QListWidgetItem

from xafsmith import paths
from xafsmith.common import atomic_path
from xafsmith.errors import failed_text
from .. import widgets as W
from ..state import err_lines, is_project, load_cfg, recent_projects, save_cfg
from ..theme import C, icon
from ..widgets import T, Banner, Card, Page


# 处理参数页的下拉选项：配置里已有、但不在常用列表中的取值原样加入选项，保存时不被改写（E4）
FT_WINDOW_NAMES = ["hanning", "kaiser", "parzen", "welch", "gaussian", "sine"]   # larch xafsft.ftwindow 支持的全部窗


def options_keeping(base, current):
    """常用选项 + 当前值（若不在其中，例如 FT kweight 为列表 [1, 2, 3]、窗写作 "Kaiser-Bessel"）。"""
    opts = list(base)
    if current is not None and current not in opts:
        opts.append(current)
    return opts


def norm2_shown(v):
    """norm2 为 None（未设）时显示 −10（normalize 对 None、0、−10 都取“距末端 10 eV”，数值等价）；0 原样显示。"""
    return -10 if v is None else v


class HomePage(Page):
    """打开或新建项目（侧栏“打开 / 新建项目”进入；不在导航中显示）。流程进度与本项目信息在侧栏“流程与本项目”的悬浮窗口中。"""
    title_zh, title_en, icon_name = "打开或新建项目", "Open or create a project", "home"
    key = "home"
    no_project = True
    hidden = True

    def title(self):
        return T("打开或新建项目", "Open or create a project") if is_project() else T("欢迎使用 XAFSmith", "Welcome to XAFSmith")

    def focus_open(self):
        self.refresh()

    def build(self):
        if not is_project():
            self.header(T("可连接 AI 助手的同步辐射 XAFS 分析软件。打开一个项目文件夹，或新建一个。",
                          "Agent-ready synchrotron XAFS analysis. Open a project folder or create a new one."))
        else:
            self.header(T(f"当前项目：{paths.ROOT.name}。流程进度与本项目信息：把鼠标移到右上角“流程与本项目”。",
                          f"Current project: {paths.ROOT.name}. Workflow and project info: hover “Workflow & project” at the top right."),
                        actions=[W.button(T("打开当前项目文件夹", "Open current project folder"), icon_name="folder",
                                          slot=lambda: W.open_folder(paths.ROOT), tip=str(paths.ROOT))])
        self.add(self._open_card_w(True))

    # ---------------------------------------------------------------- 打开 / 新建
    def _open_card_w(self, expanded):
        card = Card(T("打开或新建项目", "Open or create a project"))
        self._open_card = card
        rec = recent_projects()
        if rec:
            lw = QListWidget()
            for p in rec:
                it = QListWidgetItem(icon("folder", C["text2"], 16), f"{Path(p).name}    —    {p}")
                it.setData(Qt.ItemDataRole.UserRole, p)
                lw.addItem(it)
            rh = lw.fontMetrics().height() + 18               # 每行 = 字高 + 内边距，跟随字体
            lw.setFixedHeight(min(8 * rh, rh * len(rec) + 12))
            lw.itemDoubleClicked.connect(lambda it: self.app.open_project(it.data(Qt.ItemDataRole.UserRole)))
            card.add(W.label(T("最近的项目（双击打开）", "Recent projects (double-click to open)"), "faint"))
            card.add(lw)
        path = W.text(self.state.get("prj_path", ""), T("项目文件夹路径", "Project folder path"))
        path.textChanged.connect(lambda s: self.state.__setitem__("prj_path", s))

        def browse():
            d = QFileDialog.getExistingDirectory(self, T("选择项目文件夹", "Choose project folder"),
                                                 path.text() or str(Path.home()))
            if d:
                path.setText(str(Path(d)))

        def open_():
            f = path.text().strip()
            if not f:
                return
            if paths.is_project(f):
                self.app.open_project(f)
            else:
                W.toast(self, T(f"{f} 中没有 xafsmith.json，不是项目；可以点“新建项目”。",
                                f"{f} has no xafsmith.json; click “Create project”."), "warn")

        path.returnPressed.connect(open_)             # 回车 = 打开

        def create():
            f = path.text().strip()
            if not f:
                return
            from xafsmith.cli import create_project
            create_project(f)
            self.app.open_project(f)
        card.add(W.hbox(path, W.button(T("浏览…", "Browse…"), icon_name="folder", slot=browse), spacing=8))
        card.add(W.hbox(W.button(T("打开", "Open"), slot=open_),
                        W.button(T("新建项目", "Create project"), primary=True, icon_name="plus", slot=create),
                        W.label(T("已有文件不会被覆盖", "Existing files are never overwritten"), "faint"), None))
        from xafsmith import update as xup
        rs = W.check(T("打开项目时恢复上次关闭时的状态（载入的谱、各页设置、做到一半的拟合设置）",
                       "Restore the last session when opening a project (loaded spectra, page settings, half-done fit setup)"),
                     xup.load_settings().get("restore_session", True))
        rs.toggled.connect(lambda on: xup.save_settings(restore_session=bool(on)))
        card.add(rs)
        ca = W.combo(["ask", "save", "discard"], xup.load_settings().get("close_action", "ask"),
                     fmt=lambda v: {"ask": T("每次询问", "Ask every time"), "save": T("总是保存", "Always save"),
                                    "discard": T("不保存（下次从空白开始）", "Don't save (start blank next time)")}[v])
        ca.currentIndexChanged.connect(lambda _i: xup.save_settings(close_action=ca.value()))
        card.add(W.hbox(W.label(T("关闭窗口时保存当前进度：", "On closing, save the current progress:")), ca, None))
        return card


class DataPage(Page):
    title_zh, title_en, icon_name = "数据登记", "Register data", "table"
    key = "data"
    _meta_dirty = False
    _meta_save = None

    def dirty(self):
        if self._meta_dirty:
            return T("data/meta.csv 有未保存的修改", "data/meta.csv has unsaved edits")
        return None

    def save_changes(self):
        if self._meta_save is not None:
            self._meta_save()
        return not self._meta_dirty

    def discard_changes(self):
        self._meta_dirty = False
        self.refresh()

    def build(self):
        from xafsmith import pipeline as pl
        self._meta_dirty = False
        self._meta_save = None
        self.header(T("原始数据放在 data/raw/<批次>/，每个批次带同批测量的单质参比（文件名含 foil / powder / metal）。原始文件只读。",
                      "Raw data go to data/raw/<batch>/, each batch with its elemental reference (file name containing "
                      "foil / powder / metal). Raw files are read-only."))
        # 添加文件
        up = Card(T("添加原始数据", "Add raw data"))
        batch = W.text(self.state.get("batch", "Batch1"))
        batch.textChanged.connect(lambda s: self.state.__setitem__("batch", s))

        def add_files():
            fs, _ = QFileDialog.getOpenFileNames(self, T("选择原始数据文件", "Choose raw data files"), str(Path.home()))
            if not fs:
                return
            d = paths.RAW / (batch.text().strip() or "batch1")
            if not self.confirm_leave():       # 登记会改写 meta.csv：先保存或放弃表格里未保存的编辑
                return
            d.mkdir(parents=True, exist_ok=True)
            copied, skipped, failed = [], [], []
            for f in fs:
                dst = d / Path(f).name
                if dst.exists():
                    skipped.append(dst.name)
                    continue
                try:
                    shutil.copy2(f, dst)
                    copied.append(dst.name)
                except Exception as ex:      # noqa: BLE001
                    logs.log.warning("qt.pages.project.add_files 出错（已忽略或已提示）：%s", f, exc_info=True)
                    failed.append(f"{Path(f).name}: {ex}")
            meta, nreg = pl.scan_raw()           # 复制后直接登记
            try:
                pl.init_config(meta)
            except ValueError as ex:
                self.notice("err", *err_lines(ex))
                return
            msg = T(f"复制 {len(copied)} 个文件到 {paths.rel(d)}", f"Copied {len(copied)} files to {paths.rel(d)}")
            if skipped:
                msg += T(f"；{len(skipped)} 个同名文件已存在，未覆盖", f"; {len(skipped)} already there, not overwritten")
            msg += T(f"；登记新文件 {nreg} 个", f"; {nreg} new files registered")
            if failed:
                self.notice("err", msg, failed)          # 提示条在重建后仍显示
            else:
                W.toast(self, msg)
            self.refresh()

        def scan():
            if not self.confirm_leave():           # 登记会改写 meta.csv：先保存或放弃表格里未保存的编辑
                return
            meta, n = pl.scan_raw()
            try:
                cfg = pl.init_config(meta)
            except ValueError as ex:
                self.notice("err", *err_lines(ex))
                return
            W.toast(self, T(f"新增 {n} 行；吸收边 {list(cfg['edges'])}", f"{n} new rows; edges {list(cfg['edges'])}"))
            self.refresh()
        up.add(W.hbox(W.field(T("批次文件夹", "Batch folder"), batch),
                      W.vbox(None, W.button(T("选择文件，复制到批次并登记…", "Choose files, copy to batch and register…"),
                                            primary=True, icon_name="upload", slot=add_files)),
                      W.vbox(None, W.button(T("扫描 data/raw，登记新文件", "Scan data/raw and register new files"),
                                            icon_name="refresh", slot=scan,
                                            tip=T("用资源管理器直接把文件放进 data/raw 后，点这里登记",
                                                  "After copying files into data/raw with Explorer, click here to register them"))),
                      None, spacing=12))
        self.add(up)
        # meta.csv
        card = Card("data/meta.csv", actions=[
            W.button(T("撤销修改", "Undo edits"), icon_name="refresh", slot=self.discard_changes,
                     tip=T("放弃表格里未保存的修改，从磁盘重读", "Discard unsaved table edits and reload from disk")),
            W.button(T("打开 data 文件夹", "Open data folder"), icon_name="external", slot=lambda: W.open_folder(paths.DATA))])
        if paths.META.exists():
            meta = pd.read_csv(paths.META, dtype=str, encoding="utf-8-sig", keep_default_na=False)       # "None" 原样保留（ref_file）
        else:
            meta = pd.DataFrame()
        if len(meta):
            card.add(W.label(T("双击单元格修改：sample（同名 = 合并）、role、use（0 = 不用，须写 note）、ref_file（校准参比；没有参比时填 none = 先不校准）、note。",
                               "Double-click to edit: sample (same name = merged), role, use (0 = excluded, note required), "
                               "ref_file (calibration reference; none = skip the calibration when there is no reference), note."), "faint"))
            refs = ["", "none"] + sorted(set(meta[meta.role == "reference"].file)) if "role" in meta else ["", "none"]
            editable = [c for c in meta.columns if c not in ("file", "edge_key", "time", "npts", "emax", "batch")]
            tab = W.Table(meta, editable=editable,
                          choices={"role": ["reference", "standard", "sample"], "use": ["1", "0"],
                                   "mode": ["trans", "fluo"], "ref_file": refs}, max_height=460)
            card.add(tab)
            tab.edited.connect(lambda: setattr(self, "_meta_dirty", True))

            def save():
                with atomic_path(paths.META) as tmp:
                    tab.df().to_csv(tmp, index=False, encoding="utf-8-sig")
                self._meta_dirty = False
                W.toast(self, T("已保存 meta.csv。改了 ref_file 或 role 后请在“校准与处理”中重新校准。",
                                "meta.csv saved. After changing ref_file or role, recalibrate under “Calibrate & process”."))
            self._meta_save = save
            card.add(W.hbox(None, W.button(T("保存 meta.csv", "Save meta.csv"), primary=True, icon_name="save", slot=save)))
        else:
            card.add(Banner("info", T("meta.csv 还是空的：添加数据后点“扫描 data/raw”。",
                                      "meta.csv is empty: add data, then click “Scan data/raw”.")))
        self.add(card)
        # 检查
        chk = Card(T("按数据标准检查", "Validate against the data standard"))
        out = W.vbox()

        def validate():
            from xafsmith import schema
            rep = schema.validate(structures=True)
            tab = rep.table()
            W._clear_layout(out.layout())
            out.layout().addWidget(Banner("err" if rep.n_err else "ok",
                                          T(f"{rep.n_err} 个错误，{len(tab) - rep.n_err} 个警告",
                                            f"{rep.n_err} errors, {len(tab) - rep.n_err} warnings")))
            if len(tab):
                out.layout().addWidget(W.Table(tab))
        chk.add(W.hbox(W.label(T("文件是否存在、每条谱是否有参比、参数是否完整、模型路径是否存在。",
                                 "Files present, a reference for every spectrum, complete parameters, model paths present."),
                               "muted"), None, W.button(T("运行检查", "Run check"), icon_name="shield", slot=validate)))
        chk.add(out)
        self.add(chk)


class BatchPage(Page):
    title_zh, title_en, icon_name = "校准与处理", "Calibrate & process", "bolt"
    key = "batch"
    _par_dirty = False
    _par_save = None

    def dirty(self):
        if self._par_dirty:
            return T("处理参数有未保存的修改", "Processing parameters have unsaved edits")
        return None

    def save_changes(self):
        if self._par_save is not None:
            self._par_save()
        return not self._par_dirty

    def discard_changes(self):
        self._par_dirty = False
        self.refresh()

    def build(self):
        from xafsmith import pipeline as pl
        self._par_dirty = False
        self._par_save = None
        self.header(T("每条吸收边一套参数，所有样品共用；保存后按顺序运行 ① ② ③。",
                      "One parameter set per edge, shared by all samples; save, then run ① ② ③ in order."))
        cfg = pl.load_config()
        edges = list(cfg.get("edges", {}))
        if not edges:
            self.add(Banner("info", T("还没有吸收边：先在“数据登记”中扫描 data/raw。",
                                      "No edges yet: scan data/raw under “Register data” first.")))
            return
        self.add(self._params(cfg, edges))
        run = Card(T("批量运行", "Batch run"))
        out = W.vbox()
        self._out = out

        def show(widgets):
            W._clear_layout(out.layout())
            for w in widgets:
                out.layout().addWidget(w)

        b1 = W.button(T("① 质量检查", "① Quality check"), icon_name="shield")
        b2 = W.button(T("② 按参比校准", "② Calibrate with references"), icon_name="target")
        b3 = W.button(T("③ 处理全部样品", "③ Process all samples"), primary=True, icon_name="play")
        for b_, k_ in ((b1, "batch_qc"), (b2, "batch_calib"), (b3, "batch_proc")):
            W.bind_task(b_, k_, "batch")

        def qc_done(df):
            cols = [c for c in ["label", "mode", "e0", "edge_step_mu", "n_glitches", "glitch_E", "i0_drops", "k_snr3",
                                "self_abs_risk", "error"] if c in df]
            self.S.qc = df
            self.S.emit("qc")
            show([W.label(f"→ {paths.rel(paths.QC_CSV)}", "faint"), W.Table(df[cols], max_height=520)])

        def cal_done(res):
            self.S.calib = res
            self.S.emit("calib")
            rows = pd.DataFrame([dict(参比=k, 吸收边=v["edge_key"], 批次=v.get("batch", ""), E0_meas=round(v["e0_meas"], 2),
                                      E_table=v["e_table"], ΔE=round(v["delta_e"], 3), 谱数=len(v["time_gap_hours"]))
                                 for k, v in res.items()])
            if W.en():
                rows.columns = ["Reference", "Edge", "Batch", "E0_meas", "E_table", "ΔE", "Spectra"]
            ws = [W.Table(rows)]
            miss = pl.load_meta().query("ref_file == ''")
            if len(miss):
                ws.insert(0, Banner("warn", T(f"{len(miss)} 条谱没有参比，不能处理：", f"{len(miss)} spectra have no reference: ")
                                    + ", ".join(miss.file)))
            show(ws)

        def proc_done(r):
            df, _ = r
            ff = df.attrs.get("figure_failures")
            warn = [Banner("warn", failed_text(ff, W.LANG["v"], ("图", "figures")))] if ff else []      # H2：单张图存不了不中断
            show(warn + [W.label(T(f"→ {paths.rel(paths.PROC)}/、{paths.rel(paths.FIGS)}/；之后在“载入谱”中按样品载入查看",
                            f"→ {paths.rel(paths.PROC)}/, {paths.rel(paths.FIGS)}/; then load samples under “Load spectra”"),
                          "faint"), W.Table(df, max_height=520)])
        b1.clicked.connect(lambda: W.run_task(self, lambda progress: pl.run_qc(progress=progress), qc_done, T("质量检查中…", "Checking…"), b1,
                                              progress=True, key="batch_qc", excl="batch"))
        b2.clicked.connect(lambda: W.run_task(self, lambda progress: pl.run_calib(pl.load_config(), pl.load_meta(), progress=progress),
                                              cal_done, T("校准中…", "Calibrating…"), b2, progress=True,
                                              key="batch_calib", excl="batch"))
        b3.clicked.connect(lambda: W.run_task(self, lambda progress: pl.process_all(progress=progress), proc_done,
                                              T("校准 → 归一化 → 合并 → χ(k) → FT …", "Calibrate → normalize → merge → χ(k) → FT …"), b3,
                                              progress=True, key="batch_proc", excl="batch"))
        run.add(W.hbox(b1, b2, b3, None))
        run.add(out)
        self.add(run)

    def _params(self, cfg, edges):
        ek = self.state.get("edge", edges[0])
        ek = ek if ek in edges else edges[0]
        c = cfg["edges"][ek]
        sel = W.combo(edges, ek)

        def switch():
            if not self.confirm_leave():              # 取消：把下拉框改回当前吸收边
                sel.blockSignals(True)
                sel.setCurrentIndex(edges.index(ek))
                sel.blockSignals(False)
                return
            self.state["edge"] = sel.value()
            self.refresh()
        sel.currentIndexChanged.connect(lambda *_: switch())
        card = Card(T("处理参数", "Processing parameters"), actions=[
            W.button(T("撤销修改", "Undo edits"), icon_name="refresh", slot=self.discard_changes,
                     tip=T("放弃未保存的修改，从 xafsmith.json 重读", "Discard unsaved edits and reload from xafsmith.json")),
            sel])
        card.add(W.label(T(f"{c['element']} {c['edge']}，表值 E0 = {c.get('e_table')} eV（{c.get('e_table_source', '')}）",
                           f"{c['element']} {c['edge']}, tabulated E0 = {c.get('e_table')} eV ({c.get('e_table_source', '')})"),
                         "muted"))
        el = W.text(", ".join(c.get("elements_in_sample", [c["element"]])))
        card.add(W.field(T("样品中的全部元素（逗号分隔，用于干扰边检查与 k 上限）",
                           "All elements in the sample (comma-separated; for interfering edges and the k limit)"), el))
        n, b, f = c["norm"], c["bkg"], c["ft"]
        pre1, pre2 = W.num(n["pre1"], -2000, -1, 5, 1), W.num(n["pre2"], -2000, -1, 5, 1)
        norm1, norm2 = W.num(n["norm1"], step=10), W.num(norm2_shown(n.get("norm2")), step=10)
        nnorm = W.combo(options_keeping([1, 2, 3], n["nnorm"]), n["nnorm"])
        sm = W.num(n.get("smooth_ev", 1.0), 0, 10, 0.5)
        card.add(W.label(T("归一化", "Normalization"), "h3"))
        card.add(W.fields(("pre1", pre1), ("pre2", pre2), ("norm1", norm1), (T("norm2（≤0 距末端）", "norm2 (≤0: from end)"), norm2),
                          ("nnorm", nnorm), (T("E0 平滑 σ", "E0 smoothing σ"), sm)))
        rbkg = W.num(b["rbkg"], 0.3, 4, 0.1)
        bkw = W.combo(options_keeping([1, 2, 3], b["kweight"]), b["kweight"])
        kmin, kmax, dk = W.num(f["kmin"], 0, 30, 0.1), W.num(f["kmax"], 0, 30, 0.1), W.num(f["dk"], 0, 5, 0.1)
        win = W.combo(options_keeping(FT_WINDOW_NAMES, f["window"]), f["window"])
        fkw = W.combo(options_keeping([1, 2, 3], f["kweight"]), f["kweight"])
        card.add(W.label(T("背景扣除与傅里叶变换", "Background removal & Fourier transform"), "h3"))
        card.add(W.fields(("rbkg", rbkg), (T("背景 k 权重", "bkg k-weight"), bkw), ("kmin", kmin), ("kmax", kmax),
                          ("dk", dk), (T("窗", "Window"), win), (T("FT k 权重", "FT k-weight"), fkw)))
        s0 = c.get("s02_recommended", {})
        s0v, s0e = W.num(s0.get("value", 0.8), 0, 3, 0.01, 3), W.num(s0.get("err", 0.0), 0, 3, 0.01, 3)
        s0s = W.text(s0.get("source", ""))
        card.add(W.label(T("S0²（标样上拟合得到，样品拟合时固定）", "S0² (from the standard; fixed for samples)"), "h3"))
        card.add(W.fields(("S0²", s0v), (T("误差", "Error"), s0e), (T("来源", "Source"), s0s)))

        W.link_range(kmin, kmax, 0.5)
        W.link_range(pre1, pre2, 1.0)
        mark = lambda *_: setattr(self, "_par_dirty", True)        # noqa: E731
        for w_ in (el, pre1, pre2, norm1, norm2, nnorm, sm, rbkg, bkw, kmin, kmax, dk, win, fkw, s0v, s0e, s0s):
            sig = getattr(w_, "valueChanged", None) or getattr(w_, "currentIndexChanged", None) or w_.textChanged
            sig.connect(mark)

        def save():
            cfg2 = load_cfg()
            c2 = cfg2["edges"][ek]
            c2["elements_in_sample"] = [x.strip() for x in el.text().split(",") if x.strip()]
            c2["norm"].update(pre1=pre1.value(), pre2=pre2.value(), norm1=norm1.value(), norm2=norm2.value(),
                              nnorm=nnorm.value(), smooth_ev=sm.value())
            c2["bkg"].update(rbkg=rbkg.value(), kweight=bkw.value())
            c2["ft"].update(kmin=kmin.value(), kmax=kmax.value(), dk=dk.value(), window=win.value(), kweight=fkw.value())
            c2["s02_recommended"] = dict(s0, value=s0v.value(), err=s0e.value(), source=s0s.text())
            try:
                save_cfg(cfg2)
            except ValueError as ex:               # 配置有错误级问题：拒绝保存，原文件不动
                self.notice("err", *err_lines(ex))
                return
            self._par_dirty = False
            W.toast(self, T("已保存到 xafsmith.json；改动后请重新“③ 处理全部样品”。",
                            "Saved to xafsmith.json; run “③ Process all samples” again."))
        self._par_save = save
        card.add(W.hbox(None, W.button(T("保存参数", "Save parameters"), primary=True, icon_name="save", slot=save)))
        return card

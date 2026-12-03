"""xafsmith —— XAFS 处理与拟合命令行（任何 AI / 人都按这个用；文档：xafsmith docs）。

项目（一个含 xafsmith.json 的文件夹）：
  xafsmith new <目录>                    新建标准项目
  xafsmith init                          扫描 data/raw → data/meta.csv、xafsmith.json（不覆盖已有修改）
  xafsmith validate                      按数据标准检查项目
  xafsmith paths                         显示项目各目录
  xafsmith formats                       列出支持的数据格式与项目里保存的列映射模板
  xafsmith inspect <文件> [--format 名 --mode trans|fluo]   显示识别出的格式、列映射、元素与吸收边（哪些是猜的）

数据处理：
  xafsmith list                          样品汇总
  xafsmith qc [--edge Ta_L3]             质量检查 → output/qc/
  xafsmith calib                         按参比校准 → output/calib/calib.json
  xafsmith process [--edge Ta_L3]        校准→归一化→合并→χ(k)→FT → output/processed/、output/figs/
  xafsmith kcheck --edge Ta_L3           干扰吸收边与可用 k 上限

结构与拟合：
  xafsmith structures [--export]         列出 structures/ 中的结构（--export 导出内置结构为 CIF）
  xafsmith feff --structure Ta2O5.cif --absorber Ta --edge L3     （或 --builtin KTaO3；--code feff8 用自洽势）→ output/feff/
  xafsmith feff-paths <FEFF目录> [--plot 1,3 --sigma2 0.003 --reference 样品|none --view mag|re|k]   列出 FEFF 路径；--plot 画所选路径及其和的 χ(R) / χ(k) → output/feff_preview/
  xafsmith fit <模型名或路径>             EXAFS 拟合（models/ 中查找）→ output/fits/、output/figs/
  xafsmith ftest <小模型> <大模型>        嵌套模型 F 检验
  xafsmith compare M1 M2 [M3 …] [--out 文件.csv]   多模型比较表（R、χ²_ν、变量数、相邻模型 F 检验）→ output/fits/model_compare.csv
  xafsmith lcf --sample S --standards A B [--emin -20 --emax 30 --space norm]
  xafsmith plan --formula IrO2 --element Ir --edge L3              样品设计
  xafsmith robust <模型名>                稳健性检查（改变 k/R 范围与 k 权重重复拟合）→ output/fits/
  xafsmith xanes --samples A B [--valence 标样=价态 ...]          边位置/白线/价态估算 → output/xanes/
  xafsmith export-prj --samples A B [--out 文件.prj]               导出 Athena 工程 → output/gui/athena/
  xafsmith methods [--samples A B]       自动生成“方法”段落草稿 → output/reports/方法段落.md
  xafsmith diagnose <模型名>              拟合诊断：残差/噪声、毛刺定位、分段失配与建议

导出：
  xafsmith figure --kind chir --samples A B [--size double --kweight 2] [--origin]   期刊图（xanes/deriv/chik/chir/fit/wavelet）→ output/figs/journal/；--origin 另导出 Origin 工程
  xafsmith summary                       一键汇总报告（Excel + HTML）→ output/reports/
  xafsmith si [--fits "样品|模型" ...] [--lang en]   SI 用拟合方法文本 + 参数表 → output/reports/

AI 助手：
  xafsmith agent [--write]               显示接入信息；--write 写入 AGENTS.md、CLAUDE.md（含本机命令路径）
  xafsmith update [--check]              检查 / 安装 GitHub 上的新版本

  xafsmith gui                           图形界面（独立桌面窗口）
  xafsmith docs                          文档位置
  xafsmith selfcheck [--require-origin]  自检：图片导出五种格式（png/tiff/svg/pdf/eps）与 originpro；任一格式失败退出码 1
  xafsmith cite                          引用方式与免责声明（论文中使用请引用本仓库）

所有命令都可加 --project <目录>；不加时从当前目录向上查找 xafsmith.json。原始数据只读。
"""
from xafsmith import logs
from xafsmith.errors import shown_name
import argparse
import json
import os
import shutil
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
TEMPLATES = HERE / "templates"
DOCS = HERE / "docs"


def _pd():
    import pandas as pd
    pd.set_option("display.width", 250)
    pd.set_option("display.max_columns", 40)
    pd.set_option("display.max_colwidth", 60)
    return pd


# ---------------------------------------------------------------- 项目
def cmd_new(a):
    from . import paths
    for f in create_project(paths.ROOT):
        print("创建", paths.rel(f))
    print(f"\n项目已就绪：{paths.ROOT}\n"
          "下一步：把原始数据放进 data/raw/<批次>/（每个批次带单质参比），然后 xafsmith init，或用图形界面 xafsmith gui")


def create_project(root):
    """按数据标准新建（或补全）项目；已有文件不覆盖。返回新建的文件列表。"""
    from . import paths
    paths.set_root(root)
    paths.ensure()
    copies = {"xafsmith.json": paths.CONFIG, "project.md": paths.PROJECT_MD,
              "meta.csv": paths.META, "structures_README.md": paths.STRUCT / "README.md",
              "model_example.json": paths.MODELS / "_模板.json"}
    made = []
    for src, dst in copies.items():
        if not dst.exists():
            shutil.copy(TEMPLATES / src, dst)
            made.append(dst)
    from . import agent
    made += agent.write(paths.ROOT)          # AGENTS.md / CLAUDE.md（含本机 xafsmith 命令路径）
    return made


def cmd_init(a):
    from . import paths, pipeline as pl
    paths.ensure()
    meta, n = pl.scan_raw()
    cfg = pl.init_config(meta)
    print(f"meta.csv：新增 {n} 行，共 {len(meta)} 行 → {paths.rel(paths.META)}")
    print(f"{paths.MARKER}：吸收边 {list(cfg['edges'])}")
    for f_, why in getattr(pl.scan_raw, "skipped", []):
        print(f"未登记 {f_}：{why}")
    print("请检查 meta.csv 的 sample / role / use / ref_file 列，以及 elements_in_sample；然后 xafsmith validate")


def cmd_formats(a):
    from . import io as xio, paths
    print("支持的数据格式（meta.csv 的 format 列；留空 = 自动识别）：")
    for n, zh, en in xio.list_formats():
        print(f"  {n:11s} {zh}  /  {en}")
    try:
        from . import pipeline as pl
        tpl = (pl.load_config().get("formats") or {}) if paths.CONFIG.exists() else {}
    except Exception:                      # noqa: BLE001
        logs.log.debug("cli.cmd_formats 出错（已忽略或已提示）：%s", paths.CONFIG, exc_info=True)
        tpl = {}
    if tpl:
        print(f"{paths.MARKER} 中保存的列映射模板：")
        for k, v in tpl.items():
            print(f"  {k}: {v}")


def cmd_inspect(a):
    from . import io as xio, paths
    tpl = {}
    if paths.CONFIG.exists():                 # 项目里保存的列映射模板也能用作 --format
        try:
            from . import pipeline as pl
            tpl = pl.load_config().get("formats") or {}
        except Exception:                      # noqa: BLE001
            logs.log.warning("cli.cmd_inspect 读取 formats 模板失败", exc_info=True)
    for f in a.files:
        try:
            fmt, score = xio.detect_format(f)
            if a.format is None:
                print(f"{f}")
                print(f"  识别格式：{fmt}（置信度 {score}）")
            else:
                print(f"{f}")
                print(f"  指定格式：{a.format}")
            gs = xio.read_file(f, fmt=a.format, mode=a.mode, templates=tpl)
        except xio.ReadError as ex:
            print(f"  读入失败：{ex}")
            continue
        for g in gs:
            print(f"  [{getattr(g, 'group_name', g.label)}] 元素/边：{g.element} {g.edge}  模式：{g.mode}  μ 来源：{g.mu_from}"
                  f"  点数：{len(g.energy)}  能量：{g.energy[0]:.1f}–{g.energy[-1]:.1f} eV")
            print(f"    列映射：{g.columns}")
            if g.meta_guessed:
                print(f"    猜测的字段（请核对）：{', '.join(g.meta_guessed)}")
            for w in g.read_warnings:
                print(f"    警告：{w}")


def cmd_validate(a):
    from . import schema
    rep = schema.validate(structures=not a.quick)
    t = rep.table()
    if len(t):
        print(t.to_string(index=False))
    print(f"\n{rep.n_err} 个错误，{len(t) - rep.n_err} 个警告")
    sys.exit(1 if rep.n_err else 0)


def cmd_paths(a):
    from . import paths
    for k in ("ROOT", "CONFIG", "META", "RAW", "STRUCT", "MODELS", "NOTES", "SCRIPTS", "OUT", "QC", "CALIB",
              "PROC", "FEFF", "FITS", "LCF", "FIGS", "REPORTS", "GUI"):
        p = getattr(paths, k)
        print(f"{k:8s} {'✔' if p.exists() else '·'} {p}")


def cmd_cite(a):
    from . import about
    print(about.text_block())


def cmd_docs(a):
    print(DOCS)
    for f in sorted(DOCS.glob("*.md")):
        print("  ", f.name)


def cmd_selfcheck(a):
    from . import selfcheck
    r = selfcheck.run()
    bad = 0
    for fmt, v in r["formats"].items():
        print(f"  {fmt:5s} {'通过 ok' if v['ok'] else '失败 FAIL  ' + v['error']}")
        bad += not v["ok"]
    o = r["originpro"]
    if o["ok"]:
        print(f"  originpro 可导入 importable（originpro {o['version']}，OriginExt {o['originext_version']}；"
              "import 不会启动 Origin / does not start Origin）")
    else:
        print(f"  originpro 不可导入 not importable  {o['error']}")
        if a.require_origin:
            bad += 1
    print("自检通过 / selfcheck passed" if not bad else "自检未通过 / selfcheck FAILED")
    if bad:
        sys.exit(1)


# ---------------------------------------------------------------- 数据处理
def cmd_list(a):
    from . import pipeline as pl
    m = pl.load_meta()
    g = m.groupby("sample", sort=False).agg(edge=("edge_key", "first"), mode=("mode", "first"),
                                            role=("role", "first"), batch=("batch", "first"),
                                            nscans=("file", "size"),
                                            used=("use", lambda s: int((s != "0").sum())))
    _pd()
    print(g.to_string())


def cmd_qc(a):
    from . import paths, pipeline as pl
    _pd()
    df = pl.run_qc(a.edge)
    cols = [c for c in ["label", "mode", "e0", "edge_step_mu", "delta_mut", "delta_mut_from_I1",
                        "self_abs_risk", "n_glitches", "i0_drops", "kmax_data", "k_snr3",
                        "epsilon_k", "error"] if c in df]
    print(df[cols].to_string())
    print(f"→ {paths.rel(paths.QC_CSV)}")


def cmd_calib(a):
    from . import paths, pipeline as pl
    meta = pl.load_meta()
    res = pl.run_calib(pl.load_config(), meta)
    for ref, r in res.items():
        gaps = [v for v in r["time_gap_hours"].values() if v is not None]
        print(f"{r['edge_key']} [{r['batch']}] 参比 {ref}  E0_meas={r['e0_meas']:.2f}  "
              f"E_table={r['e_table']:.2f} ({r['table_source']})  ΔE={r['delta_e']:+.2f} eV  "
              f"{len(r['time_gap_hours'])} 条谱，与参比最大时间差 {max(gaps) if gaps else 'NA'} h")
    miss = meta[meta.ref_file == ""]
    if len(miss):
        print(f"⚠ {len(miss)} 条谱没有参比（不能处理）：", ", ".join(miss.file))
    print(f"→ {paths.rel(paths.CALIB_JSON)}")


def _warn_failed(failed, what=("图", "figures")):
    """H2：单个文件存不了不中断，结束时把失败的列在 stderr（中英文）；已写出的文件保留"""
    if failed:
        from .errors import failed_text
        print(failed_text(failed, "zh", what) + " / " + failed_text(failed, "en", what), file=sys.stderr)


def cmd_process(a):
    from . import paths, pipeline as pl
    _pd()
    df, _ = pl.process_all(edge_keys=[a.edge] if a.edge else None, make_figs=not a.nofig)
    print(df.drop(columns=[c for c in ("scans_used",) if c in df]).to_string())
    print(f"→ {paths.rel(paths.PROC)}/（.nor .chik .chir、process_summary.csv）, {paths.rel(paths.FIGS)}/")
    _warn_failed(df.attrs.get("figure_failures"), ("图", "figures"))


def cmd_kcheck(a):
    from . import pipeline as pl, mut_planner as mp
    cfg, meta = pl.load_config(), pl.load_meta()
    c = cfg["edges"][a.edge]
    emax = float(meta[meta.edge_key == a.edge].emax.astype(float).median())
    kl, df = mp.k_limit(c["elements_in_sample"], c["element"], c["edge"], emax)
    print(f"{a.edge}: 元素 {c['elements_in_sample']}，数据末端（中位）{emax:.0f} eV")
    print(df.to_string() if len(df) else "扫描范围内无干扰边")
    print(f"可用 k 上限 ≈ {kl:.2f} Å⁻¹（还需结合 qc 的 k_snr3 决定 kmax）")


def cmd_sigma2(a):
    """B6：σ²(T) 的 Debye / Einstein 模型（只打印，不写文件）。"""
    from . import sigma2 as s2
    f = Path(a.path_file)
    if not f.exists():
        from . import paths
        f = paths.resolve(a.path_file)
    if not f.exists():
        raise SystemExit(f"找不到 FEFF 路径文件 / FEFF path file not found: {a.path_file}")
    kind = {"eins": "einstein"}.get(a.model, a.model)
    try:
        if a.from_sigma2 is not None:
            if a.T is None:
                raise ValueError("--from-sigma2 需要 --T / --from-sigma2 needs --T")
            th = s2.theta_from_sigma2(f, kind, a.T, a.from_sigma2, static=a.static)
            if th is None:
                print(f"无解：σ² = {a.from_sigma2:g} Å²（T = {a.T:g} K，静态项 {a.static:g}）不在 θ ∈ [10, 5000] K 的范围内 / "
                      "no solution within theta in [10, 5000] K")
                raise SystemExit(1)
            print(f"{kind}: T = {a.T:g} K, σ² = {a.from_sigma2:g} Å² (static {a.static:g}) → θ = {th:.4f} K")
            return
        if a.theta is None:
            raise ValueError("需要 --theta（或用 --from-sigma2 --T 反算） / --theta is required (or use --from-sigma2 --T)")
        temps = s2.parse_temps(a.temps, a.trange)
        vals = s2.sigma2_curve(f, kind, a.theta, temps, static=a.static)
    except ValueError as ex:
        raise SystemExit(str(ex)) from None
    print(f"# {kind}  theta = {a.theta:g} K  static = {a.static:g}  path = {f.name}")
    print("T(K)\tsigma2(A^2)")
    for t, v in zip(temps, vals):
        print(f"{t:g}\t{v:.8f}")


# ---------------------------------------------------------------- 结构与拟合
def cmd_structures(a):
    from . import structures as xs, paths
    if a.export:
        for f in xs.export_builtin():
            print("导出", paths.rel(f))
    print(f"{paths.rel(paths.STRUCT)}/ 中的结构文件：")
    for n in xs.list_structures():
        print("  ", n)
    print("内置结构：", ", ".join(xs.BUILTIN_NAMES))


def cmd_feff(a):
    from . import paths, structures, feff_wrap
    src = a.structure or a.cif
    if not (a.builtin or src):
        sys.exit("需要 --structure <structures/ 中的文件或路径> 或 --builtin <名称>")
    s = structures.builtin(a.builtin) if a.builtin else structures.read_structure(src)
    name = a.builtin or Path(src).stem
    sites = feff_wrap.inequivalent_sites(s, a.absorber)
    print("不等价吸收位点 (index, 多重度):", sites)
    todo = sites if a.site is None else [x for x in sites if x[0] == a.site]
    for idx, mult in todo:
        sfx = "_feff8" if a.code == "feff8" else ""
        out = paths.FEFF / f"{name}_{a.absorber}{a.edge}{sfx}" / f"site{idx}"
        df = feff_wrap.build(s, a.absorber, a.edge, out, site_index=idx, rmax=a.rmax, title=name,
                             code=a.code, scf=a.scf, exchange=a.exchange)
        print(f"\n== {paths.rel(out)}  (多重度 {mult})")
        print(df[["name", "label", "reff", "degen", "nleg", "amp_ratio"]].to_string(index=False))


def _last_kw(kw):
    return kw[-1] if isinstance(kw, list) else kw


def _parse_path_numbers(text):
    """"1,3" / "2-4" / "1,3-5" → [1, 3, 4, 5]"""
    out = []
    for part in str(text).replace(" ", "").split(","):
        if not part:
            continue
        lo, sep, hi = part.partition("-")
        try:
            rng = range(int(lo), int(hi) + 1) if sep else [int(lo)]
        except ValueError:
            raise SystemExit(f"--plot 要路径编号，如 1,3 或 2-4：{text!r} / --plot needs path numbers like 1,3 or 2-4") from None
        out += [n for n in rng if n not in out]
    return out


def cmd_feff_paths(a):
    """H7：列出 FEFF 路径；--plot 时画所选路径（及其和）的 χ(R) / χ(k)，写 csv 与 PNG（计算全在 pathpreview）。"""
    from . import feff_wrap, paths, pathpreview as pp, pipeline as pl, quickfit
    try:
        dd = quickfit.resolve_feff_dir(a.feff_dir)
    except quickfit.QuickFitError as ex:
        raise SystemExit(str(ex)) from None
    if a.plot is None:
        print(f"# {dd}")
        print(feff_wrap.list_paths(dd).drop(columns=["file"]).to_string(index=False))
        return
    nums = _parse_path_numbers(a.plot)
    if not nums:
        raise SystemExit("--plot 没有路径编号 / --plot has no path numbers")
    ref, notes = None, []
    if a.reference is None:
        ab, edge = pp.feff_absorber_edge(dd)
        try:
            meta = pl.load_meta()
            ref = pp.default_reference(ab, edge, meta) if (ab and edge) else None
        except Exception as ex:      # noqa: BLE001  没有 meta：用默认 FT
            notes.append(f"读不到 meta.csv，用默认 FT：{type(ex).__name__}: {ex} / meta.csv unavailable, using the default FT")
    elif a.reference.lower() != "none":
        ref = a.reference
    try:
        pv = pp.preview(dd, nums, ss2=a.sigma2, reference=ref)
    except ValueError as ex:
        raise SystemExit(str(ex)) from None
    pv.notes = notes + pv.notes
    out = paths.ROOT / "output" / "feff_preview"
    files = pp.write_exports(pv, dd, out)
    from matplotlib.figure import Figure
    fig = Figure(figsize=(7.5, 4.6), layout="constrained")
    ax = fig.subplots()
    pp.draw_preview(ax, pv, a.view)
    n = len(pv.labels)
    ax.legend(fontsize=8 if n > 4 else 9, loc="best")
    png = files[0].with_name(files[0].name[:-len("_k.csv")] + f"_{a.view}.png")
    fig.savefig(png, dpi=200)
    files.append(png)
    print("已写出 / written:")
    for f in files:
        print(f"  {f}")
    print(f"FT 来源 / FT source: {pp.ft_source_text(pv)} / {pp.ft_source_text(pv, False)}")
    print(pp.info_text(pv, zh=False))
    for note in pv.notes:
        print(f"注 / note: {note}")


def cmd_fit(a):
    from . import paths, services as sv
    model = sv.load_model(a.model)
    fit = sv.run_model(model, sv.resolve_groups(model))
    summ = fit["summ"]
    print(fit["report"])
    for w in summ["warnings"]:
        print("警告:", w)
    if a.nosave:
        _print_fit_summary(summ)
        print("\n（--nosave：只打印，未写任何文件）")
        return
    saved = sv.save_fit(fit, "xafsmith fit", write_model=False)      # 模型就是读入的源文件，不回写
    _print_fit_summary(summ)
    figs = ", ".join(paths.rel(f) if summ.get("multi") else f"{paths.rel(paths.FIGS)}/{f.name}"
                     for f in saved.files if f.suffix == ".png")
    print(f"→ {paths.rel(paths.FITS)}/{saved.base}.fit_report.txt, {paths.rel(paths.FITS_CSV)}, {figs}")
    _warn_failed(saved.failed)


def _print_fit_summary(summ):
    print(f"\n摘要: R={summ['rfactor']:.4f}  χ²_ν={summ['chi2_reduced']:.2f}  "
          f"N_idp={summ['n_idp']:.1f}  nvarys={summ['nvarys']}")
    if summ.get("multi"):
        print(f"联合拟合 {summ['n_datasets']} 个数据集（上一行为合计值）：")
        for d in summ["datasets"]:
            print(f"  {d['id']}: 样品 {d['sample']}  N_idp={d['n_idp']:.1f}  R={d['rfactor']:.4f}  "
                  f"χ² 占比={d['chi2_share']:.2f}")


def _quickfit_s02(a):
    """--standard / --s02 / --s02-from → (mode, s02, s02_source)；样品所在吸收边由调用方核对。"""
    if a.standard:
        return "standard", None, None
    if a.s02 is not None:
        if not (a.s02 > 0):
            sys.exit("--s02 应大于 0 / --s02 must be > 0")
        return "sample", float(a.s02), dict(manual=True, value=float(a.s02))
    return "sample", None, None


def _quickfit_s02_from(a, sample, edges, s2):
    """--s02-from：取与样品同吸收边、S0² 为拟合量的标样拟合的 S0² → (s02, s02_source)。"""
    ek = edges.get(sample)
    if not ek or len(ek) != 1:
        sys.exit(f"样品 {sample} 的吸收边不唯一或不在 meta.csv / the edge of {sample} is not unique or not in meta.csv")
    cands = [c for c in s2.list_candidates(next(iter(ek))) if c.model == a.s02_from]
    if not cands:
        sys.exit(f"没有同吸收边（{next(iter(ek))}）、S0² 为拟合量的标样拟合“{a.s02_from}” / no standard fit "
                 f"“{a.s02_from}” on {next(iter(ek))} with a fitted S0²")
    return cands[0].value, cands[0].source()


def _quickfit_report(res, table=None):
    """--report：把这次快速拟合写成汇报包（output/reports/<模型名>_<时间>/；与界面“导出汇报包”同一函数）"""
    from . import quickfit_report as qr
    d = qr.default_dir(res)
    failed = []
    page = qr.write(res, d, lang="zh", table=table, failures=failed)
    print(f"→ 汇报包 / report: {page.parent}")
    _warn_failed(failed)


def _quickfit_joint(a, s02, src, kw, edges, s2):
    """≥ 2 个样品（样品模式）→ 联合快速拟合：每样品一行 + 整批判定 + 趋势表；--save 另写趋势 CSV。"""
    from . import paths, pipeline as pl, quickfit as qf, services as sv, trend as tr
    try:
        if a.s02_from:
            s02, src = _quickfit_s02_from(a, a.samples[0], edges, s2)      # 同一边由 build_joint_model 核对
        model = qf.build_joint_model(a.samples, a.feff, a.rmax, s02=s02, s02_source=src, rmin=a.rmin, kweight=kw,
                                     name=(a.name or None), feff_dir2=a.feff2)
        res = qf.run(model)
    except qf.QuickFitError as e:
        sys.exit(f"联合拟合 / joint fit: {e}")
    print(qf.format_joint_text(res), end="\n\n")
    try:
        table = res.trend()
    except Exception as e:      # noqa: BLE001  趋势表失败不影响拟合结果的打印与保存
        print(f"趋势表失败（已略去）/ trend table failed (skipped): {e}")
        table = None
    if table is not None:
        for n in table.attrs["seq_notes"]:
            print("提示:", n)
        print(f"趋势表（序列变量：{tr.SEQ_LABELS[table.attrs['seq_source']]}，来源 {table.attrs['seq_source']}）")
        print(table.drop(columns=["seq_source"]).to_string(index=False))
    two = res.shell2 is not None
    print("\n样品 / sample | N | R (Å) | σ² (Å²) | " + ("N2 | R2 (Å) | σ²2 (Å²) | " if two else "") + "R-factor | 判定 / verdict")
    for r in res.samples:
        p2 = f"{r.phase2['n']:.2f} | {r.phase2['r']:.4f} | {r.phase2['sigma2']:.5f} | " if two else ""
        print(f"{r.sample} | {r.n:.2f} | {r.r:.4f} | {r.sigma2:.5f} | {p2}{r.rfactor:.4f} | "
              f"{r.verdict.summary('zh')} / {r.verdict.summary('en')}")
    print(f"整批 / batch: ΔE0 {res.e0:.2f} eV | R-factor {res.rfactor:.4f} | {res.verdict.summary('zh')} / {res.verdict.summary('en')}")
    if a.report:
        _quickfit_report(res, table)
    if not a.save:
        print("\n（未加 --save：只打印，未写任何文件） / (no --save: nothing written)" + ("（--report 的汇报包除外）" if a.report else ""))
        return
    base = pl.safe(model["name"])
    if (paths.MODELS / f"{base}.json").exists():
        sys.exit(f"模型 {base} 已存在，不覆盖：用 --name 换名 / model {base} already exists and is not overwritten: use --name")
    saved = sv.save_fit(res.fit, "xafsmith quickfit")
    csv = saved.trend
    figs = [paths.rel(f) for f in saved.files if f.suffix == ".png"]
    print(f"→ {paths.rel(paths.MODELS)}/{base}.json, {paths.rel(paths.FITS)}/{base}.fit_report.txt, {paths.rel(paths.FITS_CSV)}, "
          + (f"{paths.rel(csv)}, " if csv else "") + ", ".join(str(f) for f in figs))
    _warn_failed(saved.failed)


def cmd_quickfit(a):
    """快速拟合：只拟合第一壳层并给出判定；默认只打印，--save 才写 models/、拟合记录与图。
    样品模式给 ≥ 2 个样品 → 联合拟合（公共窗口、共享 ΔE0、趋势表）；标样模式只能一个样品。"""
    from . import paths, pipeline as pl, quickfit as qf, s02_source as s2, services as sv
    mode, s02, src = _quickfit_s02(a)
    if mode == "standard" and len(a.samples) > 1:
        sys.exit("标样模式只能选一个样品（联合拟合只用于样品） / standard mode takes a single sample (joint fits are for samples)")
    kw = [int(x) for x in a.kweight.split(",") if x.strip()] if a.kweight else None
    meta = pl.load_meta()
    edges = s2.sample_edges(meta)
    if len(a.samples) >= 2:
        return _quickfit_joint(a, s02, src, kw, edges, s2)
    results = []
    for sample in a.samples:
        try:
            if mode == "sample" and a.s02_from:
                s02, src = _quickfit_s02_from(a, sample, edges, s2)
            model = qf.build_model(sample, a.feff, a.rmax, mode, s02=s02, s02_source=src, rmin=a.rmin, kweight=kw,
                                   name=(a.name or None), feff_dir2=a.feff2)
            res = qf.run(model)
        except qf.QuickFitError as e:
            sys.exit(f"{sample}: {e}")
        results.append(res)
        print(qf.format_text(res), end="\n\n")
    two = a.feff2 is not None
    print("样品 / sample | N | R (Å) | σ² (Å²) | " + ("N2 | R2 (Å) | σ²2 (Å²) | " if two else "") + "ΔE0 (eV) | S0² | R-factor | 判定 / verdict")
    for r in results:
        p2 = f"{r.phase2['n']:.2f} | {r.phase2['r']:.4f} | {r.phase2['sigma2']:.5f} | " if r.phase2 else ""
        print(f"{r.sample} | {r.n:.2f} | {r.r:.4f} | {r.sigma2:.5f} | {p2}{r.e0:.2f} | {r.s02:.3f} | {r.rfactor:.4f} | "
              f"{r.verdict.summary('zh')} / {r.verdict.summary('en')}")
    if a.report:
        for r in results:
            _quickfit_report(r)
    if not a.save:
        print("\n（未加 --save：只打印，未写任何文件） / (no --save: nothing written)" + ("（--report 的汇报包除外）" if a.report else ""))
        return
    for r in results:
        base = pl.safe(r.model["name"])
        target = paths.MODELS / f"{base}.json"
        if target.exists():
            sys.exit(f"模型 {base} 已存在，不覆盖：用 --name 换名 / model {base} already exists and is not overwritten: use --name")
    for r in results:
        sr = sv.save_fit(r.fit, "xafsmith quickfit")
        base = sr.base
        print(f"→ {paths.rel(paths.MODELS)}/{base}.json, {paths.rel(paths.FITS)}/{base}.fit_report.txt, "
              f"{paths.rel(paths.FITS_CSV)}, {paths.rel(paths.FIGS)}/{base}_fit.png")
        _warn_failed(sr.failed)


def cmd_trend(a):
    """C2：联合拟合 → 趋势表（N、R、σ²、ΔE0 及 1σ 误差、边位置）；不加 --nosave 时写 CSV、PNG 与 params.json。"""
    from . import paths, pipeline as pl, fit_exafs as fx, pubfig, services as sv, trend as tr
    model = sv.load_model(a.model)
    if not fx.is_multi(model) or len(model["datasets"]) < 2:
        sys.exit(f"模型 {model['name']} 不是 ≥2 个数据集的联合拟合模型，趋势表需要序列数据 / "
                 f"model {model['name']} is not a joint fit of ≥2 datasets; the trend table needs a series")
    panels = [x.strip() for x in a.panels.split(",") if x.strip()]
    bad = [x for x in panels if x not in pubfig.TREND_PANELS]
    if bad or not panels:
        sys.exit(f"--panels 只能取 {','.join(pubfig.TREND_PANELS)}（逗号分隔） / --panels takes {','.join(pubfig.TREND_PANELS)}")
    summ = sv.run_model(model, sv.resolve_groups(model))["summ"]
    meta, proc = tr.load_project_tables()
    table = tr.trend_table(summ, model, meta, proc)
    for n in table.attrs["seq_notes"]:
        print("提示:", n)
    if "E0" in panels and not table["E0_edge"].notna().any():
        print("提示: process_summary.csv 里没有这些样品的 E0，边位置面板略去")
        panels = [x for x in panels if x != "E0"] or ["N"]
    print(f"序列变量：{tr.SEQ_LABELS[table.attrs['seq_source']]}（来源 {table.attrs['seq_source']}）")
    print(table.drop(columns=["seq_source"]).to_string(index=False))
    for n in table.attrs["n_composite"]:
        print(f"注意: 路径 {n} 的 N 为复合表达式，未给误差")
    if a.nosave:
        return
    import matplotlib.pyplot as plt
    base = pl.safe(model["name"])
    csv = tr.save_trend(table, base, model["name"], "xafsmith trend")
    paths.FIGS.mkdir(parents=True, exist_ok=True)
    fig, cap = pubfig.trend(table, panels=panels, xlabel=a.seq_label, model=model["name"])
    png = paths.FIGS / f"{base}_trend.png"
    fig.savefig(png, dpi=300)
    plt.close(fig)
    print(f"\n→ {paths.rel(csv)}, {paths.rel(png)}, {paths.rel(csv.with_name(base + '_trend.params.json'))}")
    print(cap)


def cmd_ftest(a):
    from . import fit_exafs as fx, services as sv
    m1, m2 = sv.load_model(a.small), sv.load_model(a.large)
    for msg in fx.ftest_blockers(m1, m2):
        print(msg)
    r1 = sv.run_model(m1, sv.resolve_groups(m1))["result"]
    r2 = sv.run_model(m2, sv.resolve_groups(m2))["result"]
    print(json.dumps(fx.hamilton_test(r1, r2), ensure_ascii=False, indent=2))


def cmd_msbind(a):
    """B5：多重散射路径的 ΔR / σ² 绑定建议；只打印，加 --out 才另存新模型（不覆盖已有模型）。"""
    from . import paths, msbind as mb, services as sv
    from .common import write_params, write_text_atomic
    model = sv.load_model(a.model)
    blocks = [(d.get("id") or d.get("sample"), d) for d in model["datasets"]] if "datasets" in model         else [(model.get("sample", ""), model)]
    if a.dataset:
        blocks = [(i, d) for i, d in blocks if i == a.dataset or d.get("sample") == a.dataset]
        if not blocks:
            raise SystemExit(f"模型 {a.model} 中没有数据集 {a.dataset} / no dataset {a.dataset} in model {a.model}")
    out_name = None
    if a.out:
        out_name = a.out[:-5] if a.out.endswith(".json") else a.out
        target = paths.MODELS / f"{out_name}.json"
        if target.exists():
            raise SystemExit(f"模型 {out_name} 已存在，不覆盖：换一个 --out 名字 / model {out_name} already exists and "
                             "is not overwritten: choose another --out name")
    import copy
    new = copy.deepcopy(model)
    allchanged, rowsout = [], []
    for (ds_id, d) in blocks:
        rows = mb.model_rows(d["paths"])
        sugg = mb.suggest(rows)
        print(f"\n数据集 {ds_id}：{len(sugg)} 条多重散射路径 / dataset {ds_id}: {len(sugg)} multiple-scattering path(s)")
        for s in sugg:
            r = rows[s["index"]]
            print(f"  [{s['index']}] {s['label']}")
            for fld, cur, new_, basis in (("deltar", r["deltar"], s["deltar"], s["basis_deltar"]),
                                          ("sigma2", r["sigma2"], s["sigma2"], s["basis_sigma2"])):
                if new_ is None:
                    why = s["problem"] or s["sigma2_problem"]
                    print(f"      {fld:7s} 现在 {cur}  →  无建议：{why}")
                else:
                    tag = "一致 / same" if mb.equivalent(cur, new_) else "建议 / suggest"
                    print(f"      {fld:7s} 现在 {cur}  →  {new_}  [{tag}]  {basis}")
            rowsout.append(dict(dataset=ds_id, index=s["index"], label=s["label"], deltar_now=r["deltar"],
                                deltar_suggest=s["deltar"], sigma2_now=r["sigma2"], sigma2_suggest=s["sigma2"],
                                exact=s["exact"], problem=s["problem"] or s["sigma2_problem"]))
        if out_name:
            nd = next(x for x in (new["datasets"] if "datasets" in new else [new])
                      if (x.get("id") or x.get("sample")) == ds_id)
            allchanged += [f"{ds_id}/{c}" for c in mb.apply_to_paths(nd["paths"], sugg)]
    if out_name:
        new["name"] = out_name
        target.parent.mkdir(parents=True, exist_ok=True)
        write_text_atomic(target, json.dumps(new, ensure_ascii=False, indent=2))
        write_params(target.with_suffix(".params.json"),
                     dict(source_model=a.model, dataset=a.dataset, changed=allchanged, suggestions=rowsout,
                          SS_TOL=mb.SS_TOL, BOND_TOL=mb.BOND_TOL, COLLINEAR_DEG=mb.COLLINEAR_DEG), "xafsmith msbind")
        print(f"\n→ {paths.rel(target)}（改动 {len(allchanged)} 处）；原模型未改动 / the original model is unchanged")
    else:
        print("\n建议依赖几何假设（见依据）；三角路径的 σ² 是独立键近似。未写任何文件（加 --out 另存新模型）。")


def cmd_compare(a):
    from . import fit_exafs as fx, services as sv
    if len(a.models) < 2:
        sys.exit("compare 至少需要 2 个模型 / compare needs at least 2 models")
    entries = []
    for name in a.models:
        model = sv.load_model(name)
        fit = sv.run_model(model, sv.resolve_groups(model))
        entries.append(dict(name=model["name"], model=model, result=fit["result"], summ=fit["summ"]))
    df = fx.compare_models(entries)
    print(df.to_string(index=False))
    print("\n" + fx.COMPARE_NOTE)
    out = sv.save_compare(df, a.models, "xafsmith compare", a.out)
    print(f"→ {out}")


def cmd_lcf(a):
    from . import paths, pipeline as pl, fit_lcf as lc, services as sv
    _pd()
    smp, _ = pl.build_sample(a.sample, do_chi=a.space == "chik")
    stds = [pl.build_sample(s, do_chi=a.space == "chik")[0] for s in a.standards]
    kws = dict(xmin=a.emin, xmax=a.emax, space=a.space)
    r = lc.lcf(smp, stds, sum_to_one=not a.free, **kws)
    print(f"LCF {a.sample}  {a.space} [{a.emin}, {a.emax}]  R因子={r['rfactor']:.5f}  Σw={r['sum_weights']:.3f}")
    for k in r["weights"]:
        print(f"  {k:30s} {r['weights'][k]:.3f} ± {r['weights_err'][k]:.3f}")
    print("\n单一标样比较：")
    print(lc.single_standard_compare(smp, stds, **kws).to_string(index=False))
    if len(stds) > 2:
        print("\n全部组合（前 10）：")
        print(lc.fit_all_combinations(smp, stds, **kws).head(10).to_string())
    files = sv.save_lcf(r, sample=a.sample, standards=a.standards, kwargs=dict(kws, sum_to_one=not a.free),
                        note=a.note, tool="xafsmith lcf")
    print(f"→ {paths.rel(paths.LCF_CSV)}, {paths.rel(files[1]) if not files.failed else ''}")
    _warn_failed(files.failed)


def cmd_plan(a):
    from . import mut_planner as mp
    r = mp.recommend_mass(a.formula, a.area, a.element, a.edge, a.target, a.diluent, a.mass_diluent)
    print(json.dumps(r, ensure_ascii=False, indent=2, default=float))
    if a.mass:
        print(json.dumps(mp.mut_for_mass(a.formula, a.mass, a.area, a.element, a.edge, a.diluent,
                                         a.mass_diluent), ensure_ascii=False, indent=2, default=float))


def cmd_robust(a):
    from . import fit_exafs as fx, services as sv
    model = sv.load_model(a.model)
    if fx.is_multi(model):
        sys.exit("多数据集模型暂不支持稳健性检查 / "
                 "robustness checks are not yet supported for multi-dataset models")
    g = sv.resolve_groups(model)
    fit = sv.run_model(model, g)
    tab, ver = fx.robustness(g, model, progress=lambda f, n: print(f"  {n}"))
    sv.save_robustness(fit, tab, ver, "xafsmith robust")
    base = sv.safe(fit["summ"]["model"])
    print(ver.to_string(index=False))
    print(f"→ output/fits/{base}_robustness*.csv")


def cmd_xanes(a):
    from . import paths, pipeline as pl, services as sv, xanes as xx
    gs = [pl.build_sample(s)[0] for s in a.samples]
    tab = xx.features_table(gs, a.wl_window)
    sv.save_xanes(tab, wl_window=a.wl_window, tool="xafsmith xanes")
    print(tab.round(4).to_string(index=False))
    if a.valence:
        std = dict(x.split("=", 1) for x in a.valence)
        t = tab.set_index("sample")
        cal = xx.valence_calibration([t.loc[s, a.position] for s in std], [float(v) for v in std.values()])
        print(f"\n{a.position} = {cal['a']:.4g}·价态 + {cal['b']:.6g}  (R²={cal['r2']:.4f}, n={cal['n']})")
        for s in t.index:
            if s not in std:
                v, err = xx.predict_valence(cal, float(t.loc[s, a.position]))
                print(f"  {s}: 价态 {v:.2f} ± {err:.2f}")
    print(f"→ {paths.rel(paths.XANES_CSV)}（已写入 {len(tab)} 条（同名样品覆盖））")


def cmd_export_prj(a):
    from . import paths, pipeline as pl, io as xio
    gs = [pl.build_sample(s)[0] for s in a.samples]
    out = Path(a.out) if a.out else paths.GUI / "athena" / f"{paths.ROOT.name}_xafsmith.prj"
    xio.write_prj(gs, out)
    print(f"→ {out}（{len(gs)} 条谱）")


def cmd_methods(a):
    from . import methods_text as mt
    p, r = mt.save(a.samples or None)
    print(r["zh"], "\n\n", r["en"], f"\n\n→ {p}")


def cmd_update(a):
    from . import update as xup
    u = xup.check()
    if u["latest"] is None:
        print("无法连接 GitHub")
        return
    print(f"当前 {u['current']}，GitHub 上 {u['latest']}" + ("（有新版本）" if u["newer"] else "（已是最新）"))
    if u["newer"] and not a.check:
        ok, log = xup.upgrade()
        print(log[-1500:])
        print("更新完成" if ok else "更新失败")


def cmd_diagnose(a):
    from . import fit_exafs as fx, services as sv
    model = sv.load_model(a.model)
    g = sv.resolve_groups(model)
    fit = sv.run_model(model, g)
    summ = fit["summ"]
    print(f"R 因子 {summ['rfactor']:.4f}  χ²_ν {summ['chi2_reduced']:.2f}  变量 {summ['nvarys']} / N_idp {summ['n_idp']:.1f}")
    if summ.get("multi"):
        for d in fx.normalize_model(model)["datasets"]:
            print(f"\n===== 数据集 {d['id']}（样品 {d['sample']}） =====")
            _print_diag(fx.diagnose(fit["curves"][d["id"]], d, e0=getattr(g[d["id"]], "e0", None),
                                    kweight=_last_kw(d["kweight"])))
        return
    _print_diag(fx.diagnose(fit["curves"], model, e0=getattr(g, "e0", None),
                            kweight=_last_kw(model["kweight"])))


def _print_diag(dg):
    print(f"窗口内残差 RMS {dg['resid_R']:.4f}   白噪声估计 {dg['noise_R']:.4f}   残差/噪声 {dg['ratio']:.1f}")
    print("\nk 分段残差：\n" + dg["k_segments"].round(3).to_string(index=False))
    print("\nR 分段局部失配：\n" + dg["r_segments"].round(3).to_string(index=False))
    print("\n建议：")
    for h in dg["hints"]:
        print(" -", h)


def cmd_summary(a):
    from . import paths, summary
    out = summary.build(title=a.title)
    print(f"→ {paths.rel(out)}（汇总.xlsx、汇总报告.html）")


SIZE_ALIAS = {"single": "单栏 85 mm", "1.5": "1.5 栏 120 mm", "double": "双栏 178 mm", "slide": "汇报 16:9"}


def _figure_wavelet(a, size):
    """--kind wavelet：1–2 个样品的小波图（矩阵来自 wavelet.compute，与小波页同一函数；kmax 取样品处理设置）"""
    from . import defaults, pipeline as pl, pubfig as pf, wavelet as xwav
    D = defaults.WAVELET
    if len(a.samples) > 2:
        sys.exit("--kind wavelet 最多 2 个样品 / at most 2 samples")
    if a.cmap not in defaults.WAVELET_CMAPS:
        sys.exit(f"--cmap 可选：{', '.join(defaults.WAVELET_CMAPS)} / choose one of these")
    kind = (a.wavelet or D["kind"]).capitalize()
    if kind not in ("Morlet", "Cauchy"):
        sys.exit("--wavelet 可选 morlet / cauchy")
    kw = D["kweight"] if a.kweight is None else a.kweight
    rmax = D["rmax"] if a.rmax is None else a.rmax
    eta = D["eta"] if a.eta is None else a.eta
    sigma = D["sigma"] if a.sigma is None else a.sigma
    try:
        wins = pf.parse_windows(a.windows if a.windows is not None else D["windows"])
    except ValueError as ex:
        sys.exit(str(ex))
    cfg = pl.load_config()
    items, pts = [], []
    for s in a.samples:
        g = pl.build_sample(s, cfg)[0]
        if not hasattr(g, "chi"):
            sys.exit(f"样品 {s} 没有 χ(k)（没有可用边或 EXAFS 区）/ sample {s} has no χ(k)")
        kmax = pl.edge_cfg(cfg, g.edge_key, s)["ft"]["kmax"]
        kk, rr, Wt = xwav.compute(g.k, g.chi, kind=kind, kweight=kw, rmax=rmax, eta=eta, sigma=sigma, kmax=kmax)
        items.append(dict(k=kk, r=rr, W=Wt, label=s))
        pts.append(pf.wavelet_maxima(kk, rr, Wt, wins) if a.maxima else [])
    return pf.wavelet_fig(items, size=size, rmax=rmax, kweight=kw, cmap=a.cmap, reverse=a.reverse, shared=a.shared,
                          maxima=pts if a.maxima else None, kind=kind, eta=eta, sigma=sigma)


def _figure_origin(fig, a, name):
    """--origin：同一张图另导出 Origin 工程（output/figs/journal/origin/<名字_种类_样品>/；与图片导出页同一套命名与函数）"""
    from . import origin_export as oe, paths
    stem = oe.export_stem(name, a.kind, a.samples or [a.model or ""])
    od = oe.unique_dir(paths.PUBFIGS / "origin", stem)
    try:
        r = oe.export(fig, od, od.name, kind=a.kind)
    except Exception as ex:      # noqa: BLE001
        print(f"Origin 导出失败 / Origin export failed: {type(ex).__name__}: {ex}", file=sys.stderr)
        sys.exit(1)
    print(f"Origin: mode={r['mode']}")
    if r["mode"] == "originpro":
        print("→", paths.rel(Path(r["opju"])))
    else:
        print("→", paths.rel(Path(r["script"])), "（在 Origin 脚本窗口运行 / run in Origin's script window）")
        if r.get("reason"):
            print("reason:", r["reason"])


def cmd_figure(a):
    import datetime
    import re as _re
    from . import paths, pipeline as pl, pubfig as pf, fit_exafs as fx, services as sv
    size = SIZE_ALIAS.get(a.size, a.size) if a.size else None      # 缺省：wavelet 按谱数选，其余单栏
    if a.kind != "wavelet":
        size = size or SIZE_ALIAS["single"]
        a.kweight = 2 if a.kweight is None else a.kweight
        a.rmax = 6.0 if a.rmax is None else a.rmax
    if a.kind == "fit":
        if not a.model:
            sys.exit("--kind fit 需要 --model <模型名>")
        m0 = sv.load_model(a.model)
        if fx.is_multi(m0):
            dl = fx.normalize_model(m0)["datasets"]
            ids = [d["id"] for d in dl]
            if a.dataset not in ids:
                sys.exit(f"多数据集模型需要 --dataset ID，可选：{', '.join(ids)} / "
                         f"a multi-dataset model needs --dataset ID, one of: {', '.join(ids)}")
            fit = sv.run_model(m0, sv.resolve_groups(m0))
            summ = fit["summ"]
            i = ids.index(a.dataset)
            fig, cap = pf.fit(fit["curves"][a.dataset], fx.dataset_view(summ, a.dataset), size,
                              kweight=a.kweight, rmax=a.rmax, model=dl[i])
        else:
            fit = sv.run_model(m0, sv.resolve_groups(m0))
            fig, cap = pf.fit(fit["curves"], fit["summ"], size, kweight=a.kweight, rmax=a.rmax, model=m0)
    else:
        if not a.samples:
            sys.exit("需要 --samples 样品1 样品2 …")
        if a.kind == "wavelet":
            fig, cap = _figure_wavelet(a, size)
        else:
            gs = [pl.build_sample(s)[0] for s in a.samples]
            if a.kind in ("xanes", "deriv"):
                fig, cap = pf.xanes(gs, size, (a.emin, a.emax), a.offset, deriv=a.kind == "deriv")
            elif a.kind == "chik":
                fig, cap = pf.chik(gs, size, a.kweight, a.offset)
            else:
                fig, cap = pf.chir(gs, size, a.kweight, a.rmax, a.offset, a.re)
    name = a.name or f"{a.kind}_{datetime.datetime.now():%Y%m%d_%H%M%S}"
    files = pf.save(fig, cap, paths.PUBFIGS / _re.sub(r"[^\w.-]+", "_", name), a.formats)
    print("图注 / caption:", cap)
    for f in files:
        print("→", paths.rel(f))
    if getattr(a, "origin", False):
        _figure_origin(fig, a, name)
    if files.failed:        # H2：失败的格式不影响其余；有任何失败则退出码 1
        print("未保存 / not saved: " + "; ".join(f"{fm}（{why}）" for fm, why in files.failed), file=sys.stderr)
        sys.exit(1)


def cmd_agent(a):
    from . import paths, agent
    if a.write:
        for f in agent.write(paths.ROOT):
            print("写入", paths.rel(f))
    print(agent.main_text(paths.ROOT))
    if not a.write:
        print("\n示例提问 / example prompts:")
        for z, e in zip(agent.EXAMPLES_ZH, agent.EXAMPLES_EN):
            print(" -", z, "\n  ", e)


def cmd_si(a):
    from . import paths, si_text
    keys = a.fits or None
    if a.list:
        for k in si_text.fit_keys():
            print(k)
        return
    p, r = si_text.save(keys)
    print(r["en"] if a.lang == "en" else r["zh"])
    print()
    print(si_text.table_markdown(r["table"]))
    print(f"\n→ {paths.rel(p)}、SI_EXAFS拟合参数表.csv")


def _splash():
    """先显示启动画面，再导入 pandas / scipy / larch 等大库（冷启动时要十几秒，不显示会以为没打开）。失败就不显示。"""
    try:
        from PySide6.QtCore import Qt
        from PySide6.QtGui import QPixmap, QColor, QPainter, QFont
        from PySide6.QtWidgets import QApplication, QSplashScreen
        from . import update as xup
        qa = QApplication.instance() or QApplication(sys.argv)
        en = xup.load_settings().get("lang", "zh") == "en"
        pix = QPixmap(420, 160)
        pix.fill(QColor("#ffffff"))
        p = QPainter(pix)
        logo = QPixmap(str(Path(__file__).parent / "assets" / "xafsmith.png"))
        if not logo.isNull():
            p.drawPixmap(24, 40, logo.scaled(80, 80, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation))
        p.setPen(QColor("#1f2937"))
        f = QFont()
        f.setPointSize(18)
        f.setBold(True)
        p.setFont(f)
        p.drawText(124, 76, "XAFSmith")
        f.setPointSize(10)
        f.setBold(False)
        p.setFont(f)
        p.setPen(QColor("#6b7280"))
        p.drawText(124, 104, "Starting…" if en else "正在启动…")
        p.end()
        sp = QSplashScreen(pix, Qt.WindowType.WindowStaysOnTopHint)
        sp.show()
        qa.processEvents()
        return sp
    except Exception:                          # noqa: BLE001
        logs.log.debug("cli._splash 出错（已忽略）", exc_info=True)
        return None


def cmd_gui(a):
    from . import paths
    splash = _splash()
    from .qt.app import run                   # PySide6 原生窗口
    sys.exit(run(paths.ROOT if paths.is_project(paths.ROOT) else None, splash=splash))


# ---------------------------------------------------------------- 入口
def build_parser():
    ap = argparse.ArgumentParser(prog="xafsmith", description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--project", help="项目目录（默认：从当前目录向上查找 xafsmith.json）")
    ap.add_argument("--version", action="store_true")
    ap.add_argument("--debug", action="store_true", help="出错时显示完整 traceback（缺省只打印一行错误）")
    sp = ap.add_subparsers(dest="cmd")
    # --project 既可写在子命令前（xafsmith --project D gui），也可写在后（xafsmith gui --project D）
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--project", default=argparse.SUPPRESS, help="项目目录")
    common.add_argument("--debug", action="store_true", default=argparse.SUPPRESS,
                        help="出错时显示完整 traceback")
    _add = sp.add_parser
    sp.add_parser = lambda *a, **k: _add(*a, parents=[common], **k)
    p = sp.add_parser("new", help="新建标准项目"); p.add_argument("dir"); p.set_defaults(f=cmd_new)
    sp.add_parser("init", help="登记 data/raw").set_defaults(f=cmd_init)
    p = sp.add_parser("validate", help="按数据标准检查"); p.add_argument("--quick", action="store_true", help="不读结构文件")
    p.set_defaults(f=cmd_validate)
    sp.add_parser("paths", help="显示项目目录").set_defaults(f=cmd_paths)
    sp.add_parser("formats", help="支持的数据格式").set_defaults(f=cmd_formats)
    p = sp.add_parser("inspect", help="显示文件的识别结果（格式、列映射、元素与吸收边）")
    p.add_argument("files", nargs="+"); p.add_argument("--format"); p.add_argument("--mode", choices=["trans", "fluo"])
    p.set_defaults(f=cmd_inspect)
    sp.add_parser("docs", help="文档位置").set_defaults(f=cmd_docs)
    sp.add_parser("cite", help="引用方式与免责声明").set_defaults(f=cmd_cite)
    sp.add_parser("list", help="样品汇总").set_defaults(f=cmd_list)
    p = sp.add_parser("qc", help="质量检查"); p.add_argument("--edge"); p.set_defaults(f=cmd_qc)
    sp.add_parser("calib", help="按参比校准").set_defaults(f=cmd_calib)
    p = sp.add_parser("process", help="处理"); p.add_argument("--edge"); p.add_argument("--nofig", action="store_true")
    p.set_defaults(f=cmd_process)
    p = sp.add_parser("kcheck", help="干扰边与 k 上限"); p.add_argument("--edge", required=True)
    p.set_defaults(f=cmd_kcheck)
    p = sp.add_parser("sigma2", help="σ² 的 Debye / Einstein 温度模型：算 σ²(T) 或由 σ² 反算 θ（只打印）")
    p.add_argument("path_file", help="FEFF 路径文件（feffNNNN.dat）")
    p.add_argument("--model", choices=["debye", "einstein", "eins"], required=True)
    p.add_argument("--theta", type=float, help="θ（K）")
    p.add_argument("--temps", help="温度列表，逗号分隔，如 10,100,300")
    p.add_argument("--trange", help="温度范围 起:止:步长，如 10:300:10")
    p.add_argument("--static", type=float, default=0.0, help="与温度无关的静态项 σ²_static（Å²，默认 0）")
    p.add_argument("--from-sigma2", type=float, dest="from_sigma2", help="已知 σ²（Å²），反算 θ（需 --T）")
    p.add_argument("--T", type=float, help="--from-sigma2 对应的温度（K）")
    p.set_defaults(f=cmd_sigma2)
    p = sp.add_parser("structures", help="结构文件"); p.add_argument("--export", action="store_true")
    p.set_defaults(f=cmd_structures)
    p = sp.add_parser("feff", help="FEFF 路径")
    p.add_argument("--structure", help="structures/ 中的文件名或任意路径（CIF/POSCAR/…）")
    p.add_argument("--cif", help="同 --structure（兼容）"); p.add_argument("--builtin")
    p.add_argument("--absorber", required=True); p.add_argument("--edge", default="K")
    p.add_argument("--rmax", type=float, default=6.0); p.add_argument("--site", type=int)
    p.add_argument("--code", choices=["feff6", "feff8"], default="feff6",
                   help="feff6 = FEFF6L（快）；feff8 = FEFF8L 自洽势（输出目录加 _feff8）")
    p.add_argument("--scf", type=float, default=4.5, help="FEFF8 自洽团簇半径 (Å)")
    p.add_argument("--exchange", type=int, default=0, help="FEFF8 交换势：0 Hedin-Lundqvist，2 Dirac-Hara，5 部分非局域")
    p.set_defaults(f=cmd_feff)
    p = sp.add_parser("feff-paths", help="列出 FEFF 路径；--plot 画所选路径及其和的 χ(R) / χ(k)（名义参数，不是拟合）")
    p.add_argument("feff_dir", help="FEFF 文件夹（含 feffNNNN.dat，或其下唯一的位点文件夹；可相对项目根）")
    p.add_argument("--plot", help="路径编号，如 1,3 或 2-4：写 output/feff_preview/ 的 csv 与 png；不给则只打印路径表")
    p.add_argument("--sigma2", type=float, default=None, help="σ²（Å²），默认 0.003")
    p.add_argument("--reference", default=None, help="参照样品（借用其 FT 设置并叠加其 |χ(R)|）；none = 不用；默认取 meta.csv 里同吸收边的第一个样品")
    p.add_argument("--view", choices=["mag", "re", "k"], default="mag", help="PNG 的视图：|χ(R)|（默认）、Re χ(R)、k^w·χ(k)")
    p.set_defaults(f=cmd_feff_paths)
    p = sp.add_parser("fit", help="EXAFS 拟合"); p.add_argument("model")
    p.add_argument("--nosave", action="store_true", help="只打印，不写文件")
    p.set_defaults(f=cmd_fit)
    p = sp.add_parser("quickfit", help="快速拟合：只拟合第一壳层，并给出可信与否的判定（默认只打印，--save 才写文件）")
    p.add_argument("samples", nargs="+", help="样品名（meta.csv 的 sample 列）；样品模式给 ≥ 2 个 = 联合拟合（公共窗口、共享 ΔE0、趋势表）；标样模式只能一个")
    p.add_argument("--feff", required=True, help="FEFF 文件夹（含 feffNNNN.dat，或其下唯一的位点文件夹）")
    p.add_argument("--feff2", help="第二相（混合相，如金属 + 氧化物）的 FEFF 文件夹，只用于样品用途：两相各一个第一壳层，"
                                   "联合拟合时两相的 dr、σ² 全批共享；吸收原子须与 --feff 相同")
    p.add_argument("--rmax", type=float, default=None, help="Rmax (Å)，默认 2.5；有 --feff2 时默认 3.0")
    g = p.add_mutually_exclusive_group(required=True)
    g.add_argument("--standard", action="store_true", help="标样：N 固定为结构值，拟合 S0²")
    g.add_argument("--s02", type=float, help="样品：手填固定的 S0²（判定里提示“无标样依据”）")
    g.add_argument("--s02-from", dest="s02_from", help="样品：取同吸收边、S0² 为拟合量的标样拟合（模型名）的 S0²")
    p.add_argument("--rmin", type=float, help="覆盖自动 Rmin (Å)（测试用）")
    p.add_argument("--kweight", help="覆盖 k 权重，逗号分隔，如 1,2,3（缺省 1,2,3）（测试用）")
    p.add_argument("--name", help="模型名（缺省 QF_<样品>；联合拟合缺省 QF_joint_<首>__<末>）")
    p.add_argument("--save", action="store_true", help="写 models/<名>.json 并按常规保存拟合结果与图；联合拟合另写 output/fits/<名>_trend.csv（默认不写）")
    p.add_argument("--report", action="store_true", help="另写“汇报包”到 output/reports/<模型名>_<时间>/：每样品的 |χ(R)| 与 k²χ(k) 图、参数表.csv、判定.txt、方法.md、报告.html（联合拟合另有趋势图）；不需要 --save")
    p.set_defaults(f=cmd_quickfit)
    p = sp.add_parser("trend", help="联合拟合序列 → 趋势表与趋势图（N、R、σ²、ΔE0、边位置）")
    p.add_argument("model"); p.add_argument("--seq-label", default=None, help="横轴标题（缺省：按序列来源）")
    p.add_argument("--panels", default="N,R,sigma2,E0", help="面板，逗号分隔：N,R,sigma2,dE0,E0（缺省 N,R,sigma2,E0）")
    p.add_argument("--nosave", action="store_true", help="只打印，不写文件")
    p.set_defaults(f=cmd_trend)
    p = sp.add_parser("ftest", help="F 检验"); p.add_argument("small"); p.add_argument("large")
    p.set_defaults(f=cmd_ftest)
    p = sp.add_parser("compare", help="多模型比较表"); p.add_argument("models", nargs="+")
    p.add_argument("--out", default=None); p.set_defaults(f=cmd_compare)
    p = sp.add_parser("msbind", help="多重散射路径的 ΔR / σ² 绑定建议（只打印；--out 另存新模型）")
    p.add_argument("model"); p.add_argument("--dataset", default=None, help="只看这个数据集（id 或样品名）；缺省 = 全部")
    p.add_argument("--out", default=None, help="把建议写入的新模型名（已存在则报错，不覆盖）")
    p.set_defaults(f=cmd_msbind)
    p = sp.add_parser("lcf", help="线性组合拟合")
    p.add_argument("--sample", required=True); p.add_argument("--standards", nargs="+", required=True)
    p.add_argument("--emin", type=float, default=-20); p.add_argument("--emax", type=float, default=30)
    p.add_argument("--space", default="norm", choices=["norm", "dmude", "chik"])
    p.add_argument("--free", action="store_true", help="不要求权重和为 1")
    p.add_argument("--note", default=""); p.set_defaults(f=cmd_lcf)
    p = sp.add_parser("plan", help="样品设计")
    p.add_argument("--formula", required=True); p.add_argument("--element", required=True)
    p.add_argument("--edge", required=True); p.add_argument("--area", type=float, default=1.327)
    p.add_argument("--target", type=float, default=2.0); p.add_argument("--diluent")
    p.add_argument("--mass-diluent", type=float, default=0.0); p.add_argument("--mass", type=float)
    p.set_defaults(f=cmd_plan)
    p = sp.add_parser("robust", help="拟合稳健性检查"); p.add_argument("model"); p.set_defaults(f=cmd_robust)
    p = sp.add_parser("diagnose", help="拟合诊断：残差、噪声、毛刺、建议"); p.add_argument("model")
    p.set_defaults(f=cmd_diagnose)
    p = sp.add_parser("summary", help="一键汇总报告（Excel + HTML）"); p.add_argument("--title")
    p.set_defaults(f=cmd_summary)
    p = sp.add_parser("figure", help="期刊出图 → output/figs/journal/")
    p.add_argument("--kind", required=True, choices=["xanes", "deriv", "chik", "chir", "fit", "wavelet"])
    p.add_argument("--samples", nargs="+"); p.add_argument("--model", help="--kind fit 时的模型名")
    p.add_argument("--dataset", help="--kind fit 且为多数据集模型时：数据集 id")
    p.add_argument("--size", default=None, help="single / 1.5 / double / slide（wavelet 缺省：1 个样品 single，2 个 double）")
    p.add_argument("--kweight", type=int, default=None, help="缺省 2"); p.add_argument("--rmax", type=float, default=None,
                   help="缺省 6（wavelet：5）")
    p.add_argument("--emin", type=float, default=-20); p.add_argument("--emax", type=float, default=60)
    p.add_argument("--offset", type=float, default=0.0); p.add_argument("--re", action="store_true", help="chir 同时画 Re")
    p.add_argument("--formats", nargs="+", default=["tiff", "png", "svg"]); p.add_argument("--name")
    p.add_argument("--wavelet", choices=["morlet", "cauchy"], help="wavelet：母小波（缺省 morlet）")
    p.add_argument("--eta", type=float, help="wavelet：Morlet η（缺省 10）"); p.add_argument("--sigma", type=float, help="wavelet：Morlet σ（缺省 1）")
    p.add_argument("--cmap", default="viridis", help="wavelet 配色：viridis plasma inferno magma cividis jet hot gray")
    p.add_argument("--reverse", action="store_true", help="wavelet：配色取反")
    p.add_argument("--shared", action="store_true", help="wavelet：两图共用色标")
    p.add_argument("--maxima", action="store_true", help="wavelet：标出各 R 区间的极大值（+）")
    p.add_argument("--windows", help='wavelet：R 区间，如 "1-2;2-3.6"（缺省 1.0-2.0; 2.0-3.6）')
    p.add_argument("--origin", action="store_true",
                   help="同时导出 Origin 工程 → output/figs/journal/origin/（本机有 Origin 时 .opju，否则数据 + build_origin.py）")
    p.set_defaults(f=cmd_figure)
    p = sp.add_parser("si", help="SI 用 EXAFS 拟合方法文本 + 参数表（来自已保存的拟合）")
    p.add_argument("--fits", nargs="+", help="“样品|模型”，默认全部；--list 列出可选项")
    p.add_argument("--list", action="store_true"); p.add_argument("--lang", choices=["zh", "en"], default="en")
    p.set_defaults(f=cmd_si)
    p = sp.add_parser("agent", help="接入 AI 助手：显示信息 / --write 写入 AGENTS.md 与 CLAUDE.md")
    p.add_argument("--write", action="store_true"); p.set_defaults(f=cmd_agent)
    p = sp.add_parser("xanes", help="XANES 边位置/白线/价态")
    p.add_argument("--samples", nargs="+", required=True)
    p.add_argument("--valence", nargs="*", help="标样=价态，如 CoO=2 Co3O4=2.667")
    p.add_argument("--position", default="E_half", choices=["E_half", "E0_deriv", "WL_E", "WL_height", "WL_area"],
                   help="价态标定量：边位置，或白线峰高 / 峰面积")
    p.add_argument("--wl-window", type=float, default=30.0); p.set_defaults(f=cmd_xanes)
    p = sp.add_parser("export-prj", help="导出 Athena 工程")
    p.add_argument("--samples", nargs="+", required=True); p.add_argument("--out"); p.set_defaults(f=cmd_export_prj)
    p = sp.add_parser("methods", help="生成方法段落"); p.add_argument("--samples", nargs="*")
    p.set_defaults(f=cmd_methods)
    p = sp.add_parser("update", help="检查/安装新版本"); p.add_argument("--check", action="store_true")
    p.set_defaults(f=cmd_update)
    p = sp.add_parser("selfcheck", help="自检：图片导出格式与 originpro")
    p.add_argument("--require-origin", action="store_true", help="originpro 不可导入也算失败")
    p.set_defaults(f=cmd_selfcheck)
    for name in ("gui", "app"):
        sp.add_parser(name, help="图形界面（独立桌面窗口）").set_defaults(f=cmd_gui)
    return ap


def main(argv=None):
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    if hasattr(sys.stderr, "reconfigure"):   # 错误行含中文，与 stdout 一致用 UTF-8
        sys.stderr.reconfigure(encoding="utf-8")
    ap = build_parser()
    a = ap.parse_args(argv)
    if a.version:
        from . import __version__
        from .about import CREDIT, DISCLAIMER_EN, CITATION_TEXT
        print("xafsmith", __version__, "—", CREDIT)
        print(DISCLAIMER_EN)
        print("Cite:", CITATION_TEXT)
        return
    if a.cmd is None:
        ap.print_help()
        return
    try:
        project = a.dir if a.cmd == "new" else a.project
        if project:                          # 必须在导入 paths 之前设置
            Path(project).mkdir(parents=True, exist_ok=True) if a.cmd == "new" else None
            os.environ["XAFSMITH_PROJECT"] = str(Path(project).resolve())
        a.f(a)
    except KeyboardInterrupt:
        print("已中断 / Interrupted", file=sys.stderr)
        sys.exit(130)
    except Exception as e:                   # noqa: BLE001  顶层兜底：一行错误 + 日志，不打 traceback
        if getattr(a, "debug", False):
            raise
        logs.log.error("命令 %s 出错：%s", a.cmd, e, exc_info=True)
        print(f"错误 / Error: {shown_name(e)}: {e}", file=sys.stderr)
        if any(getattr(h, "baseFilename", None) for h in logs.log.handlers):   # 未配置日志文件则省略
            print(f"日志 / Log: {logs.LOG_FILE}", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()

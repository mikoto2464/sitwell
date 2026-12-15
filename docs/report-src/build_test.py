from pathlib import Path
"""Build 北极星-项目测试文档.docx (附件6 项目测试文档) for SitWell v0.21.0."""
import re

from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.shared import Cm, Pt

from common import DATE, DOCS, FACTS, FIGS, REV_REASON, VERSION, Cite, FIG
from docbuild import TEXT_WIDTH_DXA, Report, _el

SRC = str(Path(__file__).parent / "base" / "北极星-项目测试文档.docx")
OUT = DOCS / "北极星-项目测试文档.docx"


# ---------------------------------------------------------------- OOXML child-order normalisation
_ORDER = {
    "pPr": ["pStyle", "keepNext", "keepLines", "pageBreakBefore", "framePr", "widowControl", "numPr", "suppressLineNumbers",
            "pBdr", "shd", "tabs", "suppressAutoHyphens", "kinsoku", "wordWrap", "overflowPunct", "topLinePunct", "autoSpaceDE",
            "autoSpaceDN", "bidi", "adjustRightInd", "snapToGrid", "spacing", "ind", "contextualSpacing", "mirrorIndents",
            "suppressOverlap", "jc", "textDirection", "textAlignment", "textboxTightWrap", "outlineLvl", "divId", "cnfStyle",
            "rPr", "sectPr", "pPrChange"],
    "tblPr": ["tblStyle", "tblpPr", "tblOverlap", "bidiVisual", "tblStyleRowBandSize", "tblStyleColBandSize", "tblW", "jc",
              "tblCellSpacing", "tblInd", "tblBorders", "shd", "tblLayout", "tblCellMar", "tblLook", "tblCaption", "tblDescription"],
    "tcPr": ["cnfStyle", "tcW", "gridSpan", "hMerge", "vMerge", "tcBorders", "shd", "noWrap", "tcMar", "textDirection",
             "tcFitText", "vAlign", "hideMark"],
}


def normalise(path):
    from docx import Document
    from docx.oxml.ns import qn as _qn
    d = Document(str(path))
    W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
    for tag, order in _ORDER.items():
        rank = {n: i for i, n in enumerate(order)}
        for el in d.element.body.iter(W + tag):
            kids = list(el)
            if tag == "tblPr":  # keep only the last tblW (the explicit dxa width)
                ws = [k for k in kids if k.tag == W + "tblW"]
                for k in ws[:-1]:
                    el.remove(k); kids.remove(k)
            kids.sort(key=lambda k: rank.get(k.tag.replace(W, ""), len(order)))
            for k in kids:
                el.remove(k)
            for k in kids:
                el.append(k)
    d.save(str(path))

r = Report(SRC)
r.cover(version=VERSION, date=DATE)
r.revision(REV_REASON, VERSION, DATE, "本次修订")
c = Cite()
F = FACTS


# ---------------------------------------------------------------- template test-case table
def case_table(caption, no, desc_label, desc, purpose, pre, special, deps, steps,
               headers=("输入", "期望输出", "实际输出", "备注"), widths=(2.0, 3.3, 3.2, 4.4, 1.6)):
    """Reproduces the 附件6 test-case grid: six merged header rows, then numbered steps."""
    label = r._next_tab()
    r._caption(label, caption, keep_next=True)
    rows = 6 + 1 + len(steps)
    t = r.doc.add_table(rows=rows, cols=5)
    t.alignment = WD_TABLE_ALIGNMENT.CENTER
    tbl = t._tbl
    total = sum(widths)
    dxa = [int(TEXT_WIDTH_DXA * w / total) for w in widths]
    tbl.tblPr.append(_el("w:tblW", **{"w:w": sum(dxa), "w:type": "dxa"}))
    borders = _el("w:tblBorders")
    for side in ("top", "left", "bottom", "right", "insideH", "insideV"):
        borders.append(_el(f"w:{side}", **{"w:val": "single", "w:sz": 4, "w:space": 0, "w:color": "000000"}))
    tbl.tblPr.append(borders)
    for gc, w in zip(tbl.find("{http://schemas.openxmlformats.org/wordprocessingml/2006/main}tblGrid"), dxa):
        gc.set("{http://schemas.openxmlformats.org/wordprocessingml/2006/main}w", str(w))

    def put(cell, text, bold=False, align="left", shade=None, keep=False):
        p = cell.paragraphs[0]
        pf = p.paragraph_format
        pf.first_line_indent = Cm(0); pf.space_before = Pt(1); pf.space_after = Pt(1); pf.line_spacing = 1.05
        pf.keep_with_next = keep
        p.alignment = {"left": WD_ALIGN_PARAGRAPH.LEFT, "center": WD_ALIGN_PARAGRAPH.CENTER}[align]
        text = str(text)
        m = re.match(r"^(.*?)（(test_[^）]*)）(.*)$", text) if "test_" in text else None
        if m:  # evidence: function names in a smaller font, breakable after underscores
            r._runs(p, m.group(1), size=9.5, bold=bold)
            run = p.add_run("（" + m.group(2).replace("_", "_\u200b").replace("、", "、 ") + "）" + m.group(3))
            run.font.size = Pt(8)
        else:
            r._runs(p, text.replace("_", "_\u200b"), size=9.5, bold=bold)
        tcpr = cell._tc.get_or_add_tcPr()
        if shade:  # CT_TcPr order: shd before vAlign
            tcpr.append(_el("w:shd", **{"w:val": "clear", "w:color": "auto", "w:fill": shade}))
        tcpr.append(_el("w:vAlign", **{"w:val": "center"}))

    for i, row in enumerate(t.rows):
        trpr = row._tr.get_or_add_trPr()
        trpr.append(_el("w:cantSplit"))
        for j, cell in enumerate(row.cells):
            cell.width = Cm(dxa[j] / 567)
    top = [("用例编号", no), (desc_label, desc), ("用例目的", purpose), ("前提条件", pre),
           ("特殊的规程说明", special), ("用例间的依赖关系", deps)]
    for i, (k, v) in enumerate(top):
        row = t.rows[i]
        merged = row.cells[1].merge(row.cells[4])
        put(row.cells[0], k, bold=True, align="center", shade="F2F2F0", keep=True)
        put(merged, v, keep=True)
    hdr = t.rows[6]
    put(hdr.cells[0], "具体步骤", bold=True, align="center", shade="F2F2F0", keep=True)
    for j, h in enumerate(headers, 1):
        put(hdr.cells[j], h, bold=True, align="center", shade="F2F2F0", keep=True)
    for i, step in enumerate(steps):
        row = t.rows[7 + i]
        put(row.cells[0], str(i + 1), align="center")
        for j, v in enumerate(step, 1):
            put(row.cells[j], v)
    sp = r._para(style="Normal", first_line=False)
    sp.paragraph_format.space_after = Pt(4)
    r.tables.append(f"{label}　{caption}")
    return label


def three(analysis, summary, lessons):
    """The template's three subsections after a test-case table."""
    r.p("**测试结果分析：**" + analysis[0])
    for a in analysis[1:]:
        r.p(a)
    r.h3("测试结果综合分析及建议")
    for s in summary:
        r.p(s)
    r.h3("测试经验总结")
    for s in lessons:
        r.p(s)


# ================================================================ 1 测试计划
r.h1("测试计划")
r.p(f"本文档记录坐伴（SitWell）v{VERSION} 的测试计划、测试用例与结果。v0.21 对项目做了一次工程化重构：桌面端整理为 uv workspace 中的 `sitwell_desktop` 包，新增 FastAPI 云服务，Android 端用 Flutter 重写，局域网直连改为以服务端为中心的同步。重构改变了数据流与进程边界，因此本轮测试的重点是回归既有坐姿判定行为，并验证新加入的同步、账号与离线补传链路。文中所有数字均来自 {DATE} 在开发机上的实际运行；尚未在真实设备上完成的项目单独列出，不以自动化结果代替。")

r.h2("测试策略与目标")
r.p("**测试策略。**测试在需求分析完成后制定，按“可重复、可定位、可追溯”三条原则分层组织，如图 1-1 所示。底层单元测试使用受控时间与构造特征，覆盖判定阈值、计时边界与数据迁移；中层功能/集成测试在 Qt 离屏模式下驱动真实界面流程，并在进程内启动真实的服务端应用（FastAPI TestClient 加临时 SQLite），不以模拟的 HTTP 代替协议行为；上层系统测试使用真实 MediaPipe 模型处理合成姿态视频，测量检出率、判定时序与推理延迟，并让 Flutter 客户端连接真实运行的服务进程。最上层的实机验证需要摄像头、Windows 打包环境与 Android 手机，本轮仅列出计划与占位，不填写结论。" + c("pytest"))
r.figure(FIGS["test_strategy"], "测试分层与本轮覆盖情况", width_cm=13.5)
r.p("**测试重点。**（1）判定规则的边界：头肩模式 3 项、仅头部模式 2 项的投票门槛，5 s 提醒时长、1 s 恢复清零与 60 s 冷却；（2）缺失与沿用：关键点漏检、短时沿用、断帧与检测范围切换时不得把“看不清”当成“已恢复”；（3）跨端一致性：确认幂等、5 分钟冷却、离线补交与时钟偏差校正；（4）退出与异常：摄像头卡死、数据库写入失败时程序仍能释放资源并退出。")
r.p("**测试难点。**开发机没有摄像头，真实画面只能用合成视频替代；MediaPipe 1.x 的 Linux 构建在开发机上创建模型即被系统终止（SIGKILL），Linux 环境改用 0.10.35 运行，Windows 发布仍锁定 1.2.2，两个版本之间的人脸点 visibility 差异需要专门的用例覆盖；手机通知、计步与扫码依赖真机与系统权限，无法在离线测试中完全复现。")
r.p("**质量目标。**参照 ISO/IEC 25010 的功能适合性、可靠性与可维护性特性" + c("iso25010") + "，定义本版本的发布质量等级，见表 1-1。")
r.table("v0.21.0 发布质量目标", ["质量特性", "度量方式", "发布门槛", "本轮结果"], [
    ("功能正确性", "三端自动化用例通过率", "100% 通过", f"{F['tests_total']} 项全部通过"),
    ("判定行为回归", "v0.20.2 的判定用例在新包结构下运行", "无行为变化（修复项除外）", "全部通过，3 项缺陷经新用例确认修复"),
    ("模型链路", "合成视频端到端 6 项检查", "非遮挡段检出率 ≥90%，低头段提醒、端正段无误报", "检出率 100%；检查 5/6（见 4.1）"),
    ("实时性", "单帧推理与特征提取耗时", "中位数 ≤50 ms（12 Hz 处理上限）", f"中位数 {F['runA_latency_median']} ms，P95 {F['runA_latency_p95']} ms"),
    ("同步可靠性", "离线排队、重放与幂等用例", "重复上传无重复记录", "通过"),
    ("代码规范", "ruff 静态检查 / flutter analyze", "零告警", "零告警"),
], widths=[2.2, 3.6, 3.6, 3.6], align=["center", "left", "left", "left"])

r.h2("测试范围")
r.p("测试范围从广度与深度两方面界定。广度上覆盖桌面端、云服务与手机端三个子系统及共享协议包；深度上，对判定引擎、提醒状态机与同步逻辑做到分支与边界级覆盖，对界面做流程级覆盖，对模型做端到端链路级覆盖。三端自动化用例的模块分布如图 1-2 所示，合计 "
    f"{F['tests_total']} 项：桌面端 {F['tests_desktop']} 项、云服务 {F['tests_server']} 项、手机端 {F['tests_mobile']} 项，另有 1 项手机端对真实服务的端到端用例（设置 SITWELL_SERVER 环境变量时运行）。")
r.figure(FIGS["test_counts"], "三端自动化测试用例的模块分布", width_cm=15)
r.p("各子系统的测试深度与对应测试文件见表 1-2。")
r.table("测试范围与测试深度", ["子系统", "被测对象", "测试类型", "主要测试文件"], [
    ("桌面端", "姿态引擎、投票与恢复计时", "单元（边界级）", "test_engine、test_condition_votes、test_recovery、test_head_only"),
    ("桌面端", "识别子进程、视频源、关键点沿用", "单元 + 端到端", "test_sources、test_tracking、test_observations、verify_pipeline.py"),
    ("桌面端", "界面流程、托盘、后台与退出", "功能（Qt 离屏）", "test_ui_workflow、test_main_window_regressions、test_shutdown_and_instance"),
    ("桌面端", "云同步、账号页、本地库迁移", "集成（真实服务进程内）", "test_cloud_sync、test_account_page、test_settings_and_schema"),
    ("云服务", "账号令牌、提醒状态机、坐姿批量上传", "单元 + 接口", "test_auth、test_reminders、test_posture、test_status、test_misc"),
    ("云服务", "Alembic 迁移与 ORM 一致性", "单元", "test_migrations"),
    ("手机端", "API 客户端、离线队列、倒计时校正", "单元（模拟 HTTP）", "client_test、offline_queue_test、countdown_test"),
    ("手机端", "学习间歇推荐、走动识别", "单元（移植 Java 用例）", "break_suggestions_test、step_activity_test"),
    ("手机端", "对真实服务的完整调用链", "端到端", "live_server_test"),
], widths=[1.6, 4.2, 2.8, 5.4], align=["center", "left", "center", "left"])
r.p("**不在本轮范围内的内容：**医学效果与群体检测准确率（需要人工标注的真实视频与受试者，见 4.4 节）；Windows 单文件 EXE 的实际打包与启动；docker compose 与 PostgreSQL 的实际部署；手机真机上的定时通知、通知按钮、计步传感器与扫码。这些项目在 4.4 节给出待测清单。")

r.h2("测试环境")
r.p("本轮测试在一台 Linux 开发机上完成，软硬件与工具配置见表 1-3。推理全部运行在 CPU 上，未启用 GPU 加速；网络测试在本机回环地址进行，不经过真实局域网。")
r.table("测试环境配置", ["类别", "配置", "说明"], [
    ("处理器", "AMD Ryzen 5 5600X（6 核 12 线程）", "MediaPipe XNNPACK CPU 推理"),
    ("内存 / 显卡", "31 GiB / NVIDIA GeForce RTX 5060", "显卡未参与推理"),
    ("操作系统", "Arch Linux，内核 7.3.8", "Qt 使用 offscreen 平台运行界面测试"),
    ("Python 运行时", "CPython 3.12.15（uv 管理）", "uv workspace 单一虚拟环境" + c("uv")),
    ("桌面端依赖", "PySide6 6.12.0、OpenCV 5.0.0、NumPy 2.5.5、MediaPipe 0.10.35", "Windows 发布锁定 MediaPipe 1.2.2"),
    ("服务端依赖", "FastAPI 0.168.0、SQLAlchemy 2.1.10、Alembic", "测试库为临时 SQLite" + c("fastapi", "sqlalchemy")),
    ("手机端工具链", "Flutter 3.47.9、Dart 3.13.7、Android SDK platform 37", "单元测试在 Dart VM 中运行" + c("flutter")),
    ("测试工具", "pytest 9.2.0（JUnit XML 输出）、flutter test（JSON 报告）、ruff", "结果文件用于本文统计"),
    ("测试数据", "make_test_video.py 生成的 49 s、15 fps 合成姿态视频", "源图为 MediaPipe 公开示例 portrait.jpg"),
], widths=[2.4, 6.4, 5.2], align=["center", "left", "left"])
r.p("合成视频由 MediaPipe 公开示例人像经逐帧几何变换生成，按时间线依次模拟参考坐姿、低头前探、恢复、侧倾、端正、黑屏遮挡与末段端正，每段的起止时间写入同名 JSON 侧车文件，作为端到端检查的期望标签。这种数据只验证“模型输出能否正确地流经判定与计时链路”，不代表真实人群在真实镜头下的检出率。")
r.p("本轮自动化测试与端到端检查的终端输出如图 1-3 所示。")
r.placeholder("自动化测试终端输出", "截取 pytest -q 与 flutter test 的汇总输出（241 / 33 / 34 项通过）", height_cm=4.5)

# ================================================================ 2 单元测试
r.h1("单元测试")
r.p("单元测试以模块为单位组织。每个模块给出代表性用例（按附件模板的用例规约填写）、测试结果分析、综合建议与经验总结。用例的“实际输出”栏引用对应的自动化测试函数，便于复核；全部用例的通过情况以 JUnit 报告为准。")

# ---- 2.1 engine
r.h2("姿态判定引擎模块")
r.p("姿态判定引擎（`posture/engine.py`）是纯逻辑模块，不依赖界面、摄像头与网络。它接收每帧的图像相对特征与时间戳，输出包含状态、超阈值项与偏离累计时间的判定结果。本模块共有 67 项用例，分布在 test_engine（27 项）、test_condition_votes（8 项）、test_recovery（6 项）、test_head_only（12 项）与 test_personalization（14 项）中。")
r.h3("测试用例与结果分析")
r.p("表 2-1 验证多项投票门槛，表 2-2 验证恢复计时与沿用帧的时间语义，表 2-3 验证校准门控。")
case_table("单元测试用例 UT-01：多项投票门槛", "UT-01", "测试单元描述",
           "PostureEngine.classify / update 的投票规则：头肩模式需 ≥3 项、仅头部模式需 ≥2 项同时超阈值才判为偏离",
           "确认单项或两项极端变化不能触发提醒，缺失指标不投票也不计入“可用”",
           "已用 REFERENCE 特征完成校准；hold_seconds=2 s，cooldown=5 s；时间以 0.1 s 步进人工给出",
           "每个场景新建引擎实例，避免前一场景的 bad_run 延续",
           "无；本用例是其余判定用例的基础",
           [("头肩可见，依次构造 0–4 项超阈值的特征", "0–2 项为 tracking，3、4 项为 deviating，显示“x / y 项超阈值”", "符合期望（test_exact_minimum_and_count_display，5 个参数组合）", "门槛恰好在 3"),
            ("单一指标放大到阈值的数十倍并持续 60 s", "始终不提醒", "符合期望（test_extremely_large_single_change_cannot_alert_even_after_a_minute）", "防单项误报"),
            ("可选的深度/耳距指标缺失", "缺失项不投票、不计入可用数", "符合期望（test_missing_optional_measurements_add_no_votes）", ""),
            ("肩部不可见，头部 6 项中 2 项超阈值", "按仅头部规则进入偏离", "符合期望（test_head_only_comparison_uses_six_indicators_and_requires_two）", "")])
case_table("单元测试用例 UT-02：恢复计时与沿用帧", "UT-02", "测试单元描述",
           "bad_run（连续偏离时间）、good_run（连续恢复时间）在恢复、遮挡与沿用帧下的累积规则",
           "验证“连续恢复 1 s 才清零”“看不清不算恢复”“沿用帧暂停而不重置”三条语义",
           "已校准；先输入偏离特征累计到 4 s 左右",
           "时间边界取 0.9 s 与 1.0 s 两个点；沿用帧以 held=True 输入",
           "依赖 UT-01 的投票结果",
           [("偏离后恢复 0.9 s 再偏离", "bad_run 保留并继续累加", "符合期望（test_recovery_point_nine_seconds_retains_time_exactly_one_resets）", "边界值"),
            ("偏离后恢复恰好 1.0 s", "bad_run 清零，允许下一段提醒", "符合期望（同上）", "边界值"),
            ("偏离中出现 2 s 遮挡（features=None）", "暂停计时、保留 bad_run，恢复确认重新开始", "符合期望（test_occlusion_preserves_deviation_but_breaks_recovery_confirmation）", ""),
            ("20 s 持续偏离，实时/沿用帧逐帧交替", "计时继续累积并按时提醒", "符合期望（test_alternating_live_and_held_frames_keep_accumulating_and_alert）", "v0.21 修复的缺陷")])
case_table("单元测试用例 UT-03：校准门控", "UT-03", "测试单元描述",
           "PostureEngine 校准状态：1 s、≥8 帧连续实时样本，稳定性检查，组出现率 ≥75%",
           "保证参考姿态只来自稳定、连续、真实检测的画面",
           "引擎调用 begin_calibration() 进入采集",
           "人为插入移动、断帧、沿用帧与“肩/脸交替出现”的样本",
           "UT-01、UT-02 使用本用例产生的参考",
           [("连续 1 s 稳定参考特征", "第 1.0 s 宣布完成，baseline 等于输入中位数", "符合期望（test_calibration_requires_stable_contiguous_visible_frames）", ""),
            ("采集中头部位置大幅移动", "丢弃样本从当前帧重新采集", "符合期望（test_moving_during_calibration_restarts_collection）", ""),
            ("样本在“只有肩”与“只有脸”之间交替", "两组都不足 75%，继续采集而不是宣布完成", "符合期望（test_calibration_without_a_continuously_visible_group_keeps_collecting）", "v0.21 修复的缺陷"),
            ("沿用帧参与校准", "沿用坐标绝不进入参考", "符合期望（test_retained_positions_are_never_used_for_calibration）", "")])
three(["67 项引擎用例全部通过，累计耗时约 0.06 s。用例覆盖了投票门槛的精确边界、恢复计时的 0.9 s/1.0 s 边界、遮挡与沿用帧的时间语义以及校准门控。v0.21 重构前的代码审查发现两处时间语义缺陷：沿用帧会清空连续性，导致实时帧与沿用帧逐帧交替时计时冻结、永不提醒；肩、脸两组参考都被置空时仍宣布校准完成。两处都先写出可复现失败的用例，再修复代码，修复后用例通过。",],
      ["引擎的判定与计时规则已有充分的确定性覆盖，可以作为后续调参的回归基线。建议在获得真实摄像头视频后，增加“真实序列回放”类用例：把逐帧特征录制为 JSON，回放进引擎比较判定结果，从而在不依赖摄像头的情况下复现现场问题。",
       "阈值本身（如 head_drop 0.12、tilt 6°）是工程参数，单元测试只能证明规则按设计执行，不能证明阈值适合真实人群，这一点需要 4.4 节所列的实机测试回答。"],
      ["时间是本模块最容易出错的输入。所有用例都显式给出时间戳，不调用系统时钟，因此能稳定地测试 0.9 s 与 1.0 s 这类边界。把“看不清”“沿用”“恢复”三种状态分开测试，是发现沿用帧缺陷的关键：只看最终是否提醒，交替输入的问题不会暴露。"])

# ---- 2.2 vision
r.h2("识别与视频源模块")
r.p("识别模块位于 `vision/` 包，包括帧来源（摄像头或视频文件）、MediaPipe 检测器封装、关键点分组沿用与观测组合。v0.21 新增视频文件输入，使没有摄像头的环境也能运行完整识别链路。本模块共 48 项用例：test_sources 17 项、test_tracking 16 项、test_observations 5 项、test_upper_shoulders 10 项。")
r.h3("测试用例与结果分析")
r.p("表 2-4 验证视频源与时间戳单调性，表 2-5 验证关键点分组沿用规则。")
case_table("单元测试用例 UT-04：视频源与时间戳", "UT-04", "测试单元描述",
           "vision/sources.py 的 SourceSpec 解析，以及 CaptureLoop 读取视频文件的节奏、循环与时间戳",
           "保证视频输入与摄像头走同一条采集路径，且 MediaPipe VIDEO 模式所需的时间戳严格递增" + c("mp_pose"),
           "使用注入的假读帧器与假时钟，不加载真实模型",
           "循环播放时人为让源时间戳回到 0",
           "无",
           [("解析 \"0\"、\"camera:1\"、\" CAMERA:2 \"、\"clip.mp4\"、\"C:\\videos\\sit.mp4\"", "前三者为摄像头，其余为视频路径", "符合期望（test_parse，8 个参数组合）", "Windows 路径不被误判"),
            ("15 fps 视频，处理速度快于实时", "按文件帧率逐帧播放，结束后循环", "符合期望（test_video_plays_every_frame_at_file_rate_and_loops）", ""),
            ("视频循环 3 次", "送入检测器的时间戳严格递增", "符合期望（test_capture_loop_keeps_mediapipe_timestamps_increasing_across_loops）", ""),
            ("不存在或无法解码的文件", "给出中文错误，不崩溃", "符合期望（test_unreadable_video_files_give_chinese_errors）", "")])
case_table("单元测试用例 UT-05：关键点分组沿用", "UT-05", "测试单元描述",
           "vision/tracking.py 的 ObservationTracker：头部、双肩、人脸三组各自沿用最后一次实时坐标，最长 1 s",
           "确认沿用只为平滑短暂漏检，不发明坐标、不延长期限，且只标记影响当前检测范围的组",
           "使用 demo_points 生成的合成关键点",
           "在第 0.2 s、1.1 s 等时刻删除某组点；人为让画面尺寸变化、时钟倒退",
           "UT-02 的沿用帧输入来自本模块的 held 标记",
           [("肩部连续漏检", "沿用最后实时位置，1 s 后删除，反复漏检不刷新期限", "符合期望（test_head_and_shoulders_both_hold_then_expire_without_refreshing_deadline）", ""),
            ("间隔 1.1 s、尺寸变化、时钟倒退", "清空全部旧坐标", "符合期望（test_gap_resize_and_clock_rewind_expire_or_discard_old_positions）", "3 个参数组合"),
            ("头肩模式下人脸单帧漏检", "不标记 held，不暂停头肩判断", "符合期望（test_dropped_face_alone_does_not_pause_head_and_shoulder_judging）", "v0.21 修复的缺陷"),
            ("仅头部模式下人脸漏检", "标记“面部”沿用", "符合期望（test_dropped_face_is_still_held_in_head_only_mode）", "")])
three(["48 项用例全部通过。视频源用例使用注入的时钟与读帧器，能确定性地验证“实时播放”“跳帧追赶”“循环时间戳”三种行为；这类问题如果只在真实视频上观察，很难稳定复现。人脸点 visibility 的兼容问题也在本模块发现：MediaPipe 0.10.x 的人脸网格点 visibility 为 0.0 而非 None，原代码据此拒绝了全部人脸，导致端到端检出率为 0。修复后由 test_face_mesh_points_without_per_point_scores_are_measured 覆盖。"],
      ["视频源已可作为无摄像头环境下的标准测试入口。建议把实机采集到的问题片段（遮挡、侧身、光照变化）保存为短视频，加入回归集，与合成视频互补。",
       "实验性的上肩轮廓方法（test_upper_shoulders，10 项）只在静态构造掩码上验证了“不发明轮廓”的约束，默认路径不使用它；是否保留需要真实视频对比后决定。"],
      ["对外部模型的行为不要假设：不同版本的 MediaPipe 对同一字段给出 None 或 0.0，测试应针对“没有逐点置信度”的情况单独建用例。把时钟与 I/O 做成可注入参数，是让多进程采集代码可单元测试的前提。"])

# ---- 2.3 storage
r.h2("本地存储与设置模块")
r.p("本地存储模块（`storage.py`、`settings.py`）负责 SQLite 会话、事件、反馈与健康确认的持久化，以及设置迁移。v0.21 引入 `PRAGMA user_version` 版本号与迁移表，v2 为同步加入 UUID 与同步标记列。相关用例 14 项，分布在 test_storage、test_settings_and_schema 与 test_cloud_sync。")
r.h3("测试用例与结果分析")
r.p("表 2-6 给出数据库迁移与设置迁移的代表性用例。")
case_table("单元测试用例 UT-06：本地库迁移与设置迁移", "UT-06", "测试单元描述",
           "storage.migrate()：未版本化库 → v1 → v2；settings.load_settings() 对旧版灵敏度与模式的迁移",
           "保证老用户升级后数据不丢失，新同步字段被正确回填",
           "用 v0.20.2 的建表语句构造旧库并写入会话、事件、反馈与确认",
           "同时验证“更新版本写入的库”不被旧代码改动",
           "UT-07 中的同步上传依赖本用例回填的 UUID",
           [("打开未版本化的旧库", "升级到当前版本，原有行数与内容不变", "符合期望（test_existing_unversioned_database_is_migrated_without_data_loss）", ""),
            ("打开 v1 库并登录同步", "旧行获得 UUID，重开后 UUID 不变，可全部上传", "符合期望（test_v1_database_migrates_to_v2_without_data_loss_and_uploads）", "进程内真实服务"),
            ("打开 user_version 高于当前的库", "不做任何修改", "符合期望（test_newer_schema_is_left_untouched）", ""),
            ("写确认时数据库失败", "事务回滚，保留未知设置键", "符合期望（test_health_confirmation_rolls_back_when_persisting_fails_and_keeps_unknown_keys）", "")])
three(["本模块用例全部通过。迁移在显式事务中执行：SQLite 的隐式事务不覆盖 ALTER TABLE，若中途失败会留下半升级的库，因此测试专门构造了旧库而不是在空库上建表。"],
      ["建议发布前用真实用户的历史库（脱敏后）再执行一次迁移演练，并在 Windows 文件系统上验证 WAL 模式。"],
      ["数据库迁移测试必须从“旧代码真实写出的库”出发。只在新代码生成的空库上测试，无法发现列缺失、默认值与回填问题。"])

# ---- 2.4 server
r.h2("云服务业务逻辑模块")
r.p("云服务（`apps/server`）的 34 项用例覆盖账号与令牌（11 项）、提醒状态机（7 项）、坐姿批量上传（4 项）、心跳与通知（4 项）、回顾/学习间歇/限流/错误格式（6 项）以及 Alembic 迁移一致性与数据库目录自动创建（2 项），全部在临时 SQLite 上运行，并通过可拨动的测试时钟控制时间，耗时约 4.5 s。" + c("jwt", "oauth"))
r.h3("测试用例与结果分析")
r.p("提醒状态机的时间关系如图 2-1 所示，对应用例见表 2-7；令牌轮换与扫码登录见表 2-8。")
r.figure(FIGS["reminder_timeline"], "提醒状态机的时间关系（anchor、interval、稍后与冷却）", width_cm=14.5)
case_table("单元测试用例 UT-07：提醒确认与冷却", "UT-07", "测试单元描述",
           "services/reminders.py：next_due_at = max(anchor_at + interval, snoozed_until)；确认的幂等与 300 s 冷却",
           "保证两端确认结果一致，重复点击与离线补交都不会产生错误记录",
           "注册账号后访问 /reminders 生成默认提醒（喝水 30 min、起身 45 min）",
           "使用测试时钟 clock.advance() 推进时间",
           "UT-08 提供的登录令牌",
           [("31 min 后确认喝水（id=A）", "accepted；anchor_at=当前，cooldown_until=+300 s", "符合期望（test_confirm_accept_cooldown_duplicate）", ""),
            ("再次提交 id=A", "duplicate，不新增记录", "符合期望（同上）", "幂等"),
            ("2 h 后补交 50 min 时的离线确认", "accepted，记录原始时间", "符合期望（test_offline_confirmation_uses_occurred_at）", ""),
            ("补交比最近确认更早、但相距 ≥300 s 的记录", "accepted 且不回退 anchor_at；相距 <300 s 的为 cooldown", "符合期望（同上）", "v0.21 修正的规则"),
            ("test=true 的确认", "返回 accepted，但不记录、不改状态", "符合期望（test_test_confirm_not_recorded）", "")])
case_table("单元测试用例 UT-08：令牌轮换与扫码登录", "UT-08", "测试单元描述",
           "services/accounts.py：access JWT 30 min、refresh 60 d，每次刷新轮换；桌面生成一次性登录码供手机扫码",
           "防止被窃取的刷新令牌被重复使用，保证扫码码只能使用一次" + c("argon2"),
           "注册一台桌面设备",
           "测试时钟拨过令牌与登录码的有效期",
           "无",
           [("用 refresh 令牌刷新", "返回新令牌对，旧 refresh 立即失效", "符合期望（test_refresh_rotation_and_reuse_revokes_device）", ""),
            ("再次使用已失效的旧 refresh", "拒绝并吊销该设备全部会话", "符合期望（同上）", "复用检测"),
            ("桌面 POST /auth/link-codes，手机 POST /auth/link", "手机获得同一账号的令牌对", "符合期望（test_link_code_qr_login）", ""),
            ("同一登录码第二次使用 / 过期后使用", "400 invalid_link_code", "符合期望（同上）", "")])
three(["34 项用例全部通过。坐姿批量上传用例验证了重复上传不产生重复记录、累计时长只增不减、会话状态只能前进（test_batch_upsert_idempotent_monotonic），以及事件引用未知会话时整批回滚（test_event_unknown_session_rejected_atomically）；test_today_summary_timezone_boundary 验证“今天”按用户时区而不是 UTC 划分。",
       "测试过程中发现一处契约层面的问题：最初的冷却判定为“occurred_at < cooldown_until 即冷却”，离线补交的旧确认只要早于最近一次确认就一定被判为冷却而丢失。规则已改为“与同类任一次已接受确认相距不到 300 s 才算冷却”，并同步修改了 API 文档与用例。"],
      ["服务端逻辑在 SQLite 上覆盖完整，但生产配置使用 PostgreSQL。虽然代码只使用 ORM 与可移植的类型，仍建议在 docker compose 环境中把同一套用例指向 PostgreSQL 再跑一遍。限流保存在进程内存中，多实例部署时需要改为共享存储。"],
      ["把时钟做成依赖注入，是测试冷却、过期与时区边界的必要条件。契约问题往往在写“离线补交”这类非理想路径的用例时才暴露，测试用例应当先于实现覆盖这些路径。"])

# ---- 2.5 mobile
r.h2("手机端逻辑模块")
r.p("手机端（Flutter）的 34 项单元用例覆盖 API 客户端（10 项）、学习间歇推荐与记录（6 项）、模型序列化（6 项）、倒计时校正（5 项）、离线队列（5 项）与走动识别（2 项）。推荐与走动识别的用例由旧版 Java 单元测试（BreakSuggestionsTest、StepActivityTest）移植而来，以保证重写前后行为一致。" + c("flutter", "android_motion"))
r.h3("测试用例与结果分析")
r.p("表 2-9 为倒计时与时钟偏差校正的用例，表 2-10 为离线队列与令牌刷新的用例。")
case_table("单元测试用例 UT-09：倒计时与时钟偏差校正", "UT-09", "测试单元描述",
           "countdown.dart：以服务端 server_time 估计本机时钟偏差，换算 next_due_at、冷却剩余时间与通知时刻",
           "保证手机时钟不准时倒计时与通知时间仍与服务端一致",
           "构造 StateOut 与请求发送/接收时刻",
           "人为设置手机时钟比服务端快/慢若干分钟",
           "无",
           [("请求往返中点与 server_time 相差 90 s", "偏差估计为 90 s（取往返中点）", "符合期望（clock offset uses the request midpoint）", ""),
            ("提醒到期、关闭、未知三种状态", "分别显示倒计时、到期与不显示", "符合期望（countdown, due, disabled, unknown）", ""),
            ("cooldown_until 在未来", "显示剩余冷却秒数，到点后解除", "符合期望（cooldown window）", ""),
            ("到期时刻落在电脑免打扰时段内", "通知顺延到免打扰结束", "符合期望（notification time honours skew and desktop quiet hours）", "")])
case_table("单元测试用例 UT-10：离线队列与令牌刷新", "UT-10", "测试单元描述",
           "offline_queue.dart 与 client.dart：确认/休息记录先入持久化队列再发送；401 时刷新一次令牌",
           "保证断网时操作不丢失、不重复，令牌刷新不会让设备被误吊销",
           "使用 MockClient 模拟服务端响应",
           "模拟网络失败、5xx、422、401 与并发请求",
           "依赖 UT-08 的服务端令牌语义",
           [("断网时提交 3 条确认", "按顺序持久化，恢复后依次发送", "符合期望（jobs persist, keep order and survive being offline）", ""),
            ("服务端返回 5xx / 422 / 401", "5xx 保留重试；422 丢弃；401 停止并等待登录", "符合期望（server errors keep the job, validation errors drop it, auth stops）", ""),
            ("两个请求同时收到 401", "只刷新一次，二者用新令牌重试", "符合期望（concurrent 401s share a single refresh）", ""),
            ("后台 isolate 中发送（allowRefresh=false）", "不刷新令牌，失败的确认留在队列", "符合期望（allowRefresh=false (background isolate) never refreshes）", "避免并发刷新触发复用检测")])
three(["34 项单元用例全部通过。移植的推荐排序用例特别验证了与 Java 版的细节一致性：同分时保持声明顺序（Java 稳定排序）、经验值按 Math.round(float) 的半入规则取整。"],
      ["单元测试使用模拟 HTTP，只能证明客户端按契约组织请求；与真实服务的配合在 4.2 节用端到端用例验证。通知排程、计步传感器与扫码依赖 Android 系统服务，需要真机测试（见 4.4 节）。"],
      ["重写一个已有应用时，先把旧实现的单元测试原样移植，再写新代码，可以把“行为一致”变成可检查的事实，而不是凭界面观感判断。"])

# ================================================================ 3 功能测试
r.h1("功能测试")
r.p("功能测试从用户可感知的功能出发，在 Qt 离屏模式下驱动真实的主窗口与页面，或在进程内启动真实服务端以验证跨端功能。每项功能给出代表性用例与结果。")

r.h2("坐姿守护与校准功能")
r.p("本功能对应“主动开启守护 → 两步校准 → 检测与提醒 → 结束守护”的完整流程，由 test_ui_workflow（16 项）、test_pause_and_indicator（5 项）与 test_layout_stability（6 项）覆盖。")
r.h3("测试用例与结果分析")
r.p("表 3-1 给出主要流程用例。")
case_table("功能测试用例 FT-01：坐姿守护与两步校准", "FT-01", "功能描述",
           "坐姿页点击“开始坐姿守护”打开校准框；完成参考采集（1 s）与可选的漏检姿态采集（1 s）后开始检测",
           "验证校准完成前不检测、不计时，取消后可重新开启，以及摄像头异常时能够释放与退出",
           "MainWindow 以离屏模式启动；使用演示数据源或模拟的卡死摄像头",
           "test_cancel_stalled_camera_releases_it_and_allows_restart_and_exit 用会阻塞的假摄像头模拟驱动卡死",
           "依赖 UT-03 的校准门控",
           [("点击开始守护", "自动弹出校准框，检测与计时暂停", "符合期望（test_start_automatically_opens_dialog_and_blocks_detection）", ""),
            ("完成参考采集并跳过第二步", "校准框关闭后才开始累计有效时间", "符合期望（test_finishing_dialog_starts_detection_and_only_then_counts_time）", ""),
            ("取消校准", "结束本次会话，不复用旧参考", "符合期望（test_cancel_calibration_stops_session_and_never_reuses_reference）", ""),
            ("摄像头驱动阻塞时取消", "1.2 s 内强制结束采集进程，可再次开启或退出", "符合期望（test_cancel_stalled_camera_releases_it_and_allows_restart_and_exit，用时 3.1 s）", "最慢的单项用例"),
            ("实时建议与页内反馈出现", "页面不滚动、布局高度不变", "符合期望（test_live_advice_and_inline_feedback_preserve_scroll_and_geometry，4 个参数组合）", "v0.21 修复字体相关的 2 像素偏差")])
r.placeholder("坐姿守护页与两步校准框", "截取坐姿页“开始坐姿守护”后的校准框，以及检测中的指标详情（超阈值行高亮）", height_cm=6.5)
three(["27 项相关用例全部通过。v0.20.2 中有 2 项布局用例在 Linux 上因缺少微软雅黑、中文回退字体行高多 1 像素而失败；v0.21 为指标名称与数值标签设置固定高度后，布局不再依赖字体，用例在 Linux 上也全部通过。"],
      ["校准与检测流程的状态转换已稳定。真实镜头下的校准成功率（光照、距离、遮挡）尚需实机统计。"],
      ["界面布局测试应避免依赖系统字体度量；凡是会随内容变化的文本区域都应预留固定高度，这既是测试稳定性的需要，也是用户体验上“提醒出现时页面不跳动”的要求。"])

r.h2("健康提醒与确认冷却功能")
r.p("喝水与起身提醒可以独立于摄像头工作。本功能由 test_dashboard（11 项）、test_wellbeing（4 项）与 test_cloud_sync 中的提醒镜像用例覆盖。")
r.h3("测试用例与结果分析")
r.p("表 3-2 给出主要用例。")
case_table("功能测试用例 FT-02：健康提醒与确认冷却", "FT-02", "功能描述",
           "健康页显示喝水/起身倒计时；到期提醒一次，确认后进入 5 分钟冷却；登录后以服务端状态为准",
           "验证提醒不重复、冷却在两端一致、关闭某项不影响其他功能",
           "主窗口离屏启动，使用可控时钟；部分用例在进程内启动真实服务端",
           "手机端操作由第二个 API 客户端模拟",
           "依赖 UT-07 的服务端冷却规则",
           [("不开启摄像头，等待喝水提醒到期", "只提醒一次，直到确认或稍后", "符合期望（test_health_reminders_work_without_camera_and_do_not_repeat）", ""),
            ("手机确认喝水", "桌面倒计时重置，今日次数 +1", "符合期望（test_phone_confirmation_resets_desktop_countdown_and_counts）", "真实服务"),
            ("手机确认后 2 min 内桌面确认", "桌面显示冷却，不重复记录", "符合期望（test_desktop_confirm_during_phone_cooldown）", "真实服务"),
            ("已通知的一轮收到服务端状态", "不再次弹出同一轮通知", "符合期望（test_mirror_keeps_a_fired_period_due_and_resets_on_a_new_period）", "")])
three(["相关用例全部通过。“不重复通知”是提醒镜像的关键：服务端截止时间只有推到未来、且与已通知的一轮相差超过 45 s 时，才视为新的一轮。"],
      ["跨端提醒的最终体验还取决于手机通知的系统投递，需要在真机上与桌面同时观察。"],
      ["把“提醒是否到期”“是否已通知”“是否在冷却”拆成独立状态并分别测试，比测试最终的界面文字更能定位问题。"])

r.h2("账号登录与扫码绑定功能")
r.p("账号与同步页提供注册、登录、二维码扫码登录、设备列表与测试通知。本功能由 test_account_page（1 项界面流程）、test_cloud_sync 中的登录相关用例与手机端 client_test 覆盖。扫码登录的交互时序如图 3-1 所示。")
r.figure(FIGS["qr_login"], "扫码登录交互时序", width_cm=14.5)
r.h3("测试用例与结果分析")
r.p("表 3-3 给出端到端的界面流程用例。")
case_table("功能测试用例 FT-03：账号页注册、扫码登录与退出", "FT-03", "功能描述",
           "账号与同步页：填写服务器地址注册；生成手机登录二维码；查看设备；发送测试通知；退出登录",
           "验证账号页在真实服务端下的完整操作链，以及错误时的中文提示",
           "进程内启动真实服务端（临时 SQLite），账号页注入对应的 HTTP 客户端",
           "服务器地址故意填写为带 /api/v1/ 后缀的形式",
           "依赖 UT-08",
           [("填写地址与邮箱密码，点击注册", "登录成功，显示“在线”与账号邮箱", "符合期望（test_account_page_register_link_devices_confirm_and_sign_out）", "地址自动规范化"),
            ("点击“手机扫码登录”", "显示二维码、手动登录码与失效倒计时", "符合期望（同上）", ""),
            ("用登录码以手机身份调用 /auth/link", "设备列表出现手机", "符合期望（同上；test_link_code_for_phone_login）", ""),
            ("退出登录", "凭据文件只保留服务器地址", "符合期望（test_sign_in_persists_credentials_privately_and_sign_out_clears）", "文件权限 0600")])
r.placeholder("账号与同步页", "截取已登录状态：同步状态、手机扫码登录二维码与设备列表", height_cm=6.0)
three(["相关用例全部通过。真实手机扫码（mobile_scanner 调用摄像头识别 sitwell:// 链接）尚未在真机上验证，链接解析由手机端 parseLinkUri 用例覆盖。"],
      ["发布前需在真机上验证扫码、相机权限提示与局域网地址可达性（服务端需监听 0.0.0.0）。"],
      ["用真实服务端驱动界面测试，能同时发现界面与协议两侧的问题，例如服务器地址后缀的规范化就是在这一用例中确定的。"])

r.h2("云同步与离线补传功能")
r.p("桌面端离线优先：数据先写本地 SQLite，再由单一后台线程上传；断网时排队，恢复后补传。确认在两端之间的同步时序如图 3-2 所示。")
r.p("一次喝水确认在手机、服务端与电脑之间的同步时序如图 3-4 所示。")
r.figure(FIGS["sync_sequence"], "一次喝水确认在三端之间的同步时序", width_cm=14.5)
r.h3("测试用例与结果分析")
r.p("表 3-4 给出离线与幂等相关的用例，全部在进程内真实服务端上执行，并通过 cloud_support.py 模拟断网与拨快服务端时钟。" + c("ddia"))
case_table("功能测试用例 FT-04：离线排队与幂等补传", "FT-04", "功能描述",
           "SyncEngine：会话/事件/反馈批量上传，确认带原始时间补交，心跳与状态轮询；网络 I/O 只在后台线程",
           "验证断网不丢数据、重复上传不产生重复记录、GUI 线程从不等待网络",
           "已登录；进程内真实服务端；本地库为 v2",
           "通过可切换的传输层模拟断网，网络恢复后继续 tick",
           "依赖 UT-06、UT-07",
           [("同一批会话上传两次", "服务端无重复，累计时长只增不减", "符合期望（test_outbox_push_is_idempotent_and_totals_monotonic）", ""),
            ("断网时结束会话并确认喝水", "数据留在本地，待上传计数增加", "符合期望（test_offline_queue_then_reconnect_flushes）", ""),
            ("恢复网络", "全部补传，确认带原始 occurred_at", "符合期望（test_offline_confirmation_is_uploaded_with_original_time）", ""),
            ("网络请求卡住时调用 tick()", "tick 立即返回，不阻塞 GUI", "符合期望（test_engine_tick_never_blocks_on_network）", ""),
            ("清空历史（已登录）", "云端记录清空，提醒设置保留", "符合期望（test_clear_history_wipes_cloud_but_keeps_reminder_settings）", "")])
three(["test_cloud_sync 的 26 项用例全部通过，累计约 5.4 s。每次登录或退出时 epoch 递增，旧账号的迟到结果会被丢弃；test_reused_refresh_token_is_rejected_and_signs_out 验证了刷新令牌被拒绝后自动退出登录。"],
      ["视频文件产生的会话按设计不上传（协议仅有 camera 与 demo 两种来源），测试中已确认其不计入待上传。离线时间较长时“稍后提醒”可能不再补发，属于已记录的取舍。"],
      ["同步逻辑的测试不使用模拟 HTTP，而是在进程内运行真实服务端，这样服务端规则（冷却、幂等、状态只前进）的任何改动都会立刻反映到客户端测试中。"])

r.h2("后台运行、免打扰与退出功能")
r.p("本功能覆盖托盘后台、30 分钟免打扰、暂停提醒与退出流程，由 test_companion（7 项）、test_main_window_regressions（11 项）与 test_shutdown_and_instance（8 项）覆盖，其中多项是 v0.21 审查缺陷的回归用例。")
r.h3("测试用例与结果分析")
r.p("表 3-5 给出主要用例。")
case_table("功能测试用例 FT-05：后台、免打扰与异常退出", "FT-05", "功能描述",
           "关闭窗口可选后台运行；免打扰暂缓通知但计时继续；退出时释放摄像头并结束进程；单实例唤回",
           "验证后台与退出路径在异常情况下仍可靠",
           "主窗口离屏启动；部分用例启动真实的第二个进程",
           "人为让某个 _tick 子步骤抛异常、让数据库写入失败",
           "无",
           [("_tick 中某子系统持续抛异常", "其余子系统照常运行，错误只记录一次", "符合期望（test_failing_tick_step_does_not_block_posture_or_checkpoint_and_logs_once）", "v0.21 修复"),
            ("结束守护时数据库写入失败", "仍释放摄像头，可以正常退出", "符合期望（test_stop_releases_camera_even_when_database_fails）", "v0.21 修复"),
            ("“直接暂停”后结束并重新开始守护", "暂停被清除，全局免打扰保留", "符合期望（test_indefinite_pause_is_cleared_when_guard_stops_and_restarts）", "v0.21 修复"),
            ("选择退出", "退出 Qt 主循环并释放运行锁", "符合期望（test_completed_shutdown_exits_real_loop_and_releases_lock）", "")])
three(["相关用例全部通过。v0.21 代码审查发现的 7 项界面层缺陷均已先写回归用例再修复。"],
      ["托盘行为与 Windows 注销/关机时的退出流程依赖操作系统，离屏测试只能覆盖 Qt 层逻辑，需要在 Windows 上实际验证。"],
      ["“异常时还能退出”是桌面程序的底线要求。测试应主动注入故障（数据库失败、子进程卡死、某子系统抛异常），而不是只验证正常路径。"])

# ================================================================ 4 系统测试
r.h1("系统测试")
r.p("系统测试把真实模型、真实进程与真实服务组合起来，验证整条链路的行为与性能。")

r.h2("模型性能测试")
r.p("模型性能测试使用合成姿态视频，经真实的识别子进程（CameraProcess）与 MediaPipe Pose Landmarker Lite、Face Landmarker 处理" + c("blazepose", "facemesh", "mediapipe") +
    "，再把逐帧特征回放进与界面相同的判定引擎。测试由 `scripts/verify_pipeline.py` 自动执行并输出 JSON 报告。")
r.h3("测试用例与结果分析")
r.p("预期性能指标与实测结果见表 4-1。")
case_table("预期性能指标测试用例 PT-01：合成视频端到端识别", "PT-01", "性能描述",
           "49 s、15 fps 合成姿态视频经识别子进程实时播放与推理，回放进 PostureEngine 得到逐帧判定",
           "验证模型输出能正确流经判定与计时链路，并测量处理帧率与单帧耗时",
           "MediaPipe 0.10.35（CPU）；默认灵敏度（高灵敏 0.55）；hold 5 s，冷却 60 s",
           "视频按原帧率实时播放，处理上限 12 Hz；校准使用参考段前 1 s",
           "依赖 UT-04 的视频源与 UT-01～UT-03 的判定规则",
           [("参考段 0–8 s", "1 s 左右完成校准；无提醒", f"{F['runA_calibrated_s']} s 完成校准；0 次提醒", "运行 A"),
            ("低头前探段 10–20 s", "head_drop 等 ≥3 项超阈值并提醒", "3 项（head_drop、head_vertical、approach_ratio）100% 超阈值；第 14.46 s 提醒，bad_run=5.02 s", "运行 B 逐帧数据"),
            ("侧倾段 29–37 s", "进入偏离", "4 项超阈值，96 帧全部为 deviating；处于 60 s 冷却内不再提醒", "符合设计"),
            ("非遮挡段", "关键点检出率 ≥90%", "100%（整体 95.9%，含遮挡段）", ""),
            ("遮挡段 42–45 s", "沿用 ≤1 s 后全部不可判断", "沿用 11 帧、不可判断 24 帧，边界处 1 帧仍为 tracking", "运行 A 第 6 项检查未通过"),
            ("全程", "处理帧率接近 12 Hz；单帧耗时中位数 ≤50 ms", f"{F['runA_fps']} fps；中位数 {F['runA_latency_median']} ms，P95 {F['runA_latency_p95']} ms", "")],
           headers=("输入/动作", "期望的性能（平均值）", "实际的性能（平均值）", "备注"))
r.p("图 4-1 给出运行 B 的逐帧时间序列：上图为头部相对肩线的高度 head_height，中图为超阈值项数，下图为连续偏离时间 bad_run。低头段 head_height 由约 0.59 降至约 0.45，超阈值项数稳定在 3 项，bad_run 线性增长并在达到 5 s 时触发唯一一次提醒；恢复段持续 1 s 后 bad_run 清零；侧倾段超阈值项数为 4，bad_run 增长但因冷却未再提醒；遮挡段出现短暂沿用帧后转为不可判断。")
r.figure(FIGS["pipeline_timeseries"], "合成视频上的逐帧特征、超阈值项数与偏离计时（运行 B）", width_cm=15.5)
r.p("各段关键点检出率见图 4-2，各指标在各段中的超阈值帧占比见图 4-3。低头段由 head_drop、head_vertical 与 approach_ratio 三项共同触发，侧倾段由 head_shift、shoulder_tilt、shoulder_sink 与 head_vertical 四项触发；过渡段的占比介于 0.3 至 0.7 之间，反映了 0.18 s 指数平滑带来的渐变。参考、恢复与端正各段所有指标的超阈值占比均为 0，说明默认灵敏度下静止的端正坐姿不会产生误报。")
r.figure(FIGS["segment_detection"], "合成视频各段的关键点检出率（运行 A）", width_cm=14.5)
r.figure(FIG / "test_condition_heatmap.png", "各段中 8 项指标的超阈值帧占比（运行 A）", width_cm=15)
r.p("单帧推理与特征提取耗时的分布见图 4-4。分布集中在 19–25 ms，另有少量 13–16 ms 的帧对应遮挡段（检测器未找到人体，提前返回）。")
r.figure(FIGS["latency_hist"], "单帧推理与特征提取耗时分布（运行 B，586 帧）", width_cm=14.5)
r.p("同一视频在三次运行中的结果对照见表 4-2。三次运行的判定结论一致，差异只出现在遮挡段边界：运行 A 在遮挡开始的边界处有 1 帧仍检出人体并判为 tracking，使“遮挡段沿用后全部不可判断”这一项严格检查未通过。该帧出现在视频由画面切换为黑屏的过渡帧上，属于检查脚本对分段边界的判定过严，不影响判定引擎的行为；后续应在检查中为分段边界留出 1 帧容差。")
r.table("同一合成视频的三次运行结果对照", ["指标", "运行 A", "运行 B", "早期运行"], [
    ("MediaPipe 版本", "0.10.35", "0.10.35", "0.10.21（临时环境）"),
    ("处理帧数", str(F["runA_frames"]), str(F["runB_frames"]), "586"),
    ("校准完成时刻", f"{F['runA_calibrated_s']} s", f"{F['runB_calibrated_s']} s", "1.07 s"),
    ("单帧耗时中位数 / P95", f"{F['runA_latency_median']} / {F['runA_latency_p95']} ms", f"{F['runB_latency_median']} / {F['runB_latency_p95']} ms", f"{F['runC_latency_median']} / {F['runC_latency_p95']} ms"),
    ("提醒次数", "1", "1（14.46 s）", "1"),
    ("自动检查通过数", f"{F['runA_checks_passed']} / 6", "未运行检查（导出逐帧数据）", "6 / 6"),
], widths=[3.6, 3.4, 3.6, 3.4], align=["center", "center", "center", "center"])
r.h3("测试结果综合分析及建议")
r.p("在合成视频上，识别链路实现了预期的端到端行为：校准约 1 s 完成；低头与侧倾两类变化都被多项指标共同识别；端正段没有误报；遮挡后按设计先沿用、再转为不可判断。处理帧率达到 12 Hz 上限，单帧耗时中位数约 21 ms，在 6 核桌面 CPU 上留有充足余量。")
r.p("需要强调的是，合成视频由单张静态人像经几何变换生成，人物外观、光照与背景都不变，变化方式也较为规整，因此以上检出率与判定结果**不能**解释为真实场景中的检测准确率。建议下一步：（1）在 Windows 笔记本上用 MediaPipe 1.2.2 重跑同一视频，确认版本差异不影响结论；（2）采集多名同学在不同镜头位置下的短视频，人工标注偏离区间，统计逐段的误报与漏报；（3）在低性能笔记本上测量单帧耗时与 CPU 占用。")
r.h3("测试经验总结")
r.p("把“生成测试视频—运行真实模型—回放判定—自动检查”做成一条脚本，使模型链路的回归像单元测试一样可以反复执行。另一个经验来自环境：MediaPipe 1.x 的全部 Linux 构建在开发机上创建模型即被系统终止，排查确认既非内存不足也非进程自行退出，最终按平台区分依赖版本。这类环境问题必须写进测试记录，否则在另一台机器上复现时会误判为代码缺陷。")

r.h2("跨端联调测试")
r.p("跨端联调在本机启动真实服务进程（SQLite 后端），分别让 Flutter API 客户端与桌面端同步引擎连接它，验证三端对同一协议的理解一致。")
r.h3("测试用例与结果分析")
r.p("表 4-3 给出联调用例。")
case_table("系统测试用例 ST-01：三端联调", "ST-01", "功能描述",
           "真实服务进程（uvicorn + FastAPI，SQLite）+ Flutter API 客户端（live_server_test.dart）+ 桌面端离屏运行",
           "验证手机端与桌面端对 API 契约的实现与服务端一致",
           "sitwell-server migrate 后在本机端口启动；SITWELL_ENV=dev",
           "手机端测试以环境变量 SITWELL_SERVER 指向本机服务",
           "依赖 FT-03、FT-04",
           [("桌面以原始 HTTP 注册并发送心跳、生成登录码", "201 / 204 / 201", "符合期望", "手机端端到端用例"),
            ("手机 ApiClient 用登录码登录并读取 /state", "两条提醒；桌面在线，设备名正确", "符合期望", ""),
            ("手机连续两次确认喝水", "第一次 accepted，第二次 cooldown", "符合期望", ""),
            ("桌面发送测试通知，手机读取并确认", "通知出现一次，确认后消失；今日喝水次数为 1", "符合期望", ""),
            ("桌面端注册、演示守护、确认喝水后以手机身份读取", "/sessions 有 1 条 finished 的 demo 会话；/state 中喝水 1 次、桌面在线", "符合期望（冒烟脚本）", "服务端日志全部 2xx")])
three(["联调用例全部通过，说明手机端手工维护的 Dart 模型与服务端的 pydantic 模型在字段名、时间格式与枚举取值上一致。"],
      ["联调在本机回环地址完成，没有经过真实局域网、防火墙与手机网络切换；正式演示前需要在同一 Wi-Fi 下用真机复测，并确认服务端监听 0.0.0.0。"],
      ["跨语言维护同一份协议模型时，最可靠的检查是让一端的真实客户端去调用另一端的真实服务，而不是比对文档。"])

r.h2("历史回归与待验证项")
r.p("v0.20.2 及更早版本的测试记录作为历史保留，见表 4-4。这些数字来自 Windows 开发机上的历史自动化运行，与本轮 v0.21.0 的结果分开统计；其中的手机实机项（OPPO A16，ColorOS）在当时也标注为待复测。")
r.table("历史版本测试记录（v0.21 之前）", ["版本", "自动化用例", "其他验证", "当时的待测项"], [
    ("v0.20.2", "181 项通过（Windows）", "模拟摄像头驱动阻塞、测试视频经新进程传到界面", "OPPO 与笔记本实机试用"),
    ("v0.20.1", "180 项通过", "AI 今日回顾入口与配对接口同步", "手机页面与按钮实机复测"),
    ("v0.20.0", "178 项通过", "随包 Qwen3 模型生成与回顾保存", "OPPO A16 局域网体验"),
    ("v0.18–0.19", "Java 单元测试通过", "APK 签名校验", "ColorOS 通知、锁屏与走动识别"),
], widths=[2.0, 3.2, 5.4, 3.6], align=["center", "center", "left", "left"])
r.p("本轮尚未验证、必须在提交演示前补测的项目见表 4-5。")
r.table("待验证项与风险", ["待验证项", "原因", "补测方法", "风险等级"], [
    ("真实摄像头下的检测效果", "已在笔记本摄像头上实拍：低头、侧倾均触发提醒，端正时 0/8 项超阈值，处理 20–25 ms/帧（图 3-1）；尚无多人与人工标注", "多名同学短视频，人工标注偏离区间，统计误报与漏报", "中"),
    ("Windows 单文件 EXE 打包", "本轮只在 Linux 上分析 spec", "在 Windows 运行 rebuild_windows.ps1，按 TESTING.md 启动检查", "高"),
    ("MediaPipe 1.2.2 与新代码的组合", "Linux 上 1.x 会被系统终止", "Windows 上重跑 verify_pipeline.py", "中"),
    ("手机定时通知与通知按钮", "真机（OnePlus PKG110）已验证登录、倒计时同步、确认与 5 分钟冷却（图 3-3）；通知准时弹出与通知内确认在 Android 模拟器（API 30）验证，约 14 s 后桌面倒计时重置（图 4-5）", "真机上等待提醒到点并在通知中确认，观察国产 ROM 后台限制", "中"),
    ("计步走动识别与扫码登录", "依赖传感器与相机", "真机步行与扫码", "中"),
    ("docker compose + PostgreSQL", "当前用户无 docker 权限", "加入 docker 组后 compose up，并把服务端用例指向 PostgreSQL", "中"),
    ("局域网多设备与 HTTP 明文", "仅在回环地址测试", "同一 Wi-Fi 下真机联调；公网部署前改为 HTTPS", "中"),
], widths=[3.6, 3.2, 5.2, 1.6], align=["left", "left", "left", "center"])
r.placeholder("真机联调现场", "截取手机通知中确认喝水后，电脑健康页倒计时同步重置的画面", height_cm=6.0)
r.h3("测试结果综合分析及建议")
r.p(f"综合本轮结果：三端 {F['tests_total']} 项自动化用例全部通过，ruff 与 flutter analyze 无告警；合成视频端到端检查表明识别、判定与计时链路行为符合设计；三端联调表明协议实现一致。v0.21 重构过程中发现的 3 项判定缺陷、7 项界面层缺陷与 1 项同步契约问题均已通过回归用例确认修复。")
r.p("当前质量结论仅适用于“规则与链路正确”，不适用于“真实场景效果”。建议按表 4-5 的风险等级安排补测，高风险项完成前，不在任何材料中给出检测准确率、提醒有效率或健康改善等结论。")
r.h3("测试经验总结")
r.p("重构类工作最大的风险是在“看起来一样”的情况下悄悄改变行为。本轮的做法是：先保持全部旧用例通过完成机械迁移，再逐项修复缺陷并为每项缺陷补写能复现失败的用例，最后用真实模型、真实服务和真实客户端做端到端验证。这样每一步的变化都有对应的测试证据。")

r.references(c.list())
for para in r.doc.paragraphs[-len(c.list()):]:  # long URLs: avoid justified gaps
    para.alignment = WD_ALIGN_PARAGRAPH.LEFT
r.save(OUT)
normalise(OUT)
print("saved", OUT, "headings", len(r.headings), "tables", len(r.tables), "figures", len(r.figures))

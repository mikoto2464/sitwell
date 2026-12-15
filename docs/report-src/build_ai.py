from pathlib import Path
"""附件7 AI辅助编程交互记录文档 — rebuild body for v0.21.0."""
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.shared import Cm, Pt

from common import DATE, DOCS, FACTS, FIGS, REV_REASON, VERSION, Cite
from docx.oxml.ns import qn

from docbuild import TEXT_WIDTH_DXA, Report, _el

SRC = str(Path(__file__).parent / "base" / "北极星-AI辅助编程交互记录文档.docx")
OUT = DOCS / "北极星-AI辅助编程交互记录文档.docx"


def grid(r: Report, caption, rows, widths, label_cols=(0,), font=10):
    """Full-border grid table (template style for spec tables). rows: list of cell texts; '\n' splits lines."""
    label = r._next_tab()
    r._caption(label, caption, keep_next=True)
    ncol = len(widths)
    dxa = [int(TEXT_WIDTH_DXA * w / sum(widths)) for w in widths]
    t = r.doc.add_table(rows=len(rows), cols=ncol)
    t.alignment = WD_TABLE_ALIGNMENT.CENTER
    tblpr = t._tbl.tblPr
    borders = _el("w:tblBorders")
    for side in ("top", "left", "bottom", "right", "insideH", "insideV"):
        borders.append(_el(f"w:{side}", **{"w:val": "single", "w:sz": 6, "w:space": 0, "w:color": "000000"}))
    tblpr.append(borders)
    for gc, w in zip(t._tbl.find(qn("w:tblGrid")).findall(qn("w:gridCol")), dxa):
        gc.set(qn("w:w"), str(w))
    for ri, values in enumerate(rows):
        row = t.rows[ri]
        row._tr.get_or_add_trPr().append(_el("w:cantSplit"))
        for ci, value in enumerate(values):
            cell = row.cells[ci]
            cell.width = Cm(dxa[ci] / 567)
            tcpr = cell._tc.get_or_add_tcPr()
            tcpr.append(_el("w:vAlign", **{"w:val": "center"}))
            if ci in label_cols:
                tcpr.append(_el("w:shd", **{"w:val": "clear", "w:color": "auto", "w:fill": "F3F3F1"}))
            lines = str(value).split("\n")
            for li, line in enumerate(lines):
                p = cell.paragraphs[0] if li == 0 else cell.add_paragraph()
                pf = p.paragraph_format
                pf.first_line_indent = Cm(0); pf.space_before = Pt(1.5); pf.space_after = Pt(1.5); pf.line_spacing = 1.2
                p.alignment = WD_ALIGN_PARAGRAPH.CENTER if ci in label_cols else WD_ALIGN_PARAGRAPH.LEFT
                r._runs(p, line, size=font, bold=ci in label_cols)
    spacer = r._para(style="Normal", first_line=False)
    spacer.paragraph_format.space_after = Pt(4)
    r.tables.append(f"{label}　{caption}")
    return label


def entry(r, title, quote, context, ai, human, result):
    r.h2(title)
    grid(r, f"交互记录：{title}", [
        ("用户原话", quote),
        ("上下文", context),
        ("AI 处理", ai),
        ("人工判断/决策", human),
        ("成果与核验", result),
    ], widths=[1.15, 5])


def build():
    c = Cite()
    r = Report(SRC)
    r.cover(version=VERSION, date=DATE)
    r.revision(REV_REASON, VERSION, DATE, "本次修订")

    # ------------------------------------------------------------ 1
    r.h1("AI工具与使用范围")
    r.p("本作品的开发分为两个阶段，分别使用了两种 AI 辅助编程工具（表 1-1、表 1-2）。第一阶段（2026-11-04 至 2026-12-08，v0.2–v0.20.2）"
        "由原开发者使用 Codex 完成 Windows 原型、Java 版 Android 伴侣端与局域网协议；第二阶段（2026-12-13 起，v0.21.0）项目交接给新的维护者，"
        "使用 Claude Code 完成代码评审、工程重构、云服务、Flutter 移动端、云同步以及本套材料的图表与正文。应用运行时内置的 MediaPipe 视觉模型与可选的"
        "Qwen3-0.6B 属于作品组件，不属于开发辅助工具，二者分开说明。")
    grid(r, "第一阶段 AI 工具（v0.2–v0.20.2）", [
        ("AI工具名称", "Codex", "模型版本", "开发期间未逐次留存，不填写具体型号"),
        ("使用入口", "□网页  □IDE插件  □API\n☑其他：Codex 桌面应用", "硬件环境", "Windows x64 开发电脑（具体配置未记录）"),
        ("使用目的", "☑需求分析 ☑代码生成\n☑调试 □解释学习\n☑测试 ☑文档", "涉及模块", "Windows 端（PySide6 + MediaPipe）、Java 版 Android 端、局域网 TLS 协议、PyInstaller 打包"),
    ], widths=[1.1, 2.4, 1.0, 2.6], label_cols=(0, 2))
    grid(r, "第二阶段 AI 工具（v0.21.0）", [
        ("AI工具名称", "Claude Code（Anthropic）", "模型版本", "Claude Opus 5.5（claude-opus-5-5），含其派生的并行子代理"),
        ("使用入口", "□网页  □IDE插件  □API\n☑其他：终端 CLI", "硬件环境", "Arch Linux x86_64 开发机，NVIDIA GPU，无摄像头"),
        ("使用目的", "☑需求分析 ☑代码生成\n☑调试 ☑解释学习\n☑测试 ☑文档", "涉及模块", "代码评审；uv workspace 重构；FastAPI 云服务；Flutter 移动端；桌面端云同步；视频识别验证；文档与图表"),
    ], widths=[1.1, 2.4, 1.0, 2.6], label_cols=(0, 2))
    r.p("**AI辅助编程使用说明：**两阶段的分工方式一致：用户提出需求、在关键分叉点做选择并负责实机测试，AI 承担主要编码、测试编写与材料整理。"
        "第二阶段中，AI 先以只读方式并行评审代码并用模拟复现最严重的缺陷，再把重构拆分为服务端、移动端、桌面识别核心与桌面界面四个互不重叠的子任务并行实施，"
        "每个子任务完成后由主会话复跑全部测试、核对契约并分别提交。凡是需要用户拍板的事项（大文件是否入库、云端架构、服务端技术栈、目标平台）均以选择题形式请用户决定，"
        "AI 不擅自对外发布或修改用户账号设置。")

    # ------------------------------------------------------------ 2
    r.h1("项目任务与成果概述")
    r.p("表 2-1 概括项目目标、人工与 AI 的分工以及成果位置。需要说明的是，两个阶段都没有可核验的人工独立编码比例，本文不声称核心代码由人工独立编写；"
        "人工贡献集中在需求取舍、方案选择与实机测试。")
    grid(r, "项目任务与成果概述", [
        ("项目目标", "面向长时间使用电脑学习/办公的大学生：桌面端用普通摄像头观察头肩相对个人参考的变化并适时提醒，配合喝水、起身提醒与手机端接力确认、学习间歇推荐和本地 AI 今日回顾。"),
        ("人工负责内容", "需求提出与取舍（如删除系统步数、耳机引导，默认回退原关键点定位）；第二阶段的四项架构决策（服务器为中心、FastAPI + PostgreSQL、跨平台以 Windows 为发布目标、仅 Android）；实机测试与材料终审。"),
        ("AI参与范围", "需求细化、架构与接口设计、全部三端代码与测试的编写、调试与回归、构建脚本、文档与图表。未使用 AI 的环节：实机试用、比赛报名信息、最终提交决定。"),
        ("最终成果位置", "代码仓库 github.com/mikoto2464/sitwell（私有），分支 main；v0.21 关键提交见第 4 章表 4-1；源码目录 apps/desktop、apps/server、apps/mobile、packages/protocol；维护说明 AGENTS.md。"),
    ], widths=[1.1, 5])

    # ------------------------------------------------------------ 3
    r.h1("AI交互记录")
    r.p("本章按时间顺序摘录与任务直接相关的交互。第一阶段摘录沿用原记录（原话中的省略以省略号标示）；第二阶段摘录来自 Claude Code 会话，"
        "用户原话逐字引用。每条记录给出上下文、AI 的处理、人工判断以及可核验的成果位置。完整会话轨迹可按《大赛上传附件指南：常见Agent轨迹导出方法》导出后随附。")
    stage1 = [
        ("需求与平台", "ok，你负责完成作品原型，我负责测试", "选题确定为电脑学习场景的坐姿陪伴。", "搭建 Windows 原型，后续逐步增加 Android 接力。", "用户确定分工：AI 主要编码，用户负责实测反馈。", "ui.py、android/src/（v0.20.2 源码）；后续迭代沿用此分工。"),
        ("检测敏感度", "驼背后一直显示「接近校准参考」", "笔记本屏幕上沿的正面镜头下驼背漏检。", "加入个人参考与更多图像相对变化，并按误报反馈改为多条件投票。", "用户先指出漏检、后指出过敏，两轮反馈共同确定“头肩 ≥3 项”规则。", "engine.py、personalization.py；未据此宣称准确率提高。"),
        ("定位回退", "上肩经常识别不到或标记乱跳", "v0.4 引入的分割轮廓上肩定位在实时画面中不稳定。", "默认恢复原关键点定位，上肩轮廓降为显式实验选项。", "以实测现象否决了 AI 的静态裁剪验证结论。", "observations.py、upper_shoulders.py。"),
        ("遮挡降级", "没有看到肩部时，只检测头部", "肩部常出画。", "增加独立面部关键点与仅头部 6 项指标（≥2 项），区分“仅头部”与“肩背未判断”。", "用户确定降级语义：缺失不等于正常。", "head.py、tracking.py。"),
        ("提示稳定", "可以用相同位置，不同颜色的标注表示", "短暂漏检时标注跳动。", "实时点绿色、沿用点橙色，最多沿用 1 秒并暂停计时。", "用户给出交互方案。", "tracking.py、ui.py。"),
        ("系统步数", "手机还是不能获取，那就删了步数获取，保留活动检测", "测试机 ColorOS 无法稳定读取当天步数。", "删除系统步数读取，保留走动识别与手动确认。", "用户依据实机结果取舍。", "StepActivity.java、PhoneSyncService.java（v0.20.2）。"),
        ("功能取舍", "感觉链接耳机没用，砍了", "耳机语音引导价值不明显。", "移除耳机语音与蓝牙权限，保留文字引导。", "用户决定删除。", "Android v0.19.2。"),
        ("轻量回顾", "双端接入一个小体量模型ai…提供鼓励和建议", "希望有个性化的每日回顾。", "电脑按需调用 Qwen3-0.6B，程序计算统计事实并约束候选，模型只做选择。", "用户确定“鼓励 + 建议”的形式。", "daily_review.py（现 review/facts.py）、review_panel.py。"),
        ("确认冷却", "点击已活动、喝水后，五分钟过后才能再点一次", "防止重复确认。", "两项各自 300 秒冷却，跨端校验并持久化。", "用户给出规则。", "wellbeing.py 及边界测试；v0.21 起由服务端统一裁决。"),
        ("取消卡死", "提前结束坐姿采集会有bug，导致无法再次开启，并且应用不能关闭", "摄像头驱动阻塞导致取消后卡死。", "摄像头移入独立进程，取消后限时退出并恢复入口。", "用户复现并报告。", "vision.py（现 vision/camera.py）、test_ui_workflow.py。"),
        ("Qwen 独立包", "这个需要Python，能不能做一个不需要Python环境的exe，并且加入 Qwen", "便于转发给测试者。", "PyInstaller 单文件封装 Python 3.12、PySide6、MediaPipe、Qwen 与 llama.cpp。", "用户提出分发诉求。", "WithQwen 单文件当时通过模型自检、离屏启动与 CPU 推理试跑。"),
    ]
    r.p("**第一阶段（Codex，v0.2–v0.20.2）**共摘录 11 条，见表 3-1 至表 3-11。")
    for e in stage1:
        entry(r, *e)
    r.p("**第二阶段（Claude Code，v0.21.0）**共摘录 7 条，见表 3-12 至表 3-18。")
    stage2 = [
        ("接手评审", "帮我review 提交git 整理代码 整理项目逻辑 我现在刚刚接手这个项目",
         "仓库无任何提交，含约 1 GB 二进制（Qwen 模型、自带 JDK 的 Android 构建套件）。",
         "跑通测试（179 通过、2 个像素断言失败）；派出 3 个只读子代理分别评审识别核心、界面层、手机联动；对最严重的“沿用帧冻结计时”用模拟复现：实时/沿用逐帧交替 20 s 持续偏离，bad_run = 0、提醒 0 次。",
         "用户选择：大文件加入 .gitignore；分支改名 main；先提交原样基线再分开提交整理。",
         "提交 59bb75a（基线）、9bd10eb、35e9d56、341055b；ARCHITECTURE.md 列出 9 项待办。"),
        ("完整重构", "现在需要你完整重构 1.项目结构混乱，pc端程序需要你整理成规范且现代化的python项目格式……2.安卓端工具和配套的开发套件老旧，重构成flutter 3.项目数据上云，服务器暂时本地部署 4.明确pc端视频识别方式以及实现，目前本机没有摄像头……特别是AGENTS.md",
         "需求涉及架构取舍，AI 无法单方决定。",
         "先核对工具链（Flutter 3.47、Android SDK 36、uv、docker 无权限），提出 4 个选择题；随后亲自完成目录迁移与 API 契约（docs/api.md + sitwell_protocol），再把服务端、Flutter、桌面识别核心、桌面界面分给 4 个并行子代理，最后接入桌面云同步。",
         "用户选择：服务器为中心（JWT、扫码登录）；FastAPI + PostgreSQL；跨平台、Windows 为发布目标；仅 Android。",
         "提交 8f6de25、cd13eb6、0548d24、91c01f1、45b76bb、fd1f053 等；桌面 241、服务端 33、手机 34 项测试全部通过。"),
        ("契约缺陷", "（服务端子代理报告）离线补交的确认会被当成冷却而丢掉",
         "原契约规定 occurred_at < cooldown_until 即判冷却。",
         "改为“与同类任一次已接受确认相距不足 300 s（前后均可）才判冷却”，更新测试与 docs/api.md。",
         "该规则由主会话裁定并写入契约；属 AI 自查发现，未经人工复核，已在本文第 5 章列为需答辩复现的条目。",
         "apps/server/services/reminders.py；test_offline_confirmation_uses_occurred_at；提交 cd13eb6。"),
        ("环境故障", "（识别核心子代理报告）mediapipe==1.2.2 在本机一创建 PoseLandmarker 进程就被 SIGKILL",
         "跨平台目标受阻。",
         "逐项排除：cgroup memory.events 无 OOM；gdb 捕获 kill/tgkill 系统调用为空，非进程自杀；关闭沙箱仍复现；版本二分 1.0.1–1.4.0 全部失败、0.10.35 正常。改用平台标记：Windows 锁定 1.2.2，其他平台 0.10.35，并兼容两版本人脸点 visibility 差异。",
         "无（技术处理），在 AGENTS.md 第 5 节标注为已知坑供人工知悉。",
         "提交 35d3284；端到端视频验证在 0.10.35 上通过。"),
        ("无摄像头验证", "明确pc端视频识别方式以及实现，目前本机没有摄像头",
         "开发机无摄像头，无法实拍。",
         "新增视频文件输入（--source）、合成姿态视频生成脚本与端到端检查；以 MediaPipe 公开人像生成 49 s 视频跑真实模型。",
         "用户接受以合成视频作为过渡验证，真实摄像头复测列为待办。",
         f"检出率（非遮挡段）100%，低头段第 {FACTS['runB_alert_time_s']} s 提醒 1 次，直立段 0 误报；单帧耗时中位数 {FACTS['runB_latency_median']} ms。"),
        ("推送仓库", "https://github.com/mikoto2464/sitwell.git / 走代理 127.0.0.1 7897",
         "直连 github.com 的 HTTPS 超时，SSH 可达但账号未登记公钥。",
         "推送前检查无密钥/凭据文件入库；提供“代理”与“添加 SSH 公钥”两种方案，未擅自修改用户的 GitHub 账号设置。",
         "用户选择走本地代理。",
         "main 分支 15 个提交推送成功，与 origin/main 一致。"),
        ("材料完善", "现在需要你完善这里docs下的几个docx 根据项目内容 以及几个附件要求和模板填写先前初版的docx……尽量也建议配图 使用科学标准化的论文图表 其他详细的截图等可以先占位",
         "6 份初版材料停留在 v0.20.2，附件 2–7 模板已提供。",
         "编写正文生成工具（保留封面、目录、修订历史，重建正文与目录页码）与 20 余张矢量风格图表（数据图取自实测），按模板章节并行撰写各文档；界面截图处统一放置占位框。",
         "用户确定参考格式（往届报告 PDF）与“截图后补”的范围。",
         "docs/report-src/（生成脚本与图表源码）；本文即为产出之一。"),
    ]
    for e in stage2:
        entry(r, *e)

    # ------------------------------------------------------------ 4
    r.h1("对话截图与过程证据")
    r.p("过程证据分三类：会话记录、版本库提交与自动化测试输出。图 4-1 至图 4-3 是从 Claude Code 本地会话日志（JSONL）中逐字摘录的片段，"
        "本机用户名已替换为 <user>，以日志摘录的形式排版，并非屏幕截图；图 4-4 是 2026-12-15 实际运行测试的终端输出。"
        "摘录脚本与原始输出保存在 docs/screenshots/（session_excerpts.py、logs/）。完整轨迹可按大赛指南导出 JSONL 后脱敏随附；第一阶段 Codex 原始轨迹未留存。")
    r.placeholder("接手评审：子代理并行评审与缺陷模拟复现", "Claude Code 会话：三个评审子代理的结论汇总，以及 20 s 交替沿用帧的模拟输出（bad_run=0.00 alerts=0）", height_cm=5.5)
    r.placeholder("重构决策：四个选择题与用户的选择", "Claude Code 会话中的选择题界面（云端架构 / 服务端技术栈 / PC 平台 / Flutter 平台）", height_cm=5.5)
    r.placeholder("环境故障排查：gdb 捕获与版本二分", "Claude Code 会话：mediapipe 各版本 exit=137 与 0.10.35 exit=0 的对照输出", height_cm=5)
    r.placeholder("全部测试通过与端到端视频验证输出", "终端输出：桌面 241 passed / 服务端 33 passed / flutter 34 passed，以及 verify_pipeline 的分段报告", height_cm=5)
    r.p("表 4-1 列出第二阶段在版本库中的提交，每个提交对应一类可独立回溯的改动。")
    commits = [
        ("59bb75a", "chore", "导入接手时的 v0.20.2 源码基线"),
        ("9bd10eb", "chore", ".gitattributes 与未纳入 git 的二进制依赖说明"),
        ("35e9d56", "fix", "校准完成事件中的恢复清零时长改为读取实际设置"),
        ("341055b", "docs", "ARCHITECTURE.md：模块结构、数据流与已知问题"),
        ("8f6de25", "refactor", "迁移为 uv workspace（desktop / server / protocol）"),
        ("cd13eb6", "feat(server)", "FastAPI 云同步服务与 docker compose"),
        ("0548d24", "feat(mobile)", "Flutter 重写 Android 伴侣端"),
        ("9026bbe", "test(mobile)", "手机端对真实服务端的 API 端到端测试"),
        ("91c01f1", "refactor(desktop)", "识别核心重构、视频输入与 4 项检测缺陷修复"),
        ("35d3284", "build", "按平台区分 mediapipe 版本；ruff 配置"),
        ("45b76bb", "refactor(desktop)", "拆分 UI 层，修复 9 项界面缺陷"),
        ("807de8f", "chore", "删除旧 Java Android 工程"),
        ("d340808", "docs", "README / ARCHITECTURE / AGENTS.md"),
        ("fd1f053", "feat(desktop)", "接入云同步，版本 0.21.0"),
    ]
    r.table("第二阶段版本库提交记录（2026-12-13）", ["提交", "类型", "内容"], commits, widths=[1, 1.4, 4.6], align=["center", "center", "left"])

    # ------------------------------------------------------------ 5
    r.h1("AI生成内容核验")
    r.p("AI 生成的代码与结论按“能自动验证的先自动验证，不能自动验证的明确列为待办”的原则处理。表 5-1 汇总了第二阶段各类产出的核验方式与结果。"
        "需要强调的是，表中“AI 复核”指主会话对子代理产出的再验证，属于同一工具链内的自查，并不等同于独立的人工评审。")
    r.table("AI 生成内容的核验方式与结果", ["产出", "核验方式", "结果"], [
        ("评审结论（3 个子代理）", "主会话阅读源码复核；最严重一项写模拟脚本复现", "沿用帧冻结计时复现成立；“.gitignore 未排除大文件”一条因已处理而作废"),
        ("桌面端重构与缺陷修复", "pytest 全量（Qt 离屏）+ ruff；每个缺陷先写复现测试", f"{FACTS['tests_desktop']} 项通过；原 2 个字体相关几何断言改为字体无关后通过"),
        ("云服务", "pytest（进程内 TestClient + 临时 SQLite）；Alembic 迁移与模型比对；实际启动冒烟", f"{FACTS['tests_server']} 项通过；PostgreSQL 与 docker compose 未实际运行"),
        ("Flutter 手机端", "flutter analyze、flutter test；对真实服务端的端到端测试", f"{FACTS['tests_mobile']} 项通过；端到端 1 项通过；未上真机"),
        ("桌面云同步", "测试中启动真实服务端 app；离线/恢复/令牌刷新/v1→v2 迁移场景", "全部通过；脚本驱动的离屏冒烟中服务端日志均为 2xx"),
        ("视频识别链路", "合成姿态视频 + 真实模型端到端，两次复跑", f"一次 6/6 项检查通过，一次 {FACTS['runA_checks_passed']}/6（遮挡段边界帧判为跟踪）"),
        ("本材料中的数字", "全部取自当日实测导出（common.FACTS）或源码常量", "未引用未经测量的精度、满意度或健康改善数据"),
    ], widths=[1.4, 2.4, 2.4], align=["left", "left", "left"])
    r.p("仍需人工核验的内容包括：真实摄像头下的检测效果与误提醒频率、Windows 平台 PyInstaller 打包产物、Android 真机上的定时通知、通知按钮、计步与扫码，"
        "以及 docker compose + PostgreSQL 的实际部署。答辩前建议参赛者亲自复现以下三条代表性用例，以证明理解核心实现："
        "（1）头肩模式 2 项与 3 项超阈值的判定差别（test_condition_votes.py）；（2）同一确认 id 重复提交只记录一次、相邻 300 s 内判冷却（test_reminders.py）；"
        "（3）实时/沿用逐帧交替时偏离计时以约一半速度继续而非冻结（test_tracking.py）。")

    # ------------------------------------------------------------ 6
    r.h1("过程总结")
    r.p("两个阶段的经验可以归结为：AI 擅长在明确约束下快速产出可测试的实现，而“什么是对的”需要由实测与人的判断来定。表 6-1 为按模板要求的总结。")
    grid(r, "过程总结", [
        ("AI帮助最大的环节", "第一阶段：取消、重开与退出等跨模块边界处理。第二阶段：把大规模重构拆成契约先行、目录互不重叠的并行子任务，并在每一步用全量测试兜底；以及在无摄像头条件下搭建“合成视频 + 真实模型”的验证链路。"),
        ("人工判断的环节", "依据实测否决上肩轮廓默认定位、删除系统步数与耳机功能；在重构中做出四项架构选择；决定大文件不入库、推送方式；对材料中的截图与报名信息负责。"),
        ("个人收获", "理解了“观测范围—判定—计时—提示”分层的必要性；掌握了以契约（共享 pydantic 模型 + 文档）驱动多端并行开发、以客户端 UUID 实现离线幂等、用平台标记处理依赖差异的方法。独立复现能力待答辩核验。"),
        ("下次改进方式", "从第一天起保留原始轨迹并逐条关联提交；把真实摄像头录像与人工标注纳入测试集；在 AI 生成契约后先做一次人工评审再并行实施，减少事后修正。"),
    ], widths=[1.3, 5])
    r.references(c.list() or ["北极星. 坐伴 SitWell 源码仓库及提交历史[CP/OL]. (2026-12-13)[2026-12-14]. https://github.com/mikoto2464/sitwell（私有仓库）."])
    r.save(OUT)
    print("saved", OUT)


if __name__ == "__main__":
    build()

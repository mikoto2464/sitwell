from pathlib import Path
"""项目开发文档（附件5）— 北极星 / 坐伴 SitWell v0.21.0."""
from docbuild import Report
from common import DOCS, FACTS as F, FIG, FIGS, REV_REASON, VERSION, DATE, Cite, loc

SRC = str(Path(__file__).parent / "base" / "北极星-项目开发文档.docx")
OUT = DOCS / "北极星-项目开发文档.docx"

c = Cite()
r = Report(SRC)
r.cover(version=VERSION, date=DATE)
r.revision(REV_REASON, VERSION, DATE, "本次修订")
# The explanatory note under the revision table would spill onto its own page; drop it.
from docx.oxml.ns import qn as _qn
for _el in r._front():
    if _el.tag == _qn("w:p") and "末项为本次修订" in "".join(t.text or "" for t in _el.iter(_qn("w:t"))):
        _el.getparent().remove(_el)
L = loc()

# =====================================================================================
r.h1("项目概述")
r.h2("项目背景")
r.p("长时间学习、文档处理与线上娱乐使人连续坐在屏幕前的时段不断延长。国家统计局第三次全国时间利用调查显示，学习培训参与者每日平均投入 7 小时 9 分钟，劳动就业参与者为 6 小时 23 分钟，文化休闲娱乐参与者为 2 小时 40 分钟" + c("nbs2024") + "。上述数据分别统计不同活动的参与者，既不能相加，也不能直接等同于坐姿时长，但足以说明屏幕前的连续时段在学习、工作与休闲中普遍存在。")
r.p("世界卫生组织建议成年人减少久坐时间，并以任意强度的身体活动替代部分久坐" + c("who2020") + "；流行病学研究亦表明，久坐时段被打断的频次与代谢风险指标存在关联" + c("owen2010", "healy2008") + "。《“健康中国2030”规划纲要》将全民健康生活方式列为重点任务" + c("healthychina") + "。然而在连续学习的场景中，用户专注于任务，往往难以察觉头肩姿态的逐渐变化；频繁弹窗式提醒又会打断思路，导致提醒被关闭。")
r.p("本作品“坐伴（SitWell）”面向电脑学习场景，以“个人参考 + 相对变化 + 跨设备接力”为思路：电脑端在用户主动开启后，以普通摄像头观察头肩相对个人校准参考的变化；喝水与起身提醒由云服务统一计时，电脑与手机任一端确认即同步；离开桌面后，手机继续承担提醒、确认、走动识别与短时休息推荐。v0.21 在 v0.20.2 原型基础上完成工程化重构：桌面端整理为分层的 Python 包，Android 端以 Flutter 重写，原有局域网直连改为以服务端为中心的云同步架构。")

r.h2("项目定位")
r.h3("应用场景")
r.p("主要场景为自习、作业、阅读与电脑文档处理。用户可以只启用喝水与起身提醒，也可以在需要时主动开启视觉观察；离开电脑后，手机继续接收提醒并回传确认。表 1-1 归纳了三类典型场景及各端承担的职责。")
r.table("典型应用场景与各端职责", ["场景", "电脑端", "手机端", "云服务"], [
    ("在桌前连续学习", "坐姿观察、页内提醒、喝水/起身倒计时", "同步倒计时，可直接确认", "保存提醒状态与统计"),
    ("暂离桌面", "保持计时，后台运行", "按 next_due_at 本地通知、走动识别", "接收手机确认并更新状态"),
    ("当日结束", "本地生成 AI 今日回顾并上传", "查看回顾与电脑概况", "保存回顾，供手机读取"),
], widths=[1.2, 2.4, 2.4, 1.9], align=["center", "left", "left", "left"])
r.h3("目标人群")
r.p("首批目标用户为以电脑学习为主的大学生：其学习时段长、设备齐备（笔记本电脑与 Android 手机），且对隐私与打扰较为敏感。扩展至办公人群之前，需要进一步检验工作场景下的通知权限、打扰程度与组织数据政策。本作品不面向医疗用途，不提供诊断或治疗建议。")

r.h2("项目方案")
r.p("系统由桌面端、云服务与手机端三部分组成，总体结构如图 1-1 所示。桌面端在识别子进程中运行 MediaPipe 姿态与人脸关键点模型" + c("mediapipe", "blazepose", "facemesh") + "，主进程只接收图像相对特征并执行判定；本地 SQLite 离线优先保存会话与事件，登录后由同步线程补传。云服务以 FastAPI 实现，作为提醒状态的权威来源；手机端以 Flutter 实现，按服务端给出的到期时间本地排程通知。上传内容仅为统计数值与事件文字，图像、视频与关键点坐标不离开本机。")
r.figure(FIGS["system_architecture"], "坐伴系统总体架构", 15.0)
r.p("用户在电脑端主动开启坐姿守护后，先采集约 1 秒的坐直参考，可选再采集约 1 秒的“漏检姿态”作为个人对照；之后头肩模式下至少 3 项、仅头部模式下至少 2 项图像指标同时超阈值即判为偏离，偏离累计达到设定时长（默认 5 秒）给出页内提醒。喝水与起身提醒默认分别每 30 分钟和 45 分钟到期，到期后在电脑或手机任一端确认即重置；手机在提醒到期前可通过走动识别静默重置起身倒计时。休息前用户选择当下感受、兴趣与 2 或 3 分钟空闲时间，手机推荐两项活动并在结束后收集“更轻松/差不多/更累”的反馈。")

r.h2("项目目标")
r.p("本阶段目标是交付一套结构清晰、可重复验证的三端原型，具体包括：")
r.items([
    "功能目标：坐姿守护、喝水/起身提醒、观察记录、AI 今日回顾、账号与云同步、手机提醒与学习间歇均可独立使用，任一功能关闭不影响其余功能。",
    "工程目标：采用 uv workspace 统一管理 Python 依赖，三端各自具备自动化测试，lint 检查无告警；交接时共有 " + str(F["tests_total"]) + " 项自动化用例全部通过。",
    "可解释目标：每次提醒均可追溯到超阈值的指标项、检测范围与计时状态；AI 回顾中的数字全部由程序统计给出。",
    "隐私目标：摄像头仅在用户点击后开启；视觉数据只在本机内存中处理；云端只保存协议定义的统计字段。",
])
r.h2("项目价值")
r.p("在个人层面，坐伴把“减少久坐、打断连续坐姿”这一公共卫生建议" + c("who2020") + "落实为可选择、可撤销的日常提醒，并以个人参考代替统一标准，降低了因桌椅、镜头角度与体态差异造成的误提醒。在技术层面，作品展示了在普通笔记本摄像头与 CPU 条件下，以端侧模型、可解释规则与离线优先同步实现跨设备健康陪伴的完整工程路径。在数据层面，作品坚持最小化上传原则，为同类视觉健康应用的隐私设计提供了可复用的参考。")
r.p("需要指出，摄像头只能观察头肩相对个人参考的图像变化，无法测得真实颈椎角度、全天久坐时长或疾病风险；饮水确认仅代表用户自报次数，不换算摄入量。本文所有指标均为工程参数，不构成医学标准。")

# =====================================================================================
r.h1("开发计划")
r.h2("最终呈现形式")
r.p("作品的最终交付物如表 2-1 所示，包括可执行程序、可重建的源代码与配套文档。")
r.table("最终交付物", ["交付物", "形式", "说明"], [
    ("桌面端程序", "Windows x64 便携文件夹 / 单文件 EXE", "PyInstaller 封装，内含 Python 3.12、Qt 与视觉模型；WithQwen 版本额外内置 Qwen3-0.6B 与 llama.cpp"),
    ("手机端程序", "Android APK", "Flutter 构建，applicationId 为 org.sitwell.companion，minSdk 24"),
    ("云服务", "Docker 镜像 + docker compose", "FastAPI 服务与 PostgreSQL 17，启动时自动执行数据库迁移"),
    ("源代码", "Git 仓库（uv workspace）", "apps/desktop、apps/server、apps/mobile、packages/protocol"),
    ("文档", "Markdown + 本套评审材料", "AGENTS.md、ARCHITECTURE.md、docs/api.md、vision.md、sync.md 等"),
], widths=[1.3, 2.2, 4.5], align=["center", "left", "left"])
r.h2("主要功能描述")
r.p("作品功能划分为六组：坐姿陪伴、健康提醒、观察记录与反馈、AI 今日回顾、账号与云同步、手机伴侣。各功能的详细描述与优先级见第 4.2 节表 4-3。")
r.h2("运行环境")
r.p("各组成部分的运行环境要求如表 2-2 所示。桌面端以 Windows 为发布目标，同时保证在 Linux 上可开发与测试。")
r.table("运行环境要求", ["组成", "操作系统", "硬件", "其他依赖"], [
    ("桌面端（发布）", "Windows 10/11 x64", "双核以上 CPU；普通 USB 或内置摄像头（建议 640×480）", "无需安装 Python；单文件版首次启动需约 1 GiB 临时空间"),
    ("桌面端（开发）", "Windows / Linux x64", "同上；无摄像头时可用视频文件", "uv、Python 3.12；Linux 使用 mediapipe 0.10.35"),
    ("云服务", "任意支持 Docker 的 Linux", "1 vCPU、1 GiB 内存起（估算）", "Docker、docker compose；PostgreSQL 17"),
    ("手机端", "Android 7.0（API 24）及以上", "计步传感器（走动识别可选）", "通知权限（Android 13+）；与服务器网络可达"),
], widths=[1.4, 1.7, 2.6, 2.6], align=["center", "left", "left", "left"])
r.h2("验收标准")
r.p("验收以可重复的用户动作与自动化用例为依据，标准如表 2-3 所示。")
r.table("验收标准", ["编号", "验收项", "判定方法"], [
    ("A1", "首页启动不开启摄像头、不弹出校准", "--verify-startup 自检脚本 13 项检查全部通过"),
    ("A2", "校准前不判姿态；取消采集后可重新开启或退出", "GUI 离屏用例与手工复测"),
    ("A3", "缺失与沿用不视为正常恢复，不计偏离时长", "引擎单元测试与合成视频端到端检查"),
    ("A4", "同一确认重复提交只计一次；5 分钟内同类确认返回冷却", "服务端用例、桌面同步用例与手机端对真实服务的测试"),
    ("A5", "离线期间数据本地保存，恢复联网后补传且无重复", "进程内真实服务端的同步测试"),
    ("A6", "演示/视频数据不混入真实摄像头统计", "存储与同步用例"),
    ("A7", "三端自动化测试全部通过，lint 无告警", "pytest、flutter test、ruff、flutter analyze"),
], widths=[0.7, 3.5, 3.5], align=["center", "left", "left"])
r.h2("关键问题")
r.p("开发中识别出的关键问题及对应策略如表 2-4 所示。")
r.table("关键问题与应对策略", ["关键问题", "表现", "应对策略"], [
    ("正面镜头可见范围受限", "肩部频繁出画、低头时人脸被遮挡", "头肩/仅头部两种检测范围分别判定，缺失项不投票，超过 1 秒不可见即暂停判断"),
    ("关键点抖动与短时漏检", "单帧丢失导致状态跳变", "分组沿用最后一次实时坐标至多 1 秒；沿用帧暂停计时且不确认恢复"),
    ("原生摄像头驱动阻塞", "取消采集后界面卡住", "识别放入独立子进程，停止时最多等待 1.2 秒后强制结束"),
    ("跨端重复确认与断线重试", "同一次喝水被计两次", "客户端生成 UUID 作为幂等键，服务端按 id 去重并施加 300 秒冷却"),
    ("离线与时钟偏差", "手机与电脑倒计时不一致", "服务端为提醒权威；客户端按 server_time 校正偏差；离线确认携带原始发生时间补交"),
    ("手机后台受系统管理", "后台轮询被限制", "按 next_due_at 本地排程通知，不依赖常驻后台服务"),
], widths=[1.8, 2.2, 4.0], align=["left", "left", "left"])
r.h2("进度安排")
r.p("项目开发历程与后续安排如图 2-1 所示。v0.2 至 v0.20 期间以用户实测反馈驱动迭代，逐步形成多项投票、仅头部降级、页内提醒、双端提醒与本地回顾等能力；v0.21 完成工程化重构与云同步；初审提交后安排真机与 Windows 打包复测。")
r.figure(FIGS["dev_timeline"], "开发进度甘特图", 15.0)
r.p("后续进度安排见表 2-5。")
r.table("后续进度安排", ["时间", "任务", "产出"], [
    ("2026-12-15", "冻结提交版本，按通知 23 时前提交初审材料", "源码、程序包与六份评审文档"),
    ("2026-12-15—12-17", "Windows 实机重新打包，真实摄像头与 Android 真机复测", "复测记录，必要的缺陷修复"),
    ("2026-12-18", "docker compose + PostgreSQL 部署演练", "部署记录与备份脚本验证"),
    ("2026-12-19", "现场答辩与演示", "答辩材料"),
], widths=[1.6, 4.0, 2.4], align=["center", "left", "left"])
r.h2("开发预算")
r.p("作品全部采用开源组件与自托管部署，不产生云端模型推理费用。表 2-6 列出主要成本项，其中硬件与托管费用为按市场价格的估算，并非实际支出台账；开源组件不等同于项目总成本为零。")
r.table("开发预算（估算）", ["类别", "项目", "估算费用（元）", "说明"], [
    ("软件", "Python / PySide6 / MediaPipe / FastAPI / Flutter 等", "0", "开源许可，见 THIRD_PARTY_NOTICES.md"),
    ("模型", "MediaPipe 模型、Qwen3-0.6B", "0", "公开发布的模型权重"),
    ("开发设备", "笔记本电脑、Android 手机", "0（已有）", "团队现有设备"),
    ("测试设备", "外接 USB 摄像头 1–2 个", "100—300", "用于不同镜头位置复测（估算）"),
    ("服务器", "云主机 1 vCPU/2 GiB，按年", "约 600—1200", "公网部署阶段才需要（估算）"),
    ("域名与证书", "域名 + 免费 TLS 证书", "约 50—100/年", "HTTPS 公网部署（估算）"),
    ("应用分发", "签名证书、应用商店开发者账号", "视商店而定", "正式发布前评估"),
], widths=[1.1, 3.0, 1.5, 2.6], align=["center", "left", "center", "left"])

# =====================================================================================
r.h1("可行性分析")
r.h2("技术可行性分析")
r.p("关键技术均有成熟的开源实现支撑。MediaPipe Pose Landmarker Lite 与 Face Landmarker 可在 CPU 上实时输出 33 个人体关键点与 478 个面部网格点" + c("mp_pose", "mp_face") + "；在开发机上，合成姿态视频的单帧推理与特征提取耗时中位数为 " + f"{F['runB_latency_median']:.1f} ms、P95 为 {F['runB_latency_p95']:.1f} ms，处理帧率稳定在 {F['runA_fps']:.1f} 帧/秒的设计上限附近，满足实时观察需求。云同步采用 FastAPI" + c("fastapi") + "、SQLAlchemy 2.0" + c("sqlalchemy") + " 与 JWT" + c("jwt") + " 等标准技术，手机端采用 Flutter" + c("flutter") + "。本地语言模型 Qwen3-0.6B" + c("qwen3") + " 经 llama.cpp" + c("llamacpp") + " 量化推理，仅在用户点击时运行。")
r.p("自动化测试为可行性提供了可复核的证据：交接时桌面端 " + str(F["tests_desktop"]) + " 项、云服务 " + str(F["tests_server"]) + " 项、手机端 " + str(F["tests_mobile"]) + " 项用例全部通过，另有 1 项手机端对真实服务的端到端测试通过。需要强调，这些结果证明的是已测输入下的实现行为，不代表真实人群中的识别准确率。")
r.h2("资源可行性分析")
r.p("人力方面，团队负责需求取舍、实机测试与评审材料，AI 编程助手承担了大部分编码与测试实现（详见附件 7）。设备方面，现有笔记本电脑与 Android 手机足以完成开发与演示；云服务可在任一安装 Docker 的局域网主机上部署。代码规模如表 3-1 所示，总体规模适中，便于后续维护。")
r.table("代码规模统计（非空行）", ["组成", "文件数", "代码行数"],
        [(k, v[0], v[1]) for k, v in L.items()] + [("合计", sum(v[0] for v in L.values()), sum(v[1] for v in L.values()))],
        widths=[3, 1.5, 1.5], align=["left", "right", "right"])
r.h2("市场可行性分析")
r.p("同类产品可分为三类：定时休息提醒工具（如 Workrave" + c("workrave") + "、Stretchly" + c("stretchly") + "）擅长固定节奏提醒；单一姿态检测工具依赖摄像头或穿戴设备观察姿势；系统健康应用侧重记录设备已采集的活动数据。坐伴的差异在于把姿态观察、健康提醒与手机接力放进同一个确认流程，并坚持图像不出本机。")
r.p("拟先以校园学生为试点，验证提醒接受度与短时休息的执行率，再评估与高校健康教育或学习空间合作的可能。目前尚无用户规模与收入数据，市场判断需以后续试用数据为准。")

# =====================================================================================
r.h1("需求分析")
r.h2("数据需求")
r.h3("静态数据")
r.p("静态数据随程序发布，运行期间只读，如表 4-1 所示。")
r.table("静态数据", ["数据", "位置", "说明"], [
    ("姿态模型", "assets/models/pose_landmarker_lite.task", "MediaPipe Pose Landmarker Lite（float16），SHA-256 记录于同名 .json"),
    ("人脸模型", "assets/models/face_landmarker.task", "MediaPipe Face Landmarker（float16）"),
    ("语言模型", "assets/review-model/Qwen3-0.6B-Q8_0.gguf", "Qwen3-0.6B Q8_0 量化权重，可选，约 610 MB，缺失时自动从 Hugging Face 下载"),
    ("判定参数", "posture/engine.py · Settings", "基础阈值、灵敏度档位、提醒时长 5 s、冷却 60 s、恢复 1 s"),
    ("建议文案与活动库", "wellbeing.py；mobile features/breaks", "坐姿调整建议、学习间歇活动及其适用感受与时长"),
], widths=[1.4, 3.0, 3.6], align=["center", "left", "left"])
r.h3("动态数据")
r.p("动态数据在运行中产生，分为三类：一是仅存在于内存的实时数据，包括摄像头帧、关键点与特征，处理后立即丢弃；二是本地持久化数据，包括会话、事件、提醒反馈、健康确认、设置与 AI 回顾；三是经云服务同步的数据，包括账号与设备、提醒状态、确认记录、会话统计、事件文字、回顾与学习间歇记录。")
r.h3("数据词典")
r.p("核心数据项定义如表 4-2 所示，完整字段以 packages/protocol 中的 pydantic 模型为准。")
r.table("核心数据词典", ["数据项", "类型", "取值/单位", "含义"], [
    ("session.id", "UUID", "客户端生成", "坐姿会话标识，离线补传的幂等键"),
    ("session.source", "枚举", "camera / demo（本地另有 video）", "数据来源；video 会话不上传"),
    ("session.status", "枚举", "active / finished / interrupted", "会话状态，只能向前推进"),
    ("valid_seconds", "浮点", "秒", "有效观察时长（不含不可判断与沿用）"),
    ("deviation_seconds", "浮点", "秒", "偏离时长"),
    ("event.kind", "字符串", "alert / start / stop / calibration_done 等", "会话内事件类型"),
    ("verdict", "枚举", "useful / false_alarm", "用户对提醒的反馈"),
    ("reminder.kind", "枚举", "water / move", "提醒类型"),
    ("interval_minutes", "整数", "5—180 分钟", "提醒间隔"),
    ("anchor_at", "时间戳", "UTC", "倒计时起点（最近一次被接受的确认或计划变更）"),
    ("next_due_at", "时间戳", "UTC", "max(anchor_at + interval, snoozed_until)"),
    ("cooldown_until", "时间戳", "UTC", "此前的同类确认返回 cooldown"),
    ("confirmation.source", "枚举", "desktop / mobile / mobile_motion", "确认来源"),
    ("was_due", "布尔", "—", "确认发生时提醒是否已到期"),
], widths=[1.8, 0.9, 2.5, 2.8], align=["left", "center", "left", "left"], font_pt=10)
r.h3("数据采集")
r.p("摄像头仅在用户点击“开始坐姿守护”后开启，识别处理频率上限为 12 帧/秒；无摄像头时可以视频文件代替，按原视频帧率实时播放。健康确认在用户点击或走动识别触发时逐次写入；AI 回顾由用户点击生成。桌面端约每 10 秒与服务端同步一次，手机端在前台时每 5 秒轮询一次。")

r.h2("功能需求")
r.h3("功能模块总览")
r.p("系统核心功能模块如表 4-3 所示，参与者与用例的关系如图 4-1 所示。")
r.table("核心功能模块描述", ["功能模块", "功能", "功能描述", "优先级"], [
    ("坐姿陪伴", "个人校准", "两步各约 1 秒，仅用连续实时帧；可跳过第二步", "高"),
    ("", "姿态观察与提醒", "头肩 ≥3 项 / 仅头部 ≥2 项投票，偏离累计 5 秒提醒，每段一次", "高"),
    ("", "暂停与免打扰", "直接暂停或定时恢复；全局免打扰 30 分钟", "中"),
    ("健康提醒", "喝水/起身计时与确认", "服务端为准的倒计时；确认幂等，5 分钟冷却；稍后 5 分钟", "高"),
    ("观察记录", "会话、事件与反馈", "筛选、CSV 导出、提醒反馈（有用/误报）、清空历史", "中"),
    ("AI 今日回顾", "本地生成鼓励与建议", "Qwen3-0.6B 从候选中选择，数字由程序统计", "中"),
    ("账号与同步", "登录、扫码授权、离线补传", "JWT 登录；电脑生成一次性码供手机扫码登录", "高"),
    ("手机伴侣", "提醒通知、走动识别、学习间歇", "本地排程通知并可直接确认；计步静默确认；活动推荐与反馈", "高"),
], widths=[1.4, 1.9, 4.0, 0.8], align=["center", "left", "left", "center"])
r.figure(FIG / "dev_usecase.png", "系统用例图", 15.0)

def usecase(title, rows):
    r.kv_table(title, rows, widths=(1.2, 4.6))

r.h3("坐姿守护用例")
r.p("坐姿守护是桌面端的核心用例，其规约如表 4-4 所示；喝水与起身提醒、账号登录与扫码授权、学习间歇三个用例的规约分别见表 4-5、表 4-6 和表 4-7。")
usecase("UC01 坐姿守护用例规约", [
    ("用例名称", "坐姿守护"), ("功能简述", "用户主动开启后，建立个人参考并持续观察头肩相对变化，持续偏离时提醒"),
    ("用例编号", "UC01"), ("执行者", "使用本机的学习者"),
    ("前置条件", "视觉模型可用；当前未在守护；摄像头或视频文件可打开"),
    ("后置条件", "结束后释放摄像头，会话统计写入本地库并在登录时补传"),
    ("涉众利益", "用户决定何时开始与结束；提醒原因可解释；画面不保存、不上传"),
    ("基本路径", "①点击开始守护；②坐直保持约 1 秒采集参考；③可选采集漏检姿态或跳过；④持续观察，偏离 5 秒给出页内提醒；⑤用户调整姿态，连续恢复 1 秒后清零；⑥点击结束守护"),
    ("扩展路径", "采集中移动则重新采集；取消校准即结束守护；模型缺失或摄像头被占用给出常驻错误提示；遮挡超过 1 秒暂停判断；窗口隐藏时改用托盘通知"),
    ("字段列表", "source、mode、valid_seconds、deviation_seconds、alerts、event.kind/detail"),
    ("设计规则", "缺失项不投票；不可判断与沿用不计时、不确认恢复；每段偏离只提醒一次，全局冷却 60 秒"),
    ("未解决的问题", "真实摄像头下不同光照、镜头位置的可见率与误提醒率尚待实测"),
    ("备注", "判定规则详见第 8.1 节与 docs/desktop/vision.md"),
])
r.h3("健康提醒用例")
usecase("UC02/UC06 喝水与起身提醒用例规约", [
    ("用例名称", "喝水与起身提醒确认"), ("功能简述", "到期提醒，电脑或手机任一端确认后两端同步重置"),
    ("用例编号", "UC02（电脑端）/ UC06（手机端）"), ("执行者", "学习者"),
    ("前置条件", "提醒已开启；登录状态下以服务端状态为准，未登录时使用本地计时"),
    ("后置条件", "确认被接受时 anchor_at 前移、进入 300 秒冷却，今日次数加一"),
    ("涉众利益", "不被重复打扰；离线时确认不丢失；测试确认不计入统计"),
    ("基本路径", "①到期后电脑显示提醒、手机弹出本地通知；②用户点击“我喝过了/已活动”；③客户端生成 UUID 写入待发队列并发送；④服务端判定 accepted 并返回新状态；⑤另一端在下一次轮询后重置倒计时"),
    ("扩展路径", "冷却期内确认返回 cooldown；重复提交返回 duplicate；离线时排队，恢复后带原始 occurred_at 补交；可选择稍后 5 分钟"),
    ("字段列表", "kind、enabled、interval_minutes、anchor_at、next_due_at、cooldown_until、confirmation.id/source/occurred_at"),
    ("设计规则", "与同类任一已接受确认相距不足 300 秒即冷却；发生时间不得晚于服务器当前时间"),
    ("未解决的问题", "手机无后台推送，后台时无法得知电脑端已确认，已排程通知仍会弹出"),
    ("备注", "计时与冷却规则见图 5-16"),
])
r.h3("账号与扫码授权用例")
usecase("UC05 账号登录与扫码授权用例规约", [
    ("用例名称", "账号登录与扫码授权手机"), ("功能简述", "电脑登录后生成一次性码，手机扫码登录同一账号"),
    ("用例编号", "UC05"), ("执行者", "学习者"),
    ("前置条件", "云服务已部署且两端网络可达"),
    ("后置条件", "两台设备各自持有令牌对，开始同步"),
    ("涉众利益", "手机无需输入密码；登录码一次性且 10 分钟过期"),
    ("基本路径", "①电脑注册或登录；②点击“手机扫码登录”，调用 /auth/link-codes 显示二维码；③手机扫码解析服务器地址与登录码；④调用 /auth/link 获得令牌"),
    ("扩展路径", "码过期或已使用返回 invalid_link_code；也可在手机手动输入服务器地址与账号密码"),
    ("字段列表", "email、display_name、timezone、device.name/kind/platform、code、link_uri"),
    ("设计规则", "access token 30 分钟，refresh token 60 天并轮换；复用旧 refresh token 吊销整台设备"),
    ("未解决的问题", "局域网部署暂用 HTTP，公网部署前须加 HTTPS"),
    ("备注", "时序见图 5-15"),
])
r.h3("学习间歇用例")
usecase("UC08 学习间歇用例规约", [
    ("用例名称", "学习间歇推荐与反馈"), ("功能简述", "根据感受、兴趣与空闲时间推荐两项短时活动，并以反馈调整后续排序"),
    ("用例编号", "UC08"), ("执行者", "手机端学习者"),
    ("前置条件", "已安装手机端；从“健康提醒”或起身通知进入"),
    ("后置条件", "本地记录活动与反馈，并通过 PUT /breaks/{id} 同步"),
    ("涉众利益", "推荐原因可见；可跳过或清除偏好"),
    ("基本路径", "①选择当下感受、兴趣与 2 或 3 分钟；②查看两项推荐及原因；③开始活动并跟随引导倒计时；④选择“更轻松/差不多/更累”"),
    ("扩展路径", "离线时记录排队补传；可跳过反馈"),
    ("字段列表", "activity_id、mood、interests、minutes、feedback、feedback_at"),
    ("设计规则", "先过滤超出空闲时间的活动，再按兴趣、感受匹配与同类反馈排序，未尝试活动有小幅探索加分"),
    ("未解决的问题", "活动库规模较小，推荐效果需真实使用数据检验"),
    ("备注", "排序逻辑由旧 Java 版移植，单元测试覆盖"),
])

r.h2("性能需求")
r.h3("时间特性")
r.p("主要时间参数如表 4-8 所示。这些参数为当前工程设置，并非医学推荐值，可在设置中调整的已注明。")
r.table("时间特性参数", ["参数", "取值", "说明"], [
    ("识别处理频率", "≤12 帧/秒", "视频源按原帧率实时播放，处理不及时跳帧"),
    ("单帧推理延迟", f"中位数 {F['runB_latency_median']:.1f} ms，P95 {F['runB_latency_p95']:.1f} ms", "开发机 CPU 实测（第 3.1 节）"),
    ("校准时长", "约 1 秒，≥8 帧", "仅连续实时帧，移动则重新开始"),
    ("偏离提醒时长", "默认 5 秒（可调）", "偏离累计达到即提醒"),
    ("恢复确认", "连续 1 秒", "满足后清零本段偏离"),
    ("提醒冷却", "60 秒", "两次坐姿提醒最小间隔"),
    ("关键点沿用上限", "1 秒", "超时删除旧点"),
    ("断帧阈值", "0.8 秒", "超过视为断帧，不计时"),
    ("健康确认冷却", "300 秒", "两端一致"),
    ("同步周期", "桌面约 10 秒 / 手机前台 5 秒", "离线退避 5—300 秒"),
    ("摄像头释放", "≤1.2 秒", "超时强制结束识别子进程"),
], widths=[1.8, 2.6, 3.6], align=["left", "center", "left"])
r.h3("适应性")
r.p("系统需适应以下变化：窗口尺寸变化时关键操作入口保持可见，布局通过固定文本高度避免跳动；肩部出画时自动降级为仅头部检测，重新入画后恢复头肩检测；传感器不可用时保留手动确认；网络中断时显示离线状态并继续本地计时；未内置 Qwen 时回顾页提示当前版本不含模型，其余功能不受影响；在 Linux 与 Windows 上均可运行源码，平台差异集中在依赖版本选择与可执行文件查找。")
r.h2("界面需求")
r.p("桌面端首页以卡片显示当日概况，点击卡片进入坐姿陪伴、健康提醒、观察记录、账号与同步、AI 今日回顾与通用设置等独立页面，页顶提供返回入口。坐姿页突出调整建议，预览与检测数值折叠在“摄像头预览与检测详情”中；实际提醒在页内面板显示，不弹出独立窗口；状态小灯以绿/黄/红/灰表示未偏离/偏离/已达提醒时长/无法判断。手机端首页展示两个提醒倒计时、电脑概况与回顾入口，页面切换使用约 180 毫秒的滑入淡入动画。主要界面截图见第 5.5 节。")
r.h2("接口需求")
r.h3("硬件接口")
r.p("桌面端通过 OpenCV 读取摄像头（默认编号 0，可选其他编号）或视频文件；手机端通过 Android 计步传感器（TYPE_STEP_DETECTOR / TYPE_STEP_COUNTER）识别走动" + c("android_motion") + "，通过相机扫描二维码。当前不接入手表、耳机或心率设备。")
r.h3("软件接口")
r.p("三端之间唯一的软件接口是云 API v1（前缀 /api/v1，HTTP + JSON，Bearer 鉴权），请求与响应模型由共享协议包定义。主要端点如表 4-9 所示，语义详见 docs/api.md。")
r.table("云 API v1 主要端点", ["方法", "路径", "说明"], [
    ("POST", "/auth/register · /auth/login", "注册、登录，返回 TokenPair"),
    ("POST", "/auth/refresh · /auth/logout", "令牌轮换；吊销本设备"),
    ("POST", "/auth/link-codes · /auth/link", "生成一次性码；手机扫码登录"),
    ("GET / DELETE", "/me · /devices/{id}", "用户与设备列表；移除设备"),
    ("GET / PATCH", "/reminders · /reminders/{kind}", "读取或修改提醒（间隔、开关）"),
    ("POST", "/reminders/{kind}/confirm · /snooze", "确认（幂等、冷却）；稍后提醒"),
    ("GET", "/confirmations?day=", "当日各设备确认记录"),
    ("PUT", "/devices/me/status", "桌面心跳（仅 desktop）"),
    ("POST", "/notifications/test · /{id}/ack", "测试通知；手机确认已展示"),
    ("POST", "/sync/posture", "会话、事件、反馈批量 upsert"),
    ("GET", "/sessions · /sessions/{id}/events · /summary/today", "历史浏览与今日汇总"),
    ("DELETE", "/history", "清空用户历史数据"),
    ("PUT / GET", "/reviews/{day} · /reviews/latest", "上传与读取 AI 回顾"),
    ("PUT / GET", "/breaks/{id} · /breaks", "学习间歇记录"),
    ("GET", "/state", "聚合轮询：提醒、桌面状态、今日汇总、最新回顾、通知"),
], widths=[1.2, 3.5, 3.3], align=["center", "left", "left"], font_pt=10)
r.h2("其他需求")
r.p("安全与隐私方面：密码以 Argon2 哈希存储" + c("argon2") + "，refresh token 仅存哈希；登录、扫码与注册接口按 IP 与邮箱限流；请求体超过 2 MiB 返回 413；生产模式下 JWT 密钥过弱时服务拒绝启动。可维护性方面：Python 代码通过 ruff 检查，Dart 代码通过 flutter analyze；API 变更按“协议包→服务端→桌面客户端→手机模型→文档”的固定顺序进行。合规方面：记录来源、权限与关闭状态可解释，导出保留来源列，不输出未经验证的健康分数或疾病判断。")

# =====================================================================================
r.h1("概要设计")
r.h2("处理流程")
r.p("桌面端坐姿守护的主处理流程如图 5-1 所示。程序启动只显示首页，不开启摄像头；用户点击后才创建识别子进程并进入校准。校准只接受连续、稳定的实时帧，任何移动、遮挡或沿用都会使采集重新开始。校准完成后逐帧执行平滑、投票与计时，满足提醒条件时显示页内提醒，并以每 3 分钟至多一次的频率询问反馈。")
r.figure(FIG / "dev_flow.png", "坐姿守护主处理流程", 13.5)
r.h2("总体结构设计")
r.p("桌面端采用四层结构（图 5-2）：表示层负责界面与调度；会话与控制层协调一次守护会话、健康提醒、免打扰与回顾进程；领域层包含姿态引擎、提醒模型、设置与云同步逻辑，约定不导入 Qt；基础设施层提供识别子进程、SQLite 存储、路径与单实例控制。依赖方向自上而下，网络 I/O 只在同步线程中执行，SQLite 只在 GUI 线程访问。")
r.figure(FIGS["desktop_layers"], "桌面端分层结构", 15.0)
r.p("手机端结构如图 5-3 所示：各功能页面只依赖全局状态对象 AppState；AppState 负责轮询、时钟偏差校正、通知排程与走动识别；底层的 API 客户端、离线发件箱、通知与计步服务均可独立测试。")
r.figure(FIG / "dev_mobile_arch.png", "手机端模块结构", 15.0)
r.h2("功能设计")
r.p("各功能围绕显式状态转移设计。坐姿引擎的状态转移如图 5-4 所示：未校准→参考采集→（可选）漏检姿态学习→观察；观察中在“接近参考”“偏离累计”“已提醒”之间转换，关键点缺失时进入“沿用”或“不可判断”，暂停与免打扰进入“暂缓”状态但照常计时。用户动作与模型结果都只以事实或事件的形式进入主线程，由主线程统一更新记录与计时，避免跨线程修改界面与数据库。")
r.figure(FIGS["engine_states"], "坐姿引擎状态转移", 15.0)
r.h2("数据流转设计")
r.p("视觉数据的流转路径如图 5-5 所示。帧只在识别子进程中存在，经关键点检测、分组沿用与特征提取后，仅特征与显示点通过管道回到 GUI 进程；引擎输出的 Decision 驱动界面渲染、提醒与事件记录。")
r.figure(FIGS["vision_pipeline"], "视觉数据流转", 15.0)
r.p("同步数据的流转如图 5-6 所示：GUI 线程在每次调度中读取本地待上传行并组装请求，交给唯一的后台线程执行 HTTP；结果回到队列，由下一次调度在 GUI 线程应用。登录或退出时递增 epoch，迟到结果被丢弃。")
r.figure(FIGS["offline_sync"], "离线优先同步数据流", 15.0)
r.h2("用户界面设计")
r.p("界面设计遵循“主动开启、少打断、可解释”的原则。主要界面如图 5-7 至图 5-12 所示（截图将在真机复测后补充）。")
r.placeholder("桌面端首页（今日概况与入口卡片）", "uv run sitwell 启动后截取首页：今日概况、五张入口卡片", height_cm=4.2)
r.placeholder("桌面端坐姿陪伴页与页内提醒面板", "开始守护后截取：调整建议、状态小灯、展开的检测详情与页内提醒", height_cm=4.2)
r.placeholder("两步校准对话框", "点击开始守护后截取：实时预览、采集进度、跳过第二步按钮", height_cm=4.0)
r.placeholder("账号与同步页（手机扫码登录二维码）", "登录后点击“手机扫码登录”截取：二维码、登录码倒计时、同步状态", height_cm=4.0)
r.placeholder("手机端健康提醒页", "Android 真机截取：喝水与起身倒计时、确认按钮、冷却剩余时间", height_cm=4.8, width_cm=7.5)
r.placeholder("手机端学习间歇推荐页", "Android 真机截取：感受/兴趣/时长选择与两项推荐", height_cm=4.8, width_cm=7.5)
r.h2("数据结构设计")
r.p("核心内存数据结构如表 5-1 所示。Features 中可选字段允许为空，缺失项不参与投票；Decision 为界面与存储的唯一输入。")
r.table("核心数据结构", ["结构", "所在模块", "主要字段"], [
    ("Features", "posture/features.py", "head_height、head_offset、shoulder_tilt、shoulder_span、head_depth*、shoulder_level*、face_scale*、head_level*、face_x/y/width/roll/pitch/yaw"),
    ("Settings", "posture/engine.py", "sensitivity、hold_seconds=5、cooldown_seconds=60、recovery_seconds=1、tracking_method"),
    ("Decision", "posture/engine.py", "state、title、detail、reasons、severity、bad_seconds、alert、calibrated、metrics"),
    ("HealthReminders", "wellbeing.py", "water/move 的开关、间隔、截止时间、冷却、今日次数、fired_deadline"),
    ("SyncStatus", "cloud/sync.py", "signed_out/online/offline、待上传条数、上次同步时间、最近错误"),
    ("ReminderState", "packages/protocol", "kind、enabled、interval_minutes、anchor_at、snoozed_until、next_due_at、cooldown_until"),
], widths=[1.4, 1.8, 4.8], align=["left", "left", "left"], font_pt=10)
r.h2("接口设计")
r.h3("外部接口")
r.p("外部接口包括：OpenCV 视频捕获接口（摄像头或视频文件）；MediaPipe Tasks 推理接口（VIDEO 运行模式，要求时间戳严格递增）；llama.cpp 命令行运行器 llama-completion（以 QProcess 启动，超时 45 秒）；Android 通知、闹钟、计步传感器与相机接口" + c("android_alarm") + "；以及第 4.5.2 节所述的云 API。")
r.h3("内部接口")
r.p("桌面端主要内部接口如表 5-2 所示。")
r.table("桌面端主要内部接口", ["接口", "提供方", "说明"], [
    ("SourceSpec.parse(text)", "vision/sources.py", "解析“0 / camera:N / 视频路径”为帧源"),
    ("CameraProcess(model, source, method)", "vision/camera.py", "Qt 信号 frame_ready / status / failed / finished；requestInterruption()"),
    ("PostureEngine.update(f, t, reason, held)", "posture/engine.py", "返回 Decision；begin_calibration()、finish_calibration()"),
    ("PostureSession", "ui/session.py", "管理一次守护会话，发出 observed / alert / started / stopped 信号"),
    ("Store.outbox() / migrate()", "storage.py", "查询待上传行；PRAGMA user_version 迁移"),
    ("SyncEngine.tick(now)", "cloud/sync.py", "GUI 线程廉价调用，网络请求交给后台线程"),
    ("LlamaRunner / DailyReview", "review/runner.py", "按需运行本地模型并保存当日结果"),
], widths=[2.8, 1.8, 3.4], align=["left", "left", "left"], font_pt=10)
r.h2("错误/异常处理设计")
r.h3("错误/异常输出信息")
r.p("服务端统一以 {detail, code} 返回错误，code 为稳定的英文标识，客户端据此给出中文提示，如表 5-3 所示。桌面端错误分为常驻提示（摄像头错误、写库失败）与短暂提示两类，由调用方显式指定。")
r.table("服务端错误码", ["HTTP", "code", "含义与客户端处理"], [
    ("400", "invalid_link_code", "登录码无效、过期或已使用：提示重新生成二维码"),
    ("401", "invalid_credentials", "邮箱或密码错误"),
    ("401", "token_expired / invalid_token", "访问令牌失效：自动刷新一次后重试"),
    ("401", "token_reused / device_revoked", "刷新令牌被复用或设备被移除：退出登录并提示原因"),
    ("403", "desktop_only", "非桌面设备发送心跳"),
    ("404", "not_found", "资源不存在"),
    ("409", "email_taken / id_conflict", "邮箱已注册；UUID 已被其他账号使用"),
    ("413", "payload_too_large", "请求体超过 2 MiB"),
    ("422", "validation_error / invalid_timezone", "字段校验失败；时区不合法"),
    ("429", "rate_limited", "登录、注册或扫码尝试过于频繁"),
], widths=[0.8, 2.6, 4.6], align=["center", "left", "left"], font_pt=10)
r.h3("错误/异常处理对策")
r.items([
    "识别子进程异常：子进程崩溃或卡死不影响界面；停止时最多等待 1.2 秒后强制结束；模型缺失、摄像头被占用或视频无法打开时给出中文常驻提示。",
    "调度隔离：主窗口 100 ms 调度中的每个子系统单独捕获异常并记日志，同一错误只记录一次，避免一个子系统失败拖垮坐姿计时与落盘。",
    "退出流程：结束守护时先释放摄像头、切换状态，再写库；写库失败仍能正常退出。关闭窗口与系统退出共用同一个关闭协调流程。",
    "网络异常：连不上、超时或 5xx 视为离线，按 5、10、30、60、120、300 秒退避；4xx 拒绝的批次记日志后跳过；服务端报告 unknown_session 时清零同步标记整体重传一次。",
    "数据一致性：未正常结束的会话在下次启动时标记为 interrupted；所有上传以客户端 UUID 幂等；服务端会话统计只增不减，状态只向前推进。",
])
r.h2("系统配置策略")
r.p("桌面端设置以键值形式保存在本地 SQLite，姿态设置与健康偏好分键存储；旧版设置在加载时自动迁移（如统一灵敏度默认高灵敏）。云服务通过 SITWELL_ 前缀的环境变量配置，主要配置项如表 5-4 所示。")
r.table("云服务配置项", ["环境变量", "默认值", "说明"], [
    ("SITWELL_ENV", "prod", "dev 时允许默认密钥；prod 下弱密钥拒绝启动"),
    ("SITWELL_DATABASE_URL", "sqlite:///./sitwell-server.db", "postgresql:// 自动改用 psycopg 驱动"),
    ("SITWELL_JWT_SECRET", "—", "JWT 签名密钥，生产环境 ≥32 字符"),
    ("SITWELL_PUBLIC_BASE_URL", "请求地址", "写入二维码的服务器地址"),
    ("SITWELL_ACCESS_TOKEN_MINUTES", "30", "访问令牌有效期"),
    ("SITWELL_REFRESH_TOKEN_DAYS", "60", "刷新令牌有效期"),
    ("SITWELL_MAX_BODY_BYTES", "2 MiB", "请求体上限"),
    ("SITWELL_NOTIFICATION_TTL_SECONDS", "600", "测试通知投递有效期"),
    ("SITWELL_LOGIN_ATTEMPTS_PER_IP_EMAIL", "10 / 300 s", "登录限流（另有按 IP、扫码、注册限流）"),
    ("SITWELL_DATA_DIR（桌面端）", "apps/desktop/data", "覆盖桌面端用户数据目录"),
], widths=[3.0, 2.0, 3.0], align=["left", "center", "left"], font_pt=10)
r.h2("系统部署方案")
r.p("部署拓扑如图 5-13 所示。当前阶段在局域网内以 docker compose 部署 server 与 postgres:17 两个容器，server 容器启动时先执行 Alembic 迁移再启动 uvicorn，监听 0.0.0.0:8000 以便手机访问；Windows 桌面端以 PyInstaller" + c("pyinstaller") + " 打包的程序运行，Android 端安装 APK。公网部署时需在前端加入 HTTPS 反向代理与证书，关闭手机端明文 HTTP，并使用托管数据库与定期 pg_dump 备份。")
r.figure(FIGS["deployment"], "系统部署拓扑", 15.0)
r.p("需要说明：docker compose 配置已通过 docker compose config 校验，Dockerfile 的依赖安装步骤已在本机等价验证，但由于开发机当前用户未加入 docker 组，容器的实际构建与运行以及 PostgreSQL 下的运行尚待部署演练确认；Windows 打包脚本已按新目录结构更新，仅在 Linux 上完成 spec 分析，尚未在 Windows 上重新打包验证。")
r.h2("跨端应用架构设计")
r.p("跨端协作以服务端为中心：服务端是提醒状态的唯一权威，桌面端与手机端都只与服务端通信，互不直连。以手机确认喝水为例，完整时序如图 5-14 所示：手机按 next_due_at 本地排程通知，用户在通知中确认后，确认先写入离线队列再发送；服务端执行幂等与冷却检查并前移 anchor_at；桌面端在下一次轮询中获得新状态，按 server_time 校正时钟偏差后重置倒计时，且不重复通知。")
r.figure(FIGS["sync_sequence"], "跨端确认时序", 15.0)
r.p("手机首次登录采用扫码授权（图 5-15）：已登录的桌面端申请 10 分钟有效的一次性登录码，以二维码展示服务器地址与登录码；手机扫码后以该码换取自己的令牌对。服务端只保存登录码与刷新令牌的哈希。")
r.figure(FIGS["qr_login"], "扫码授权登录时序", 15.0)
r.p("提醒计时规则如图 5-16 所示：倒计时从 anchor_at 起算，到期通知后可稍后 5 分钟；任一端确认后 anchor_at 前移并进入 300 秒冷却，冷却期内的同类确认返回 cooldown。")
r.figure(FIGS["reminder_timeline"], "提醒计时与冷却规则", 15.0)
r.h2("其他相关技术与方案")
r.items([
    "工程化：Python 部分采用 uv workspace（虚拟根）管理三个成员包，单一 uv.lock 锁定依赖" + c("uv") + "；共享协议包让服务端与桌面端使用同一套 pydantic 模型，Dart 端手工对应。",
    "跨平台：mediapipe 按平台选择版本（Windows 1.2.2，其他平台 0.10.35），两版本间的人脸点可见度差异在 posture/head.py 中兼容；llama 运行器按平台查找可执行文件。",
    "无摄像头验证：scripts/make_test_video.py 以公开人像生成含低头、侧倾、遮挡的 49 秒合成视频，verify_pipeline.py 以真实模型跑通完整链路，用于回归。",
    "本地生成约束：AI 回顾只把统计事实输入模型，并以候选集合约束输出，避免模型编造数字。",
])

# =====================================================================================
r.h1("数据库设计")
r.p("系统包含两个数据库：云端 PostgreSQL（开发时可用 SQLite）与桌面端本地 SQLite。")
r.h2("云端数据库")
r.p("云端数据库实体关系如图 6-1 所示，共 14 张表，分为账号与设备、提醒与通知、坐姿统计与回顾三组。所有业务表按 user_id 隔离；客户端创建的记录以客户端 UUID 为主键，保证离线补传幂等；时间一律以 UTC 存储。表结构由 SQLAlchemy 2.0 模型定义，并由 Alembic 迁移脚本创建，测试中会比对迁移结果与模型的一致性。")
r.figure(FIGS["er_server"], "云端数据库实体关系图", 15.5)
r.p("主要数据表说明如表 6-1 所示。")
r.table("云端主要数据表", ["表名", "主键", "说明"], [
    ("users", "id", "账号：邮箱（唯一）、Argon2 密码哈希、昵称、时区"),
    ("devices", "id", "设备：名称、类型（desktop/mobile）、平台、最近活动、吊销时间"),
    ("refresh_tokens", "id", "刷新令牌哈希、过期与使用时间，用于轮换与复用检测"),
    ("link_codes", "id", "扫码登录码哈希、有效期与使用时间"),
    ("reminders", "(user_id, kind)", "提醒状态：开关、间隔、anchor_at、稍后与冷却截止"),
    ("confirmations", "id（客户端 UUID）", "确认记录：来源、发生时间、是否到期"),
    ("desktop_status", "device_id", "桌面心跳：守护中、已校准、姿态状态、免打扰截止"),
    ("notifications / deliveries", "id / (notification_id, device_id)", "测试通知及其逐设备投递确认"),
    ("posture_sessions", "id（客户端 UUID）", "坐姿会话统计：状态、来源、有效/偏离秒数、提醒次数"),
    ("posture_events", "id（客户端 UUID）", "会话事件与提醒反馈"),
    ("daily_reviews", "(user_id, day)", "AI 今日回顾：鼓励、建议、事实摘要（JSON）"),
    ("breaks", "id（客户端 UUID）", "学习间歇：活动、感受、兴趣、时长、反馈"),
], widths=[2.0, 2.2, 3.8], align=["left", "left", "left"], font_pt=10)
r.h2("本地数据库")
r.p("桌面端本地 SQLite 的表结构如图 6-2 所示。数据库以 PRAGMA user_version 记录版本，当前为第 2 版：在第 1 版基础上为会话与事件增加 UUID，并以 rev/synced_rev 或 synced、pending 等列标记待上传行，不另设 outbox 表。每次本地修改使 rev 加一，服务端确认后 synced_rev 取上传时的 rev，从而避免上传途中的修改被误标为已同步。迁移在显式事务中执行，老用户数据库可无损升级。")
r.figure(FIGS["local_schema"], "桌面端本地数据库结构", 15.5)

# =====================================================================================
r.h1("手机端侧部署设计")
r.h2("手机环境需求")
r.p("手机端的环境要求与所需权限如表 7-1 所示。")
r.table("手机端环境与权限", ["项目", "要求", "用途"], [
    ("系统版本", "Android 7.0（API 24）及以上", "targetSdk 36，compileSdk 37"),
    ("POST_NOTIFICATIONS", "Android 13+ 运行时授权", "喝水、起身提醒通知"),
    ("SCHEDULE_EXACT_ALARM", "可选", "准时提醒；未授权时使用非精确闹钟"),
    ("RECEIVE_BOOT_COMPLETED", "安装即授予", "重启后重新排程提醒"),
    ("ACTIVITY_RECOGNITION", "Android 10+ 运行时授权", "走动识别（计步传感器）"),
    ("CAMERA", "打开扫码页时请求", "扫码登录"),
    ("网络", "可访问云服务", "局域网部署时与服务器同网段"),
], widths=[2.2, 2.6, 3.2], align=["left", "left", "left"])
r.h2("安装与运行")
r.p("APK 由 flutter build apk 构建，正式发布需配置独立的签名密钥库（key.properties 与 *.jks 不纳入版本库）。首次启动后，用户可扫描电脑端二维码登录，或手动填写服务器地址与账号密码；局域网部署时服务器地址应填写电脑的局域网 IP，模拟器访问宿主机使用 10.0.2.2。")
r.h2("后台行为设计")
r.p("为适应 Android 的后台限制，手机端不使用常驻前台服务：应用在前台时每 5 秒轮询 /state，切到后台即停止，依靠按 next_due_at 本地排程的通知兜底；电脑免打扰期间到期的提醒顺延至免打扰结束。通知上的确认按钮在后台 isolate 中处理，先写入发件箱，并且后台不刷新令牌，以免与前台同时轮换导致设备被吊销。已知限制为：后台时无法得知电脑端已确认，测试通知与走动识别仅在前台生效；这些限制需在引入推送服务后解决。上述行为已通过单元测试验证逻辑，真机上的通知准时性与国产 ROM 后台限制仍待复测。")

# =====================================================================================
r.h1("详细设计")

def module(name, desc, perf, inp, out, logic, limits):
    r.h2(name)
    r.h3("功能描述"); r.p(desc)
    r.h3("性能描述"); r.p(perf)
    r.h3("输入"); r.p(inp)
    r.h3("输出"); r.p(out)
    r.h3("程序逻辑")
    for item in logic:
        if isinstance(item, tuple) and item[0] == "fig":
            r.figure(*item[1:])
        elif isinstance(item, tuple) and item[0] == "table":
            r.table(*item[1:])
        elif isinstance(item, tuple) and item[0] == "eq":
            r.equation(item[1], item[2] if len(item) > 2 else None)
        elif isinstance(item, list):
            r.items(item)
        else:
            r.p(item)
    r.h3("限制条件"); r.p(limits)

module("坐姿观察模块",
       "在用户主动开启后读取摄像头或视频帧，提取头肩关键点并计算相对个人参考的图像指标，按投票与计时规则判断是否偏离并给出提醒，同时记录会话统计。",
       f"开发机 CPU 上处理帧率约 {F['runA_fps']:.1f} 帧/秒（上限 12），单帧耗时中位数 {F['runB_latency_median']:.1f} ms；合成视频中校准于 {F['runB_calibrated_s']:.2f} 秒完成，低头段偏离累计到 {F['runB_alert_bad_s']:.2f} 秒时于视频第 {F['runB_alert_time_s']:.2f} 秒触发提醒；非遮挡段关键点检出率 100%。",
       "视频帧（BGR 图像）、时间戳；用户设置（灵敏度、提醒时长、定位方式）；校准阶段的用户操作。",
       "每帧的 Decision（状态、标题、原因、超阈值项数、偏离累计、是否提醒）；显示用关键点；会话统计与事件记录。",
       [
           "（1）关键点与可见性。识别子进程以 VIDEO 模式运行 Pose Landmarker Lite 与 Face Landmarker，检测置信度均为 0.6；参与测量的点需可见度与存在度 ≥0.65 且位于画面 [0.01, 0.99] 内，两肩距离需占画面宽度 10%—85%。关键点几何与 8 项指标定义如图 8-1 所示。",
           ("fig", FIGS["metrics_geometry"], "头肩关键点与图像指标定义", 15.0),
           "以头部高度为例，其计算如式（8-1）所示，所有长度先换算为像素后再按肩宽归一化，因而与分辨率和纵横比无关：",
           ("eq", "head_height = (y_M − y_N) · H / |AB|", "式中，y_M 为两肩中点的归一化纵坐标，y_N 为鼻尖纵坐标，H 为图像高度，|AB| 为两肩像素距离。"),
           "（2）个人参考。校准采集约 1 秒、不少于 8 帧的连续实时样本，最近 20 个样本中任一字段标准差超限即判为移动并重新采集；采满后各字段出现率 ≥75% 时取中位数作为参考，并以 1.4826×MAD 估计参考噪声" + c("mad") + "。若头肩组与头部组均不可用，则继续采集而不宣布完成。",
           "（3）阈值与投票。每项指标阈值按式（8-2）计算，取灵敏度缩放后的基础阈值与 3 倍参考噪声中的较大者；超阈值比 r = |m|/τ > 1 记为一票。头肩模式 ≥3 票、仅头部模式 ≥2 票判为偏离，缺失项不投票。灵敏度百分比与阈值系数的关系如图 8-2 所示，默认“高灵敏”系数为 0.55。",
           ("eq", "τ_i = max(b_i · k, 3σ_i / d_i)", "式中，b_i 为第 i 项基础阈值，k 为灵敏度系数，σ_i 为参考噪声，d_i 为归一化除数。"),
           ("fig", FIGS["sensitivity"], "灵敏度百分比与阈值系数的关系", 13.5),
           "（4）平滑与计时。判定前对特征做指数平滑，α = 1 − exp(−Δt/0.18 s)；相邻两帧均为有效偏离时累计 bad_run，达到提醒时长且距上次提醒 ≥60 秒、本段未提醒、不在暂缓期时提醒；连续未偏离满 1 秒才清零。沿用帧（held）不计时、不确认恢复但保留连续性，断帧（>0.8 秒）与切换检测范围时不计时并保留 bad_run。",
           "（5）验证。图 8-3 给出合成视频上的逐帧结果：低头段 head_height 明显下降，超阈值项数达到 3，bad_run 线性累计并在 5 秒处触发提醒；恢复后清零；侧倾段 4 项超阈值但因 60 秒冷却不再重复提醒；遮挡段先沿用约 1 秒后转为不可判断。",
           ("fig", FIGS["pipeline_timeseries"], "合成姿态视频上的逐帧判定结果", 15.5),
       ],
       "单目图像指标是相对个人参考的变化，不能测量真实颈椎角度；侧身、遮挡、衣着、光照与镜头位置都会影响识别；移动镜头或更换座位后需重新校准。上肩轮廓方法仍为实验选项。真实摄像头下的效果尚待实测，本模块结论均来自合成视频与自动化用例。")

module("健康提醒与云同步模块",
       "管理喝水与起身两类提醒的计时、确认、稍后与设置；登录时以服务端状态为准并在两端同步；离线时本地计时，恢复后补传坐姿统计、确认与回顾。",
       "同步调度在 GUI 线程中为非阻塞调用，网络请求全部在单一后台线程执行；同步周期约 10 秒，离线退避 5—300 秒；桌面端同步相关用例 27 项（含账号页界面用例）在进程内真实服务端上全部通过。",
       "用户确认/稍后/设置操作；/state 返回的 ReminderState 与 server_time；本地待上传的会话、事件、反馈与确认。",
       "本地倒计时与待确认状态；对服务端的确认、心跳、批量上传请求；同步状态（在线/离线/待上传条数/上次同步时间）。",
       [
           "（1）时钟偏差。客户端以请求前后时刻的中点估计服务器时间偏差，把 next_due_at 与 cooldown_until 换算为本地单调时钟上的截止时间。",
           "（2）防重复通知。每个提醒记住触发通知时的截止时间；处于待确认状态时，只有服务端截止时间被推到未来且与已触发值相差超过 45 秒（属于新一轮）才解除待确认。",
           "（3）乐观更新。本地确认、稍后与设置修改立即生效并递增本地修改计数；若轮询发出后本地又有修改，或仍有未送达的修改，则该次轮询结果不覆盖本地状态。",
           "（4）冷却规则。服务端判断新确认与同类任一已接受确认相距是否不足 300 秒，不足即返回 cooldown；该规则对离线补交的旧确认同样公平。",
           "（5）批量上传。每批至多 200 个会话、1000 个事件与 1000 条反馈，事件仅在其会话已上传或同批上传时发送；服务端 upsert 中统计值只增不减，状态只向前推进。",
       ],
       "手机端无推送通道，后台时无法获知电脑端已确认；视频文件会话不上传；离线超过 5 分钟的“稍后提醒”不再补发；时区推断失败时使用 Asia/Shanghai。")

module("手机伴侣模块",
       "在手机上展示两类提醒的倒计时并可直接确认，按到期时间排程本地通知，通过计步传感器识别走动并静默确认起身提醒，提供学习间歇推荐、电脑概况与 AI 回顾查看。",
       "前台每 5 秒轮询；页面切换动画约 180 毫秒；单元测试 34 项全部通过，另有 1 项对真实服务端的端到端测试（扫码登录、轮询、确认与冷却、稍后、间歇上传、测试通知确认）通过。",
       "/state 聚合数据；用户点击与通知操作；计步传感器事件；学习间歇的感受、兴趣与时长选择。",
       "确认与间歇记录请求；本地通知；界面倒计时、冷却剩余时间与推荐结果。",
       [
           "（1）认证：令牌保存在 flutter_secure_storage；遇 401 时多个并发请求共用一次刷新，刷新被拒则清空登录状态。",
           "（2）离线发件箱：确认与间歇记录先写入发件箱，按时间顺序重放；网络错误、5xx 或 401 时暂停，其他 4xx 丢弃并提示；服务端按 UUID 去重。",
           "（3）走动识别：沿用旧版 StepActivity 与 MovementJournal 的去重规则，跨提醒周期的连续走动只确认一次，来源记为 mobile_motion。",
           "（4）学习间歇推荐：先过滤超出空闲时间的活动，再按兴趣、感受匹配与同类反馈调整排序，未尝试活动获得小幅探索加分，同分保持原顺序。",
       ],
       "走动识别与测试通知仅在应用前台时生效；定时通知的准时性受系统与 ROM 后台策略影响；局域网部署暂用明文 HTTP，公网部署前必须改为仅 HTTPS；以上需在真机上复测。")

module("AI 今日回顾模块",
       "在电脑端按需调用本地 Qwen3-0.6B，根据当日统计事实选择一句鼓励与一条建议，并上传至云端供手机查看。",
       "llama.cpp 子进程按需启动，超时 45 秒；生成期间界面不阻塞，可返回首页；未内置模型时显示提示且不影响其他功能。",
       "当日真实摄像头会话的有效与偏离时长、较常见的提醒触发项（排除演示提醒与标为误报的提醒）、喝水与起身确认时间。",
       "鼓励与建议文本、生成时间与事实摘要；本地保存并上传 PUT /reviews/{day}。",
       [
           "（1）事实构造：review/facts.py 只使用可核验的统计值生成事实摘要与候选集合，所有数字由程序计算。",
           "（2）受约束生成：模型输出被约束为在候选中选择，避免编造数字或做出医学判断。",
           "（3）进程管理：review/runner.py 以 QProcess 运行 llama-completion，处理启动失败、超时终止、临时文件清理与跨日结果丢弃。",
       ],
       "回顾仅为鼓励与建议，不构成健康评估；生成质量受 0.6B 小模型能力限制；Windows 下带 Qwen 的单文件包尚待重新打包验证。")

r.references(c.list())
from docx.enum.text import WD_ALIGN_PARAGRAPH as _A
for _p in r.doc.paragraphs[-len(c.list()):]:
    _p.alignment = _A.LEFT
r.save(OUT)

# ---- schema-order fix-up (shared builder appends some properties out of order) ----
from docx import Document as _Doc
_W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
_ORDER = {
    "pPr": "pStyle keepNext keepLines pageBreakBefore framePr widowControl numPr suppressLineNumbers pBdr shd tabs suppressAutoHyphens kinsoku wordWrap overflowPunct topLinePunct autoSpaceDE autoSpaceDN bidi adjustRightInd snapToGrid spacing ind contextualSpacing mirrorIndents suppressOverlap jc textDirection textAlignment textboxTightWrap outlineLvl divId cnfStyle rPr sectPr pPrChange",
    "tblPr": "tblStyle tblpPr tblOverlap bidiVisual tblStyleRowBandSize tblStyleColBandSize tblW jc tblCellSpacing tblInd tblBorders shd tblLayout tblCellMar tblLook tblCaption tblDescription tblPrChange",
    "tblBorders": "top start left bottom end right insideH insideV",
    "tcBorders": "top start left bottom end right insideH insideV tl2br tr2bl",
    "tcPr": "cnfStyle tcW gridSpan hMerge vMerge tcBorders shd noWrap tcMar textDirection tcFitText vAlign hideMark headers cellIns cellDel cellMerge tcPrChange",
}
_doc = _Doc(str(OUT))
for _tag, _names in _ORDER.items():
    _rank = {n: i for i, n in enumerate(_names.split())}
    for _el in _doc.element.body.iter(_W + _tag):
        _kids = list(_el)
        _seen = {}
        for _k in _kids:  # keep the last occurrence of duplicated singleton properties
            _seen[_k.tag] = _k
        _keep = [k for k in _kids if _seen[k.tag] is k]
        _keep.sort(key=lambda k: _rank.get(k.tag.replace(_W, ""), len(_rank)))
        for _k in _kids:
            _el.remove(_k)
        for _k in _keep:
            _el.append(_k)
_doc.save(str(OUT))
print("saved", OUT, len(r.headings), "headings;", len(r.figures), "figures;", len(r.tables), "tables")

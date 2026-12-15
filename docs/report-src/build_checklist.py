from pathlib import Path
"""北极星-提交核对清单 — team-internal checklist (no competition template)."""
from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.shared import Pt, RGBColor

from common import DATE, DOCS, FACTS, VERSION

SRC = str(Path(__file__).parent / "base" / "北极星-提交核对清单.docx")
OUT = DOCS / "北极星-提交核对清单.docx"


def build():
    d = Document(SRC)
    body = d.element.body
    children = list(body)
    for el in children[2:-1]:  # keep logo paragraph + title, drop the rest (final sectPr stays)
        body.remove(el)

    def h(text):
        d.add_paragraph(text, style="Heading 1")

    def p(text, bold_prefix=None):
        para = d.add_paragraph()
        if bold_prefix:
            para.add_run(bold_prefix).bold = True
        para.add_run(text)
        return para

    def table(header, rows, widths):
        t = d.add_table(rows=1 + len(rows), cols=len(header))
        t.style = "Table Grid"
        for ri, values in enumerate([header] + rows):
            for ci, v in enumerate(values):
                cell = t.cell(ri, ci)
                cell.text = ""
                run = cell.paragraphs[0].add_run(str(v))
                run.font.size = Pt(10)
                run.bold = ri == 0
        for row in t.rows:
            for cell, w in zip(row.cells, widths):
                cell.width = w
        return t

    from docx.shared import Cm
    p(f"作品为坐伴 v{VERSION}（{DATE} 完成工程化重构：uv workspace、云服务、Flutter 手机端、桌面端云同步）。"
      "附件 2 至 7 已按原模板重写正文并补充图表，使用匿名团队名称。此文件供提交前核对，含材料位置、待补内容与现场演示步骤。")

    h("材料与命名")
    table(["附件", "文件", "本次更新要点"], [
        ("附件2 项目计划书", "北极星-项目计划书.docx", "背景、三端方案、关键技术、可行性、排期与风险"),
        ("附件3 设计及创新性分析报告", "北极星-作品创新性分析报告.docx", "痛点证据、创新点（机制+证据+边界）、能力对比矩阵"),
        ("附件4 技术研究报告", "北极星-技术研究报告.docx", "问题形式化、判定公式、技术选择对比、实测验证"),
        ("附件5 项目开发文档", "北极星-项目开发文档.docx", "需求、概要/详细设计、数据库、接口、部署、跨端架构"),
        ("附件6 项目测试文档", "北极星-项目测试文档.docx", f"单元/功能/系统测试用例，{FACTS['tests_total']} 项自动化结果与端到端视频测试"),
        ("附件7 AI辅助编程交互记录文档", "北极星-AI辅助编程交互记录文档.docx", "两阶段工具（Codex / Claude Code）、18 条交互记录、提交与核验"),
    ], [Cm(4.2), Cm(5.6), Cm(6.0)])
    p("各文档的生成脚本与图表源码在 docs/report-src/（python build_*.py 可重建；图表由 figures.py 依据实测数据生成）。"
      "修改正文请改脚本后重建，或直接在 Word 中修改后不再运行脚本，二者不要混用。Word 打开时如提示更新域，请选择“是”以刷新目录页码。")

    h("评分证据对应")
    table(["评分项", "材料位置", "可核对的证据"], [
        ("题材创新 15 分", "附件2 第1章，附件3 第1章", "WHO 2020 指南、国家统计局时间利用调查；电脑前观察与离桌接力"),
        ("方案创新 15 分", "附件3 第2章，附件4 第3–4章", "个人参考与噪声下限阈值、范围降级、沿用帧暂停语义、受约束的本地小模型"),
        ("体验设计 10 分", "附件3 第2章，附件5 第5章", "主动开启、1 秒校准、页内提醒、5 分钟冷却、扫码登录"),
        ("软件技术 25 分", "附件4，附件5", "独立识别进程、状态机、服务端权威提醒、客户端 UUID 幂等、离线优先同步"),
        ("商业及社会价值 20 分", "附件2 第3章，附件3 第3章", "仅用已有设备、隐私优先、私有化部署路径；接受度待试用"),
        ("软件工程质量 15 分", "附件5–7 及源码", f"{FACTS['tests_total']} 项自动化测试、合成视频端到端、契约驱动的三端并行、AGENTS.md"),
    ], [Cm(3.4), Cm(4.6), Cm(7.8)])

    h("提交前由团队补齐")
    items = [
        ("重新构建安装包：", "材料描述的是 v0.21.0（云同步 + Flutter）。旧的 v0.20.2 EXE/APK 与材料不一致，须在 Windows 上运行 apps/desktop/scripts/build.ps1（或 rebuild_windows.ps1 生成 WithQwen 单文件）并在 apps/mobile 执行 flutter build apk 后再提交；Windows 打包尚未实测。"),
        ("截图：", "20 处截图已全部替换为真实画面（docs/screenshots/，人脸与邮箱已打码）。手机健康提醒页、首页与账号页设备列表为真机（OnePlus PKG110）截图；学习间歇与通知联调为 Android 模拟器截图，图注已注明。"),
        ("实机验证：", "笔记本摄像头实拍已通过（低头、侧倾触发提醒，端正 0/8 项）；真机已验证登录、倒计时同步、确认与冷却；通知内确认在模拟器上跑通。仍未测：真机上的计步、通知内确认与国产 ROM 后台限制、docker compose + PostgreSQL、Windows 打包。"),
        ("原始轨迹：", "附件7 第4章已用会话日志逐字摘录（非截图，图注已注明）；如需完整轨迹，导出 Claude Code 会话 JSONL 后脱敏随附。第一阶段 Codex 轨迹未留存。"),
        ("报名表（附件1）：", "含参赛身份信息，需团队自行核验，本任务未代填。"),
        ("穿戴要求：", "“AI+健康”赛题强调智能穿戴。当前为电脑 + 手机方案，未接入手表；建议向组委会确认手机作为移动感知入口能否满足该项要求。"),
        ("数据边界：", "材料中的数字均来自自动化测试与合成视频实测，未填写检测准确率、多人满意度或健康改善比例；如补充试用数据，请注明样本量与采集方式。"),
    ]
    for prefix, text in items:
        p(text, bold_prefix=prefix)

    h("现场演示建议")
    p("演示前在笔记本上启动云服务（docker compose，或开发模式 uv run sitwell-server serve --host 0.0.0.0），手机与笔记本连同一局域网（或手机热点）。"
      "建议汇报约 8 分钟、演示约 90 秒：①桌面端主动开始守护，1 秒完成校准；②低头前探，展示超阈值项与页内提醒；③在“账号与同步”显示二维码，手机扫码登录；"
      "④手机在提醒卡片上确认“我喝过了”，电脑倒计时随之重置，并展示 5 分钟冷却；⑤进入学习间歇选择一项活动并反馈；⑥打开 AI 今日回顾（WithQwen 版本）。")
    p("若现场无法联网或无摄像头：桌面端可用 uv run sitwell --source <测试视频> 演示识别流程，或使用 --demo 合成数据；"
      "跨端部分可用预录视频补充，并明确说明属于预录或演示数据。")

    h("时间节点")
    p("按 2026 年 11 月 2 日发布的通知，初审截止为 2026 年 12 月 15 日 23 时，答辩暂定 12 月 19 日。初审提交为以团队名称命名的 ZIP，所有评审材料须匿名。"
      "通知链接 https://cse.csu.edu.cn/info/1040/11611.htm，以组委会后续通知为准。")

    h("文档修订历史")
    for line in ["2026-11-04　v0.3.0　扩充正面镜头的姿态特征（开发节点）", "2026-11-09　v0.11.0　将提示嵌入页面，简化校准（开发节点）",
                 "2026-11-12　v0.17.0　完善双端健康提醒与确认（开发节点）", "2026-12-07　v0.20.2　验证本地模型、启动及双端同步（打包复核）",
                 "2026-12-08　v0.20.2　复核各附件与现场演示路径", f"{DATE}　v{VERSION}　依据 v0.21 架构重写附件2–7，补充图表与验证数据（本次修订）"]:
        p(line)
    # update the title line's version mention if any
    for para in d.paragraphs[:3]:
        for run in para.runs:
            run.text = run.text.replace("0.20.2", VERSION)
    from docx.oxml.ns import qn
    zoom = d.settings.element.find(qn("w:zoom"))
    if zoom is not None and zoom.get(qn("w:percent")) is None:
        zoom.set(qn("w:percent"), "100")
    d.save(OUT)
    print("saved", OUT)


if __name__ == "__main__":
    build()

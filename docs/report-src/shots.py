"""Placeholder caption -> real image. Used by docbuild.Report.placeholder().

Images live in docs/screenshots/ (redacted; originals with faces/e-mail stay in the git-ignored raw/).
Value: (file, width_cm, caption override or None, note under the figure or None).
"""
from pathlib import Path

S = Path(__file__).resolve().parent.parent / "screenshots"
EMU = "Android 模拟器（API 30）与桌面端同时登录同一账号、连接本地服务端时截取，非真机。"
REAL = "笔记本内置摄像头实拍，人脸与背景人物已打码，绿色为模型关键点。"
DEMO = "演示数据（合成人体），非摄像头画面。"
PHONE = "Android 真机（OnePlus PKG110）截图。"

SHOTS = {
    # 开发文档
    "桌面端首页（今日概况与入口卡片）": (S / "S1-首页.png", 15, None, "邮箱已打码。"),
    "桌面端坐姿陪伴页与页内提醒面板": (S / "图-坐姿页与页内提醒.png", 13.5, None, REAL),
    "两步校准对话框": (S / "图-两步校准.png", 15, None, "(a) 笔记本摄像头实拍，人脸已打码；(b) 演示数据。"),
    "账号与同步页（手机扫码登录二维码）": (S / "S5-账号与同步.png", 7, None, "示例账号 demo@example.com；二维码为一次性登录码，10 分钟失效。"),
    "手机端健康提醒页": (S / "S6r-手机健康提醒-真机.png", 5.5, None, "刚在手机上确认喝水，显示重新计时与 5 分钟冷却。" + PHONE),
    "手机端学习间歇推荐页": (S / "S7-手机学习间歇.png", 11, None, EMU),
    # 创新性报告 (phone health page = real device too)
    "坐姿建议卡片与检测详情": (S / "图-坐姿页与页内提醒.png", 13.5, None, REAL),
    "页内提醒与反馈面板": (S / "S4-页内提醒.png", 14, None, "提醒嵌在“坐姿设置”下方，不弹独立窗口。"),
    "学习间歇推荐": (S / "S7-手机学习间歇.png", 11, None, EMU),
    # 计划书
    "坐伴桌面端首页与手机端提醒页": (S / "图-桌面端与手机端首页.png", 15, None, "手机端为 Android 真机（OnePlus PKG110）截图；邮箱已打码。"),
    # 测试文档
    "自动化测试终端输出": (S / "图-测试终端输出.png", 14.5, "自动化测试与端到端检查的终端输出", "据 2026-12-15 实际运行的原始输出排版，原始日志见 docs/screenshots/logs/。"),
    "坐姿守护页与两步校准框": (S / "图-校准与检测.png", 10.5, None, "均为笔记本摄像头实拍，人脸与背景人物已打码。"),
    "账号与同步页": (S / "图-账号与同步-真机.png", 14.5, None, "笔记本与 Android 真机（OnePlus PKG110）登录同一账号；邮箱已打码。"),
    "真机联调现场": (S / "图-跨端确认联调.png", 10, "跨端联调：手机通知确认与电脑倒计时同步", EMU),
    # AI 记录
    "接手评审：子代理并行评审与缺陷模拟复现": (S / "图-S10-沿用帧缺陷模拟复现.png", 13, "接手评审：沿用帧缺陷的模拟复现（会话日志摘录）", None),
    "重构决策：四个选择题与用户的选择": (S / "图-S11-重构架构选择.png", 14, "重构决策：四个选择题与用户的回答（会话日志摘录）", None),
    "环境故障排查：gdb 捕获与版本二分": (S / "图-S12-mediapipe版本二分.png", 13, "环境故障排查：mediapipe 版本二分（会话日志摘录）", None),
    "全部测试通过与端到端视频验证输出": (S / "图-测试终端输出.png", 14.5, "全部测试通过与端到端视频验证输出（终端输出）", None),
}

"""Build the composite figures used in the reports from redacted screenshots (./*.png)."""
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

HERE = Path(__file__).parent
FONT = ImageFont.truetype("/usr/share/fonts/noto-cjk/NotoSansCJK-Bold.ttc", 54)


def load(name, box):
    return Image.open(HERE / name).convert("RGB").crop(box)


def stack(parts, out, gap=36):
    """parts: [(label, image)] stacked vertically with a label strip above each."""
    width = max(im.width for _, im in parts)
    strip = 90
    height = sum(im.height + strip for _, im in parts) + gap * (len(parts) - 1)
    canvas = Image.new("RGB", (width, height), "white")
    draw = ImageDraw.Draw(canvas)
    y = 0
    for label, im in parts:
        draw.text((10, y + 14), label, font=FONT, fill=(11, 11, 11))
        canvas.paste(im, (0, y + strip))
        y += strip + im.height + gap
    canvas.save(HERE / out, optimize=True)
    print("composed", out, canvas.size)


# 开发 图5-8 / 创新 图2-3+2-4: coaching card + inline alert panel, then live details while deviating
stack([("(a) 调整建议与页内提醒面板", load("S4-页内提醒.png", (40, 260, 2840, 1350))),
       ("(b) 检测详情：超阈值 3 / 8 项，偏离计时中", load("S3a-偏离中.png", (40, 560, 2840, 1650)))],
      "图-坐姿页与页内提醒.png")
# 测试 第3章: same camera, upright vs. alerted
stack([("(a) 接近校准参考：0 / 8 项超阈值", load("S3c-接近参考.png", (40, 560, 2840, 1650))),
       ("(b) 已提醒：4 / 8 项超阈值，偏离 17.6 s ≥ 5 s", load("S3b-已提醒.png", (40, 560, 2840, 1650)))],
      "图-真实摄像头正常与偏离对比.png")


def side_by_side(parts, out, height, gap=60):
    """parts: [(label, image)] scaled to the same height and placed left to right with labels above."""
    strip = 90
    scaled = [(label, im.resize((round(im.width * height / im.height), height), Image.Resampling.LANCZOS)) for label, im in parts]
    width = sum(im.width for _, im in scaled) + gap * (len(scaled) - 1)
    canvas = Image.new("RGB", (width, height + strip), "white")
    draw = ImageDraw.Draw(canvas)
    x = 0
    for label, im in scaled:
        draw.text((x + 6, 14), label, font=FONT, fill=(11, 11, 11))
        canvas.paste(im, (x, strip))
        x += im.width + gap
    canvas.save(HERE / out, optimize=True)
    print("composed", out, canvas.size)


def column(parts, gap=30):
    """Stack images vertically (no labels) into one image."""
    width = max(im.width for im in parts)
    canvas = Image.new("RGB", (width, sum(im.height for im in parts) + gap * (len(parts) - 1)), "white")
    y = 0
    for im in parts:
        canvas.paste(im, (0, y))
        y += im.height + gap
    return canvas


# 测试 图4-5: phone notification action -> desktop countdown reset (emulator + live desktop, same account)
phone = Image.open(HERE / "raw" / "S8a-手机通知.png").convert("RGB").crop((0, 0, 1080, 980))
before = load("S8b-电脑确认前.png", (0, 0, 1440, 520))
after = load("S8c-电脑确认后.png", (0, 0, 1440, 520))
stack([("(a) 手机：提醒到点，在通知中点「我喝过了」", phone.resize((1440, round(980 * 1440 / 1080)))),
       ("(b) 电脑：确认前——到时间了，今日喝水 1 次", before),
       ("(c) 电脑：约 14 s 后已重新计时，今日喝水 2 次", after)],
      "图-跨端确认联调.png")
# 计划 图1-1: desktop home + phone home
side_by_side([("(a) 桌面端健康概览", load("S1-首页.png", (0, 0, 2877, 860))),
              ("(b) 手机端首页（真机）", Image.open(HERE / "S6r-手机首页-真机.png").convert("RGB").crop((0, 0, 1264, 2250)))],
             "图-桌面端与手机端首页.png", height=1100)
# 开发 图5-9 / 创新 图2-2: calibration step 1 and step 2
REAL_DIALOG = (1012, 522, 1868, 1224)  # calibration dialog inside the real-camera screenshot
side_by_side([("(a) 第一步：采集坐直参考（实拍）", load("S2r-校准-实拍.png", REAL_DIALOG)),
              ("(b) 第二步：采集漏检姿态（可跳过）", Image.open(HERE / "S2b-校准第二步.png").convert("RGB"))],
             "图-两步校准.png", height=1050)
# 测试 图3-1: calibration + live detection (real camera, redacted)
stack([("(a) 校准框（实拍，已打码）", load("S2r-校准-实拍.png", REAL_DIALOG).resize((1280, round(702 * 1280 / 856)))),
       ("(b) 真实摄像头检测中：超阈值 3 / 8 项", load("S3a-偏离中.png", (40, 560, 2840, 1650)).resize((1280, round(1090 * 1280 / 2800))))],
      "图-校准与检测.png")

# 测试 图3-3: real account page (laptop + OnePlus phone), e-mail redacted
Image.open(HERE / "S5r-账号与同步-真机.png").convert("RGB").crop((0, 0, 2877, 850)).save(HERE / "图-账号与同步-真机.png", optimize=True)
print("composed 图-账号与同步-真机.png")

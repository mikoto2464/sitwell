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

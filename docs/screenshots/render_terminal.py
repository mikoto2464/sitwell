"""Typeset verbatim command output (logs/*.txt) as terminal-style images for the reports."""
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

HERE = Path(__file__).parent
FONT = ImageFont.truetype("/usr/share/fonts/noto-cjk/NotoSansCJK-Regular.ttc", 30, index=7)  # Noto Sans Mono CJK SC
BG, FG, PROMPT, OK = (30, 36, 44), (215, 220, 226), (120, 200, 255), (110, 210, 150)
LABEL = ImageFont.truetype("/usr/share/fonts/noto-cjk/NotoSansCJK-Bold.ttc", 44)


def render(lines, max_chars=118):
    wrapped = []
    for line in lines:
        line = line.rstrip("\n")
        while len(line) > max_chars:
            wrapped.append(line[:max_chars])
            line = "    " + line[max_chars:]
        wrapped.append(line)
    lh, pad = 42, 36
    width = int(FONT.getlength("M") * max_chars) + 2 * pad
    im = Image.new("RGB", (width, lh * len(wrapped) + 2 * pad), BG)
    d = ImageDraw.Draw(im)
    for i, line in enumerate(wrapped):
        color = PROMPT if line.startswith("$") else OK if ("passed" in line or "[ok]" in line or "PASSED" in line or "All checks" in line) else FG
        d.text((pad, pad + i * lh), line, font=FONT, fill=color)
    return im


def labelled(parts, out):
    strip, gap = 80, 30
    width = max(im.width for _, im in parts)
    canvas = Image.new("RGB", (width, sum(im.height + strip for _, im in parts) + gap * (len(parts) - 1)), "white")
    d = ImageDraw.Draw(canvas)
    y = 0
    for label, im in parts:
        d.text((6, y + 14), label, font=LABEL, fill=(11, 11, 11))
        canvas.paste(im, (0, y + strip))
        y += strip + im.height + gap
    canvas.save(HERE / out, optimize=True)
    print("rendered", out, canvas.size)


tests = (HERE / "logs" / "S9-三端测试输出.txt").read_text().splitlines()
pipe = (HERE / "logs" / "S9-端到端视频检查输出.txt").read_text().splitlines()
# Keep the per-segment summary and the checks; drop the per-condition detail lines for legibility.
pipe_short = [l for l in pipe if not l.strip().startswith("over threshold")]
labelled([("(a) 桌面端 / 云服务 / 手机端测试与 ruff 检查", render(tests)),
          ("(b) 合成姿态视频 + 真实模型的端到端检查（6/6 通过）", render(pipe_short))],
         "图-测试终端输出.png")


def render_log(lines, max_chars=70):
    """Light 'log excerpt' style with CJK-aware width (CJK chars count double)."""
    def cells(s):
        return sum(2 if ord(c) > 0x2E80 else 1 for c in s)
    wrapped = []
    for line in lines:
        cur, n = "", 0
        for ch in line.rstrip("\n"):
            w = 2 if ord(ch) > 0x2E80 else 1
            if n + w > max_chars:
                wrapped.append(cur)
                cur, n = "      " + ch, 6 + w
            else:
                cur, n = cur + ch, n + w
        wrapped.append(cur)
    lh, pad = 44, 36
    width = int(FONT.getlength("M") * max_chars) + 2 * pad
    im = Image.new("RGB", (width, lh * len(wrapped) + 2 * pad), (246, 246, 243))
    d = ImageDraw.Draw(im)
    d.rectangle([0, 0, width - 1, im.height - 1], outline=(200, 199, 192), width=3)
    for i, line in enumerate(wrapped):
        color = (110, 110, 105) if line.startswith("#") else (25, 95, 160) if line.startswith("$") else (11, 11, 11)
        d.text((pad, pad + i * lh), line, font=FONT, fill=color)
    return im


for name, title in (("S10-沿用帧缺陷模拟复现", "会话日志摘录：沿用帧缺陷的模拟复现"),
                    ("S11-重构架构选择", "会话日志摘录：四个架构选择题与用户回答"),
                    ("S12-mediapipe版本二分", "会话日志摘录：mediapipe 版本二分排查")):
    lines = (HERE / "logs" / f"{name}.txt").read_text(encoding="utf-8").splitlines()
    labelled([(title, render_log(lines, 92 if name.startswith("S11") else 80))], f"图-{name}.png")

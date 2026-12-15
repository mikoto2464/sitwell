"""Pixelate faces / personal info in raw screenshots while keeping the landmark overlay.

raw/ (git-ignored, unredacted) -> ./ (redacted, safe to commit). Boxes are in original pixels.
Run: python docs/screenshots/anonymize.py
"""
from pathlib import Path

from PIL import Image

HERE = Path(__file__).parent
BLOCK = 26  # pixelation block size

# (left, top, right, bottom) regions to pixelate per file
REDACT = {
    "S1-首页.png": [(1470, 596, 1760, 630)],                                   # e-mail
    "S3a-偏离中.png": [(715, 815, 1065, 1245), (315, 1180, 475, 1315), (945, 1200, 1085, 1325), (1095, 1250, 1205, 1355)],
    "S3b-已提醒.png": [(755, 825, 1085, 1225), (285, 1205, 475, 1370)],
    "S3c-接近参考.png": [(605, 725, 945, 1155), (245, 1185, 455, 1335), (1110, 1255, 1190, 1330)],
    "S4-页内提醒.png": [],
    "S5r-账号与同步-真机.png": [(125, 362, 460, 402)],          # e-mail
    "S2r-校准-实拍.png": [(1385, 770, 1530, 935)],              # face in the dialog preview
}


def is_overlay(px):
    r, g, b = px[:3]
    return g > 175 and b > 140 and g - r > 55  # mint landmark lines / points


def pixelate(im: Image.Image, box) -> None:
    region = im.crop(box)
    w, h = region.size
    small = region.resize((max(1, w // BLOCK), max(1, h // BLOCK)), Image.Resampling.BILINEAR)
    blocky = small.resize((w, h), Image.Resampling.NEAREST)
    src, dst = region.load(), blocky.load()
    for y in range(h):
        for x in range(w):
            if is_overlay(src[x, y]):
                dst[x, y] = src[x, y]
    im.paste(blocky, box[:2])


for name, boxes in REDACT.items():
    im = Image.open(HERE / "raw" / name).convert("RGB")
    for box in boxes:
        pixelate(im, box)
    im.save(HERE / name, optimize=True)
    print("redacted", name, len(boxes), "regions")

"""Extra figures for the test report (writes figs/test_*.png)."""
import json
import xml.etree.ElementTree as ET
from collections import OrderedDict

import matplotlib.pyplot as plt
from matplotlib.colors import LinearSegmentedColormap

from figures import BLUE, CM, DATA, DESKTOP_GROUPS, INK, INK2, chart_style, save

ZH_SEG = OrderedDict([("reference", "参考"), ("lowering", "低头过渡"), ("head_lowered", "低头前探"), ("raising", "抬头过渡"),
                      ("recovered", "恢复"), ("leaning", "侧倾过渡"), ("side_lean", "侧倾"), ("returning", "回正过渡"),
                      ("upright", "端正"), ("occluded", "遮挡"), ("final", "末段端正")])
CONDS = ["head_drop", "head_shift", "shoulder_tilt", "approach_ratio", "head_forward", "shoulder_sink", "face_growth", "head_vertical"]


def fig_condition_heatmap():
    chart_style()
    rep = json.loads((DATA / "pipe.json").read_text())
    segs = {s["label"]: s for s in rep["segments"]}
    keys = [k for k in ZH_SEG if k in segs]
    mat = [[segs[k]["summary"].get("condition_rates", {}).get(c, 0.0) for k in keys] for c in CONDS]
    cmap = LinearSegmentedColormap.from_list("blue_seq", ["#f6f9fd", "#bcd5f3", BLUE, "#174a86"])
    fig, ax = plt.subplots(figsize=(15.5 * CM, 6.6 * CM))
    im = ax.imshow(mat, cmap=cmap, vmin=0, vmax=1, aspect="auto")
    for i, row in enumerate(mat):
        for j, v in enumerate(row):
            if v > 0:
                ax.text(j, i, f"{v:.2f}", ha="center", va="center", fontsize=7, color="white" if v > 0.6 else INK)
    ax.set_xticks(range(len(keys))); ax.set_xticklabels([ZH_SEG[k] for k in keys], rotation=35, ha="right", fontsize=7.6)
    ax.set_yticks(range(len(CONDS))); ax.set_yticklabels(CONDS, fontsize=7.6, family="Liberation Mono")
    ax.grid(False)
    for sp in ax.spines.values():
        sp.set_visible(False)
    ax.tick_params(length=0)
    cb = fig.colorbar(im, ax=ax, fraction=0.03, pad=0.02)
    cb.set_label("超阈值帧占比", fontsize=8); cb.ax.tick_params(labelsize=7); cb.outline.set_visible(False)
    save(fig, "test_condition_heatmap")


def fig_runtime():
    chart_style()
    root = ET.parse(DATA / "desktop.xml").getroot()
    t = OrderedDict((g, 0.0) for g in DESKTOP_GROUPS)
    for tc in root.iter("testcase"):
        mod = tc.get("classname", "").split(".")[-1]
        for g, mods in DESKTOP_GROUPS.items():
            if mod in mods:
                t[g] += float(tc.get("time", 0))
    items = sorted(t.items(), key=lambda x: x[1])
    fig, ax = plt.subplots(figsize=(15 * CM, 4.8 * CM))
    ax.barh(range(len(items)), [v for _, v in items], color=BLUE, height=0.6, edgecolor="white", lw=0.8)
    for i, (_, v) in enumerate(items):
        ax.text(v + 0.12, i, f"{v:.2f} s", va="center", fontsize=7.6, color=INK2)
    ax.set_yticks(range(len(items))); ax.set_yticklabels([k for k, _ in items], fontsize=7.8)
    ax.set_xlabel("累计执行时间 / s"); ax.grid(axis="y", visible=False)
    ax.set_xlim(0, max(v for _, v in items) * 1.2)
    save(fig, "test_runtime")


if __name__ == "__main__":
    fig_condition_heatmap()
    fig_runtime()

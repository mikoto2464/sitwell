"""Extract verbatim excerpts from the Claude Code session log (JSONL) for the AI-record report.

These are rendered as *log excerpts*, not presented as screenshots. Personal names in paths are
replaced. Usage: python session_excerpts.py <session.jsonl>
"""
import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).parent
ANON = [(re.compile(r"/home/[^/\s]+"), "/home/<user>"), (re.compile(r"mikoto2464|mikoto|misaka"), "<user>")]


def anon(text):
    for pattern, repl in ANON:
        text = pattern.sub(repl, text)
    return text


def events(path):
    for line in open(path, encoding="utf-8"):
        try:
            yield json.loads(line)
        except ValueError:
            continue


def blocks(ev):
    content = (ev.get("message") or {}).get("content")
    return content if isinstance(content, list) else []


def tool_results(path):
    for ev in events(path):
        for b in blocks(ev):
            if b.get("type") == "tool_result":
                c = b.get("content")
                text = c if isinstance(c, str) else "".join(x.get("text", "") for x in (c or []) if isinstance(x, dict))
                yield text


def tool_uses(path, name):
    for ev in events(path):
        for b in blocks(ev):
            if b.get("type") == "tool_use" and b.get("name") == name:
                yield b.get("input", {})


def main(path):
    out = HERE / "logs"
    out.mkdir(exist_ok=True)
    # S10: held-frame freeze reproduced by simulation
    sim = next(t for t in tool_results(path) if "alternating: bad_run=0.00" in t)
    (out / "S10-沿用帧缺陷模拟复现.txt").write_text(anon(
        "# 会话：接手评审（2026-12-13）——主会话对评审子代理报告的最严重缺陷做模拟复现\n"
        "$ python sim_held.py   # 20 s 持续偏离；实时帧与沿用帧逐帧交替 / 每 10 帧夹 1 帧沿用\n" + sim.strip() + "\n"), encoding="utf-8")
    # S11: the four architecture decisions and the user's answers
    asks = [u for u in tool_uses(path, "AskUserQuestion") if any("数据上云" in q.get("question", "") for q in u.get("questions", []))]
    answers = next(t for t in tool_results(path) if "Your questions have been answered" in t and "数据上云" in t)
    lines = ["# 会话：完整重构（2026-12-13）——AI 提出的四个架构选择题与用户的回答", ""]
    for q in asks[0]["questions"]:
        lines.append(f"问：{q['question']}")
        for o in q["options"]:
            lines.append(f"   - {o['label']}：{o['description']}")
        lines.append("")
    lines.append("用户回答：")
    for pair in re.findall(r'"([^"]+)"="([^"]+)"', answers):
        lines.append(f"   {pair[0][:28]}… → {pair[1]}")
    (out / "S11-重构架构选择.txt").write_text(anon("\n".join(lines) + "\n"), encoding="utf-8")
    # S12: mediapipe SIGKILL bisection
    bis = next(t for t in tool_results(path) if "1.4.0 exit=137" in t and "0.10.35 exit=0" in t)
    keep = [l for l in bis.splitlines() if re.match(r"^\s*[\d.]+ (exit=|install)", l)]
    (out / "S12-mediapipe版本二分.txt").write_text(anon(
        "# 会话：环境故障排查（2026-12-13）——在独立 venv 中逐个版本创建 PoseLandmarker\n"
        "$ for v in 1.4.0 1.3.0 1.2.3 1.0.1 0.10.35; do ...; python mp_probe.py pose_landmarker_lite.task; echo \"$v exit=$?\"; done\n"
        + "\n".join(keep) + "\n# exit=137 = 被 SIGKILL；此前已排除 OOM（cgroup memory.events 为 0）与进程自杀（gdb 未捕获 kill/tgkill）\n"), encoding="utf-8")
    print("wrote", sorted(p.name for p in out.glob("S1[0-2]*")))


if __name__ == "__main__":
    main(sys.argv[1])

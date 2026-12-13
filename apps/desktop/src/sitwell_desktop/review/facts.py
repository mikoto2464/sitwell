"""Build verifiable facts and let the local model select a grounded response."""
import json
from collections import Counter
from datetime import datetime


def majority_period(timestamps):
    if len(timestamps) < 3:
        return None
    periods = Counter(("凌晨", "上午", "下午", "晚间")[stamp.hour // 6] for stamp in timestamps)
    period, count = periods.most_common(1)[0]
    return (period, count) if count > len(timestamps) / 2 else None


def review_input(summary, counts, health, alerts):
    valid = summary["valid_seconds"]
    seconds = summary["deviation_seconds"]
    lines = []
    praise = {}
    advice = {}
    if valid:
        lines.append(f"有效坐姿观察 {valid // 60} 分 {valid % 60} 秒，偏离个人参考累计 {seconds // 60} 分 {seconds % 60} 秒。")
        praise["observe"] = "你今天留出了一段时间观察自己的坐姿，这就是一次有用的记录。"
    reasons = Counter(reason for row in alerts for reason in dict.fromkeys(row["detail"].split(" / ")) if reason)
    if reasons:
        lines.append("较常见的提醒触发项：" + "、".join(f"{name}（{n} 次）" for name, n in reasons.most_common(2)) + "。")
        trigger_times = [datetime.fromisoformat(row["created_at"]).astimezone() for row in alerts]
        period = majority_period(trigger_times)
        if period:
            lines.append(f"{len(alerts)} 条坐姿提醒中，{period[1]} 条在{period[0]}。")
        if any("降低" in reason or "下移" in reason for reason in reasons):
            advice["raise_material"] = "下次看资料时，可以试着把常看的内容放高一点，看看相关提醒会不会少一些。"
        if any("倾斜" in reason or "侧倾" in reason or "偏移" in reason for reason in reasons):
            advice["center_material"] = "开始下一段学习前，可以把主要资料放到正前方，再看看坐姿提示有没有变化。"
        advice["camera"] = "如果提醒偏多，可以看看摄像头预览，确认镜头位置和个人校准仍适合当前座位。"
    for kind, title in (("water", "喝水"), ("move", "起身活动")):
        entries = [row for row in health if row["kind"] == kind]
        count = max(counts[kind + "_count"], len(entries))
        if not count:
            continue
        line = f"{title}已确认 {count} 次"
        if entries:
            local_times = [datetime.fromisoformat(row["created_at"]).astimezone() for row in entries]
            latest = local_times[-1].strftime("%H:%M")
            line += f"，最新一条带时间的记录为 {latest}"
        if count > len(entries):
            line += "，部分记录仅有次数"
        lines.append(line + "。")
        period = majority_period(local_times) if entries else None
        if period:
            lines.append(f"{title}的 {len(entries)} 条带时间记录中，{period[1]} 条在{period[0]}。")
        if kind == "water":
            praise["water"] = "你今天有记录喝水的时刻，忙起来也给自己留出了一点照顾自己的时间。"
        else:
            praise["move"] = "你今天已经安排过起身活动。把休息做到日常里，这一步值得保留。"
            early = sum(not row["was_due"] for row in entries)
            if early:
                lines.append(f"有 {early} 次活动在起身提醒到期前确认。")
                praise["early"] = "今天有活动在提醒到期前就确认了，可以留意是什么给了你起身的机会。"
    if not lines:
        return None
    if not praise:
        praise["notice"] = "有了今天的记录，下次可以更容易回看自己的学习节奏。"
    advice["break"] = "下次做完一段任务时，可以选一项短活动，留意做完后的感受。"
    if counts["water_count"]:
        advice["water"] = "可以把喝水确认放在一个容易记住的时机，比如写完一段或回到座位时。"
    return "\n".join(lines), praise, advice


def model_input(facts, praise, advice):
    def choice(items):
        return " | ".join(json.dumps(key) for key in items)

    # Bounded choices keep times, health interpretations and actions grounded.
    grammar = ('root ::= praise " " advice\n'
               f'praise ::= {choice(praise)}\n'
               f'advice ::= {choice(advice)}')
    context = json.dumps({"观察记录": facts, "鼓励候选": praise, "建议候选": advice}, ensure_ascii=False)
    prompt = ("<|im_start|>system\n你是坐伴的学习间歇助手。根据观察记录，选择最有依据的一句鼓励和一条具体建议。"
              "优先选择具体证据和针对观察的建议。只返回两个候选编号，中间用空格。"
              "<|im_end|>\n<|im_start|>user\n" + context +
              "<|im_end|>\n<|im_start|>assistant\n<think>\n\n</think>\n\n")
    return prompt, grammar


def review_response(output, review):
    facts, praise, advice = review
    selection = output.strip().removesuffix("[end of text]").split()
    if len(selection) != 2 or selection[0] not in praise or selection[1] not in advice:
        raise ValueError("Invalid model selection")
    return "\n".join((facts, "", praise[selection[0]], advice[selection[1]]))

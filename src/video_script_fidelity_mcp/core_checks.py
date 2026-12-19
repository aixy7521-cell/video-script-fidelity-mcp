"""Deterministic text checks. No filesystem access or media inference."""

import re
from collections import Counter
from typing import Any

ARTIFACT = re.compile(
    r"(?P<separator>^\s*(?:-{3,}|\*{3,})\s*$)"
    r"|(?P<heading>^\s*#{1,6}\s*(?:核验|报告|校对|处理报告|检查报告|核对报告).*$)"
    r"|(?P<label>[\[【]\s*(?:(?:来源(?:文件名?)?|模型名?|批次号?|校对状态)\s*[:：=]"
    r"|batch[_-]?\d+)[^\]】\n]*[\]】])"
    r"|(?P<note>[（(]\s*(?:(?:注\s*[:：]|ASR\s*转写|校对(?:说明|状态)\s*[:：])[^()（）]*"
    r"|(?:已校对|校对完成|校对完毕|已核对?|待校对|未校对|校对中)\s*)[）)])"
    r"|(?P<timestamp>[\[(（]\d{1,2}:\d{2}(?::\d{2})?(?:[,.]\d+)?[\])）]"
    r"|(?<!\d)\d{2}:\d{2}:\d{2}[,.]\d{3}(?!\d))",
    re.I,
)
MIND = re.compile(
    r"心里暗自|心中|(?P<knew>(?:[她他]\s*其实|其实(?:\s*[她他])?)\s*早就知道)"
    r"|眼中闪过(?:一丝)?算计|暗自|心想|内心|心里(?:想|知道|明白)"
)
VOICE = re.compile(
    r"[（(【\[]\s*(?:旁白|画外音|VO|OS)[^）)】\]]*[）)】\]]"
    r"|^\s*(?:(?:旁白|画外音)(?=\s|[:：]|$)|(?:VO|OS)(?=\s|[:：]|$|[一-龥]))",
    re.I,
)
STANDARD = re.compile(r"^[^△【（(：:\s][^（(：:）)\n]*（(?P<voice>OS|VO)）：\s*\S")
ALLOWED = {
    "[听不清]",
    "[画面遮挡]",
    "[字幕模糊]",
    "[无字幕]",
    "[画外音待核]",
    "[待确认]",
    "[不确定]",
}
UNCERTAIN = re.compile(
    r"[?？]|不清|不明|不确定|不详|无法|待核|待确认|待定|待查|未确认|未辨|难辨|听不到|听不懂|看不到|看不见|看不出|听不出|存疑|疑似|模糊|遮挡|无字幕|辨认|未知|缺失|猜测"
)
CARD = re.compile(r"^【(?:字幕|屏幕文字|音效)")
SCENE = re.compile(
    r"^(?:第[\d一二三四五六七八九十百]+[场集幕]|场次|场景|镜头\s*\d|"
    r"\d+\s*[-.－]\s*\d+|(?:INT|EXT)\.)",
    re.I,
)
DIALOGUE = re.compile(r"^[^\d\s△【#\[（(:：][^:：\n]*[:：]\s*\S")


def _clean_line(line):
    """Return visible text and original matches, preserving unrelated spaces."""
    # Preserve literal screen text even if it displays a time or a note.
    cards = iter(re.finditer(r"【(?:字幕|屏幕文字|音效)：[^】]*】", line))
    card = next(cards, None)
    matches = []
    for match in ARTIFACT.finditer(line):
        while card and card.end() <= match.start():
            card = next(cards, None)
        if card is None or match.end() <= card.start():
            matches.append(match)
    if not matches:
        return line, matches
    result = ""
    start = 0
    for match in matches:
        result += line[start : match.start()]
        start = match.end()
        if not result or result[-1].isspace():
            while start < len(line) and line[start].isspace():
                start += 1
    result += line[start:]
    return result.strip(), matches


def check_script_fidelity(script_text: str) -> dict:
    """检查文本中的主观推断、声音标记、不确定标记、字卡和工程信息。"""
    issues = []
    for number, raw in enumerate(script_text.splitlines(), 1):

        def report(rule, snippet, message):
            issues.append(
                dict(
                    line=number,
                    rule_id=rule,
                    severity="error",
                    snippet=snippet,
                    message=message,
                )
            )

        line, artifacts = _clean_line(raw)
        for match in artifacts:
            report("§四", match.group(), "请将工程信息移至外置核验日志。")
        line = line.strip()
        standard = STANDARD.match(line)
        if not standard or standard["voice"] != "OS":
            for match in MIND.finditer(line):
                if match.lastgroup == "knew" and _is_dialogue(line):
                    continue
                report("R1", match.group(), "请核对可见动作或原声，避免推断心理。")
        for match in VOICE.finditer(line):
            if match.group() in ALLOWED:
                continue
            if standard and match.start() == standard.start("voice") - 1:
                continue
            report(
                "§二", match.group(), "请使用角色名（VO）：台词或角色名（OS）：台词。"
            )
        for match in re.finditer(r"\[[^\[\]]*\]", line):
            if match.group() not in ALLOWED and UNCERTAIN.search(match.group()):
                report("R5", match.group(), "请按原片情况选择白名单标记。")
        if CARD.match(line) and not re.fullmatch(
            r"【(?:字幕|屏幕文字|音效)：\s*\S.*】", line
        ):
            report("§三", line, "请使用【类别：原文】。")
    return dict(
        passed=not issues,
        summary=dict(
            total=len(issues), by_rule=dict(Counter(i["rule_id"] for i in issues))
        ),
        violations=issues,
    )


def _is_dialogue(line):
    return bool(DIALOGUE.match(line) and not SCENE.match(line))


def _dialogue(text):
    for raw in text.splitlines():
        line = _clean_line(raw)[0].strip()
        if _is_dialogue(line):
            yield line


def _unmatched(lines, other):
    remaining = Counter(other)
    result = []
    for line in lines:
        if remaining[line]:
            remaining[line] -= 1
        else:
            result.append(line)
    return result


def compute_dialogue_line_diff(before_text: str, after_text: str) -> dict:
    """对白行指角色名：台词（含 VO/OS、半角冒号），排除 △ 动作、字卡、场次标题和空行。
    忽略明确的工程信息与首尾空白，按重复次数匹配，改写计为删除和新增各一行。
    """
    before, after = list(_dialogue(before_text)), list(_dialogue(after_text))
    removed = _unmatched(before, after)
    return dict(
        before_count=len(before),
        after_count=len(after),
        removed_lines=removed,
        added_lines=_unmatched(after, before),
        diff=len(removed),
        net_diff=len(after) - len(before),
        passed=not removed,
    )


def _without_prefix(body, matches):
    """Skip only consecutive metadata before the first visible character."""
    start = 0
    for match in matches:
        if body[start : match.start()].strip():
            break
        start = match.end()
    return body[start:].strip()


def strip_engineering_artifacts(script_text: str) -> dict:
    """从内存副本剥离工程信息，逐行核验原对白，角色名之后的删改须人工复核。"""
    output, removed = [], []
    diff = 0
    for number, raw in enumerate(script_text.splitlines(keepends=True), 1):
        body = raw.rstrip("\r\n")
        line, matches = _clean_line(body)
        original = _without_prefix(body, matches)
        if _is_dialogue(original) and original != line.strip():
            diff += 1
        removed.extend(
            dict(line=number, kind=m.lastgroup, text=m.group()) for m in matches
        )
        if line or not matches:
            output.append(line + raw[len(body) :])
    cleaned = "".join(output)
    return dict(
        cleaned_text=cleaned,
        removed_items=removed,
        dialogue_line_diff=diff,
        requires_manual_review=diff != 0,
    )


def _batch_errors(episodes, max_batch_size, expected_episodes):
    errors = []

    def reject(field, value, message, index=None):
        errors.append(
            dict(index=index, field=field, value_type=type(value).__name__, message=message)
        )

    if not isinstance(episodes, list):
        reject("episodes", episodes, "必须是列表。")
    else:
        for index, item in enumerate(episodes, 1):
            if not isinstance(item, dict):
                reject("episodes", item, "每项必须是对象。", index)
                continue
            for field in ("episode", "file_ep", "subtitle_ep"):
                value = item.get(field)
                if value is not None and type(value) is not int:
                    reject(field, value, "必须是整数或空值。", index)
            if "continuity_break" in item and type(item["continuity_break"]) is not bool:
                reject("continuity_break", item["continuity_break"], "必须是布尔值。", index)

    if type(max_batch_size) is not int or max_batch_size <= 0:
        reject("max_batch_size", max_batch_size, "必须是正整数。")
    if expected_episodes is not None:
        if not isinstance(expected_episodes, list):
            reject("expected_episodes", expected_episodes, "必须是整数列表。")
        else:
            for index, value in enumerate(expected_episodes, 1):
                if type(value) is not int:
                    reject("expected_episodes", value, "每项必须是整数。", index)
    return errors


def check_batch_gate(
    episodes: Any,
    max_batch_size: Any = 5,
    expected_episodes: Any = None,
) -> dict:
    """校验 episodes 对象列表、正整数上限和可选预期集号列表，再检查超限、冲突、重复和缺集。"""
    errors = _batch_errors(episodes, max_batch_size, expected_episodes)
    if errors:
        return dict(status="INVALID_INPUT", errors=errors)
    if len(episodes) > max_batch_size:
        return dict(
            status="STOP_BATCH_LIMIT_EXCEEDED", message="请拆分批次后重新提交。"
        )
    conflicts = []
    detected = set()
    duplicates = set()
    for index, item in enumerate(episodes, 1):
        file_ep, subtitle_ep = item.get("file_ep"), item.get("subtitle_ep")
        gap = item.get("continuity_break", False)
        if gap or (None not in (file_ep, subtitle_ep) and file_ep != subtitle_ep):
            conflicts.append(
                dict(
                    index=index,
                    file=item.get("file"),
                    file_ep=file_ep,
                    subtitle_ep=subtitle_ep,
                    continuity_break=gap,
                )
            )
        episode = item.get("episode")
        if episode is not None:
            if episode in detected:
                duplicates.add(episode)
            detected.add(episode)
    if conflicts or duplicates:
        result = dict(status="STOP_FOR_APPROVAL", conflicts=conflicts)
        message = "暂停并等待人工确认后再决定继续、重跑或跳过。"
        if duplicates:
            result["duplicate_episodes"] = sorted(duplicates)
            message = "实际检测集号重复。" + message
        result["message"] = message
        return result
    expected = expected_episodes
    if expected is None:
        expected = range(min(detected), max(detected) + 1) if detected else ()
    missing = sorted(set(expected) - detected)
    if missing:
        return dict(
            status="PASS_WITH_MISSING_BLANKS",
            missing_episodes=missing,
            message="缺集须留空并在外置清单中注明。",
        )
    return dict(status="PASS")

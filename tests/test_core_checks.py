import json
from pathlib import Path

import pytest

from video_script_fidelity_mcp.core_checks import (
    check_batch_gate,
    check_script_fidelity,
    compute_dialogue_line_diff,
    strip_engineering_artifacts,
)

EXAMPLES = Path(__file__).resolve().parents[1] / "examples"


def assert_rule(line, rule):
    result = check_script_fidelity("△ 开门。\n" + line)
    assert not result["passed"]
    assert result["summary"]["by_rule"][rule] >= 1
    hit = next(v for v in result["violations"] if v["rule_id"] == rule)
    assert hit["line"] == 2 and hit["snippet"] in line
    assert hit["severity"] and hit["message"]


@pytest.mark.parametrize(
    "phrase",
    [
        "心里暗自发誓",
        "心中不安",
        "其实她早就知道",
        "她其实早就知道真相",
        "他其实早就知道",
        "其实他早就知道",
        "其实 她 早就知道",
        "他 其实 早就知道",
        "其实早就知道",
        "眼中闪过一丝算计",
        "暗自",
        "心想",
        "内心",
    ],
)
def test_r1(phrase):
    assert_rule("△ " + phrase, "R1")
    assert check_script_fidelity("店员（OS）：" + phrase)["passed"]


def test_r2_r3_r6_observable_text_requires_media_review():
    text = "黑衣男子：请进。\n△ 黑衣男子手持纸袋站在门外。\n△ 画面定格。"
    assert check_script_fidelity(text)["passed"]
    assert strip_engineering_artifacts(text)["cleaned_text"] == text
    assert check_script_fidelity("△ 黑衣男子抬手。")["passed"]


@pytest.mark.parametrize(
    "prefix",
    [
        "（旁白）",
        "（画外音，ASR不确定）",
        "店员(VO)",
        "店员(OS)",
        "VO",
        "OS",
        "旁白",
        "画外音",
        "【旁白】",
        "（OS）",
        "（VO）店员",
        "店员（vo）",
        "店员（VO）:",
    ],
)
def test_voice(prefix):
    assert_rule(prefix + ("请进。" if prefix.endswith(":") else "：请进。"), "§二")


@pytest.mark.parametrize(
    "mark", ["听不清?", "？", "无法辨认", "待核", "不确定内容", "？？？"]
)
def test_r5(mark):
    assert_rule("店员：[" + mark + "]", "R5")


def test_clean_script():
    text = """【字幕：三天后】
【屏幕文字：营业中】
【音效：门铃响】
未知男声（VO）：有人吗？[画外音待核]
店员（OS）：我心想，该关门了。
店员：[听不清][画面遮挡][字幕模糊][无字幕][待确认][不确定]
△ 门开了。"""
    assert check_script_fidelity(text)["passed"]
    assert strip_engineering_artifacts(text)["cleaned_text"] == text


@pytest.mark.parametrize(
    "line", ["【字幕】三天后", "【屏幕文字:营业中】", "【音效：】"]
)
def test_card(line):
    assert_rule(line, "§三")


@pytest.mark.parametrize(
    "artifact",
    [
        "[来源: ep01.mp4 | batch_01]",
        "[模型：示例]",
        "[批次: 2]",
        "[校对状态：完成]",
        "[00:12]",
        "(01:05)",
        "00:00:12,345",
        "（注：已校对）",
        "（ASR转写）",
        "---",
        "***",
        "### 核验说明",
        "## 报告摘要",
    ],
)
def test_metadata(artifact):
    assert_rule(artifact, "§四")
    result = strip_engineering_artifacts(artifact + "\r\n店员：好。\r\n")
    assert result["cleaned_text"] == "店员：好。\r\n"
    assert result["removed_items"][0]["text"] == artifact
    assert not result["requires_manual_review"]


def test_protect_dialogue():
    text = "## 第一场\n店员：现在是 01:05（停顿）  真的---走吗？\n【屏幕文字：报告】"
    assert check_script_fidelity(text)["passed"]
    assert strip_engineering_artifacts(text)["cleaned_text"] == text


def test_r4_diff():
    before = "△ 店员：抬头\n【字幕：三天后】\n第一场：门外\n场景：门外\n\n店员：好\n店员：好\n门外人（VO）:走"
    after = "店员：好\n店员：好的\n门外人（VO）:走"
    assert compute_dialogue_line_diff(before, after) == dict(
        before_count=3,
        after_count=3,
        removed_lines=["店员：好"],
        added_lines=["店员：好的"],
        diff=1,
        net_diff=0,
        passed=False,
    )
    assert compute_dialogue_line_diff("", after)["passed"]


def test_r4_inline():
    raw = "[来源：片段] 店员：好， [00:12] 好。（注：已核）"
    cleaned = strip_engineering_artifacts(raw)
    assert cleaned["cleaned_text"] == "店员：好， 好。"
    assert cleaned["dialogue_line_diff"] == 1
    assert cleaned["requires_manual_review"]
    assert compute_dialogue_line_diff(raw, cleaned["cleaned_text"])["diff"] == 0
    assert compute_dialogue_line_diff(raw, "")["diff"] == 1


@pytest.mark.parametrize(
    "raw, expected",
    [
        ("店员：现在是（01:05）", "店员：现在是"),
        ("店员：[00:12]", "店员："),
        ("[来源：片段] 店员:（注：已核）", "店员:"),
        ("门外人（VO）：还开门吗？（注：已校对）", "门外人（VO）：还开门吗？"),
    ],
)
def test_strip_counts_changed_dialogue_per_line(raw, expected):
    result = strip_engineering_artifacts((raw + "\r\n") * 2)
    assert result["cleaned_text"] == (expected + "\r\n") * 2
    assert result["dialogue_line_diff"] == 2
    assert result["requires_manual_review"] is True


def test_strip_detects_entire_dialogue_loss(monkeypatch):
    from video_script_fidelity_mcp import core_checks

    monkeypatch.setattr(core_checks, "_clean_line", lambda line: ("", []))
    result = strip_engineering_artifacts("店员：请进。")
    assert result["cleaned_text"] == ""
    assert result["dialogue_line_diff"] == 1
    assert result["requires_manual_review"] is True


@pytest.mark.parametrize(
    "prefix, dialogue",
    [
        ("[00:12] ", "店员：请进。"),
        ("[来源：片段] ", "店员：好"),
        ("(01:05) ", "店员（OS）：我心想…"),
        ("  （注：已核） [来源：片段][00:12] ", "店员：好  好"),
    ],
)
def test_strip_prefix_only(prefix, dialogue):
    result = strip_engineering_artifacts(prefix + dialogue)
    assert result["cleaned_text"] == dialogue
    assert result["dialogue_line_diff"] == 0
    assert result["requires_manual_review"] is False


@pytest.mark.parametrize(
    "note", ["（校对完成）", "（已校对）", "(校对完毕)", "（已核）", "（待校对）"]
)
def test_proofreading_notes(note):
    assert_rule(note, "§四")
    assert strip_engineering_artifacts(note)["cleaned_text"] == ""
    result = strip_engineering_artifacts("店员：好" + note)
    assert result["cleaned_text"] == "店员：好"
    assert result["dialogue_line_diff"] == 1
    assert result["requires_manual_review"] is True


def test_keep_parenthetical_dialogue_and_screen_text():
    text = "店员：（停顿）（笑）（已核实情况）\n【字幕：（校对完成）】"
    assert check_script_fidelity(text)["passed"]
    assert strip_engineering_artifacts(text)["cleaned_text"] == text


def test_examples():
    cleaned = strip_engineering_artifacts(
        (EXAMPLES / "dirty_draft.md").read_text(encoding="utf8")
    )
    assert cleaned["cleaned_text"] == (EXAMPLES / "cleaned_draft.md").read_text(
        encoding="utf8"
    )
    for case in json.loads(
        (EXAMPLES / "batch_gate_examples.json").read_text(encoding="utf8")
    ):
        assert check_batch_gate(**case["input"]) == case["output"]


def test_limit_and_empty():
    episodes = [dict(episode=i, file_ep=i) for i in range(1, 6)]
    assert (
        check_batch_gate([])["status"] == check_batch_gate(episodes)["status"] == "PASS"
    )
    episodes.append(dict(episode=6, file_ep=6, subtitle_ep=7))
    assert check_batch_gate(episodes)["status"] == "STOP_BATCH_LIMIT_EXCEEDED"
    assert check_batch_gate(episodes, 6)["status"] == "STOP_FOR_APPROVAL"


def test_conflict_before_missing():
    items = [
        dict(episode=1, file_ep=1, continuity_break=True),
        dict(episode=3, file_ep=3, subtitle_ep=2, file="ep03.mp4"),
    ]
    result = check_batch_gate(items)
    assert result["status"] == "STOP_FOR_APPROVAL"
    first, second = result["conflicts"]
    assert first["continuity_break"] and second["file"] == "ep03.mp4"
    assert (second["file_ep"], second["subtitle_ep"]) == (3, 2)


def test_missing():
    items = [dict(episode=1), dict(file_ep=2), dict(episode=None), dict(episode=4)]
    assert check_batch_gate(items)["missing_episodes"] == [2, 3]
    result = check_batch_gate([], expected_episodes=[2, 1])
    assert result["status"] == "PASS_WITH_MISSING_BLANKS"
    assert result["missing_episodes"] == [1, 2]


def test_literal_screen_text():
    text = "【屏幕文字：[00:12]（注：提前到场）】"
    assert check_script_fidelity(text)["passed"]
    assert strip_engineering_artifacts("[01:00] " + text)["cleaned_text"] == text


@pytest.mark.parametrize(
    "line",
    [
        "店员：其实我早就想走了",
        "△ 她其实早就站在门口",
        "店员：他早就知道了",
        "店员：其实他早就知道了",
        "店员：她其实早就知道真相",
    ],
)
def test_r1_observable_action_and_dialogue(line):
    assert check_script_fidelity(line)["passed"]


def test_duplicate_priority():
    items = [{"episode": n} for n in [3, 1, 3, 1, 3]]
    assert check_batch_gate(items, 4)["status"] == "STOP_BATCH_LIMIT_EXCEEDED"
    items[0].update(file_ep=1, subtitle_ep=2)
    items[1]["continuity_break"] = True
    result = check_batch_gate(items)
    assert result["status"] == "STOP_FOR_APPROVAL"
    assert result["duplicate_episodes"] == [1, 3]
    assert "重复" in result["message"]
    assert [c["index"] for c in result["conflicts"]] == [1, 2]
    assert "missing_episodes" not in result


def test_only_actual_episode_counts():
    items = [dict(episode=None, subtitle_ep=None, file_ep=1), dict(file_ep=1)]
    assert check_batch_gate(items) == {"status": "PASS"}


def test_antigravity_configuration():
    readme = (EXAMPLES.parent / "README.md").read_text(encoding="utf8")
    assert "| Antigravity（反重力） |" in readme


def test_duplicate_episodes():
    result = check_batch_gate([{"episode": n} for n in [1, 1, 2]])
    assert result["status"] == "STOP_FOR_APPROVAL"
    assert result["duplicate_episodes"] == [1]
    assert "重复" in result["message"]

"""`quiz_generator.lint` のテスト。"""

import pytest
from quiz_generator.lint import (
    answer_core,
    answer_parts,
    answer_reading,
    is_lint_target,
    lint_item,
    strip_furigana,
)

SETTINGS = {"limits": {"question_length_soft_max": 120, "question_length_hard_max": 160}}


def codes(item: dict, level: str | None = None) -> set[str]:
    """指摘コードの集合を返す（`level` を渡すとその重さだけ）。"""
    found = lint_item(item, 1, SETTINGS, "batch001")
    return {f.code for f in found if level is None or f.level == level}


def test_clean_question_has_no_finding() -> None:
    """読点の種類を問わず、問題のない文には何も出さない。"""
    for comma in ("、", "，"):
        q = f"『坊っちゃん』などの作品で知られる{comma}明治時代の小説家は誰でしょう？"
        assert codes({"question": q, "answer": "夏目漱石（なつめ・そうせき）"}) == set()


def test_strip_furigana() -> None:
    assert strip_furigana("芥川（あくたがわ）と上海（シャンハイ）とα（アルファ）線") == "芥川と上海とα線"
    assert strip_furigana("東京（1868年に改称）") == "東京（1868年に改称）"


def test_answer_core_and_parts() -> None:
    assert answer_core("『雪国（ゆきぐに）』") == "雪国"
    assert "レオナルド" in answer_parts("レオナルド・ダ・ヴィンチ")


def test_answer_reading() -> None:
    assert answer_reading("夏目漱石（なつめ・そうせき）") == "なつめそうせき"
    assert answer_reading("春の海（はるのうみ）") == "はるのうみ"
    assert answer_reading("春（はる）の海（うみ）") == "はるのうみ"
    assert answer_reading("春（はる）の海") is None
    assert answer_reading("春の海") is None


def test_sentence_form() -> None:
    assert "L01" in codes({"question": "Aは山である。Bは何でしょう？", "answer": "X"}, "error")
    assert "L01" in codes({"question": "Aは何", "answer": "X"}, "error")
    assert "L01" in codes({"question": "Aは何ですか？", "answer": "X"}, "warn")
    assert "L01" in codes({"question": "Aは誰？Bは何でしょう？", "answer": "X"}, "error")
    title = "小説『何処へ？。』を書いたのは誰でしょう？"
    assert "L01" not in codes({"question": title, "answer": "X"})


def test_length_levels() -> None:
    tail = "は何でしょう？"
    assert "L02" in codes({"question": "あ" * 120 + tail, "answer": "X"}, "info")
    assert "L02" in codes({"question": "あ" * 160 + tail, "answer": "X"}, "warn")


def test_answer_leak() -> None:
    leak = {"question": "雪国という小説を書いたのは誰でしょう？", "answer": "『雪国（ゆきぐに）』"}
    assert "L03" in codes(leak, "error")
    reading = {"question": "ゆきぐにと読む小説は何でしょう？", "answer": "『雪国（ゆきぐに）』"}
    assert "L03" in codes(reading, "error")
    part = {"question": "レオナルドの名を持つ画家は誰でしょう？", "answer": "レオナルド・ダ・ヴィンチ"}
    assert "L03" in codes(part, "warn")
    inside_ruby = {"question": "上海（シャンハイ）は何でしょう？", "answer": "シャンハイ"}
    assert "L03" in codes(inside_ruby, "error")


def test_head_noun_is_not_a_leak() -> None:
    item = {"question": "ヨーロッパを東西に走る山脈はどこでしょう？", "answer": "アルプス山脈"}
    assert "L03" not in codes(item)


def test_ok_alternative_in_question_is_warn() -> None:
    item = {
        "question": "江戸とも呼ばれた日本の首都はどこでしょう？",
        "answer": "東京",
        "criteria": {"ok": ["江戸"]},
    }
    assert "L03" in codes(item, "warn")


@pytest.mark.parametrize("crit", [["ok"], {"ok": "X"}, {"maybe": []}])
def test_malformed_criteria(crit: object) -> None:
    item = {"question": "Aは何でしょう？", "answer": "X", "criteria": crit}
    assert "L04" in codes(item, "error")


def test_spell_none() -> None:
    assert "L04" in codes({"question": "Aは何でしょう？", "answer": "X", "spell": "なし"})


def test_is_lint_target() -> None:
    assert is_lint_target({"meta": {"status": "accepted"}})
    assert not is_lint_target({"meta": {"status": "rejected"}})
    assert not is_lint_target({"comments": ["【削除】易しすぎる"]})

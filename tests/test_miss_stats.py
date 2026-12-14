"""`quiz_generator.miss_stats` のテスト。"""

from pathlib import Path

from quiz_generator.miss_stats import format_table, summarize


def test_summarize_counts_causes_stages_and_lint() -> None:
    """原因・工程・検査項目・lint で拾えた件数を数え、未知の原因は unknown に寄せる。"""
    doc = {
        "batch": "batch001",
        "items": [
            {
                "cause": "missed_rule",
                "stage": "quiz-style-reviewer",
                "check_item": "検査項目 1",
                "lint": "L03",
            },
            {
                "cause": "overcorrection",
                "stage": "quiz-style-reviewer",
                "check_item": "検査項目 3",
                "auditor": "kept",
            },
            {"cause": "new_preference"},
            {"cause": "typo"},
        ],
    }
    res = summarize(doc, Path("state/miss-batch001.yaml"))
    assert res.total == 4
    assert res.causes["missed_rule"] == 1
    assert res.causes["unknown"] == 1
    assert res.stages["quiz-style-reviewer"] == 2
    assert res.lint_catchable == 1
    assert len(res.problems) == 1
    assert res.auditor["kept"] == 1
    table = format_table([res])
    assert "| batch001 | 4 | 1 | 1 | 1 | 0 | 0 | 1 | 1 |" in table
    assert "kept: 1" in table

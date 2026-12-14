"""レビュー注記（`【削除】` / `【レビュー】`）とタグ・クリップ照合のテスト。"""

import unicodedata

import pytest
from quiz_generator.clip_index import AmbiguousClipError, find_clip_entry
from quiz_generator.common import extract_drop_reason, is_dropped
from quiz_generator.export_yaml import to_schema, validate_source_clip
from quiz_generator.learnings import condense
from quiz_generator.review_diff import pair_items
from quiz_generator.selection import allocate_quota, select


def test_drop_note() -> None:
    item = {"question": "q", "answer": "a", "comments": ["【削除】易しすぎる"]}
    assert is_dropped(item)
    assert extract_drop_reason(item) == "易しすぎる"
    base = [{"question": "q", "answer": "a"}]
    assert pair_items(base, [item]) == [(0, 0, "removed")]


def test_internal_notes_are_not_exported() -> None:
    item = {"question": "q", "answer": "a", "comments": ["【レビュー】語順", "補足"]}
    assert to_schema(item, include_sources=False)["comments"] == ["補足"]


def test_find_clip_entry_is_tolerant_but_not_ambiguous() -> None:
    nfd = {"path": unicodedata.normalize("NFD", "ガラス - Wikipedia.md")}  # 濁点が分解された NFD のファイル名
    index = {"clips": [nfd, {"path": "鉄器 - A.md"}, {"path": "鉄器 - B.md"}]}
    assert find_clip_entry(index, "ガラス - Wikipedia.md") is nfd
    assert find_clip_entry(index, "ガラス.md") is nfd
    with pytest.raises(AmbiguousClipError):
        find_clip_entry(index, "鉄器.md")
    missing = {"meta": {"source_clip": "木器.md"}}
    assert validate_source_clip(missing, "x", index)


def test_condense_keeps_only_generation_fields() -> None:
    body = "### R-0001 | style | 見出し\n- Before: 旧\n- 適用条件: 常に\n- 理由: 略\n- 検査担当: quiz-writer"
    assert condense(body) == "### R-0001 | style | 見出し\n- 適用条件: 常に\n- 検査担当: quiz-writer"


def test_select_respects_stock() -> None:
    assert allocate_quota({"A": 50, "B": 50}, {"A": 1, "B": 9}, 4) == {"A": 1, "B": 3}
    items = [{"question": f"問{i}", "answer": f"答{i}", "tags": ["A"]} for i in range(5)]
    assert len(set(select(items, 3, {"A": 100}))) == 3

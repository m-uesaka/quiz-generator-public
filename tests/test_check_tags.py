"""`scripts/check_tags.py` の書き換えのテスト。"""

from pathlib import Path

import check_tags
import pytest
import yaml
from check_tags import find_tag_lists, normalize_subtags, quote_tag, rewrite_tags

TABLE = ({"その他"}, {"物理・化学": ["物理", "化学"]}, {"生物学": "生物"})


def normalize(text: str) -> str:
    """最初の `tags` のサブタグを正規化した全文を返す。"""
    tags = find_tag_lists(text)[0]
    groups = normalize_subtags(tags.values[0], tags.values[1:], TABLE)
    return rewrite_tags(text, tags, [[tags.values[0]], *groups])


@pytest.mark.parametrize("newline", ["", "\n"])
def test_block_style(newline: str) -> None:
    text = "- tags:\n    - 自然科学\n    - 物理・化学\n    - 生物学 # 注\n    - その他" + newline
    expected = "- tags:\n    - 自然科学\n    - 物理\n    - 化学\n    - 生物 # 注" + newline
    assert normalize(text) == expected


def test_flow_style() -> None:
    text = "items:\n  - tags: [自然科学, 物理・化学, その他]\n    comments: [a]\n"
    assert normalize(text) == "items:\n  - tags: [自然科学, 物理, 化学]\n    comments: [a]\n"


@pytest.mark.parametrize("text", ["tags:\n  - 自然科学\n  - '量子: 情報'\n  - \"1\"\n  - 生物学\n", "tags: [自然科学, '量子: 情報', \"1\", 生物学]\n"])
def test_unchanged_tags_keep_value_and_type(text: str) -> None:
    out = normalize(text)
    assert "'量子: 情報'" in out
    assert yaml.safe_load(out)["tags"] == ["自然科学", "量子: 情報", "1", "生物"]


@pytest.mark.parametrize("value", ["a: b", "1", "true", "a, b", "#x", "it's", "歴史", "a]"])
def test_quote_tag_round_trips(value: str) -> None:
    assert yaml.safe_load(f"- {quote_tag(value)}") == [value]
    assert yaml.safe_load(f"[{quote_tag(value)}]") == [value]


@pytest.mark.parametrize(
    "text", ["tags:\n  - 科学", "tags:\n  - 科学\n", "tags: [科学]\n", "tags:\n  - '科学'\n"]
)
def test_fix_command(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, text: str) -> None:
    path = tmp_path / "work" / "a.yaml"
    path.parent.mkdir()
    path.write_text(text, encoding="utf-8")
    monkeypatch.setattr(check_tags, "ROOT", tmp_path)
    monkeypatch.setattr(check_tags, "load_vocabulary", lambda: (["自然科学"], {"科学": "自然科学"}))
    check_tags.fix_tags(target="work", dry_run=False)
    out = path.read_text(encoding="utf-8")
    assert yaml.safe_load(out) == {"tags": ["自然科学", "科学"]}
    assert out.endswith("\n") == text.endswith("\n")
    check_tags.check_tags(target="work")

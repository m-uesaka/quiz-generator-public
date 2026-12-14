"""出題セットの選択・差し替えと、エクスポートの CLI のテスト。"""

from pathlib import Path

import export_yaml
import pytest
import select_questions
import yaml
from quiz_generator.clip_index import AmbiguousClipError, find_clip_entry
from quiz_generator.selection import load_confirmed
from typer.testing import CliRunner

RUNNER = CliRunner()


def item(answer: str, genre: str = "文学", **extra: object) -> dict:
    """テスト用の1問を作る。"""
    return {"question": f"{answer}の問題は何でしょう？", "answer": answer, "tags": [genre], **extra}


def write(path: Path, data: object) -> Path:
    """YAML を書き出す。"""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(yaml.safe_dump(data, allow_unicode=True), encoding="utf-8")
    return path


def test_load_confirmed_ignores_unreviewed(tmp_path: Path) -> None:
    write(tmp_path / "output" / "all.yaml", [item("未レビュー")])
    write(tmp_path / "work" / "batch003.yaml", {"items": [item("草稿")]})
    write(tmp_path / "archive" / "batch001.yaml", [item("確定A")])
    write(tmp_path / "reviewed" / "batch001.yaml", [item("確定Aの旧版")])
    dropped = item("削除", comments=["【削除】易しすぎる"])
    write(tmp_path / "reviewed" / "batch002.yaml", [item("確定B"), item("確定A"), dropped])
    assert [i["answer"] for i in load_confirmed(tmp_path)] == ["確定A", "確定B"]


@pytest.fixture
def pool(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> tuple[Path, Path]:
    """文学3問・地理2問の候補と、そこから2問を選んだファイル。"""
    items = [item("甲"), item("乙"), item("丙"), item("丁", "地理"), item("戊", "地理")]
    monkeypatch.setattr(select_questions, "load_targets", lambda: {"文学": 50.0, "地理": 50.0})
    return write(tmp_path / "pool.yaml", items), write(tmp_path / "set.yaml", [items[0], items[3]])


def swap(pool: tuple[Path, Path], *args: str) -> tuple[int, list[str]]:
    """`swap` を実行し、終了コードと実行後の答えの一覧を返す。"""
    result = RUNNER.invoke(select_questions.app, ["swap", str(pool[1]), "-i", str(pool[0]), *args])
    assert result.exception is None or isinstance(result.exception, SystemExit)
    return result.exit_code, [i["answer"] for i in yaml.safe_load(pool[1].read_text())]


def test_swap_with_requires_same_genre_and_not_dropped(pool: tuple[Path, Path]) -> None:
    assert swap(pool, "--drop", "甲", "--with", "戊") == (2, ["甲", "丁"])
    assert swap(pool, "--drop", "甲", "--with", "甲") == (2, ["甲", "丁"])
    assert swap(pool, "--drop", "甲", "--with", "丙") == (0, ["丙", "丁"])


@pytest.mark.parametrize("extra", [[], ["--dry-run"]])
def test_swap_without_candidates_reports_error(pool: tuple[Path, Path], extra: list[str]) -> None:
    items = yaml.safe_load(pool[0].read_text())
    write(pool[0], items[:4])
    assert swap(pool, "--drop", "丁", *extra) == (2, ["甲", "丁"])


def test_export_without_meta_does_not_need_clip_index(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    def fail(_settings: dict) -> dict:
        raise AssertionError("索引を読んではいけない")

    monkeypatch.setattr(export_yaml, "load_index", fail)
    src, out = write(tmp_path / "r.yaml", [item("甲")]), tmp_path / "o.yaml"
    assert RUNNER.invoke(export_yaml.app, [str(src), "-o", str(out)]).exit_code == 0
    with_meta = write(tmp_path / "w.yaml", [item("甲", meta={"source_clip": "a.md"})])
    assert isinstance(RUNNER.invoke(export_yaml.app, [str(with_meta), "-o", str(out)]).exception, AssertionError)


def test_same_stem_or_title_is_ambiguous() -> None:
    index = {"clips": [{"path": "A/鉄器.md", "title": "t"}, {"path": "B/鉄器.md", "title": "t"}]}
    for name in ("鉄器.md", "t"):
        with pytest.raises(AmbiguousClipError):
            find_clip_entry(index, name)
    assert find_clip_entry(index, "B/鉄器.md") is index["clips"][1]

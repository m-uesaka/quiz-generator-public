#!/usr/bin/env python3
# /// script
# requires-python = ">=3.10"
# dependencies = ["pyyaml", "typer"]
# ///
"""ジャンルタグ（`tags` の第1要素）とサブタグ（第2要素以降）を検査・修正する。

統制語彙と表記ゆれの対応表は `config/genre_targets.yaml` に、サブタグの正規化表は
`config/subtag_aliases.yaml` にある。

使い方:
    uv run scripts/check_tags.py check                  # work/ を検査（既定）
    uv run scripts/check_tags.py check --target all     # 全ディレクトリを検査
    uv run scripts/check_tags.py fix --target all       # 表記ゆれを統制語彙へ書き換える
    uv run scripts/check_tags.py fix --target all --dry-run
    uv run scripts/check_tags.py subtags-check --target all # 正規化対象を列挙
    uv run scripts/check_tags.py subtags-fix --target all --dry-run
    uv run scripts/check_tags.py subtags-fix --target all   # 正規化表で書き換え

ブロック形式（`- 値` を並べる）とフロー形式（`tags: [値, 値]`）のどちらも扱う。

`fix` は `tags` の**第1要素だけ**を書き換え、元の値はサブタグとして直後に残す
（情報を落とさないため）。YAML 全体を再整形しないので差分が小さい。

`subtags-fix` は `tags` の**第2要素以降だけ**を書き換える。正規化表の
`drop` → `split` → `aliases` の順に当て、第1タグと同じ語や重複は1つにまとめる。
"""

from __future__ import annotations

import sys
from dataclasses import dataclass
from pathlib import Path

import typer
import yaml

ROOT = Path(__file__).resolve().parent.parent
GENRE_TARGETS = ROOT / "config" / "genre_targets.yaml"
SUBTAG_ALIASES = ROOT / "config" / "subtag_aliases.yaml"

TARGET_DIRS = {
    "work": ["work"],
    "reviewed": ["reviewed"],
    "archive": ["archive"],
    "final": ["reviewed", "archive"],
    "all": ["work", "reviewed", "archive"],
}

app = typer.Typer(add_completion=False, help=__doc__)


def load_vocabulary() -> tuple[list[str], dict[str, str]]:
    """統制語彙と表記ゆれ対応表を `config/genre_targets.yaml` から読む。

    Returns:
        `(統制語彙のリスト, 表記ゆれ→正規名 の辞書)`。

    """
    if not GENRE_TARGETS.exists():
        print(f"{GENRE_TARGETS.relative_to(ROOT)} がありません", file=sys.stderr)
        raise typer.Exit(code=2)
    doc = yaml.safe_load(GENRE_TARGETS.read_text(encoding="utf-8")) or {}
    vocab = [str(v["name"]) for v in (doc.get("vocabulary") or [])]
    aliases = {str(k): str(v) for k, v in (doc.get("aliases") or {}).items()}
    unknown = {v for v in aliases.values() if v not in vocab}
    if unknown:
        print(f"aliases の写し先が語彙にありません: {sorted(unknown)}", file=sys.stderr)
        raise typer.Exit(code=2)
    return vocab, aliases


def iter_files(target: str) -> list[Path]:
    """対象ディレクトリの YAML を列挙する。"""
    if target not in TARGET_DIRS:
        print(f"--target は {'/'.join(TARGET_DIRS)} のいずれか", file=sys.stderr)
        raise typer.Exit(code=2)
    files: list[Path] = []
    for d in TARGET_DIRS[target]:
        files += sorted((ROOT / d).glob("*.yaml"))
    return files


@dataclass
class TagList:
    """1つの `tags` の並びと、ファイル内での位置。

    Attributes:
        line: 第1要素の行番号（1始まり）。
        values: タグの値（引用符・エスケープを YAML として復号したもの）。
        spans: 各タグの、ファイル全体の文字列での `(開始, 終了)` 位置。
        flow: フロー形式（`[a, b]`）なら、並び全体の `(開始, 終了)` 位置。
            ブロック形式なら `None`。

    """

    line: int
    values: list[str]
    spans: list[tuple[int, int]]
    flow: tuple[int, int] | None


def _tags_nodes(node: yaml.Node | None, seen: set[int]) -> list[yaml.SequenceNode]:
    """YAML のノード木から、キーが `tags` のリストを再帰的に集める。"""
    if node is None or id(node) in seen:
        return []
    seen.add(id(node))
    found: list[yaml.SequenceNode] = []
    if isinstance(node, yaml.SequenceNode):
        for child in node.value:
            found += _tags_nodes(child, seen)
    elif isinstance(node, yaml.MappingNode):
        for key, value in node.value:
            if key.value == "tags" and isinstance(value, yaml.SequenceNode):
                if id(value) not in seen:
                    seen.add(id(value))
                    found.append(value)
            else:
                found += _tags_nodes(value, seen)
    return found


def find_tag_lists(text: str) -> list[TagList]:
    """ファイル内の `tags` をすべて、書かれている順に返す。

    空のリストと、文字列や数値以外の要素を含むリストは対象にしない。

    Args:
        text: YAML ファイルの内容。

    Returns:
        `TagList` のリスト。

    """
    out: list[TagList] = []
    for node in _tags_nodes(yaml.compose(text, Loader=yaml.SafeLoader), set()):
        items = node.value
        if not items or not all(isinstance(n, yaml.ScalarNode) for n in items):
            continue
        flow = (node.start_mark.index, node.end_mark.index) if node.flow_style else None
        out.append(
            TagList(
                line=items[0].start_mark.line + 1,
                values=[str(n.value) for n in items],
                spans=[(n.start_mark.index, n.end_mark.index) for n in items],
                flow=flow,
            )
        )
    return sorted(out, key=lambda t: t.spans[0][0])


def quote_tag(value: str) -> str:
    """タグを、ブロック・フローのどちらに置いても同じ文字列に読める形にする。"""
    try:
        if yaml.safe_load(f"[{value}]") == [value]:
            block = yaml.safe_load(f"- {value}")
            if block == [value]:
                return value
    except yaml.YAMLError:
        pass
    return "'" + value.replace("'", "''") + "'"


def rewrite_tags(text: str, tags: TagList, replaced: list[list[str]]) -> str:
    """1つの `tags` を書き換えた全文を返す。

    値が変わらない要素は、引用符も含めて元の表記のまま残す。

    Args:
        text: YAML ファイルの内容。
        tags: 書き換える `tags`。
        replaced: 各要素の置き換え後の値（空なら削除、複数なら直後に追加）。

    Returns:
        書き換え後の全文。

    """
    rendered = [
        [text[start:end]] if new == [old] else [quote_tag(v) for v in new]
        for old, new, (start, end) in zip(
            tags.values, replaced, tags.spans, strict=True
        )
    ]
    if tags.flow:
        start, end = tags.flow
        inner = ", ".join(v for group in rendered for v in group)
        return f"{text[:start]}[{inner}]{text[end:]}"
    # 後ろから直すと位置がずれない
    for group, (start, end) in reversed(list(zip(rendered, tags.spans, strict=True))):
        line_start = text.rfind("\n", 0, start) + 1
        newline = text.find("\n", end)
        line_end = len(text) if newline < 0 else newline
        if not group:
            if newline < 0:  # 末尾改行の無い最終行は、直前の改行ごと消す
                text = text[: max(line_start - 1, 0)]
            else:
                text = text[:line_start] + text[newline + 1 :]
            continue
        prefix = text[line_start:start]
        extra = "".join(f"\n{prefix}{v}" for v in group[1:])
        text = text[:start] + group[0] + text[end:line_end] + extra + text[line_end:]
    return text


def load_subtag_table() -> tuple[set[str], dict[str, list[str]], dict[str, str]]:
    """サブタグの正規化表 `config/subtag_aliases.yaml` を読み、矛盾がないか確かめる。

    Returns:
        `(削除する語の集合, 複合語→分割後の語のリスト, 表記ゆれ→正規形)`。

    """
    if not SUBTAG_ALIASES.exists():
        print(f"{SUBTAG_ALIASES.relative_to(ROOT)} がありません", file=sys.stderr)
        raise typer.Exit(code=2)
    doc = yaml.safe_load(SUBTAG_ALIASES.read_text(encoding="utf-8")) or {}
    drop = {str(v) for v in (doc.get("drop") or [])}
    split = {str(k): [str(x) for x in v] for k, v in (doc.get("split") or {}).items()}
    aliases = {str(k): str(v) for k, v in (doc.get("aliases") or {}).items()}
    problems = [
        f"aliases の連鎖: {k} → {v}" for k, v in aliases.items() if v in aliases
    ]
    problems += [
        f"aliases の写し先が drop にある: {k} → {v}"
        for k, v in aliases.items()
        if v in drop
    ]
    problems += [
        f"split の分割先が drop / aliases にある: {k} → {x}"
        for k, xs in split.items()
        for x in xs
        if x in drop or x in aliases
    ]
    problems += [
        f"groups の {name} に正規化前の語がある: {tag}"
        for name, spec in (doc.get("groups") or {}).items()
        for tag in (spec or {}).get("subtags") or []
        if str(tag) in drop or str(tag) in aliases or str(tag) in split
    ]
    if problems:
        print("\n".join(problems), file=sys.stderr)
        raise typer.Exit(code=2)
    return drop, split, aliases


def normalize_subtags(
    genre: str,
    subtags: list[str],
    table: tuple[set[str], dict[str, list[str]], dict[str, str]],
) -> list[list[str]]:
    """正規化表を当てた結果を、元のサブタグごとのリストで返す。

    drop → split → aliases の順に当て、第1タグと同じ語と重複は除く
    （除いた要素は空リストになる）。
    """
    drop, split, aliases = table
    seen = {genre}
    out: list[list[str]] = []
    for tag in subtags:
        group: list[str] = []
        for part in [] if tag in drop else split.get(tag, [tag]):
            canonical = aliases.get(part, part)
            if canonical not in seen:
                seen.add(canonical)
                group.append(canonical)
        out.append(group)
    return out


@app.command("check")
def check_tags(
    target: str = typer.Option("work", help="work / reviewed / archive / final / all"),
) -> None:
    """第1タグが統制語彙に収まっているか検査する（違反があれば終了コード1）。"""
    vocab, aliases = load_vocabulary()
    violations = 0
    for path in iter_files(target):
        for tags in find_tag_lists(path.read_text(encoding="utf-8")):
            tag = tags.values[0]
            if tag in vocab:
                continue
            violations += 1
            fix = aliases.get(tag)
            hint = f"→ {fix}" if fix else "→ 対応表にありません。語彙から選び直すこと"
            print(f"{path.relative_to(ROOT)}:{tags.line}\t{tag}\t{hint}")
    if violations:
        print(f"\n統制語彙に収まっていない第1タグ: {violations} 件")
        print("`uv run scripts/check_tags.py fix` で対応表にあるものは自動修正できます")
        raise typer.Exit(code=1)
    print(f"OK 第1タグはすべて統制語彙（{len(vocab)} ジャンル）に収まっています")


@app.command("fix")
def fix_tags(
    target: str = typer.Option("work", help="work / reviewed / archive / final / all"),
    dry_run: bool = typer.Option(False, "--dry-run", help="書き換えずに差分だけ表示"),
) -> None:
    """表記ゆれの第1タグを統制語彙へ書き換え、元の値をサブタグとして残す。"""
    vocab, aliases = load_vocabulary()
    changed_files = 0
    changed_items = 0
    for path in iter_files(target):
        text = path.read_text(encoding="utf-8")
        # 後ろから直すと位置がずれない
        edits = 0
        for tags in reversed(find_tag_lists(text)):
            tag, following = tags.values[0], tags.values[1:]
            if tag in vocab:
                continue
            where = f"{path.relative_to(ROOT)}:{tags.line}"
            canonical = aliases.get(tag)
            if not canonical:
                print(
                    f"{where}\t{tag}\t対応表に無いので手で直してください",
                    file=sys.stderr,
                )
                continue
            # 既にサブタグとして同じ語があるなら重複させない
            first = [canonical] if tag in following else [canonical, tag]
            text = rewrite_tags(text, tags, [first, *([v] for v in following)])
            edits += 1
            print(f"{where}\t{tag} → {canonical}（{tag} はサブタグへ）")
        if edits:
            changed_files += 1
            changed_items += edits
            if not dry_run:
                path.write_text(text, encoding="utf-8")
    verb = "書き換えます（--dry-run）" if dry_run else "書き換えました"
    print(f"\n{changed_files} ファイル / {changed_items} 問の第1タグを{verb}")


def plan_subtag_edits(
    text: str,
    table: tuple[set[str], dict[str, list[str]], dict[str, str]],
) -> list[tuple[TagList, list[list[str]]]]:
    """サブタグが変わる `tags` を列挙する。

    Returns:
        `(tags, サブタグごとの置き換え後の値)` のリスト。

    """
    plans = []
    for tags in find_tag_lists(text):
        groups = normalize_subtags(tags.values[0], tags.values[1:], table)
        if groups != [[v] for v in tags.values[1:]]:
            plans.append((tags, groups))
    return plans


def describe(path: Path, tags: TagList, groups: list[list[str]]) -> str:
    """書き換え内容を1行で表す。"""
    after = [v for group in groups for v in group]
    mark = "" if after else "\t※サブタグなしになる"
    return (
        f"{path.relative_to(ROOT)}:{tags.line}\t"
        f"[{', '.join(tags.values[1:])}] → [{', '.join(after)}]{mark}"
    )


@app.command("subtags-check")
def check_subtags(
    target: str = typer.Option("work", help="work / reviewed / archive / final / all"),
) -> None:
    """正規化表で書き換わるサブタグを列挙する（あれば終了コード1）。"""
    table = load_subtag_table()
    total = emptied = 0
    for path in iter_files(target):
        text = path.read_text(encoding="utf-8")
        for tags, groups in plan_subtag_edits(text, table):
            total += 1
            emptied += not any(groups)
            print(describe(path, tags, groups))
    if total:
        print(
            f"\n正規化表で書き換わるサブタグ: {total} 問"
            f"（うちサブタグなしになる: {emptied} 問）"
        )
        print("`uv run scripts/check_tags.py subtags-fix` で書き換えられます")
        raise typer.Exit(code=1)
    print("OK サブタグはすべて正規化表に沿っています")


@app.command("subtags-fix")
def fix_subtags(
    target: str = typer.Option("work", help="work / reviewed / archive / final / all"),
    dry_run: bool = typer.Option(False, "--dry-run", help="書き換えずに差分だけ表示"),
) -> None:
    """サブタグを正規化表で書き換える（第1タグの行は変えない）。"""
    table = load_subtag_table()
    changed_files = changed_items = emptied = 0
    for path in iter_files(target):
        text = path.read_text(encoding="utf-8")
        plans = plan_subtag_edits(text, table)
        # 後ろから直すと位置がずれない
        for tags, groups in reversed(plans):
            text = rewrite_tags(text, tags, [[tags.values[0]], *groups])
            emptied += not any(groups)
            print(describe(path, tags, groups))
        if plans:
            changed_files += 1
            changed_items += len(plans)
            if not dry_run:
                path.write_text(text, encoding="utf-8")
    verb = "書き換えます（--dry-run）" if dry_run else "書き換えました"
    print(
        f"\n{changed_files} ファイル / {changed_items} 問のサブタグを{verb}"
        f"（うちサブタグなしになる: {emptied} 問）"
    )


if __name__ == "__main__":
    app()

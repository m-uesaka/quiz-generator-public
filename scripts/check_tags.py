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

`fix` は `tags:` ブロックの**第1要素の行だけ**を書き換え、元の値はサブタグとして
直後に残す（情報を落とさないため）。YAML 全体を再整形しないので差分が小さい。

`subtags-fix` は `tags:` ブロックの**第2要素以降の行だけ**を書き換える。正規化表の
`drop` → `split` → `aliases` の順に当て、第1タグと同じ語や重複は1つにまとめる。
"""

from __future__ import annotations

import re
import sys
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

TAGS_HEADER = re.compile(r"^(\s*)tags:\s*$")
TAG_ITEM = re.compile(r"^(\s*)-\s+(.*?)\s*$")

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


def tag_blocks(lines: list[str]) -> list[list[int]]:
    """各 `tags:` ブロックの要素の行番号を、ブロックごとに返す。

    要素はヘッダと同じ深さ（`tags:` の直下に `- ` を揃える書き方）でも、より深くても
    よい。最初の要素と同じインデントの `- ` 行が続くあいだを1つのブロックとみなす。

    Args:
        lines: ファイルを行に分割したもの（改行を含まない）。

    Returns:
        ブロックごとの、タグが書かれている行のインデックスのリスト（空のブロックは含めない）。

    """
    blocks: list[list[int]] = []
    for i, line in enumerate(lines):
        header = TAGS_HEADER.match(line)
        if not header:
            continue
        header_indent = len(header.group(1))
        first = TAG_ITEM.match(lines[i + 1]) if i + 1 < len(lines) else None
        if not first or len(first.group(1)) < header_indent:
            continue
        item_indent = len(first.group(1))
        block = [i + 1]
        for j in range(i + 2, len(lines)):
            item = TAG_ITEM.match(lines[j])
            if not item or len(item.group(1)) != item_indent:
                break
            block.append(j)
        blocks.append(block)
    return blocks


def first_tag_lines(lines: list[str]) -> list[int]:
    """各 `tags:` ブロックの第1要素の行番号を返す。

    Args:
        lines: ファイルを行に分割したもの（改行を含まない）。

    Returns:
        第1タグが書かれている行のインデックスのリスト。

    """
    return [block[0] for block in tag_blocks(lines)]


def tag_value(line: str) -> str:
    """`- 値` の行から値を取り出す（前後の引用符は外す）。"""
    return TAG_ITEM.match(line).group(2).strip("'\"")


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
) -> list[str]:
    """正規化表を当てたサブタグを返す（drop → split → aliases の順。重複は除く）。"""
    drop, split, aliases = table
    out: list[str] = []
    for tag in subtags:
        if tag in drop:
            continue
        for part in split.get(tag, [tag]):
            canonical = aliases.get(part, part)
            if canonical != genre and canonical not in out:
                out.append(canonical)
    return out


@app.command("check")
def check_tags(
    target: str = typer.Option("work", help="work / reviewed / archive / final / all"),
) -> None:
    """第1タグが統制語彙に収まっているか検査する（違反があれば終了コード1）。"""
    vocab, aliases = load_vocabulary()
    violations = 0
    for path in iter_files(target):
        lines = path.read_text(encoding="utf-8").splitlines()
        for idx in first_tag_lines(lines):
            tag = TAG_ITEM.match(lines[idx]).group(2).strip("'\"")
            if tag in vocab:
                continue
            violations += 1
            fix = aliases.get(tag)
            hint = f"→ {fix}" if fix else "→ 対応表にありません。語彙から選び直すこと"
            print(f"{path.relative_to(ROOT)}:{idx + 1}\t{tag}\t{hint}")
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
        lines = path.read_text(encoding="utf-8").splitlines(keepends=True)
        bare = [line.rstrip("\n") for line in lines]
        # 後ろから直すと行番号がずれない
        edits = 0
        for block in reversed(tag_blocks(bare)):
            idx = block[0]
            item = TAG_ITEM.match(bare[idx])
            tag = item.group(2).strip("'\"")
            if tag in vocab:
                continue
            canonical = aliases.get(tag)
            if not canonical:
                print(
                    f"{path.relative_to(ROOT)}:{idx + 1}\t{tag}\t"
                    "対応表に無いので手で直してください",
                    file=sys.stderr,
                )
                continue
            indent = item.group(1)
            newline = "\n" if lines[idx].endswith("\n") else ""
            # 既にサブタグとして同じ語があるなら重複させない
            following = [tag_value(bare[j]) for j in block[1:]]
            replacement = f"{indent}- {canonical}{newline}"
            if tag not in following:
                replacement += f"{indent}- {tag}{newline}"
            lines[idx] = replacement
            edits += 1
            where = f"{path.relative_to(ROOT)}:{idx + 1}"
            print(f"{where}\t{tag} → {canonical}（{tag} はサブタグへ）")
        if edits:
            changed_files += 1
            changed_items += edits
            if not dry_run:
                path.write_text("".join(lines), encoding="utf-8")
    verb = "書き換えます（--dry-run）" if dry_run else "書き換えました"
    print(f"\n{changed_files} ファイル / {changed_items} 問の第1タグを{verb}")


def plan_subtag_edits(
    lines: list[str],
    table: tuple[set[str], dict[str, list[str]], dict[str, str]],
) -> list[tuple[list[int], str, list[str], list[str]]]:
    """サブタグが変わるブロックを列挙する。

    Returns:
        `(ブロックの行番号, 第1タグ, 元のサブタグ, 正規化後のサブタグ)` のリスト。

    """
    plans = []
    for block in tag_blocks(lines):
        values = [tag_value(lines[j]) for j in block]
        genre, subtags = values[0], values[1:]
        normalized = normalize_subtags(genre, subtags, table)
        if normalized != subtags:
            plans.append((block, genre, subtags, normalized))
    return plans


def describe(path: Path, block: list[int], before: list[str], after: list[str]) -> str:
    """書き換え内容を1行で表す。"""
    mark = "\t※サブタグなしになる" if before and not after else ""
    return (
        f"{path.relative_to(ROOT)}:{block[0] + 1}\t"
        f"[{', '.join(before)}] → [{', '.join(after)}]{mark}"
    )


@app.command("subtags-check")
def check_subtags(
    target: str = typer.Option("work", help="work / reviewed / archive / final / all"),
) -> None:
    """正規化表で書き換わるサブタグを列挙する（あれば終了コード1）。"""
    table = load_subtag_table()
    total = emptied = 0
    for path in iter_files(target):
        lines = path.read_text(encoding="utf-8").splitlines()
        for block, _genre, before, after in plan_subtag_edits(lines, table):
            total += 1
            emptied += bool(before and not after)
            print(describe(path, block, before, after))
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
        lines = path.read_text(encoding="utf-8").splitlines(keepends=True)
        bare = [line.rstrip("\n") for line in lines]
        plans = plan_subtag_edits(bare, table)
        # 後ろから直すと行番号がずれない
        for block, _genre, before, after in reversed(plans):
            indent = TAG_ITEM.match(bare[block[0]]).group(1)
            newline = "\n" if lines[block[-1]].endswith("\n") else ""
            new_lines = [f"{indent}- {tag}\n" for tag in after]
            if new_lines and not newline:
                new_lines[-1] = new_lines[-1].rstrip("\n")
            first = lines[block[0]]
            if not new_lines and not newline:
                first = first.rstrip("\n")
            lines[block[0] : block[-1] + 1] = [first, *new_lines]
            emptied += bool(before and not after)
            print(describe(path, block, before, after))
        if plans:
            changed_files += 1
            changed_items += len(plans)
            if not dry_run:
                path.write_text("".join(lines), encoding="utf-8")
    verb = "書き換えます（--dry-run）" if dry_run else "書き換えました"
    print(
        f"\n{changed_files} ファイル / {changed_items} 問のサブタグを{verb}"
        f"（うちサブタグなしになる: {emptied} 問）"
    )


if __name__ == "__main__":
    app()

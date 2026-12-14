#!/usr/bin/env python3
# /// script
# requires-python = ">=3.10"
# dependencies = ["pyyaml", "typer"]
# ///
"""work/batchNNN.yaml を quiz-yaml-go のスキーマ準拠 YAML に変換する。

使い方:
    uv run scripts/export_yaml.py work/batch001.yaml -o output/batch001.yaml
    uv run scripts/export_yaml.py work/*.yaml -o output/all.yaml --merge
"""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Annotated

import typer
from quiz_generator.clip_index import (
    INDEX,
    AmbiguousClipError,
    find_clip_entry,
    load_index,
    mark_entry_used,
    used_tag_of,
)
from quiz_generator.common import (
    ROOT,
    dump_yaml,
    is_dropped,
    load_settings,
    load_yaml,
    work_items,
)
from quiz_generator.export_yaml import (
    to_schema,
    validate,
    validate_source_clip,
)

app = typer.Typer(add_completion=False)


@app.command(help=__doc__)
def main(  # noqa: PLR0913, PLR0917 (typer CLI オプションのため引数が多い)
    inputs: Annotated[
        list[str], typer.Argument(help="入力 YAML（work/batchNNN.yaml など）")
    ],
    output: str = typer.Option(..., "-o", "--output", help="出力先"),
    merge: bool = typer.Option(
        False, "--merge", help="複数の入力を1ファイルにまとめる"
    ),
    include_rejected: bool = typer.Option(False, "--include-rejected"),
    clip_check: bool = typer.Option(
        True,
        "--clip-check/--no-clip-check",
        help="meta.source_clip が clip_index.yaml のクリップに解決できるか検証する"
        "（クリップが vault から消えた過去バッチを出し直すときだけ無効化する）",
    ),
    mark_used: bool = typer.Option(
        True,
        "--mark-used/--no-mark-used",
        help="出力できたら、採用した問題の source_clip に使用済みタグを付ける",
    ),
) -> None:
    """work/ の YAML を読み込み、検証してから提出用 YAML を出力する。

    Args:
        inputs: 入力 YAML ファイルのパスのリスト（`work/batchNNN.yaml` 等）。
        output: 出力先のパス。
        merge: `True` の場合、複数の入力を1つの出力にまとめる
            （現状の実装では常に1つにまとめて出力する）。
        include_rejected: `True` の場合、`meta.status` が `rejected` の
            問題も出力に含める。`comments` に `【削除】` 注記がある問題は
            このオプションに関係なく常に除外される。
        clip_check: `True` の場合、`meta.source_clip` が
            `state/clip_index.yaml` のクリップに解決できるか検証する。
        mark_used: `True` の場合、出力に成功したら採用した問題の
            `meta.source_clip` に使用済みタグを付ける。

    Raises:
        typer.Exit: 検証エラーがある場合、または使用済みタグ付けに
            失敗した場合（終了コード1）。

    """
    settings = load_settings()
    include_sources = bool(
        (settings.get("output") or {}).get("include_sources_in_comments", True)
    )

    # 索引は、meta を持つ項目（work/ の形式）を処理するときに初めて読む。
    # reviewed/ だけの入力では不要で、クリップが無い環境でも書き出せるようにする。
    index: dict | None = None
    items: list[dict] = []
    errors: list[str] = []
    used_entries: dict[str, dict] = {}
    dropped = 0
    for path in inputs:
        doc = load_yaml(Path(path))
        for i, item in enumerate(work_items(doc), 1):
            if is_dropped(item):
                # 人間が reviewed/ で「【削除】理由…」と注記した不採用問題。
                # --include-rejected でも出さない。
                dropped += 1
                continue
            meta = item.get("meta") or {}
            status = str(meta.get("status", "accepted"))
            if status != "accepted" and not include_rejected:
                continue
            where = f"{Path(path).name}#{item.get('id', i)}"
            errors += validate(item, where)
            if meta and (clip_check or mark_used):
                index = index or load_index(settings)
                if clip_check:
                    errors += validate_source_clip(item, where, index)
                if mark_used and status == "accepted":
                    _collect_used(index, meta.get("source_clip"), used_entries)
            items.append(to_schema(item, include_sources))

    if errors:
        print("エラーがあるため出力しません:", file=sys.stderr)
        for e in errors:
            print("  - " + e, file=sys.stderr)
        raise typer.Exit(code=1)

    out = Path(output)
    if not out.is_absolute():
        out = ROOT / out
    dump_yaml(items, out)
    print(f"{len(items)} 問を出力しました -> {out}")
    if dropped:
        print(f"（【削除】注記のついた {dropped} 問は除外しました）")
    if used_entries:
        _mark_used(settings, index, used_entries)
    print("次: quiz-yaml-go でバリデーションしてください")
    print(f"  quiz-yaml-go -input {out} -validate")


def _collect_used(index: dict, clip: object, used_entries: dict[str, dict]) -> None:
    """`clip` が索引で1件に決まれば、使用済みにする対象へ加える。

    Args:
        index: 索引データ。
        clip: `meta.source_clip` の値。
        used_entries: パスをキーにした対象の辞書（この関数が書き足す）。

    """
    entry = _resolve_clip(index, clip)
    if entry is not None:
        used_entries[str(entry["path"])] = entry


def _resolve_clip(index: dict, clip: object) -> dict | None:
    """`meta.source_clip` を索引エントリに解決する（曖昧・不明なら `None`）。

    Args:
        index: `state/clip_index.yaml` を読み込んだ索引データ。
        clip: `meta.source_clip` の値。

    Returns:
        索引エントリ。解決できなければ `None`。

    """
    if not clip:
        return None
    try:
        return find_clip_entry(index, str(clip))
    except AmbiguousClipError:
        return None


def _mark_used(settings: dict, index: dict, entries: dict[str, dict]) -> None:
    """採用した問題の出典クリップに使用済みタグをまとめて付ける。

    これを export に統合したことで、`quiz-final-editor` が採用項目ごとに
    `clip_index.py --mark-used` を手で叩く手順が不要になった
    （タグ付け漏れによるクリップの再提示を防ぐ）。

    Args:
        settings: `config/settings.yaml` を読み込んだ設定辞書。
        index: `state/clip_index.yaml` を読み込んだ索引データ（更新される）。
        entries: 索引上のパスをキーにしたエントリの辞書。

    Raises:
        typer.Exit: タグ付けに失敗したクリップがある場合（終了コード1）。
            出力ファイル自体は既に書けている。

    """
    tagged = 0
    failed: list[str] = []
    for path, entry in entries.items():
        try:
            if mark_entry_used(settings, entry):
                tagged += 1
        except (ValueError, OSError) as e:
            failed.append(f"{path}: {e}")
    dump_yaml(index, INDEX)
    used_tag = used_tag_of(settings)
    print(
        f"使用済みタグ「{used_tag}」: {tagged} 件に付与"
        f"（{len(entries) - tagged - len(failed)} 件は付与済み）"
    )
    if failed:
        print("使用済みタグを付けられなかったクリップがあります:", file=sys.stderr)
        for f in failed:
            print("  - " + f, file=sys.stderr)
        raise typer.Exit(code=1)


if __name__ == "__main__":
    app()

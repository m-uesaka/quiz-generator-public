#!/usr/bin/env python3
# /// script
# requires-python = ">=3.10"
# dependencies = ["pyyaml", "typer"]
# ///
"""既出レジストリの管理。重複判定を LLM に任せず、ここで機械的に行う。

使い方:
    uv run scripts/registry.py rebuild
        # work/ reviewed/ archive/ past_questions.yaml から再構築
    uv run scripts/registry.py check "南部鉄器"     # 既出なら終了コード 1
    uv run scripts/registry.py check --question "..." --answer "..."
    uv run scripts/registry.py stats              # ジャンル配分と目標の差分
        # （あわせてサブタグの系統ごとの件数も表示）
"""

from __future__ import annotations

import difflib

import typer
from quiz_generator.common import (
    ROOT,
    dump_yaml,
    load_settings,
    load_yaml,
    normalize_answer,
)
from quiz_generator.registry import (
    REGISTRY,
    collect,
    collect_subtag_group_counts,
    load_registry,
    load_subtag_groups,
)

app = typer.Typer(add_completion=False, help=__doc__)


@app.command("rebuild")
def rebuild_registry() -> None:
    """work/ reviewed/ archive/ past_questions.yaml から再構築する。"""
    registry = collect()
    dump_yaml(registry, REGISTRY)
    print(f"{registry['count']} 問を登録しました -> {REGISTRY.relative_to(ROOT)}")


@app.command("check")
def check_already_created(
    value: str | None = typer.Argument(None, help="答え（位置引数）"),
    answer: str | None = typer.Option(None, help="既出判定する答え"),
    question: str | None = typer.Option(None, help="既出判定する問題文"),
    threshold: float = typer.Option(0.82, help="問題文の類似度判定のしきい値"),
) -> None:
    """既出かどうかを判定する。既出なら終了コード 1。

    答えの完全一致（正規化後）と、問題文の類似度（`difflib`）の両方で
    判定する。

    Args:
        value: 位置引数で渡された答え（`--answer` の簡易版）。
        answer: 既出判定する答え。
        question: 既出判定する問題文。
        threshold: 問題文の類似度判定のしきい値（0〜1）。

    Raises:
        typer.Exit: 既出が見つかった場合（終了コード1）。

    """
    registry = load_registry()
    answer_query = answer or value
    question_sentence = question or ""
    hits = []
    if answer_query:
        norm = normalize_answer(answer_query)
        if norm in registry.get("answers", {}):
            hits.append(("same_answer", registry["answers"][norm]))
    if question_sentence:
        for item in registry.get("questions", []):
            ratio = difflib.SequenceMatcher(
                None,
                normalize_answer(question_sentence),
                normalize_answer(item["question"]),
            ).ratio()
            if ratio >= threshold:
                hits.append(
                    (f"similar_question({ratio:.2f})", [f"{item['file']}#{item['id']}"])
                )
    if hits:
        for kind, where in hits:
            print(f"DUPLICATE {kind}: {', '.join(where)}")
        raise typer.Exit(code=1)
    print("OK 既出なし")


def show_subtag_group_stats(total: int) -> None:
    """サブタグの系統（`subtag_aliases.yaml` の `groups`）ごとの問題数を表示する。

    `min` を下回る系統には「不足」と付ける。

    Args:
        total: 割合の分母にする確定済みの問題数。

    """
    groups = load_subtag_groups()
    if not groups:
        return
    counts = collect_subtag_group_counts(groups)
    print("\nサブタグの系統（reviewed/archive。1問は系統ごとに1回だけ数える）:")
    print(f"{'系統':<12}{'問題数':>6}{'割合':>8}{'目安':>6}  内訳")
    for name, spec in groups.items():
        count = counts[name]["count"]
        minimum = spec["min"]
        floor = f"{minimum:>6}" if minimum is not None else f"{'-':>6}"
        short = "  不足" if minimum is not None and count < minimum else ""
        top = counts[name]["subtags"].most_common(6)
        breakdown = " ".join(f"{t}{n}" for t, n in top)
        percent = count / total * 100
        print(f"{name:<12}{count:>6}{percent:>7.1f}%{floor}{short}  {breakdown}")


@app.command("stats")
def show_genre_stats() -> None:
    """ジャンル配分と目標の差分、サブタグの系統ごとの件数を表示する。"""
    registry = load_registry()
    settings = load_settings()
    targets_path = ROOT / "config" / "genre_targets.yaml"
    counts = registry.get("tag_counts", {})
    total = max(sum(counts.values()), 1)
    print(
        f"総問題数: {registry.get('count', 0)}（うちジャンル集計対象 reviewed/archive: {total}）"  # noqa: E501
    )
    if targets_path.exists():
        targets = (load_yaml(targets_path) or {}).get("targets") or {}
        print(f"{'ジャンル':<10}{'現在':>6}{'割合':>8}{'目標':>8}{'差分':>8}")
        for genre, target in targets.items():
            count_per_genre = counts.get(genre, 0)
            percent_per_genre = count_per_genre / total * 100
            print(
                f"{genre:<10}{count_per_genre:>6}{percent_per_genre:>7.1f}%{target:>7}%{percent_per_genre - target:>+7.1f}"  # noqa: E501
            )
    show_subtag_group_stats(total)
    unused_note = settings.get("limits", {}).get("max_questions_per_clip")
    print(f"\nクリップ利用上限: {unused_note} 問/クリップ")
    top_clips = list(registry.get("clip_usage", {}).items())[:10]
    if top_clips:
        print("よく使ったクリップ:")
        for path, number_of_times in top_clips:
            print(f"  {number_of_times}\t{path}")


if __name__ == "__main__":
    app()

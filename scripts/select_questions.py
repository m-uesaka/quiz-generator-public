#!/usr/bin/env python3
# /// script
# requires-python = ">=3.10"
# dependencies = ["pyyaml", "typer"]
# ///
r"""確定済みの問題群から、ジャンル配分に沿って題材の重なりが少ない N 問を抜き出す。

選択元は、人間の確認が済んだ `archive/` と `reviewed/` の問題だけ。未レビューの問題が
混ざらないよう、`output/` は既定では読まない（`--input` で別の問題群を指定できる）。

ジャンルの枠は `config/genre_targets.yaml` の `targets` から決める（在庫が足りない
ジャンルは在庫まで）。題材の重なりは文字 2-gram TF-IDF とサブタグの共有で測り、
max-min 多様性の貪欲法で選ぶ。詳細は `scripts/quiz_generator/selection.py`。

使い方:
    uv run scripts/select_questions.py pick -n 100 -o dist/set01.yaml
    uv run scripts/select_questions.py pick -n 100 --exclude "南部鉄器"
    uv run scripts/select_questions.py report dist/set01.yaml
    uv run scripts/select_questions.py swap dist/set01.yaml --drop "南部鉄器"
    uv run scripts/select_questions.py swap dist/set01.yaml \
        --drop "南部鉄器" --with "ヘイフリック限界"

`swap` は残りの問題を固定したまま、外した問題と同じジャンルから選択済みと最も
似ていない問題を入れる（`pick --exclude` で選び直すと、貪欲法の順序が変わって
全体が入れ替わってしまうため）。`--with` で差し替え先を指名できる。
"""

from __future__ import annotations

import datetime as dt
import sys
from collections import Counter
from pathlib import Path
from typing import Annotated

import typer
from quiz_generator.common import ROOT, dump_yaml, load_settings, load_yaml
from quiz_generator.selection import (
    Similarity,
    find_by_answer,
    genre_of,
    index_of,
    load_confirmed,
    load_targets,
    most_similar_pairs,
    replacement_candidates,
    select,
)

app = typer.Typer(add_completion=False, help=__doc__)

InputOpt = Annotated[
    Path | None,
    typer.Option(
        "--input",
        "-i",
        help="候補の問題群（既定は archive/ と reviewed/ の確定済み）",
    ),
]


def _load_items(path: Path) -> list[dict]:
    items = load_yaml(path)
    if not isinstance(items, list):
        print(f"{path} は問題のリストではありません", file=sys.stderr)
        raise typer.Exit(code=2)
    return items


def _load_pool(path: Path | None) -> list[dict]:
    """選択元の問題を読む（`path` が無ければ確定済みの問題だけ）。"""
    if path is not None:
        return _load_items(path)
    output = load_settings().get("output") or {}
    items = load_confirmed(
        include_sources=bool(output.get("include_sources_in_comments", True))
    )
    if not items:
        print("archive/ と reviewed/ に確定済みの問題がありません", file=sys.stderr)
        raise typer.Exit(code=2)
    return items


def _resolve(items: list[dict], answers: list[str]) -> set[int]:
    found: set[int] = set()
    for a in answers:
        hits = find_by_answer(items, a)
        if not hits:
            print(f"答え「{a}」の問題が見つかりません", file=sys.stderr)
            raise typer.Exit(code=2)
        found.update(hits)
    return found


def _sorted_by_genre(
    items: list[dict], chosen: list[int], targets: dict[str, float]
) -> list[int]:
    order = list(targets)
    return sorted(chosen, key=lambda i: order.index(genre_of(items[i])))


def _line(items: list[dict], i: int, width: int = 50) -> str:
    it = items[i]
    sub = "/".join(str(t) for t in (it.get("tags") or [])[1:])
    return f"{genre_of(it)} | {it['answer']} | {sub} | {str(it['question'])[:width]}"


def _report(
    items: list[dict], chosen: list[int], targets: dict[str, float], sim: Similarity
) -> None:
    counts = Counter(genre_of(items[i]) for i in chosen)
    total = len(chosen)
    print("ジャンル\t件数\t目標")
    for g, t in targets.items():
        print(f"  {g}\t{counts.get(g, 0)}\t{t * total / 100:.1f}")
    print("\n似ているペア（上位）:")
    for s, a, b in most_similar_pairs(chosen, sim):
        print(f"  {s:.3f}  {items[a]['answer']}  /  {items[b]['answer']}")
    print("\n一覧:")
    for i in _sorted_by_genre(items, chosen, targets):
        print(f"  {_line(items, i)}")


def _write(
    items: list[dict], chosen: list[int], targets: dict[str, float], out: Path
) -> None:
    dump_yaml([items[i] for i in _sorted_by_genre(items, chosen, targets)], out)
    print(f"\n{len(chosen)} 問を書き出しました -> {out}")


def _chosen_from_file(items: list[dict], path: Path) -> list[int]:
    chosen = []
    for it in _load_items(path):
        i = index_of(items, it)
        if i is None:
            print(f"「{it.get('answer')}」が候補の問題群にありません", file=sys.stderr)
            raise typer.Exit(code=2)
        chosen.append(i)
    return chosen


@app.command("pick")
def pick(
    input_path: InputOpt = None,
    total: Annotated[int, typer.Option("--total", "-n", help="選ぶ問題数")] = 100,
    output: Annotated[
        Path | None,
        typer.Option("--output", "-o", help="出力先（既定 dist/YYYYMMDD.yaml）"),
    ] = None,
    seed: Annotated[
        int | None, typer.Option(help="同点時の順序の乱数の種（既定は今日の日付）")
    ] = None,
    exclude: Annotated[
        list[str] | None, typer.Option(help="選ばない問題の答え（複数可）")
    ] = None,
) -> None:
    """ジャンル配分に沿って題材の重なりが少ない問題を選び、書き出す。"""
    today = dt.date.today().strftime("%Y%m%d")
    output = output or ROOT / "dist" / f"{today}.yaml"
    items = _load_pool(input_path)
    targets = load_targets()
    sim = Similarity(items)
    excluded = _resolve(items, exclude or [])
    try:
        chosen = select(
            items,
            total,
            targets,
            seed=int(today) if seed is None else seed,
            exclude=excluded,
            sim=sim,
        )
    except ValueError as e:
        print(e, file=sys.stderr)
        raise typer.Exit(code=2) from e
    _report(items, chosen, targets, sim)
    _write(items, chosen, targets, output)


@app.command("report")
def report(
    selected: Annotated[Path, typer.Argument(help="選んだ問題の YAML")],
    input_path: InputOpt = None,
) -> None:
    """選んだ問題のジャンル件数・似ているペア・一覧を表示する。"""
    items = _load_pool(input_path)
    _report(
        items, _chosen_from_file(items, selected), load_targets(), Similarity(items)
    )


@app.command("swap")
def swap(
    selected: Annotated[Path, typer.Argument(help="選んだ問題の YAML（上書きする）")],
    drop: Annotated[list[str], typer.Option(help="外す問題の答え（複数可）")],
    with_: Annotated[
        list[str] | None,
        typer.Option("--with", help="差し替え先の答え（--drop と同じ順で指名）"),
    ] = None,
    input_path: InputOpt = None,
    dry_run: Annotated[
        bool, typer.Option("--dry-run", help="候補を表示するだけで書き換えない")
    ] = False,
) -> None:
    """残りを固定したまま、指定した問題を同じジャンルの別の問題に差し替える。"""
    items = _load_pool(input_path)
    targets = load_targets()
    sim = Similarity(items)
    chosen = _chosen_from_file(items, selected)
    dropped = _resolve(items, drop) & set(chosen)
    if len(dropped) != len(drop):
        print("--drop の答えの一部が選択済みの問題にありません", file=sys.stderr)
        raise typer.Exit(code=2)
    picks = list(with_ or [])
    if len(picks) > len(drop):
        print("--with が --drop より多く指定されています", file=sys.stderr)
        raise typer.Exit(code=2)
    for k, out in enumerate(
        i for a in drop for i in find_by_answer(items, a) if i in dropped
    ):
        chosen.remove(out)
        genre = genre_of(items[out])
        cands = replacement_candidates(items, chosen, genre, sim, exclude=dropped)
        if not cands:
            print(
                f"「{items[out]['answer']}」は差し替えられません"
                f"（{genre} に未選択の問題が残っていません）",
                file=sys.stderr,
            )
            raise typer.Exit(code=2)
        print(f"「{items[out]['answer']}」（{genre}）の差し替え候補:")
        for s, i in cands:
            print(f"  {s:.3f}  {_line(items, i, 40)}")
        if k < len(picks):
            hits = [
                i
                for i in find_by_answer(items, picks[k])
                if i not in chosen and i not in dropped and genre_of(items[i]) == genre
            ]
            if not hits:
                print(
                    f"差し替え先「{picks[k]}」が、{genre} の未選択の問題にありません"
                    "（外した問題と同じジャンルから選んでください）",
                    file=sys.stderr,
                )
                raise typer.Exit(code=2)
            new = hits[0]
        else:
            new = cands[0][1]
        print(f"  -> {items[new]['answer']}\n")
        chosen.append(new)
    if dry_run:
        return
    _write(items, chosen, targets, selected)


if __name__ == "__main__":
    app()

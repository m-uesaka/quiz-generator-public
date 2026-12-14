#!/usr/bin/env python3
# /// script
# requires-python = ">=3.10"
# dependencies = ["pyyaml", "typer"]
# ///
"""人手修正の原因（見落とし・直しすぎ・新しい好みなど）をバッチ別に集計する。

`quiz-learner` が書いた `state/miss-batchNNN.yaml` を読み、原因ごとの件数の表と、
見落とし・直しすぎを起こした工程・検査項目の内訳を出す。

使い方:
    uv run scripts/miss_stats.py              # すべてのバッチ
    uv run scripts/miss_stats.py --last 5     # 直近5バッチ
"""

from __future__ import annotations

from typing import Annotated

import typer
from quiz_generator.common import ROOT, load_yaml
from quiz_generator.miss_stats import format_table, summarize

app = typer.Typer(add_completion=False)


@app.command()
def main(
    last: Annotated[int, typer.Option(help="直近 N バッチだけ出す（0 ですべて）")] = 0,
) -> None:
    """`state/miss-*.yaml` を集計して表を出す。"""
    paths = sorted((ROOT / "state").glob("miss-batch*.yaml"))
    if last:
        paths = paths[-last:]
    if not paths:
        typer.echo("state/miss-batch*.yaml がありません（/quiz-learn で作られます）")
        raise typer.Exit(0)
    rows = [summarize(load_yaml(p) or {}, p) for p in paths]
    typer.echo(format_table(rows))
    problems = [p for r in rows for p in r.problems]
    for p in problems:
        typer.echo(f"警告: {p}", err=True)


if __name__ == "__main__":
    app()

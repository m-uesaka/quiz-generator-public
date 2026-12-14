#!/usr/bin/env python3
# /// script
# requires-python = ">=3.10"
# dependencies = ["pyyaml", "typer"]
# ///
"""問題文の字数（ふりがなを除く）を数える。

作問エージェントが目測で申告する字数は実際とずれやすい。
オーケストレーターが各工程の出力の問題文をこのスクリプトで数え、実測値を次の工程に渡す。
数え方は `lint_questions.py` の L02 と同じ（`quiz_generator.lint.strip_furigana`）。

使い方:
    uv run scripts/question_length.py "問題文1" "問題文2"
    uv run scripts/question_length.py < questions.txt   # 1行1問

出力は1問1行で `字数<TAB>目安との関係<TAB>問題文の先頭20字`。
"""

from __future__ import annotations

import sys
from typing import Annotated

import typer
from quiz_generator.common import load_settings
from quiz_generator.lint import length_limits, strip_furigana

app = typer.Typer(add_completion=False)
PREVIEW_LEN = 20


@app.command()
def main(
    questions: Annotated[
        list[str] | None, typer.Argument(help="問題文（省略時は標準入力から1行1問）")
    ] = None,
) -> None:
    """問題文ごとに、ふりがなを除いた字数と目安・上限との関係を出す。"""
    soft, hard = length_limits(load_settings())
    texts = questions or [line.strip() for line in sys.stdin if line.strip()]
    for q in texts:
        n = len(strip_furigana(q))
        if n > hard:
            status = f"上限{hard}字超"
        elif n > soft:
            status = f"目安{soft}字超"
        else:
            status = "目安内"
        typer.echo(f"{n}\t{status}\t{q[:PREVIEW_LEN]}")


if __name__ == "__main__":
    app()

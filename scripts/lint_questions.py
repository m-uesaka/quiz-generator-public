#!/usr/bin/env python3
# /// script
# requires-python = ">=3.10"
# dependencies = ["pyyaml", "typer"]
# ///
"""問題文・answer・spell・criteria のうち、機械的に判定できる項目を検査する。

文字列の照合で済む項目（1つの疑問文になっているか、字数、答えの漏れ、
spell・criteria の書式）を受け持つ。判断が要る項目は扱わない。
指摘は error / warn / info の3段階。

使い方:
    uv run scripts/lint_questions.py work/batch001.yaml
    uv run scripts/lint_questions.py work/batch001.yaml --level info   # 判断材料も出す
    uv run scripts/lint_questions.py reviewed/batch*.yaml --format yaml

終了コード: error が1件でもあれば 1、なければ 0。
"""

from __future__ import annotations

import sys
from collections import Counter
from pathlib import Path  # noqa: TC003 (typer が実行時に型を読む)
from typing import Annotated

import typer
import yaml
from quiz_generator.common import load_settings, load_yaml, work_items
from quiz_generator.lint import LEVELS, Finding, is_lint_target, lint_item

app = typer.Typer(add_completion=False)


@app.command()
def main(
    files: Annotated[
        list[Path], typer.Argument(help="検査する YAML（work/ output/ reviewed/）")
    ],
    level: Annotated[
        str, typer.Option(help="この重さ以上を出す（error / warn / info）")
    ] = "warn",
    fmt: Annotated[str, typer.Option("--format", help="text か yaml")] = "text",
) -> None:
    """YAML の各問題を lint し、指摘を出力する。"""
    if level not in LEVELS:
        typer.echo(f"--level は {'/'.join(LEVELS)} のいずれか", err=True)
        raise typer.Exit(2)
    shown = LEVELS[: LEVELS.index(level) + 1]
    settings = load_settings()
    findings: list[Finding] = []
    checked = 0
    for path in files:
        for i, item in enumerate(work_items(load_yaml(path)), start=1):
            if not is_lint_target(item):
                continue
            checked += 1
            findings.extend(lint_item(item, i, settings, path.stem))

    counts = Counter(f.level for f in findings)
    visible = [f for f in findings if f.level in shown]
    if fmt == "yaml":
        yaml.safe_dump(
            {
                "checked": checked,
                "counts": {lv: counts.get(lv, 0) for lv in LEVELS},
                "findings": [f.to_dict() for f in visible],
            },
            sys.stdout,
            allow_unicode=True,
            sort_keys=False,
        )
    else:
        for f in visible:
            typer.echo(f"{f.item_id}\t[{f.level.upper()}] {f.code} {f.message}")
        typer.echo(
            f"検査 {checked} 問: error {counts.get('error', 0)} / "
            f"warn {counts.get('warn', 0)} / info {counts.get('info', 0)}",
            err=True,
        )
    if counts.get("error"):
        raise typer.Exit(1)


if __name__ == "__main__":
    app()

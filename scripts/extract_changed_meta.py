#!/usr/bin/env python3
# /// script
# requires-python = ">=3.10"
# dependencies = ["pyyaml", "typer"]
# ///
"""work/*.yaml のうち、人手修正のあった項目の meta だけを抜き出す。

quiz-learner は `state/diff-batchNNN.yaml`（何が変わったか）に加えて
`work/batchNNN.yaml` の `meta`（出典・検証ログ・適用した LEARNINGS）を読む必要が
あるが、バッチ全項目の `question`/`tags`/`criteria` を含む work ファイル全文を
読むと、無修正だった項目の分がそのまま無駄なトークン消費になる。

このスクリプトは `review_diff.py` と同じ `pair_items` ロジックで work.yaml と
reviewed.yaml を突き合わせ、修正・削除された項目の `meta` だけを出力する
（無修正の項目・追加された項目は含めない。追加項目は work 側に元データがない）。

使い方:
    uv run scripts/extract_changed_meta.py work/batch001.yaml reviewed/batch001.yaml
"""

from __future__ import annotations

import sys
from pathlib import Path

import typer
import yaml
from quiz_generator.common import ROOT, dump_yaml, load_yaml, work_items
from quiz_generator.review_diff import pair_items, return_structured_diff_per_question

app = typer.Typer(add_completion=False)


@app.command(help=__doc__)
def main(
    work: str = typer.Argument(..., help="work/*.yaml のパス"),
    revised: str = typer.Argument(..., help="reviewed/*.yaml のパス"),
    output: str | None = typer.Option(
        None, "-o", "--output", help="結果の保存先。省略時は標準出力"
    ),
) -> None:
    """work.yaml と reviewed.yaml を突き合わせ、修正・削除項目の meta だけを出す。

    Args:
        work: `work/*.yaml` のパス（`id`/`meta` を含む）。
        revised: `reviewed/*.yaml` のパス。
        output: 結果の保存先パス。省略時は標準出力に YAML を書き出す。

    Raises:
        SystemExit: `work` に問題が1つも含まれていない場合。

    """
    work_list = work_items(load_yaml(Path(work)))
    rev_list = work_items(load_yaml(Path(revised)))
    if not work_list:
        sys.exit(f"{work} に問題が入っていません")

    results = []
    for i, j, how in pair_items(work_list, rev_list):
        if how == "added":
            continue
        if how == "removed":
            item = work_list[i]
            results.append(
                {
                    "id": item.get("id"),
                    "answer": item.get("answer"),
                    "match": "removed",
                    "meta": item.get("meta"),
                }
            )
            continue
        fields = return_structured_diff_per_question(work_list[i], rev_list[j])
        if not fields:
            continue
        item = work_list[i]
        results.append(
            {
                "id": item.get("id"),
                "answer": item.get("answer"),
                "match": "modified",
                "meta": item.get("meta"),
            }
        )

    if output:
        out = Path(output)
        if not out.is_absolute():
            out = ROOT / out
        dump_yaml(results, out)
        print(f"{len(results)} 件の meta -> {out}")
    else:
        yaml.safe_dump(
            results, sys.stdout, allow_unicode=True, sort_keys=False, width=10**6
        )


if __name__ == "__main__":
    app()

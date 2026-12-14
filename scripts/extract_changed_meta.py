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

reviewed/ は output/（`export_yaml.py` が work/ を変換したもの）を人間が編集した
ファイルなので、work/ の項目は `export_yaml.py` と同じ変換（不採用項目の除外、
`to_schema` による出典行の追記など）を通してから比較する。生の work/ と比べると、
エクスポート時に comments へ足される「出典: ...」の行が全項目で差分になり、
無修正の項目まで `modified` として出てしまう。

使い方:
    uv run scripts/extract_changed_meta.py work/batch001.yaml reviewed/batch001.yaml
"""

from __future__ import annotations

import sys
from pathlib import Path

import typer
import yaml
from quiz_generator.common import (
    ROOT,
    dump_yaml,
    extract_drop_reason,
    is_dropped,
    load_settings,
    load_yaml,
    work_items,
)
from quiz_generator.export_yaml import to_schema
from quiz_generator.review_diff import pair_items, return_structured_diff_per_question

app = typer.Typer(add_completion=False)


def _exported_items(items: list[dict]) -> list[dict]:
    """work/ の項目のうち、`export_yaml.py` が output/ に書き出すものだけを返す。

    Args:
        items: `work/*.yaml` の問題リスト（`meta` を含む）。

    Returns:
        `【削除】` 注記付きの項目と `meta.status` が `accepted` でない項目を
        除いたリスト。これらは output/ に出ないので、残すと reviewed/ に
        対応する項目がなく `removed` と誤判定される。

    """
    return [
        item
        for item in items
        if not is_dropped(item)
        and str((item.get("meta") or {}).get("status", "accepted")) == "accepted"
    ]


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
    work_list = _exported_items(work_items(load_yaml(Path(work))))
    rev_list = work_items(load_yaml(Path(revised)))
    if not work_list:
        sys.exit(f"{work} に問題が入っていません")

    # 比較は output/ 相当の形に揃えてから行う（meta は元の work 項目から取る）
    include_sources = bool(
        (load_settings().get("output") or {}).get("include_sources_in_comments", True)
    )
    base_list = [to_schema(item, include_sources) for item in work_list]

    results = []
    for i, j, how in pair_items(base_list, rev_list):
        if how == "added":
            continue
        if how == "removed":
            item = work_list[i]
            entry = {
                "id": item.get("id"),
                "answer": item.get("answer"),
                "match": "removed",
            }
            reason = extract_drop_reason(rev_list[j]) if j is not None else None
            if reason:
                entry["drop_reason"] = reason
            entry["meta"] = item.get("meta")
            results.append(entry)
            continue
        fields = return_structured_diff_per_question(base_list[i], rev_list[j])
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

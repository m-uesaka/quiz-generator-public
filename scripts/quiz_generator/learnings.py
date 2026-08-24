"""LEARNINGS_active_detail.md の active 全文抽出ロジック。

CLI エントリポイントは `scripts/extract_active_learnings.py`。

active の全文は `LEARNINGS.md` 本体ではなく `LEARNINGS_active_detail.md` に
置かれている（`watch`/`graduated` を別ファイルに退避しているのと同じ方式）。
`LEARNINGS.md` 側にはこのファイルの内容と対応する索引表だけが残る。
"""

from __future__ import annotations

import re

from quiz_generator.common import ROOT

SRC = ROOT / "LEARNINGS_active_detail.md"
DST = ROOT / "config" / "learnings_active.md"

HEADER = (
    "<!-- 自動生成ファイル。手で編集しない。 -->\n"
    "<!-- 元データ: LEARNINGS_active_detail.md。"
    " scripts/extract_active_learnings.py で再生成する"
    "（quiz-learn / quiz-batch が実行する）。 -->\n\n"
    "# LEARNINGS（active のみ）\n\n"
)


RULE_HEADER_RE = re.compile(r"^### (R-\d{4}) \| (\S+) \| (.+)$", re.MULTILINE)
RECURRENCE_RE = re.compile(r"^- 再発:\s*(\d+)\s*回", re.MULTILINE)


def extract_active(text: str) -> str:
    """`LEARNINGS_active_detail.md` の全文からルールブロックの本文だけを抜き出す。

    先頭の説明文（`---` 区切りより前）を取り除き、`### R-NNNN` のブロック列だけを返す。

    Args:
        text: `LEARNINGS_active_detail.md` の全文。

    Returns:
        ルールブロックの本文（説明文・前後の空行を除去済み）。

    Raises:
        SystemExit: ルールブロックの区切り（`---`）が見つからない場合。

    """
    m = re.search(r"^---\s*$", text, re.MULTILINE)
    if not m:
        raise SystemExit(
            "LEARNINGS_active_detail.md に区切り線 '---' が見つかりません"
        )
    body = text[m.end() :]
    return body.strip("\n")


def graduation_candidates(text: str, threshold: int) -> list[dict]:
    """active の全文中，再発回数が `threshold` 以上のルールを列挙する。

    `settings.yaml: learnings.graduate_to_guide_after` に達しても，内容が
    `config/*.md` のガイドへ反映され `graduated` に移されないまま active に
    残り続けるルール（昇格漏れ）を機械的に検出するためのチェック。

    Args:
        text: `LEARNINGS_active_detail.md` の全文。
        threshold: `graduate_to_guide_after`（この回数以上で昇格候補とみなす）。

    Returns:
        `id` / `category` / `summary` / `count` を持つ辞書のリスト。
        ファイル中の出現順。

    """
    body = extract_active(text)
    headers = list(RULE_HEADER_RE.finditer(body))
    candidates = []
    for i, m in enumerate(headers):
        rule_id, category, summary = m.group(1), m.group(2), m.group(3)
        block_end = headers[i + 1].start() if i + 1 < len(headers) else len(body)
        block = body[m.end() : block_end]
        rm = RECURRENCE_RE.search(block)
        if not rm:
            continue
        count = int(rm.group(1))
        if count >= threshold:
            candidates.append(
                {"id": rule_id, "category": category, "summary": summary, "count": count}
            )
    return candidates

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
    "# LEARNINGS（active のみ・要点版）\n\n"
    "各ルールの見出し・適用条件・例外・検査担当だけを抜き出している。"
    "Before/After の実例や理由が必要なときは、`LEARNINGS_active_detail.md` を"
    "ルール ID で grep して該当ブロックだけを読む。\n\n"
)

# 生成サイクルで読む要点版に残すフィールド
# （これ以外の行は LEARNINGS_active_detail.md にだけ置く）
KEEP_FIELDS = ("適用条件", "例外", "検査担当")
FIELD_RE = re.compile(r"^- ([^:：\s]{1,20})[:：]")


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


def condense(body: str) -> str:
    """ルールブロック列から、生成サイクルで必要なフィールドだけを残した要点版を作る。

    各ブロックの見出し行（`### R-NNNN | ...`）と `KEEP_FIELDS` のフィールドだけを残す。
    フィールドの継続行（次の `- 名前:` 行が来るまでの行）は、そのフィールドに
    属するものとして扱う。

    Args:
        body: `extract_active` が返すルールブロック列。

    Returns:
        要点版の本文。ブロックの間は空行1つで区切る。

    """
    out: list[str] = []
    keep = False
    for line in body.splitlines():
        if line.startswith("### "):
            if out:
                out.append("")
            out.append(line)
            keep = False
            continue
        m = FIELD_RE.match(line)
        if m:
            keep = m.group(1) in KEEP_FIELDS
        elif not line.strip():
            keep = False
        if keep:
            out.append(line)
    return "\n".join(out)


def graduation_candidates(text: str, threshold: int) -> list[dict]:
    """Active の全文中、再発回数が `threshold` 以上のルールを列挙する。

    `settings.yaml: learnings.graduate_to_guide_after` に達しても、内容が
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
                {
                    "id": rule_id,
                    "category": category,
                    "summary": summary,
                    "count": count,
                }
            )
    return candidates

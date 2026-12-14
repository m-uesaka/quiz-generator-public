"""人手修正の原因の記録（`state/miss-batchNNN.yaml`）を集計する。

CLI エントリポイントは `scripts/miss_stats.py`。記録は `quiz-learner` が
`/quiz-learn` のたびに1バッチ1ファイルで書く
（書式は `.claude/agents/quiz-learner.md` の §3-2）。

集計の目的は、チェック工程の改善（lint の追加・エージェントの分割など）が
効いているかを数字で確かめること。とくに次の2つを追う。

- `missed_rule` … 生成時点で規則があったのに守られなかった（チェックの網羅性の問題）
- `overcorrection` … 前工程が入れた変更を人間が戻した（規則の当てすぎの問題）
"""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from pathlib import Path

CAUSES = (
    "missed_rule",
    "overcorrection",
    "new_preference",
    "fact",
    "item_specific",
    "unknown",
)
CAUSE_LABELS = {
    "missed_rule": "見落とし",
    "overcorrection": "直しすぎ",
    "new_preference": "新しい好み",
    "fact": "事実",
    "item_specific": "固有",
    "unknown": "不明",
}


@dataclass
class BatchMisses:
    """1バッチ分の集計。

    Attributes:
        batch: バッチ ID。
        causes: 原因ごとの件数。
        stages: 見落とし・直しすぎを起こした工程ごとの件数。
        check_items: 見落とし・直しすぎに対応する検査項目ごとの件数。
        lint_catchable: lint の指摘が修正箇所を拾っていた件数。
        auditor: 直しすぎのうち、change-auditor の扱い（kept / adjusted）ごとの件数。
        problems: 記録の書式の問題（未知の原因など）。

    """

    batch: str
    causes: Counter = field(default_factory=Counter)
    stages: Counter = field(default_factory=Counter)
    check_items: Counter = field(default_factory=Counter)
    lint_catchable: int = 0
    auditor: Counter = field(default_factory=Counter)
    problems: list[str] = field(default_factory=list)

    @property
    def total(self) -> int:
        """記録された修正の件数。"""
        return sum(self.causes.values())


def summarize(doc: dict, path: Path) -> BatchMisses:
    """1ファイル分の記録を集計する。

    Args:
        doc: `state/miss-batchNNN.yaml` を読み込んだ辞書。
        path: 読み込んだファイル（バッチ ID が無いときの名前と、エラー表示に使う）。

    Returns:
        集計結果。

    """
    batch = str(doc.get("batch") or path.stem.removeprefix("miss-"))
    res = BatchMisses(batch)
    for i, it in enumerate(doc.get("items") or [], start=1):
        cause = str(it.get("cause") or "unknown")
        if cause not in CAUSES:
            res.problems.append(f"{path.name}#{i}: 未知の cause「{cause}」")
            cause = "unknown"
        res.causes[cause] += 1
        if cause in {"missed_rule", "overcorrection"}:
            res.stages[str(it.get("stage") or "unknown")] += 1
            if it.get("check_item"):
                res.check_items[str(it["check_item"])] += 1
        if cause == "overcorrection" and it.get("auditor"):
            res.auditor[str(it["auditor"])] += 1
        if it.get("lint"):
            res.lint_catchable += 1
    return res


def format_table(rows: list[BatchMisses]) -> str:
    """バッチ別の原因の表と、工程・検査項目の内訳を文字列にする。

    Args:
        rows: バッチごとの集計結果（表示順）。

    Returns:
        Markdown の表と内訳。

    """
    head = ["バッチ", "修正", *(CAUSE_LABELS[c] for c in CAUSES), "lint で拾えた"]
    lines = ["| " + " | ".join(head) + " |", "|" + " --- |" * len(head)]
    total = BatchMisses("合計")
    for r in rows:
        cells = [r.batch, str(r.total), *(str(r.causes.get(c, 0)) for c in CAUSES)]
        cells.append(str(r.lint_catchable))
        lines.append("| " + " | ".join(cells) + " |")
        total.causes.update(r.causes)
        total.stages.update(r.stages)
        total.check_items.update(r.check_items)
        total.lint_catchable += r.lint_catchable
        total.auditor.update(r.auditor)
    if len(rows) > 1:
        cells = [
            "合計",
            str(total.total),
            *(str(total.causes.get(c, 0)) for c in CAUSES),
        ]
        cells.append(str(total.lint_catchable))
        lines.append("| " + " | ".join(cells) + " |")
    if total.stages:
        lines.append("")
        lines.append("見落とし・直しすぎを起こした工程:")
        lines.extend(f"  {k}: {v}" for k, v in total.stages.most_common())
    if total.auditor:
        lines.append("")
        lines.append(
            "直しすぎを change-auditor がどう扱ったか（kept=残した、adjusted=調整）:"
        )
        lines.extend(f"  {k}: {v}" for k, v in total.auditor.most_common())
    if total.check_items:
        lines.append("")
        lines.append("対応する検査項目（多い順）:")
        lines.extend(f"  {k}: {v}" for k, v in total.check_items.most_common(15))
    return "\n".join(lines)

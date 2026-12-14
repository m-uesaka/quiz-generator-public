#!/usr/bin/env python3
# /// script
# requires-python = ">=3.10"
# dependencies = ["pyyaml"]
# ///
"""LEARNINGS_active_detail.md から要点版を config/learnings_active.md に抽出する。

生成系エージェント（clip-scout / quiz-writer / quiz-rule-checker など）は毎サイクル
active ルールを読む必要があるが、`LEARNINGS_active_detail.md` にはヘッダー説明文が
付いており、`LEARNINGS.md` 本体には watch / graduated / expired / 統計表などバッチを
重ねるほど際限なく伸びる内容が別途ある。このスクリプトで active の各ルールの
見出し・適用条件・例外・検査担当だけを抜き出した小さいファイルを作り、エージェントには
そちらを読ませる（Before/After・理由は `LEARNINGS_active_detail.md` にだけ置く）。

source of truth は常に `LEARNINGS_active_detail.md`（索引表は `LEARNINGS.md` の
`## active` にある）。config/learnings_active.md は生成物なので手で編集しない。

使い方:
    uv run scripts/extract_active_learnings.py
"""

from __future__ import annotations

from quiz_generator.common import ROOT, load_settings
from quiz_generator.learnings import (
    DST,
    HEADER,
    SRC,
    condense,
    extract_active,
    graduation_candidates,
)


def main() -> None:
    """`LEARNINGS_active_detail.md` の要点版を `learnings_active.md` に書き出す。

    あわせて、再発回数が `graduate_to_guide_after` 以上なのに `graduated` へ
    移されていない「昇格漏れ」ルールがないかを機械的にチェックし、あれば警告する。
    """
    text = SRC.read_text(encoding="utf-8")
    body = condense(extract_active(text))
    DST.write_text(HEADER + body + "\n", encoding="utf-8")
    print(f"wrote {DST.relative_to(ROOT)}")

    threshold = load_settings().get("learnings", {}).get("graduate_to_guide_after", 4)
    candidates = graduation_candidates(text, threshold)
    if candidates:
        print()
        print(
            f"[WARN] 再発 {threshold} 回以上なのに active のままのルールがあります"
            "（graduated 昇格漏れの疑い）:"
        )
        for c in candidates:
            head = f"{c['id']} | {c['category']} | {c['summary']}"
            print(f"  - {head} (再発 {c['count']} 回)")
        print(
            "  → 内容が config/*.md のガイドに反映済みなら graduated へ移す"
            "（LEARNINGS.md 運用ルール・quiz-learner.md §4 参照）。"
            " まだガイドに書かれていなければ、書いた上で graduated に移す。"
        )


if __name__ == "__main__":
    main()

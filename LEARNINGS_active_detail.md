# LEARNINGS（active 全文アーカイブ）

`LEARNINGS.md` の `## active` セクションの索引表に対応する全文ブロックを保存するファイルです。
`LEARNINGS.md` 側には ID・カテゴリ・一行要約・初出・再発回数だけの表を残し、Before/After・理由・適用条件
などの全文はここに置く（`watch`/`expired` を `LEARNINGS_watch_detail.md` に、`graduated` を
`LEARNINGS_graduated.md` に退避しているのと同じ方式）。

**生成系エージェント（clip-scout/quiz-writer/quiz-rule-checker/quiz-change-auditor/quiz-final-editor）はこのファイルを
直接読まない。** 毎サイクル読むのは `config/learnings_active.md`（このファイルから自動生成される要点版）
であり、これは `scripts/extract_active_learnings.py` が再生成する。

更新は `quiz-learner`（`.claude/agents/quiz-learner.md`）が行う。新しい観測を active として追加するとき
（watch から昇格するときを含む）、既存 active ルールの再発を記録するとき、内容を書き換えるとき、
graduated へ落とすとき、いずれも `LEARNINGS.md` の索引表とこのファイルの全文ブロックを **両方**
更新する（片方だけ更新しない）。更新後は必ず `uv run scripts/extract_active_learnings.py` を実行し、
`config/learnings_active.md` を再生成する。

- watch → active: `LEARNINGS_watch_detail.md` から該当ブロックを削除し、全文をこのファイルの末尾に追記する。
  `LEARNINGS.md` 側は索引の行を `## watch` の表から `## active` の表に移す。
- active → graduated: このファイルから該当ブロックを削除し、全文を `LEARNINGS_graduated.md` の末尾に追記する。
  `LEARNINGS.md` 側は索引の行を `## active` の表から `## graduated` の表に移す（列が違うので詰め替える）。

ID の一意性チェック（既存の最大値 + 1 を決めるとき）は、このファイルと `LEARNINGS.md`・
`LEARNINGS_watch_detail.md`・`LEARNINGS_graduated.md` の4ファイルすべてを対象にする。書式は
`LEARNINGS.md` の「運用ルール」節にあるテンプレートに従う。

---

_(まだありません。最初の `/quiz-learn` 実行後に埋まります。)_

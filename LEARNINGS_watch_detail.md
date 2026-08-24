# LEARNINGS（watch / expired 全文アーカイブ）

`LEARNINGS.md` の `## watch` / `## expired` セクションの索引表に対応する全文ブロックを保存するファイルです。
`LEARNINGS.md` 側には ID・カテゴリ・一行要約・初出・再発回数だけの表を残し、Before/After・理由・適用条件
などの全文はここに置く。生成サイクル（clip-scout/quiz-writer/quiz-style-reviewer）では**参照不要**。

更新は `quiz-learner`（`.claude/agents/quiz-learner.md`）が行う。新しい watch 観測を追加するとき、
既存 watch ルールの再発を記録するとき、watch → active に昇格させるとき、watch → expired に落とすとき、
いずれも `LEARNINGS.md` の索引表とこのファイルの全文ブロックを **両方** 更新する（片方だけ更新しない）。

- watch → active: このファイルから該当ブロックを削除し、全文を `LEARNINGS_active_detail.md` の末尾に移す。
  `LEARNINGS.md` 側は索引の行を `## watch` の表から `## active` の表に移す。
- watch → expired: ブロックは削除せず `状態: expired` に書き換え、失効理由を一言添える。
  `LEARNINGS.md` 側は索引の行を `## watch` の表から `## expired` の表に移す。

ID の一意性チェック（既存の最大値 + 1 を決めるとき）は、このファイルと `LEARNINGS.md`・
`LEARNINGS_active_detail.md`・`LEARNINGS_graduated.md` の4ファイルすべてを対象にする。書式は
`LEARNINGS.md` の「運用ルール」節にあるテンプレートに従う。

---

_(まだありません。)_

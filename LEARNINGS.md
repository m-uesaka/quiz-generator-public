# LEARNINGS

人間が生成物を修正した内容から抽出したルール集。
作問エージェントが毎サイクル読むのはこのファイルではなく、active の要点版 `config/learnings_active.md`。
このファイル（運用ルールと索引表）を読むのは `quiz-learner` と人間。

## 運用ルール

- 更新は `/quiz-learn`（`.claude/skills/quiz-learn/SKILL.md`。実作業は `quiz-learner` サブエージェント）が行う。人間が直接書き足してもよい。
- 本体の `LEARNINGS.md` のほかに、生成サイクルでは参照不要の詳細を退避した4ファイルがある：`active` の全文は `LEARNINGS_active_detail.md`、`watch`／`expired` の全文は `LEARNINGS_watch_detail.md`、`graduated` の全文は `LEARNINGS_graduated.md`、「バッチ別更新履歴」は `LEARNINGS_history.md`。
- ルールには `R-NNNN` の連番 ID を振る。**ID は再利用しない**（削除したら欠番のまま）。ID の一意性は `LEARNINGS.md`・`LEARNINGS_active_detail.md`・`LEARNINGS_watch_detail.md`・`LEARNINGS_graduated.md` の4ファイルすべてを対象に確認する。
- 状態は 4 つ。
  - `watch` … 1 回だけ観測された修正。まだ一般化しない。
  - `active` … 再発したので生成時に必ず従うルール（`settings.yaml: promote_to_active_after` 回で昇格）。
  - `graduated` … `config/*.md` のガイド本体に反映済み、または別ルールへ統合済み（`superseded_by` に統合先を書く）。履歴として残すだけで、参照しなくてよい。
  - `expired` … `watch` のまま `settings.yaml: watch_expire_after_batches` バッチ以上再発しなかったルール。パターンとして定着しなかったとみなし、以後は参照しない（履歴としてのみ残す）。
- **`LEARNINGS.md` 本体にはどの状態も全文ブロックを置かない。** `active` の全文は `LEARNINGS_active_detail.md` に、`watch`／`expired` の全文は `LEARNINGS_watch_detail.md` に、`graduated` の全文は `LEARNINGS_graduated.md` に退避し、本ファイルにはそれぞれ索引の表（ID・カテゴリ・一行要約など）だけを置く。
  生成エージェント（clip-scout/quiz-writer/quiz-rule-checker/quiz-change-auditor/quiz-final-editor）が毎サイクル読むのは `active` の内容だけ（`config/learnings_active.md` 経由。`LEARNINGS_active_detail.md` から自動生成される）なので、本ファイルに全文まで置くと、バッチを重ねるほど際限なく肥大化し、`quiz-learner`（や人間）の読み込みコストも上がる。`quiz-learner` も、既存 `active` ルールとの照合が必要なとき以外は `LEARNINGS_active_detail.md` の全文を読まず、`LEARNINGS.md` の索引表と `grep` での該当ブロック検索で済ませてよい。
- 生成時は **`config/learnings_active.md`（active の要点版）だけ**を読めばよい。要点版には各ルールの見出し・`適用条件`・`例外`・`検査担当` だけが載る。`Before`／`After`・`理由` が必要なときだけ、`LEARNINGS_active_detail.md` をルール ID で grep する。watch は `/quiz-learn` 実行時のみ、`LEARNINGS_watch_detail.md` の該当 ID を参照する。
- 矛盾するルールがある場合、**新しい ID（大きい番号）を優先**する。古い方は `superseded_by` を書いて `graduated` に落とす。
- active が `max_active_rules` に達したら、`config/` のガイドへの昇格を優先する。似たルールの統合は、昇格できるルールが無いときの次善策とする（統合を重ねると1本が長くなるため）。
- watch のルールが `watch_expire_after_batches` バッチ以上再発しなければ `expired` に落とす（索引の行を `## watch` から `## expired` に移し、`LEARNINGS_watch_detail.md` 側の該当ブロックの `状態` を `expired` に書き換え、失効理由を一言添える。全文ブロック自体は削除しない）。
- **`graduated` への昇格漏れ検出は自動化されている。** `uv run scripts/extract_active_learnings.py` は実行のたびに、`LEARNINGS_active_detail.md` 内の各ルールの再発回数を `graduate_to_guide_after` と機械的に比較し、達しているのに `graduated` に移されていないルールがあれば `[WARN]` で一覧表示する。このスクリプトは `quiz-learner`・`quiz-batch` が毎回実行するため、対応は都度発生する（`[WARN]` が出たときの対処手順は `.claude/agents/quiz-learner.md` 参照）。ただし対応する `config/*.md` ガイドが存在しない運用・ツール連携ルール（`fact`／`clip` カテゴリの一部など）は、`[WARN]` に出続けていても意図的に active のまま残してよい。

### ルールエントリのフォーマット

`active`／`watch`／`expired` の全文ブロックは、置き場所（`LEARNINGS_active_detail.md` か `LEARNINGS_watch_detail.md` か）にかかわらず次の書式に統一する。

```
### R-NNNN | category | 一行でルールを要約する見出し
- 状態: watch|active|graduated|expired（昇格・降格の理由があれば括弧書きで一言）
- 初出: YYYY-MM-DD / batchNNN-NN
- 再発: N 回 (batchNNN-NN, batchNNN-NN, ...)
- Before: 修正前の実例（最大2件。3件以上あれば直近かつ最も典型的な2件だけ残す）
- After: 修正後の実例
- 理由: なぜその修正が入ったか
- 適用条件: 次にどう適用するか
- 例外: あれば1個だけ（複数の例外があるなら1つの段落にまとめる）
- 検査担当: 担当エージェント名
- superseded_by: なし|R-NNNN
```

**追記・例外は既存フィールドに書き直して統合する。「追記（日付）: 」を新しい行として積み増さない。**
新しい観測（再発・例外・訂正）が来たら、`適用条件` または `例外` を書き換えて最新の理解を1本にまとめる。
過去の版を本文に残す必要はない（変更の経緯は git history が持っている）。Before/After も同じ理由で
原則2件までに絞り、3件目以降の実例は「再発」欄の件数カウントには反映するが本文には書き写さない。

**`適用条件` は単独で読んで分かるように書く。** 生成エージェントが読む要点版には `Before`／`After`・`理由` が
載らないので、「上の例のように」など他のフィールドを指す書き方をしない。

## ルールのカテゴリ

| カテゴリ | 意味 | 主な検査担当 |
| --- | --- | --- |
| `fact` | 事実誤り・出典の質 | 人間（レビュー時）／個別依頼時のみ quiz-fact-checker |
| `unique` | 別解・一意性・criteria の不足 | quiz-adversarial-checker |
| `style` | 文体・語順・長さ・疑問詞 | quiz-rule-checker |
| `spoiler` | 問題文への答えの漏れ | quiz-rule-checker |
| `topic` | 題材選び・切り口の好み | clip-scout |
| `meta` | tags / spell / comments / criteria の書式 | quiz-final-editor |
| `clip` | クリップの読み方・補完の要否判断 | clip-scout |

---

## active

<!-- 全文は LEARNINGS_active_detail.md。ここには索引の表だけを置く。
     新規追加・全文更新は、この表の行と LEARNINGS_active_detail.md 側のブロックを両方更新する。
     watch から昇格したときは、LEARNINGS_watch_detail.md から全文ブロックを削除し
     LEARNINGS_active_detail.md の末尾に追記した上で、この表に1行足す（## watch の行は削除する）。
     active → graduated に昇格させるときは、この表の行と LEARNINGS_active_detail.md 側の
     ブロックを削除し、全文を LEARNINGS_graduated.md の末尾に書く
     （LEARNINGS.md の ## graduated には索引行を1行足す）。 -->

_(まだありません。最初の `/quiz-learn` 実行後に埋まります。)_

---

## watch

<!-- 全文は LEARNINGS_watch_detail.md。ここには索引の表だけを置く。
     新規追加・再発カウント更新は、この表の行と LEARNINGS_watch_detail.md 側のブロックを両方更新する。
     promote_to_active_after 回再発したら active へ昇格させ、この表の行と detail 側のブロックを削除して
     全文を LEARNINGS_active_detail.md の末尾に書き、LEARNINGS.md の ## active に索引行を1行足す。
     watch_expire_after_batches バッチ以上再発しなければ、この表の行を ## expired の表へ移し、
     detail 側のブロックは削除せず `状態: expired` に書き換える。 -->

_(まだありません。)_

---

## graduated

<!-- config/ のガイドに反映済み。参照不要。
     全文（理由・再発履歴）は LEARNINGS_graduated.md に退避済み。ここには索引の表だけを置く。
     新規に graduated 化するときは、全文を LEARNINGS_graduated.md の末尾に追記し、
     ここには1行だけ足す（watch/active 側の元エントリは削除する）。 -->

_(まだありません。)_

---

## expired

<!-- watch のまま watch_expire_after_batches バッチ以上再発しなかったルール。
     全文は LEARNINGS_watch_detail.md（該当ブロックの `状態` を expired に書き換えてある）。
     ここには索引の表だけを置く。生成・学習のどちらのサイクルでも参照不要（履歴用）。 -->

_(まだありません。)_

---

## 統計

`/quiz-learn` が毎回更新する。人間の修正がどこに集中しているかを見て、
どのエージェントのプロンプトを直すべきかを判断するために使う。

| バッチ | 生成数 | 無修正で通った数 | 修正された数 | 削除された数 | 主な修正カテゴリ |
| --- | --- | --- | --- | --- | --- |
| _(未集計)_ | | | | | |

詳しい経緯（どの修正でどのルールが新設・昇格したか）は `LEARNINGS_history.md` を参照。

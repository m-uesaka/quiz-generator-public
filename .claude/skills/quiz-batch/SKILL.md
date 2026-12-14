---
name: quiz-batch
description: Obsidian のクリップから1バッチ分（問題数は config/settings.yaml の target_accepted）のクイズを作る。題材探し→作問→別解検証→文体確認→ルール適合→変更の見直し→採否確定の1サイクルを回す（裏取りは通常省略し人間のレビュー時に行う）。「クイズを作って」「作問して」「1バッチ作って」と言われたときに使う。
argument-hint: "[ジャンルやテーマの指定（省略可）]"
allowed-tools: Read, Write, Edit, Bash, Grep, Glob, WebSearch, WebFetch, Task
---

# 1バッチ分のクイズを作る

作問サイクルを 1 回まわします。件数はすべて `config/settings.yaml` の `batch`
（`primary_candidates`＝本命、`backup_candidates`＝補欠、`target_accepted`＝目標採用数）に従います。
所要時間は件数にほぼ比例します。

**件数が多いとき（目安として10件を超えるとき）は、未使用クリップを重複のない組に分け、clip-scout 以降の
各工程を組ごとに並行で回してよい。** 工程7（`quiz-final-editor`）だけは、同じ `work/batchNNN.yaml` への
同時書き込みを避けるため直列にする。

## 0. 準備（毎回必ず行う）

```bash
uv run scripts/clip_index.py --rebuild
uv run scripts/registry.py rebuild
uv run scripts/extract_active_learnings.py
```

続けて以下を読む。**読まずに始めないこと。**

- `config/learnings_active.md`（active ルールの要点版。`LEARNINGS_active_detail.md` からの自動生成ファイル。
  サブエージェントにもこちらを読ませる。`LEARNINGS.md` 本体は人間が読む・`/quiz-learn` が更新する用で、
  watch / graduated / 統計まで含むため生成サイクルでは読まない）
- `config/quiz_question_style_guide.md`（問題文の構造・文体）
- `config/quiz_notation_rules.md`（answer/spell/criteria の表記ルール）
- `config/quiz_topic_taste_guide.md`（題材選びの好み）
- `config/quiz_topic_framing_guide.md`（切り口の型・情報の組み合わせ方）
- `config/settings.yaml`

  各サブエージェントは上記4ファイルのうち自分の工程に必要な範囲だけを読む
  （詳細は各 `.claude/agents/*.md` の「必読」）。ここでオーケストレーター自身が
  全文に目を通しておくのは、後工程の出力が方針からズレていないか判断できるようにするため。

`$ARGUMENTS` にジャンルやテーマの指定がある場合は、それを clip-scout に渡す。

## 1〜7. 各工程

各工程は Task ツールで対応するサブエージェントに委譲する。
**サブエージェントは互いに会話できない。** 前工程の出力を、次のエージェントへのプロンプトに
そのまま貼り付けて渡すこと（ファイルパス・URL・問題文の全文を省略しない）。
**例外は工程7（`quiz-final-editor`）への引き渡しだけ**（下記「工程7への引き渡しは確定レコードだけに絞る」参照）。

| # | エージェント | 入力 | 出力 |
| --- | --- | --- | --- |
| 1 | `clip-scout` | ジャンル指定 | 本命 `primary_candidates` 件＋補欠 `backup_candidates` 件の題材候補 |
| 2 | `quiz-writer` | 題材候補（全文） | 問題文ドラフト＋参考にした `sources`（URL） |
| 3 | `quiz-adversarial-checker` | ドラフト | 一意性判定と criteria |
| 4 | `quiz-style-reviewer` | ここまでの確定問題文 | 文体指摘と修正案＋**確定レコード**（pass/fix_to_passのみ） |
| 5 | `quiz-rule-checker` | 工程4の確定レコード | active ルール全件の適合表と変更点＋確定レコード |
| 6 | `quiz-change-auditor` | 工程3後の問題文（変更前）＋工程4の指摘欄＋工程5の変更点＋工程5の確定レコード | 変更ごとの残す／戻す／調整する＋**最終の確定レコード** |
| 7 | `quiz-final-editor` | 確定レコード一式（＋reject理由一覧） | `work/batchNNN.yaml` と採否 |

工程 3〜6 は前の工程の修正を反映してから次に渡す。
工程 3 で `reject` が出て本命が `primary_candidates` 件を割ったら、補欠候補を工程 2 から投入する。

- **工程5（rule-checker）は active ルールへの適合だけを見る。** 出力の「該当」と「対象外」を合わせて
  対象ルールの全件になっているかを、オーケストレーターが確かめる。足りなければ、抜けたルール ID を挙げて
  その候補だけ再実行させる。対象ルールの ID は見出し行から取る。

  ```bash
  awk '/^### R-/{id=$2} /^- 検査担当:.*quiz-(style-reviewer|rule-checker|writer)/{print id}' config/learnings_active.md
  ```

  **active ルールがまだ1つも無い間は、工程5を省いてよい。** その場合は、工程4の確定レコードの
  `verification` に `rule_checker: "pass（対象ルールなし）"` を足して工程6に渡す。
- **工程6（change-auditor）には、変更前の問題文を必ず渡す。** 工程3が出した修正後の問題文
  （修正が無ければ工程2のドラフト）を「変更前」とする。これが無いと直しすぎを判定できない。

### 字数はオーケストレーターが実測して渡す

エージェントが目測で申告する字数はずれやすい。工程2〜6の各出力の問題文は、次の工程に渡す前にスクリプトで数える。

```bash
uv run scripts/question_length.py "問題文1" "問題文2"
```

次の工程のプロンプトでは、候補ごとに `実測字数: 98字（ふりがなを除く）` の行を問題文のすぐ後に付ける。
エージェントの申告とずれていたら、実測値を正とする。

### 工程7への引き渡しは確定レコードだけに絞る（トークン節約）

工程 7（`quiz-final-editor`）は毎バッチで本命の全件分の判定結果を受け取るため、
工程2〜6の出力をすべてそのまま貼り付けると入力トークンが膨らみやすい。
工程7に渡すのは以下だけにする。

- `quiz-change-auditor` が候補ごとに出した**最終の確定レコード**（pass / fix_to_pass の候補のみ）
- reject になった候補は、どの工程で reject したかと一言理由だけ（詳しい検討過程は渡さない）

`quiz-writer` の草稿本文、「試した別解」「検証してほしい主張」などの検討過程・修正のやりとりは
工程7には転記しない。工程3〜6の間では引き続き必要な情報（問題文・criteria・sources 等）を
省略せず渡すこと。省略していいのは工程7への最終ハンドオフだけ。

### quiz-fact-checker は普段の1サイクルでは呼ばない

このプロジェクトは human-in-the-loop を前提にしており、事実の裏取りは人間がレビュー時
（`reviewed/batchNNN.yaml` を編集するとき）に行うか、複数バッチをまとめて後から行う想定。
毎バッチ律儀に裏取りすると時間がかかりすぎるため、通常サイクルでは省略する。

- 省略する代わりに、`quiz-writer` が出した `sources`（作問のために参照した URL。クリップ URL と
  web 補完先の両方）を必ず `work/batchNNN.yaml` の `meta.sources` にそのまま残し、
  人間がすぐ裏取りできるようにする。
- `quiz-writer` は「検証してほしい主張」がバッチ内で多い（半数以上、または裏取りが弱くなりがちな
  主張の型が2件以上重なる）場合、確定稿を出す前に自分で1〜2回の軽い WebSearch を行い、
  裏付けを試みる（`.claude/agents/quiz-writer.md` 手順4）。quiz-fact-checker を呼ぶほどではない
  軽量な自衛策であり、それでも裏取りできなかった主張は引き続き `sources` と共に人間のレビューに委ねる。
- `quiz-final-editor` は「fact-checker の pass」を採用条件にしない（下記の通り）。
- 明らかに怪しい主張（最上級表現・年号・因果関係など）に人間の目で気付いた場合や、
  人間から個別に指示があった場合は、その問題だけ `quiz-fact-checker` を呼んでよい。

#### 部分的な裏取り（誤りが残りやすい型だけ）

全件は裏取りしないが、次の型の手がかりを含む問題は、工程6が終わった時点で数え、
1〜2件なら `quiz-fact-checker` に渡すことを検討する。軽い WebSearch では細部まで確認しきれない型である。

- 人物の逮捕・処罰を手がかりにしている問題（どの行為が、何の罪に問われたのかで意味が変わる）
- 広く知られた逸話の細部に寄りかかっている問題（通説ほど細部がずれて伝わっている）

`fix_to_pass` の修正を反映したら、確定レコードの `verification.fact_checker` に結果を書いて工程7に渡す。

## 8. 完了報告

`quiz-final-editor` の報告をそのまま人間に返す。加えて、採用した各問題の `meta.sources`
（quiz-writer が参照した URL）を一覧で示す。**この sources が唯一の裏取り材料であり、
未検証であることを明示する。** 続けて次の 1 行を必ず添える。

```
人間のレビュー待ち（sources は未検証）: cp output/batchNNN.yaml reviewed/batchNNN.yaml して編集し、終わったら /quiz-learn batchNNN
```

## 注意

- 1 サイクルで作るのは `settings.yaml` の `target_accepted` 問まで。多く作ろうとしない。
- fact-checker を通していない前提で、`sources` が 1 件もない問題は不採用にする。問題数を埋めるために採用基準を下げない。
- クリップに書かれていない事実を「たぶんこうだろう」で補わない。web で確認するか、落とす。
- 途中で人間から中断の指示があれば、その時点までの結果を `work/` に書いてから止める。

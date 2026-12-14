# クイズ自動作問プロジェクト

このリポジトリは、**Obsidian に蓄積した web クリップを一次的な題材源として、日本語クイズ（1問1答）を大量に作成・裏取り・レビューする**ための Claude Code 作業用プロジェクトです。

## このプロジェクトの前提

- 題材は原則として `config/settings.yaml` の `clip_dir` 配下のクリップから探す。web を無目的に探索しない。
- **クリップは二次情報である。** クリップに書いてある内容をそのまま事実として採用してはならない。必ず一次情報で裏を取る。
- クリップだけでは問題が成立しない場合（年号・正式名称・現在の状況・数値などが欠けている場合）は WebSearch / WebFetch で補完する。補完した情報の出典は必ず記録する。
- 出力は `m-uesaka/quiz-yaml-go` のスキーマに準拠した YAML。
- 生成物は**人間が後で必ず修正する**前提。修正された内容は `LEARNINGS.md` に還流させ、次の生成で使う。

## 必読ファイル（作問を始める前に必ず読む）

1. `LEARNINGS.md` — 過去の人手修正から抽出したルール。**最優先で従う。**
   （作問サブエージェントは全文ではなく、active ルールの要点版（見出し・適用条件・例外・検査担当だけ）
   を自動生成した `config/learnings_active.md` を読む。トークン節約のため。中身の優先順位は同じ。
   有効なルールの全文は状態ごとに分けて退避してあり、`LEARNINGS.md` 本体には各状態の索引表だけが
   残る：active は `LEARNINGS_active_detail.md`、watch／失効済みは `LEARNINGS_watch_detail.md`、
   卒業済みは `LEARNINGS_graduated.md`。`LEARNINGS_active_detail.md` は `quiz-learner` が active
   ルールとの照合で必要なときだけ読み（通常は grep で該当ブロックだけ絞る）、それ以外は通常
   読まなくてよい。）
2. `config/quiz_question_style_guide.md` — 問題文の形式・文体の方針。
3. `config/quiz_notation_rules.md` — answer/spell欄の表記・criteria の書式ルール（旧・style guide §8）。
4. `config/quiz_topic_taste_guide.md` — 題材選びの好み。
5. `config/quiz_topic_framing_guide.md` — 切り口の型・情報の組み合わせ方（旧・topic guide §3,4）。
6. `config/settings.yaml` — パスや各種上限値。

これらはサブエージェントごとに必要な範囲だけを読む設計になっている（各エージェント定義の
「必読」を参照）。すべてを毎回全文読む前提ではない。
優先順位が競合した場合は `LEARNINGS.md` > `quiz_question_style_guide.md`/`quiz_notation_rules.md`
> `quiz_topic_taste_guide.md`/`quiz_topic_framing_guide.md` の順で従う。
LEARNINGS のルールは新しいものほど優先する。

## ディレクトリ

| パス | 役割 |
| --- | --- |
| `work/batchNNN.yaml` | 作業用。メタ情報（出典・検証ログ・採否）込み。エージェントが書く。 |
| `output/batchNNN.yaml` | 提出用。quiz-yaml-go スキーマ準拠。`scripts/export_yaml.py` が生成。**手で編集しない。** |
| `reviewed/batchNNN.yaml` | 人間が修正した版。`output/` をコピーして編集する。修正・削除の意図は下記「レビュー時の記法」で書き残す。 |
| `state/` | クリップ索引・既出レジストリ。スクリプトが管理する。手で編集しない。例外は `state/miss-batchNNN.yaml`（人手修正の原因の記録）で、`quiz-learner` が書く。 |
| `archive/` | 確定済みの問題群。 |
| `config/` | 作問方針。`learnings_active.md` は `LEARNINGS_active_detail.md` からの自動生成物（手で編集しない）。`genre_targets.yaml` はジャンルの統制語彙と配分目標、`subtag_aliases.yaml` はサブタグの正規化表。 |

## レビュー時の記法（人間 → エージェント）

`reviewed/batchNNN.yaml` を人間が編集するとき、**なぜそう直したのか**を `comments` に書き残す。
これが `/quiz-learn`（`quiz-learner`）の一次情報になる。

| 記法 | 使う場面 | 書き方 |
| --- | --- | --- |
| `【レビュー】理由…` | 問題文・criteria などを**直した**とき | 修正した項目の `comments` に1行足す |
| `【削除】理由…` | その問題を**不採用にした**とき | **項目は消さず**、`comments` の先頭に1行足す |

```yaml
- question: ○○を著した人物は誰でしょう？
  answer: △△
  comments:
    - 【削除】題材の知名度に対して限定条件が細かすぎる。
    - （元からあった comments はそのまま）
```

項目ごと消すと「落ちた」という事実しか残らず、`quiz-learner` は理由を推測するしかなくなる。
注記はスクリプトが次のように扱うので、提出用 YAML には出ない。

- `review_diff.py` / `extract_changed_meta.py` … `【削除】` 付きの項目を `removed` とし、理由を `drop_reason` に載せる。
- `export_yaml.py` … `【削除】` 付きの項目を除外し（`--include-rejected` でも出さない）、注記の行を comments から落とす。

## スクリプト

すべて `uv run scripts/xxx.py`（または `python3 scripts/xxx.py`、PyYAML 必須）で動く。

```bash
uv run scripts/clip_index.py --rebuild        # Obsidian のクリップを索引化
uv run scripts/clip_index.py --unused -n 30   # まだ使っていないクリップを列挙（使用済みタグ付きは自動除外）
uv run scripts/clip_index.py --mark-used "クリップ"  # 個別に使用済みタグを付ける（通常は export_yaml.py が自動で行う）
uv run scripts/registry.py rebuild            # 既出レジストリを再構築
uv run scripts/registry.py check "答え"        # 既出かどうか判定（終了コード 1 で既出）
uv run scripts/registry.py stats              # ジャンル配分と目標の差分、サブタグの系統ごとの件数
uv run scripts/question_length.py "問題文"     # 問題文の字数（ふりがなを除く）
uv run scripts/lint_questions.py work/batch001.yaml   # 字数・答えの漏れ・書式の機械的な検査（error で終了コード 1）
uv run scripts/check_tags.py check --target work      # 第1タグが統制語彙に入っているか検査（fix で修正）
uv run scripts/check_tags.py subtags-check --target all   # サブタグの表記ゆれを列挙（subtags-fix で修正）
uv run scripts/export_yaml.py work/batch001.yaml -o output/batch001.yaml
uv run scripts/review_diff.py output/batch001.yaml reviewed/batch001.yaml -o state/diff-batch001.yaml
uv run scripts/miss_stats.py                 # 人手修正の原因（見落とし・直しすぎなど）をバッチ別に集計
uv run scripts/extract_active_learnings.py   # active ルールの要点版を config/learnings_active.md に抽出
uv run scripts/select_questions.py pick -n 100   # 確定済みの問題から出題セットを選ぶ（/quiz-select）
uv run pytest                                # スクリプトのテスト
```

## 禁止事項

- `output/` を手で編集すること（`work/` を直して再エクスポートする）。
- `config/learnings_active.md` を手で編集すること（`LEARNINGS_active_detail.md` を直して `extract_active_learnings.py` を再実行する）。
- `tags` の第1要素に `config/genre_targets.yaml` の `vocabulary` にない語を書くこと（細かい分野名は第2要素以降に置く）。
- 裏取りできていない主張を問題文に入れること。
- 問題文に答え（およびその一部・読み・言い換え）を漏らすこと。
- `state/registry.yaml` を LLM が直接書き換えること（必ずスクリプト経由）。
- 同一クリップから同一バッチ内に複数問を作ること。
- `reviewed/` で問題を落とすときに、理由を書かずに項目ごと消すこと（`【削除】` 注記を使う）。
- LEARNINGS.md のルールを「今回は例外」として黙って破ること。破る必要があるなら `work/` の `meta.notes` に理由を書く。

## 典型的な1サイクル

1. `clip-scout` が未使用クリップから題材候補を出す（件数は `config/settings.yaml` の `batch`）
2. `quiz-writer` が問題文ドラフトを作る
3. `quiz-adversarial-checker` が別解を潰し `criteria` を埋める
4. `quiz-style-reviewer` がスタイルガイドに沿って文体を見る
5. `quiz-rule-checker` が active な LEARNINGS ルールを全件当てる
6. `quiz-change-auditor` が 4・5 の変更を見直し、直しすぎを戻す
7. `quiz-final-editor` が採否を決め `work/batchNNN.yaml` に確定、`lint_questions.py`・`export_yaml.py`・`registry.py rebuild` を実行

`quiz-fact-checker` による一次情報の裏取りは通常サイクルには含まない。人間のレビュー時
（`reviewed/batchNNN.yaml` を編集するとき）か、個別に依頼されたときに実行する。
例外として、誤りが残りやすい型の手がかりを含む問題だけ、サイクル内で呼ぶことがある（`quiz-batch` の「部分的な裏取り」）。

詳細は `.claude/skills/quiz-batch/SKILL.md` を参照。

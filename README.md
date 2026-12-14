# quiz-generator

*The English version of this README is here: [English version](docs/README.en.md)*

Claude Code で、**Obsidian に溜めた web クリップから日本語クイズを自動作問する**ための作業用リポジトリ雛形です。

このリポジトリは[AIによるクイズの自動作問](https://note.com/alocasia011/n/n11581c6e4dc7?sub_rt=share_pw)を参考にしていますが，以下の点が異なります．

参考にした仕組み（Codex + 6エージェント）からの主な変更点:

| | 参考記事 | このリポジトリ |
| --- | --- | --- |
| 題材源 | web から自動探索 | **Obsidian のクリップ**（不足分だけ web で補完） |
| 実行環境 | Codex CLI + TOML | **Claude Code の Skills + Subagents** |
| 出力形式 | JSONL | **quiz-yaml-go スキーマの YAML** |
| 人手修正 | 選定ソフトで採否 | 修正差分を **`LEARNINGS.md`** に還流して次の生成に効かせる |

## セットアップ

```bash
# 1. このディレクトリを好きな場所に置いて git 管理下にする
git init && git add -A && git commit -m "init"

# 2. クリップの場所を設定
$EDITOR config/settings.yaml   # paths.clip_dir を自分の Obsidian のパスに

# 3. 索引を作る（PyYAML / typer が必要。uv があれば依存は自動で入る）
uv run scripts/clip_index.py --rebuild
uv run scripts/clip_index.py --unused -n 20

# 4. quiz-yaml-go を用意（バリデーションと変換に使う）
go install github.com/m-uesaka/quiz-yaml-go/v2@v2.0.0   # v2 からモジュールのパスに /v2 が付く

# 5. Claude Code を起動
claude
```

`scripts/*.py` は各ファイル冒頭に PEP 723 のインラインメタデータ（`pyyaml` / `typer`）を持っているため、
`uv run scripts/xxx.py` と打つだけで依存関係が自動解決されます。`uv sync` を事前に実行する必要はありません。

### ローカル環境（pyproject.toml）

エディタの補完・型チェックを効かせたい、`uv run` を毎回打たずに使いたい、lint / test を回したい、
という場合はリポジトリ直下の `pyproject.toml` から仮想環境を作れます（Python 3.12 以上が必要）。

```bash
uv sync                          # .venv を作成し、pyyaml / typer と dev 依存（pytest, ruff）を入れる
source .venv/bin/activate        # 以後 uv run なしで python3 scripts/xxx.py が動く

uv run ruff check .              # lint（pyproject.toml の [tool.ruff.lint] 設定を使う）
uv run pytest                    # テスト（tests/）
```

`uv` を使わず素の `pip` で動かす場合は `pip install pyyaml typer` してから
`python3 scripts/clip_index.py ...` としてください。

> サブエージェントは起動時にしか読み込まれません。`.claude/agents/` を編集したら Claude Code を再起動してください。

## 使い方

```
> /quiz-batch                      # 1バッチ（既定4問）作る
> /quiz-batch 地理と歴史で           # ジャンルを指定して作る
> /quiz-long-runner 今日の23時まで    # 時間を切って連続作問
> /quiz-long-runner 続きから
> /quiz-learn batch003             # 人手修正を LEARNINGS.md に反映
> /quiz-export all csv             # まとめて書き出し
> /quiz-select 100 csv             # 確定済みの問題から出題セットを100問選ぶ
```

## 1サイクルの流れ

```
Obsidian のクリップ
      │
      ▼
① clip-scout              未使用クリップから題材候補（件数は settings.yaml。既出チェック済み）
      ▼
② quiz-writer             問題文ドラフト（LEARNINGS + スタイルガイド適用）
      ▼
③ quiz-adversarial-checker 別解潰し → criteria (ok/ng/repeat) 確定
      ▼
④ quiz-style-reviewer     文体・ネタバレ
      ▼
⑤ quiz-rule-checker       LEARNINGS の active ルールを全件確認
      ▼
⑥ quiz-change-auditor     ④⑤の変更を見直し、直しすぎを戻す
      ▼
⑦ quiz-final-editor       採否確定 → work/batchNNN.yaml
      ▼
   lint_questions.py（機械的な検査）→ export_yaml.py → output/batchNNN.yaml （quiz-yaml-go スキーマ準拠）
      ▼
   人間が cp して reviewed/batchNNN.yaml を編集
      ▼
   /quiz-learn → review_diff.py → LEARNINGS.md 更新 → ①に戻る
```

一次情報での裏取り（`quiz-fact-checker`）は通常サイクルには含まれません。人間のレビュー時
（`reviewed/batchNNN.yaml` を編集するとき）か、個別に依頼したときに動きます
（誤りが残りやすい型の手がかりを含む問題だけ、サイクル内で呼ぶことがあります）。

agentsの詳細は[リポジトリ全体構造](./docs/architecture.md)を参照してください。

## ファイルの役割

| パス | 役割 |
| --- | --- |
| `CLAUDE.md` | プロジェクト全体の方針。Claude Code が毎回読む |
| `LEARNINGS.md` | **人手修正から抽出したルール。生成時に最優先で参照される** |
| `config/quiz_question_style_guide.md` | 問題文の形式・文体（要カスタマイズ） |
| `config/quiz_notation_rules.md` | answer/spell/criteria の表記ルール（要カスタマイズ） |
| `config/quiz_topic_taste_guide.md` | 題材選びの好み（要カスタマイズ） |
| `config/quiz_topic_framing_guide.md` | 切り口の型・情報の組み合わせ方（要カスタマイズ） |
| `config/settings.yaml` | パス・上限値・しきい値 |
| `config/genre_targets.yaml` | ジャンルの統制語彙と配分目標（要カスタマイズ） |
| `config/subtag_aliases.yaml` | サブタグの正規化表と集計用の系統（記入例入り。不要なら削除可） |
| `.claude/skills/*/SKILL.md` | `/quiz-batch` などのコマンド本体 |
| `.claude/agents/*.md` | 9体のサブエージェント定義 |
| `scripts/*.py` | 索引・重複判定・変換・差分抽出・検査（LLM に任せない処理） |
| `templates/quiz_csv.tmpl` | CSV 出力用の quiz-yaml-go テンプレート |
| `tests/` | スクリプトのテスト |
| `work/` | メタ情報つきの作業ファイル。エージェントが書く |
| `output/` | 提出用 YAML。スクリプトが生成。手で触らない |
| `reviewed/` | 人間が修正した版。修正・削除の理由を注記で書き残す（下記「レビュー時の記法」） |
| `examples/` | 各ファイルのサンプル |

## 自分用ガイドの作り方（これをやると質が大きく変わります）

`config/` に入っている 4 つのガイド（`quiz_question_style_guide.md` / `quiz_notation_rules.md` /
`quiz_topic_taste_guide.md` / `quiz_topic_framing_guide.md`）は一般的な叩き台です。
あなたの作問を再現させるには、**自分の過去問を使って作り直す**のが最も効きます。
各ファイルは対応するサブエージェントだけが読む設計になっているので（`.claude/agents/*.md` 参照）、
まずは大枠の2ジャンル（文章の構造・文体／題材と切り口）で作り、
内容が肥大化してきたら実務的な表記ルール（ふりがな・spell・criteria）や
切り口の型を別ファイルに分けると、各サブエージェントが読む量を抑えられます。

1. 普段どおり自分で作った問題を Claude に投げ、事実確認・日本語の自然さ・別解の有無・
   ネタバレの有無を指摘させる。
2. 指摘を見ながら、自分でも修正案を出す。**「どこを直したか」「なぜその表現を避けたか」
   「どの情報を足すと答えが一意になるか」を毎回言語化する**（これがログになる）。
3. 50〜100 問ぶん溜まったら、次のように依頼して 2 つのガイドを生成し直す。

```
これまでのやりとりを分析して、私が作るような問題文をあなた一人で作れるようにするための
md ファイルを作ってください。題材ではなく、問題文の構造的なスタイルに絞ってください。
（1問1答、文章形式、ネタバレ厳禁、全体で答えが一意に確定すること）
→ config/quiz_question_style_guide.md に保存
```

```
次に、私がこれまで作ってきた題材・切り口の観点から、私の作問を再現できる情報を
別の md ファイルにまとめてください。形式ではなく、題材選び、切り口、情報の組み合わせ方に
注目してください。
→ config/quiz_topic_taste_guide.md に保存
```

ガイドが肥大化してきたら、`config/quiz_question_style_guide.md` の中の
「answer/spell欄・criteria の書式」だけを `config/quiz_notation_rules.md` に、
`config/quiz_topic_taste_guide.md` の中の「切り口の型・情報の組み合わせ方」だけを
`config/quiz_topic_framing_guide.md` に、それぞれ切り出すと良いです
（本リポジトリでの分割例も参考にしてください）。

これをやる時間がない場合でも、`/quiz-learn` を数バッチ回せば `LEARNINGS.md` に
同等の情報が自然に溜まっていきます。

## LEARNINGS の育ち方

```
1回目の修正      → watch に記録（まだ一般化しない）
2回目の同種修正  → active に昇格（以後すべての生成で強制される）
5回定着          → config/*.md 本体に昇格、LEARNINGS からは graduated へ
```

閾値は `config/settings.yaml` の `learnings` セクションで変えられます。
`active` が増えすぎるとプロンプトが肥大化して逆に効かなくなるので、
`max_active_rules`（既定 40）に達したら、ガイドへの昇格か統合を行うようになっています。

## スクリプト

```bash
uv run scripts/clip_index.py --rebuild             # クリップ索引を作る
uv run scripts/clip_index.py --unused -n 30 --tag 技術
uv run scripts/registry.py rebuild                 # 既出レジストリ再構築
uv run scripts/registry.py check "南部鉄器"          # 既出なら exit 1
uv run scripts/registry.py stats                   # ジャンル配分と目標の差分、サブタグの系統
uv run scripts/check_tags.py check --target all    # 第1タグが統制語彙に入っているか検査
uv run scripts/lint_questions.py work/batch001.yaml   # 機械的な検査（error で exit 1）
uv run scripts/export_yaml.py work/batch001.yaml -o output/batch001.yaml
uv run scripts/review_diff.py output/batch001.yaml reviewed/batch001.yaml -o state/diff-batch001.yaml
uv run scripts/miss_stats.py                       # 人手修正の原因をバッチ別に集計
uv run scripts/select_questions.py pick -n 100     # 出題セットを選ぶ
```

重複判定・スキーマ変換・差分抽出は**意図的に LLM にやらせていません**。
LLM が「たぶん既出じゃない」と判断すると事故るためです。

## クリップの frontmatter

`scripts/clip_index.py` は Obsidian Web Clipper 系の frontmatter を想定しています。

```yaml
---
title: 記事タイトル
source: https://example.com/article
created: 2026-07-01
tags: [工芸, 岩手]
---
```

キー名が違う場合は `config/settings.yaml` の `clip_frontmatter_keys` に自分のキーを足してください。

## レビュー時の記法

`reviewed/batchNNN.yaml` を直すときは、**なぜそう直したか**を `comments` に書き残します。
これが `/quiz-learn` の一次情報になります（詳細は [`CLAUDE.md`](CLAUDE.md) の「レビュー時の記法」）。

```yaml
- question: ○○を著した人物は誰でしょう？
  answer: △△
  comments:
    - 【削除】題材の知名度に対して限定条件が細かすぎる。
- question: □□で知られる都市はどこでしょう？
  answer: ▽▽
  comments:
    - 【レビュー】限定を先に置いて語順を整えた。
```

- `【レビュー】理由…` … 直した理由。修正した項目の `comments` に足す。
- `【削除】理由…` … 落とした理由。**項目は消さず**に `comments` の先頭へ足す。
  項目ごと消すと「落ちた」という事実しか残らず、学習側が理由を推測するしかなくなります。

注記と `【削除】` のついた問題は、`export_yaml.py` が提出用 YAML から除きます。

## 機械的な検査を自分用に足す

`scripts/lint_questions.py` は、1つの疑問文になっているか・字数・答えの漏れ・spell と criteria の書式だけを
検査します。読点の種類や表記の統一など、自分のルールのうち機械的に判定できるものは
`scripts/quiz_generator/lint.py` の `lint_question_text` に足してください。

## 運用上の注意

- クリップが尽きたらエージェントは停止します。web を勝手に漁らせない設計です。
- 採用した問題のクリップには、エクスポート時に使用済みタグ（`paths.used_tag`）が付き、以後は候補に出ません。
  **クリップ本体の frontmatter を書き換える**ので、避けたい場合は `export_yaml.py` に `--no-mark-used` を付けてください。
  タグ付けが漏れた場合も、同じクリップから作る問題は既定で 2 問までです（`limits.max_questions_per_clip`）。
- 生成された問題は**必ず人間が確認してから使ってください**。裏取り工程を入れてはいますが、
  誤りは残ります。特に年号・数値・「世界初」の類は自分の目で確認することをおすすめします。
- 同じ仕組みを他人が組むと似た問題が出る可能性があります（参考記事でも指摘されている懸念です）。
  自分のクリップを題材にするこの構成は、その点では有利なはずです。

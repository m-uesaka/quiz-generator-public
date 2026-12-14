# リポジトリ全体構造

*The English version is here: [English version](architecture.en.md)*

このドキュメントは、`quiz-generator`（クイズ自動作問プロジェクト）のディレクトリ構成・処理フロー・
Claude Code の Skills / Subagents の役割分担をまとめたものです。プロジェクトの方針そのものは
[`CLAUDE.md`](../CLAUDE.md) が正、運用の詳細は [`README.md`](../README.md) が正です。このドキュメントは
両者を俯瞰しやすくするための補助資料です。

## 1. このリポジトリがやっていること

Obsidian に溜めた web クリップを一次的な題材源として、日本語の 1問1答クイズを

1. 題材選定 → 2. 作問 → 3. 別解検証 → 4. 文体確認 → 5. 採否確定

という 5 段階のサブエージェント連携で生成し、人間のレビューで確定させ、その修正内容を
`LEARNINGS.md` に還流して次回以降の生成品質を上げていく、という自己改善ループを回すための
作業用リポジトリです。事実確認（裏取り）は通常サイクルには含まれず、人間のレビュー時か、
個別依頼時にのみ `quiz-fact-checker` が担当します。

## 2. ディレクトリ構成

```
quiz-generator/
├── CLAUDE.md                     # プロジェクト全体の方針（最優先で読まれる）
├── README.md                     # セットアップ・使い方
├── LEARNINGS.md                  # 各状態（active/watch/graduated/expired）の索引表
├── LEARNINGS_active_detail.md    # active ルールの全文（source of truth）
├── LEARNINGS_watch_detail.md     # watch / expired ルールの全文
├── LEARNINGS_graduated.md        # graduated ルールの全文
├── LEARNINGS_history.md          # バッチ別更新履歴
├── past_questions.yaml           # 過去問（既出判定の対象）
│
├── .claude/
│   ├── agents/*.md                # 9体のサブエージェント定義
│   └── skills/*/SKILL.md          # /quiz-batch 等のスラッシュコマンド本体
│
├── config/
│   ├── settings.yaml               # パス・上限値・しきい値
│   ├── learnings_active.md         # active ルールの要点版（自動生成・編集禁止）
│   ├── quiz_question_style_guide.md  # 問題文の形式・文体方針
│   ├── quiz_notation_rules.md        # answer/spell/criteria の表記ルール
│   ├── quiz_topic_taste_guide.md     # 題材選びの好み
│   ├── quiz_topic_framing_guide.md   # 切り口の型・情報の組み合わせ方
│   ├── genre_targets.yaml            # ジャンルの統制語彙と配分目標
│   └── subtag_aliases.yaml           # サブタグの正規化表と集計用の系統
│
├── scripts/
│   ├── *.py                        # CLI本体（typer）。索引化・重複判定・変換・差分抽出
│   └── quiz_generator/*.py         # 上記から import される共通ロジック（common.py 等）
│
├── templates/quiz_csv.tmpl         # CSV 出力用の quiz-yaml-go テンプレート
├── tests/                          # スクリプトのテスト
│
├── work/batchNNN.yaml              # 作業用（出典・検証ログ・採否込み）。エージェントが書く
├── output/batchNNN.yaml            # 提出用。quiz-yaml-go スキーマ準拠。手で編集しない
├── reviewed/batchNNN.yaml          # 人間が output/ をコピーして修正した版
├── archive/                        # 確定済みの問題群
├── state/                          # クリップ索引・既出レジストリ・差分。スクリプトが管理
└── examples/                       # 各ファイル形式のサンプル
```

| パス | 役割 | 誰が書くか |
| --- | --- | --- |
| `work/batchNNN.yaml` | メタ情報（出典・検証ログ・採否）込みの作業ファイル | `quiz-final-editor` |
| `output/batchNNN.yaml` | quiz-yaml-go スキーマ準拠の提出用 YAML | `scripts/export_yaml.py`（自動生成） |
| `reviewed/batchNNN.yaml` | 人間が修正した版（理由を `【レビュー】`／`【削除】` 注記で `comments` に残す。`CLAUDE.md`「レビュー時の記法」） | 人間 |
| `state/*.yaml` | クリップ索引・既出レジストリ・差分 | `scripts/*.py`（自動生成） |
| `state/miss-batchNNN.yaml` | 人手修正の原因の記録 | `quiz-learner` |
| `archive/` | 確定済みの問題群 | 人間 / スクリプト |
| `config/learnings_active.md` | `LEARNINGS_active_detail.md` の要点版 | `scripts/extract_active_learnings.py`（自動生成） |

## 3. 1サイクルの全体フロー

クリップの取得から `LEARNINGS.md` への還流までを1周とすると、以下のようになります。

```mermaid
%%{init: {'theme': 'base', 'themeVariables': {'background': '#ffffff', 'primaryColor': '#ffffff', 'primaryTextColor': '#111111', 'primaryBorderColor': '#333333', 'lineColor': '#333333', 'secondaryColor': '#f5f5f5', 'tertiaryColor': '#ffffff', 'textColor': '#111111'}}}%%
flowchart TD
    subgraph SRC["題材源"]
        CLIP[("Obsidian\nweb クリップ")]
    end

    CLIP --> IDX["clip_index.py --rebuild\n(未使用クリップの索引化)"]
    IDX --> SCOUT

    subgraph CYCLE["quiz-batch サイクル（サブエージェント連携）"]
        direction TB
        SCOUT["① clip-scout\n題材候補"]
        WRITER["② quiz-writer\n問題文ドラフト"]
        ADV["③ quiz-adversarial-checker\n別解潰し・criteria確定"]
        STYLE["④ quiz-style-reviewer\n文体・ネタバレ"]
        RULE["⑤ quiz-rule-checker\nactiveルールの全件確認"]
        AUDIT["⑥ quiz-change-auditor\n直しすぎを戻す"]
        EDIT["⑦ quiz-final-editor\n採否確定・lint"]
        SCOUT --> WRITER --> ADV --> STYLE --> RULE --> AUDIT --> EDIT
    end

    EDIT -->|"registry.py rebuild"| REG[("state/registry.yaml\n既出レジストリ")]
    EDIT --> WORKFILE["work/batchNNN.yaml"]
    WORKFILE -->|"export_yaml.py"| OUTPUT["output/batchNNN.yaml\n（提出用・手編集禁止）"]
    OUTPUT -->|"人間が cp して編集"| REVIEWED["reviewed/batchNNN.yaml"]

    REVIEWED -->|"/quiz-learn"| LEARNER["quiz-learner\n(Task で委譲)"]
    LEARNER -->|"review_diff.py"| DIFF["state/diff-batchNNN.yaml"]
    DIFF --> LEARN["LEARNINGS.md ＋\nLEARNINGS_*_detail.md 更新"]
    LEARN -->|"extract_active_learnings.py"| ACTIVE["config/learnings_active.md"]
    ACTIVE -.次サイクルで参照.-> SCOUT
    ACTIVE -.次サイクルで参照.-> WRITER
    ACTIVE -.次サイクルで参照.-> RULE
    ACTIVE -.次サイクルで参照.-> AUDIT
    ACTIVE -.次サイクルで参照.-> EDIT

    FACT["quiz-fact-checker\n（通常サイクル外・個別依頼のみ）"]
    REVIEWED -.任意で事実確認を依頼.-> FACT
    WORKFILE -.任意で事実確認を依頼.-> FACT
```

**ポイント**

- 通常サイクル（`/quiz-batch`）は①〜⑦の7エージェントで完結し、`quiz-fact-checker` は原則として含まれません。
  一次情報の裏取りは意図的に省略し、人間のレビュー時か個別依頼時に実行します（誤りが残りやすい型の手がかりを
  含む問題だけ、サイクル内で呼ぶことがあります）。
- 文章確認（④）とルール確認（⑤）を分けているのは、1つの工程にまとめるとルールの当て漏れが起きやすいためです。
  ⑥は、レビュー工程が規則を当てすぎて文を悪くするのを防ぎます。
- 問題文の字数は LLM の目測に頼らず、`question_length.py` で数えて次の工程に渡します。
- `output/` と `config/learnings_active.md` はどちらも自動生成物であり、手で編集してはいけません
  （元になる `work/` や `LEARNINGS.md` を直して再生成します）。
- 既出判定・スキーマ変換・差分抽出は LLM に判断させず、すべて `scripts/*.py` が機械的に行います
  （LLM の「たぶん既出じゃない」判断による事故を避けるため）。

## 4. サブエージェントの役割分担

各サブエージェント（`.claude/agents/*.md`）は担当領域が明確に分離されており、前工程の結果を
信頼して自分の観点だけに集中します。

```mermaid
%%{init: {'theme': 'base', 'themeVariables': {'background': '#ffffff', 'primaryColor': '#ffffff', 'primaryTextColor': '#111111', 'primaryBorderColor': '#333333', 'lineColor': '#333333', 'secondaryColor': '#f5f5f5', 'tertiaryColor': '#ffffff', 'textColor': '#111111'}}}%%
flowchart TD
    classDef agent fill:#eef,stroke:#448,stroke-width:1px;
    classDef optional fill:#fee,stroke:#a44,stroke-width:1px,stroke-dasharray: 4 3;
    classDef store fill:#efe,stroke:#484,stroke-width:1px;

    CFG[("config/learnings_active.md\nstyle_guide / taste_guide")]:::store

    A["clip-scout\n📚 題材選定\n（問題文は作らない）"]:::agent
    B["quiz-writer\n✍️ 問題文ドラフト作成\n（裏取りはしない）"]:::agent
    C["quiz-adversarial-checker\n🕵️ 別解の有無を検証\ncriteria(ok/ng/repeat)確定"]:::agent
    D["quiz-style-reviewer\n📝 文体・ネタバレを検査"]:::agent
    G["quiz-rule-checker\n📏 activeルールを全件確認"]:::agent
    H["quiz-change-auditor\n↩️ 変更を見直し、\n直しすぎを戻す"]:::agent
    E["quiz-final-editor\n✅ 採否確定・\nwork/batchNNN.yaml書き出し\nregistry更新"]:::agent
    F["quiz-fact-checker\n🔍 一次情報での裏取り\n（個別依頼時のみ・通常は不使用）"]:::optional

    CFG --> A
    CFG --> B
    CFG --> D
    CFG --> G
    CFG --> H
    CFG --> E

    A -->|"題材候補（クリップ根拠）"| B
    B -->|"問題文ドラフト＋sources"| C
    C -->|"criteria確定・一意性OK"| D
    D -->|"指摘・確定レコード"| G
    G -->|"変更点・確定レコード"| H
    H -->|"最終の確定レコード"| E
    E -->|"個別/バッチ依頼"| F
    F -.裏取り結果.-> E
```

| エージェント | 見ている観点 | 見ていない観点（前後工程に委ねる） |
| --- | --- | --- |
| `clip-scout` | 未使用クリップからの題材の筋の良さ、既出でないか | 問題文そのもの |
| `quiz-writer` | 1問1答として成立する問題文の組み立て | 事実の正確性、別解の有無 |
| `quiz-adversarial-checker` | 答えが一意に定まるか（別解潰し） | 事実の正誤そのもの（気付いたら指摘はする） |
| `quiz-style-reviewer` | 文体・語順・長さ・ネタバレ（スタイルガイド） | 事実と一意性（前工程が担保済み前提）、active ルールへの適合 |
| `quiz-rule-checker` | active ルールを1つずつすべて当てた適合 | 文体全般（前工程が確認済み前提） |
| `quiz-change-auditor` | 前2工程の変更が本当に要るものだったか | 新しい改善（変更を戻す・調整するだけ） |
| `quiz-final-editor` | 全レビュー結果を突き合わせた採否判定 | 各レビューの検討過程そのもの（間引かれて渡らない） |
| `quiz-fact-checker` | 一次情報による事実の裏取り | 採否そのものの判断（裏取り結果を渡すのみ、決定は `quiz-final-editor` に委ねる） |

## 5. Skills（スラッシュコマンド）とエージェントの関係

`.claude/skills/*/SKILL.md` がユーザー向けのコマンドで、内部で `Task` ツールを使い上記の
サブエージェントを順番に呼び出します。

```mermaid
%%{init: {'theme': 'base', 'themeVariables': {'background': '#ffffff', 'primaryColor': '#ffffff', 'primaryTextColor': '#111111', 'primaryBorderColor': '#333333', 'lineColor': '#333333', 'secondaryColor': '#f5f5f5', 'tertiaryColor': '#ffffff', 'textColor': '#111111'}}}%%
flowchart TD
    U(("ユーザー"))

    U -->|"/quiz-batch [ジャンル指定]"| SB["quiz-batch\n1バッチ分のサイクルを1回実行"]
    U -->|"/quiz-long-runner [終了条件]"| SL["quiz-long-runner\nquiz-batchを終了条件まで繰り返す"]
    U -->|"/quiz-learn [batchID]"| SN["quiz-learn\n人手修正の差分をLEARNINGSへ反映"]
    U -->|"/quiz-export [対象] [形式]"| SE["quiz-export\nreviewed/を統合しCSV/HTML/MDへ変換"]
    U -->|"/quiz-select [問題数] [形式]"| SS["quiz-select\n確定済みの問題から出題セットを選ぶ"]

    SL -->|"内部で繰り返し呼ぶ"| SB
    SB -->|"Task"| AGENTS["clip-scout → quiz-writer →\nquiz-adversarial-checker →\nquiz-style-reviewer → quiz-rule-checker →\nquiz-change-auditor → quiz-final-editor"]

    SN -->|"Task"| LEARNER2["quiz-learner"]
    LEARNER2 --> DIFFSCRIPT["review_diff.py"]
    DIFFSCRIPT --> LEARNMD["LEARNINGS.md ＋\nLEARNINGS_*_detail.md"]
    LEARNMD --> ACTIVESCRIPT["extract_active_learnings.py"]
    ACTIVESCRIPT --> ACTIVEMD["config/learnings_active.md"]

    SE --> EXPORTSCRIPT["export_yaml.py + quiz-yaml-go"]
    EXPORTSCRIPT --> FINAL["CSV / HTML / Markdown"]
    SS --> SELECTSCRIPT["select_questions.py + quiz-yaml-go"]
    SELECTSCRIPT --> FINAL
```

| Skill | 役割 | 実体 |
| --- | --- | --- |
| `/quiz-batch` | 1バッチ（問題数は `settings.yaml` の `target_accepted`）の作問サイクルを1回まわす | `.claude/skills/quiz-batch/SKILL.md` |
| `/quiz-long-runner` | 終了時刻／バッチ数を指定して `quiz-batch` を連続実行 | `.claude/skills/quiz-long-runner/SKILL.md` |
| `/quiz-learn` | 人手修正の差分を読み `LEARNINGS.md` を更新 | `.claude/skills/quiz-learn/SKILL.md` |
| `/quiz-export` | `reviewed/` を統合し quiz-yaml-go で変換 | `.claude/skills/quiz-export/SKILL.md` |
| `/quiz-select` | 確定済みの問題から、ジャンル配分に沿って題材の重なりが少ない N 問を選ぶ | `.claude/skills/quiz-select/SKILL.md` |

## 6. LEARNINGS の育ち方

人手修正が繰り返しの傾向として現れるほど、ルールの強制力が上がっていきます
（しきい値は `config/settings.yaml` の `learnings` セクション）。

```mermaid
%%{init: {'theme': 'base', 'themeVariables': {'background': '#ffffff', 'primaryColor': '#ffffff', 'primaryTextColor': '#111111', 'primaryBorderColor': '#333333', 'lineColor': '#333333', 'secondaryColor': '#f5f5f5', 'tertiaryColor': '#ffffff', 'textColor': '#111111'}}}%%
flowchart LR
    W["1回目の修正\nwatch に記録\n（まだ一般化しない）"] -->|"同種の修正が\npromote_to_active_after 回\n(既定2)"| A["active に昇格\n以後すべての生成で強制"]
    A -->|"graduate_to_guide_after 回\n(既定5)定着"| G["config/*.md 本体に昇格\nLEARNINGSからは graduated へ"]

    A -.max_active_rules\n(既定40)到達.-> M["ガイドへの昇格を優先\n難しければ統合"]
```

## 7. スクリプト一覧

すべて `uv run scripts/xxx.py`（typer 製 CLI。PyYAML 必須）で実行します。LLM に任せると事故りやすい
機械的処理（重複判定・スキーマ変換・差分抽出・書式の検査）を担当し、判断そのものはさせません。
依存関係は `pyproject.toml`（`uv sync` でローカル環境を作れる）と各スクリプト冒頭の PEP 723
インラインメタデータの両方で管理しています。

| スクリプト | 役割 |
| --- | --- |
| `clip_index.py` | Obsidian クリップの索引化・未使用クリップの列挙 |
| `registry.py` | 既出レジストリの再構築・既出判定・ジャンル配分とサブタグの系統の統計 |
| `export_yaml.py` | `work/batchNNN.yaml` → quiz-yaml-go スキーマ準拠の `output/` へ変換。`【削除】` 付きの問題と注記の行を除き、`meta.source_clip` を検証し（`--no-clip-check` で無効化）、採用した問題のクリップに使用済みタグを付ける（`--no-mark-used` で無効化） |
| `review_diff.py` | `output/` と `reviewed/` の差分を構造化して出力（`【削除】` の理由は `drop_reason` に載せる） |
| `extract_changed_meta.py` | `work/` と `reviewed/` を突き合わせ、修正・削除項目の `meta` だけを抽出（`quiz-learner` 用） |
| `extract_active_learnings.py` | `LEARNINGS_active_detail.md` の要点版（見出し・適用条件・例外・検査担当）を `config/learnings_active.md` に抽出 |
| `lint_questions.py` | 1つの疑問文か・字数・答えの漏れ・spell と criteria の書式を機械的に検査 |
| `question_length.py` | 問題文の字数（ふりがなを除く）を数える |
| `check_tags.py` | 第1タグの統制語彙と、サブタグの表記ゆれを検査・修正 |
| `miss_stats.py` | `state/miss-*.yaml` を集計し、人手修正の原因をバッチ別に表示 |
| `select_questions.py` | 確定済みの問題から出題セットを選ぶ・差し替える |
| `quiz_generator/common.py` | パス解決・YAML読み書き・設定読み込みなど、各スクリプトが共通で使うヘルパ |
| `quiz_generator/learnings.py` | `extract_active_learnings.py` が使う LEARNINGS_active_detail.md のパース・抽出ロジック |
| `quiz_generator/clip_index.py` / `registry.py` / `export_yaml.py` / `review_diff.py` / `lint.py` / `miss_stats.py` / `selection.py` | 対応する CLI スクリプトが呼び出す本体ロジック（CLI 層とロジック層を分離） |

## 8. 優先順位・禁止事項の要点

詳細は [`CLAUDE.md`](../CLAUDE.md) を参照してください。ここでは全体構造の理解に関わる要点のみ記します。

- ルールの優先順位: `LEARNINGS.md` > `quiz_question_style_guide.md` / `quiz_notation_rules.md` > `quiz_topic_taste_guide.md` / `quiz_topic_framing_guide.md`
  （`LEARNINGS.md` 内では新しいルールほど優先）。
- `output/` と `config/learnings_active.md` は自動生成物であり、直接編集しない。
- `state/registry.yaml` は必ずスクリプト経由で更新し、LLM が直接書き換えない。
- 通常サイクルでは web を無目的に探索せず、クリップが尽きたら停止する。

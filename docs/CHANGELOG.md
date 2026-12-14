# 更新履歴

*[English version](CHANGELOG.en.md)*

このドキュメントは `quiz-generator` リポジトリのバージョンごとの主な変更点をまとめたものです。
[Keep a Changelog](https://keepachangelog.com/ja/1.0.0/) の形式に準拠しています。

## [v1.3] - 2026-12-14

### Added

- active ルールを全件当てる `quiz-rule-checker` と、レビュー工程の直しすぎを戻す `quiz-change-auditor` を追加。
  `/quiz-batch` は5工程から7工程になった。
- レビュー注記 `【レビュー】`／`【削除】` を追加。修正・削除の理由を `reviewed/` の `comments` に書き残すと
  `quiz-learner` に渡り、提出用 YAML からは除かれる。
- 機械的な検査 `scripts/lint_questions.py` と、字数を数える `scripts/question_length.py` を追加。
  字数の上限 `limits.question_length_hard_max` を `settings.yaml` に追加。
- 人手修正の原因を `state/miss-batchNNN.yaml` に記録し、`scripts/miss_stats.py` で集計する仕組みを追加。
- ジャンルの統制語彙（`genre_targets.yaml` の `vocabulary`・`aliases`）とサブタグの正規化表
  `config/subtag_aliases.yaml`、それらを検査・修正する `scripts/check_tags.py` を追加。
  `registry.py stats` はサブタグの系統ごとの件数も表示する。
- 確定済みの問題から出題セットを選ぶ `/quiz-select` と `scripts/select_questions.py` を追加。
- criteria とタグを列に分けた CSV テンプレート `templates/quiz_csv.tmpl` を追加。
- スクリプトのテスト `tests/` を追加。

### Changed

- `export_yaml.py` が `meta.source_clip` を検証し、採用した問題のクリップに使用済みタグを自動で付けるようにした
  （`--no-clip-check`・`--no-mark-used` で無効化できる）。
- `config/learnings_active.md` を、各ルールの見出し・適用条件・例外・検査担当だけの要点版にした。
- active ルールが上限に達したときは、統合よりガイドへの昇格を優先するようにした。
- `quiz-yaml-go` v2.0.0 に対応し、導入手順とコマンド名を更新。
- `/quiz-batch` の件数を `settings.yaml` の値に従わせ、件数が多いときの並行実行と、誤りが残りやすい型の問題だけの
  裏取りを手順に加えた。

### Fixed

- クリップ名の濁点の合成・分解（NFC/NFD）の違いや、「 - Wikipedia」などの接尾辞の有無で、クリップを照合できず
  使用回数が数えられない不具合を修正。
- `registry.py stats` の割合の分母に未レビューの問題と過去問が含まれ、サブタグもジャンルとして数えられていた
  不具合を修正。
- `extract_changed_meta.py` が、エクスポート時に付く出典行のせいで無修正の項目まで `modified` としていた不具合を修正。
- 誤ってコミットされていた `scripts/__pycache__/` の `.pyc` を削除。

## [v1.2] - 2026-08-24

### Added

- 英語版ドキュメント `docs/README.en.md` / `docs/architecture.en.md` を追加し、`README.md` /
  `docs/architecture.md` から相互参照するようにした。
- `work/` の全文を読まなくても `reviewed/` との差分から修正・削除された項目の `meta` だけを
  抜き出せる `scripts/extract_changed_meta.py` を追加。`quiz-learner` サブエージェント用。
- `quiz-learn` スキルの実作業（差分の読み込み・分類・`LEARNINGS.md` の編集）を担う
  `quiz-learner` サブエージェントを追加。`LEARNINGS.md` 本体や各バッチの diff/work/reviewed を
  メインの会話コンテキストに載せずに済むようにするため。

### Changed

- `LEARNINGS.md` の保存形式を索引＋詳細ファイルの複数構成に分割。
  - `LEARNINGS.md` 本体には active/watch/graduated/expired 各状態の索引表だけを残し、ルールの
    全文は `LEARNINGS_active_detail.md`・`LEARNINGS_watch_detail.md`・`LEARNINGS_graduated.md` に、
    バッチ別更新履歴は `LEARNINGS_history.md` に退避するようにした。バッチを重ねるほど本体が
    際限なく肥大化するのを防ぐため。
  - watch → expired（一定バッチ再発しなかったルールの失効）という状態を新設し、
    `extract_active_learnings.py` に graduated 昇格漏れを機械的に検出する警告を追加した。
- `/quiz-learn` は対象バッチの決定と `quiz-learner` の呼び出しだけを行うオーケストレーターに
  変更。あわせてドキュメント（`architecture.md`/`.en.md`, `README.md`/`.en.md`）の
  サブエージェント数・スクリプト一覧・処理フロー図を更新。

### Fixed

- `state/registry.yaml` のジャンル集計（`tag_counts`）が `work/` や `past_questions.yaml` も
  含めて数えていたため、ジャンルタグの体系が揃わず確定済み問題の実際のジャンル配分が歪んでいた。
  `reviewed/` `archive/` のみを対象にするよう修正。

## [v1.1] - 2026-08-17

### Added

- `pyproject.toml` を導入し、`uv sync` でエディタ補完・型チェック・lint（ruff）・テスト（pytest）用の
  ローカル仮想環境を作れるようにした。
- 依存関係を固定する `uv.lock` を追加。

### Changed

- `scripts/*.py` を CLI 層（typer によるコマンド定義）と `scripts/quiz_generator/*.py` のロジック層に分離。
  - 従来 1 ファイルにまとまっていた `scripts/quizlib.py` を廃止．
  - `quizlib.py`の内容を`scripts/quiz_generator/`内で複数ファイルに分割して整理した．
- `config/`にあるファイルの分割
  - `config/quiz_question_style_guide.md` から answer/spell 欄・criteria の表記ルールを
  `config/quiz_notation_rules.md` に切り出した．
  - `config/quiz_topic_taste_guide.md` から切り口の型・情報の組み合わせ方を `config/quiz_topic_framing_guide.md` に切り出した。
  - 各サブエージェント定義 （`.claude/agents/*.md`）も新しいファイル構成を参照するよう更新。
  - これにより，各サブエージェントが必要なファイルだけを読む設計にしてコストを節約している．

### Fixed

- `CLAUDE.md` / `README.md` が `quiz-fact-checker` を含む 6 工程のサイクルを記述していたが、
  `docs/architecture.md` と実装（`SKILL.md`・各エージェント定義）は通常サイクルから
  `quiz-fact-checker` を除外する設計になっており矛盾していた。記述を実装に合わせて修正。
- `quiz-batch/SKILL.md` の題材候補数が `8` 件に決め打ちされていたが、`config/settings.yaml` の
  設定値（既定 `4` 件）と食い違っていたため修正。
- `.gitignore` が `/quiz-export` の出力先である `dist/` を誤って無視していたため修正。
- `docs/architecture.md` のスクリプト一覧が、存在しない `quizlib.py` を共通ヘルパとして
  挙げていたため、実際の `scripts/quiz_generator/` パッケージ構成に合わせて修正。あわせて
  `README.md` に `pyproject.toml` 導入後のローカル環境構築手順（`uv sync` / venv activate /
  `ruff` / `pytest`）を追記。

## [v1.0] - 2026-08-14

最初のリリース。クリップ索引化・既出レジストリ・YAML 変換・差分抽出のスクリプト群と、
`clip-scout` → `quiz-writer` → `quiz-adversarial-checker` → `quiz-style-reviewer` →
`quiz-final-editor` の 5 段階サブエージェント連携、および `LEARNINGS.md` への還流ループを含む。

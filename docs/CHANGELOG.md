# 更新履歴

*[English version](CHANGELOG.en.md)*

このドキュメントは `quiz-generator` リポジトリのバージョンごとの主な変更点をまとめたものです。
[Keep a Changelog](https://keepachangelog.com/ja/1.0.0/) の形式に準拠しています。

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

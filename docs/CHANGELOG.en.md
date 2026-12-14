# Changelog

*[日本語版](CHANGELOG.md)*

This document summarizes the notable changes in each version of the `quiz-generator`
repository. It follows the [Keep a Changelog](https://keepachangelog.com/en/1.0.0/)
format.

## [v1.3] - 2026-12-14

### Added

- Added `quiz-rule-checker`, which applies every active rule, and `quiz-change-auditor`, which
  reverts over-corrections made by the review steps. `/quiz-batch` now has seven steps instead of
  five.
- Added the review notes `【レビュー】` (review) and `【削除】` (delete). Reasons written in the
  `comments` of `reviewed/` are passed to `quiz-learner` and stripped from the submission YAML.
- Added mechanical checks in `scripts/lint_questions.py` and a length counter in
  `scripts/question_length.py`, plus a hard length limit (`limits.question_length_hard_max`) in
  `settings.yaml`.
- The causes of human corrections are now recorded in `state/miss-batchNNN.yaml` and summarized by
  `scripts/miss_stats.py`.
- Added a controlled genre vocabulary (`vocabulary` and `aliases` in `genre_targets.yaml`), a subtag
  normalization table (`config/subtag_aliases.yaml`), and `scripts/check_tags.py` to check and fix
  tags against them. `registry.py stats` also shows counts per subtag group.
- Added `/quiz-select` and `scripts/select_questions.py`, which pick a question set from finalized
  questions.
- Added `templates/quiz_csv.tmpl`, a CSV template with separate columns for criteria and tags.
- Added tests for the scripts in `tests/`.

### Changed

- `export_yaml.py` now validates `meta.source_clip` and automatically tags the clips of adopted
  questions as used (disable with `--no-clip-check` / `--no-mark-used`).
- `config/learnings_active.md` is now a condensed version with only each rule's heading, conditions,
  exceptions, and responsible agent.
- When active rules reach the limit, graduating them into the guides now takes priority over
  consolidating them.
- Updated the setup steps and command name for `quiz-yaml-go` v2.0.0.
- `/quiz-batch` now takes its counts from `settings.yaml`, and its procedure covers running large
  batches in parallel and fact-checking only question types where errors tend to survive.

### Fixed

- Clips could not be matched, and their usage was not counted, when names differed in Unicode
  normalization (NFC/NFD) or in suffixes such as " - Wikipedia".
- The percentages in `registry.py stats` used a denominator that included unreviewed and past
  questions, and subtags were counted as genres.
- `extract_changed_meta.py` reported unchanged items as `modified` because of the source lines added
  on export.
- Removed a `.pyc` file under `scripts/__pycache__/` that had been committed by mistake.

## [v1.2] - 2026-08-24

### Added

- Added English docs `docs/README.en.md` / `docs/architecture.en.md`, cross-linked from
  `README.md` / `docs/architecture.md`.
- Added `scripts/extract_changed_meta.py`, which extracts just the `meta` of items that were
  changed or removed (via the diff against `reviewed/`) without needing to read the full
  `work/*.yaml`. Used by the `quiz-learner` subagent.
- Added the `quiz-learner` subagent, which now handles the actual work behind `quiz-learn`
  (reading diffs, classifying them, editing `LEARNINGS.md`), so that `LEARNINGS.md` itself and
  each batch's diff/work/reviewed files no longer need to be loaded into the main conversation
  context.

### Changed

- Split the storage format of `LEARNINGS.md` into an index plus separate detail files.
  - `LEARNINGS.md` itself now keeps only index tables for the active/watch/graduated/expired
    states; full rule text moved out to `LEARNINGS_active_detail.md`,
    `LEARNINGS_watch_detail.md`, and `LEARNINGS_graduated.md`, and the per-batch update history
    moved to `LEARNINGS_history.md`. This keeps the main file from growing without bound as
    batches accumulate.
  - Introduced a new watch → expired state (a rule that hasn't recurred for a set number of
    batches gets retired), and added a warning to `extract_active_learnings.py` that
    mechanically detects rules that should have been promoted to graduated but weren't.
- `/quiz-learn` is now an orchestrator that only decides which batch to target and invokes
  `quiz-learner`. Also updated the docs (`architecture.md`/`.en.md`, `README.md`/`.en.md`)
  subagent counts, script lists, and process flow diagrams accordingly.

### Fixed

- The genre tally (`tag_counts`) in `state/registry.yaml` was also counting `work/` and
  `past_questions.yaml`, whose genre-tag conventions aren't aligned with the rest of the
  project, which skewed the actual genre distribution of finalized questions. Fixed to only
  count `reviewed/` and `archive/`.

## [v1.1] - 2026-08-17

### Added

- Introduced `pyproject.toml`, so `uv sync` can build a local virtual environment for
  editor autocompletion/type checking, lint (ruff), and tests (pytest).
- Added `uv.lock` to pin dependency versions.

### Changed

- Split `scripts/*.py` into a CLI layer (command definitions via typer) and a logic
  layer under `scripts/quiz_generator/*.py`.
  - Removed the single-file `scripts/quizlib.py`.
  - Reorganized the contents of `quizlib.py` into several files under
    `scripts/quiz_generator/`.
- Split up the files under `config/`.
  - Split the answer/spell field and criteria notation rules out of
    `config/quiz_question_style_guide.md` into `config/quiz_notation_rules.md`.
  - Split the angle patterns / how information is combined out of
    `config/quiz_topic_taste_guide.md` into `config/quiz_topic_framing_guide.md`.
  - Updated the subagent definitions (`.claude/agents/*.md`) to reference the new
    file layout.
  - As a result, each subagent now only needs to read the files relevant to it,
    reducing token cost.

### Fixed

- `CLAUDE.md` / `README.md` described a 6-stage cycle that included
  `quiz-fact-checker`, while `docs/architecture.md` and the actual implementation
  (`SKILL.md` and the agent definitions) were designed to exclude
  `quiz-fact-checker` from the normal cycle — a contradiction. Corrected the
  descriptions to match the implementation.
- The candidate-topic count in `quiz-batch/SKILL.md` was hardcoded to `8`, which did
  not match the value configured in `config/settings.yaml` (default `4`). Fixed.
- `.gitignore` was mistakenly ignoring `dist/`, the output directory used by
  `/quiz-export`. Fixed.
- The script list in `docs/architecture.md` listed a nonexistent `quizlib.py` as the
  shared helper module. Updated it to match the actual `scripts/quiz_generator/`
  package layout. Also added local-environment setup instructions for the
  post-`pyproject.toml` workflow (`uv sync` / venv activate / `ruff` / `pytest`) to
  `README.md`.

## [v1.0] - 2026-08-14

Initial release. Includes the scripts for clip indexing, the duplicate registry, YAML
conversion, and diff extraction; the five-stage subagent pipeline `clip-scout` →
`quiz-writer` → `quiz-adversarial-checker` → `quiz-style-reviewer` →
`quiz-final-editor`; and the feedback loop into `LEARNINGS.md`.

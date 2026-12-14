---
name: quiz-export
description: レビュー済みのクイズをまとめて1つの YAML に書き出し、quiz-yaml-go で CSV / HTML / Markdown に変換する。「書き出して」「CSVにして」「まとめて出力して」と言われたときに使う。
argument-hint: "[バッチID または all] [csv|html|markdown]"
allowed-tools: Read, Write, Bash, Glob
---

# 書き出し

## 1. まとめる

レビュー済み（`reviewed/`）を優先し、未レビューのバッチは `output/` を使う。

```bash
uv run scripts/export_yaml.py work/batch*.yaml -o output/all.yaml --merge
```

`work/` を入力にすると、`meta.source_clip` がクリップ索引に解決できるか検証され、採用した問題のクリップに
使用済みタグが付く。クリップが vault から消えた過去バッチを出し直すときだけ、`--no-clip-check` を付ける。

すでにレビュー済みのものを含める場合も、`reviewed/*.yaml` を `export_yaml.py` に通す。

```bash
uv run scripts/export_yaml.py reviewed/*.yaml -o output/all.yaml --merge
```

`reviewed/` には人間のレビュー注記（`CLAUDE.md`「レビュー時の記法」）が入っている。`export_yaml.py` を通すと、
`【削除】` 注記のついた問題と、`【レビュー】` 注記の行が除かれる。**`cat` で結合しないこと**
（不採用の問題と内部メモが成果物に載る）。

## 2. 検証する

```bash
quiz-yaml-go -input output/all.yaml -validate
```

エラーが出たら該当箇所を直してから先に進む。`output/` を直す場合でも、
元になった `work/` にも同じ修正を反映すること（次回の差分が汚れるため）。

## 3. 変換する

```bash
quiz-yaml-go -input output/all.yaml -output dist/quiz.csv -template templates/quiz_csv.tmpl
quiz-yaml-go -input output/all.yaml -output dist/quiz.html -format html
quiz-yaml-go -input output/all.yaml -output dist/quiz.md -format markdown
```

CSV は `templates/quiz_csv.tmpl` で出力する。列は
`question,answer,spell,criteria.ok,criteria.ng,criteria.repeat,tags` で、複数の値は `／` で区切る。
`-template` を付けないと、quiz-yaml-go 組み込みの列構成になる。

- 変換時にも `-validate` と同じ検査が走る。問題があっても終了コードは 0 のままなので、
  標準エラー出力に警告が出ていないかを確認する。
- CSV では、`=` / `+` / `-` / `@` などで始まる値の先頭に `'` が付く（表計算ソフトでの数式実行を防ぐため）。

## 4. アーカイブする

確定した問題群は `archive/` に移す。移した後に必ずレジストリを更新する。

```bash
uv run scripts/registry.py rebuild
```

アーカイブしない回はこの節を飛ばしてよい。

## 5. ジャンル配分を報告する

書き出しの最後に必ず実行し、結果をユーザーに報告する。

```bash
uv run scripts/registry.py rebuild
uv run scripts/registry.py stats
```

集計の対象は `reviewed/` と `archive/` だけ（未レビューのバッチは数えない）。目標から大きくずれたジャンルと、
`不足` と出たサブタグの系統を一言でまとめ、次の題材選びの材料にする。

## 注意

- quiz-yaml-go は v2.0.0 以降を使う。PATH にない場合は `~/go/bin/quiz-yaml-go` を確認し、無ければ
  `go install github.com/m-uesaka/quiz-yaml-go/v2@v2.0.0` で入れる（v2 からモジュールのパスに `/v2` が付く）。
- 出典 URL を成果物に含めたくない場合は、`config/settings.yaml` の
  `output.include_sources_in_comments` を `false` にしてから再エクスポートする。

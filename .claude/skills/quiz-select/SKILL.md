---
name: quiz-select
description: 人間の確認が済んだ問題（archive/ と reviewed/）から、ジャンル配分に沿って題材の重なりが少ない N 問を抜き出し、dist/ に YAML（と CSV などの変換結果）として書き出す。「100問選んで」「〜問抜き出して」「出題セットを作って」と言われたときに使う。
argument-hint: "[問題数（既定100）] [出力名（既定 今日の日付 YYYYMMDD）] [csv|html|markdown]"
allowed-tools: Read, Bash
---

# 出題セットの抜き出し

`archive/` と `reviewed/` の確定済みの問題から N 問を選び、`dist/<出力名>.yaml` に書き出す。
`output/` は未レビューのバッチを含むので、選択元に使わない。
選ぶ処理は `scripts/select_questions.py` が機械的に行う。このスキルは、**数値では拾えない題材の重なりを
目で確かめて差し替える**ところを担う。

引数: `$ARGUMENTS`
- 数字 … 問題数（省略時 100）
- 名前 … 出力ファイル名（省略時は今日の日付）
- `csv` / `html` / `markdown` … あわせて変換する形式（省略時は YAML のみ）

特定の問題を外すといった条件が文章で来たら、`--exclude` や `swap` で反映する。ジャンル配分そのものを
変えたい指示は、`config/genre_targets.yaml` を書き換えずに人間に確認する（作問側の目標値でもあるため）。

## 0. 前提を確かめる

`reviewed/` に、レビュー途中のバッチが無いかを人間に確かめる（`reviewed/` にあるものは確定済みとして扱われる）。
スクリプトが `archive/` と `reviewed/` を直接読むので、事前の `/quiz-export` は要らない。
問題の YAML は大きくなるので Read で開かず、下のスクリプトの表示で中身を確かめる。

## 1. 選ぶ

```bash
uv run scripts/select_questions.py pick -n <問題数> -o dist/<出力名>.yaml
```

- ジャンルの枠は `config/genre_targets.yaml` の `targets` から決まる。在庫が足りないジャンルは在庫までにとどめる。
- 題材の重なりは、答え・サブタグ・問題文の文字の近さで測り、選んだ問と最も似ていないものから順に選ぶ。
- 乱数の種は既定で今日の日付。別の組み合わせが欲しいときだけ `--seed` を変える。
- 入れたくない問題が分かっているときは `--exclude "答え"` を付ける（複数可）。

## 2. 題材の重なりを目で確かめる

`pick` の表示する一覧を**全件**読み、次のような重なりがないか確かめる。
スクリプトは文字の重なりしか見ないので、これらはほとんど拾えない。

- 同じ競技・同じ活動の問題が並んでいる
- 同じ言葉・同じ事物が核になっている
- 同じ出来事・同じ人物を別の側から問うている
- ジャンルの中で同じ分野に偏っている

近いと判断した組は、どちらか一方だけを差し替える。迷う程度の近さなら残す。

```bash
# 候補だけ見る
uv run scripts/select_questions.py swap dist/<出力名>.yaml --drop "外す答え" --dry-run
# 最上位の候補で差し替える
uv run scripts/select_questions.py swap dist/<出力名>.yaml --drop "外す答え"
# 差し替え先を指名する
uv run scripts/select_questions.py swap dist/<出力名>.yaml --drop "外す答え" --with "入れる答え"
```

- `--drop` / `--with` は複数並べられる（同じ順で対応する）。
- `pick --exclude` で選び直さない。選ぶ順序が変わって大半が入れ替わり、確かめ直しになる。
- 差し替えたら `uv run scripts/select_questions.py report dist/<出力名>.yaml` で一覧を出し直し、
  新たな重なりを生んでいないか見る。

## 3. 検証・変換する

```bash
quiz-yaml-go -input dist/<出力名>.yaml -validate
quiz-yaml-go -input dist/<出力名>.yaml -output dist/<出力名>.csv -template templates/quiz_csv.tmpl
quiz-yaml-go -input dist/<出力名>.yaml -output dist/<出力名>.html -format html
quiz-yaml-go -input dist/<出力名>.yaml -output dist/<出力名>.md -format markdown
```

変換は指定された形式だけ行う。`quiz-yaml-go` の導入方法と CSV の注意点は
`.claude/skills/quiz-export/SKILL.md` を参照。

## 4. 報告する

- 書き出したファイルと問題数、検証の結果
- ジャンルごとの件数と目標（在庫不足で届かなかったジャンルがあれば明記）
- 差し替えた組と理由、差し替え先

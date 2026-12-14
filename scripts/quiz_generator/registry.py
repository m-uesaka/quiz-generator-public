"""既出レジストリの構築ロジック。重複判定を LLM に任せず、ここで機械的に行う。

CLI エントリポイントは `scripts/registry.py`。
"""

from __future__ import annotations

import datetime as dt
import sys
from collections import Counter
from typing import TYPE_CHECKING

from quiz_generator.clip_index import canonical_clip_path, load_index
from quiz_generator.common import (
    ROOT,
    is_dropped,
    load_yaml,
    normalize_answer,
    work_items,
)

if TYPE_CHECKING:
    from pathlib import Path

REGISTRY = ROOT / "state" / "registry.yaml"
SOURCE_DIRS = ["reviewed", "work", "archive"]
GENRE_SOURCE_DIRS = ["reviewed", "archive"]
PAST = ROOT / "past_questions.yaml"
SUBTAG_ALIASES = ROOT / "config" / "subtag_aliases.yaml"


def _register_item(
    item: object,
    path: Path,
    answers: dict[str, list[str]],
    entries: dict[str, dict],
    order: list[str],
) -> None:
    """1件の問題を `answers` / `entries` / `order` に反映する。

    reject 済みや不正な形式の item は無視する。既に同じキーの entry が
    あれば `clip` / `tags` の欠けている部分だけ補完する（先勝ち）。

    Args:
        item: `work_items` が返す1件分の問題データ。
        path: `item` の出典ファイルのパス。
        answers: 正規化した答えをキーにした出典リストの辞書（更新される）。
        entries: 正規化キーごとの確定エントリの辞書（更新される）。
        order: `entries` のキーが最初に登場した順序のリスト（更新される）。

    """
    if not isinstance(item, dict):
        return
    meta = item.get("meta") or {}
    if str(meta.get("status", "accepted")) == "rejected":
        return
    qid = item.get("id") or f"{path.stem}:{item.get('answer', '')}"
    ans = str(item.get("answer", "")).strip()
    norm = normalize_answer(ans)
    if ans:
        answers.setdefault(norm, []).append(f"{path.name}#{qid}")
    clip = meta.get("source_clip")
    tags = [str(t) for t in (item.get("tags") or [])]
    # 同じ問題が work/ と reviewed/ の両方にある場合、問題文・答えは先勝ち
    # （reviewed が優先）。ただし reviewed には meta（source_clip等）が
    # 無いため、clip_usage / tag_counts は後続の重複
    # （work/archive）から補完する。
    key = norm or qid
    if key not in entries:
        entries[key] = {
            "id": qid,
            "file": path.name,
            "question": str(item.get("question", "")),
            "answer": ans,
            "clip": str(clip) if clip else None,
            "tags": tags,
        }
        order.append(key)
    else:
        existing = entries[key]
        if not existing["clip"] and clip:
            existing["clip"] = str(clip)
        if not existing["tags"] and tags:
            existing["tags"] = tags


def _collect_final_entries() -> list[dict]:
    """`reviewed/` `archive/` だけから、確定済みの問題を名寄せして返す。

    `work/`（未レビューの草稿）や `past_questions.yaml`（自分の既存問題の
    重複回避用リスト。ジャンルタグが付いていなかったり、このプロジェクトの
    ジャンル体系と対応していない）を含めると、実際に確定した問題の
    比率が歪むため、確定済みの `reviewed/` `archive/` のみを対象にする。
    人間が `【削除】` 注記で不採用にした項目も除く。

    Returns:
        `_register_item` が作る entry の辞書のリスト（最初に登場した順）。

    """
    answers: dict[str, list[str]] = {}
    entries: dict[str, dict] = {}
    order: list[str] = []

    files: list[Path] = []
    for d in GENRE_SOURCE_DIRS:
        files += sorted((ROOT / d).glob("*.yaml"))

    for path in files:
        try:
            doc = load_yaml(path)
        except Exception as e:
            print(f"skip {path.name}: {e}", file=sys.stderr)
            continue
        for item in work_items(doc):
            if isinstance(item, dict) and is_dropped(item):
                continue
            _register_item(item, path, answers, entries, order)
    return [entries[key] for key in order]


def _collect_tag_counts() -> Counter:
    """確定済みの問題について、ジャンル（`tags` の第1要素）の出現数を数える。

    数えるのは **第1要素だけ**。第2要素以降はサブジャンル（自由記述）で、
    `歴史` `地理` のようにジャンル名と同じ語が現れるため、全要素を数えると
    `config/genre_targets.yaml` の目標比率と突き合わせられなくなる。
    対象は `_collect_final_entries` を参照。

    Returns:
        ジャンル名をキーにした出現数の `Counter`。

    """
    tag_counts: Counter = Counter()
    for entry in _collect_final_entries():
        if entry["tags"]:
            tag_counts[entry["tags"][0]] += 1
    return tag_counts


def load_subtag_groups() -> dict[str, dict]:
    """`config/subtag_aliases.yaml` の `groups`（サブタグの系統）を読む。

    Returns:
        系統名をキーにした `{"subtags": [...], "min": int | None}` の辞書
        （ファイルの記載順）。定義が無ければ空の辞書。

    """
    if not SUBTAG_ALIASES.exists():
        return {}
    doc = load_yaml(SUBTAG_ALIASES) or {}
    groups: dict[str, dict] = {}
    for name, raw in (doc.get("groups") or {}).items():
        spec = raw or {}
        minimum = spec.get("min")
        groups[str(name)] = {
            "subtags": [str(t) for t in (spec.get("subtags") or [])],
            "min": int(minimum) if minimum is not None else None,
        }
    return groups


def collect_subtag_group_counts(groups: dict[str, dict]) -> dict[str, dict]:
    """確定済みの問題について、サブタグの系統ごとの問題数を数える。

    1問の中に同じ系統のサブタグが複数あっても1回と数える。
    `registry.yaml` には保存せず、呼ぶたびに `reviewed/` `archive/` を読む
    （系統の定義を変えたとき rebuild し直さなくても反映されるようにするため）。

    Args:
        groups: `load_subtag_groups` の戻り値。

    Returns:
        系統名をキーにした `{"count": 問題数, "subtags": Counter(サブタグ→問題数)}`。

    """
    result = {name: {"count": 0, "subtags": Counter()} for name in groups}
    for entry in _collect_final_entries():
        subtags = set(entry["tags"][1:])
        for name, spec in groups.items():
            hit = subtags & set(spec["subtags"])
            if hit:
                result[name]["count"] += 1
                result[name]["subtags"].update(hit)
    return result


def collect() -> dict:
    """`reviewed/` `work/` `archive/` から既出レジストリの内容を組み立てる。

    `past_questions.yaml` も走査対象に含める。同一問題が複数ファイルに存在する場合、
    答えの正規化キーで名寄せし、`reviewed/` を優先しつつ `work/`・`archive/` から
    `clip` を補完する。

    ジャンル配分（`tag_counts`）だけは `reviewed/` `archive/` に限定して集計する
    （詳細は `_collect_tag_counts` を参照）。

    Returns:
        `generated_at` / `count` / `answers` / `questions` / `clip_usage` /
        `tag_counts` を持つ辞書。

    """
    answers: dict[str, list[str]] = {}
    entries: dict[str, dict] = {}
    order: list[str] = []

    files: list[Path] = []
    for d in SOURCE_DIRS:
        files += sorted((ROOT / d).glob("*.yaml"))
    if PAST.exists():
        files.append(PAST)

    for path in files:
        try:
            doc = load_yaml(path)
        except Exception as e:
            print(f"skip {path.name}: {e}", file=sys.stderr)
            continue
        for item in work_items(doc):
            _register_item(item, path, answers, entries, order)

    questions: list[dict] = []
    clip_usage: Counter = Counter()
    index = load_index()
    for key in order:
        e = entries[key]
        questions.append(
            {
                "id": e["id"],
                "file": e["file"],
                "question": e["question"],
                "answer": e["answer"],
            }
        )
        if e["clip"]:
            # meta.source_clip の表記揺れ（" - Wikipedia" 等の接尾辞落ち）を
            # 索引上の正規パスに名寄せしてから数える。生の文字列をキーにすると
            # clip_index.py --unused 側の path と一致せず、使用回数が常に0の
            # ままになる。
            clip_usage[canonical_clip_path(index, e["clip"]) or e["clip"]] += 1

    return {
        "generated_at": dt.datetime.now().astimezone().isoformat(timespec="seconds"),
        "count": len(questions),
        "answers": {k: v for k, v in sorted(answers.items())},
        "questions": questions,
        "clip_usage": dict(clip_usage.most_common()),
        "tag_counts": dict(_collect_tag_counts().most_common()),
    }


def load_registry() -> dict:
    """既出レジストリを読み込む。無ければその場で `collect()` して代用する。

    Returns:
        レジストリの内容（`collect()` の戻り値と同じ形の辞書）。

    """
    if not REGISTRY.exists():
        return collect()
    return load_yaml(REGISTRY) or {}

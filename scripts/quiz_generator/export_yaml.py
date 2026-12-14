"""work/batchNNN.yaml を quiz-yaml-go スキーマ準拠 YAML に変換するロジック。

CLI エントリポイントは `scripts/export_yaml.py`。
"""

from __future__ import annotations

from quiz_generator.clip_index import AmbiguousClipError, find_clip_entry
from quiz_generator.common import is_internal_note

FIELD_ORDER = ["question", "answer", "spell", "tags", "comments", "criteria"]
CRITERIA_KEYS = ["ok", "ng", "repeat"]
MIN_LEAK_CHECK_LEN = 2


def to_schema(item: dict, include_sources: bool) -> dict:
    """work/ の1問分の辞書を quiz-yaml-go スキーマの辞書に変換する。

    `comments` のうち `【削除】` / `【レビュー】` で始まる内部注記
    （`CLAUDE.md`「レビュー時の記法」）は出力に含めない。

    Args:
        item: `work/batchNNN.yaml` 内の1問分の辞書（meta を含む）。
        include_sources: `True` の場合、`meta.sources` を「出典: ...」
            として comments に追記する。

    Returns:
        `FIELD_ORDER` の順にキーを並べた、スキーマ準拠の辞書。

    """
    out: dict = {}
    for key in FIELD_ORDER:
        val = item.get(key)
        if key == "criteria":
            crit = {
                k: [str(x) for x in (val or {}).get(k) or []] for k in CRITERIA_KEYS
            }
            crit = {k: v for k, v in crit.items() if v}
            if crit:
                out["criteria"] = crit
            continue
        if key == "comments":
            # 【削除】/【レビュー】で始まる行は内部注記なので出さない
            comments = [str(c) for c in (val or []) if not is_internal_note(c)]
            if include_sources:
                for src in (item.get("meta") or {}).get("sources") or []:
                    s = f"出典: {src}"
                    if s not in comments:
                        comments.append(s)
            if comments:
                out["comments"] = comments
            continue
        if val in (None, "", []):
            continue
        out[key] = [str(v) for v in val] if isinstance(val, list) else str(val)
    return out


def validate(item: dict, where: str) -> list[str]:
    """1問分のデータを検証し、問題があればエラーメッセージを返す。

    question / answer の欠落と、問題文への答えの漏洩をチェックする。

    Args:
        item: 検証対象の1問分の辞書。
        where: エラーメッセージに含める、問題を特定する文字列
            （例: `"batch001.yaml#1"`）。

    Returns:
        エラーメッセージのリスト。問題なければ空リスト。

    """
    errs = []
    if not item.get("question"):
        errs.append(f"{where}: question が空")
    if not item.get("answer"):
        errs.append(f"{where}: answer が空")
    q = str(item.get("question", ""))
    a = str(item.get("answer", ""))
    if a and len(a) >= MIN_LEAK_CHECK_LEN and a in q:
        errs.append(f"{where}: 問題文に答え『{a}』が含まれています")
    return errs


def validate_source_clip(item: dict, where: str, index: dict) -> list[str]:
    """`meta.source_clip` が `state/clip_index.yaml` のクリップに解決できるか検証する。

    `source_clip` が索引の実ファイル名と一致しないと、`clip_usage` の集計キーが
    ズレて使用済みクリップが `--unused` に出続ける。
    従来これは `--mark-used` を実行したときにしか露見せず、実行を忘れると
    黙って通ってしまったため、エクスポート時点で止める。

    `meta` を持たない項目（`reviewed/` や `output/` の形式。もともと
    `source_clip` を持たない）は検証対象外として素通しする。

    Args:
        item: 検証対象の1問分の辞書（`meta` を含む）。
        where: エラーメッセージに含める、問題を特定する文字列。
        index: `state/clip_index.yaml` を読み込んだ索引データ。

    Returns:
        エラーメッセージのリスト。問題なければ空リスト。

    """
    meta = item.get("meta")
    if not meta:
        return []
    clip = meta.get("source_clip")
    if not clip:
        return [f"{where}: meta.source_clip が空"]
    try:
        entry = find_clip_entry(index, str(clip))
    except AmbiguousClipError as e:
        return [f"{where}: {e}"]
    if entry is None:
        return [
            f"{where}: meta.source_clip『{clip}』が clip_index.yaml に"
            "見つかりません（uv run scripts/clip_index.py --unused で"
            "実際のファイル名を確認してください）"
        ]
    return []

"""クリップ索引の構築・未使用クリップの列挙・使用済みタグ付けのロジック。

CLI エントリポイントは `scripts/clip_index.py`。
"""

from __future__ import annotations

import datetime as dt
import hashlib
import re
import sys
import unicodedata
from pathlib import Path
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from collections.abc import Iterator

import fnmatch

from quiz_generator.common import (
    ROOT,
    add_frontmatter_tag,
    dump_yaml,
    expand,
    load_yaml,
    parse_frontmatter,
    pick,
)

INDEX = ROOT / "state" / "clip_index.yaml"
REGISTRY = ROOT / "state" / "registry.yaml"


def iterator_for_clip_files(settings: dict) -> Iterator[tuple[Path, Path]]:
    """`clip_dir` 配下のクリップファイルを列挙する。

    Args:
        settings: `config/settings.yaml` を読み込んだ設定辞書。

    Yields:
        `(clip_dir, clip_path)` のタプル。`clip_dir` はクリップ全体の
        ルート、`clip_path` は個々の Markdown ファイルの絶対パス。

    Raises:
        SystemExit: `clip_dir` が存在しない場合。

    """
    paths = settings.get("paths", {})
    clip_dir = expand(paths.get("clip_dir", "~/Obsidian"))
    if not clip_dir.exists():
        sys.exit(
            f"clip_dir が存在しません: {clip_dir}\n"
            "config/settings.yaml を確認してください。"
        )
    pattern = "**/*.md" if paths.get("recursive", True) else "*.md"
    excludes = paths.get("exclude") or []
    for clip_path in sorted(clip_dir.glob(pattern)):
        rel = clip_path.relative_to(clip_dir).as_posix()
        if any(fnmatch.fnmatch(rel, ex) for ex in excludes):
            continue
        yield clip_dir, clip_path


def build_index(settings: dict) -> list[dict]:
    """クリップファイルを走査し、索引エントリのリストを組み立てる。

    Args:
        settings: `config/settings.yaml` を読み込んだ設定辞書。

    Returns:
        各クリップの id・path・title・url・tags・clipped_at・mtime・
        chars・hash を持つ辞書のリスト。

    """
    keys = settings.get("clip_frontmatter_keys", {})
    entries = []
    for clip_dir, clip_path in iterator_for_clip_files(settings):
        try:
            text = clip_path.read_text(encoding="utf-8")
        except (UnicodeDecodeError, OSError):
            continue
        frontmatter, body = parse_frontmatter(text)
        content_hash = hashlib.sha1(text.encode("utf-8")).hexdigest()
        title = pick(frontmatter, keys.get("title") or ["title"])
        if isinstance(title, list):
            title = title[0] if title else None
        tags = pick(frontmatter, keys.get("tags") or ["tags"]) or []
        if isinstance(tags, str):
            tags = [tag.strip() for tag in tags.split(",") if tag.strip()]
        clipped_at = pick(frontmatter, keys.get("clipped_at") or ["created"])
        entries.append(
            {
                "id": hashlib.sha1(clip_path.as_posix().encode()).hexdigest()[:10],
                "path": clip_path.relative_to(clip_dir).as_posix(),
                "abspath": clip_path.as_posix(),
                "title": str(title) if title else clip_path.stem,
                "url": str(pick(frontmatter, keys.get("url") or ["source"]) or ""),
                "tags": [str(t) for t in tags],
                "clipped_at": str(clipped_at) if clipped_at else "",
                "mtime": dt.datetime.fromtimestamp(clip_path.stat().st_mtime)
                .astimezone()
                .isoformat(timespec="seconds"),
                "chars": len(body),
                "hash": content_hash,
            }
        )
    return entries


def nfc(s: str) -> str:
    """ファイル名を Unicode 正規化形 NFC に揃える。

    macOS のファイルシステムは濁点・半濁点を分解した NFD でファイル名を
    返すため、`clip_index.yaml` の `path` は NFD になりやすい。一方で
    `work/batchNNN.yaml` の `meta.source_clip` は LLM やエディタ経由で
    NFC のまま書かれる。両者を素の文字列比較で突き合わせると、見た目が
    同じでも一致せず、`--mark-used` が「クリップが見つかりません」で
    落ちたり、`--unused` の使用回数が常に0のままになったりする。

    Args:
        s: 正規化する文字列。

    Returns:
        NFC に正規化した文字列。

    """
    return unicodedata.normalize("NFC", s)


def used_counts() -> dict[str, int]:
    """既出レジストリからクリップごとの使用回数を取得する。

    キーは `nfc` で正規化して返す（`meta.source_clip` 由来の NFC と
    `clip_index.yaml` の `path` 由来の NFD を突き合わせられるようにするため）。

    Returns:
        クリップの相対パスをキー、使用回数を値とする辞書。レジストリが
        まだ無ければ空の辞書。

    """
    if not REGISTRY.exists():
        return {}
    reg = load_yaml(REGISTRY) or {}
    return {nfc(str(k)): v for k, v in (reg.get("clip_usage") or {}).items()}


def cmd_rebuild(settings: dict) -> None:
    """クリップ索引を作り直し、`state/clip_index.yaml` に書き出す。

    Args:
        settings: `config/settings.yaml` を読み込んだ設定辞書。

    """
    entries = build_index(settings)
    dump_yaml(
        {
            "generated_at": dt.datetime.now()
            .astimezone()
            .isoformat(timespec="seconds"),
            "clips": entries,
        },
        INDEX,
    )
    print(f"{len(entries)} 件のクリップを索引化しました -> {INDEX.relative_to(ROOT)}")


def used_tag_of(settings: dict) -> str:
    """設定から「使用済み」を表す frontmatter タグ名を取得する。

    Args:
        settings: `config/settings.yaml` を読み込んだ設定辞書。

    Returns:
        タグ名。未設定なら `"question_made"`。

    """
    return str((settings.get("paths") or {}).get("used_tag") or "question_made")


def cmd_unused(
    settings: dict, n: int, tag: str | None, min_chars: int, include_used: bool
) -> None:
    """条件に合う未使用クリップを標準出力に列挙する。

    Args:
        settings: `config/settings.yaml` を読み込んだ設定辞書。
        n: 列挙する最大件数。
        tag: 指定時、このタグを持つクリップのみに絞り込む。
        min_chars: 本文の文字数がこれ未満のクリップは除外する。
        include_used: `True` の場合、使用済みタグが付いたクリップも含める。

    """
    if not INDEX.exists():
        cmd_rebuild(settings)
    data = load_yaml(INDEX) or {}
    used = used_counts()
    cap = int((settings.get("limits") or {}).get("max_questions_per_clip", 2))
    used_tag = used_tag_of(settings)
    rows = []
    for c in data.get("clips", []):
        if not include_used and used_tag in c.get("tags", []):
            continue
        cnt = used.get(nfc(c["path"]), 0)
        if cnt >= cap:
            continue
        if tag and tag not in c.get("tags", []):
            continue
        if c.get("chars", 0) < min_chars:
            continue
        rows.append((cnt, c))
    # 未使用 → クリップ本文のハッシュ値順（新旧に偏らないよう疑似ランダムに均一化する）
    rows.sort(key=lambda r: (r[0], r[1].get("hash", "")))
    for cnt, c in rows[:n]:
        tags = ",".join(c.get("tags", []))
        print(f"[{cnt}/{cap}] {c['path']}\t{c['title']}\t{tags}\t{c.get('url', '')}")
    if not rows:
        print("条件に合う未使用クリップがありません。", file=sys.stderr)


class AmbiguousClipError(Exception):
    """緩い照合で複数のクリップが該当し、1件に絞れなかった。"""

    def __init__(self, name: str, candidates: list[str]) -> None:
        """該当したクリップ名を保持したまま例外を組み立てる。

        Args:
            name: 照合しようとした `meta.source_clip` の文字列。
            candidates: 該当した索引上のパスのリスト。

        """
        self.name = name
        self.candidates = candidates
        super().__init__(
            f"クリップ名が曖昧です: {name!r} は次の {len(candidates)} 件に該当します: "
            + ", ".join(candidates)
        )


def base_stem(name: str) -> str:
    """クリップ名から末尾の " - Wikipedia" 等の接尾辞を落とした比較用キーを作る。

    Obsidian の web クリップは元ページのタイトルをそのままファイル名にするため
    `南部鉄器 - Wikipedia.md` のようにサイト名の接尾辞が付く。一方 `meta.source_clip`
    には接尾辞を省いた `南部鉄器.md` が書かれがちで、素の文字列比較では一致しない。
    全角半角・大小文字・アンダースコアと空白の差も吸収する。

    Args:
        name: クリップのファイル名またはパス。

    Returns:
        比較用に正規化した文字列。

    """
    stem = Path(nfc(name)).stem
    stem = stem.split(" - ")[0]
    stem = unicodedata.normalize("NFKC", stem)
    return re.sub(r"[\s_]+", " ", stem).strip().lower()


def find_clip_entry(data: dict, name: str) -> dict | None:
    """索引から `name` に対応するクリップエントリを探す。

    完全一致 → Unicode 正規化(NFC)した一致 → 大小文字を無視した一致 →
    ファイル名(stem)・title 一致 → 接尾辞を落とした照合、の順に緩く照合する。
    NFC 段は macOS の NFD ファイル名と `meta.source_clip` の NFC 表記を
    突き合わせるためのもの（`nfc` の説明を参照）。最後の段は
    `南部鉄器.md` → `南部鉄器 - Wikipedia.md` のような接尾辞落ちを救う
    （`base_stem` の説明を参照）。

    Args:
        data: `state/clip_index.yaml` を読み込んだ索引データ。
        name: 探すクリップのパスまたはタイトル。

    Returns:
        見つかったエントリの辞書。見つからなければ `None`。

    Raises:
        AmbiguousClipError: 完全一致以外の照合で2件以上が該当した場合。
            誤ったクリップに使用済みタグを付けないよう、黙って1件を選ばない。

    """
    clips = data.get("clips", [])
    for c in clips:
        if c["path"] == name:
            return c
    name_nfc = nfc(name)
    stem = Path(name_nfc).stem
    key = base_stem(name)
    # 厳しい順に当て、最初に該当した段で決める
    matchers = (
        # 濁点・半濁点の合成/分解（NFC/NFD）の揺れ
        lambda c: nfc(c["path"]) == name_nfc,
        # 大小文字の揺れ
        lambda c: nfc(c["path"]).lower() == name_nfc.lower(),
        # ディレクトリ・拡張子の省略、タイトルでの指定
        lambda c: (
            Path(nfc(c["path"])).stem == stem
            or nfc(str(c.get("title", ""))) == name_nfc
        ),
        # 末尾の " - Wikipedia" 等の省略
        lambda c: base_stem(c["path"]) == key,
    )
    for matches in matchers:
        candidates = [c for c in clips if matches(c)]
        if len(candidates) > 1:
            raise AmbiguousClipError(name, sorted(nfc(c["path"]) for c in candidates))
        if candidates:
            return candidates[0]
    return None


def cmd_mark_used(settings: dict, name: str) -> None:
    """指定したクリップに使用済みタグを付ける。

    Args:
        settings: `config/settings.yaml` を読み込んだ設定辞書。
        name: `state/clip_index.yaml` の `path` と一致するクリップの
            相対パス（またはタイトル）。

    Raises:
        SystemExit: 索引内に対応するクリップが見つからない場合、または
            接尾辞を無視した照合で複数件に該当して1件に絞れない場合。

    """
    if not INDEX.exists():
        cmd_rebuild(settings)
    data = load_yaml(INDEX) or {}
    try:
        entry = find_clip_entry(data, name)
    except AmbiguousClipError as e:
        sys.exit(
            f"{e}\nmeta.source_clip に clip_index.yaml の path を"
            "そのまま書いてください。"
        )
    if entry is None:
        sys.exit(
            f"クリップが見つかりません: {name!r}\n"
            "meta.source_clip が clip_index.yaml の path と完全一致\n"
            "しているか確認してください"
            "（uv run scripts/clip_index.py --unused で\n"
            "実際のファイル名を確認できます）。"
        )

    changed = mark_entry_used(settings, entry)
    dump_yaml(data, INDEX)

    used_tag = used_tag_of(settings)
    if changed:
        print(
            f"タグ付けしました: {entry['path']} に「{used_tag}」を追加"
            f" -> {entry['abspath']}"
        )
    else:
        print(f"既にタグ済みでした: {entry['path']}（「{used_tag}」）")


def load_index(settings: dict | None = None) -> dict:
    """`state/clip_index.yaml` を読み込む。

    索引がまだ無く `settings` が渡されていれば、その場で作り直す。

    Args:
        settings: `config/settings.yaml` を読み込んだ設定辞書。
            `None` の場合、索引が無ければ空の辞書を返す（再構築しない）。

    Returns:
        索引データ。索引が無く再構築もしない場合は空の辞書。

    """
    if not INDEX.exists():
        if settings is None:
            return {}
        cmd_rebuild(settings)
    return load_yaml(INDEX) or {}


def canonical_clip_path(data: dict, name: str) -> str | None:
    """`meta.source_clip` の表記揺れを索引上の正規パスに名寄せする。

    `clip_usage` の集計キーと `clip_index.yaml` の `path` を必ず一致させる
    ために使う（両者がズレると、そのクリップの使用回数が常に0のままになり
    `--unused` が使用済みクリップを再提示してしまう）。

    Args:
        data: `state/clip_index.yaml` を読み込んだ索引データ。
        name: `meta.source_clip` に書かれた文字列。

    Returns:
        索引の `path`。索引に対応するクリップが無い場合と、接尾辞を無視した
        照合で複数件に該当して1件に絞れない場合は `None`
        （呼び出し側は元の文字列のまま扱う）。

    """
    try:
        entry = find_clip_entry(data, name)
    except AmbiguousClipError:
        return None
    return str(entry["path"]) if entry else None


def mark_entry_used(settings: dict, entry: dict) -> bool:
    """索引エントリが指すクリップ本体に使用済みタグを付ける（冪等）。

    索引データ（`entry` を含む辞書）の `tags` も同時に更新するが、
    `state/clip_index.yaml` への書き出しは呼び出し側の責務とする
    （複数件をまとめてタグ付けするとき、書き出しを1回で済ませるため）。

    Args:
        settings: `config/settings.yaml` を読み込んだ設定辞書。
        entry: `find_clip_entry` が返した索引エントリ（更新される）。

    Returns:
        実際にクリップ本体を書き換えたら `True`、既にタグ済みなら `False`。

    Raises:
        ValueError: クリップに frontmatter が無い、または閉じられていない場合。

    """
    used_tag = used_tag_of(settings)
    changed = add_frontmatter_tag(Path(entry["abspath"]), used_tag)
    if used_tag not in entry.get("tags", []):
        entry.setdefault("tags", []).append(used_tag)
    return changed

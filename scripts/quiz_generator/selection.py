"""確定済みの問題群から、ジャンル配分に沿って題材の重なりが少ない N 問を選ぶロジック。

CLI エントリポイントは `scripts/select_questions.py`。

選び方:
    1. 各問を「答え（2回）＋サブタグ＋問題文」の文字 2-gram TF-IDF ベクトルにする
       （ふりがな `（…）` は除く。文書の 20% 以上に出る 2-gram は捨てる）。
    2. 2問の類似度 = ベクトルのコサイン類似度
       + `SUBTAG_PENALTY` × 共有するサブタグの数。
       `SUBTAG_STOPWORDS` は数えない（表記ゆれは `check_tags.py subtags-fix` で
       先に揃えておく）。
    3. `config/genre_targets.yaml` の `targets`（％）から件数の枠を決める。在庫が枠に
       届かないジャンルは在庫まで（無理に近づけない）とし、余った枠は目標との差が
       最も大きいジャンルへ1件ずつ配る。
    4. 枠の残っている候補のうち「既に選んだ問との最大類似度」が最小のものを1件ずつ
       選ぶ（max-min 多様性の貪欲法）。類似度はジャンルをまたいで計算する。
"""

from __future__ import annotations

import math
import random
import re
from collections import Counter
from typing import TYPE_CHECKING

from quiz_generator.common import (
    ROOT,
    is_dropped,
    load_yaml,
    normalize_answer,
    work_items,
)
from quiz_generator.export_yaml import to_schema

if TYPE_CHECKING:
    from pathlib import Path

GENRE_TARGETS = ROOT / "config" / "genre_targets.yaml"

SUBTAG_PENALTY = 0.1
DF_CUTOFF = 0.2
# 多くの問題に付き、題材の近さを表さないサブタグ（必要に応じて足す）
SUBTAG_STOPWORDS = {"人物", "日本"}

_READING_RE = re.compile(r"（.*?）")
_PUNCT_RE = re.compile(r"[\s，、。「」『』・？,]")


def load_confirmed(root: Path = ROOT, *, include_sources: bool = True) -> list[dict]:
    """人間の確認が済んだ問題（`archive/` と `reviewed/`）だけを読む。

    `output/all.yaml` には未レビューのバッチが含まれうるうえ、エクスポート後は
    区別できないので、出題セットの選択元にはこちらを使う。`【削除】` 注記付きと
    不採用の項目は除く。同じファイル名が両方にあれば `archive/` を優先し、
    問題文と答えが同じものは1つにまとめる。

    Args:
        root: リポジトリのルート。
        include_sources: 出典を comments に含めるか。

    Returns:
        quiz-yaml-go 形式の問題のリスト。

    """
    archived = sorted((root / "archive").glob("*.yaml"))
    names = {p.name for p in archived}
    reviewed = [
        p for p in sorted((root / "reviewed").glob("*.yaml")) if p.name not in names
    ]
    out: list[dict] = []
    seen: set[tuple[str, str]] = set()
    for path in archived + reviewed:
        for item in work_items(load_yaml(path)):
            status = str((item.get("meta") or {}).get("status", "accepted"))
            if is_dropped(item) or status != "accepted":
                continue
            key = (
                normalize_answer(str(item.get("question", ""))),
                answer_key(item.get("answer", "")),
            )
            if key not in seen:
                seen.add(key)
                out.append(to_schema(item, include_sources))
    return out


def genre_of(item: dict) -> str:
    """問題の第1タグ（ジャンル）を返す。タグが無ければ空文字列。"""
    tags = item.get("tags") or []
    return str(tags[0]) if tags else ""


def answer_key(answer: str) -> str:
    """答えの照合キー（ふりがなを外して正規化したもの）を返す。"""
    return normalize_answer(_READING_RE.sub("", str(answer)))


def _norm_subtag(tag: str) -> str:
    t = str(tag)
    if t.endswith("学") and len(t) > 2:  # noqa: PLR2004 「生物学」→「生物」。「化学」は残す
        t = t[:-1]
    return t


def _doc_text(item: dict) -> str:
    ans = _READING_RE.sub("", str(item.get("answer", "")))
    sub = " ".join(str(t) for t in (item.get("tags") or [])[1:])
    q = _READING_RE.sub("", str(item.get("question", "")))
    return f"{ans} {ans} {sub} {q}"


def _bigrams(s: str) -> Counter:
    s = _PUNCT_RE.sub("", s)
    return Counter(s[i : i + 2] for i in range(len(s) - 1))


class Similarity:
    """問題どうしの類似度（2-gram TF-IDF のコサイン＋サブタグの共有）を計算する。"""

    def __init__(self, items: list[dict]) -> None:
        """`items` 全体から TF-IDF の重みとサブタグ集合を作る。

        Args:
            items: 候補となる問題の一覧。

        """
        docs = [_bigrams(_doc_text(it)) for it in items]
        df = Counter(g for d in docs for g in d)
        n = len(docs)
        self.vecs: list[dict[str, float]] = []
        for d in docs:
            v = {
                g: c * math.log(n / df[g])
                for g, c in d.items()
                if df[g] < n * DF_CUTOFF
            }
            norm = math.sqrt(sum(x * x for x in v.values())) or 1.0
            self.vecs.append({g: x / norm for g, x in v.items()})
        self.subs = [
            {_norm_subtag(t) for t in (it.get("tags") or [])[1:]} - SUBTAG_STOPWORDS
            for it in items
        ]

    def text(self, a: int, b: int) -> float:
        """本文のコサイン類似度だけを返す。"""
        va, vb = self.vecs[a], self.vecs[b]
        if len(va) > len(vb):
            va, vb = vb, va
        return sum(x * vb.get(g, 0.0) for g, x in va.items())

    def __call__(self, a: int, b: int) -> float:
        """本文の類似度にサブタグ共有の加点を足した値を返す。"""
        return self.text(a, b) + SUBTAG_PENALTY * len(self.subs[a] & self.subs[b])


def load_targets(path: Path = GENRE_TARGETS) -> dict[str, float]:
    """`genre_targets.yaml` の `targets`（ジャンル → ％）を読む。"""
    doc = load_yaml(path) or {}
    return {str(k): float(v) for k, v in (doc.get("targets") or {}).items()}


def allocate_quota(
    targets: dict[str, float], stock: dict[str, int], total: int
) -> dict[str, int]:
    """目標％と在庫からジャンルごとの件数を決める。

    Args:
        targets: ジャンル → 目標％。
        stock: ジャンル → 選べる問題数。
        total: 選ぶ総数。

    Returns:
        ジャンル → 件数。在庫が足りないジャンルは在庫までで止める。

    Raises:
        ValueError: 在庫の合計が `total` に届かないとき。

    """
    if sum(stock.get(g, 0) for g in targets) < total:
        msg = f"対象ジャンルの在庫が {total} 問に足りません"
        raise ValueError(msg)
    weight = sum(targets.values()) or 1.0
    quota = {
        g: min(math.floor(t * total / weight), stock.get(g, 0))
        for g, t in targets.items()
    }
    while sum(quota.values()) < total:
        g = max(
            (g for g in targets if quota[g] < stock.get(g, 0)),
            key=lambda g: targets[g] / weight - quota[g] / total,
        )
        quota[g] += 1
    return quota


def select(  # noqa: PLR0913
    items: list[dict],
    total: int,
    targets: dict[str, float],
    *,
    seed: int = 0,
    exclude: set[int] | None = None,
    fixed: list[int] | None = None,
    sim: Similarity | None = None,
) -> list[int]:
    """ジャンルの枠を守りながら max-min 多様性で `total` 問を選ぶ。

    Args:
        items: 候補となる問題の一覧。
        total: 選ぶ総数。
        targets: ジャンル → 目標％。ここに無いジャンルの問題は選ばない。
        seed: 同点のときの順序を決める乱数の種。
        exclude: 選ばない問題の添字。
        fixed: 先に選んだものとして扱う問題の添字（差し替え時に残りを固定する用）。
        sim: 類似度計算器。省略時は `items` から作る。

    Returns:
        選んだ問題の添字（`fixed` を先頭に含む、選んだ順）。

    """
    sim = sim or Similarity(items)
    exclude = exclude or set()
    chosen = list(fixed or [])
    # ジャンル順（targets の並び）→ 元の順に並べてからシャッフルする
    # （seed が同じなら結果も同じ）
    pool = [
        i
        for g in targets
        for i, it in enumerate(items)
        if genre_of(it) == g and i not in exclude and i not in chosen
    ]
    stock = Counter(genre_of(items[i]) for i in pool + chosen)
    remaining = allocate_quota(targets, stock, total)
    for i in chosen:
        remaining[genre_of(items[i])] -= 1
    random.Random(seed).shuffle(pool)
    best = {i: max((sim(i, j) for j in chosen), default=0.0) for i in pool}
    while len(chosen) < total:
        cands = [i for i in pool if remaining[genre_of(items[i])] > 0]
        pick = min(cands, key=lambda i: best[i])
        chosen.append(pick)
        pool.remove(pick)
        remaining[genre_of(items[pick])] -= 1
        for i in pool:
            best[i] = max(best[i], sim(i, pick))
    return chosen


def replacement_candidates(  # noqa: PLR0913
    items: list[dict],
    chosen: list[int],
    genre: str,
    sim: Similarity,
    *,
    exclude: set[int] | None = None,
    top: int = 5,
) -> list[tuple[float, int]]:
    """`genre` の未選択問を、選択済みとの最大類似度が小さい順に `top` 件返す。"""
    exclude = exclude or set()
    cands = [
        (max((sim(i, j) for j in chosen), default=0.0), i)
        for i, it in enumerate(items)
        if genre_of(it) == genre and i not in chosen and i not in exclude
    ]
    return sorted(cands)[:top]


def most_similar_pairs(
    chosen: list[int], sim: Similarity, top: int = 15
) -> list[tuple[float, int, int]]:
    """選んだ問どうしで類似度の高いペアを上位 `top` 件返す。"""
    pairs = [(sim(a, b), a, b) for x, a in enumerate(chosen) for b in chosen[x + 1 :]]
    return sorted(pairs, reverse=True)[:top]


def find_by_answer(items: list[dict], answer: str) -> list[int]:
    """答えが一致する問題の添字を返す（ふりがな・表記ゆれは無視して照合する）。"""
    key = answer_key(answer)
    return [i for i, it in enumerate(items) if answer_key(it.get("answer", "")) == key]


def index_of(items: list[dict], item: dict) -> int | None:
    """`item` と問題文・答えが一致する問題の添字を `items` から探す。"""
    for i, it in enumerate(items):
        if it.get("question") == item.get("question") and it.get("answer") == item.get(
            "answer"
        ):
            return i
    return None

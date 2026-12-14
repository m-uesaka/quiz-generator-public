"""問題文・answer・spell・criteria の機械的に判定できる項目を検査する（lint）。

CLI エントリポイントは `scripts/lint_questions.py`。

文字列の照合だけで判定できる項目だけを扱う。判断が要る項目（語順・節構造・
言い換えによるネタバレなど）は `quiz-style-reviewer` の担当なので扱わない。
自分の作問ルールのうち機械的に判定できるものがあれば、`lint_question_text` に
検査を足していく想定。

指摘の種類:

- `L00` … question が空
- `L01` … 1つの疑問文になっていない（`config/quiz_question_style_guide.md` §1・§5）
- `L02` … 字数が目安・上限を超えている（`config/settings.yaml` の `limits`）
- `L03` … 問題文への答えの漏れ（同 §3）
- `L04` … spell・criteria の書式（`config/quiz_notation_rules.md`）

指摘の重さは3段階:

- `error` … 規則違反がほぼ確実。直してから書き出す。
- `warn`  … 違反の可能性が高いが、文脈次第で正しいこともある。見て判断する。
- `info`  … 判断の材料を示すだけ。
"""

from __future__ import annotations

import re
from dataclasses import asdict, dataclass

from quiz_generator.common import is_dropped

LEVELS = ("error", "warn", "info")

# 字数の既定値（`config/settings.yaml` に設定が無いときに使う）
DEFAULT_SOFT_MAX = 120
DEFAULT_HARD_MAX = 160

# ふりがな：全角括弧にひらがな（と中黒・長音）だけが入っているもの
FURIGANA_RE = re.compile(r"（[ぁ-ゖー・]+）")
# 答えの欄の読み：ひらがなに加え、カタカナの読みも拾う
ANSWER_READING_RE = re.compile(r"（[ぁ-ゖァ-ヺー・]+）")
# ラテン文字・ギリシア文字の略号・記号に添えたカタカナの読み（「α（アルファ）」）
LATIN_RUBY_RE = re.compile(r"(?<=[A-Za-z0-9'’.α-ωΑ-Ω])（[ァ-ヺー・0-9０-９ 　]+）")
# 漢字・題名に添えたカタカナを含む読み（「上海（シャンハイ）」）。
# ひらがなだけの読みは FURIGANA_RE が外す
KANA_RUBY_RE = re.compile(
    r"(?<=[一-龥々〆ヶ」』])（[ぁ-ゖァ-ヺー・]*[ァ-ヺ][ぁ-ゖァ-ヺー・]*）"
)
# かなの連続（答え全体の読みの復元で、本体のかなが読みに含まれるかを見る）
KANA_RUN_RE = re.compile(r"[ぁ-ゖァ-ヺー]+")
# 語ごとのふりがな（「雪（ゆき）」）。漢字・ラテン文字などの本体を読みに置き換える
RUBY_BASE_RE = re.compile(
    r"[一-龥々〆ヶA-Za-z0-9Ａ-Ｚａ-ｚ０-９'’.]+（([ぁ-ゖァ-ヺー・]+)）"
)
PAREN_RE = re.compile(r"（([^（）]*)）")
QUOTES_RE = re.compile(r"[『』「」]")
# 題名・引用の中身。原題の句読点・疑問符なので検査から外す
QUOTED_RE = re.compile(r"『[^』]*』|「[^」]*」")
# 文字種の連続（漢字／カタカナ／ラテン文字）。答えを部分語に分けるのに使う
KANJI_RUN_RE = re.compile(r"[一-龥々〆ヶ]+")
KATAKANA_RUN_RE = re.compile(r"[ァ-ヺー]+")
LATIN_RUN_RE = re.compile(r"[A-Za-zＡ-Ｚａ-ｚ0-9０-９]+")
# 文末の頭名詞（「〜の小説家は誰でしょう？」「〜を何というでしょう？」）
HEAD_NOUN_RE = re.compile(
    r"([一-龥々〆ヶァ-ヺーA-Za-z]+)(?:は|を)"
    r"(?:誰|何|どこ|いつ|いくつ|なんと)[^，、]*でしょう？$"
)
# 文末の「何〜というでしょう？」（「何現象というでしょう？」）
TAIL_RE = re.compile(r"何[^，、]*でしょう？$")

MIN_PART_LEN = 2
SPELL_NONE = frozenset({"なし", "無し", "-", "ー"})
CRITERIA_KEYS = ("ok", "ng", "repeat")


@dataclass
class Finding:
    """Lint の指摘1件。

    Attributes:
        item_id: 問題の ID（`id` が無ければ `ファイル名#番号`）。
        level: `error` / `warn` / `info`。
        code: 指摘の種類（`L01` など）。
        message: 指摘の本文。

    """

    item_id: str
    level: str
    code: str
    message: str

    def to_dict(self) -> dict:
        """YAML 出力用の辞書にする。

        Returns:
            フィールド名をキーにした辞書。

        """
        return asdict(self)


def strip_furigana(text: str) -> str:
    """ふりがなの括弧を取り除く。

    ひらがなだけの全角括弧、漢字や題名に添えたカタカナを含む読み、ラテン文字の
    略号・記号に添えたカタカナの読みを外す。字数の計測と答えの照合に使う
    （答えの照合では読みの中の漏れも拾うため、元の文も併せて調べる）。

    Args:
        text: 対象の文字列。

    Returns:
        ふりがなを除いた文字列。

    """
    text = FURIGANA_RE.sub("", text)
    text = KANA_RUBY_RE.sub("", text)
    return LATIN_RUBY_RE.sub("", text)


def length_limits(settings: dict) -> tuple[int, int]:
    """字数の目安と上限を設定から読む。

    Args:
        settings: `config/settings.yaml` の内容。

    Returns:
        `(目安, 上限)`。上限の設定が目安より小さいときは目安にそろえる。

    """
    limits = settings.get("limits") or {}
    soft = int(limits.get("question_length_soft_max", DEFAULT_SOFT_MAX))
    hard = int(limits.get("question_length_hard_max", DEFAULT_HARD_MAX))
    return soft, max(soft, hard)


def answer_core(answer: str) -> str:
    """答えの欄から、照合に使う答えの本体を取り出す。

    ふりがな・原語表記などの括弧書きと、作品名の『』・成句の「」を外す。

    Args:
        answer: answer 欄の文字列。

    Returns:
        答えの本体。

    """
    return QUOTES_RE.sub("", PAREN_RE.sub("", answer)).strip()


def answer_readings(answer: str) -> list[str]:
    """答えの欄のふりがな（ひらがな・カタカナの読み）を、中黒を除いてすべて取り出す。

    Args:
        answer: answer 欄の文字列。

    Returns:
        ふりがなのリスト（例: `["なつめそうせき"]`）。

    """
    return [
        m.group(0)[1:-1].replace("・", "") for m in ANSWER_READING_RE.finditer(answer)
    ]


def _kana_runs_in_order(body: str, reading: str) -> bool:
    """本体のかなの連続がすべて、順に読みの中に現れるかを返す。"""
    pos = 0
    for run in KANA_RUN_RE.findall(body):
        i = reading.find(run, pos)
        if i < 0:
            return False
        pos = i + len(run)
    return True


def answer_reading(answer: str) -> str | None:
    """答えの欄のふりがなから、答え全体の読みを復元する。

    次のどちらかで復元できた場合だけ読みを返す。

    - 末尾のふりがなが答え全体を覆う（「春の海（はるのうみ）」。本体のかなが
      すべて順に読みに含まれる）。
    - 語ごとのふりがなを並べ、かなをそのまま残すと漢字・ラテン文字が残らない
      （「春（はる）の海（うみ）」）。

    「春（はる）の海」のように一部の読みしか分からない場合は `None` を返す
    （部分の読みは `answer_readings` で取る）。

    Args:
        answer: answer 欄の文字列。

    Returns:
        答え全体の読み（例: `なつめそうせき`）。復元できなければ `None`。

    """
    text = QUOTES_RE.sub("", answer).strip()
    matches = list(ANSWER_READING_RE.finditer(text))
    if not matches:
        return None
    last = matches[-1]
    tail = PAREN_RE.sub("", text[last.end() :]).strip()
    if len(matches) == 1 and not tail:
        body = PAREN_RE.sub("", text[: last.start()]).replace("・", "")
        reading = last.group(0)[1:-1].replace("・", "")
        if _kana_runs_in_order(body, reading):
            return reading
    restored = RUBY_BASE_RE.sub(lambda m: m.group(1), text)
    restored = PAREN_RE.sub("", restored).replace("・", "").replace(" ", "")
    restored = restored.replace("　", "")
    if restored and KANA_RUN_RE.fullmatch(restored):
        return restored
    return None


def answer_parts(core: str) -> list[str]:
    """答えの本体を、問題文と照合する部分語に分ける。

    中黒・空白で区切った語と、文字種（漢字／カタカナ／ラテン文字）の連続を
    それぞれ部分語として返す。題名の中の語や、カタカナ表記の人名の姓・名を
    拾うため。

    Args:
        core: `answer_core` で取り出した答えの本体。

    Returns:
        `MIN_PART_LEN` 文字以上で、答えの本体そのものとは異なる部分語のリスト。

    """
    parts = [tok for tok in re.split(r"[・＝=\s　]+", core) if tok]
    for rx in (KANJI_RUN_RE, KATAKANA_RUN_RE, LATIN_RUN_RE):
        parts.extend(rx.findall(core))
    seen: list[str] = []
    for p in parts:
        if len(p) >= MIN_PART_LEN and p != core and p not in seen:
            seen.append(p)
    return seen


def _sentence(item_id: str, q: str) -> list[Finding]:
    """1つの疑問文になっているかを検査する。"""
    out: list[Finding] = []
    unquoted = QUOTED_RE.sub("『』", q)
    if "。" in unquoted:
        msg = "問題文に「。」がある（1つの疑問文にする）"
        out.append(Finding(item_id, "error", "L01", msg))
    if not q.endswith(("？", "?")):
        msg = "問題文が「？」で終わっていない"
        out.append(Finding(item_id, "error", "L01", msg))
    elif not q[:-1].endswith("でしょう"):
        msg = "問題文が「〜でしょう？」で終わっていない"
        out.append(Finding(item_id, "warn", "L01", msg))
    if unquoted.count("？") + unquoted.count("?") > 1:
        msg = "「？」が2つ以上ある（1問に複数の問いを詰め込まない）"
        out.append(Finding(item_id, "error", "L01", msg))
    return out


def _length(item_id: str, q: str, settings: dict) -> list[Finding]:
    """字数（ふりがなを除く）を検査する。"""
    soft, hard = length_limits(settings)
    n = len(strip_furigana(q))
    if n > hard:
        msg = f"{n}字（ふりがなを除く）で上限{hard}字を超えている"
        return [Finding(item_id, "warn", "L02", msg)]
    if n > soft:
        msg = f"{n}字（ふりがなを除く）で目安{soft}字を超えている"
        return [Finding(item_id, "info", "L02", msg)]
    return []


def lint_question_text(item_id: str, q: str, settings: dict) -> list[Finding]:
    """問題文の文字面だけで判定できる項目を検査する。

    Args:
        item_id: 指摘に付ける問題の ID。
        q: 問題文。
        settings: `config/settings.yaml` の内容（字数の上限を読む）。

    Returns:
        指摘のリスト。

    """
    return [*_sentence(item_id, q), *_length(item_id, q, settings)]


def _leak_core(item_id: str, q: str, core: str) -> list[Finding]:
    """答えの本体・部分語が問題文に出ていないかを検査する。"""
    # ふりがなを外した文（読みに挟まれた語をつなげて照合する）と、元の文（読みの
    # 括弧の中に答えが出ている場合を拾う）の両方を調べる
    texts = (strip_furigana(q), q)
    if any(core in t or core.replace("・", "") in t.replace("・", "") for t in texts):
        # 1文字の答えは別の語の一部に偶然現れやすいので、断定しない
        level = "error" if len(core) >= MIN_PART_LEN else "warn"
        msg = f"問題文に答え『{core}』がそのまま出ている"
        return [Finding(item_id, level, "L03", msg)]
    bodies = []
    for t in texts:
        m = HEAD_NOUN_RE.search(t)
        bodies.append(TAIL_RE.sub("", t[: m.start()] if m else t))
    hits = [p for p in answer_parts(core) if any(p in b for b in bodies)]
    if not hits:
        return []
    words = "、".join(f"「{h}」" for h in hits)
    msg = f"問題文に答えの一部がある: {words}（答えを割らない用法か確かめる）"
    return [Finding(item_id, "warn", "L03", msg)]


def _leak_reading(item_id: str, q: str, answer: str) -> list[Finding]:
    """答えの読みが問題文に出ていないかを検査する。"""
    q_flat = q.replace("・", "")
    reading = answer_reading(answer)
    if reading and len(reading) >= MIN_PART_LEN and reading in q_flat:
        msg = f"問題文に答えの読み「{reading}」がある"
        return [Finding(item_id, "error", "L03", msg)]
    hits = [
        r
        for r in answer_readings(answer)
        if r != reading and len(r) >= MIN_PART_LEN and r in q_flat
    ]
    if not hits:
        return []
    words = "、".join(f"「{h}」" for h in hits)
    msg = f"問題文に答えの一部の読みがある: {words}（答えを割らない用法か確かめる）"
    return [Finding(item_id, "warn", "L03", msg)]


def lint_answer_leak(item_id: str, q: str, item: dict) -> list[Finding]:
    """問題文への答えの漏れを検査する。

    答えの本体・全体の読みがそのまま出ていれば error、答えの部分語・部分の読み・
    criteria.ok の別解が出ていれば warn にする。文末の頭名詞・疑問詞の部分
    （「〜山脈はどこでしょう？」）は答えの種別を示す場所なので、部分語の照合から外す。

    Args:
        item_id: 指摘に付ける問題の ID。
        q: 問題文。
        item: 1問分の辞書（answer・criteria を読む）。

    Returns:
        指摘のリスト。

    """
    answer = str(item.get("answer") or "")
    core = answer_core(answer)
    if not core:
        return []
    out = [*_leak_core(item_id, q, core), *_leak_reading(item_id, q, answer)]
    texts = (strip_furigana(q), q)
    crit = item.get("criteria")
    ok_list = crit.get("ok") if isinstance(crit, dict) else None
    # 不正な形の criteria は _criteria_shape（L04）に任せ、ここでは照合しない
    for alt in ok_list if isinstance(ok_list, list) else []:
        alt_core = answer_core(str(alt))
        if (
            len(alt_core) >= MIN_PART_LEN
            and alt_core != core
            and any(alt_core in t for t in texts)
        ):
            msg = f"criteria.ok の別解『{alt_core}』が問題文に出ている"
            out.append(Finding(item_id, "warn", "L03", msg))
    return out


def _criteria_shape(item_id: str, crit: object) -> list[Finding]:
    """Criteria が ok/ng/repeat の3つのリストだけでできているか検査する。"""
    if crit is None:
        return []
    if not isinstance(crit, dict):
        return [Finding(item_id, "error", "L04", "criteria が辞書になっていない")]
    out: list[Finding] = []
    extra = set(crit) - set(CRITERIA_KEYS)
    if extra:
        msg = f"criteria に ok/ng/repeat 以外のキー: {sorted(map(str, extra))}"
        out.append(Finding(item_id, "error", "L04", msg))
    for k in CRITERIA_KEYS:
        v = crit.get(k)
        if v is not None and not isinstance(v, list):
            msg = f"criteria.{k} がリストになっていない"
            out.append(Finding(item_id, "error", "L04", msg))
    return out


def lint_fields(item_id: str, item: dict) -> list[Finding]:
    """Spell・criteria の書式を検査する。

    Args:
        item_id: 指摘に付ける問題の ID。
        item: 1問分の辞書。

    Returns:
        指摘のリスト。

    """
    out: list[Finding] = []
    spell = item.get("spell")
    if spell is not None and str(spell).strip() in SPELL_NONE:
        msg = f"spell が「{spell}」（原語表記が無いなら欄ごと省略する）"
        out.append(Finding(item_id, "error", "L04", msg))
    out.extend(_criteria_shape(item_id, item.get("criteria")))
    return out


def is_lint_target(item: dict) -> bool:
    """Lint の対象にする項目か判定する。

    不採用（`meta.status: rejected`）と、`【削除】` 注記付きの項目は対象外。

    Args:
        item: 1問分の辞書。

    Returns:
        対象なら `True`。

    """
    if (item.get("meta") or {}).get("status") == "rejected":
        return False
    return not is_dropped(item)


def lint_item(item: dict, index: int, settings: dict, label: str = "") -> list[Finding]:
    """1問分を検査する。

    Args:
        item: 1問分の辞書。
        index: バッチ内の通し番号（1始まり。`id` が無いときの表示用）。
        settings: `config/settings.yaml` の内容。
        label: `id` が無いとき（output/ reviewed/ の形式）に番号の前に付ける名前。

    Returns:
        指摘のリスト。

    """
    item_id = str(item.get("id") or f"{label}#{index}")
    q = str(item.get("question") or "").strip()
    if not q:
        return [Finding(item_id, "error", "L00", "question が空")]
    return [
        *lint_question_text(item_id, q, settings),
        *lint_answer_leak(item_id, q, item),
        *lint_fields(item_id, item),
    ]

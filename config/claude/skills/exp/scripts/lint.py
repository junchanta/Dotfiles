#!/usr/bin/env python3
"""日本語の説明文を点検し、読みづらくなる書き方を行番号つきで挙げる。

使い方:
    python3 lint.py <ファイル>           # ファイルを点検する
    python3 lint.py -                    # 標準入力を点検する
    python3 lint.py --chat <ファイル>    # チャットの返答の下書きを点検する。節の区切りも見る

--chat を付けると、節の見出しが # で書かれているか、見出しに番号があるか、
1 つの節が長すぎないかも点検する。## より下の見出しは、チャットの画面で本文と見分けにくい。
あわせて、見出しを付ける長さの説明かどうかを段落の数で点検する。

点検するのは、読点の位置、切り離した短い文、指示語、「〜のは…である」の文、
見出し、表のセルである。形態素解析は使わず、文字の並びで判定する。
そのため、挙げるのは確かめる候補である。誤って挙げる箇所も、挙げ損なう箇所もある。
たとえば「（口頭）が、」の逆接の「が」を挙げ、「ねこが、」のようにひらがなの名詞に付く助詞は挙げない。
挙げた箇所を読み直し、SKILL.md の規則に当てはまるものだけを直す。

コードブロック（``` と ~~~）の中、YAML の front matter、1 行の中の「…」で引用した語句、
「悪い例」「直す前」を含む行は点検しない。見出しは # から ###### の行、表は | で始まる行を見る。
"""

from __future__ import annotations

import re
import sys

# 節の切れ目として読点を打ってよい語。語の最後が「で」「に」でも、助詞の直後とは数えない
CONNECTIVE_BEFORE_COMMA = (
    "一方で", "他方で", "その上で", "そのうえで", "途中で", "ところで", "あとで", "後で",
    "次に", "最後に", "最初に", "同時に", "さらに", "逆に", "特に", "とくに", "実際に", "代わりに",
    "かわりに", "ほかに", "他に", "同様に", "反対に", "一般に", "要するに", "ために", "ように",
    "ときに", "場合に", "うちに", "前に", "後に", "たびに",
)

# 文頭の条件の句の終わり。この後の読点は、節の切れ目の読点である
CONDITION_BEFORE_WA = ("ときは", "場合は", "際は", "うちは", "あとは", "後は", "までは", "以外は", "かぎりは", "限りは")

# 文の先頭に置く接続の語
SENTENCE_CONNECTIVES = (
    "そのため", "このため", "しかし", "ただし", "また", "一方", "つまり", "そこで", "なお",
    "さらに", "たとえば", "例えば", "そして", "したがって", "その結果", "ところが", "だが",
    "けれども", "それでも", "そのうえ", "その上", "すると", "次に", "まず", "最後に", "逆に",
    "ただ", "なぜなら", "それに", "加えて", "同様に", "ゆえに", "よって",
)

# 見出しに入れない、含みのある語
VAGUE_HEADING_WORDS = ("本当の", "真の", "実は", "残る", "本質", "核心", "正体", "ポイント")

# 指示語。表のセルと見出しでは、指す名詞が同じ場所にないので使わない
POINTING_WORDS = re.compile(r"(ここ[はをがにで]|これ[はをがに]|それ[はをがに]|この形|この案|この方式|その形|その案)")

HIRAGANA = re.compile(r"[ぁ-ゖ]")
SENTENCE_END = re.compile(r"(?<=。)")


def is_hiragana(ch: str) -> bool:
    return bool(HIRAGANA.fullmatch(ch))


def strip_markup(text: str) -> str:
    """行内のコードを 1 文字に、「…」の引用を同じ長さの記号に置き換え、強調の記号とリンクの URL を外す"""
    text = re.sub(r"`[^`]*`", "C", text)
    text = re.sub(r"「[^「」]*」", lambda quoted: "Ｑ" * len(quoted.group(0)), text)
    text = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", text)
    return text.replace("**", "").replace("__", "")


class Finding:
    def __init__(self, line: int, rule: str, message: str, excerpt: str):
        self.line = line
        self.rule = rule
        self.message = message
        self.excerpt = excerpt


def comma_findings(sentence: str, line: int) -> tuple[list[Finding], int, int]:
    """1 文の読点を調べる。戻り値は、挙げる箇所、読点の数、規則に合わない読点の数"""
    findings: list[Finding] = []
    commas = 0
    after_particle = 0
    for match in re.finditer("、", sentence):
        commas += 1
        pos = match.start()
        if pos < 2:
            continue
        particle = sentence[pos - 1]
        before = sentence[pos - 2]
        head = sentence[:pos]
        rest = sentence[pos + 1 :]

        if any(head.endswith(word) for word in CONNECTIVE_BEFORE_COMMA):
            continue

        noun_before = (not is_hiragana(before)) or head.endswith("さん" + particle)

        if particle == "は":
            # 「では、」「には、」「とは、」は、文頭の条件や範囲の句の後の読点である
            if before in "でにとらも" or head.endswith(CONDITION_BEFORE_WA):
                continue
            topic_is_short = len(head) <= 21
            # すぐ後ろに別の主語をもつ節が続くなら、読点を打ってよい
            another_subject_follows = bool(re.search(r"(?<![たな])が", rest.split("、")[0]))
            if topic_is_short and not another_subject_follows:
                after_particle += 1
                findings.append(
                    Finding(line, "読点", "短い主題の直後の読点。後ろに別の主語をもつ節がなければ、読点を消す", sentence[: pos + 12])
                )
        elif particle == "が" and noun_before:
            after_particle += 1
            findings.append(
                Finding(
                    line,
                    "読点",
                    "「が」の直後の読点。主語を示す「が」なら、読点を消すか語順を入れ替える。逆接の「が」なら、そのままでよい",
                    sentence[max(0, pos - 14) : pos + 12],
                )
            )
        elif particle in "をに" and noun_before:
            after_particle += 1
            findings.append(
                Finding(
                    line,
                    "読点",
                    f"「{particle}」の直後の読点。名詞に付く「{particle}」なら、読点を消すか語順を入れ替える",
                    sentence[max(0, pos - 14) : pos + 12],
                )
            )
        elif particle == "で" and noun_before:
            findings.append(
                Finding(
                    line,
                    "読点・確認",
                    "「で」の直後の読点。手段や場所の「で」なら読点を消す。「〜であり」の意味の「で」なら、そのままでよい",
                    sentence[max(0, pos - 14) : pos + 12],
                )
            )
    return findings, commas, after_particle


DIVIDER = re.compile(r"^(-{3,}|\*{3,}|_{3,})$")
LIST_ITEM = re.compile(r"^(?:[-*+]|\d+[.)])\s+")

# 見出しを付けずに書く説明の、段落の数の上限
PARAGRAPH_LIMIT = 6


def layout_findings(lines: list[str]) -> list[Finding]:
    """チャットの返答の、節の区切りと段落の数を調べる。節の見出しは「# 」で始まる行である。

    段落は、空行、見出し、コードブロックの直後から始まる本文の行で数える。
    箇条書き、表、コードブロックは段落に数えない。
    """
    findings: list[Finding] = []
    section_findings: list[Finding] = []
    in_code = False
    headings: list[tuple[int, str]] = []
    paragraphs: list[int] = []
    section_start = 0
    section_lines = 0
    # 直前の行の種類。段落の始まりを見分けるために持つ
    previous = "blank"

    def close_section(end_line: int) -> None:
        if section_lines > 12:
            section_findings.append(
                Finding(
                    section_start or 1,
                    "節の長さ",
                    f"節が {section_lines} 行ある。12 行を超えたら、節を分けるか文を削る",
                    f"{section_start or 1} 行目から {end_line} 行目",
                )
            )

    for number, raw in enumerate(lines, start=1):
        stripped = raw.strip()
        if stripped.startswith(("```", "~~~")):
            in_code = not in_code
            section_lines += 1
            previous = "code"
            continue
        if in_code:
            continue
        if not stripped:
            previous = "blank"
            continue
        if stripped.startswith("# "):
            close_section(number - 1)
            headings.append((number, stripped[2:].strip()))
            section_start = number
            section_lines = 0
            previous = "heading"
        elif re.match(r"^#{2,6}\s", stripped):
            findings.append(
                Finding(number, "見出し", "節の見出しは # で書く。## より下の見出しは、チャットの画面で本文と見分けにくい", stripped)
            )
            previous = "heading"
        elif DIVIDER.match(stripped):
            findings.append(Finding(number, "区切り", "区切り線は見づらいので使わない。節は # の見出しで分ける", stripped))
            previous = "blank"
        else:
            section_lines += 1
            if stripped.startswith("|"):
                previous = "table"
            elif LIST_ITEM.match(stripped):
                previous = "list"
            elif previous in ("blank", "heading", "code"):
                paragraphs.append(number)
                previous = "prose"
    close_section(len(lines))

    if headings:
        # 見出しのない説明は段落の数で長さを見るので、節の行数は見出しがあるときだけ挙げる
        findings.extend(section_findings)
        if len(paragraphs) <= PARAGRAPH_LIMIT:
            findings.append(
                Finding(
                    headings[0][0],
                    "見出し・確認",
                    f"段落が {len(paragraphs)} 個の説明に見出しがある。1 つの問いに答える説明なら、見出しを外して段落で書く。"
                    "互いに独立した話題を並べた返答なら、そのままでよい",
                    headings[0][1],
                )
            )
    elif len(paragraphs) > PARAGRAPH_LIMIT:
        findings.append(
            Finding(
                paragraphs[PARAGRAPH_LIMIT],
                "全体の長さ",
                f"見出しのない説明に段落が {len(paragraphs)} 個ある。{PARAGRAPH_LIMIT} 個を超えたら、"
                "結論を導く考えから導けない段落を外すか、節に分けて「# 1. 〜」の見出しを付ける",
                lines[paragraphs[PARAGRAPH_LIMIT] - 1].strip()[:40],
            )
        )

    if len(headings) >= 2:
        for number, title in headings:
            if not re.match(r"^\d+[.．]\s", title):
                findings.append(Finding(number, "見出し", "見出しに番号がない。「# 1. 〜」の形にする", title))
    if len(headings) > 6:
        findings.append(
            Finding(
                headings[6][0],
                "全体の長さ",
                f"節が {len(headings)} 個ある。6 個を超えたら、聞かれていない節を削るか、返答を分ける",
                headings[6][1],
            )
        )
    return findings


def lint(text: str, chat: bool = False) -> tuple[list[Finding], dict[str, float]]:
    findings: list[Finding] = []
    sentences = 0
    commas = 0
    commas_after_particle = 0
    connective_starts = 0
    in_code = False
    lines = text.splitlines()
    in_front_matter = False
    if lines and lines[0].strip() == "---":
        closing = next((i for i, line in enumerate(lines[1:], start=1) if line.strip() == "---"), None)
        in_front_matter = closing is not None and any(re.match(r"^[A-Za-z_][\w-]*:", line) for line in lines[1:closing])

    for number, raw in enumerate(lines, start=1):
        stripped = raw.strip()
        if in_front_matter:
            if number > 1 and stripped == "---":
                in_front_matter = False
            continue
        if stripped.startswith(("```", "~~~")):
            in_code = not in_code
            continue
        if in_code or not stripped:
            continue
        # 悪い例として引用した行は点検しない
        if "悪い例" in stripped or "直す前" in stripped:
            continue

        # 見出し
        heading = re.match(r"^#{1,6}\s+(.*)$", stripped)
        if heading:
            title = strip_markup(heading.group(1))
            if "、" in title:
                findings.append(Finding(number, "見出し", "見出しに読点がある。1 つの名詞句か問いにする", title))
            if title.endswith("。") or re.search(r"(する|返す|れる|ある|いる|ない|ます|です|だ|た)$", title):
                findings.append(
                    Finding(number, "見出し", "見出しが文になっている。名詞句か問いにできるかを確かめる", title)
                )
            for word in VAGUE_HEADING_WORDS:
                if word in title:
                    findings.append(
                        Finding(number, "見出し", f"見出しに含みのある語「{word}」がある。対象を名前で書く", title)
                    )
            if POINTING_WORDS.search(title):
                findings.append(Finding(number, "見出し", "見出しに指示語がある。指す名詞を書く", title))
            continue

        # 表
        if stripped.startswith("|"):
            cells = [strip_markup(cell.strip()) for cell in stripped.strip("|").split("|")]
            if all(re.fullmatch(r":?-{2,}:?", cell) for cell in cells if cell):
                continue
            for cell in cells:
                if POINTING_WORDS.search(cell):
                    findings.append(Finding(number, "表", "セルに指示語がある。指す名詞を書く", cell))
                is_sentence = (
                    "。" in cell
                    or (len(cell) >= 10 and re.search(r"[はがを]", cell) and re.search(r"(る|た|だ|ない|ます|です)$", cell))
                )
                if is_sentence:
                    findings.append(
                        Finding(number, "表", "セルに文が入っている。セルは値か名詞句にし、判断と理由は表の外に書く", cell)
                    )
            continue

        # 本文と箇条書き
        body = re.sub(r"^\s*(?:[-*+]|\d+[.)])\s+", "", raw)
        body = re.sub(r"^\s*>\s?", "", body)
        if re.match(r"^\*\*[^*]{1,30}[。]?\*\*\s*$", stripped):
            findings.append(
                Finding(number, "太字", "太字だけの行を見出しの代わりに使っている。見出しにするか、文に入れる", stripped)
            )
        plain = strip_markup(body)

        for sentence in filter(None, (part.strip() for part in SENTENCE_END.split(plain))):
            if not sentence.endswith("。"):
                # 句点のない行（箇条書きの名詞句など）は、読点だけを見る
                found, count, particle_count = comma_findings(sentence, number)
                findings.extend(found)
                commas += count
                commas_after_particle += particle_count
                continue

            sentences += 1
            found, count, particle_count = comma_findings(sentence, number)
            findings.extend(found)
            commas += count
            commas_after_particle += particle_count

            if sentence.startswith(SENTENCE_CONNECTIVES):
                connective_starts += 1

            if re.search(r"のは[^。]{0,45}(である|だ|です)。$", sentence) or re.match(
                r"^(違う|重要な|大事な|問題な|残る|必要な|言いたい)のは", sentence
            ):
                findings.append(
                    Finding(number, "文の形", "「〜のは…である」の形。主語と動詞の文に直し、誰が何をするかを書く", sentence)
                )

            pointing = re.search(r"ここ[はをがにで]|この形では|この案では", sentence)
            if pointing:
                findings.append(
                    Finding(
                        number,
                        "指示語",
                        f"「{pointing.group(0)}」が何を指すかを、同じ文か直前の文の名詞で確かめる。なければ名詞を書く",
                        sentence,
                    )
                )

            if re.search(r"(にならない|とは限らない|わけではない)。$", sentence) and len(sentence) <= 40:
                findings.append(
                    Finding(number, "文の形", "起きないことだけを述べている。代わりに何が起きるかを書く", sentence)
                )

    if chat:
        findings.extend(layout_findings(lines))
        findings.sort(key=lambda finding: finding.line)

    stats = {
        "文の数": sentences,
        "読点の数": commas,
        "1 文あたりの読点": round(commas / sentences, 2) if sentences else 0.0,
        "規則に合わない読点の割合": round(commas_after_particle / commas, 2) if commas else 0.0,
        "接続の語で始まる文の割合": round(connective_starts / sentences, 2) if sentences else 0.0,
    }
    return findings, stats


def main() -> int:
    args = sys.argv[1:]
    chat = "--chat" in args
    args = [arg for arg in args if arg != "--chat"]
    if len(args) != 1:
        print(__doc__)
        return 1
    source = args[0]
    try:
        text = sys.stdin.read() if source == "-" else open(source, encoding="utf-8").read()
    except OSError as error:
        print(f"ファイルを読めない: {source}（{error.strerror}）")
        return 1
    findings, stats = lint(text, chat)

    for finding in findings:
        print(f"{finding.line}: [{finding.rule}] {finding.message}")
        print(f"    {finding.excerpt}")
    print()
    print(f"挙げた箇所: {len(findings)}")
    for name, value in stats.items():
        print(f"{name}: {value}")

    notes = []
    if stats["文の数"] >= 8:
        if stats["規則に合わない読点の割合"] > 0.2:
            notes.append("規則に合わない読点が 2 割を超えている。助詞の直後に読点を打つ癖が出ている")
        if stats["1 文あたりの読点"] > 1.0:
            notes.append("1 文あたりの読点が 1 を超えている。比べた技術書 2 冊は 0.39 と 0.96 だった")
        if stats["接続の語で始まる文の割合"] == 0:
            notes.append("接続の語で始まる文が 1 つもない。対比や理由でつながる文を切り離していないかを確かめる")
    for note in notes:
        print(f"注意: {note}")
    return 0


if __name__ == "__main__":
    sys.exit(main())

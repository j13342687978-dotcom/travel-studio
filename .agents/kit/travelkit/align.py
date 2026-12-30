"""把旁白和字幕对上时间：不用语音识别，靠「停顿在哪」和「每句几个字」推出来。

适用：照稿子念的录音，或者 AI 照稿子配的音。念的和稿子不一样就对不准，先改稿子。
"""
from __future__ import annotations

import re

import numpy as np

STEP = 0.01  # 10 毫秒一格
_DIGIT = {"0": "零", "1": "一", "2": "二", "3": "三", "4": "四", "5": "五", "6": "六", "7": "七", "8": "八", "9": "九"}


def syllables(text: str) -> float:
    """大概念几个音节：汉字一个算一个；数字按念出来的长度估；英文按字母数的一半估。"""
    n = float(len(re.findall(r"[\u4e00-\u9fff]", text)))
    for num in re.findall(r"\d+(?:[.:]\d+)*", text):
        parts = re.split(r"[.:]", num)
        for p in parts:
            v = int(p) if p else 0
            if len(p) == 4 and 1900 <= v <= 2100:
                n += 4
            elif v < 10:
                n += 1
            elif v < 100:
                n += 2 if v % 10 == 0 or v < 20 else 3
            else:
                n += len(p) + sum(c != "0" for c in p) - 1
        n += len(parts) - 1
    for word in re.findall(r"[A-Za-z]+", text):
        n += len(word) if word.isupper() else max(1, len(word) * 0.45)
    return max(n, 0.5)


_MARK = re.compile(r"\{([^{}|]*)\|([^{}|]*)\}")  # {屏幕上写的|念出来的}
_NUM = re.compile(r"\d+(?:[.:：,，]\d+)+")  # 22:19、1,280、2.5 这种，中间不能拆


_QTY = re.compile(r"第\s*\d+\s*[\u4e00-\u9fff]|\d{4}\s*年(?:\s*\d{1,2}\s*月)?(?:\s*\d{1,2}\s*[日号])?|\d{1,2}\s*月\s*\d{1,2}\s*[日号]|\d+(?:[.:：,，]\d+)*\s*(?:分钟|小时|公里|千米|港币|人民币|[年月日号点时分秒元块米天晚人个站层岁折路班次条位间])")  # 数字连着单位，整个日期也算一个


def width(text: str) -> float:
    """在屏幕上占几个汉字宽：数字和字母算半个，空格更窄。"""
    return sum(1.0 if ord(c) > 0x2E7F else 0.3 if c == " " else 0.55 for c in text)


def shown(text: str) -> str:
    return _MARK.sub(r"\1", text).replace("**", "")


def on_screen(v):
    """画面上的字只留标注里要显示的那一半；say 不动，配音还要用。** 强调也不动。"""
    if isinstance(v, str):
        return _MARK.sub(r"\1", v)
    if isinstance(v, list):
        return [on_screen(x) for x in v]
    if isinstance(v, dict):
        return {k: x if k == "say" else on_screen(x) for k, x in v.items()}
    return v


def spoken(text: str) -> str:
    return _MARK.sub(r"\2", text).replace("**", "")


def split_lines(text: str, limit: int = 16) -> list[str]:
    """把一段话拆成一条条字幕：先按标点拆，太短的并起来，太长的从中间的虚词处拆开。
    标注和带冒号、逗号的数字先换成一个占位的字，拆完再放回去，免得被切成两截。"""
    keep: list[str] = []

    def hide(m: re.Match) -> str:
        keep.append(m[0])
        return chr(0xE000 + len(keep) - 1)

    text = _NUM.sub(hide, _QTY.sub(hide, _MARK.sub(hide, text.replace("\n", ""))))
    back = lambda x: re.sub("[\ue000-\uf8ff]", lambda m: keep[ord(m[0]) - 0xE000], x)
    size = lambda x: width(clean(shown(back(x))))
    bits = [b for b in re.split(r"(?<=[。！？!?；;，,、：:])", text) if b.strip()]
    lines: list[str] = []
    for b in bits:
        end_of_prev = lines and re.search(r"[。！？!?；;]$", lines[-1])
        if lines and not end_of_prev and size(lines[-1] + b) <= limit and size(lines[-1]) < 6:
            lines[-1] += b
        else:
            lines.append(b)
    out: list[str] = []
    for ln in lines:
        while size(ln) > limit and len(ln) > 9:
            k = _break(ln)
            out.append(ln[:k])
            ln = ln[k:].lstrip()
        out.append(ln)
    return [back(x) for x in out]


_HEADS = ("一共", "然后", "最后", "接着", "不过", "但是", "而且", "因为", "所以", "只要", "可以", "不用", "不要", "沿着", "顺着", "适合", "记得", "大约", "慢慢")
_HEAD1 = "再就也都还又才先从到在去坐和或把被让跟给用等靠离"
_WHOLE = {"现在", "正在", "首都", "成都", "都市", "看到", "得到", "感到", "找到", "走到", "遇到", "过去", "出去", "回去", "进去", "上去", "下去", "乘坐", "成就", "暖和", "温和", "一等", "等等", "优先", "首先", "或者", "还有", "距离", "可靠", "使用", "费用", "不用", "作用", "发给", "送给", "留给", "刚才", "人才"}
_COUNT = "一二两三四五六七八九十百千半"


def _break(ln: str) -> int:
    """一长句没有标点，找个不拆词的地方断开：实词前后的虚词处优先，离中间近的优先；数字和单位不拆开。"""
    mid, held = len(ln) / 2, lambda c: "\ue000" <= c <= "\uf8ff"

    def cost(k: int) -> float:
        if held(ln[k - 1]) or ln[k] == " " and held(ln[k - 1]) or ln[k - 1] == " " and held(ln[k - 2]) or ln[k - 1 : k + 1] in _WHOLE or ln[k - 1] in _COUNT:
            rank = 20
        elif ln[k] == " " or ln[k - 1] == " ":
            rank = 0
        elif any(ln.startswith(w, k) for w in _HEADS):
            rank = 1
        elif ln[k] in _HEAD1 or ln[k] in _COUNT and ln[k - 1] != "第" or held(ln[k]) or ln[k - 1] == "了":
            rank = 2
        elif ln[k - 1] in "的着过":
            rank = 5
        else:
            rank = 9
        return rank + abs(k - mid) * 0.6

    return min(range(4, len(ln) - 3), key=cost)


def rough(lines: list[str]) -> list[str]:
    """工具自己断开的地方（前一条末尾没有标点），列出来让人看看断得对不对。"""
    return [f"{clean(shown(a))}｜{clean(shown(b))}" for a, b in zip(lines, lines[1:]) if not re.search(r"[。！？!?；;，,、：:]$", a.strip())]


def clean(text: str) -> str:
    """字幕上显示的字：去掉句末标点，句中的逗号换成空格；数字中间的逗号不动。"""
    t = re.sub(r"[。；;，,、：:]+$", "", text.strip())
    return re.sub(r"(?<!\d)[，,；;]|[，,；;](?!\d)", " ", t).strip()


def envelope(y: np.ndarray, rate: int) -> tuple[np.ndarray, float]:
    hop = int(rate * STEP)
    n = len(y) // hop
    e = np.sqrt(np.mean(y[: n * hop].reshape(n, hop).astype(np.float64) ** 2, axis=1)) + 1e-7
    e = np.convolve(np.pad(e, 1, mode="edge"), np.ones(3) / 3, mode="valid")
    db = 20 * np.log10(e)
    loud, quiet = np.percentile(db, 90), np.percentile(db, 5)
    return db, float(min(loud - 26, max(quiet + 8, loud - 38)))


def silences(db: np.ndarray, gate: float, least: float = 0.05) -> list[tuple[int, int]]:
    low = np.r_[False, db < gate, False]
    edge = np.flatnonzero(low[1:] != low[:-1])
    return [(int(a), int(b)) for a, b in zip(edge[::2], edge[1::2]) if (b - a) * STEP >= least]


def align(y: np.ndarray, rate: int, lines: list[str]) -> list[tuple[float, float]]:
    """返回每条字幕的（开口，说完），单位秒。"""
    db, gate = envelope(y, rate)
    n = len(db)
    gaps = silences(db, gate)
    head = gaps[0][1] if gaps and gaps[0][0] == 0 else 0
    tail = gaps[-1][0] if gaps and gaps[-1][1] >= n else n
    inner = [(a, b) for a, b in gaps if a > head and b < tail]
    if len(lines) == 1:
        return [(head * STEP, tail * STEP)]
    active = np.ones(n)
    for a, b in gaps:
        active[a:b] = 0
    said = np.r_[0, np.cumsum(active)]
    total = max(1.0, said[tail] - said[head])
    weight = np.array([syllables(x) for x in lines])
    share = weight / weight.sum() * total
    # 候选切点：真停顿；再在每个「按字数估的位置」附近补一个最安静的点，防止两句连着念
    cand = [(a, b, min(0.6, (b - a) * STEP)) for a, b in inner]
    goal = head
    for k in range(len(lines) - 1):
        goal = int(np.searchsorted(said, said[head] + share[: k + 1].sum()))
        lo, hi = max(head + 5, goal - 35), min(tail - 5, goal + 35)
        if hi > lo:
            j = lo + int(np.argmin(db[lo:hi]))
            if not any(a - 3 <= j <= b + 3 for a, b, _ in cand):
                cand.append((j, j + 1, 0.0))
    cand.sort()
    m, K = len(cand), len(lines)
    if m < K - 1:
        at = np.interp(np.cumsum(share)[:-1], said[head : tail + 1] - said[head], np.arange(head, tail + 1))
        edge = [head, *at.tolist(), tail]
        return [(edge[i] * STEP, edge[i + 1] * STEP) for i in range(K)]
    inf = 1e18
    # 句末标点该停得久，逗号其次；停顿短的地方不像句末
    want = [0.30 if re.search(r"[。！？!?；;]$", x.strip()) else 0.14 if re.search(r"[，,：:]$", x.strip()) else 0.05 for x in lines]

    def cost(k: int, begin: int, end: int) -> float:
        got = max(1.0, said[end] - said[begin])
        return float(np.log(got / share[k]) ** 2 * weight[k] ** 0.5 * 4)

    best = np.full((K, m), inf)
    prev = np.zeros((K, m), int)
    pay = lambda k, j: 6.0 * max(0.0, want[k] - cand[j][2]) - 2.5 * min(cand[j][2], 0.5)
    for j in range(m):
        best[0, j] = cost(0, head, cand[j][0]) + pay(0, j)
    for k in range(1, K - 1):
        for j in range(k, m):
            for i in range(k - 1, j):
                v = best[k - 1, i] + cost(k, cand[i][1], cand[j][0]) + pay(k, j)
                if v < best[k, j]:
                    best[k, j], prev[k, j] = v, i
    last = [best[K - 2, j] + cost(K - 1, cand[j][1], tail) for j in range(m)]
    j = int(np.argmin(last))
    picks = [j]
    for k in range(K - 2, 0, -1):
        j = prev[k, j]
        picks.append(j)
    picks = picks[::-1]
    out, begin = [], head
    for j in picks:
        a, b, _ = cand[j]
        out.append((begin * STEP, a * STEP))
        begin = b
    out.append((begin * STEP, tail * STEP))
    return out


def doubtful(times: list[tuple[float, float]], lines: list[str]) -> list[str]:
    """语速明显不对的字幕，多半是没对准或者念漏了，列出来让人听一下。"""
    pace = [syllables(x) / max(0.08, b - a) for (a, b), x in zip(times, lines)]
    mid = float(np.median(pace))
    return [f"「{clean(x)}」每秒 {p:.1f} 个字，别的句子约 {mid:.1f}" for p, x in zip(pace, lines) if p > mid * 1.9 or p < mid * 0.45]

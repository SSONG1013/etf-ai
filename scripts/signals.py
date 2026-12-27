# -*- coding: utf-8 -*-
"""차트 지표 여섯 개의 지금 상태와, 같은 상태였을 때의 과거 성적.
규칙은 결과를 보기 전에 정했고 성적에 맞춰 바꾸지 않는다. 각 날짜에는 그날까지 알 수 있던 값만 쓴다.
상태 up은 보통 좋게 보는 모습, down은 나쁘게 보는 모습, mid는 그 사이다.
통과(ok) 기준: 한 달 뒤 오른 비율이 평소와 우연의 폭(2.5배)보다 크게 다르고, 앞 절반과 뒤 절반 기록에서 모두 같은 방향이며, 통념과도 같은 방향일 것.
지표 여섯 개를 한꺼번에 시험하므로 흔히 쓰는 2배보다 엄격하게 본다."""
import math

import ta

from gate import Z as SURE  # 여러 번 시험한 만큼 엄한 기준(scripts/gate.py)
H, FEW = (21, 63), 20


def ema(c, n):
    out, k, e = [], 2 / (n + 1), c[0]
    for v in c:
        e += (v - e) * k
        out.append(e)
    return out


def series(bars):
    """날마다의 {지표: (상태, 값)}. 1년이 지나기 전은 None"""
    c, v, n = [b[4] for b in bars], [b[5] for b in bars], len(bars)
    m20, m50, m200, r = ta.sma(c, 20), ta.sma(c, 50), ta.sma(c, 200), ta.rsi(c)
    macd = [a - b for a, b in zip(ema(c, 12), ema(c, 26))]
    sig, out = ema(macd, 9), [None] * n
    for i in range(252, n):
        up = [v[k] for k in range(i - 19, i + 1) if c[k] > c[k - 1]]
        dn = [v[k] for k in range(i - 19, i + 1) if c[k] < c[k - 1]]
        ratio = (sum(up) / len(up)) / (sum(dn) / len(dn)) if up and dn and sum(dn) else 1
        sd = math.sqrt(sum((x - m20[i]) ** 2 for x in c[i - 19:i + 1]) / 20)
        z = (c[i] - m20[i]) / sd if sd else 0
        gap = (macd[i] - sig[i]) / c[i]
        out[i] = {
            "ma200": ("up" if c[i] > m200[i] else "down", c[i] / m200[i] - 1),
            "rsi": ("up" if r[i] < 30 else "down" if r[i] > 70 else "mid", r[i]),
            "volume": ("up" if ratio > 1.2 else "down" if ratio < 1 / 1.2 else "mid", ratio),
            "order": ("up" if c[i] > m20[i] > m50[i] > m200[i] else "down" if c[i] < m20[i] < m50[i] < m200[i] else "mid", None),
            "macd": ("up" if gap > 0 else "down", gap),
            "band": ("up" if z < -2 else "down" if z > 2 else "mid", z)}
    return out, (m20, m50, m200, macd, sig)


def stat(c, idx, h):
    """겹치지 않는 사례 수(ep)와 h일 뒤 오른 비율"""
    n = up = ep = 0
    last = -10 ** 9
    for i in idx:
        if i + h < len(c):
            n, up = n + 1, up + (c[i + h] > c[i])
            if i - last >= h:
                ep, last = ep + 1, i
    return {"n": n, "ep": ep, "up": round(up / n, 4) if n else None}


def grade(c, idx, days, state, h=21):
    x, base = stat(c, idx, h), stat(c, days, h)
    if state == "mid":
        return "mid"
    if x["ep"] < FEW:
        return "few"
    side = 1 if state == "up" else -1
    gap = lambda a, b: (a["up"] - b["up"]) * side if a["n"] and b["n"] else 0
    half = days[len(days) // 2]
    both = [gap(stat(c, [i for i in idx if f(i)], h), stat(c, [i for i in days if f(i)], h)) for f in (lambda i: i < half, lambda i: i >= half)]
    sure = SURE * math.sqrt(base["up"] * (1 - base["up"]) / x["ep"])
    d = gap(x, base)
    return "ok" if d > sure and min(both) > 0 else "bad" if d < -sure and max(both) < 0 else "weak"


def build(bars):
    hist, (m20, m50, m200, macd, sig) = series(bars)
    c = [b[4] for b in bars]
    last, days = c[-1], [i for i, x in enumerate(hist) if x]
    rel, out = lambda v: round(v / last * 1000, 2), {}
    for k in hist[-1]:
        state, value = hist[-1][k]
        idx = [i for i in days if hist[i][k][0] == state]
        out[k] = {"state": state, "value": None if value is None else round(value, 5), "grade": grade(c, idx, days, state),
                  **{"h" + str(h): stat(c, idx, h) for h in H},
                  "all": {s: {"grade": grade(c, j, days, s), **stat(c, j, 21)} for s in ("up", "mid", "down") for j in [[i for i in days if hist[i][k][0] == s]] if j}}
    v = [b[5] for b in bars]
    up, dn = ([v[i] for i in range(len(c) - 20, len(c)) if (c[i] - c[i - 1]) * s > 0] for s in (1, -1))
    year = sum(v[-252:]) / 252
    sd = math.sqrt(sum((x - m20[-1]) ** 2 for x in c[-20:]) / 20)
    avg = lambda x: round(sum(x) / len(x) / year, 3) if x and year else None
    out["volume"].update(up=avg(up), dn=avg(dn), days=[len(up), len(dn)], now=round(sum(v[-20:]) / 20 / year, 3) if year else None)
    out["order"].update(m20=rel(m20[-1]), m50=rel(m50[-1]), m200=rel(m200[-1]))
    out["macd"].update(line=rel(macd[-1]), sig=rel(sig[-1]), week=rel(macd[-6] - sig[-6]))
    out["band"].update(top=rel(m20[-1] + 2 * sd), mid=rel(m20[-1]), low=rel(m20[-1] - 2 * sd))
    return {"since": bars[days[0]][0], "base": {"h" + str(h): stat(c, days, h) for h in H}, "now": out}

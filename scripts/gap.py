# -*- coding: utf-8 -*-
"""장이 쉬었다 다시 열릴 때 첫 시가가 직전 종가와 얼마나 달랐는지로, 다음 장이 어떻게 열릴지 추정한다."""
import math
from datetime import date

import news as N

Q = 40  # 분위수 칸 수


def quant(v, p):
    """정렬된 값의 분위수"""
    k = p * (len(v) - 1)
    i = int(k)
    return v[i] + (v[min(i + 1, len(v) - 1)] - v[i]) * (k - i)


def stats(bars, weekday=False):
    """weekday면 하루 만에 다시 열린 날만, 아니면 주말·휴장 뒤만 쓴다.
    bars: [날짜, 시가, 고가, 저가, 종가, 거래량]. 그때의 흔들림으로 나눈 뒤 지금의 흔들림을 곱한다."""
    c = [b[4] for b in bars]
    lg = [0.0] + [math.log(y / x) for x, y in zip(c, c[1:])]
    sd = lambda i: math.sqrt(sum(x * x for x in lg[i - 19:i + 1]) / 20)  # i일 종가까지 20일
    days, z, hit, n = [date.fromisoformat(b[0]) for b in bars], [], 0, 0
    for i in range(21, len(bars)):
        if ((days[i] - days[i - 1]).days < 2) != weekday or not sd(i - 1):
            continue
        v = (bars[i][1] / c[i - 1] - 1) / sd(i - 1)
        if len(z) >= 200:  # 그 전 자료만으로 만든 80% 폭에 들어왔는지
            s = sorted(z)
            hit, n = hit + (quant(s, .1) <= v <= quant(s, .9)), n + 1
        z.append(v)
    s, now = sorted(z), sd(len(bars) - 1)
    return {"n": len(z), "up": sum(x > 0 for x in z) / len(z), "q": [round(quant(s, k / Q) * now, 5) for k in range(Q + 1)],
            "cover": {"n": n, "hit": hit / n} if n else None}


def predict(g, news, sym, made, t):
    base = round(g["up"] * 100)
    adj, by = N.effect(t, news, sym, "open", made)
    up = max(1, min(99, base + adj))
    shift = quant(g["q"], 1 - g["up"]) - quant(g["q"], 1 - (g["up"] + (up - base) / 100))  # 위로 열릴 비율이 up이 되도록 폭 전체를 옮긴다
    return {"base": base, "news": adj, "by": by, "up": up, **{k: round(quant(g["q"], p) + shift, 5) for k, p in (("p10", .1), ("p50", .5), ("p90", .9))}}

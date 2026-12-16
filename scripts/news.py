# -*- coding: utf-8 -*-
"""기사 점수를 확률 조정(%p)으로 바꾼다. AI는 기사마다 세기(z)와 지속(r)만 정하고, 확률은 이 공식이 움직인다."""
import math
from datetime import date

CAP = {"21": 8, "126": 8, "252": 6, "378": 5, "504": 4}   # 기사가 움직일 수 있는 최대 폭(%p)
AI = {"21": 4, "126": 3, "252": 2, "378": 2, "504": 2}    # 차트 등 기사 밖의 근거로 AI가 움직일 수 있는 폭(%p)
REACH = {  # 지속 기간별로 각 전망에 미치는 비중, 반감기(일)
    "short": ({"21": 1, "126": .3, "252": .1, "378": 0, "504": 0}, 7),
    "mid": ({"21": .6, "126": 1, "252": .7, "378": .4, "504": .3}, 45),
    "long": ({"21": .3, "126": .6, "252": 1, "378": 1, "504": .9}, 180),
}
OPEN = 12  # 휴장 중 나온 기사가 "위로 열릴 확률"을 움직일 수 있는 최대 폭(%p)
SCALE = 6.0  # 점수 합이 이만큼이면 최대 폭의 약 76%


def effect(news, sym, h, made):
    """(합계 %p 정수, [[기사 번호, %p], ...])"""
    raw, cap = [], OPEN if h == "open" else CAP[h]
    for i, x in enumerate(news):
        sign = {"plus": 1, "minus": -1}.get(x["e"], 0)
        if not sign or not x["z"] or (x["f"] != "all" and sym not in x["f"].split(",")):
            continue
        if h == "open" and not x.get("after"):
            continue  # 마감 전에 나온 기사는 이미 종가에 들어 있다
        w, half = REACH[x["r"]]
        age = max(0, (date.fromisoformat(made[:10]) - date.fromisoformat(x["d"])).days)
        v = x["z"] if h == "open" else x["z"] * w[h] * .5 ** (age / half)
        if v > 0:
            raw.append((v, i, sign, x["k"]))
    raw.sort(key=lambda r: (-r[0], r[1]))
    seen, part = {}, []
    for v, i, sign, k in raw:  # 같은 주제, 같은 방향의 기사는 둘째부터 절반씩 줄인다
        n = seen.get((k, sign), 0)
        seen[k, sign] = n + 1
        part.append((i, sign * v * .5 ** n))
    s = sum(v for _, v in part)
    total = cap * math.tanh(s / SCALE)
    f = total / s if abs(s) > 1e-9 else cap / SCALE
    by = [[i, round(v * f, 1)] for i, v in part]
    return round(total), sorted((b for b in by if b[1]), key=lambda b: -abs(b[1]))


def fill(a, m):
    """base, news, by, up을 계산해 넣는다."""
    for s, f in a["funds"].items():
        for h, x in f["outlook"]["h"].items():
            x["base"] = round(m["funds"][s]["outlook"][h]["up"] * 100)
            x["news"], x["by"] = effect(a["market"]["news"], s, h, a["made"])
            x["up"] = max(1, min(99, x["base"] + x["news"] + x["ai"]))
            x.pop("src", None)
    return a

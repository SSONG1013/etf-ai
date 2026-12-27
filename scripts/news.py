# -*- coding: utf-8 -*-
"""뉴스 화면의 기사 목록(analysis/themes.json)을 확률 조정(%p)으로 바꾼다.
AI는 기사마다 세기(z)와 지속(r)만 정하고, 확률은 이 공식이 움직인다. 기사 목록은 이것 하나뿐이다."""
import json
import math
from datetime import date
from pathlib import Path

from sources import trust

CAP = {"5": 8, "21": 8, "63": 8, "126": 8, "252": 6}   # 기사가 움직일 수 있는 최대 폭(%p). 열쇠는 거래일 수: 1주, 1개월, 3개월, 6개월, 1년
AI = {"5": 4, "21": 4, "63": 3, "126": 3, "252": 2}    # 차트 등 기사 밖의 근거로 AI가 움직일 수 있는 폭(%p)
REACH = {  # 지속 기간별로 각 전망에 미치는 비중, 반감기(일)
    "short": ({"5": 1, "21": 1, "63": .6, "126": .3, "252": .1}, 7),
    "mid": ({"5": .4, "21": .6, "63": .8, "126": 1, "252": .7}, 45),
    "long": ({"5": .2, "21": .3, "63": .45, "126": .6, "252": 1}, 180),
}
OPEN = 12  # 휴장 중 나온 기사가 "위로 열릴 확률"을 움직일 수 있는 최대 폭(%p)
SCALE = 6.0  # 점수 합이 이만큼이면 최대 폭의 약 76%


FILE = Path(__file__).resolve().parent.parent / "analysis" / "themes.json"
SAME = {"QLD": "QQQ", "TQQQ": "QQQ"}  # 같은 지수를 따르므로 산업 비중도 같다


def load():
    return json.loads(FILE.read_text("utf-8"))


def upto(t, day):
    """그날 마감까지 알 수 있던 기사만. a는 그날 마감 뒤에 나왔다는 표시"""
    return [x for x in t["news"] if x["d"] <= day and x.get("a") != day]


def pick(t, ids):
    s = set(ids)
    return [x for x in t["news"] if x["id"] in s]


def weight(t, sym, h):
    """그 종목에서 산업의 비중. 시장 전체 소식은 1"""
    return 1 if h == "market" else next(g["on"] for g in t["themes"] if g["id"] == h).get(SAME.get(sym, sym), 0)


def effect(t, news, sym, h, made):
    """(합계 %p 정수, [[기사 id, %p], ...])"""
    raw, cap = [], OPEN if h == "open" else CAP[h]
    for x in news:
        g = weight(t, sym, x["h"])
        if not x["z"] or not g:
            continue
        w, half = REACH[x["r"]]
        age = max(0, (date.fromisoformat(made[:10]) - date.fromisoformat(x["d"])).days)
        v = abs(x["z"]) * g * trust(x) * (1 if h == "open" else w[h] * .5 ** (age / half))  # 출처가 약하면 절반
        if v > 0:
            raw.append((v, x["id"], 1 if x["z"] > 0 else -1, x["h"]))
    raw.sort(key=lambda r: (-r[0], r[1]))
    seen, part = {}, []
    for v, i, sign, k in raw:  # 같은 산업, 같은 방향의 기사는 둘째부터 절반씩 줄인다
        n = seen.get((k, sign), 0)
        seen[k, sign] = n + 1
        part.append((i, sign * v * .5 ** n))
    s = sum(v for _, v in part)
    total = cap * math.tanh(s / SCALE)
    f = total / s if abs(s) > 1e-9 else cap / SCALE
    by = [[i, round(v * f, 1)] for i, v in part]
    return round(total), sorted((b for b in by if b[1]), key=lambda b: -abs(b[1]))


def fill(a, m, t, news):
    """쓴 기사 번호(ids)와 base, news, by, up을 계산해 넣는다."""
    a["v"], a["ids"] = 2, sorted(x["id"] for x in news)
    for s, f in a["funds"].items():
        for h, x in f["outlook"]["h"].items():
            x["base"] = round(m["funds"][s]["outlook"][h]["up"] * 100)
            x["lo"], x["hi"] = (round(m["funds"][s]["outlook"][h][k] * 100) for k in ("lo", "hi"))  # 평균 성장률을 잘못 잡았을 때의 범위
            x["news"], x["by"] = effect(t, news, s, h, a["made"])
            x["up"] = max(1, min(99, x["base"] + x["news"] + x["ai"]))
    return a

# -*- coding: utf-8 -*-
"""차트 그림의 과거 성적: 추세선 돌파와 모양을 과거로 돌아가 다시 그리고 그 뒤를 채점한다. metrics.py가 매일 metrics.json의 chartbt로 넣는다

- 5거래일마다 그날까지의 자료만으로 trend.analyse를 다시 돌린다(앞날 자료를 보지 않는다)
- 돌파: 같은 선·같은 날 돌파는 한 번만 센다. 확인 단계(trend.stage 규칙)별로 21거래일 뒤를 본다
  hold 21일 뒤에도 마감이 선 바깥인 비율, up 21일 뒤 오른 비율
- 모양: 그날 모양별로 21·63거래일 뒤 오른 비율
- 판정(모든 칸 공통, 기준 고정): 겹치지 않는 사례 10번 미만 few, 평소와의 차이가 기대 방향으로 표준오차의 Z배(scripts/gate.py, 약 3.1)를 넘고
  앞 절반·뒤 절반 기록에서 같은 방향이면 ok, 반대 방향으로 그만큼 크면 bad, 아니면 ref
확률 계산에는 쓰지 않는다."""
import math
from gate import Z

import trend

STEP, START, H = 5, 400, 21
SYMS = ("QQQ", "SPY", "AIQ")
SINCE = "2026-10-01"  # 이날부터의 돌파는 목록으로 남겨 앱이 뉴스와 잇는다


def stat(xs, idx, base, side, h):
    """xs: 성공 여부(0/1) 목록, idx: 사례의 날짜 위치. side: +1 많을수록 좋음, -1 적을수록 좋음, 0 방향 기대 없음"""
    n = len(xs)
    ep, last = 0, -10 ** 9
    for i in sorted(idx):
        if i - last >= h:
            ep, last = ep + 1, i
    if not n:
        return {"n": 0, "ep": 0, "grade": "few"}
    p = sum(xs) / n
    out = {"n": n, "ep": ep, "p": round(p, 4), "base": round(base, 4)}
    if ep < 10:
        out["grade"] = "few"
        return out
    se = math.sqrt(base * (1 - base) / ep)
    order = sorted(range(n), key=lambda k: idx[k])
    half = [order[:n // 2], order[n // 2:]]
    signs = [(sum(xs[k] for k in hh) / len(hh) - base) for hh in half if hh]
    d = p - base
    same = all(x * d > 0 for x in signs)
    want = side or (1 if d > 0 else -1)
    if d * want > Z * se and same:
        out["grade"] = "ok" if side else "diff"
    elif side and d * want < -Z * se and same:
        out["grade"] = "bad"
    else:
        out["grade"] = "ref"
    return out


def run(bars):
    days, C = [b[0] for b in bars], [b[6] for b in bars]
    LC = [math.log(x) for x in C]
    pos = {d: i for i, d in enumerate(days)}
    seen, events, shapes = set(), [], {}
    samples = list(range(START, len(bars), STEP))
    for i in samples:
        g = trend.analyse(bars[:i + 1])
        shapes.setdefault(g["shape"]["id"], []).append(i)
        for x in g["lines"]:
            if not x["broken"] or (x["kind"], x["broken"]) in seen:
                continue
            seen.add((x["kind"], x["broken"]))
            j, b = pos[x["from"][0]], pos[x["broken"]]
            k = math.log(1 + x["slope"]) / 21
            a = math.log(x["from"][1] / 1000 * C[i])
            f = lambda t, a=a, j=j, k=k: a + k * (t - j)
            s = 1 if x["kind"] == "resist" else -1
            st = trend.stage(f, LC[:b + 1 + trend.HOLD], b, s, g["tol"], x["bvol"])  # 확인에는 넘은 뒤 2일만 쓴다
            ev = {"kind": x["kind"], "d": x["broken"], "i": b, "stage": st, "bvol": x["bvol"]}
            if b + H < len(C):
                ev["hold"] = int(s * (LC[b + H] - f(b + H)) > 0)
                ev["up"] = int(C[b + H] > C[b])
                ev["ret"] = round(C[b + H] / C[b] - 1, 4)
            events.append(ev)
    # 평소: 표본일의 21·63일 뒤 오른 비율
    base = {h: sum(C[i + h] > C[i] for i in samples if i + h < len(C)) / max(1, sum(1 for i in samples if i + h < len(C))) for h in (5, 21, 63, 126, 252)}  # 평소: 아무 날에나 샀을 때 h일 뒤 오른 비율
    brk = {}
    for kind, side in (("resist", 1), ("support", -1)):
        ev = [e for e in events if e["kind"] == kind and "up" in e]
        allb = sum(e["up"] for e in ev) / len(ev) if ev else base[21]
        g = {}
        hb = sum(x["hold"] for x in ev) / len(ev) if ev else .5
        for key, sel, k in (("ok", ("ok",), 1), ("weak", ("weak",), 1), ("thin", ("thin",), 0), ("back", ("back",), -1), ("all", ("ok", "weak", "thin", "back"), 0)):
            e = [x for x in ev if x["stage"] in sel]  # k: 확인된 돌파는 통념대로면 더 버티고, 되돌아온 돌파는 덜 버틴다
            g[key] = {"up": stat([x["up"] for x in e], [x["i"] for x in e], base[21], side * k, H),
                      "hold": stat([x["hold"] for x in e], [x["i"] for x in e], hb, k, H)}
        brk[kind] = g
    expect = {"upch": 1, "up_break": 1, "dnch": -1, "down_break": -1}
    shp = {}
    for sid, idx in shapes.items():
        shp[sid] = {}
        for h in (21, 63):
            ii = [i for i in idx if i + h < len(C)]
            shp[sid][str(h)] = stat([int(C[i + h] > C[i]) for i in ii], ii, base[h], expect.get(sid, 0), h)
    recent = [{k: v for k, v in e.items() if k != "i"} for e in events if e["d"] >= SINCE]
    return {"since": days[START], "base": {str(h): round(v, 4) for h, v in base.items()}, "breaks": brk, "shapes": shp, "recent": recent}



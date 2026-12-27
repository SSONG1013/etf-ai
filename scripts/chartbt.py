# -*- coding: utf-8 -*-
"""차트 그림의 과거 성적: 추세선 돌파와 모양을 과거로 돌아가 다시 그리고 그 뒤를 채점한다. metrics.py가 매일 metrics.json의 chartbt로 넣는다

- 5거래일마다 그날까지의 자료만으로 trend.analyse를 다시 돌린다(앞날 자료를 보지 않는다)
- 돌파: 같은 선·같은 날 돌파는 한 번만 센다. 확인 단계(trend.stage 규칙)는 넘은 뒤 2거래일을 봐야 알 수 있으므로,
  그 2거래일이 지난 날부터 21거래일 뒤를 본다. hold 그때도 마감이 선 바깥인 비율, up 오른 비율
- 모양: 그날 모양별로 21·63거래일 뒤 오른 비율
- 비율은 결과 기간이 겹치지 않는 사례로만 센다(한 번 센 뒤 그 기간 안에 다시 나온 사례는 뺀다)
- 판정: 이 파일은 사례 수(few)와 참고(ref)만 붙인다. 통과 여부는 미리 정한 12가지 시험(scripts/hyp.py)에 든 칸만
  hyp.py가 시험 기간으로 판정해 덮어쓴다
확률 계산에는 쓰지 않는다."""
import math

import trend

STEP, START, H = 5, 400, 21
SYMS = ("QQQ", "SPY", "AIQ")
SINCE = "2026-10-01"  # 이날부터의 돌파는 목록으로 남겨 앱이 뉴스와 잇는다


def stat(xs, idx, base, side, h):
    """xs: 성공 여부(0/1) 목록, idx: 사례의 날짜 위치. side: +1 많을수록 좋음, -1 적을수록 좋음, 0 방향 기대 없음"""
    n = len(xs)
    pick, last = [], -10 ** 9
    for k in sorted(range(n), key=lambda k: idx[k]):
        if idx[k] - last >= h:
            pick.append(k)
            last = idx[k]
    if not n:
        return {"n": 0, "ep": 0, "grade": "few"}
    ep = len(pick)
    p = sum(xs[k] for k in pick) / ep  # 겹치지 않는 사례만
    return {"n": n, "ep": ep, "p": round(p, 4), "base": round(base, 4), "grade": "few" if ep < 10 else "ref"}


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
            t0 = b + trend.HOLD  # 단계를 알 수 있는 날
            ev = {"kind": x["kind"], "d": x["broken"], "i": t0, "stage": st, "bvol": x["bvol"]}
            if t0 + H < len(C):
                ev["hold"] = int(s * (LC[t0 + H] - f(t0 + H)) > 0)
                ev["up"] = int(C[t0 + H] > C[t0])
                ev["ret"] = round(C[t0 + H] / C[t0] - 1, 4)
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
    # 12가지 시험(hyp.py)에 넘길 신호 날짜와 오늘 상태. metrics.py가 꺼내 쓰고 지운다
    pick = lambda kind, sts: sorted(e["i"] for e in events if e["kind"] == kind and e["stage"] in sts)
    g = trend.analyse(bars)
    has = lambda kind, sts: any(x["kind"] == kind and x["broken"] and x["stage"] in sts for x in g["lines"])
    dd = {"res_ok": pick("resist", ("ok", "weak")), "sup_ok": pick("support", ("ok", "weak")), "res_back": pick("resist", ("back",)),
          "upch": shapes.get("upch", []), "dnch": shapes.get("dnch", [])}
    now = {"res_ok": has("resist", ("ok", "weak")), "sup_ok": has("support", ("ok", "weak")), "res_back": has("resist", ("back",)),
           "upch": g["shape"]["id"] == "upch", "dnch": g["shape"]["id"] == "dnch"}
    return {"since": days[START], "base": {str(h): round(v, 4) for h, v in base.items()}, "breaks": brk, "shapes": shp, "recent": recent, "_days": dd, "_now": now}



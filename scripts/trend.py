# -*- coding: utf-8 -*-
"""캔들 차트 그림: 일봉, 50·200일 평균, 고점·저점을 이은 추세선과 모양을 계산한다.

선은 사람이 아니라 이 규칙이 매일 똑같이 긋는다. AI는 그 위에 설명만 쓴다.
- 꺾인 자리(고점·저점): 앞뒤 5거래일 안에서 가장 높거나 낮은 날
- 추세선 후보: 최근 꺾인 자리 두 곳을 이은 선(로그 가격). 두 점 사이에 종가가 선을 넘으면 버린다
- 닿은 횟수: 다른 꺾인 자리가 선에서 '보통 하루 폭'의 0.6배 안에 있으면 닿은 것으로 센다
- 고르기: 닿은 횟수가 많고, 최근이고, 지금 가격에 가까운 선
- 돌파: 마지막으로 닿은 뒤 종가가 선을 그 폭보다 크게 넘은 첫날. 30거래일보다 오래전에 넘은 선은 버린다
- 모양: 남은 두 선의 기울기(한 달 기준)로 고른다
값은 마지막 종가를 1000으로 본 값과 날짜로 적는다. 앞으로의 연장은 앱이 한 달(21거래일)까지만 그린다.
과거 성적으로 효과가 확인된 것이 아니므로 확률 계산에는 쓰지 않는다."""
import json
import math
from pathlib import Path

DAYS = 260      # 앱에 보낼 일봉 수(약 1년)
WING = 5        # 꺾인 자리를 찾는 앞뒤 폭
LOOK = 10       # 추세선 후보로 쓸 최근 꺾인 자리 수
FRESH = 120     # 추세선의 두 번째 점은 최근 이 거래일 안이어야 한다
STALE = 30      # 이보다 오래전에 넘은 선은 버린다
FLAT = .01      # 한 달 기울기가 이보다 작으면 평평하다고 본다
REACH = 21      # 앞으로 이어 그릴 최대 거래일
BINS = 24       # 가격대별 거래량(매물대) 칸 수
SPIKE = 200     # 평소의 이 % 이상 거래된 날을 '거래량 폭발'로 표시
NEAR = 150      # 지금 가격에서 멀리 떨어진 선일수록 덜 고른다(1% 떨어질 때마다 1.5점)
LOG = Path(__file__).resolve().parent.parent / "data" / "trend_log.json"


def sma(c, n):
    out, s = [None] * len(c), 0.0
    for i, v in enumerate(c):
        s += v - (c[i - n] if i >= n else 0)
        if i >= n - 1:
            out[i] = s / n
    return out


def actual(bars):
    """bars: [날짜, 수정 시가, 고가, 저가, 종가, 거래량, 실제 종가] -> 실제 가격 기준 시가·고가·저가·종가"""
    out = []
    for b in bars:
        k = b[6] / b[4] if b[4] else 1.0  # 분배금 수정을 되돌려 화면의 실제 가격과 맞춘다
        out.append((b[0], b[1] * k, b[2] * k, b[3] * k, b[6], b[5]))
    return out


def pivots(H, L, wing=WING):
    hi = [i for i in range(wing, len(H) - wing) if H[i] == max(H[i - wing:i + wing + 1])]
    lo = [i for i in range(wing, len(L) - wing) if L[i] == min(L[i - wing:i + wing + 1])]
    return hi, lo


def best_line(P, C, piv, up, tol, n):
    """up=True면 고점을 이은 저항선, False면 저점을 이은 지지선."""
    s = 1 if up else -1
    cand = piv[-LOOK:]
    best = None
    for a in range(len(cand)):
        for b in range(a + 1, len(cand)):
            i, j = cand[a], cand[b]
            if j - i < 10 or j < n - FRESH:
                continue
            k = (P[j] - P[i]) / (j - i)
            f = lambda t: P[i] + k * (t - i)
            if any(s * (C[t] - f(t)) > tol for t in range(i, j + 1)):
                continue  # 두 점 사이에서 종가가 선을 넘었다
            touch = []
            for t in piv:  # 며칠 사이로 붙어 있는 점은 한 번으로 센다
                if t >= i and abs(P[t] - f(t)) <= tol and (not touch or t - touch[-1] > WING):
                    touch.append(t)
            last = max(touch)
            brk = next((t for t in range(last + 1, n) if s * (C[t] - f(t)) > tol), None)
            if brk is not None and brk < n - STALE:
                continue
            score = len(touch) * 10 + j / n * 20 + (j - i) / n * 3 - NEAR * abs(f(n - 1) - C[n - 1])
            if best is None or score > best[0]:
                best = (score, i, k, touch, brk)
    return best


def analyse(bars):
    """마지막 날 기준 그림. bars는 metrics의 일봉 전체."""
    a = actual(bars)
    adj = [b[4] for b in bars]
    m50, m200 = sma(adj, 50), sma(adj, 200)
    a, m50, m200 = a[-DAYS:], m50[-DAYS:], m200[-DAYS:]
    adj = adj[-DAYS:]
    n, last, alast = len(a), a[-1][4], adj[-1]
    d, O, H, L, C, V = zip(*a)
    rel = lambda v: round(v / last * 1000, 1)
    lg = lambda xs: [math.log(x) for x in xs]
    LH, LL, LC = lg(H), lg(L), lg(C)
    rng = sorted(math.log(h / l) for h, l in zip(H[-60:], L[-60:]))
    tol = .6 * rng[len(rng) // 2]
    hi, lo = pivots(H, L)
    year = sum(V) / len(V) or 1
    lines = []
    for up, piv, P in ((True, hi, LH), (False, lo, LL)):
        b = best_line(P, LC, piv, up, tol, n)
        if not b:
            continue
        _, i, k, touch, brk = b
        f = lambda t: math.exp(P[i] + k * (t - i))
        end = brk if brk is not None else n - 1
        lines.append({"kind": "resist" if up else "support", "from": [d[i], rel(f(i))], "to": [d[end], rel(f(end))],
                      "slope": round(math.exp(k * 21) - 1, 4),  # 한 달(21거래일) 동안 선이 오르내리는 비율
                      "touch": [[d[t], rel(H[t] if up else L[t])] for t in touch],
                      "broken": d[brk] if brk is not None else None,
                      "bvol": V[brk] / (sum(V) / len(V)) * 100 if brk is not None else None,  # 넘은 날 거래량(평소=100)
                      "now": rel(f(n - 1)),  # 오늘 자리에서의 선 높이(넘은 선은 참고용)
                      "stage": stage(lambda t: P[i] + k * (t - i), LC, brk, 1 if up else -1, tol, V[brk] / year * 100) if brk is not None else None})
    for x in lines:
        if x["bvol"] is not None:
            x["bvol"] = round(x["bvol"])
    return {"profile": profile(H[-252:], L[-252:], V[-252:], last), "spikes": [[d[i], round(V[i] / year * 100), round(C[i] / C[i - 1] - 1, 4)] for i in range(1, n) if V[i] / year * 100 >= SPIKE],"d": list(d), "o": [rel(x) for x in O], "h": [rel(x) for x in H], "l": [rel(x) for x in L], "c": [rel(x) for x in C],
            "m50": [round(x / alast * 1000, 1) if x else None for x in m50], "m200": [round(x / alast * 1000, 1) if x else None for x in m200],
            "v": [round(x / year * 100) for x in V], "lines": lines, "shape": kind(lines), "reach": REACH, "tol": round(tol, 4)}


HOLD, LOUD = 2, 150  # 돌파 확인: 다음 2거래일도 마감이 선 바깥, 넘은 날 거래량이 평소의 150% 이상


def stage(f, LC, brk, s, tol, vol):
    """돌파 확인 단계. f는 로그 가격 선. wait 확인 대기, back 되돌아옴(선 안쪽 마감), thin 애매함(선에 너무 가까움), ok 확인됨, weak 확인됨(거래량 약함)"""
    gap = [s * (LC[t] - f(t)) for t in range(brk + 1, min(len(LC), brk + 1 + HOLD))]
    if any(x <= 0 for x in gap):
        return "back"  # 선 안쪽으로 다시 들어와 마감
    if any(x <= tol for x in gap):
        return "thin"  # 바깥이지만 선에 너무 가까워 확인되지 않음
    if len(gap) < HOLD:
        return "wait"
    return "ok" if vol >= LOUD else "weak"


def stops(bars):
    """그날 마감 기준 넘을 선·깨질 선과 다음 멈출 곳(마지막 종가 1000 기준). 앱의 story()와 같은 재료와 규칙"""
    import ta
    g = analyse(bars)
    last, adj = bars[-1][6], [b[4] for b in bars]
    lv = ta.levels(bars, bars[-1][4])
    k = last / bars[-1][4]
    c = [b[6] for b in bars[-252:]]
    cand = [x * k / last * 1000 for x, _ in lv["support"] + lv["resist"]]
    cand += [v for v in (g["m50"][-1], g["m200"][-1]) if v]
    if max(c) / last > 1.003:
        cand.append(max(c) / last * 1000)
    cand += [x["now"] for x in g["lines"] if not x["broken"]]
    for v, _ in g["profile"]["top"]:
        if not any(abs(v / x - 1) < .01 for x in cand):
            cand.append(v)
    merge = lambda a: [x for j, x in enumerate(a) if not j or abs(x / a[j - 1] - 1) >= .004]
    up = merge(sorted(x for x in cand if x > 1001))[:2]
    dn = merge(sorted((x for x in cand if x < 999), reverse=True))[:2]
    return {"up": [round(x, 1) for x in up], "dn": [round(x, 1) for x in dn]}


def profile(H, L, V, last):
    """매물대: 하루 거래량을 그날 높은 값~낮은 값 사이에 고르게 나눠 가격 칸마다 더한다. 많이 사고판 칸(앞뒤보다 크고 평균의 1.3배 이상)을 top으로"""
    lo, hi = min(L), max(H)
    w = (hi - lo) / BINS or 1
    b = [0.0] * BINS
    for h, l, v in zip(H, L, V):
        a, z = int((l - lo) / w), min(BINS - 1, int((h - lo) / w))
        for k in range(a, z + 1):
            b[min(BINS - 1, k)] += v / (z - a + 1)
    m, avg = max(b) or 1, sum(b) / BINS
    top = [k for k in range(BINS) if b[k] >= 1.3 * avg and b[k] >= max(b[max(0, k - 1):k + 2])]
    top = sorted(top, key=lambda k: -b[k])[:3]
    rel = lambda v: round(v / last * 1000, 1)
    return {"lo": rel(lo), "hi": rel(hi), "bins": [round(x / m * 100) for x in b],
            "top": [[rel(lo + w * (k + .5)), round(b[k] / sum(b), 3)] for k in sorted(top)]}  # [가운데 가격, 전체 거래량 중 비율]


def kind(lines):
    """두 선의 기울기와 돌파 여부로 지금 모양을 고른다."""
    r = next((x for x in lines if x["kind"] == "resist"), None)
    s = next((x for x in lines if x["kind"] == "support"), None)
    if r and r["broken"]:
        return {"id": "up_break", "name": "저항선을 위로 넘음", "date": r["broken"]}
    if s and s["broken"]:
        return {"id": "down_break", "name": "지지선을 아래로 깸", "date": s["broken"]}
    if not (r and s):
        return {"id": "one", "name": "선이 하나뿐이라 모양을 정하지 않음"} if (r or s) else {"id": "none", "name": "뚜렷한 추세선 없음"}
    a, b = r["slope"], s["slope"]
    if abs(a) <= FLAT and abs(b) <= FLAT:
        return {"id": "box", "name": "박스(옆으로 흐름)"}
    if a < -FLAT / 2 and b > FLAT / 2:
        return {"id": "tri", "name": "삼각형으로 좁아짐"}
    if a > FLAT and b > FLAT:
        return {"id": "upch", "name": "오르는 통로"}
    if a < -FLAT and b < -FLAT:
        return {"id": "dnch", "name": "내리는 통로"}
    if a - b > FLAT:
        return {"id": "wide", "name": "넓어지는 모양"}
    return {"id": "mixed", "name": "좁아지는 모양"}


def snap(g, bars=None):
    """비교·채점용 기록: 그날의 선과 모양, 넘을 선·깨질 선과 다음 멈출 곳(일봉은 빼고)"""
    out = {"d": g["d"][-1], "lines": g["lines"], "shape": g["shape"]}
    if bars:
        out["stops"] = stops(bars)
    return out


def record(series_bars, days):
    """그날그날 그린 선을 남긴다. 기록이 없는 날은 그날까지의 자료만으로 다시 계산해 채운다."""
    log = json.loads(LOG.read_text("utf-8")) if LOG.exists() else {}
    for day in sorted(set(days)):
        if day in log:
            continue
        row = {}
        for s, bars in series_bars.items():
            cut = [b for b in bars if b[0] <= day]
            if cut and cut[-1][0] == day and len(cut) > 260:
                row[s] = snap(analyse(cut), cut)
        if row:
            log[day] = row
    LOG.write_text("{\n" + ",\n".join(f'"{d}":{json.dumps(v, ensure_ascii=False, separators=(",", ":"))}' for d, v in sorted(log.items())) + "\n}\n", "utf-8")
    return log


def score(log, series_bars, horizons=(5, 21)):
    """지난 그림 채점: 그날 정한 넘을 선을 넘었나, 깨질 선을 깼나, 쉬는 구간에 머물렀나(마감 기준). 넘었다면 다음 멈출 곳에 닿았나.
    모양은 그 뒤 오른 비율. 기록이 없거나 기간이 덜 지난 날은 기다린다.
    합계(tot)는 결과 기간이 겹치지 않는 날만 센다(앞에서 센 날부터 h거래일이 지난 날). 줄(rows)은 날마다 모두 보여 준다"""
    out = {}
    for s, bars in series_bars.items():
        days = [b[0] for b in bars]
        pos = {d: i for i, d in enumerate(days)}
        rows, tot, lastc = [], {str(h): {"n": 0, "up": 0, "down": 0, "stay": 0, "next": 0, "next_n": 0} for h in horizons}, {h: -10 ** 9 for h in horizons}
        for d in sorted(log):
            x = log[d].get(s)
            i = pos.get(d)
            if not x or i is None or "stops" not in x:
                continue
            base = bars[i][6]
            st = x["stops"]
            u0 = st["up"][0] * base / 1000 if st["up"] else None
            d0 = st["dn"][0] * base / 1000 if st["dn"] else None
            u1 = st["up"][1] * base / 1000 if len(st["up"]) > 1 else None
            d1 = st["dn"][1] * base / 1000 if len(st["dn"]) > 1 else None
            row = {"d": d, "shape": x["shape"]["name"], "up": st["up"], "dn": st["dn"], "res": {}}
            for h in horizons:
                if i + h >= len(bars):
                    row["res"][str(h)] = {"left": i + h - len(bars) + 1}
                    continue
                ev, at = "stay", None
                for t in range(i + 1, i + h + 1):
                    if u0 and bars[t][6] > u0:
                        ev, at = "up", t
                        break
                    if d0 and bars[t][6] < d0:
                        ev, at = "down", t
                        break
                nx = None
                if ev == "up" and u1:
                    nx = any(b[2] * b[6] / b[4] >= u1 for b in bars[at:i + h + 1])
                if ev == "down" and d1:
                    nx = any(b[3] * b[6] / b[4] <= d1 for b in bars[at:i + h + 1])
                ret = bars[i + h][6] / base - 1
                row["res"][str(h)] = {"ev": ev, "at": days[at] if at else None, "next": nx, "ret": round(ret, 4)}
                if i - lastc[h] < h:
                    continue  # 앞에서 센 날과 결과 기간이 겹친다
                lastc[h] = i
                T = tot[str(h)]
                T["n"] += 1
                T[ev] += 1
                if nx is not None:
                    T["next_n"] += 1
                    T["next"] += nx
            rows.append(row)
        out[s] = {"rows": rows[-30:], "tot": tot}
    return {"since": min(log) if log else None, "funds": out}

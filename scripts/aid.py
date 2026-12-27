# -*- coding: utf-8 -*-
"""보조 지표: 지지·저항까지의 거리와 과열로 지금 위치를 정하고, 같은 신호의 과거 성적을 함께 낸다.
규칙은 고정이며 성적에 맞춰 바꾸지 않는다. 각 날짜에는 그날까지 알 수 있던 가격만 쓴다.
 buy  매수 관심: 가까운 지지보다 2% 이내 위
 sell 매도 점검: 가까운 저항보다 2% 이내 아래이거나 RSI 70 초과
 mid  중립: 둘 다 아니거나 둘 다 해당"""
import json
import math
from pathlib import Path

import ta
from gate import Z

NEAR, HOT, SIDE, H = .02, 70, 5, (5, 21)
LOG = Path(__file__).resolve().parent.parent / "data" / "aid_log.json"


def pivots(bars):
    """(확인된 날, 자리 날, 가격). 앞뒤 5일보다 높거나 낮은 자리는 5일이 지나야 알 수 있다."""
    out = []
    for i in range(SIDE, len(bars) - SIDE):
        w = bars[i - SIDE:i + SIDE + 1]
        if bars[i][2] == max(x[2] for x in w):
            out.append((i + SIDE, i, bars[i][2]))
        if bars[i][3] == min(x[3] for x in w):
            out.append((i + SIDE, i, bars[i][3]))
    return out


def group(ps):
    """2% 폭으로 묶어 두 번 이상 나온 가격대 [(가격, 횟수)]"""
    g = []
    for p in sorted(ps):
        if g and p / g[-1][0] - 1 <= .02:
            g[-1].append(p)
        else:
            g.append([p])
    return [(sum(x) / len(x), len(x)) for x in g if len(x) >= 2]


def state(price, zones, rsi):
    below, above = [p for p, _ in zones if p < price], [p for p, _ in zones if p >= price]
    buy = bool(below) and price / max(below) - 1 <= NEAR
    sell = (bool(above) and min(above) / price - 1 <= NEAR) or rsi > HOT
    return "mid" if buy == sell else "buy" if buy else "sell"


def history(bars):
    """날마다의 신호. 자료가 1년이 안 되는 앞부분은 None"""
    piv, c = pivots(bars), [b[4] for b in bars]
    r, out, win, k = ta.rsi(c), [], [], 0
    for t in range(len(bars)):
        while k < len(piv) and piv[k][0] <= t:
            win.append(piv[k])
            k += 1
        win = [p for p in win if p[1] >= t - 246]
        out.append(state(c[t], group([p[2] for p in win]), r[t]) if t >= 252 else None)
    return out, group([p[2] for p in win])


def stat(c, idx, h):
    xs, ep, last = [], 0, -10 ** 9
    for i in idx:
        if i + h < len(c):
            xs.append(c[i + h] / c[i] - 1)
            if i - last >= h:
                ep, last = ep + 1, i
    if not xs:
        return {"n": 0, "ep": 0}
    s = sorted(xs)
    return {"n": len(s), "ep": ep, "up": round(sum(x > 0 for x in s) / len(s), 4), "mid": round(s[len(s) // 2], 4), "low": round(s[int(len(s) * .1)], 4)}


def grade(x, base, side):
    """좋은 방향으로 우연보다 큰 차이면 ok, 반대로 크면 bad, 아니면 weak"""
    if x["ep"] < 10:
        return "few"
    d = (x["up"] - base["up"]) * (1 if side == "buy" else -1)
    se = math.sqrt(base["up"] * (1 - base["up"]) / x["ep"])
    return "ok" if d > Z * se else "bad" if d < -Z * se else "weak"


def build(bars):
    hist, zones = history(bars)
    c = [b[4] for b in bars]
    last, days, test = c[-1], [i for i, s in enumerate(hist) if s], {}
    for h in H:
        base = stat(c, days, h)
        test[str(h)] = {"all": base}
        for k in ("buy", "sell"):
            x = stat(c, [i for i in days if hist[i] == k], h)
            test[str(h)][k] = {**x, "grade": grade(x, base, k)}
    z = [(p / last - 1, n) for p, n in zones]
    pick = lambda v: [[round(p, 5), n] for p, n in v[:3]]
    return {"state": hist[-1], "near": NEAR, "hot": HOT, "since": bars[days[0]][0] if days else None,
            "below": pick(sorted((x for x in z if x[0] < 0), reverse=True)), "above": pick(sorted(x for x in z if x[0] >= 0)), "test": test}


def record(day, states):
    """날마다 낸 신호를 남긴다. 이미 적은 날은 고치지 않는다."""
    log = json.loads(LOG.read_text("utf-8")) if LOG.exists() else {}
    if day not in log:
        log[day] = states
        LOG.write_text(json.dumps(log, indent=1), "utf-8")
    return log


def score(log, series):
    """공개한 뒤 실제로 낸 신호의 성적"""
    out = {}
    for s, (d, c) in series.items():
        pos = {x: i for i, x in enumerate(d)}
        out[s] = {str(h): {k: stat(c, sorted(pos[x] for x, v in log.items() if v.get(s) == k and x in pos), h) for k in ("buy", "sell")} for h in H}
    return {"since": min(log) if log else None, "days": len(log), "funds": out}

# -*- coding: utf-8 -*-
"""1개월~2년 전망. 과거 하루 수익률을 묶음으로 다시 뽑아 수천 개의 앞날을 만들고 분포를 읽는다.

뉴스 점수는 '그 시점까지의 자료만' 써서 과거를 다시 예측해 본 뒤, 도움이 된 기간에만 반영한다.
"""
import math
import random
from bisect import bisect_left

H = [(21, "1개월"), (126, "6개월"), (252, "1년"), (378, "1년 6개월"), (504, "2년")]
VOL_W = {21: 1.0, 126: .6, 252: .4, 378: .3, 504: .2}  # 최근 변동성을 얼마나 믿을지: 멀수록 장기 평균으로
GROWTH = {"hist": 1.0, "half": .5, "zero": 0.0}
BLOCK = 63
FAMILY = {"QLD": ("QQQ", 2), "TQQQ": ("QQQ", 3), "AIQ": ("QQQ", None)}


def simple(c):
    return [b / a - 1 for a, b in zip(c, c[1:])]


def recent_vol(r, lam=.94):
    e = sum(x * x for x in r[-252:]) / len(r[-252:])
    y = e
    for x in r[-120:]:
        e = lam * e + (1 - lam) * x * x
    return math.sqrt(.5 * e + .5 * y)


def align(days_a, c_a, days_b, c_b):
    m = dict(zip(days_b, c_b))
    both = [(c, m[d]) for d, c in zip(days_a, c_a) if d in m]
    return [x[0] for x in both], [x[1] for x in both]


def model(sym, series):
    """상품별 구조: 지수 수익률 x 배수 - 비용 + 고유 변동. series: {종목: (날짜들, 종가들)}"""
    base, lev = FAMILY.get(sym, (sym, 1))
    idx = simple(series[base][1])
    out = {"base": base, "idx": idx, "beta": lev or 1.0, "cost": 0.0, "resid": 0.0}
    if base != sym:
        f, q = align(*series[sym], *series[base])
        f, q = simple(f), simple(q)
        if lev:
            f, q = f[-504:], q[-504:]
            out["cost"] = sum(lev * b - a for a, b in zip(f, q)) / len(f) if f else 0.0
        elif len(f) > 60:
            mf, mq = sum(f) / len(f), sum(q) / len(q)
            b = sum((x - mf) * (y - mq) for x, y in zip(f, q)) / sum((y - mq) ** 2 for y in q)
            out["beta"], out["resid"] = b, math.sqrt(sum((x - mf - b * (y - mq)) ** 2 for x, y in zip(f, q)) / len(f))
    return out


def scale(m, w):
    """최근 변동성을 w만큼 반영한 배율."""
    idx = m["idx"]
    mean = sum(idx) / len(idx)
    return (recent_vol(idx) / math.sqrt(sum((x - mean) ** 2 for x in idx) / len(idx))) ** w


def prefix(m, w, growth):
    """변동성과 성장 가정을 맞춘 하루 로그수익률의 누적합."""
    idx, N = m["idx"], len(m["idx"])
    mean = sum(idx) / N
    var = sum((x - mean) ** 2 for x in idx) / N
    s = scale(m, w)
    logmean = sum(math.log(1 + x) for x in idx) / N
    target = logmean * GROWTH[growth] + var * s * s / 2
    b, c = m["beta"], m["cost"]
    pre, t = [0.0], 0.0
    for x in idx:
        t += math.log(max(.001, 1 + b * (s * (x - mean) + target) - c))
        pre.append(t)
    return pre


def simulate(m, h, growth="hist", n=4000, seed=7):
    """h일 뒤 로그수익률 표본(정렬됨)."""
    pre, N, s = prefix(m, VOL_W[h], growth), len(m["idx"]), scale(m, VOL_W[h])
    blocks = [BLOCK] * (h // BLOCK) + ([h % BLOCK] if h % BLOCK else [])
    rng, ev = random.Random(seed), m["resid"] ** 2 * s * s * h
    out = []
    for _ in range(n):
        x = 0.0
        for k in blocks:
            i = int(rng.random() * (N - k + 1))
            x += pre[i + k] - pre[i]
        out.append(x + (rng.gauss(-ev / 2, math.sqrt(ev)) if ev else 0.0))
    out.sort()
    return out


def summary(xs, shift=0.0):
    n = len(xs)
    q = {k: math.exp(xs[min(n - 1, int(n * p))] + shift) - 1 for k, p in
         (("p10", .1), ("p25", .25), ("p50", .5), ("p75", .75), ("p90", .9))}
    q["up"] = sum(x + shift > 0 for x in xs) / n
    q["half"] = sum(x + shift < math.log(.5) for x in xs) / n  # 반토막 이상 손실
    return q


def coverage(sym, series, h, growth):
    """반년마다 과거로 돌아가 그때까지의 자료만으로 예측하고 채점한다."""
    days, c = series[sym]
    base = FAMILY.get(sym, (sym, 1))[0]
    bd, bc = series[base]
    hit = n = 0
    start = 1260 if base == sym else 504
    for i in range(start, len(c) - h, 126):
        k = bisect_left(bd, days[i]) + 1
        if k < 1260:
            continue
        cut = {sym: (days[:i + 1], c[:i + 1]), base: (bd[:k], bc[:k])}
        s = summary(simulate(model(sym, cut), h, growth, 500))
        n += 1
        hit += s["p10"] <= c[i + h] / c[i] - 1 <= s["p90"]
    return {"n": n, "hit": hit / n if n else None}


# ------------------------------------------------------------ 뉴스 점수
def news_score(tone, weights):
    """tone: {주제: {날짜: [논조, 기사 수]}} -> [(날짜, 점수)]. 최근 20일 논조를 직전 1년과 견준 표준점수."""
    topics = []
    for tp, w in weights.items():
        d = tone.get(tp) or {}
        days = sorted(d)
        a20, out = [], {}
        for i, day in enumerate(days):
            win = [d[x] for x in days[max(0, i - 19):i + 1]]
            cnt = sum(math.sqrt(x[1] + 1) for x in win)
            a20.append(sum(x[0] * math.sqrt(x[1] + 1) for x in win) / cnt)
            if i >= 272:
                past = a20[i - 252:i]
                m = sum(past) / 252
                sd = math.sqrt(sum((x - m) ** 2 for x in past) / 252)
                out[day] = max(-3.0, min(3.0, (a20[i] - m) / sd)) if sd > 1e-9 else 0.0
        topics.append((w, out))
    days = sorted(set().union(*(o for _, o in topics)) if topics else [])
    res = []
    for day in days:
        got = [(w, o[day]) for w, o in topics if day in o]
        if sum(w for w, _ in got) >= .5 * sum(weights.values()):
            res.append((day, sum(w * v for w, v in got) / sum(w for w, _ in got)))
    return res


def _fit(xs, ys, h):
    n = len(xs)
    mx, my = sum(xs) / n, sum(ys) / n
    sxx, syy = sum((x - mx) ** 2 for x in xs), sum((y - my) ** 2 for y in ys)
    if sxx < 1e-12 or syy < 1e-12:
        return mx, my, 0.0, 0.0, n / h
    sxy = sum((x - mx) * (y - my) for x, y in zip(xs, ys))
    eff = n / h  # 겹치는 기간을 빼면 실제로 독립인 사례 수
    return mx, my, sxy / sxx * eff / (eff + 10), sxy / math.sqrt(sxx * syy), eff


def news_test(days, closes, score, h):
    """뉴스 점수가 h일 뒤 수익률을 예측했는지 과거를 순서대로 따라가며 채점한다."""
    sd, sv = [x[0] for x in score], [x[1] for x in score]
    if not sd:
        return {"ok": False, "why": "뉴스 자료 부족", "tilt": 0.0, "eff": 0}
    xs, ys = [], []
    for i in range(len(closes)):
        j = bisect_left(sd, days[i]) - 1  # 전날까지의 뉴스만
        if j >= 0:
            xs.append(sv[j])
            ys.append(math.log(closes[i + h] / closes[i]) if i + h < len(closes) else None)
    known = [(x, y) for x, y in zip(xs, ys) if y is not None]
    if len(known) < max(252, 2 * h):
        return {"ok": False, "why": "검증할 과거가 부족함", "tilt": 0.0, "eff": len(known) / h}
    sse = sse0 = right = cnt = 0.0
    fit = None
    for k, i in enumerate(range(252 + h, len(known), 5)):
        if k % 5 == 0:
            m = i - h  # 결과가 이미 나온 사례만 학습에 쓴다
            fit = _fit([x for x, _ in known[:m]], [y for _, y in known[:m]], h)
        x, y = known[i]
        p = fit[1] + fit[2] * (x - fit[0])
        sse += (y - p) ** 2
        sse0 += (y - fit[1]) ** 2
        right += (p - fit[1]) * (y - fit[1]) > 0
        cnt += 1
    mx, my, b, r, eff = _fit([x for x, _ in known], [y for _, y in known], h)
    t = r * math.sqrt(max(0, eff - 2) / max(1e-9, 1 - r * r))
    sdy = math.sqrt(sum((y - my) ** 2 for _, y in known) / len(known))
    tilt = max(-.5 * sdy, min(.5 * sdy, b * (xs[-1] - mx)))
    r2 = 1 - sse / sse0 if sse0 else None
    few = eff < 12 or not cnt
    ok = bool(not few and r2 is not None and r2 > .005 and abs(t) > 1.65)
    return {"ok": ok, "why": "통과" if ok else "검증할 과거가 부족함" if few else "예측력이 확인되지 않음",
            "tilt": tilt, "eff": eff, "r2": r2, "t": t, "right": right / cnt if cnt else None}


def report(sym, series, score, growth="hist"):
    m = model(sym, series)
    under = sym if sym == "AIQ" else m["base"]
    days, c = series[under]
    k = 1.0 if under == sym else m["beta"]  # 지수에서 잰 뉴스 효과를 배수만큼 키운다
    rows = []
    for h, name in H:
        xs = simulate(m, h, growth)
        nt = news_test(days, c, score, h)
        rows.append({"days": h, "name": name, "price": summary(xs), "news": summary(xs, nt["tilt"] * k),
                     "use": "news" if nt["ok"] else "price", "test": nt, "cover": coverage(sym, series, h, growth)})
    idx = m["idx"]
    return {"rows": rows, "last": series[sym][1][-1], "date": series[sym][0][-1], "base": m["base"], "beta": m["beta"],
            "cost": m["cost"] * 252, "growth": math.exp(sum(math.log(1 + x) for x in idx) / len(idx) * 252 * GROWTH[growth]) - 1,
            "since": series[m["base"]][0][0]}


def grade(log, series):
    """저장해 둔 과거 예측을 실제 결과로 채점한다."""
    out = {h: {"n": 0, "hit": 0} for h, _ in H}
    for e in log:
        if e["sym"] not in series:
            continue
        days, c = series[e["sym"]]
        i = bisect_left(days, e["date"])
        if i >= len(days) or days[i] != e["date"]:
            continue
        for h, lo, hi in e["q"]:
            if h in out and i + h < len(c):  # 예전 기간의 기록은 건너뛴다
                out[h]["n"] += 1
                out[h]["hit"] += lo <= c[i + h] / c[i] - 1 <= hi
    return [{"name": n, **out[h]} for h, n in H]

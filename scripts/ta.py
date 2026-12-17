# -*- coding: utf-8 -*-
"""일봉 차트 분석. 지금 상태를 쉬운 말로 풀고, 같은 상태가 과거에 어땠는지 함께 보여준다."""
import math


def sma(c, n):
    out, s = [None] * len(c), 0.0
    for i, v in enumerate(c):
        s += v - (c[i - n] if i >= n else 0)
        if i >= n - 1:
            out[i] = s / n
    return out


def rsi(c, n=14):
    out, up, dn = [None] * len(c), 0.0, 0.0
    for i in range(1, len(c)):
        d = c[i] - c[i - 1]
        g, l = max(d, 0), max(-d, 0)
        if i <= n:
            up, dn = up + g / n, dn + l / n
        else:
            up, dn = (up * (n - 1) + g) / n, (dn * (n - 1) + l) / n
        if i >= n:
            out[i] = 100.0 if dn == 0 else 100 - 100 / (1 + up / dn)
    return out


def power(c, n=14):
    """RSI를 풀어 쓴 값: 마지막 종가를 1000으로 볼 때 하루 평균 오른 힘과 내린 힘, 최근 14일 중 오른 날 수"""
    up = dn = 0.0
    for i in range(1, len(c)):
        d = c[i] - c[i - 1]
        g, l, k = max(d, 0), max(-d, 0), 0 if i <= n else n - 1
        up, dn = (up + g / n, dn + l / n) if not k else ((up * k + g) / n, (dn * k + l) / n)
    return {"up": round(up / c[-1] * 1000, 2), "dn": round(dn / c[-1] * 1000, 2), "days": sum(b > a for a, b in zip(c[-n - 1:], c[-n:]))}


def past(c, flags, h):
    """flags가 참이던 날 이후 h일 수익률. 겹치지 않는 사례 수(ep)를 따로 센다."""
    xs, ep, last = [], 0, -10 ** 9
    for i, f in enumerate(flags):
        if f and i + h < len(c):
            xs.append(c[i + h] / c[i] - 1)
            if i - last >= h:
                ep, last = ep + 1, i
    if not xs:
        return {"n": 0, "ep": 0}
    s = sorted(xs)
    return {"n": len(s), "ep": ep, "mid": s[len(s) // 2], "up": sum(x > 0 for x in s) / len(s), "low": s[int(len(s) * .1)]}


def levels(bars, last):
    """최근 1년의 꺾인 자리를 2% 폭으로 묶어 여러 번 나온 가격대를 찾는다."""
    b = bars[-252:]
    piv = []
    for i in range(5, len(b) - 5):
        if b[i][2] == max(x[2] for x in b[i - 5:i + 6]):
            piv.append(b[i][2])
        if b[i][3] == min(x[3] for x in b[i - 5:i + 6]):
            piv.append(b[i][3])
    piv.sort()
    groups = []
    for p in piv:
        if groups and p / groups[-1][0] - 1 <= .02:
            groups[-1].append(p)
        else:
            groups.append([p])
    z = [(sum(g) / len(g), len(g)) for g in groups if len(g) >= 2]
    return {"support": [list(x) for x in sorted((x for x in z if x[0] < last), reverse=True)[:2]],
            "resist": [list(x) for x in sorted(x for x in z if x[0] >= last)[:2]]}


def analyse(bars):
    if len(bars) < 320:
        return None
    c, last = [b[4] for b in bars], bars[-1][4]
    m50, m200, r = sma(c, 50), sma(c, 200), rsi(c)
    peak, dd = 0.0, []
    for v in c:
        peak = max(peak, v)
        dd.append(v / peak - 1)
    cuts = [(-.05, "최고가 근처 (5% 이내)"), (-.1, "5~10% 하락"), (-.2, "10~20% 하락"), (-.35, "20~35% 하락"), (-2, "35% 넘게 하락")]
    bucket = lambda x: next(i for i, (k, _) in enumerate(cuts) if x > k or i == len(cuts) - 1)
    zone = lambda x: None if x is None else 0 if x < 30 else 2 if x > 70 else 1
    above = [None if m is None else v > m for v, m in zip(c, m200)]
    dz, rz = [bucket(x) for x in dd], [zone(x) for x in r]
    vol20 = sum(b[5] for b in bars[-20:]) / 20
    vol1y = sum(b[5] for b in bars[-252:]) / 252
    rets = [math.log(b / a) for a, b in zip(c[-21:], c[-20:])]
    v20 = math.sqrt(sum(x * x for x in rets) / len(rets) * 252)
    rets = [math.log(b / a) for a, b in zip(c[-253:], c[-252:])]
    v1y = math.sqrt(sum(x * x for x in rets) / len(rets) * 252)
    gap, cross = last / m200[-1] - 1, m50[-1] > m200[-1]
    trend = "오름세" if gap > 0 and cross else "내림세" if gap < 0 and not cross else "방향이 엇갈림"
    items = [
        {"k": "장기 추세", "v": trend, "d": f"200일 평균선보다 {abs(gap) * 100:.1f}% {'위' if gap >= 0 else '아래'}이고, 50일선은 200일선 {'위' if cross else '아래'}에 있습니다."},
        {"k": "최고가 대비", "v": f"{dd[-1] * 100:.1f}%", "d": f"{cuts[dz[-1]][1]} 구간입니다. 최고 종가는 {peak:,.2f}달러입니다."},
        {"k": "과열 정도 (RSI)", "v": f"{r[-1]:.0f}", "d": ["30 아래로, 짧은 기간에 많이 떨어진 상태입니다.", "30~70 사이로 보통 수준입니다.", "70 위로, 짧은 기간에 많이 오른 상태입니다."][rz[-1]]},
        {"k": "흔들림", "v": f"연 {v20 * 100:.0f}%", "d": f"최근 20일 기준이며 지난 1년은 연 {v1y * 100:.0f}%입니다. {'평소보다 크게' if v20 > v1y * 1.25 else '평소보다 작게' if v20 < v1y * .75 else '평소와 비슷하게'} 움직입니다."},
        {"k": "거래량", "v": f"{vol20 / vol1y * 100:.0f}%" if vol1y else "-", "d": "최근 20일 평균을 지난 1년 평균과 견준 값입니다."}]
    cases = [("최고가 대비 " + cuts[dz[-1]][1], [x == dz[-1] for x in dz]),
             ("200일선 " + ("위" if above[-1] else "아래"), [x is above[-1] for x in above]),
             ("RSI " + ["30 아래", "30~70", "70 위"][rz[-1]], [x == rz[-1] for x in rz]), ("아무 날에나 샀을 때", [True] * len(c))]
    return {"items": items, "levels": levels(bars, last), "last": last, "since": bars[0][0],
            "past": [{"name": n, "m3": past(c, f, 63), "y1": past(c, f, 252)} for n, f in cases]}

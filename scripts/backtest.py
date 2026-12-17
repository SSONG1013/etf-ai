# -*- coding: utf-8 -*-
"""네 방식을 과거로 돌아가 채점하고 data/backtest.json 에 남긴다.

정해 둔 규칙: QQQ와 SPY에서 기간별 오차(CRPS)를 지금 방식 A와 견준 비율을 평균해, 가장 작은 방식이 1% 이상 나을 때만 바꾼다.
"""
import json
import os
import sys
from pathlib import Path

import numpy as np

import longrec
import mc
from metrics import bars_of, get

ROOT = Path(__file__).resolve().parent.parent
STEP, FIRST, N = 63, 1260, 4000


def legs_at(sym, days, close, i, qd, qc):
    """그날까지의 자료만으로 배수 상품의 비용을 추정한다."""
    L = {"QLD": 2, "TQQQ": 3}[sym]
    q = dict(zip(qd, qc))
    k = [(close[j], q[days[j]]) for j in range(max(0, i - 504), i + 1) if days[j] in q]
    a = np.array(k)
    f, g = a[1:, 0] / a[:-1, 0] - 1, a[1:, 1] / a[:-1, 1] - 1
    return L, float((L * g - f).mean()), 0.0


def calib(raw, use):
    """말한 확률과 실제로 오른 비율. [구간 시작, 횟수, 겹치지 않는 횟수, 말한 확률 평균, 실제로 오른 비율]"""
    out = {}
    for k in ("QQQ", "SPY"):
        out[k] = {}
        for h in mc.H[:3]:
            rows = []
            for lo, hi in ((0, .5), (.5, .6), (.6, .7), (.7, .8), (.8, 1.01)):
                v = sorted((x[3], x[7], x[8]) for x in raw if x[0] == use and x[1] == k and x[2] == h and lo <= x[7] < hi)
                ep, last = 0, -10 ** 9
                for i, *_ in v:
                    if i - last >= h:
                        ep, last = ep + 1, i
                if v:
                    rows.append([lo, len(v), ep, round(float(np.mean([x[1] for x in v])), 3), round(float(np.mean([x[2] for x in v])), 3)])
            out[k][str(h)] = rows
    return out


def run(series, pre):
    raw = []
    for base, kids in (("QQQ", ("QLD", "TQQQ")), ("SPY", ())):
        days, c = series[base][0], np.asarray(series[base][1], float)
        r = mc.rets(c)
        at = {k: {d: j for j, d in enumerate(series[k][0])} for k in kids}
        for i in range(FIRST, len(c) - mc.H[0], STEP):
            past = mc.join(pre.get(base, ()), r[:i])
            legs = {base: (1, 0.0, 0.0)}
            for k in kids:
                j = at[k].get(days[i])
                if j is not None and j >= 252:
                    legs[k] = legs_at(k, series[k][0], series[k][1], j, days, c)
            fit = mc.fit_gjr(past)
            for m in "ABCD":
                s = mc.simulate(m, past, legs, N, seed=i, fit=fit)
                for k in legs:
                    cc, j = (c, i) if k == base else (series[k][1], at[k][days[i]])
                    for h in mc.H:
                        if j + h < len(cc):
                            y, x = float(np.log(cc[j + h] / cc[j])), s[k][h]
                            lo, hi = np.quantile(x, [.1, .9])
                            raw.append((m, k, h, i, mc.crps(x, y), (float((x > 0).mean()) - (y > 0)) ** 2, lo <= y <= hi, float((x > 0).mean()), y > 0))
    out = {}
    for m in "ABCD":
        out[m] = {}
        for k in ("QQQ", "SPY", "QLD", "TQQQ"):
            out[m][k] = {}
            for h in mc.H:
                v = [x for x in raw if x[0] == m and x[1] == k and x[2] == h]
                if v:
                    out[m][k][str(h)] = {"n": len(v), "ep": max(1, len(v) * STEP // h) if h > STEP else len(v),
                                         "crps": sum(x[4] for x in v) / len(v), "brier": sum(x[5] for x in v) / len(v), "cover": sum(x[6] for x in v) / len(v)}
    ratio = {m: float(np.mean([out[m][k][str(h)]["crps"] / out["A"][k][str(h)]["crps"] for k in ("QQQ", "SPY") for h in mc.H])) for m in "ABCD"}
    best = min(ratio, key=ratio.get)
    use = best if ratio[best] < .99 else "A"
    return {"rule": "QQQ·SPY 평균 오차가 A보다 1% 이상 작을 때만 교체", "ratio": ratio, "use": use, "calib": calib(raw, use), "models": mc.NAMES, "table": out}


def main():
    token = os.environ.get("TIINGO_TOKEN", "").strip()
    if not token:
        sys.exit("TIINGO_TOKEN 비밀값이 없습니다")
    series = {}
    for s in ("QQQ", "SPY", "QLD", "TQQQ"):
        b = bars_of(s, token)
        series[s] = ([x[0] for x in b], [x[4] for x in b])
    pre, since = longrec.load(get, token, series)
    res = run(series, pre)
    res["since"] = since
    res["date"] = series["QQQ"][0][-1]
    (ROOT / "data" / "backtest.json").write_text(json.dumps(res, ensure_ascii=False, indent=1), "utf-8")
    print(res["ratio"], "선택:", res["use"])


if __name__ == "__main__":
    main()

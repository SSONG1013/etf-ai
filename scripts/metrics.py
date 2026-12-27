# -*- coding: utf-8 -*-
"""마감 시세로 지표를 계산해 data/metrics.json 을 만든다. 가격은 종목마다 마지막 종가 등 화면에 필요한 몇 개만 남기고 나머지는 비율로 적는다."""
import json
import math
import os
import sys
import urllib.request
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import aid
import chartbt
import fan
import gap
import longrec
import market_day
import mc
import outlook
import signals
import ta
import trend
from score import score, score_open

ROOT = Path(__file__).resolve().parent.parent
SIMS = 100000
ORDER = ["QQQ", "QLD", "TQQQ", "SPY", "AIQ"]


def get(url, headers=None):
    req = urllib.request.Request(url, headers={"User-Agent": "etf-ai", **(headers or {})})
    with urllib.request.urlopen(req, timeout=60) as r:
        return json.loads(r.read())


def bars_of(sym, token):
    rows = get(f"https://api.tiingo.com/tiingo/daily/{sym.lower()}/prices?startDate=1993-01-01",
               {"Authorization": "Token " + token, "Content-Type": "application/json"})
    out, cut = [], 1.0
    rows = [r for r in rows if r.get("adjClose") and market_day.trades(date.fromisoformat(r["date"][:10]))]  # 휴장일에 잘못 붙은 막대는 버린다
    for r in reversed(rows):  # 마지막 칸은 그날 실제 종가. 주식 분할만 맞추고 분배금은 빼지 않는다
        out.append([r["date"][:10], r["adjOpen"], r["adjHigh"], r["adjLow"], r["adjClose"], r.get("adjVolume") or 0, r["close"] / cut])
        cut *= r.get("splitFactor") or 1
    return out[::-1]


def splits(c):
    """한 달 예산을 나눠 사는 방법별로, 첫날 한 번에 산 것보다 몇 % 더 샀는지."""
    out = {"week4": [], "dip5": []}
    for i in range(0, len(c) - 21, 21):
        p = c[i]
        out["week4"].append(sum(p / c[i + k] for k in (0, 5, 10, 15)) / 4 - 1)
        j = next((k for k in range(i + 1, i + 21) if c[k] <= p * .95), i + 20)
        out["dip5"].append(p / c[j] - 1)
    return {k: {"n": len(v), "avg": sum(v) / len(v), "better": sum(x > 0 for x in v) / len(v), "worst": min(v), "best": max(v)} for k, v in out.items()}


def forecasts(series, pre=None, sims=None):
    """몬테카를로로 기간별 분포를 구한다. 같은 지수를 따르는 상품은 같은 앞날을 함께 쓴다."""
    sims, f = sims or SIMS, ROOT / "data" / "backtest.json"
    bt = json.loads(f.read_text("utf-8")) if f.exists() else {"use": "A", "table": {}}
    use, out, fans = bt["use"], {}, {}
    for base, group in (("QQQ", ("QQQ", "QLD", "TQQQ", "AIQ")), ("SPY", ("SPY",))):
        r, legs = mc.rets(series[base][1]), {}
        if len((pre or {}).get(base, ())):
            r = mc.join(pre[base], r)
        for s in group:
            m = outlook.model(s, series)
            legs[s] = (m["beta"], m["cost"], m["resid"])
        res, se = mc.simulate(use, r, legs, sims, sorted({*mc.H, *fan.STEPS})), mc.drift_se(r)
        for s in group:
            out[s], fans[s] = {}, fan.points(res[s])
            for h in mc.H:
                d = mc.summary(res[s][h])
                d["lo"], d["hi"] = mc.up_range(res[s][h], se, legs[s][0], h)
                t = bt["table"].get(use, {}).get(s, {}).get(str(h))
                d["cover"] = {"n": t["n"], "ep": t["ep"], "hit": t["cover"]} if t else None
                out[s][str(h)] = d
    return out, fans, {"use": use, "name": mc.NAMES[use], "sims": sims, "tested": bt.get("date"), "ratio": bt.get("ratio"), "calib": bt.get("calib")}


def shape(bars, m200, step=3, days=253):
    """차트 모양. 마지막 종가를 1000으로 본 값, 3거래일마다 하나. c는 실제 종가, m은 분배금을 반영한 200일 평균"""
    last, idx = bars[-1][4], sorted(i for i in range(len(bars) - 1, max(199, len(bars) - days) - 1, -step))
    rel, year = lambda v: round(v / last * 1000, 2), sum(b[5] for b in bars[-252:]) / 252 or 1
    return {"d": [bars[i][0] for i in idx], "c": [rel(bars[i][6]) for i in idx], "m": [rel(m200[i]) for i in idx],
            "v": [round(sum(b[5] for b in bars[i - step + 1:i + 1]) / step / year * 100) for i in idx]}


def real(bars):
    """화면에 보일 실제 금액(달러): 마지막 종가, 예전 종가, 가장 높았던 종가"""
    p = [b[6] for b in bars]
    top = max(range(len(p)), key=p.__getitem__)
    return {"price": round(p[-1], 2), "was": {k: round(p[-1 - n], 2) for k, n in (("d1", 1), ("m1", 21), ("m6", 126), ("y1", 252)) if len(p) > n}, "peak": [bars[top][0], round(p[top], 2)]}


def dca(c, days=None):
    """매달(21거래일마다) 같은 금액을 N개월 모았다면, 마지막 날 평가액이 넣은 돈보다 몇 % 많았는지(과거 모든 시작 달).
    ep는 겹치지 않는 사례 수. 10번보다 적으면 근거로 쓰지 않는다(GUIDE 원칙 6)."""
    out = {}
    for n in (6, 12, 24, 36):
        r = []
        for i in range(0, len(c) - 21 * n, 21):
            units = sum(1 / c[i + 21 * k] for k in range(n))
            r.append(units * c[i + 21 * n] / n - 1)
        if not r:
            continue
        r.sort()
        q = lambda p: r[min(len(r) - 1, int(p * len(r)))]
        out[str(n)] = {"n": len(r), "ep": len(r) // n, "loss": sum(x < 0 for x in r) / len(r), "p10": q(.1), "p50": q(.5), "p90": q(.9),
                       "worst": r[0], "best": r[-1], "since": days[0] if days else None}
    return out


def fund(sym, bars, look):
    a, c = ta.analyse(bars), [b[4] for b in bars]
    last, ret = c[-1], lambda n: c[-1] / c[-1 - n] - 1 if len(c) > n else None
    m50, m200, r = ta.sma(c, 50), ta.sma(c, 200), ta.rsi(c)
    lg = [math.log(y / x) for x, y in zip(c[-253:], c[-252:])]
    vol = lambda v: math.sqrt(sum(x * x for x in v) / len(v) * 252)
    v20, v1y = sum(b[5] for b in bars[-20:]) / 20, sum(b[5] for b in bars[-252:]) / 252
    return {"ret": {"d1": ret(1), "w1": ret(5), "m1": ret(21), "m3": ret(63), "m6": ret(126), "y1": ret(252)},
            "gap50": last / m50[-1] - 1, "gap200": last / m200[-1] - 1, "cross": m50[-1] > m200[-1],
            "slope200": m200[-1] / m200[-22] - 1, "peak": last / max(c) - 1, "low52": last / min(c[-252:]) - 1,
            "real": real(bars), "shape": shape(bars, m200), "power": ta.power(c), "rsi": r[-1], "rsiWeekAgo": r[-6], "vol20": vol(lg[-20:]), "vol1y": vol(lg), "volume": v20 / v1y if v1y else None,
            "support": [[x / last - 1, n] for x, n in a["levels"]["support"]], "resist": [[x / last - 1, n] for x, n in a["levels"]["resist"]],
            "past": a["past"], "signals": signals.build(bars), "aid": aid.build(bars), "splits": splits(c), "dca": dca(c, [b[0] for b in bars]),
            "outlook": look, "gap": gap.stats(bars), "gap1": gap.stats(bars, True), "candle": trend.analyse(bars)}


def build(bars, fx, pre=None, since=None):
    series = {s: ([b[0] for b in v], [b[4] for b in v]) for s, v in bars.items()}
    f = [v for _, v in fx]
    look, fans, info = forecasts(series, pre)
    info["since"] = {s: (since or {}).get(s, bars[s][0][0]) for s in ("QQQ", "SPY")}
    back = lambda n: f[-1] / f[-1 - n] - 1 if len(f) > n else None
    return {"date": bars["QQQ"][-1][0], "made": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%MZ"),
            "funds": {s: {**fund(s, bars[s], look[s]), "fan": fans[s]} for s in ORDER}, "mc": info,
            "krw": {"date": fx[-1][0], "rate": round(fx[-1][1], 2), "m1": back(21), "m6": back(126), "y1": back(252)} if fx else None,
            "score": {**score(ROOT / "analysis", series), "open": score_open(ROOT / "analysis" / "open", bars)}}


def main():
    token = os.environ.get("TIINGO_TOKEN", "").strip()
    if not token:
        sys.exit("TIINGO_TOKEN 비밀값이 없습니다. 저장소 Settings > Secrets and variables > Actions 에 넣어 주세요.")
    bars = {s: bars_of(s, token) for s in ORDER}
    days = {v[-1][0] for v in bars.values()}
    if len(days) > 1:
        sys.exit(f"종목마다 마지막 날짜가 다릅니다: {days}. 다음 실행에서 다시 시도합니다.")
    try:
        j = get(f"https://api.frankfurter.dev/v1/{date.today() - timedelta(days=400)}..?base=USD&symbols=KRW")
        fx = [(d, v["KRW"]) for d, v in sorted(j["rates"].items())]
    except (OSError, ValueError, KeyError):
        fx = []
    out = ROOT / "data" / "metrics.json"
    old = json.loads(out.read_text("utf-8")) if out.exists() else {}
    if old.get("date") == days.pop() and os.environ.get("FORCE") != "true":
        print("새 마감 자료가 없습니다.", old["date"])
        return
    m = build(bars, fx, *longrec.load(get, token, {s: ([b[0] for b in v],) for s, v in bars.items()}))
    log = aid.record(m["date"], {s: f["aid"]["state"] for s, f in m["funds"].items()})
    m["aid"] = aid.score(log, {s: ([b[0] for b in v], [b[4] for b in v]) for s, v in bars.items()})
    flog = fan.record(m["date"], {s: f["fan"] for s, f in m["funds"].items()})
    tlog = trend.record(bars, list(flog))  # 비교용: 범위를 기록한 날마다 그날의 추세선도 남긴다
    m["chartlog"] = trend.score(tlog, bars)  # 지난 그림 채점
    m["chartbt"] = {s: chartbt.run(bars[s]) for s in chartbt.SYMS if len(bars[s]) > chartbt.START + 300}  # 돌파·모양의 과거 성적
    m["fan"] = fan.score(flog, {s: ([b[0] for b in v], [b[4] for b in v]) for s, v in bars.items()})
    # 캔들 차트와 그 성적은 차트 탭을 열 때만 받도록 따로 둔다(첫 화면을 가볍게)
    chart = {"date": m["date"], "funds": {s: f.pop("candle") for s, f in m["funds"].items() if "candle" in f},
             "chartbt": m.pop("chartbt", None), "chartlog": m.pop("chartlog", None)}
    (ROOT / "data" / "chart.json").write_text(json.dumps(chart, ensure_ascii=False, separators=(",", ":")), "utf-8")
    out.write_text(json.dumps(m, ensure_ascii=False, indent=1), "utf-8")
    print("지표 갱신", m["date"])


if __name__ == "__main__":
    main()

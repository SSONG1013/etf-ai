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
import hyp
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
ORDER = ["QQQ", "SPY", "AIQ"]


def get(url, headers=None):
    req = urllib.request.Request(url, headers={"User-Agent": "etf-ai", **(headers or {})})
    with urllib.request.urlopen(req, timeout=60) as r:
        return json.loads(r.read())


DROPPED = {}  # 종목별로 걸러낸 휴장일 막대 수(자료 검사에 쓴다)


def bars_of(sym, token):
    rows = get(f"https://api.tiingo.com/tiingo/daily/{sym.lower()}/prices?startDate=1993-01-01",
               {"Authorization": "Token " + token, "Content-Type": "application/json"})
    out, cut = [], 1.0
    good = [r for r in rows if r.get("adjClose") and market_day.trades(date.fromisoformat(r["date"][:10]))]  # 휴장일에 잘못 붙은 막대는 버린다
    DROPPED[sym] = len([r for r in rows if r.get("adjClose")]) - len(good)
    rows = good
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


JUMP = {"QQQ": .15, "SPY": .15, "AIQ": .15}  # 하루에 이보다 크게 움직이면 확인한다
QLOG = ROOT / "data" / "quality_log.json"


def quality(bars, day):
    """매일 자료 검사. fail이면 새 지표를 올리지 않는다(같은 날짜 반복). warn은 계산하되 앱에 알린다"""
    checks = []
    add = lambda k, name, bad, note, level="warn": checks.append({"k": k, "name": name, "ok": not bad, "level": level, "note": note})
    dup = {s: len(v) - len({b[0] for b in v}) for s, v in bars.items()}
    add("dup", "같은 날짜가 두 번 있는지", any(dup.values()), ", ".join(f"{s} {n}개" for s, n in dup.items() if n) or "없음", "fail")
    dr = {s: n for s, n in DROPPED.items() if n}
    add("holiday", "주말·휴장일 막대(자동으로 걸러냄)", False, (", ".join(f"{s} {n}개" for s, n in dr.items()) + "를 걸러냈어요") if dr else "없음")
    sets = {s: {b[0] for b in v[-260:]} for s, v in bars.items()}
    ref = sets.get("QQQ", set())
    miss = {s: len(ref ^ x) for s, x in sets.items() if s != "AIQ" and ref ^ x}
    add("dates", "종목끼리 거래일이 같은지(최근 1년)", bool(miss), ", ".join(f"{s} {n}일 다름" for s, n in miss.items()) or "같아요")
    rep, jump, vol0, adj = {}, {}, {}, {}
    for s, v in bars.items():
        w = v[-260:]
        rep[s] = sum(1 for a, b in zip(w, w[1:]) if a[1:5] == b[1:5])
        jump[s] = [b[0] for a, b in zip(w, w[1:]) if abs(b[6] / a[6] - 1) > JUMP.get(s, .2)]
        vol0[s] = sum(1 for b in w if not b[5])
        adj[s] = [b[0] for a, b in zip(w, w[1:]) if abs((b[6] / b[4]) / (a[6] / a[4]) - 1) > .1]
    add("repeat", "같은 값이 그대로 반복된 날", any(rep.values()), ", ".join(f"{s} {n}일" for s, n in rep.items() if n) or "없음")
    add("jump", "하루에 너무 크게 움직인 날", any(jump.values()), ", ".join(f"{s} {', '.join(d)}" for s, d in jump.items() if d) or "없음")
    add("vol0", "거래량이 0인 날", any(vol0.values()), ", ".join(f"{s} {n}일" for s, n in vol0.items() if n) or "없음")
    add("adj", "실제 가격과 수정 가격이 갑자기 어긋난 날", any(adj.values()), ", ".join(f"{s} {', '.join(d)}" for s, d in adj.items() if d) or "없음")
    st = "fail" if any(not c["ok"] and c["level"] == "fail" for c in checks) else "warn" if any(not c["ok"] for c in checks) else "ok"
    log = json.loads(QLOG.read_text("utf-8")) if QLOG.exists() else {}
    log[day] = st
    QLOG.write_text(json.dumps(dict(sorted(log.items())[-400:]), indent=0), "utf-8")
    last = list(log.values())[-30:]
    return {"date": day, "status": st, "checks": checks, "n30": len(last), "ok30": sum(x != "fail" for x in last), "clean30": sum(x == "ok" for x in last)}


def forecasts(series, pre=None, sims=None):
    """몬테카를로로 기간별 분포를 구한다. 같은 지수를 따르는 상품은 같은 앞날을 함께 쓴다."""
    sims, f = sims or SIMS, ROOT / "data" / "backtest.json"
    bt = json.loads(f.read_text("utf-8")) if f.exists() else {"use": "A", "table": {}}
    use, out, fans = bt["use"], {}, {}
    for base, group in (("QQQ", ("QQQ", "AIQ")), ("SPY", ("SPY",))):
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


def state(bars, years=10):
    """지금 상태(예측 아님): 최고점에서 얼마나 내려왔나, 200일 평균에서 얼마나 떨어졌나, 최근 흔들림이 평소보다 큰가.
    각각 지난 10년의 날들과 견준 자리(그보다 낮았던 날의 비율)를 함께 낸다. 분배금을 반영한 종가로 잰다"""
    c, d = [b[4] for b in bars], [b[0] for b in bars]
    n, lo = len(c), max(252, len(c) - 252 * years)
    m200, top, peak = ta.sma(c, 200), 0.0, []
    for x in c:
        top = max(top, x)
        peak.append(top)
    dd = [c[i] / peak[i] - 1 for i in range(n)]
    gap = [c[i] / m200[i] - 1 if m200[i] else None for i in range(n)]
    lr = [0.0] + [math.log(c[i] / c[i - 1]) for i in range(1, n)]
    vol = [math.sqrt(sum(x * x for x in lr[i - 19:i + 1]) / 20 * 252) if i >= 20 else None for i in range(n)]
    rank = lambda a: round(sum(1 for i in range(lo, n) if a[i] is not None and a[i] < a[-1]) / max(1, sum(1 for i in range(lo, n) if a[i] is not None)), 3)
    usual = sorted(v for v in vol[lo:] if v)
    return {"since": d[lo], "dd": round(dd[-1], 4), "dd_rank": rank(dd), "top": d[max(range(n), key=lambda i: c[i])],
            "gap": round(gap[-1], 4), "gap_rank": rank(gap), "vol": round(vol[-1], 4), "vol_usual": round(usual[len(usual) // 2], 4), "vol_rank": rank(vol)}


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
            "outlook": look, "gap": gap.stats(bars), "gap1": gap.stats(bars, True), "candle": trend.analyse(bars), "state": state(bars)}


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
    days_all = set(days)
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
    q = quality(bars, max(days_all))
    if q["status"] == "fail":  # 자료가 틀리면 새 지표를 만들지 않고, 지난 지표에 검사 결과만 붙인다
        if old:
            old["quality"] = q
            out.write_text(json.dumps(old, ensure_ascii=False, indent=1), "utf-8")
        print("자료 검사 실패:", [c for c in q["checks"] if not c["ok"]])
        return
    m = build(bars, fx, *longrec.load(get, token, {s: ([b[0] for b in v],) for s, v in bars.items()}))
    m["quality"] = q
    log = aid.record(m["date"], {s: f["aid"]["state"] for s, f in m["funds"].items()})
    m["aid"] = aid.score(log, {s: ([b[0] for b in v], [b[4] for b in v]) for s, v in bars.items()})
    flog = fan.record(m["date"], {s: f["fan"] for s, f in m["funds"].items()})
    tlog = trend.record(bars, list(flog))  # 비교용: 범위를 기록한 날마다 그날의 추세선도 남긴다
    m["chartlog"] = trend.score(tlog, bars)  # 지난 그림 채점
    m["chartbt"] = {s: chartbt.run(bars[s]) for s in chartbt.SYMS if len(bars[s]) > chartbt.START + 300}  # 돌파·모양의 과거 성적
    m["hyp"] = {}  # 미리 정한 12가지 시험: 시험 기간으로만 통과를 정하고, 화면 칸의 판정에 옮긴다
    for s in ORDER:
        cb = m["chartbt"].get(s)
        m["hyp"][s] = hyp.run(bars[s], cb or {"_days": {}, "_now": {}})
        hyp.apply(m["funds"][s], cb, m["hyp"][s])
    for cb in m["chartbt"].values():
        cb.pop("_days", None)
        cb.pop("_now", None)
    m["fan"] = fan.score(flog, {s: ([b[0] for b in v], [b[4] for b in v]) for s, v in bars.items()})
    # 캔들 차트와 그 성적은 차트 탭을 열 때만 받도록 따로 둔다(첫 화면을 가볍게)
    chart = {"date": m["date"], "funds": {s: f.pop("candle") for s, f in m["funds"].items() if "candle" in f},
             "chartbt": m.pop("chartbt", None), "chartlog": m.pop("chartlog", None)}
    (ROOT / "data" / "chart.json").write_text(json.dumps(chart, ensure_ascii=False, separators=(",", ":")), "utf-8")
    out.write_text(json.dumps(m, ensure_ascii=False, indent=1), "utf-8")
    print("지표 갱신", m["date"])


if __name__ == "__main__":
    main()

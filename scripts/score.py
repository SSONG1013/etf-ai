# -*- coding: utf-8 -*-
"""지난 AI 분석을 실제 결과로 채점한다.
결과 기간이 겹치지 않게 센다: 기간 h의 예측은 종목마다, 앞에서 센 예측 날부터 h거래일이 지난 뒤의 예측만 센다
(매일 낸 1개월 예측 20개는 거의 같은 결과를 보므로 하나로 센다). 다음 장 예측은 하루짜리라 모두 센다."""
import json
import math

H = (5, 21, 63, 126, 252)
PLAN = {"good": (0,), "mid": (0, 10), "caution": (0, 10, 20)}  # 가상 실험: 환경이 나쁠수록 나눠 산다


def load(folder):
    out = []
    for f in sorted(folder.glob("20??-??-??.json")):
        try:
            out.append(json.loads(f.read_text("utf-8")))
        except ValueError:
            pass
    return out


def independent(idx, h):
    n, last = 0, -10 ** 9
    for i in idx:
        if i - last >= h:
            n, last = n + 1, i
    return n


def score(folder, series):
    runs = [a for a in load(folder) if a.get("v") == 2]  # 뉴스와 전망을 연결한 뒤의 분석만 채점한다
    res = {"v": 2, "runs": len(runs), "since": runs[0]["date"] if runs else None, "up": {}, "chart": None, "paper": {}}
    pos = {s: {d: i for i, d in enumerate(v[0])} for s, v in series.items()}
    for h in H:
        ai = base = news = n = 0
        idx, by, first, gauge, lastc = [], {}, None, {}, {}  # by: 종목별 [채점 수, 맞힌 수]. 50%보다 높게 말했는데 올랐거나, 낮게 말했는데 내렸으면 맞힘
        for a in runs:
            for s, f in a["funds"].items():
                if s not in series:
                    continue  # 지금은 분석하지 않는 종목(QLD·TQQQ)
                i, c, o = pos[s].get(a["date"]), series[s][1], f["outlook"]["h"].get(str(h))
                if o is None or i is None or i + h >= len(c) or i - lastc.get(s, -10 ** 9) < h:
                    continue
                lastc[s] = i
                y = c[i + h] > c[i]
                ai, base, n = ai + (o["up"] / 100 - y) ** 2, base + (o["base"] / 100 - y) ** 2, n + 1
                if o["up"] != 50:
                    b = by.setdefault(s, [0, 0, 0])  # [채점 수, 맞힌 수, 실제로 오른 수(늘 '오른다'고 했다면 맞힌 수)]
                    b[0], b[1], b[2] = b[0] + 1, b[1] + ((o["up"] > 50) == y), b[2] + y
                if abs(o["up"] - 50) >= 5:  # 게이지가 약한 상승 이상·약한 하락 이하였던 판단만
                    b = gauge.setdefault(s, [0, 0, 0])
                    b[0], b[1], b[2] = b[0] + 1, b[1] + ((o["up"] > 50) == y), b[2] + y
                news += ((o["base"] + o.get("news", 0)) / 100 - y) ** 2
                idx.append(i if s == "QQQ" else -1)
        ep = independent(sorted(i for i in idx if i >= 0), h)
        first = next((a["date"] for a in runs if str(h) in a["funds"]["QQQ"]["outlook"]["h"]), None)
        res["up"][str(h)] = {"n": n, "ep": ep, "ai": ai / n if n else None, "base": base / n if n else None, "news": news / n if n else None, "by": by, "gauge": gauge, "first": first}
    ok = n = 0
    cby, lastc = {}, {}
    for a in runs:
        for s, f in a["funds"].items():
            if s not in series:
                continue
            i, c, lean = pos[s].get(a["date"]), series[s][1], f["chart"]["lean"]
            if i is None or i + 21 >= len(c) or i < 252 or i - lastc.get(s, -10 ** 9) < 21:
                continue
            lastc[s] = i
            r = c[i + 21] / c[i] - 1
            sd = math.sqrt(sum(math.log(c[k + 1] / c[k]) ** 2 for k in range(i - 252, i)) / 252 * 21)
            usual = sorted(c[k + 21] / c[k] - 1 for k in range(max(0, i - 2520), i - 20))
            r -= usual[len(usual) // 2]  # 평소 한 달 수익률과의 차이
            good = r > 0 if lean == "up" else r < 0 if lean == "down" else abs(r) < .5 * sd
            ok += good
            n += 1
            b = cby.setdefault(s, [0, 0])
            b[0], b[1] = b[0] + 1, b[1] + good
    res["chart"] = {"n": n, "hit": ok / n if n else None, "by": cby, "first": runs[0]["date"] if runs else None}
    for s, (days, c) in series.items():
        mine = even = 0.0
        months, seen = 0, set()
        for a in runs:
            if s not in pos:
                continue
            i, m = pos[s].get(a["date"]), a["date"][:7]
            if i is None or m in seen or s not in a["funds"]:
                continue
            seen.add(m)
            k = PLAN[a["funds"][s]["invest"]["env"]]
            if i + k[-1] >= len(c):
                continue
            mine += sum(1 / c[i + x] for x in k) / len(k)
            even += 1 / c[i]
            months += 1
        res["paper"][s] = {"months": months, "diff": mine / even - 1 if months else None}
    return res


def score_open(folder, bars):
    """휴장 중에 낸 개장 예측을 실제 시가로 채점한다."""
    r = {"n": 0, "days": 0, "ai": None, "base": None, "hit": None, "by": {}}  # by: 종목별 [채점 수, 방향 맞힘, 폭 안에 들어옴]
    ai = base = hit = 0
    for a in load(folder):
        seen = False
        for s, x in a["funds"].items():
            if s not in bars:
                continue
            i = next((k for k, b in enumerate(bars[s]) if b[0] == a["next"]), None)
            if not i or bars[s][i - 1][0] != a["date"]:
                continue
            g = bars[s][i][1] / bars[s][i - 1][4] - 1
            ai, base, hit = ai + (x["up"] / 100 - (g > 0)) ** 2, base + (x["base"] / 100 - (g > 0)) ** 2, hit + (x["p10"] <= g <= x["p90"])
            b = r["by"].setdefault(s, [0, 0, 0, 0])  # [채점 수, 방향 맞힘, 폭 안, 실제로 위로 열린 수]
            b[0], b[1], b[2], b[3] = b[0] + 1, b[1] + ((x["up"] > 50) == (g > 0)), b[2] + (x["p10"] <= g <= x["p90"]), b[3] + (g > 0)
            r["n"], seen = r["n"] + 1, True
        r["days"] += seen
    if r["n"]:
        r.update(ai=ai / r["n"], base=base / r["n"], hit=hit / r["n"])
    return r

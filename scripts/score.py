# -*- coding: utf-8 -*-
"""지난 AI 분석을 실제 결과로 채점한다."""
import json
import math

H = (21, 126, 252, 378, 504)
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
    runs = load(folder)
    res = {"runs": len(runs), "since": runs[0]["date"] if runs else None, "up": {}, "chart": None, "paper": {}}
    pos = {s: {d: i for i, d in enumerate(v[0])} for s, v in series.items()}
    for h in H:
        ai = base = news = n = 0
        idx = []
        for a in runs:
            for s, f in a["funds"].items():
                i, c, o = pos[s].get(a["date"]), series[s][1], f["outlook"]["h"].get(str(h))
                if o is None or i is None or i + h >= len(c):
                    continue
                y = c[i + h] > c[i]
                ai, base, n = ai + (o["up"] / 100 - y) ** 2, base + (o["base"] / 100 - y) ** 2, n + 1
                news += ((o["base"] + o.get("news", 0)) / 100 - y) ** 2
                idx.append(i if s == "QQQ" else -1)
        ep = independent(sorted(i for i in idx if i >= 0), h)
        res["up"][str(h)] = {"n": n, "ep": ep, "ai": ai / n if n else None, "base": base / n if n else None, "news": news / n if n else None}
    ok = n = 0
    for a in runs:
        for s, f in a["funds"].items():
            i, c, lean = pos[s].get(a["date"]), series[s][1], f["chart"]["lean"]
            if i is None or i + 21 >= len(c) or i < 252:
                continue
            r = c[i + 21] / c[i] - 1
            sd = math.sqrt(sum(math.log(c[k + 1] / c[k]) ** 2 for k in range(i - 252, i)) / 252 * 21)
            usual = sorted(c[k + 21] / c[k] - 1 for k in range(max(0, i - 2520), i - 20))
            r -= usual[len(usual) // 2]  # 평소 한 달 수익률과의 차이
            ok += r > 0 if lean == "up" else r < 0 if lean == "down" else abs(r) < .5 * sd
            n += 1
    res["chart"] = {"n": n, "hit": ok / n if n else None}
    for s, (days, c) in series.items():
        mine = even = 0.0
        months, seen = 0, set()
        for a in runs:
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

# -*- coding: utf-8 -*-
"""앞으로의 범위(부채꼴): 시뮬레이션에서 열 번 중 여덟 번, 다섯 번 들어오는 폭을 기간마다 남기고, 날마다 기록해 실제로 채점한다.
과거 가격만으로 만들며 뉴스는 넣지 않는다. 가격은 적지 않고 마지막 종가를 1000으로 본 값만 쓴다."""
import json
from pathlib import Path

import numpy as np

STEPS = (5, 10, 21, 42, 63, 84, 105, 126, 147, 168, 189, 210, 231, 252)
KEEP = (5, 21, 63, 126, 252)  # 날마다 기록해 채점할 기간
Q = (.1, .25, .5, .75, .9)
LOG = Path(__file__).resolve().parent.parent / "data" / "fan_log.json"


def points(sample):
    """{기간: 로그수익률 표본} -> [[기간, 10%, 25%, 50%, 75%, 90%], ...]"""
    return [[h, *(round(float(v) * 1000) for v in np.exp(np.quantile(sample[h], Q)))] for h in STEPS]


def record(day, fans):
    """그날 낸 범위를 남긴다. 이미 적은 날은 고치지 않는다."""
    log = json.loads(LOG.read_text("utf-8")) if LOG.exists() else {}
    if day not in log:
        log[day] = {s: {str(p[0]): p[1:] for p in f if p[0] in KEEP} for s, f in fans.items()}
        LOG.write_text("{\n" + ",\n".join(f'"{d}":{json.dumps(v, separators=(",", ":"))}' for d, v in sorted(log.items())) + "\n}\n", "utf-8")
    return log


def score(log, series):
    """기간이 지난 기록이 실제로 폭 안에 들어왔는지. 결과 기간이 겹치지 않는 기록만 센다(n = ep)"""
    out = {}
    for s, (days, c) in series.items():
        pos, out[s] = {d: i for i, d in enumerate(days)}, {}
        for h in KEEP:
            n = in80 = in50 = ep = 0
            last = -10 ** 9
            for d in sorted(log):
                i, p = pos.get(d), log[d].get(s, {}).get(str(h))
                if i is None or p is None or i + h >= len(c):
                    continue
                if i - last < h:
                    continue  # 앞에서 센 기록의 기간과 겹친다
                last = i
                v = c[i + h] / c[i] * 1000
                n, in80, in50 = n + 1, in80 + (p[0] <= v <= p[4]), in50 + (p[1] <= v <= p[3])
                ep = n
            out[s][str(h)] = {"n": n, "ep": ep, "in80": in80 / n if n else None, "in50": in50 / n if n else None}
    return {"since": min(log) if log else None, "days": len(log), "funds": out}

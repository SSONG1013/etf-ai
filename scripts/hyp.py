# -*- coding: utf-8 -*-
"""미리 정한 12가지 시험(가설). 차트가 앞날을 알려 주는지 이 12가지로만 판정한다.

- 가설은 결과를 보기 전에, 흔히 알려진 해석(통념)대로 정했다. 결과를 보고 넣거나 빼지 않는다.
- 결과는 모두 같다: 신호가 나온 날(그날까지 알 수 있는 자료만 쓴다)부터 21거래일 뒤 마감이 더 높았나.
- 결과 기간이 겹치지 않게 센다: 한 번 센 날부터 21거래일 안에 다시 나온 신호는 세지 않는다.
- 기간을 둘로 나눈다. 만든 기간(2018년까지)은 규칙을 다듬을 때 볼 수 있던 때이고,
  시험 기간(2019년부터)은 판정에만 쓴다. 두 기간의 결과 기간도 서로 넘어가지 않게 자른다.
- 통과(ok): 시험 기간에서 평소(아무 날)보다 통념 방향으로, 우연의 폭(표준오차)의 Z배보다 크게 다르고,
  만든 기간에서도 같은 방향(사례 10번 이상)일 것. 반대로 그만큼 크면 bad, 사례가 10번 미만이면 few, 나머지는 ref.
- Z: 12가지를 시험하므로, 전체에서 우연히 하나라도 통과할 가능성을 10%로 묶는다(본페로니). 약 2.64.
여기서 정하지 않은 다른 칸(다른 단계·모양·기간)은 참고용으로만 보여 주고 판정하지 않는다."""
import math
from statistics import NormalDist

import aid
import signals

TESTS, ALPHA = 12, .10
Z = NormalDist().inv_cdf(1 - ALPHA / (2 * TESTS))
H, FEW, SPLIT, FIRST = 21, 10, "2019-01-01", 252
WZ = NormalDist().inv_cdf(.95)  # 범위: 열 번 중 아홉 번 들어오는 폭

# (이름, 쉬운 설명, 통념 방향 +1 오를 때가 많다 / -1 덜 오른다, 묶음)
LIST = [
    ("res_ok", "저항선을 위로 넘고 확인됨", 1, "chart"),
    ("sup_ok", "지지선을 아래로 깨고 확인됨", -1, "chart"),
    ("res_back", "저항선을 넘었다가 되돌아옴", -1, "chart"),
    ("upch", "오르는 통로 모양", 1, "chart"),
    ("dnch", "내리는 통로 모양", -1, "chart"),
    ("ma200", "200일 평균보다 위", 1, "sig"),
    ("order", "평균선이 오르는 순서", 1, "sig"),
    ("rsi_lo", "RSI 30 아래(너무 내림)", 1, "sig"),
    ("rsi_hi", "RSI 70 위(너무 오름)", -1, "sig"),
    ("band_lo", "볼린저 밴드 아래로 벗어남", 1, "sig"),
    ("vol_up", "오를 때 거래량이 많음", 1, "sig"),
    ("aid_buy", "가까운 바닥에서 2% 안 위", 1, "aid"),
]
assert len(LIST) == TESTS
SIG = {"ma200": ("ma200", "up"), "order": ("order", "up"), "rsi_lo": ("rsi", "up"), "rsi_hi": ("rsi", "down"), "band_lo": ("band", "up"), "vol_up": ("volume", "up")}
CHART = {"res_ok": ("resist", ("ok", "weak")), "sup_ok": ("support", ("ok", "weak")), "res_back": ("resist", ("back",))}


def wilson(k, n):
    """k번/n번일 때 진짜 비율이 열 번 중 아홉 번 들어올 범위"""
    if not n:
        return None, None
    p, z2 = k / n, WZ * WZ
    mid, w = (p + z2 / (2 * n)) / (1 + z2 / n), WZ * math.sqrt(p * (1 - p) / n + z2 / (4 * n * n)) / (1 + z2 / n)
    return round(max(0, mid - w), 4), round(min(1, mid + w), 4)


def nonover(idx, h=H):
    out, last = [], -10 ** 9
    for i in sorted(idx):
        if i - last >= h:
            out.append(i)
            last = i
    return out


def part(C, idx, lo, hi, side):
    """[lo, hi) 안에서 결과까지 끝나는 신호만, 겹치지 않게"""
    ep = nonover([i for i in idx if lo <= i and i + H < hi])
    allv = [C[i + H] > C[i] for i in range(max(lo, FIRST), hi - H)]
    base = sum(allv) / len(allv) if allv else None
    if not ep or base is None:
        return {"ep": 0, "base": None if base is None else round(base, 4)}
    k = sum(C[i + H] > C[i] for i in ep)
    p, se = k / len(ep), math.sqrt(base * (1 - base) / len(ep))
    a, b = wilson(k, len(ep))
    return {"ep": len(ep), "up": k, "p": round(p, 4), "base": round(base, 4), "lo": a, "hi": b, "z": round((p - base) / se * side, 2) if se else 0}


def grade(dev, test):
    if test["ep"] < FEW:
        return "few"
    agree = dev["ep"] >= FEW
    if test["z"] > Z and agree and dev["z"] > 0:
        return "ok"
    if test["z"] < -Z and agree and dev["z"] < 0:
        return "bad"
    return "ref"


def fires(bars, cb):
    """가설마다 신호가 나온 날(그날까지 알 수 있는 날) 목록과 오늘 나왔는지"""
    hist = signals.series(bars)[0]
    ah = aid.history(bars)[0]
    days, now = {}, {}
    for hid, (k, st) in SIG.items():
        days[hid] = [i for i, x in enumerate(hist) if x and x[k][0] == st]
        now[hid] = bool(hist[-1]) and hist[-1][k][0] == st
    days["aid_buy"] = [i for i, x in enumerate(ah) if x == "buy"]
    now["aid_buy"] = ah[-1] == "buy"
    for hid in ("res_ok", "sup_ok", "res_back", "upch", "dnch"):
        days[hid] = cb["_days"].get(hid, [])
        now[hid] = cb["_now"].get(hid, False)
    return days, now


def run(bars, cb):
    """cb: chartbt.run 결과(_days·_now 포함)"""
    C, d = [b[4] for b in bars], [b[0] for b in bars]  # 분배금을 반영한 종가
    cut = next((i for i, x in enumerate(d) if x >= SPLIT), len(d))
    days, now = fires(bars, cb)
    out = []
    for hid, name, side, grp in LIST:
        dev, test = part(C, days[hid], 0, cut, side), part(C, days[hid], cut, len(C), side)
        out.append({"id": hid, "name": name, "side": side, "kind": grp, "now": now[hid], "dev": dev, "test": test, "grade": grade(dev, test)})
    return {"tests": TESTS, "alpha": ALPHA, "z": round(Z, 2), "h": H, "split": SPLIT, "from": d[FIRST] if len(d) > FIRST else None,
            "pass": sum(x["grade"] == "ok" for x in out), "list": out}


def apply(f, cb, hy):
    """판정을 화면에 쓰는 칸에 옮긴다. 12가지가 아닌 칸은 판정하지 않는다(참고용)."""
    g = {x["id"]: x["grade"] for x in hy["list"]}
    to_sig = lambda v: {"ref": "weak"}.get(v, v)
    for hid, (k, st) in SIG.items():
        x = f["signals"]["now"][k]
        if x["state"] == st:
            x["grade"] = to_sig(g[hid])
        if st in x.get("all", {}):
            x["all"][st]["grade"] = to_sig(g[hid])
    for h, row in f["aid"]["test"].items():
        if "buy" in row:
            row["buy"]["grade"] = to_sig(g["aid_buy"]) if h == "21" else ("few" if row["buy"]["grade"] == "few" else "weak")
    if cb:
        for hid, (kind, stages) in CHART.items():
            for st in stages:
                cell = cb["breaks"].get(kind, {}).get(st)
                if cell:
                    cell["up"]["grade"] = g[hid]
        for hid in ("upch", "dnch"):
            cell = cb["shapes"].get(hid, {}).get("21")
            if cell:
                cell["grade"] = g[hid]

# -*- coding: utf-8 -*-
"""AI 분석 파일이 형식과 원칙을 지켰는지 검사한다. 사용: python3 scripts/check.py analysis/2026-01-02.json"""
import json
import re
import sys
from pathlib import Path

import news as N

ROOT = Path(__file__).resolve().parent.parent
ORDER = ["QQQ", "QLD", "TQQQ", "SPY", "AIQ"]
ROOM = N.AI
ORDERS = re.compile(r"(매수|매도)\s*(하세요|하십시오|추천|권장)|사세요|파세요|반드시 오|무조건|확실히 (오|내)")
PRICE = re.compile(r"\$\s*\d|\d[\d,.]*\s*달러(?!\s*(규모|어치))")
LONG_FROM = "2026-12-24T06:00Z"  # 이 뒤에 만든 분석부터 종합 추세(long)가 있어야 한다
SIDE = {"up": 1, "flat": 0, "down": -1}
BASE = {"QLD": "QQQ", "TQQQ": "QQQ"}


def fundamentals():
    f = ROOT / "data" / "fundamentals.json"
    try:
        return json.loads(f.read_text("utf-8"))
    except (OSError, ValueError):
        return None


def fin_numbers(F, etf):
    """실적 해설에 쓸 수 있는 % 숫자들(ETF 평균과 그 상위 종목 값, 반올림 두 가지)"""
    vals, b = [], F["funds"].get(etf, {})
    vals += [b.get(k) for k in ("rev_growth", "op_margin", "op_margin_prev", "fcf_margin", "capex_growth", "covered", "listed")]
    for s in F.get("hold", {}).get(etf, []):
        c = F["companies"].get(s, {})
        if not c.get("ok"):
            continue
        vals += [c["growth"]["rev_ttm"], *c["growth"]["rev_q"], *c["margin"].values(), *c["cash"].values(), *c["safety"].values()]
    out = set()
    for v in vals:
        if isinstance(v, (int, float)):
            out |= {f"{abs(v) * 100:.0f}", f"{abs(v) * 100:.1f}"}
            if b.get("op_margin") is not None and b.get("op_margin_prev") is not None:
                d = b["op_margin"] - b["op_margin_prev"]
                out |= {f"{abs(d) * 100:.0f}", f"{abs(d) * 100:.1f}"}
    return out


def long_check(a, m, F, bad, text):
    """6개월 이상 종합 추세: 실적·뉴스·금리 물가·가격 흐름 네 근거의 방향과 종합 판단"""
    fam = {}
    for s in ORDER:
        L, w = a["funds"][s].get("long"), f"{s}.long"
        if not isinstance(L, dict):
            bad(w, "종합 추세(long)가 있어야 함: view, fin, signals, lean")
            continue
        text(w + ".view", L.get("view"), 60, 450)
        text(w + ".fin", L.get("fin"), 30, 300)
        sig = L.get("signals") or {}
        if set(sig) != {"fin", "news", "macro", "price"}:
            bad(w + ".signals", "fin, news, macro, price 네 가지가 있어야 함")
            continue
        for k, x in sig.items():
            if not isinstance(x, dict) or x.get("dir") not in SIDE:
                bad(f"{w}.signals.{k}.dir", "up, flat, down 중 하나")
                continue
            text(f"{w}.signals.{k}.text", x.get("text"), 10, 200)
        if any(not isinstance(x, dict) or x.get("dir") not in SIDE for x in sig.values()):
            continue
        d = {k: SIDE[x["dir"]] for k, x in sig.items()}
        # 뉴스: 6개월 기사 조정의 방향과 어긋나지 않게
        n = a["funds"][s]["outlook"]["h"]["126"].get("news", 0)
        if (n >= 1 and d["news"] < 0) or (n <= -1 and d["news"] > 0):
            bad(w + ".signals.news", f"6개월 기사 조정({n:+d}%p)과 방향이 어긋남")
        # 가격 흐름: 6개월 수익률과 200일 평균 위치가 같은 쪽일 때만 up/down
        g = m["funds"][s]
        m6, g200 = g["ret"].get("m6"), g.get("gap200")
        if d["price"] > 0 and not (m6 and m6 > 0 and g200 > 0):
            bad(w + ".signals.price", "6개월 수익률과 200일 평균 대비가 모두 +일 때만 up")
        if d["price"] < 0 and not (m6 and m6 < 0 and g200 < 0):
            bad(w + ".signals.price", "6개월 수익률과 200일 평균 대비가 모두 -일 때만 down")
        # 실적: fundamentals.json의 ETF 평균으로
        b = (F or {}).get("funds", {}).get(BASE.get(s, s))
        if not b or (b.get("covered") or 0) < .2 or b.get("rev_growth") is None:
            if d["fin"]:
                bad(w + ".signals.fin", "실적 자료가 상위 종목 비중 20%보다 적게 반영되어 flat이어야 함")
        else:
            dm = (b["op_margin"] - b["op_margin_prev"]) if b.get("op_margin") is not None and b.get("op_margin_prev") is not None else 0
            if d["fin"] > 0 and not (b["rev_growth"] > 0 and dm >= -.02):
                bad(w + ".signals.fin", "매출이 늘고 이익률이 2%p 넘게 나빠지지 않았을 때만 up")
            if d["fin"] < 0 and not (b["rev_growth"] < .05 or dm <= -.02):
                bad(w + ".signals.fin", "매출 성장이 5%보다 낮거나 이익률이 2%p 넘게 나빠졌을 때만 down")
            nums = fin_numbers(F, BASE.get(s, s))
            for x in re.findall(r"(\d+(?:\.\d+)?)\s*%", L.get("fin") or ""):
                if x not in nums:
                    bad(w + ".fin", f"{x}%는 fundamentals.json에 없는 숫자")
        # 종합: 네 방향의 합이 +2 이상이면 up, -2 이하면 down, 그 사이면 flat
        tot = sum(d.values())
        want = "up" if tot >= 2 else "down" if tot <= -2 else "flat"
        if L.get("lean") != want:
            bad(w + ".lean", f"네 근거의 합이 {tot:+d}이므로 {want}여야 함")
        if s in ("QQQ", "QLD", "TQQQ"):
            fam[s] = (d["fin"], d["macro"])
    if len(set(fam.values())) > 1:
        bad("long", "QQQ, QLD, TQQQ는 같은 지수라 실적(fin)과 금리·물가(macro) 방향이 같아야 함")


def check(a, m, t=None, room=None):
    """room: 검사할 기간. 새벽 보충이 기간을 바꾸기 전의 분석을 이어 쓸 때만 좁혀 준다"""
    ROOM_ = {h: ROOM[h] for h in (room or ROOM)}
    t = t or N.load()
    err = []
    bad = lambda w, t: err.append(f"{w}: {t}")

    def text(w, v, lo=8, hi=260, price=True):
        if not isinstance(v, str) or not lo <= len(v) <= hi:
            return bad(w, f"{lo}~{hi}자 글이어야 함")
        if ORDERS.search(v):
            bad(w, "매매 지시나 단정 표현")
        if price and PRICE.search(v):
            bad(w, "가격(달러)을 적지 말고 %로 적을 것")

    def texts(w, v, lo, hi):
        if not isinstance(v, list) or not lo <= len(v) <= hi:
            return bad(w, f"{lo}~{hi}개여야 함")
        for i, x in enumerate(v):
            text(f"{w}[{i}]", x)

    try:
        if a["date"] != m["date"]:
            bad("date", f"지표 날짜 {m['date']}와 달라야 할 이유가 없음")
        text("market.summary", a["market"]["summary"], 30, 400, False)
        if set(a["market"]) != {"summary", "view"}:
            bad("market", "summary와 view만 쓸 것. 기사는 themes.json에 있다")
        view = a["market"]["view"]
        if set(view) != {"issue", "trend"}:
            bad("market.view", "issue와 trend가 모두 있어야 함")
        for k, v in view.items():
            text("market.view." + k, v, 60, 500)
        news = N.pick(t, a["ids"])
        if a.get("v") != 2 or len(news) != len(a["ids"]) or len(news) < 6:
            bad("ids", "themes.json의 기사가 6개 이상 연결되어야 함")
        if list(a["funds"]) != ORDER:
            bad("funds", "다섯 종목이 순서대로 있어야 함")
        for s in ORDER:
            f, g = a["funds"][s], m["funds"][s]
            c = f["chart"]
            text(s + ".chart.verdict", c["verdict"], 10, 120)
            if c["lean"] not in ("up", "flat", "down") or c["conf"] not in ("낮음", "보통", "높음"):
                bad(s + ".chart", "lean/conf 값 오류")
            texts(s + ".chart.why", c["why"], 2, 4)
            texts(s + ".chart.against", c["against"], 1, 3)
            p = c["invalid"]["pct"]
            text(s + ".chart.invalid.text", c["invalid"]["text"])
            if not isinstance(p, (int, float)) or not .005 <= abs(p) <= .4 or (c["lean"] == "up" and p > 0) or (c["lean"] == "down" and p < 0):
                bad(s + ".chart.invalid.pct", "강함이면 음수, 약함이면 양수이고 0.5~40% 사이여야 함")
            o = f["outlook"]
            text(s + ".outlook.summary", o["summary"], 20, 320)
            if set(o["h"]) != set(ROOM_):
                bad(s + ".outlook.h", "기간은 " + ", ".join(ROOM_) + "이어야 함")
            for h, room in ROOM_.items():
                x, base = o["h"][h], round(g["outlook"][h]["up"] * 100)
                if x["base"] != base:
                    bad(f"{s}.outlook.{h}.base", f"지표의 과거 확률 {base}을 그대로 적을 것")
                if type(x["ai"]) is not int or abs(x["ai"]) > room:
                    bad(f"{s}.outlook.{h}.ai", f"기사 밖의 근거로 움직인 폭. 정수이고 ±{room} 안이어야 함")
                n, by = N.effect(t, news, s, h, a["made"])
                if x["news"] != n or x["by"] != by or x["up"] != max(1, min(99, base + n + x["ai"])):
                    bad(f"{s}.outlook.{h}", "기사 조정이 공식과 다름. check.py를 다시 실행할 것")
                for k in ("good", "mid", "bad"):
                    text(f"{s}.outlook.{h}.{k}", x[k], 8, 200)
            d = o["h"]["21"]["ai"]
            if (c["lean"] == "up" and d <= 0) or (c["lean"] == "down" and d >= 0) or (c["lean"] == "flat" and abs(d) > 1):
                bad(s + ".chart.lean", "1개월 ai 조정 방향과 맞아야 함 (up이면 +, down이면 -, flat이면 ±1 이내)")
            if "signals" in g:  # 과거 성적이 통과한 지표가 있을 때만, 그 방향으로만 차트 조정을 할 수 있다
                side = {1 if z["state"] == "up" else -1 for z in g["signals"]["now"].values() if z["grade"] == "ok"}
                if any(x["ai"] and (1 if x["ai"] > 0 else -1) not in side for x in o["h"].values()):
                    bad(s + ".outlook.ai", "과거 성적이 통과한 지표가 " + ("없으므로 0이어야 함" if not side else "가리키는 방향과 같아야 함"))
            v = f["invest"]
            if v["env"] not in ("good", "mid", "caution"):
                bad(s + ".invest.env", "good/mid/caution 중 하나")
            text(s + ".invest.summary", v["summary"], 20, 320)
            texts(s + ".invest.pros", v["pros"], 2, 4)
            texts(s + ".invest.risks", v["risks"], 2, 4)
            texts(s + ".invest.watch", v["watch"], 1, 4)
        if a.get("made", "") >= LONG_FROM or any("long" in f for f in a["funds"].values()):
            long_check(a, m, fundamentals(), bad, text)
    except (KeyError, TypeError, AttributeError) as e:
        bad("형식", repr(e))
    return err


if __name__ == "__main__":
    p = Path(sys.argv[1])
    a, m = (json.loads(x.read_text("utf-8")) for x in (p, ROOT / "data" / "metrics.json"))
    t = N.load()
    try:
        p.write_text(json.dumps(N.fill(a, m, t, N.upto(t, a["date"])), ensure_ascii=False, indent=1), "utf-8")  # 기사 조정과 최종 확률을 계산해 넣는다
    except (KeyError, TypeError, ValueError, AttributeError) as e:
        print("기사 조정을 계산하지 못함:", repr(e))
    e = check(a, m)
    if not e:
        for s, f in a["funds"].items():
            print(s, " ".join(f"{h}: {x['base']}{x['news']:+d}{x['ai']:+d}={x['up']}" for h, x in f["outlook"]["h"].items()))
    print("\n".join(e) if e else "통과")
    sys.exit(bool(e))

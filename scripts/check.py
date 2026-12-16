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
KINDS = ("시장 흐름", "금리·물가", "AI·반도체", "실적·투자", "지수·상품", "경기·고용", "기타")
ORDERS = re.compile(r"(매수|매도)\s*(하세요|하십시오|추천|권장)|사세요|파세요|반드시 오|무조건|확실히 (오|내)")
PRICE = re.compile(r"\$\s*\d|\d[\d,.]*\s*달러(?!\s*(규모|어치))")


def check(a, m):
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
        view = a["market"].get("view")
        if view is not None:
            if set(view) != {"issue", "trend"}:
                bad("market.view", "issue와 trend가 모두 있어야 함")
            for k, v in view.items():
                text("market.view." + k, v, 60, 500)
        news = a["market"]["news"]
        if not 6 <= len(news) <= 12:
            bad("market.news", "6~12개여야 함")
        if len({x["u"] for x in news}) < 5:
            bad("market.news", "서로 다른 기사 주소가 5개 이상이어야 함")
        if not {"plus", "minus"} <= {x["e"] for x in news}:
            bad("market.news", "좋은 쪽과 나쁜 쪽 기사가 모두 있어야 함")
        for i, x in enumerate(news):
            text(f"news[{i}].t", x["t"], 10, 260, False)
            text(f"news[{i}].w", x["w"], 8, 220)
            if not re.match(r"^https://[^\s]+$", x["u"]) or not x["s"]:
                bad(f"news[{i}]", "출처 이름과 https 주소 필요")
            if x["e"] not in ("plus", "minus", "mixed") or x["k"] not in KINDS:
                bad(f"news[{i}]", "e 또는 k 값 오류")
            if type(x["z"]) is not int or not 0 <= x["z"] <= 3 or x["r"] not in N.REACH:
                bad(f"news[{i}]", "z는 0~3, r은 short/mid/long")
            elif x["k"] == "시장 흐름" and x["z"] > 1:
                bad(f"news[{i}].z", "시장 흐름 기사는 이미 주가에 들어 있으므로 0~1만 가능")
            elif x["e"] == "mixed" and x["z"]:
                bad(f"news[{i}].z", "엇갈림이면 0이어야 함")
            if not re.match(r"^\d{4}-\d\d-\d\d$", x["d"]) or x["d"] > a["made"][:10]:
                bad(f"news[{i}].d", "기사 날짜가 필요하고 분석일보다 늦을 수 없음")
            if x["f"] != "all" and not set(x["f"].split(",")) <= set(ORDER):
                bad(f"news[{i}].f", "종목코드 오류")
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
            if set(o["h"]) != set(ROOM):
                bad(s + ".outlook.h", "기간은 " + ", ".join(ROOM) + "이어야 함")
            for h, room in ROOM.items():
                x, base = o["h"][h], round(g["outlook"][h]["up"] * 100)
                if x["base"] != base:
                    bad(f"{s}.outlook.{h}.base", f"지표의 과거 확률 {base}을 그대로 적을 것")
                if type(x["ai"]) is not int or abs(x["ai"]) > room:
                    bad(f"{s}.outlook.{h}.ai", f"기사 밖의 근거로 움직인 폭. 정수이고 ±{room} 안이어야 함")
                n, by = N.effect(news, s, h, a["made"])
                if x["news"] != n or x["by"] != by or x["up"] != max(1, min(99, base + n + x["ai"])):
                    bad(f"{s}.outlook.{h}", "기사 조정이 공식과 다름. check.py를 다시 실행할 것")
                for k in ("good", "mid", "bad"):
                    text(f"{s}.outlook.{h}.{k}", x[k], 8, 200)
            d = o["h"]["21"]["ai"]
            if (c["lean"] == "up" and d <= 0) or (c["lean"] == "down" and d >= 0) or (c["lean"] == "flat" and abs(d) > 1):
                bad(s + ".chart.lean", "1개월 ai 조정 방향과 맞아야 함 (up이면 +, down이면 -, flat이면 ±1 이내)")
            v = f["invest"]
            if v["env"] not in ("good", "mid", "caution"):
                bad(s + ".invest.env", "good/mid/caution 중 하나")
            text(s + ".invest.summary", v["summary"], 20, 320)
            texts(s + ".invest.pros", v["pros"], 2, 4)
            texts(s + ".invest.risks", v["risks"], 2, 4)
            texts(s + ".invest.watch", v["watch"], 1, 4)
    except (KeyError, TypeError, AttributeError) as e:
        bad("형식", repr(e))
    return err


if __name__ == "__main__":
    p = Path(sys.argv[1])
    a, m = (json.loads(x.read_text("utf-8")) for x in (p, ROOT / "data" / "metrics.json"))
    try:
        p.write_text(json.dumps(N.fill(a, m), ensure_ascii=False, indent=1), "utf-8")  # 기사 조정과 최종 확률을 계산해 넣는다
    except (KeyError, TypeError, ValueError, AttributeError) as e:
        print("기사 조정을 계산하지 못함:", repr(e))
    e = check(a, m)
    if not e:
        for s, f in a["funds"].items():
            print(s, " ".join(f"{h}: {x['base']}{x['news']:+d}{x['ai']:+d}={x['up']}" for h, x in f["outlook"]["h"].items()))
    print("\n".join(e) if e else "통과")
    sys.exit(bool(e))

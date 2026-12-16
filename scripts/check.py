# -*- coding: utf-8 -*-
"""AI 분석 파일이 형식과 원칙을 지켰는지 검사한다. 사용: python3 scripts/check.py analysis/2026-01-02.json"""
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ORDER = ["QQQ", "QLD", "TQQQ", "SPY", "AIQ"]
ROOM = {"21": 10, "126": 12, "252": 12, "378": 12, "504": 10}  # 과거 확률에서 벗어날 수 있는 폭(%p)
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
        news = a["market"]["news"]
        if not 6 <= len(news) <= 12:
            bad("market.news", "6~12개여야 함")
        if len({x["u"] for x in news}) < 5:
            bad("market.news", "서로 다른 기사 주소가 5개 이상이어야 함")
        for i, x in enumerate(a["market"]["news"]):
            text(f"news[{i}].t", x["t"], 10, 260, False)
            text(f"news[{i}].w", x["w"], 8, 220)
            if not re.match(r"^https://[^\s]+$", x["u"]) or not x["s"]:
                bad(f"news[{i}]", "출처 이름과 https 주소 필요")
            if x["e"] not in ("plus", "minus", "mixed") or x["k"] not in KINDS:
                bad(f"news[{i}]", "e 또는 k 값 오류")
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
                if not isinstance(x["up"], int) or abs(x["up"] - base) > room:
                    bad(f"{s}.outlook.{h}.up", f"정수이고 과거 확률 {base}에서 ±{room} 안이어야 함")
                src = x["src"]
                if not 1 <= len(src) <= 3 or any(not isinstance(j, int) or not 0 <= j < len(news) for j in src):
                    bad(f"{s}.outlook.{h}.src", "market.news의 번호(0부터) 1~3개여야 함")
                elif any(news[j]["f"] != "all" and s not in news[j]["f"].split(",") for j in src):
                    bad(f"{s}.outlook.{h}.src", "이 종목과 관련 없는 기사를 연결함")
                for k in ("good", "mid", "bad"):
                    text(f"{s}.outlook.{h}.{k}", x[k], 8, 200)
            d = o["h"]["21"]["up"] - o["h"]["21"]["base"]
            if (c["lean"] == "up" and d <= 0) or (c["lean"] == "down" and d >= 0) or (c["lean"] == "flat" and abs(d) > 2):
                bad(s + ".chart.lean", "1개월 확률 조정 방향과 맞아야 함 (up이면 +, down이면 -, flat이면 ±2 이내)")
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
    e = check(json.loads(p.read_text("utf-8")), json.loads((ROOT / "data" / "metrics.json").read_text("utf-8")))
    print("\n".join(e) if e else "통과")
    sys.exit(bool(e))

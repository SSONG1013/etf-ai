# -*- coding: utf-8 -*-
"""새벽 보충과 휴장일 뉴스: 최신 마감 분석에 새 기사를 넣어 기사 조정만 다시 계산한다. 사용: python3 scripts/dawn.py 초안.json
장이 닫혀 있으면(휴장일, 평일 저녁) 다음 장이 어떻게 열릴지도 계산한다.
계산값과 차트 조정은 마감 분석 그대로다. 검사를 통과하면 analysis/dawn.json 을 쓴다. 마감 분석과 성적표는 건드리지 않는다."""
import copy
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

import gap
import market_day
import news as N
from check import ORDER, ORDERS, PRICE, check

ROOT = Path(__file__).resolve().parent.parent


def build(draft, latest, metrics, live, now):
    """(보충 자료, 오류 목록)"""
    err = []
    day = market_day.status(now)
    if latest["date"] != day["last"]:
        return None, [f"마지막 마감({day['last']}) 분석이 아직 없음. 마감 분석을 먼저 써야 함"]
    closed = not day["open"]
    fresh = bool(live.get("open")) and live.get("last") == day["last"] and (now - datetime.strptime(live["made"], "%Y-%m-%dT%H:%MZ").replace(tzinfo=timezone.utc)).total_seconds() <= 5400
    if not closed and not fresh:
        return None, ["장중 자료(data/live.json)가 없거나 오래됨"]
    made = now.strftime("%Y-%m-%dT%H:%MZ")
    a = copy.deepcopy(latest)
    a["made"], a["market"] = made, {k: draft[k] for k in ("summary", "view", "news") if k in draft}
    err += check(N.fill(a, metrics), metrics)
    if set(draft["note"]) != set(ORDER):
        err.append("note: 다섯 종목이 모두 있어야 함")
    for s, v in draft["note"].items():
        if not isinstance(v, str) or not 10 <= len(v) <= 200 or ORDERS.search(v) or PRICE.search(v):
            err.append(f"note.{s}: 10~200자, 매매 지시와 달러 가격 금지")
    old = latest["funds"]
    up = {s: {h: {"news": x["news"], "by": x["by"], "up": x["up"], "prev": old[s]["outlook"]["h"][h]["up"]} for h, x in f["outlook"]["h"].items()}
          for s, f in a["funds"].items()}
    out = {"date": latest["date"], "made": made, "model": draft["model"], "summary": draft["summary"], "note": draft["note"], "closed": closed, "news": a["market"]["news"], "up": up}
    if "view" in draft:
        out["view"] = draft["view"]
    if fresh:
        out.update(at=live["at"], move=live["move"])
    if not closed:
        return {**out, "at": live["at"], "move": live["move"]}, err
    for i, x in enumerate(draft["news"]):
        if type(x.get("after")) is not bool or (x["after"] and x["d"] < latest["date"]):
            err.append(f"news[{i}].after: 마지막 마감 뒤에 나왔으면 true, 아니면 false")
    return {**out, "next": day["next"], "opens": day["opens"], "break": day["break"], "open": {s: gap.predict(metrics["funds"][s]["gap" if day["break"] else "gap1"], draft["news"], s, made) for s in ORDER}}, err


if __name__ == "__main__":
    read = lambda p: json.loads((ROOT / p).read_text("utf-8"))
    d, err = build(json.loads(Path(sys.argv[1]).read_text("utf-8")), read("analysis/latest.json"), read("data/metrics.json"), read("data/live.json"), datetime.now(timezone.utc))
    if d:
        for s in ORDER:
            o = d.get("open", {}).get(s)
            print(s, f"장중 {d['move'][s]:+.2%}" if not o else f"위로 열릴 확률 {o['base']}{o['news']:+d}={o['up']}% 폭 {o['p10']:+.1%}~{o['p90']:+.1%} 중간 {o['p50']:+.1%} |",
                  " ".join(f"{h}: {x['prev']}->{x['up']}" for h, x in d["up"][s].items()))
    if err:
        sys.exit("\n".join(err))
    (ROOT / "analysis" / "dawn.json").write_text(json.dumps(d, ensure_ascii=False, indent=1), "utf-8")
    if d["closed"]:  # 채점용 기록. 같은 휴장 기간에는 개장 전 마지막 예측만 남는다
        (ROOT / "analysis" / "open").mkdir(exist_ok=True)
        (ROOT / "analysis" / "open" / (d["next"] + ".json")).write_text(json.dumps({"date": d["date"], "next": d["next"], "made": d["made"], "funds": d["open"]}, indent=1), "utf-8")
    print("통과")

# -*- coding: utf-8 -*-
"""새벽 보충: 최신 마감 분석에 밤사이 기사를 넣어 기사 조정만 다시 계산한다. 사용: python3 scripts/dawn.py 초안.json
계산값과 차트 조정은 마감 분석 그대로다. 검사를 통과하면 analysis/dawn.json 을 쓴다. 마감 분석과 성적표는 건드리지 않는다."""
import copy
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

import news as N
from check import ORDER, ORDERS, PRICE, check

ROOT = Path(__file__).resolve().parent.parent


def build(draft, latest, metrics, live, now):
    """(보충 자료, 오류 목록)"""
    err = []
    if not live.get("open") or (now - datetime.strptime(live["made"], "%Y-%m-%dT%H:%MZ").replace(tzinfo=timezone.utc)).total_seconds() > 5400:
        return None, ["장중 자료가 없거나 오래됨 (휴장일이면 보충을 만들지 않는다)"]
    made = now.strftime("%Y-%m-%dT%H:%MZ")
    a = copy.deepcopy(latest)
    a["made"], a["market"] = made, {"summary": draft["summary"], "news": draft["news"]}
    err += check(N.fill(a, metrics), metrics)
    if set(draft["note"]) != set(ORDER):
        err.append("note: 다섯 종목이 모두 있어야 함")
    for s, v in draft["note"].items():
        if not isinstance(v, str) or not 10 <= len(v) <= 200 or ORDERS.search(v) or PRICE.search(v):
            err.append(f"note.{s}: 10~200자, 매매 지시와 달러 가격 금지")
    old = latest["funds"]
    up = {s: {h: {"news": x["news"], "by": x["by"], "up": x["up"], "prev": old[s]["outlook"]["h"][h]["up"]} for h, x in f["outlook"]["h"].items()}
          for s, f in a["funds"].items()}
    return {"date": latest["date"], "made": made, "model": draft["model"], "summary": draft["summary"], "note": draft["note"],
            "at": live["at"], "move": live["move"], "news": a["market"]["news"], "up": up}, err


if __name__ == "__main__":
    read = lambda p: json.loads((ROOT / p).read_text("utf-8"))
    d, err = build(json.loads(Path(sys.argv[1]).read_text("utf-8")), read("analysis/latest.json"), read("data/metrics.json"), read("data/live.json"), datetime.now(timezone.utc))
    if d:
        for s in ORDER:
            print(s, f"{d['move'][s]:+.2%}", " ".join(f"{h}: {x['prev']}->{x['up']}" for h, x in d["up"][s].items()))
    if err:
        sys.exit("\n".join(err))
    (ROOT / "analysis" / "dawn.json").write_text(json.dumps(d, ensure_ascii=False, indent=1), "utf-8")
    print("통과")

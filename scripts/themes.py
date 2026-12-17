# -*- coding: utf-8 -*-
"""산업 테마 뉴스: 새 기사를 검사해 analysis/themes.json에 더한다. 사용: python3 scripts/themes.py 초안.json
이미 실린 기사는 고치거나 지우지 않는다. 여기 실린 기사가 전망의 확률을 움직인다."""
import json
import re
import sys
from datetime import date, datetime, timezone
from pathlib import Path

import market_day
import news as N
from check import ORDERS, PRICE

FILE = Path(__file__).resolve().parent.parent / "analysis" / "themes.json"
SINCE, MOST = "2026-10-01", 15
TEXT = {"t": (10, 70), "x": (15, 260), "w": (15, 220), "c": (5, 120), "g": (8, 120), "s": (2, 40)}


def merge(draft, old, now, last):
    """(새 자료, 오류 목록, 더한 기사 수)"""
    err, ids = [], [t["id"] for t in old["themes"]]
    have = {(x["u"], x["t"]) for x in old["news"]}
    news = draft.get("news", [])
    if len(news) > MOST:
        err.append(f"news: 한 번에 {MOST}개까지")

    def text(w, v, lo, hi):
        if not isinstance(v, str) or not lo <= len(v) <= hi:
            err.append(f"{w}: {lo}~{hi}자 글이어야 함 (지금 {len(v) if isinstance(v, str) else '없음'})")
        elif ORDERS.search(v) or PRICE.search(v):
            err.append(f"{w}: 매매 지시, 단정 표현, 주가(달러)는 금지")

    for i, x in enumerate(news):
        for k, (lo, hi) in TEXT.items():
            text(f"news[{i}].{k}", x.get(k), lo, hi)
        if x.get("h") not in ids + ["market"]:
            err.append(f"news[{i}].h: {', '.join(ids)}, market 중 하나")
        if type(x.get("z")) is not int or abs(x["z"]) > 3:
            err.append(f"news[{i}].z: -3~3 정수")
        if x.get("r") not in N.REACH:
            err.append(f"news[{i}].r: short, mid, long 중 하나")
        if type(x.get("after")) is not bool or (x["after"] and str(x.get("d")) < last):
            err.append(f"news[{i}].after: 마지막 정규장 마감({last}) 뒤에 나왔으면 true, 아니거나 모르면 false")
        try:
            if not SINCE <= date.fromisoformat(x["d"]).isoformat() <= now.date().isoformat():
                err.append(f"news[{i}].d: {SINCE}부터 오늘까지")
        except (KeyError, TypeError, ValueError):
            err.append(f"news[{i}].d: 2026-12-17 같은 날짜")
        if not re.match(r"^https://[^\s]+$", str(x.get("u"))):
            err.append(f"news[{i}].u: https 주소")
        if (x.get("u"), x.get("t")) in have:
            err.append(f"news[{i}]: 이미 실린 기사")
        have.add((x.get("u"), x.get("t")))
    new = json.loads(json.dumps(old))
    for k, v in draft.get("sum", {}).items():
        text("sum." + k, v, 20, 260)
        if k not in ids:
            err.append(f"sum.{k}: 없는 테마")
        else:
            new["themes"][ids.index(k)]["sum"] = v
    keep, top = ("h", "d", "z", "r", "t", "x", "w", "c", "g", "s", "u"), max((x["id"] for x in old["news"]), default=0)
    add = [{"id": top + i + 1, **{k: x.get(k) for k in keep}, **({"a": last} if x.get("after") else {})} for i, x in enumerate(news)]
    new["news"] = sorted(add + old["news"], key=lambda x: str(x["d"]), reverse=True)
    new["made"] = now.strftime("%Y-%m-%dT%H:%MZ")
    return new, err, len(news)


if __name__ == "__main__":
    now = datetime.now(timezone.utc)
    new, err, n = merge(json.loads(Path(sys.argv[1]).read_text("utf-8")), json.loads(FILE.read_text("utf-8")), now, market_day.status(now)["last"])
    if err:
        sys.exit("\n".join(err))
    FILE.write_text(json.dumps(new, ensure_ascii=False, indent=1), "utf-8")
    print(f"통과: 새 기사 {n}개, 모두 {len(new['news'])}개")

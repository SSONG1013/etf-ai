# -*- coding: utf-8 -*-
"""미국 정규장 달력. 실행하면 지금 해야 할 일을 알려준다. 휴장일 출처: NYSE Holidays & Trading Hours"""
import json
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
UNTIL = "2028-12-31"
OFF = set("""2026-12-25
2027-01-01 2027-01-18 2027-02-15 2027-03-26 2027-05-31 2027-06-18 2027-07-05 2027-09-06 2027-11-25 2027-12-24
2028-01-17 2028-02-21 2028-04-14 2028-05-29 2028-06-19 2028-07-04 2028-09-04 2028-11-23 2028-12-25""".split())


def utc(d, hm):
    """미국 동부시간을 UTC로. 서머타임은 3월 둘째 일요일부터 11월 첫째 일요일까지."""
    sun = lambda m, n: date(d.year, m, 1) + timedelta(days=(6 - date(d.year, m, 1).weekday()) % 7 + 7 * (n - 1))
    return datetime(d.year, d.month, d.day, *hm, tzinfo=timezone.utc) + timedelta(hours=4 if sun(3, 2) <= d < sun(11, 1) else 5)


def trades(d):
    return d.weekday() < 5 and d.isoformat() not in OFF


def status(now):
    d = (now - timedelta(hours=5)).date()
    last = nxt = d
    while not trades(last) or utc(last, (16, 0)) > now:
        last -= timedelta(days=1)
    while not trades(nxt) or utc(nxt, (16, 0)) <= now:
        nxt += timedelta(days=1)
    o = utc(nxt, (9, 30))
    return {"last": last.isoformat(), "next": nxt.isoformat(), "opens": o.strftime("%Y-%m-%dT%H:%MZ"), "open": o <= now, "break": (nxt - last).days >= 2}


if __name__ == "__main__":
    s = status(datetime.now(timezone.utc))
    read = lambda p: json.loads((ROOT / p).read_text("utf-8"))["date"]
    s["latest"], s["metrics"] = read("analysis/latest.json"), read("data/metrics.json")
    if s["latest"] < s["last"]:
        s["do"] = "full" if s["metrics"] == s["last"] else "wait"
    else:
        s["do"] = "live" if s["open"] else "closed" if s["break"] else "none"
    s["hours"] = round((datetime.strptime(s["opens"], "%Y-%m-%dT%H:%MZ").replace(tzinfo=timezone.utc) - datetime.now(timezone.utc)).total_seconds() / 3600, 1)  # 개장까지 남은 시간
    print(json.dumps(s, ensure_ascii=False))

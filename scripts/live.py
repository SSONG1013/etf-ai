# -*- coding: utf-8 -*-
"""장중 움직임을 직전 마감 대비 %로만 data/live.json 에 적는다(가격은 적지 않는다)."""
import json
import os
import sys
from datetime import datetime, timedelta, timezone

from metrics import ORDER, ROOT, get


def build(rows, now):
    out, at = {}, None
    for r in rows:
        s, last, prev = r["ticker"].upper(), r.get("tngoLast") or r.get("last"), r.get("prevClose")
        t = datetime.fromisoformat(r["timestamp"][:19] + r["timestamp"][-6:] if r["timestamp"][-3] == ":" else r["timestamp"][:19] + "+00:00").astimezone(timezone.utc)
        if s in ORDER and last and prev and now - t < timedelta(hours=1):
            out[s], at = round(last / prev - 1, 5), max(at or t, t)
    return {"made": now.strftime("%Y-%m-%dT%H:%MZ"), "at": at.strftime("%Y-%m-%dT%H:%MZ") if at else None,
            "open": len(out) == len(ORDER), "move": {s: out[s] for s in ORDER if s in out}}


if __name__ == "__main__":
    token = os.environ.get("TIINGO_TOKEN", "").strip()
    if not token:
        sys.exit("TIINGO_TOKEN 비밀값이 없습니다.")
    rows = get("https://api.tiingo.com/iex/?tickers=" + ",".join(ORDER).lower(), {"Authorization": "Token " + token, "Content-Type": "application/json"})
    d = build(rows, datetime.now(timezone.utc))
    (ROOT / "data" / "live.json").write_text(json.dumps(d, indent=1), "utf-8")
    print(d)

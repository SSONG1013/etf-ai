import os, csv, io, urllib.request
from metrics import get
tk = os.environ["TIINGO_TOKEN"].strip(); H = {"Authorization": "Token " + tk}
for s in ("VFINX", "RYOCX", "QQQ", "SPY", "FXAIX", "SWPPX"):
    try:
        r = get(f"https://api.tiingo.com/tiingo/daily/{s}/prices?startDate=1970-01-01", H)
        a = [x["adjClose"] for x in r]
        big = [(r[i]["date"][:10], round(a[i] / a[i - 1] - 1, 3)) for i in range(1, len(a)) if a[i - 1] and abs(a[i] / a[i - 1] - 1) > .11]
        print("TIINGO", s, len(r), r[0]["date"][:10], r[-1]["date"][:10], "zero", sum(not x for x in a), "flat", sum(x == y for x, y in zip(a, a[1:])), "big", big[:12])
    except Exception as e: print("TIINGO", s, repr(e)[:200])
for u in ("https://fred.stlouisfed.org/graph/fredgraph.csv?id=NASDAQ100&cosd=1985-01-01", "https://fred.stlouisfed.org/graph/fredgraph.csv?id=NASDAQCOM&cosd=1971-01-01", "https://stooq.com/q/d/l/?s=^spx&i=d&d1=19500101&d2=19600101", "https://stooq.com/q/d/l/?s=^ndx&i=d&d1=19850101&d2=19900101"):
    try:
        t = urllib.request.urlopen(urllib.request.Request(u, headers={"User-Agent": "Mozilla/5.0 etf-ai"}), timeout=60).read().decode()
        l = t.strip().splitlines(); print("CSV", u[:60], len(l), l[:3], l[-1])
    except Exception as e: print("CSV", u[:60], repr(e)[:200])

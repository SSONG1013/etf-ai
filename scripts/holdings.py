# -*- coding: utf-8 -*-
"""운용사가 매일 올리는 보유 종목 파일로 data/holdings.json 의 상위 종목과 비중을 갱신한다.

- QQQ: Invesco, SPY: State Street(SSGA), AIQ: Global X. QLD·TQQQ는 QQQ와 같은 지수라 따로 받지 않는다.
- 받지 못하거나 검사(상위 비중 합, 종목 수)를 통과하지 못하면 그 ETF는 이전 값을 그대로 둔다.
- 회사 번호(cik)와 이름(names, entity)은 지운 종목도 남겨 둔다. 새 종목의 한국어 이름은 영어 이름을 그대로 쓴다.
"""
import csv
import io
import json
import re
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FILE = ROOT / "data" / "holdings.json"
TOP = 13
MERGE = {"GOOG": "GOOGL", "BRK/B": "BRK.B", "BRK-B": "BRK.B", "BRKB": "BRK.B"}
UA = {"User-Agent": "Mozilla/5.0 (etf-ai; github.com/SSONG1013/etf-ai)"}


def fetch(url):
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=60) as r:
        return r.read()


def table(rows):
    """표에서 종목과 비중 열을 찾아 [(종목, 비중 소수, 이름)]"""
    for i, r in enumerate(rows):
        low = [str(c or "").strip().lower() for c in r]
        tk = next((j for j, c in enumerate(low) if c in ("ticker", "holding ticker", "symbol", "ticker symbol")), None)
        wt = next((j for j, c in enumerate(low) if "weight" in c or c in ("% of net assets", "% net assets", "percent of fund")), None)
        nm = next((j for j, c in enumerate(low) if c in ("name", "security name", "holding name", "description")), None)
        if tk is None or wt is None:
            continue
        out = []
        for r2 in rows[i + 1:]:
            if len(r2) <= max(tk, wt):
                continue
            t = str(r2[tk] or "").strip().upper()
            try:
                w = float(str(r2[wt]).replace("%", "").replace(",", "").strip())
            except ValueError:
                continue
            if t and re.match(r"^[A-Z][A-Z0-9./-]{0,7}$", t):
                out.append((MERGE.get(t, t), w, str(r2[nm]).strip() if nm is not None else t))
        if out:
            if sum(w for _, w, _ in out) > 5:  # 백분율로 적힌 표
                out = [(t, w / 100, n) for t, w, n in out]
            return out
    return []


def invesco():
    b = fetch("https://www.invesco.com/us/financial-products/etfs/holdings/main/holdings/0?audienceType=Investor&action=download&ticker=QQQ")
    rows = table(list(csv.reader(io.StringIO(b.decode("utf-8-sig", "replace")))))
    if not rows:
        print("Invesco 파일 앞부분:", b[:300].decode("utf-8", "replace").replace("\n", " | "))
    return rows


def ssga():
    import openpyxl
    b = fetch("https://www.ssga.com/us/en/intermediary/library-content/products/fund-data/etfs/us/holdings-daily-us-en-spy.xlsx")
    ws = openpyxl.load_workbook(io.BytesIO(b), read_only=True, data_only=True).active
    return table([list(r) for r in ws.iter_rows(values_only=True)])


def globalx():
    now = datetime.now(timezone.utc)
    for k in range(8):  # 휴일에는 파일이 없어 며칠 앞까지 찾아본다
        d = (now - timedelta(days=k)).strftime("%Y%m%d")
        try:
            b = fetch(f"https://assets.globalxetfs.com/funds/holdings/aiq_full-holdings_{d}.csv")
        except OSError:
            continue
        rows = table(list(csv.reader(io.StringIO(b.decode("utf-8-sig", "replace")))))
        if rows:
            return rows
    return []


def top(rows):
    agg, names = {}, {}
    for t, w, n in rows:
        agg[t] = agg.get(t, 0) + w
        names.setdefault(t, n)
    best = sorted(agg.items(), key=lambda x: -x[1])[:TOP]
    return [[t, round(w, 4)] for t, w in best], names


def ok(rows):
    """상위 종목 비중 합이 15~90%이고 종목이 10개 이상이면 믿는다"""
    s = sum(w for _, w in rows)
    return len(rows) >= 10 and .15 <= s <= .9, s


def main():
    h = json.loads(FILE.read_text("utf-8"))
    today = datetime.now(timezone.utc).date().isoformat()
    h.setdefault("from", {})
    for etf, f, src in (("QQQ", invesco, "Invesco"), ("SPY", ssga, "State Street"), ("AIQ", globalx, "Global X")):
        try:
            rows, names = top(f())
        except Exception as e:
            print(etf, "받기 실패, 이전 값 유지:", repr(e)[:120])
            continue
        good, s = ok(rows)
        if not good:
            print(etf, f"검사 실패(종목 {len(rows)}개, 비중 합 {s:.0%}), 이전 값 유지")
            continue
        h["funds"][etf], h["asof"][etf], h["from"][etf] = rows, today, src
        for t, _ in rows:
            h["names"].setdefault(t, names.get(t, t))
        print(etf, "갱신:", ", ".join(f"{t} {w:.1%}" for t, w in rows[:5]), f"… 상위 {len(rows)}개 {s:.0%}")
    h["source"] = "운용사(Invesco, State Street, Global X)가 매일 공개하는 보유 종목 파일. 받지 못한 날은 이전 값을 쓴다"
    FILE.write_text(json.dumps(h, ensure_ascii=False, indent=1), "utf-8")


if __name__ == "__main__":
    main()

# -*- coding: utf-8 -*-
"""ETF 주요 종목의 재무제표를 SEC EDGAR에서 받아 data/fundamentals.json 을 만든다.

- 자료: SEC EDGAR XBRL companyfacts. 회사가 직접 낸 10-Q·10-K 숫자다. GitHub Actions에서 실행한다.
- 종목과 비중: data/holdings.json
- 가격(달러)은 남기지 않는다. 성장률·이익률·비율만 남긴다. AI는 이 파일에 있는 숫자만 글에 쓴다.
- 신뢰도 검사(회사마다 check): 누적 값 대조, 자료 신선도, 이상치, 분기 수. 결과에 맞춰 기준을 바꾸지 않는다.
사용: SEC_UA="이름 연락처" python3 scripts/fundamentals.py
"""
import gzip
import json
import os
import re
import zlib
import time
import urllib.request
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
# SEC는 연락처(메일)가 든 User-Agent를 요구한다. 저장소 비밀값 SEC_UA("이름 메일주소")가 없으면 저장소 주인의 GitHub 주소를 쓴다
OWNER = os.environ.get("GITHUB_REPOSITORY_OWNER", "SSONG1013")
UA = os.environ.get("SEC_UA") or f"etf-ai {OWNER}@users.noreply.github.com"

# 같은 항목이라도 회사와 연도마다 쓰는 태그가 달라, 기간마다 앞의 태그부터 찾아 합친다
TAGS = {
    "rev": ["RevenueFromContractWithCustomerExcludingAssessedTax", "Revenues", "SalesRevenueNet",
            "RevenueFromContractWithCustomerIncludingAssessedTax"],
    "gross": ["GrossProfit"],
    "op": ["OperatingIncomeLoss"],
    "net": ["NetIncomeLoss", "ProfitLoss"],
    "rnd": ["ResearchAndDevelopmentExpense", "ResearchAndDevelopmentExpenseExcludingAcquiredInProcessCost"],
    "ocf": ["NetCashProvidedByUsedInOperatingActivities"],
    "capex": ["PaymentsToAcquirePropertyPlantAndEquipment", "PaymentsToAcquireProductiveAssets"],
    "sbc": ["ShareBasedCompensation", "AllocatedShareBasedCompensationExpense"],
}
STOCK = {
    "cash": ["CashAndCashEquivalentsAtCarryingValue", "CashCashEquivalentsRestrictedCashAndRestrictedCashEquivalents"],
    "debt": ["LongTermDebt", "LongTermDebtNoncurrent"],
    "equity": ["StockholdersEquity", "StockholdersEquityIncludingPortionAttributableToNoncontrollingInterest"],
}
FORMS = ("10-Q", "10-K", "10-Q/A", "10-K/A")
QMIN, QMAX = 75, 120  # 한 분기의 길이(일). 12주(84일)부터 16주(112일) 분기까지
STALE = 135  # 마지막 분기가 이만큼(일) 지났으면 '오래됨'
ODD = (-.8, 5.0)  # 1년 전 대비 분기 매출 변화가 이 밖이면 '이상치 확인'
# SEC 목록의 표기가 다른 종목
ALIAS = {"BRK.B": "BRK-B"}
# 은행·보험은 예금과 보험료가 현금흐름에 섞여 '남는 현금'과 설비 투자 비율이 뜻이 없다
# 금융회사는 매출을 '이자비용을 뺀 순수익'으로, 영업이익 대신 세전 이익으로 적는다
FIN_TAGS = {"rev": ["RevenuesNetOfInterestExpense", "Revenues", "RevenuesNetOfInterestExpenseAndProvisionForCreditLosses"],
            "op": ["IncomeLossFromContinuingOperationsBeforeIncomeTaxesExtraordinaryItemsNoncontrollingInterest",
                   "IncomeLossFromContinuingOperationsBeforeIncomeTaxesMinorityInterestAndIncomeLossFromEquityMethodInvestments"]}
FINANCE = {"JPM", "BRK.B", "BAC", "WFC", "GS", "MS", "C", "SCHW", "BLK", "AXP", "PGR", "CB"}


def get(url, headers=None):
    sec = "sec.gov" in url  # SEC는 압축 요청과 연락처가 든 User-Agent를 기대한다
    h = {"User-Agent": UA, "Accept-Encoding": "gzip, deflate" if sec else "identity", **(headers or {})}
    if sec:
        h["Host"] = url.split("/")[2]
    req = urllib.request.Request(url, headers=h)
    with urllib.request.urlopen(req, timeout=60) as r:
        b = r.read()
        if r.headers.get("Content-Encoding") == "gzip":
            b = gzip.decompress(b)
        elif r.headers.get("Content-Encoding") == "deflate":
            b = zlib.decompress(b)
        return json.loads(b)


def days(a, b):
    return (date.fromisoformat(b) - date.fromisoformat(a)).days


def periods(facts, names):
    """{(시작, 끝): {"val", "filed", "accn", "form"}}. 같은 기간은 앞의 태그, 그중 가장 나중에 낸 값"""
    out = {}
    for n in names:
        rows = facts.get("us-gaap", {}).get(n, {}).get("units", {}).get("USD") or []
        best = {}
        for r in rows:
            if r.get("form") not in FORMS or "start" not in r:
                continue
            k = (r["start"], r["end"])
            if k not in best or r["filed"] > best[k]["filed"]:
                best[k] = r
        for k, r in best.items():
            out.setdefault(k, r)
    return out


def quarters(facts, names):
    """([(분기 끝난 날, 값)], 검사 메모). 3개월 값이 없으면 누적 값(6·9·12개월)에서 앞 누적이나 앞 분기들을 빼서 만든다"""
    best, notes = periods(facts, names), []
    if not best:
        return [], notes
    span = {k: days(*k) for k in best}
    q = {k[1]: (best[k]["val"], k[0]) for k in best if QMIN <= span[k] <= QMAX}
    made = set()
    for k in sorted(best, key=lambda k: span[k]):
        if span[k] < 150:
            continue
        if k[1] in q:  # 이미 3개월 값이 있으면 누적 값과 맞는지 대조한다
            three = [(e, v) for e, (v, s) in q.items() if s >= k[0] and e <= k[1]]
            n = round(span[k] / 91)
            if len(three) == n:
                tot = sum(v for _, v in three)
                if best[k]["val"] and abs(tot / best[k]["val"] - 1) > .01:
                    notes.append(f"{k[1]} 누적 값과 분기 합이 1% 넘게 다름")
            continue
        prev = [p for p in best if p[0] == k[0] and p[1] < k[1] and QMIN <= span[k] - span[p] <= QMAX]
        if prev:
            p = max(prev, key=lambda x: x[1])
            q[k[1]] = (best[k]["val"] - best[p]["val"], p[1])
            made.add(k[1])
            continue
        three = sorted((e, v) for e, (v, s) in q.items() if s >= k[0] and e < k[1])
        if len(three) == round(span[k] / 91) - 1:
            q[k[1]] = (best[k]["val"] - sum(v for _, v in three), three[-1][0])
            made.add(k[1])
    return sorted((e, v) for e, (v, _) in q.items()), notes


def point(facts, names):
    for n in names:
        rows = [r for r in facts.get("us-gaap", {}).get(n, {}).get("units", {}).get("USD") or [] if r.get("form") in FORMS]
        if rows:
            r = max(rows, key=lambda r: (r["end"], r["filed"]))
            return r["end"], r["val"]
    return None, None


def ttm(q, back=0):
    s = q[len(q) - 4 - back: len(q) - back] if len(q) >= 4 + back else []
    if len(s) < 4 or days(s[0][0], s[-1][0]) > 300:  # 빠진 분기가 있으면 계산하지 않는다
        return None
    return sum(v for _, v in s)


def err(e):
    """실패 까닭을 짧게. HTTP 오류면 응답 앞부분도 남긴다"""
    body = ""
    try:
        raw = e.read()
        if e.headers.get("Content-Encoding") == "gzip":
            raw = gzip.decompress(raw)
        txt = raw.decode("utf-8", "replace")
        m = re.search(r"<title>(.*?)</title>", txt, re.S | re.I)
        body = (m.group(1).strip() if m else txt[:160]).replace("\n", " ")
    except Exception:
        pass
    return (repr(e) + (" " + body if body else ""))[:220]


def ratio(a, b, n=4):
    return round(a / b, n) if a is not None and b not in (None, 0) else None


def latest_filing(facts):
    """가장 최근 10-Q·10-K의 접수 번호와 날짜(원문 링크용)"""
    best = None
    for n in TAGS["rev"]:
        for r in facts.get("us-gaap", {}).get(n, {}).get("units", {}).get("USD") or []:
            if r.get("form") in FORMS and (best is None or r["filed"] > best["filed"]):
                best = r
    return best


def fill(q, more):
    """비어 있는 분기만 다른 출처 값으로 채운다. 끝난 날이 5일 안이면 같은 분기로 본다. (채운 분기 수)"""
    n = 0
    for k, rows in more.items():
        have = q.get(k, [])
        add = [(e, v) for e, v in rows if not any(abs(days(e, h)) <= 5 for h, _ in have)]
        if add and have:
            q[k] = sorted(have + add)
            n += len(add) if k == "rev" else 0
    return n


def analyze(facts, cik, today, origin="SEC 공시", src=None, fin=False, extra=None):
    """SEC 형식 자료로 분석(SEC에서 직접 받았거나 Finnhub가 옮긴 공시). extra는 빈 분기를 채울 다른 출처의 분기 값"""
    q, notes = {}, []
    for k, v in TAGS.items():
        q[k], n = quarters(facts, FIN_TAGS.get(k, v) if fin else v)
        if k == "rev":
            notes += n
    if extra:
        n = fill(q, extra)
        if n:
            notes.append(f"공시에서 빠진 분기 {n}개를 Tiingo 값으로 채움")
    stock = {k: point(facts, v)[1] for k, v in STOCK.items()}
    f = latest_filing(facts)
    return build(q, stock, notes, today, origin,
                 src or f"https://www.sec.gov/cgi-bin/browse-edgar?action=getcompany&CIK={cik}&type=10-&dateb=&owner=include&count=40",
                 {"form": f["form"], "date": f["filed"], "accn": f.get("accn")} if f else None)


def finnhub(sym, token):
    """Finnhub가 옮겨 둔 10-Q·10-K 원문 숫자를 SEC companyfacts와 같은 모양으로 바꾼다.
    10-Q 값은 회계연도 첫날(startDate)부터의 누적이라, 누적끼리 빼서 분기 값을 만든다.
    기간을 잘못 붙이면 누적 값 대조와 Tiingo 대조에서 걸린다."""
    rows = []
    for freq in ("quarterly", "annual"):
        d = get(f"https://finnhub.io/api/v1/stock/financials-reported?symbol={sym.replace('.', '-')}&freq={freq}", {"X-Finnhub-Token": token})
        rows += d.get("data") or []
        time.sleep(1.1)  # 무료 요금제 분당 60번 아래로
    rows = [r for r in rows if r.get("form") in FORMS and r.get("endDate")]
    if os.environ.get("FH_DEBUG") == sym:  # 기간 붙이는 방식을 확인할 때만
        for r in sorted(rows, key=lambda r: r["endDate"])[-10:]:
            rv = [(x["concept"], x["value"]) for x in (r.get("report") or {}).get("ic", []) if "Revenue" in str(x.get("concept"))][:3]
            print("FH", r.get("form"), r.get("year"), r.get("quarter"), r.get("startDate"), r.get("endDate"), rv)
    if not rows:
        return None, None
    ends = lambda f: sorted({r["endDate"][:10] for r in rows if r["form"].startswith(f)})
    fy = ends("10-K")  # 회계연도 끝난 날들

    def fy_start(end):
        before = [e for e in fy if e < end]
        if before:
            return (date.fromisoformat(before[-1]) + timedelta(days=1)).isoformat()
        nxt = [e for e in fy if e >= end]  # 처음 해는 다음 연차 보고서에서 1년을 거꾸로 센다
        return (date.fromisoformat(nxt[0]) - timedelta(days=364)).isoformat() if nxt else None

    allends = sorted({r["endDate"][:10] for r in rows})

    def q_start(end):
        """분기의 첫날: 바로 앞 보고 기간이 끝난 다음 날(약 3개월 앞일 때만)"""
        before = [e for e in allends if e < end]
        if before and 80 <= days(before[-1], end) <= 100:
            return (date.fromisoformat(before[-1]) + timedelta(days=1)).isoformat()
        return (date.fromisoformat(end) - timedelta(days=90)).isoformat()

    facts, who = {"us-gaap": {}}, rows[0].get("symbol", sym)
    for r in rows:
        end, form, rep_ = r["endDate"][:10], r["form"], r.get("report") or {}
        for part, items in rep_.items():
            for x in items or []:
                c, v = str(x.get("concept", "")), x.get("value")
                if not c.startswith("us-gaap_") or not isinstance(v, (int, float)):
                    continue
                tag = c[8:]
                row = {"end": end, "val": v, "form": form, "filed": (r.get("filedDate") or end)[:10], "accn": r.get("accessNumber")}
                if part != "bs":  # Finnhub의 10-Q 값은 회계연도 첫날부터의 누적이고, 그 첫날이 startDate에 있다
                    st = (r.get("startDate") or "")[:10] or (fy_start(end) if (form.startswith("10-K") or part == "cf") else q_start(end))
                    if not st:
                        continue
                    row["start"] = st
                facts["us-gaap"].setdefault(tag, {"units": {"USD": []}})["units"]["USD"].append(row)
    return facts, who


# Tiingo 재무제표의 항목 이름. SEC를 받지 못할 때 쓰고, 둘 다 받으면 서로 대조한다
TCODE = {"rev": "revenue", "gross": "grossProfit", "op": "opinc", "net": "netinc", "rnd": "rnd", "ocf": "ncfo", "capex": "capex", "sbc": "sbcomp"}
TSTOCK = {"cash": "cashAndEq", "debt": "debt", "equity": "equity"}


def tiingo(sym, token):
    """({항목: [(분기 끝난 날, 값)]}, {시점 항목: 값}, 쓸 수 있던 항목 이름들)"""
    rows = get(f"https://api.tiingo.com/tiingo/fundamentals/{sym.replace('.', '-').lower()}/statements?startDate=2022-01-01",
               {"Authorization": "Token " + token})
    q, stock, codes = {k: {} for k in TCODE}, {}, set()
    for r in sorted(rows, key=lambda r: r["date"]):
        if not 1 <= int(r.get("quarter") or 0) <= 4:
            continue
        vals = {}
        for part in (r.get("statementData") or {}).values():
            for x in part or []:
                vals[x["dataCode"]] = x["value"]
        codes |= set(vals)
        for k, c in TCODE.items():
            if vals.get(c) is not None:
                q[k][r["date"][:10]] = abs(vals[c]) if k == "capex" else vals[c]
        for k, c in TSTOCK.items():
            if vals.get(c) is not None:
                stock[k] = vals[c]
    return {k: sorted(v.items()) for k, v in q.items()}, stock, codes


def build(q, stock, notes, today, origin, src, filed):
    """분기 자료로 성장·이익률·현금을 계산하고 자료를 검사한다. 출처와 관계없이 같은 계산"""
    rev = q["rev"]
    if len(rev) < 8:
        return {"ok": False, "check": {"grade": "fail", "notes": [f"분기 매출이 {len(rev)}개뿐이라 1년 전과 견줄 수 없음(새로 상장한 회사일 수 있음)"]}}
    t, t0 = {k: ttm(v) for k, v in q.items()}, {k: ttm(v, 4) for k, v in q.items()}
    if t["rev"] is None or t0["rev"] is None:
        return {"ok": False, "check": {"grade": "fail", "notes": ["최근 2년 중 빠진 분기가 있음"]}}
    last = rev[-1][0]
    yoy = []
    for e, v in rev[-4:]:
        old = [w for d, w in rev if 350 <= days(d, e) <= 380]
        yoy.append(round(v / old[0] - 1, 4) if old and old[0] else None)
    fcf = t["ocf"] - t["capex"] if t["ocf"] is not None and t["capex"] is not None else None
    cash, debt, eq = stock.get("cash"), stock.get("debt"), stock.get("equity")
    # 신뢰도 검사
    age = days(last, today)
    if age > STALE:
        notes.append(f"마지막 분기가 {age}일 전이라 오래됨")
    if any(y is not None and not ODD[0] <= y <= ODD[1] for y in yoy):
        notes.append("분기 매출 변화가 아주 커서 원문 확인이 필요함(인수·합병이나 회계 변경일 수 있음)")
    if any(v <= 0 for _, v in rev[-8:]):
        notes.append("0 이하인 분기 매출이 있음")
    missing = [k for k in ("op", "ocf", "capex") if t[k] is None]
    if missing:
        notes.append("일부 항목 없음: " + ", ".join(missing))
    grade = "ok" if not notes else "warn"
    if any("0 이하" in n for n in notes):
        grade = "fail"
    out = {
        "ok": grade != "fail", "asof": last, "quarters": len(rev),
        "growth": {"rev_ttm": round(t["rev"] / t0["rev"] - 1, 4), "rev_q": yoy,
                   "accel": None if None in yoy[-2:] else round(yoy[-1] - yoy[-2], 4)},
        "margin": {"gross": ratio(t["gross"], t["rev"]), "op": ratio(t["op"], t["rev"]), "net": ratio(t["net"], t["rev"]),
                   "op_prev": ratio(t0["op"], t0["rev"])},
        "cash": {"fcf_margin": ratio(fcf, t["rev"]), "capex_rev": ratio(t["capex"], t["rev"]),
                 "capex_growth": round(t["capex"] / t0["capex"] - 1, 4) if t["capex"] and t0["capex"] else None,
                 "sbc_rev": ratio(t["sbc"], t["rev"]), "rnd_rev": ratio(t["rnd"], t["rev"])},
        "safety": {"net_cash_rev": ratio((cash or 0) - (debt or 0), t["rev"]) if cash is not None else None,
                   "debt_equity": ratio(debt, eq)},
        "check": {"grade": grade, "notes": notes},
        "origin": origin, "src": src, "filed": filed, "ttm_rev": t["rev"],
    }
    out["flags"] = flags(out)
    return out


def flags(a):
    """앱이 보여 줄 간단한 판정. 기준은 미리 정해 두고 결과에 맞춰 바꾸지 않는다"""
    f, g, m, c = [], a["growth"], a["margin"], a["cash"]
    if g["accel"] is not None:
        f.append(["성장 빨라짐", "up"] if g["accel"] >= .03 else ["성장 느려짐", "down"] if g["accel"] <= -.03 else ["성장 속도 비슷", "flat"])
    if m["op"] is not None and m["op_prev"] is not None:
        d = m["op"] - m["op_prev"]
        f.append(["이익률 좋아짐", "up"] if d >= .02 else ["이익률 나빠짐", "down"] if d <= -.02 else ["이익률 비슷", "flat"])
    if c["capex_growth"] is not None and c["capex_growth"] >= .3:
        f.append(["설비 투자 크게 늘림", "flat"])
    if c["fcf_margin"] is not None and c["fcf_margin"] < 0:
        f.append(["번 돈보다 쓴 돈이 많음", "down"])
    return f


def keep(s, comp, prev, today):
    """오늘 받지 못했으면 열흘 안의 이전 계산 값을 쓴다. 좋은 자료를 실패로 덮어쓰지 않기 위해서다"""
    old = prev.get("companies", {}).get(s)
    if comp[s].get("ok") or not old or not old.get("ok") or not prev.get("made") or days(old.get("kept") or prev["made"][:10], today) > 10:
        return
    old = json.loads(json.dumps(old))
    if not old.get("kept"):
        old["kept"] = prev["made"][:10]
        old["check"]["notes"].append(f"오늘 받지 못해 {prev['made'][5:7].lstrip('0')}월 {prev['made'][8:10].lstrip('0')}일에 계산한 값을 씀")
        old["check"]["grade"] = "warn"
    comp[s] = old


def fin_fix(s, comp):
    a = comp.get(s, {})
    if s in FINANCE and a.get("ok") and not a.get("kept"):
        a["cash"] = {k: None for k in a["cash"]}
        a["flags"] = [f for f in a["flags"] if f[0] not in ("번 돈보다 쓴 돈이 많음", "설비 투자 크게 늘림")]
        notes = [n for n in a["check"]["notes"] if not (n.startswith("일부 항목 없음") and set(n.split(": ")[1].split(", ")) <= {"ocf", "capex"})]
        a["check"]["notes"] = notes + ["금융회사라 영업이익률 대신 세전 이익률을 쓰고, 남는 현금과 설비 투자 비율은 계산하지 않음"]
        if not notes and a["check"]["grade"] == "warn":
            a["check"]["grade"] = "ok"


def blend(funds, comp):
    """ETF별로 검사를 통과한 종목만 비중으로 평균 낸다. covered는 평균에 들어간 비중의 합"""
    out = {}
    for etf, rows in funds.items():
        have = [(s, w) for s, w in rows if comp.get(s, {}).get("ok")]
        tot = sum(w for _, w in rows)

        def avg(get):
            xs = [(get(comp[s]), w) for s, w in have if get(comp[s]) is not None]
            sw = sum(w for _, w in xs)
            return round(sum(v * w for v, w in xs) / sw, 4) if sw else None
        out[etf] = {"listed": round(tot, 4), "covered": round(sum(w for _, w in have), 4), "n": len(have), "of": len(rows),
                    "warn": [s for s, _ in have if comp[s]["check"]["grade"] == "warn"],
                    "rev_growth": avg(lambda a: a["growth"]["rev_ttm"]), "op_margin": avg(lambda a: a["margin"]["op"]),
                    "op_margin_prev": avg(lambda a: a["margin"]["op_prev"]), "fcf_margin": avg(lambda a: a["cash"]["fcf_margin"]),
                    "capex_growth": avg(lambda a: a["cash"]["capex_growth"])}
    return out


def main():
    hold = json.loads((ROOT / "data" / "holdings.json").read_text("utf-8"))
    today = datetime.now(timezone.utc).date().isoformat()
    cik = {k: str(v).zfill(10) for k, v in hold.get("cik", {}).items()}
    try:  # SEC 종목 목록으로 빠진 번호를 채운다. 받지 못하면 holdings.json의 번호만 쓴다
        for v in get("https://www.sec.gov/files/company_tickers.json").values():
            cik.setdefault(next((k for k, a in ALIAS.items() if a == v["ticker"]), v["ticker"]), str(v["cik_str"]).zfill(10))
    except Exception as e:
        print("SEC 종목 목록을 받지 못해 holdings.json의 번호를 씁니다:", repr(e)[:80])
    names = sorted({s for rows in hold["funds"].values() for s, _ in rows})
    comp, token, shown = {}, os.environ.get("TIINGO_TOKEN"), False
    prev_file = ROOT / "data" / "fundamentals.json"
    prev = json.loads(prev_file.read_text("utf-8")) if prev_file.exists() else {}
    skip = {k: v for k, v in prev.get("tiingo_skip", {}).items() if days(v, today) < 30}  # 무료 요금제가 주지 않는 종목은 30일 동안 묻지 않는다
    fh, fh_show, sec_off = os.environ.get("FINNHUB_TOKEN"), True, False
    for s in names:
        c = cik.get(s)
        if sec_off and c:
            comp[s] = {"ok": False, "check": {"grade": "fail", "notes": ["SEC 원문을 받지 못함(HTTP 403)"]}}
        elif not c:
            comp[s] = {"ok": False, "check": {"grade": "fail", "notes": ["SEC 목록에 없음(외국 회사나 아직 등록 전인 회사)"]}}
        else:
          try:
            doc = get(f"https://data.sec.gov/api/xbrl/companyfacts/CIK{c}.json")
            facts, who = doc["facts"], doc.get("entityName", "")
            want = hold.get("entity", {}).get(s)
            if want and want not in who.lower():  # 번호가 다른 회사를 가리키면 쓰지 않는다
                comp[s] = {"ok": False, "check": {"grade": "fail", "notes": [f"SEC 번호의 회사 이름({who})이 예상과 다름"]}}
            elif "us-gaap" not in facts:
                comp[s] = {"ok": False, "check": {"grade": "fail", "notes": ["미국 회계 기준(US GAAP) 자료가 없음. 외국 회사는 20-F로 다르게 보고함"]}}
            else:
                comp[s] = analyze(facts, c, today, fin=s in FINANCE)
                comp[s]["entity"] = who
          except Exception as e:  # 한 회사가 실패해도 나머지는 계속
            print("SEC 받기 실패:", s, err(e))
            code = getattr(e, "code", None)
            sec_off = sec_off or code == 403  # 막혔으면 오늘은 SEC에 더 묻지 않는다
            comp[s] = {"ok": False, "check": {"grade": "fail", "notes": [f"SEC 원문을 받지 못함{f'(HTTP {code})' if code else ''}"]}}
          time.sleep(.2)  # SEC 요청 한도(초당 10번) 아래로
        if not comp[s].get("ok") and fh:  # 두 번째 출처: Finnhub가 옮긴 공시 원문
            try:
                facts, _ = finnhub(s, fh)
                if facts and facts["us-gaap"]:
                    a = analyze(facts, c, today, "SEC 공시(Finnhub)", f"https://finnhub.io/api/v1/stock/financials-reported?symbol={s}", s in FINANCE)
                    if not a.get("ok") and any("빠진 분기" in n for n in a["check"]["notes"]) and token and s not in skip:
                        try:  # 빠진 분기만 Tiingo로 채워 다시 계산한다
                            tq, _, _ = tiingo(s, token)
                            a = analyze(facts, c, today, "SEC 공시(Finnhub)", f"https://finnhub.io/api/v1/stock/financials-reported?symbol={s}", s in FINANCE, tq)
                        except Exception as e:
                            msg = err(e)
                            print("Tiingo로 빈 분기 채우기 실패:", s, msg)
                            if "DOW 30" in msg:
                                skip[s] = today
                    if not a.get("ok"):
                        print("Finnhub 검사 실패:", s, a["check"]["notes"])
                    if a.get("ok") or not comp[s].get("ok"):
                        comp[s] = a
                    if fh_show:
                        print("Finnhub 확인:", s, a.get("asof"), a.get("quarters"), a.get("growth", {}).get("rev_q"), a["check"])
                        fh_show = False
            except Exception as e:
                print("Finnhub 받기 실패:", s, err(e))
        if not token or s in skip:
            keep(s, comp, prev, today)
            fin_fix(s, comp)
            continue
        try:  # 두 번째 출처: SEC를 못 받았으면 대신 쓰고, 받았으면 최근 4개 분기 매출을 대조한다
            q, stock, codes = tiingo(s, token)
            if not shown:
                print("Tiingo 항목:", s, sorted(codes)[:60])
                shown = True
            alt = build(q, stock, [], today, "Tiingo 재무제표", f"https://www.tiingo.com/{s.lower()}/fundamentals", None) if q["rev"] else None
        except Exception as e:
            alt, msg = None, err(e)  # 응답 본문은 한 번만 읽을 수 있다
            print("Tiingo 받기 실패:", s, msg)
            if "DOW 30" in msg:
                skip[s] = today
        a = comp[s]
        if a.get("ok") and alt and alt.get("ttm_rev") and a.get("asof") == alt.get("asof"):
            gap = abs(alt["ttm_rev"] / a["ttm_rev"] - 1)
            a["cross"] = {"with": "Tiingo", "gap": round(gap, 4)}
            if gap > .02:
                a["check"]["notes"].append(f"다른 출처(Tiingo)와 최근 4개 분기 매출이 {gap:.1%} 다름")
                a["check"]["grade"] = "warn" if a["check"]["grade"] == "ok" else a["check"]["grade"]
        elif not a.get("ok") and alt and alt.get("ok"):
            alt["check"]["notes"].insert(0, "SEC 원문을 받지 못해 Tiingo 자료로 계산함")
            alt["check"]["grade"] = "warn"
            comp[s] = alt
        keep(s, comp, prev, today)
        fin_fix(s, comp)
    out = {"made": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%MZ"), "holdings": hold["asof"], "from": hold.get("from", {}), "names": hold.get("names", {}),
           "hold": {k: [s for s, _ in v] for k, v in hold["funds"].items()},
           "rules": {"stale_days": STALE, "odd_yoy": ODD, "accel": .03, "margin": .02, "capex": .3},
           "companies": comp, "funds": blend(hold["funds"], comp), "tiingo_skip": skip}
    (ROOT / "data" / "fundamentals.json").write_text(json.dumps(out, ensure_ascii=False, indent=1), "utf-8")
    ok = sum(c["ok"] for c in comp.values())
    print(f"완료: {ok}/{len(comp)}개 회사")
    for s, c in comp.items():
        print(s, c["check"]["grade"], "; ".join(c["check"]["notes"]))
    if ok == 0:
        raise SystemExit("한 회사도 읽지 못함")


if __name__ == "__main__":
    main()

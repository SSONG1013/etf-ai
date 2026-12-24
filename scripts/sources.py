# -*- coding: utf-8 -*-
"""기사 출처의 신뢰 등급. 주소의 도메인으로 자동으로 정하고, AI가 손으로 고치지 않는다.

1 원자료: 회사 발표, 정부·중앙은행 통계, 공시
2 주요 언론: 직접 취재하는 큰 통신사·경제 언론
3 기타: 블로그, 요약·재인용 사이트, 처음 보는 곳

기사 조정에서 3등급이면서 다른 출처로 확인되지 않은 기사(u2 없음)와, 확인되지 않은 보도(unc)는 절반만 센다.
목록은 기사 결과를 보고 바꾸지 않는다. 새 도메인을 더할 때는 그 매체가 직접 취재하는지만 본다."""
from urllib.parse import urlparse

PRIMARY = ("sec.gov", "federalreserve.gov", "bls.gov", "bea.gov", "census.gov", "treasury.gov", "commerce.gov", "whitehouse.gov",
           "congress.gov", "house.gov", "senate.gov", "ustr.gov", "fda.gov", "energy.gov", "eia.gov", "dol.gov", "newyorkfed.org",
           "conference-board.org", "ismworld.org", "prnewswire.com", "businesswire.com", "globenewswire.com", "nvidia.com",
           "microsoft.com", "apple.com", "aboutamazon.com", "abc.xyz", "meta.com", "tesla.com", "broadcom.com", "amd.com",
           "micron.com", "intc.com", "intel.com", "oracle.com", "palantir.com", "anthropic.com", "openai.com", "tsmc.com",
           "unitedhealthgroup.com", "lilly.com", "novonordisk.com", "jpmorganchase.com", "bankofamerica.com", "tranetechnologies.com",
           "vistracorp.com", "gevernova.com", "walmart.com", "costco.com", "netflix.com", "cisco.com")
MAJOR = ("reuters.com", "bloomberg.com", "wsj.com", "ft.com", "cnbc.com", "apnews.com", "nytimes.com", "washingtonpost.com",
         "fortune.com", "barrons.com", "marketwatch.com", "economist.com", "axios.com", "theinformation.com", "nikkei.com",
         "asia.nikkei.com", "bbc.com", "bbc.co.uk", "theverge.com", "techcrunch.com", "semafor.com", "politico.com",
         "finance.yahoo.com", "investors.com", "morningstar.com", "statnews.com", "fiercepharma.com", "fiercebiotech.com",
         "gcaptain.com", "spglobal.com", "americanbanker.com", "siliconangle.com", "qz.com", "thestreet.com", "yna.co.kr", "hankyung.com", "mk.co.kr")
NAME = {1: "원자료", 2: "주요 언론", 3: "기타 출처"}


def host(u):
    try:
        h = urlparse(u or "").hostname or ""
    except ValueError:
        return ""
    return h[4:] if h.startswith("www.") else h


def tier(u):
    h = host(u)
    hit = lambda L: any(h == d or h.endswith("." + d) for d in L)
    if hit(PRIMARY) or h.endswith(".gov"):
        return 1
    if hit(MAJOR):
        return 2
    return 3


def trust(x):
    """기사 조정에 곱하는 값. 원자료·주요 언론이거나 다른 출처로 확인했으면 1, 아니면 0.5. 확인되지 않은 보도는 0.5"""
    w = 1.0 if tier(x.get("u")) <= 2 or tier(x.get("u2")) <= 2 or x.get("u2") else .5
    return w * (.5 if x.get("unc") else 1)

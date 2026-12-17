# -*- coding: utf-8 -*-
"""더 긴 지수 기록. ETF가 생기기 전은 같은 지수를 따르는 펀드의 하루 수익률(분배금 포함)로 잇는다.

2026-12-17 시험 결과(같은 날짜로 과거 예측을 다시 해 봄, 낮을수록 좋음):
 SPY + VFINX(1976년부터): 오차 0.947배, 앞뒤 절반 모두 개선, 평균만 올린 가짜 방식(0.960)보다 나음 -> 씀
 QQQ + RYOCX(1995년부터): 오차 0.964배지만 평균만 올린 가짜 방식(0.969)과 차이가 없고 확률 오차는 같음. 닷컴 거품기의 높은 상승률이 더해진 효과라 -> 쓰지 않음"""
import numpy as np

PROXY = {"SPY": "VFINX"}


def before(days, fund):
    """ETF 첫날까지의 펀드 하루 수익률"""
    c = np.asarray([v for d, v in zip(*fund) if d <= days[0]], float)
    return c[1:] / c[:-1] - 1 if len(c) > 1 else np.zeros(0)


def load(get, token, series):
    """({ETF: 앞에 이을 수익률}, {ETF: 시작일}). 받지 못하면 ETF 기록만 쓴다"""
    pre, since = {}, {}
    for s, f in PROXY.items():
        try:
            rows = [r for r in get(f"https://api.tiingo.com/tiingo/daily/{f}/prices?startDate=1970-01-01", {"Authorization": "Token " + token}) if r.get("adjClose")]
            pre[s] = before(series[s][0], ([r["date"][:10] for r in rows], [r["adjClose"] for r in rows]))
            since[s] = rows[0]["date"][:10] if len(pre[s]) else series[s][0][0]
        except (OSError, ValueError, KeyError, IndexError) as e:
            print("긴 기록을 받지 못해 ETF 기록만 씁니다:", s, repr(e)[:100])
    return pre, since

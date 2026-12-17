# -*- coding: utf-8 -*-
"""더 긴 지수 기록: ETF가 생기기 전은 같은 지수를 따르는 펀드의 수익률로 잇는다(분배금 포함)."""
import numpy as np

import mc

PROXY = {"SPY": "VFINX", "QQQ": "RYOCX"}


def before(etf, fund):
    """ETF 첫날까지의 펀드 하루 수익률. etf, fund: (날짜들, 값들)"""
    d, c = fund
    n = sum(x <= etf[0][0] for x in d)
    return mc.rets(c[:n]) if n > 1 else np.zeros(0)

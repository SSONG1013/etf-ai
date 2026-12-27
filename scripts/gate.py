# -*- coding: utf-8 -*-
"""통과 기준 하나로 맞추기(여러 번 시험한 만큼 엄하게).

차트 지표(signals), 보조 지표(aid), 돌파·모양(chartbt)을 합쳐 60가지쯤 시험한다. 많이 시험할수록 우연히 통과하는 것이
생기므로, 전체에서 우연히 하나라도 통과할 가능성을 10%로 묶는다(본페로니). 평소와의 차이가 표준오차의 Z배를 넘어야 통과다.
기준은 결과를 보고 바꾸지 않는다."""
from statistics import NormalDist

TESTS, ALPHA = 60, .10
Z = NormalDist().inv_cdf(1 - ALPHA / (2 * TESTS))  # 약 3.14

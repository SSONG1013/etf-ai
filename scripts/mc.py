# -*- coding: utf-8 -*-
"""몬테카를로 시뮬레이션. 지수의 하루 수익률을 만들고, 배수 상품은 같은 앞날에 매일 배수를 적용한다.

A 묶음 뽑기      과거 하루 수익률을 63일 묶음으로 다시 뽑는다 (처음 쓰던 방식)
B A + 성장률     평균 성장률을 하나로 고정하지 않고 추정 오차만큼 매번 다르게 뽑는다
C 변동성 흐름    크게 흔들린 뒤 서서히 가라앉는 성질(GJR-GARCH)을 넣고 나머지 충격을 과거에서 뽑는다
D C + 성장률
"""
import numpy as np

H = (5, 21, 63, 126, 252)  # 1주, 1개월, 3개월, 6개월, 1년
VOL_W = {5: 1.0, 21: 1.0, 63: .8, 126: .6, 252: .4}
NAMES = {"A": "묶음 뽑기", "B": "묶음 뽑기 + 성장률 불확실성", "C": "변동성 흐름", "D": "변동성 흐름 + 성장률 불확실성"}
BLOCK = 63


def rets(c):
    c = np.asarray(c, float)
    return c[1:] / c[:-1] - 1


def join(a, b):
    return np.concatenate([np.asarray(a, float), b])


def recent_vol(r):
    w = r[-252:]
    y = e = float(np.mean(w * w))
    for x in r[-120:]:
        e = .94 * e + .06 * x * x
    return (.5 * e + .5 * y) ** .5


def drift_se(r):
    """하루 평균 성장률의 추정 오차."""
    return float(np.std(np.log1p(r)) / len(r) ** .5)


def fit_gjr(r):
    """조건부 변동성 계수를 격자에서 가장 그럴듯한 값으로 고른다. 장기 변동성은 과거 평균에 맞춘다."""
    e = r - r.mean()
    v = float(np.mean(e * e))
    P, A, G = np.meshgrid([.93, .95, .97, .98, .99, .995], [0, .02, .05, .08], [0, .05, .1, .15, .2], indexing="ij")
    P, A, G = P.ravel(), A.ravel(), G.ravel()
    B = P - A - G / 2
    ok = B > .5
    P, A, G, B = P[ok], A[ok], G[ok], B[ok]
    s, ll = np.full(len(P), v), np.zeros(len(P))
    for x in e:
        ll -= np.log(s) + x * x / s
        s = (1 - P) * v + (A + G * (x < 0)) * x * x + B * s
    k = int(np.argmax(ll))
    p, a, g, b = P[k], A[k], G[k], B[k]
    s, z = v, np.empty(len(e))
    for i, x in enumerate(e):
        z[i] = x / s ** .5
        s = (1 - p) * v + (a + g * (x < 0)) * x * x + b * s
    z = (z - z.mean()) / z.std()
    return {"p": p, "a": a, "g": g, "b": b, "v": v, "s0": s, "z": z, "m": float(r.mean())}


def legs_log(x, legs, out, rng, resid_scale=1.0):
    """하루 지수 수익률 x를 상품별 로그수익률로 바꿔 더한다. legs: {이름: (배수, 비용, 고유변동)}"""
    for k, (b, c, e) in legs.items():
        y = b * x - c
        if e:
            y = y + rng.standard_normal(len(x)) * e * resid_scale
        out[k] += np.log(np.maximum(.001, 1 + y))


def simulate(model, r, legs, n, horizons=H, seed=7, fit=None):
    """{상품: {기간: 로그수익률 표본}}"""
    rng = np.random.default_rng(seed)
    res = {k: {} for k in legs}
    N = len(r)
    mu = rng.standard_normal(n) * drift_se(r) if model in "BD" else np.zeros(n)
    if model in "AB":
        m, sd = r.mean(), r.std()
        logm = np.log1p(r).mean()
        rv = recent_vol(r) / sd
        for h in horizons:
            s = rv ** float(np.interp(h, list(VOL_W), list(VOL_W.values())))
            x = s * (r - m) + logm + sd * sd * s * s / 2
            sizes = [BLOCK] * (h // BLOCK) + ([h % BLOCK] if h % BLOCK else [])
            at = [rng.integers(0, N - k + 1, n) for k in sizes]
            for name, (b, c, e) in legs.items():
                pre = np.concatenate([[0.0], np.cumsum(np.log(np.maximum(.001, 1 + b * x - c)))])
                y = b * mu * h
                for k, i in zip(sizes, at):
                    y = y + pre[i + k] - pre[i]
                if e:
                    v = e * e * s * s * h
                    y = y + rng.normal(-v / 2, v ** .5, n)
                res[name][h] = y
        return res
    f = fit or fit_gjr(r)
    s = np.full(n, f["s0"])
    acc = {k: np.zeros(n) for k in legs}
    w, cap = (1 - f["p"]) * f["v"], .12 ** 2
    for d in range(1, max(horizons) + 1):
        e = np.sqrt(s) * f["z"][rng.integers(0, len(f["z"]), n)]
        legs_log(np.maximum(-.35, f["m"] + mu + e), legs, acc, rng)
        s = np.minimum(cap, w + (f["a"] + f["g"] * (e < 0)) * e * e + f["b"] * s)
        if d in horizons:
            for k in legs:
                res[k][d] = acc[k].copy()
    return res


def crps(x, y):
    """분포 예측의 오차. 0에 가까울수록 좋고 중심과 폭을 함께 본다."""
    x = np.sort(x)
    n = len(x)
    return float(np.abs(x - y).mean() - ((2 * np.arange(1, n + 1) - n - 1) * x).sum() / n ** 2)


def summary(x):
    q = np.quantile(x, [.1, .25, .5, .75, .9])
    d = dict(zip(("p10", "p25", "p50", "p75", "p90"), (np.exp(q) - 1).tolist()))
    d["up"] = float((x > 0).mean())
    d["half"] = float((x < np.log(.5)).mean())
    return d


def up_range(x, se, b, h):
    """평균 성장률을 잘못 추정했을 가능성(80%)을 확률의 범위로 바꾼다. x는 성장률을 고정한 표본."""
    k = 1.2816 * se * b * h
    return float((x - k > 0).mean()), float((x + k > 0).mean())

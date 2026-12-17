import os, json, numpy as np, mc, longrec
from metrics import bars_of
STEP, FIRST, N = 63, 1260, 4000
tk = os.environ["TIINGO_TOKEN"].strip()
S = {}
for s in ("QQQ", "SPY", "RYOCX", "VFINX"):
    b = bars_of(s, tk); S[s] = ([x[0] for x in b], [x[4] for x in b])
def test(c, pre, first):
    """c에서 STEP일마다 예측. pre는 앞에 잇는 수익률"""
    r, out = mc.rets(c), []
    for i in range(first, len(c) - 21, STEP):
        for name, past in (("own", r[:i]), ("long", np.concatenate([pre, r[:i]]))):
            x = mc.simulate("C", past, {"x": (1, 0.0, 0.0)}, N, seed=i, fit=mc.fit_gjr(past))["x"]
            for h in mc.H:
                if i + h < len(c):
                    y = float(np.log(c[i + h] / c[i])); lo, hi = np.quantile(x[h], [.1, .9]); p = float((x[h] > 0).mean())
                    out.append((name, h, i, mc.crps(x[h], y), (p - (y > 0)) ** 2, bool(lo <= y <= hi), p, y > 0, float(hi - lo)))
    return out
for s in ("QQQ", "SPY"):
    f = S[longrec.PROXY[s]]; pre = longrec.before(S[s], f); c = np.asarray(S[s][1], float)
    # 겹치는 기간에 펀드가 ETF와 같이 움직이는지
    e = dict(zip(*S[s])); g = dict(zip(*f)); k = sorted(set(e) & set(g))
    a, b = mc.rets([e[x] for x in k]), mc.rets([g[x] for x in k])
    print("LONG", s, "더한 날", len(pre), "상관", round(float(np.corrcoef(a, b)[0, 1]), 4), "연 차이%p", round(float((a - b).mean() * 25200), 2))
    res, rat, bra = test(c, pre, FIRST), [], []
    for h in mc.H:
        v = {n: [x for x in res if x[0] == n and x[1] == h] for n in ("own", "long")}
        m = lambda n, j: float(np.mean([x[j] for x in v[n]]))
        rat.append(m("long", 3) / m("own", 3)); bra.append(m("long", 4) - m("own", 4))
        print("LONG", s, h, "n", len(v["own"]), "crps비", round(rat[-1], 4), "brier", round(m("own", 4), 4), "->", round(m("long", 4), 4), "80%적중", round(m("own", 5), 3), "->", round(m("long", 5), 3), "폭비", round(m("long", 8) / m("own", 8), 3))
    ok = np.mean(rat) < .99 and np.mean(bra) <= 0
    r = mc.rets(c); L = np.concatenate([pre, r])
    print("LONG", s, "평균 crps비", round(float(np.mean(rat)), 4), "brier 변화", round(float(np.mean(bra)), 5), "판정", "채택" if ok else "유지", "| 성장률 오차/일", mc.drift_se(r), "->", mc.drift_se(L), "평균", r.mean() * 252, "->", L.mean() * 252)
    for n, q in (("own", r), ("long", L)):
        x = mc.simulate("C", q, {"x": (1, 0.0, 0.0)}, 100000, (21, 126, 252, 378, 504), fit=mc.fit_gjr(q))["x"]
        print("LONG now", s, n, {h: [round(float((x[h] > 0).mean()), 3), *(round(z, 3) for z in mc.up_range(x[h], mc.drift_se(q), 1, h))] for h in (21, 126, 252, 504)})
    for n in ("own", "long"):
        for h in (21, 126, 252):
            T = []
            for lo, hi in ((0, .5), (.5, .6), (.6, .7), (.7, .8), (.8, 1.01)):
                v = [x for x in res if x[0] == n and x[1] == h and lo <= x[6] < hi]
                if v: T.append((lo, len(v), round(float(np.mean([x[6] for x in v])), 3), round(float(np.mean([x[7] for x in v])), 3)))
            print("CAL", s, n, h, T)

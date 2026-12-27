'use strict';
const RAW = 'https://raw.githubusercontent.com/SSONG1013/etf-ai/main/', ORDER = ['QQQ', 'SPY', 'AIQ'];
const NAME = {QQQ: '나스닥 100', SPY: 'S&P 500', AIQ: '인공지능·빅데이터'};
const HZ = [['5', '1주'], ['21', '1개월'], ['63', '3개월'], ['126', '6개월'], ['252', '1년']], SHORT = ['5', '21'];
const hzOf = o => HZ.filter(([h]) => o?.[h]); /* 예전 분석에는 없는 기간이 있어 있는 것만 보인다 */
const TABS = [['now', '지금'], ['news', '뉴스'], ['look', '전망'], ['chart', '차트'], ['fin', '실적'], ['inv', '투자']];
const LEAN = {up: '평소보다 강함', flat: '평소 수준', down: '평소보다 약함'}, ENV = {good: '우호', mid: '중립', caution: '주의'}, EF = {plus: ['좋은 영향', 'up'], minus: ['나쁜 영향', 'dn'], mixed: ['엇갈림', '']};
const $ = s => document.querySelector(s);
const el = (t, p, ...k) => { const e = Object.assign(document.createElement(t), p); e.append(...k.flat(Infinity).filter(x => x != null && x !== false)); return e; };
const t = (g, s, c = '') => el(g, {className: c}, s);
const sg = (v, n = 0) => { const a = Math.abs(v).toFixed(n); return (+a === 0 ? '' : v > 0 ? '+' : '−') + a; };
const pc = (v, n = 1) => v == null ? '-' : sg(v * 100, n) + '%';
const dir = v => v > 0 ? 'up' : v < 0 ? 'dn' : '';
const TEN = ['', '한', '두', '세', '네', '다섯', '여섯', '일곱', '여덟', '아홉', '열'], ten = p => `열 번 중 ${TEN[Math.max(1, Math.min(10, Math.round(p / 10)))]} 번쯤`;
const MOOD_ENV = {good: '흐름이 좋은 편', mid: '보통', caution: '흔들림이 커서 조심할 때'};
const at = z => new Date(z.replace(/(\d\d:\d\d)Z$/, '$1:00Z'));
const kst = z => { const s = new Date(+at(z) + 324e5).toISOString(); return `${+s.slice(5, 7)}월 ${+s.slice(8, 10)}일 ${s.slice(11, 16)}`; };
const mem = {get(k) { try { return localStorage.getItem('etf.' + k); } catch { return null; } }, set(k, v) { try { localStorage.setItem('etf.' + k, v); } catch { /* 저장이 막힌 브라우저 */ } }};
let D = null, raw = '', sym = ORDER.includes(mem.get('sym')) ? mem.get('sym') : 'QQQ', tab = 'now', seg = 'all', span = 85, last = 0, busy = false, views = [];

async function get(p, ms = 12000) {
  for (const b of [RAW, './']) {
    const c = new AbortController(), w = setTimeout(() => c.abort(), ms);
    try { const r = await fetch(`${b}${p}?t=${Date.now()}`, {signal: c.signal, cache: 'no-store'}); if (r.ok) return await r.json(); if (r.status === 404) return null; } catch { /* 다음 주소로 */ } finally { clearTimeout(w); }
  }
  throw new Error('연결 실패');
}
/* 새벽·저녁 보충은 같은 마감 분석을 바탕으로 할 때만 겹쳐 보여준다 */
/* 분석에 적힌 기사 번호(ids)를 뉴스 목록의 기사로 바꾼다. 뉴스와 전망은 같은 목록을 쓴다 */
function link(ids, T) {
  const at = new Map(), list = (T?.news || []).filter(x => ids.includes(x.id)).map((x, i) => {
    at.set(x.id, i);
    const g = T.themes.find(g => g.id === x.h), f = g ? Object.keys(g.on) : ['all'];
    return {...x, k: g?.name || '시장 전체', e: x.z > 0 ? 'plus' : x.z < 0 ? 'minus' : 'mixed', f: f.join(',')};
  });
  return {list, by: b => (b || []).filter(([i]) => at.has(i)).map(([i, v]) => [at.get(i), v])};
}
function join(L, M, W, T, F, E) {
  if (!L?.funds || !M?.funds) throw new Error('자료 오류');
  if (L.ids) { const k = link(L.ids, T); L.market.news = k.list; for (const s in L.funds) for (const h in L.funds[s].outlook.h) L.funds[s].outlook.h[h].by = k.by(L.funds[s].outlook.h[h].by); }
  if (W && W.date === L.date && W.made > L.made) {
    if (W.ids) { const k = link(W.ids, T); W.news = k.list; for (const s in W.up) for (const h in W.up[s]) W.up[s][h].by = k.by(W.up[s][h].by); }
    L.dawn = W; L.market = {summary: W.summary, news: W.news, view: W.view};
    for (const s in W.up) for (const h in W.up[s]) if (L.funds[s]?.outlook.h[h]) Object.assign(L.funds[s].outlook.h[h], W.up[s][h]);
  }
  return {L, M, T: T?.themes ? T : null, F: F?.companies ? F : null, E: E?.events ? E : null};
}
/* 차트 자료(data/chart.json)는 차트 탭을 열 때만 받아 지표에 붙인다 */
let CH = null, chBusy = false;
function mergeC() { if (!CH || !D) return; for (const s in CH.funds || {}) if (D.M.funds[s] && !D.M.funds[s].candle) D.M.funds[s].candle = CH.funds[s]; D.M.chartbt ??= CH.chartbt; D.M.chartlog ??= CH.chartlog; }
async function loadChart() { if (CH || chBusy) return; chBusy = true; try { CH = await get('data/chart.json') || {funds: {}}; } catch { CH = {funds: {}}; } chBusy = false; mergeC(); draw(); }
async function load() {
  if (busy) return;
  busy = true; $('#sync').disabled = true;
  try {
    const r = await Promise.all(['analysis/latest.json', 'data/metrics.json', 'analysis/dawn.json', 'analysis/themes.json', 'data/fundamentals.json', 'data/events.json'].map(p => get(p).catch(() => null)));
    const keep = JSON.stringify(r); last = Date.now();
    if (keep === raw && D && !D.off) { busy = false; $('#sync').disabled = false; return; } // 바뀐 것이 없으면 읽던 화면을 그대로 둔다
    D = join(...r); D.off = false; raw = keep; mem.set('data', keep);
  } catch {
    if (!D) try { D = join(...JSON.parse(mem.get('data'))); } catch { D = null; }
    if (D) D.off = true;
  }
  busy = false; $('#sync').disabled = false; mergeC(); draw();
}
const title = d => !d.closed ? (+kst(d.made).split(' ')[2].slice(0, 2) < 8 ? '새벽 보충' : '장중 보충') : d.break === false ? '저녁 업데이트' : '휴장일 뉴스';
const ul = a => el('ul', {}, a.map(x => t('li', x)));
const row = (a, b, c = '') => el('div', {className: 'row'}, t('span', a), t('b', b, 'num ' + c));
const art = (x, v, full) => el('div', {className: 'art'}, el('small', {}, v != null ? t('b', sg(v, 1) + '%p ', dir(v)) : '', t('b', EF[x.e]?.[0] || '', EF[x.e]?.[1]), ` ${x.k} · ${+x.d.slice(5, 7)}월 ${+x.d.slice(8)}일`), t('p', x.t), full && t('p', '왜 중요한가: ' + x.w, 'mut'),
  /^https:\/\//.test(x.u) ? el('a', {href: x.u, target: '_blank', rel: 'noopener noreferrer'}, x.s + '에서 보기') : t('small', x.s));
const sec = (c, ...k) => el('section', {className: c}, ...k);
/* 모든 탭 공통: 맨 위는 결론 카드, 나머지는 접어 두고 고르면 펼친다 */
const head = (title, verdict, kp, ...x) => sec('card1 head', t('h2', title), verdict && t('p', verdict, 'verdict'), kp?.length ? el('div', {className: 'kpis'}, kp.filter(Boolean).map(([l, v, c, sm]) => el('div', {className: 'kpi'}, t('small', l), t('b', v, 'num ' + (c || '')), sm && t('small', sm)))) : null, ...x);
/* 다섯 기간의 오를 확률을 한 줄로 */
const strip = h => el('div', {className: 'hzs'}, hzOf(h).map(([k, l]) => el('div', {className: ['126', '252'].includes(k) ? 'main' : ''}, t('small', l + ' 뒤'), t('b', h[k].up + '%', 'num'))));
/* 이미 만든 칸을 접는다: 첫 제목은 접힌 줄에 올리고 나머지는 펼쳐야 보인다. sum은 접힌 줄 오른쪽에 보일 한마디 */
function shut(s, sum, open = false) {
  if (!s) return null;
  const h = s.querySelector(':scope > .hd') || s.querySelector(':scope > h2'), name = h ? (h.querySelector('h2') || h).textContent : '자세히 보기', bd = h?.querySelector('.jd, .val, .big');
  h?.remove();
  const cl = bd ? [...bd.classList].filter(c => c === 'up' || c === 'dn').join(' ') : '';
  const d = el('details', {open}, el('summary', {}, el('div', {className: 'row'}, t('span', name), sum != null ? t('b', sum, 'num') : bd ? t('b', bd.textContent, 'num ' + cl) : null)));
  d.append(...s.childNodes); s.className = (s.className + ' fold').trim(); s.append(d); return s;
}
const mine = () => D.L.market.news.filter(x => x.f === 'all' || x.f.split(',').includes(sym));

function gapBox() {
  const d = D.L.dawn; if (!d?.open) return null;
  const o = d.open[sym], g = D.M.funds[sym][d.break === false ? 'gap1' : 'gap'], on = Date.now() > +at(d.opens);
  return sec('', t('h2', `${sym} 개장 예측`), t('p', on ? '장이 이미 열렸어요. 아래는 열리기 전에 만든 예측이에요.' : `다음 장은 한국시간 ${kst(d.opens)}에 열려요.`), el('p', {className: 'big num'}, `위로 열릴 확률 ${o.up}%`),
    row('과거 비율', o.base + '%'), row('마감 뒤 기사 영향', o.news ? sg(o.news) + '%p' : '없음', dir(o.news)), row('직전 종가와 견준 첫 가격', `${pc(o.p10)} ~ ${pc(o.p90)}`), row('가운데 값', pc(o.p50)), t('p', d.note[sym]),
    t('p', `${g?.cover ? `이 방식을 과거에 썼다면 100번 중 ${(g.cover.hit * 100).toFixed(0)}번이 예상 폭 안에 들어왔어요. ` : ''}첫 가격만 예측하며 그날 하루의 방향은 예측하지 않아요.`, 'mut'));
}
/* 보여 줄 하루 움직임: 더 새로운 마감이 있으면 마감 값을, 아니면 장중·개장 전 값을 쓴다 */
function move(s) {
  const {L, M} = D, d = L.dawn, end = M.date > L.date || !d?.move;
  return {v: end ? M.funds[s].ret.d1 : d.move[s], end, name: end ? '마감' : d.closed ? '개장 전' : '장중', when: end ? `${+M.date.slice(5, 7)}월 ${+M.date.slice(8)}일 미국 마감` : kst(d.at)};
}
/* 처음 보는 사람을 위한 안내. 닫으면 다시 나오지 않는다 */
function guide() {
  if (mem.get('guide') === 'off') return null;
  return sec('guide', el('div', {className: 'hd'}, t('h2', '이 앱 보는 법'), el('button', {className: 'x', ariaLabel: '안내 닫기', onclick: () => { mem.set('guide', 'off'); draw(); }}, '닫기')),
    el('ol', {}, t('li', '위에서 ETF(QQQ, SPY, AIQ)를 골라요.'), t('li', '"한 장 요약"에서 6개월·1년 뒤 오를 확률과 지금 상황을 봐요.'), t('li', '왜 그런지는 전망 탭, 근거가 된 소식은 뉴스 탭, 회사 성적표는 실적 탭에 있어요.'), t('li', '확률은 과거 기록을 10만 번 흉내 낸 값에 뉴스를 조금 더한 거예요. 사라는 뜻이 아니에요.')),
    t('p', '모르는 말은 이 화면 맨 아래 "어려운 말 풀이"에 있어요.', 'mut'));
}
/* 어려운 말 풀이 */
const WORDS = [['ETF', '여러 회사 주식을 한 바구니에 담아 한 번에 사고팔 수 있게 만든 상품이에요. QQQ는 나스닥 큰 회사 100곳, SPY는 미국 큰 회사 500곳을 담아요.'],
  ['오를 확률', '과거처럼 움직인다고 보고 앞날을 10만 번 흉내 냈을 때, 그 기간 뒤에 지금보다 오른 경우의 비율이에요.'],
  ['%p (퍼센트 포인트)', '확률이 몇 %만큼 바뀌었는지예요. 60%가 62%가 되면 +2%p예요.'],
  ['범위 (61~72%)', '과거의 평균 성장을 잘못 짐작했을 수도 있어, 확률이 이 정도 사이일 수 있다는 뜻이에요.'],
  ['지금 상황', '실적, 뉴스, 금리·물가, 가격 흐름 네 가지를 보고 평소보다 좋은지 판단한 거예요. 확률 숫자는 바꾸지 않아요.'],
  ['200일 평균', '최근 200일 동안 가격의 평균이에요. 지금 가격이 이보다 위면 긴 흐름이 좋은 편으로 봐요.'],
  ['영업이익률', '물건을 팔아 번 돈 가운데 회사 운영비를 빼고 남는 비율이에요. 높을수록 장사를 잘하는 거예요.'],
  ['남는 현금', '실제로 들어온 현금에서 공장·데이터센터에 쓴 돈을 빼고 남은 돈이에요.'],
  ['적립', '매달 같은 금액을 꾸준히 넣는 방법이에요. 비쌀 때는 적게, 쌀 때는 많이 사게 돼요.'],
  ['금리', '돈을 빌리는 값이에요. 금리가 높으면 회사가 앞으로 벌 돈의 가치가 낮게 계산되어 주가에 부담이 돼요.']];
const words = () => sec('', el('details', {}, t('summary', '어려운 말 풀이'), el('dl', {className: 'words'}, WORDS.map(([a, b]) => [t('dt', a), t('dd', b)]))));
function now() {
  const {L} = D, d = L.dawn, f = L.funds[sym], x = f.outlook.h['126'], env = f.invest.env;
  const first = (L.market.summary || '').split(/(?<=[.다요])\s/)[0];
  const verdict = `${sym}는 길게 보면 ${x.up >= 65 ? '오를 가능성이 높은 편' : x.up >= 55 ? '오를 가능성이 조금 높은 편' : '오를지 내릴지 말하기 어려운 편'}이에요.${env === 'caution' ? ' 다만 요즘은 많이 흔들려요.' : env === 'good' ? ' 요즘 흐름도 좋은 편이에요.' : ''}`;
  return [
    sec('card1 head', t('h2', `${sym} 한 장 요약`), t('p', NAME[sym] + '에 투자하는 ETF', 'mut'), t('p', verdict, 'verdict'),
      strip(f.outlook.h), t('p', `6개월 뒤 오를 확률 ${x.up}% = ${ten(x.up)} 올라요. 약속은 아니에요.`, 'mut'),
      el('div', {className: 'kpis'}, f.long && el('div', {className: 'kpi'}, t('small', '종합 추세 (6개월 이상)'), t('b', LEAN[f.long.lean])), el('div', {className: 'kpi'}, t('small', '투자 환경'), t('b', ENV[env]), t('small', MOOD_ENV[env]))),
      d?.open ? row('다음 장 위로 열릴 확률', d.open[sym].up + '%') : null,
      first && el('p', {className: 'today'}, t('b', '오늘: '), first), eventNote()),
    guide(),
    shut(sec('now', t('h2', '오늘 달라진 점 자세히'), t('p', d ? `${title(d)} ${kst(d.made)}` : `${md(L.date)} 미국 마감 분석`, 'mut'), t('p', L.market.summary))),
    shut(sec('', t('h2', '세 종목 한눈에 보기'), el('table', {}, el('tr', {}, ['종목', move(sym).name, '6개월 뒤', '1년 뒤', '분위기'].map(h => t('th', h))),
      ORDER.map(s => { const g = L.funds[s], m = move(s).v; return el('tr', {}, el('td', {}, el('button', {onclick: () => pick(s)}, s)), t('td', pc(m, 2), dir(m)), ...['126', '252'].map(h => { const x = g.outlook.h[h], b = band(x); return el('td', {}, x.up + '%', b && t('small', `${b[0]}~${b[1]}`, 'bd2')); }), t('td', ENV[g.invest.env])); })),
      t('p', `숫자는 지금보다 오를 확률이고, 아래 작은 숫자는 그럴 수 있는 범위예요. 50%대는 동전 던지기와 비슷해요. 하루 움직임은 ${move(sym).when} 기준이에요.`, 'mut'))),
    f.long ? shut(sec('', t('h2', '종합 추세의 근거'), t('p', f.long.view), el('button', {className: 'more', onclick: () => { tab = 'look'; draw(); scrollTo(0, 0); }}, '전망 탭에서 자세히 보기')), LEAN[f.long.lean]) : null,
    shut(gapBox(), d?.open ? `위로 ${d.open[sym].up}%` : null),
    d && !d.open ? shut(sec('', t('h2', `${sym} 지금`), el('p', {className: 'big num ' + dir(move(sym).v)}, pc(move(sym).v, 2)), t('p', `${move(sym).when} 기준, 그 전날 마감 대비`, 'mut'), move(sym).end && t('p', `마감 뒤 새 분석을 기다리는 중이에요. 확률과 설명은 ${kst(d.made)} 분석이에요.`, 'mut'), t('p', d.note[sym]), x.prev != null && row('6개월 오를 확률', `마감 때 ${x.prev}% → ${x.up}%`)), pc(move(sym).v, 2)) : null, words()];
}
/* 산업별로 확률을 움직인 폭 [id, 이름, %p, 건수] */
const band = x => x.lo == null ? null : [x.lo, x.hi].map(v => Math.max(1, Math.min(99, v + x.up - x.base)));
const bandBar = x => { const b = band(x); if (!b) return null; const X = v => v * 3, tx = (v, l, a) => { const e = SVG('text', {x: X(v), y: 34, 'text-anchor': a || 'middle'}); e.textContent = l; return e; };
  return el('div', {className: 'unc'}, row('불확실한 정도', `${b[0]}~${b[1]}%`), SVG('svg', {viewBox: '0 0 300 38', class: 'gau', role: 'img', 'aria-label': `${b[0]}%에서 ${b[1]}% 사이`}, SVG('rect', {x: 0, y: 8, width: 300, height: 8, rx: 4, class: 'trk'}), SVG('rect', {x: X(b[0]), y: 5, width: Math.max(3, X(b[1] - b[0])), height: 14, rx: 4, class: 'rng'}), SVG('line', {x1: 150, x2: 150, y1: 2, y2: 22, class: 'lev'}), SVG('circle', {cx: X(x.up), cy: 12, r: 6, class: 'dot'}), tx(0, '0%', 'start'), tx(50, '50% 반반'), tx(100, '100%', 'end'))); };
const groups = (by, N) => { const g = {}; for (const [i, v] of by) { const x = N[i], k = g[x.h || x.k] ??= [x.h || '', x.k, 0, 0]; k[2] += v; k[3]++; } return Object.values(g).map(k => [k[0], k[1], Math.round(k[2] * 10) / 10, k[3]]).sort((a, b) => Math.abs(b[2]) - Math.abs(a[2])); };
/* 뉴스 메뉴의 그 산업으로 간다 */
function go(id) { tab = 'news'; nv = id ? 'ind' : 'mood'; if (id && id !== 'market') nt = id; more = {}; draw(); const e = id && $(id === 'market' ? '#mk' : '#th'); e ? e.scrollIntoView() : scrollTo(0, 0); }
/* 확률 성적표: 과거로 돌아가 같은 방식으로 예측했을 때, 말한 확률과 실제로 오른 비율 */
let ch = '252';
function calibBox() {
  const C = D.M.mc?.calib, k = C?.[sym] ? sym : 'QQQ', rows = C?.[k]?.[ch]; if (!rows) return null;
  const name = {0: '50% 미만', .5: '50%대', .6: '60%대', .7: '70%대', .8: '80% 이상'}, judge = ([, , ep, p, y]) => { const d = 2 * Math.sqrt(p * (1 - p) / ep); return ep < 10 ? ['사례 적음', ''] : Math.abs(y - p) <= d ? ['비슷함', ''] : y > p ? ['더 자주 오름', 'up'] : ['덜 오름', 'dn']; };
  const sm = rows.reduce((v, x) => v + x[1], 0), mean = i => rows.reduce((v, x) => v + x[i] * x[1], 0) / sm;
  return sec('', t('h2', '성적표'), ...scoreAI(k => k === 'up'), t('h3', '과거로 돌아가 시험한 결과'), t('p', `과거 예측에서 평균 ${pct0(mean(3))}라고 했고, 실제로는 ${pct0(mean(4))} 올랐어요. 모두 ${sm}번 중 ${Math.round(rows.reduce((v, x) => v + x[1] * x[4], 0))}번 올랐어요.`), t('p', "'70%'라고 한 때를 모아 실제로 70%쯤 올랐다면 믿을 만한 확률이에요. 과거의 그날로 돌아가, 그날까지의 기록만 보고 예측한 뒤 맞춰 봤어요."), k !== sym ? t('p', `${sym}는 역사가 짧아 시험하지 못했어요. 아래는 ${k}의 성적이라 참고만 하세요.`, 'mut') : null,
    el('div', {className: 'seg thr', role: 'group', ariaLabel: '기간'}, hzOf(C[k]).map(([h, l]) => el('button', {ariaPressed: String(ch === h), onclick: () => { ch = h; draw(); }}, l + ' 뒤'))),
    el('table', {className: 'sig'}, el('tr', {}, ['예측한 확률', '실제로 오름', '판정'].map(h => t('th', h))), rows.map(x => { const j = judge(x); return el('tr', {}, el('td', {}, name[x[0]], t('small', `평균 ${pct0(x[3])}`)), el('td', {}, `${x[1]}번 중 ${Math.round(x[1] * x[4])}번`, t('small', pct0(x[4]))), t('td', j[0])); })),
    el('details', {}, t('summary', '어떻게 읽나요?'), calc(`${k}로 석 달마다 한 번씩 예측해 모두 ${sm}번 시험했어요.`, '예측한 확률이 비슷한 것끼리 묶어요.', '그 묶음에서 실제로 오른 비율을 세요.', '두 값의 차이가 우연으로 생길 만한 크기면 비슷하다고 봐요.'), t('p', `긴 기간의 예측은 서로 겹쳐요. 겹치지 않는 사례가 10번보다 적으면 '사례 적음'으로 표시해요. 시험한 때에는 오른 해가 많았으므로, '더 자주 오름'이 앞으로도 그렇다는 뜻은 아니에요. 뉴스로 조정하기 전의 확률을 시험한 거예요.`, 'mut')));
}
/* 6개월 이상 종합 추세: 실적·뉴스·금리 물가·가격 흐름의 방향과 AI의 종합 판단. 확률을 바꾸지 않는다 */
const SIGN = {fin: '실적', news: '뉴스', macro: '금리·물가', price: '가격 흐름'}, ARW = {up: ['▲ 좋음', 'pos'], flat: ['■ 중립', ''], down: ['▼ 나쁨', 'neg']}; /* 빨강·파랑은 오름·내림에만 쓰고, 좋음·나쁨은 기호와 글자로만 */
function longBox() {
  const L = D.L.funds[sym].long; if (!L) return null;
  return sec('', el('div', {className: 'hd'}, t('h2', '6개월 이상 종합 추세'), t('span', LEAN[L.lean], 'jd')), t('p', L.view, 'verdict'),
    Object.keys(SIGN).map(k => { const x = L.signals[k]; return el('details', {className: 'it'}, el('summary', {}, el('div', {className: 'row'}, t('span', SIGN[k]), t('b', ARW[x.dir][0], ARW[x.dir][1]))), t('p', x.text)); }),
    t('p', '네 근거의 방향을 더해 +2 이상이면 평소보다 강함, −2 이하면 평소보다 약함으로 봐요. 실적은 주요 종목 재무제표, 뉴스는 6개월 기사 조정, 가격 흐름은 6개월 수익률과 200일 평균 위치로 정해지며 검사 도구가 맞는지 확인해요. 이 판단은 확률 숫자를 바꾸지 않아요.', 'mut'));
}
/* 다섯 기간 오를 확률 막대그림: 막대는 확률, 가는 선은 범위(lo~hi), 점선은 50% */
function hzBars(H5) {
  const hz = hzOf(H5), W = Math.min(innerWidth, 640) - 64, rh = 30, Hh = hz.length * rh + 22, L = 62, R = 44, X = v => L + (W - L - R) * v / 100;
  const g = SVG('svg', {width: W, height: Hh, viewBox: `0 0 ${W} ${Hh}`, class: 'hzb', role: 'img', 'aria-label': hz.map(([h, l]) => `${l} 뒤 ${H5[h].up}%`).join(', ')});
  const txt = (x, y, v, o = {}) => { const e = SVG('text', {x, y, ...o}); e.textContent = v; return e; };
  hz.forEach(([h, l], k) => { const x = H5[h], y = k * rh + 6, b = band(x), main = ['126', '252'].includes(h);
    g.append(txt(L - 8, y + 15, l + ' 뒤', {'text-anchor': 'end', class: main ? 'hzl m' : 'hzl'}), SVG('rect', {x: X(0), y: y + 4, width: X(x.up) - X(0), height: 14, rx: 3, class: main ? 'hzr m' : 'hzr'}));
    if (b) g.append(SVG('line', {x1: X(b[0]), x2: X(b[1]), y1: y + 11, y2: y + 11, class: 'hzw'}));
    g.append(txt(X(Math.max(x.up, b ? b[1] : 0)) + 6, y + 15, x.up + '%', {class: 'hzv'})); });
  g.append(SVG('line', {x1: X(50), x2: X(50), y1: 2, y2: Hh - 16, class: 'lev'}), txt(X(50), Hh - 4, '50% 반반', {'text-anchor': 'middle'}));
  return g;
}
/* 기간마다 접어 두고, 접힌 줄에 확률만 보인다 */
const fold = (h, n, x, ...k) => sec('fold', el('details', {}, el('summary', {}, el('div', {className: 'row'}, t('span', `${n} 뒤 오를 확률${SHORT.includes(h) ? ' (참고)' : ''}`), t('b', x.up + '%', 'num'))), ...k));
function look() {
  const {L, M} = D, f = L.funds[sym], m = M.date === L.date ? M.funds[sym].outlook : {}, N = L.market.news;
  const H5 = f.outlook.h, a6 = H5['126']?.up, a12 = H5['252']?.up, sh = ['5', '21'].map(h => H5[h]?.up).filter(v => v != null);
  const verdict = `6개월 뒤 오를 확률은 ${a6}%, 1년 뒤는 ${a12}%예요.${sh.length && Math.max(...sh) < 62 ? ' 1주·1개월처럼 짧은 기간은 동전 던지기에 가까워요.' : ''}`;
  return [head(`${sym} 전망`, verdict, null, hzBars(H5), t('p', '막대는 오를 확률, 가는 선은 그럴 수 있는 범위예요. 가운데 점선이 50%(반반)예요. 기간을 누르면 근거가 나와요.', 'mut')),
    shut(sec('', t('h2', 'AI가 쓴 전망 요약'), t('p', f.outlook.summary))), shut(longBox(), f.long ? LEAN[f.long.lean] : null), shut(sec('', t('h2', '확률은 어떻게 만들었나요?'), t('p', `과거 주가로 구한 계산값에, 뉴스 메뉴에 모은 ${mine().length}건과 차트의 영향을 더했어요.`, 'mut'), el('button', {className: 'more', onclick: () => go('')}, '바탕이 된 뉴스 보기'))),
    ...hzOf(f.outlook.h).map(([h, n]) => {
      const x = f.outlook.h[h], g = m[h], part = (l, v) => el('span', {}, l, t('b', v ? sg(v) + '%p' : '0', dir(v))), rg = (a, b) => g ? ` (${pc(g[a], 0)} ~ ${pc(g[b], 0)})` : '';
      return fold(h, n, x, SHORT.includes(h) ? t('p', `${n}은 짧은 기간이라 참고용이에요. 길게 모을 때는 6개월 이상을 보세요.`, 'mut') : null, el('div', {className: 'hd'}, t('h2', n + ' 뒤 오를 확률'), t('span', x.up + '%', 'big num')), x.prev != null && x.prev !== x.up ? t('small', `마감 때 ${x.prev}%`) : null,
        t('p', `${n} 뒤 지금보다 오를 가능성은 ${ten(x.up)}이에요.`, 'mut'), bandBar(x), el('div', {className: 'eq num'}, el('span', {}, '과거 기록', t('b', x.base + '%')), part('뉴스', x.news), part('그래프', x.ai), el('span', {}, '최종', t('b', x.up + '%'))),
        el('div', {className: 'sc'}, [['나쁜 경우', 'bad', 'p10', 'p25', 'dn'], ['보통', 'mid', 'p25', 'p75', ''], ['좋은 경우', 'good', 'p75', 'p90', 'up']].map(([l, k, a, b, c]) => el('p', {}, t('b', l, c), t('small', rg(a, b), 'num'), el('br'), x[k]))),
        x.by?.length ? el('details', {}, t('summary', '어떤 뉴스가 움직였나요?'), t('p', '산업을 누르면 그 뉴스로 가요.', 'mut'), groups(x.by, N).map(([id, k, v, c]) => el('button', {className: 'row to', onclick: () => go(id)}, t('span', `${k} ${c}건`), t('b', v ? sg(v, 1) + '%p' : '거의 없음', 'num ' + dir(v)))), t('h3', '영향이 큰 기사'), x.by.slice(0, 3).map(([i, v]) => art(N[i], v)), t('p', '비슷한 소식은 줄여서 세고, 오래된 소식일수록 작게 세요. 반올림 때문에 합계가 조금 다를 수 있어요.', 'mut')) : null);
    }), shut(calibBox()), shut(sec('', t('h2', '불확실한 정도는 무엇인가요?'), t('p', '점은 계산한 확률이고, 띠는 과거의 평균 성장을 잘못 짐작했을 때 확률이 바뀔 수 있는 폭이에요. 열 번 중 여덟 번쯤을 생각한 폭이에요. 띠가 50%를 품으면 오를지 내릴지 말하기 어려워요.'), t('p', '앞으로가 과거와 전혀 다르게 움직일 가능성은 들어 있지 않으므로, 실제로는 이보다 더 불확실해요.', 'mut'), M.mc?.since && t('p', `기록이 길수록 띠가 좁아져요. SPY는 같은 지수를 따르는 펀드를 이어 ${M.mc.since.SPY.slice(0, 4)}년부터, QQQ와 AIQ는 ${M.mc.since.QQQ.slice(0, 4)}년부터의 기록을 써요.`, 'mut'), t('p', '괄호 안은 그 경우의 수익률 폭이에요. 10번 중 2번꼴로 이 폭을 벗어날 수 있고, 1주·1개월처럼 짧은 전망은 동전 던지기에 가까워요.', 'mut')))];
}
/* 금액: 자료는 마지막 종가를 1000으로 본 값이고, 화면에서 실제 종가와 환율을 곱해 달러와 원으로 바꾼다 */
const unit = () => D.M.funds[sym].real.price / 1000, usd = (x, n = 2) => (x < 0 ? '−\u2060' : '') + '$' + Math.abs(x).toLocaleString('en-US', {minimumFractionDigits: n, maximumFractionDigits: n});
const krw = x => { const w = Math.abs(x) * D.M.krw.rate, k = w >= 1e4 ? 100 : 10; return (x < 0 ? '−' : '') + (Math.round(w / k) * k).toLocaleString() + '원'; };
const both = x => D.M.krw?.rate ? `${usd(x)} (${krw(x)})` : usd(x), won = v => both(v * unit()), w1 = won;
const cell = v => [usd(v * unit()), D.M.krw?.rate ? t('small', krw(v * unit()), 'bd2') : null];
/* 앞으로의 범위는 어림값이므로 1달러(작은 값은 10센트), 만 원(작은 값은 천 원) 단위로만 적는다 */
const about = v => { const x = v * unit(); return usd(x, x < 200 ? 1 : 0); }, aboutK = v => { const w = v * unit() * (D.M.krw?.rate || 0); return w >= 2e5 ? Math.round(w / 1e4) + '만\u00a0원' : (Math.round(w / 1e3) / 10).toFixed(1) + '만\u00a0원'; };
const ticks = (lo, hi) => { const raw = (hi - lo) / 5, p = 10 ** Math.floor(Math.log10(raw)), st = [1, 2, 5, 10].find(k => k * p >= raw) * p; return [Math.floor(lo / st) * st, Math.ceil(hi / st) * st, st]; };
const fxNote = () => D.M.krw?.rate ? `원화는 ${md(D.M.krw.date)} 환율 1달러 = ${D.M.krw.rate.toLocaleString()}원으로 바꾼 값이에요. 지난 가격도 같은 환율로 바꿨어요.` : '환율을 받지 못해 달러만 보여 줘요.';
/* 차트 그림 */
const SVG = (n, a, ...k) => { const e = document.createElementNS('http://www.w3.org/2000/svg', n); for (const x in a) e.setAttribute(x, a[x]); e.append(...k.filter(Boolean)); return e; };
const md = d => `${+d.slice(5, 7)}월 ${+d.slice(8)}일`, ymd = d => `${d.slice(0, 4)}년 ${md(d)}`;
const SPAN = [[22, '3개월'], [85, '1년']];
function figure(m) {
  const n = Math.min(span, m.shape.d.length), [d, c, a, q] = ['d', 'c', 'm', 'v'].map(k => (m.shape[k] || []).slice(-n)), W = Math.min(innerWidth, 640) - 32, H = 250, L = 46, R = 42, T = 12, B = 26;
  const near = [[m.support[0], '바닥'], [m.resist[0], '천장']].filter(([z]) => z).map(([[p], l]) => [1000 * (1 + p), l]), all = [...c, ...a, ...near.map(z => z[0])], u = unit(), [lo, hi, st] = ticks(Math.min(...all) * u, Math.max(...all) * u);
  const X = i => L + (W - L - R) * i / (n - 1), Y = v => T + (H - T - B) * (hi - v * u) / (hi - lo), path = v => v.map((y, i) => `${i ? 'L' : 'M'}${X(i).toFixed(1)} ${Y(y).toFixed(1)}`).join('');
  const g = SVG('svg', {width: W, height: H, viewBox: `0 0 ${W} ${H}`, class: 'fig', tabindex: 0, role: 'img', 'aria-label': `${sym} 가격 흐름. ${ymd(d[0])} ${won(c[0])}에서 ${won(1000)}. 좌우 화살표로 날짜를 옮길 수 있어요.`});
  const txt = (x, y, v, o = {}) => { const e = SVG('text', {x, y, ...o}); e.textContent = v; return e; };
  for (let k = 0; lo + k * st <= hi + st / 9; k++) { const v = lo + k * st, y = Y(v / u); g.append(SVG('line', {x1: L, x2: W - R, y1: y, y2: y, class: 'grid'}), txt(L - 6, y + 4, usd(v, 0), {'text-anchor': 'end'})); }
  (span < 50 || W < 420 ? [0, .5, 1] : [0, .33, .67, 1]).forEach((q, j, z) => { const i = Math.round(q * (n - 1)); g.append(txt(X(i), H - 6, span < 50 ? md(d[i]) : `${d[i].slice(2, 4)}년 ${+d[i].slice(5, 7)}월`, {'text-anchor': j === 0 ? 'start' : j === z.length - 1 ? 'end' : 'middle'})); });
  const tight = near.length > 1 ? Math.max(0, 16 - (Y(near[0][0]) - Y(near[1][0]))) / 2 : 0; // 바닥과 천장이 가까우면 글자만 벌린다
  for (const [v, l] of near) g.append(SVG('line', {x1: L, x2: W - R, y1: Y(v), y2: Y(v), class: 'lev'}), txt(W - R + 9, Y(v) + 4 + (l === '바닥' ? tight : -tight), l, {class: 'lab'}));
  g.append(SVG('path', {d: path(a), class: 'avg'}), SVG('path', {d: path(c), class: 'price'}), SVG('circle', {cx: X(n - 1), cy: Y(c[n - 1]), r: 5, class: 'dot'}));
  /* 거래량은 눈금이 다르므로 따로 그린다. 날짜 위치는 위 그림과 같다 */
  const VH = 78, top = Math.max(150, ...q), VY = v => 6 + (VH - 10) * (1 - v / top), vol = q.length ? SVG('svg', {width: W, height: VH, viewBox: `0 0 ${W} ${VH}`, class: 'fig', 'aria-hidden': 'true'}) : null, bw = (W - L - R) / n * .7, vh = SVG('line', {y1: 0, y2: VH, class: 'hair'});
  if (vol) vol.append(...q.map((v, i) => SVG('rect', {x: X(i) - bw / 2, y: VY(v), width: bw, height: VH - 4 - VY(v), class: i && c[i] < c[i - 1] ? 'b4' : 'b3'})), SVG('line', {x1: L, x2: W - R, y1: VY(100), y2: VY(100), class: 'lev'}), txt(L - 6, VY(100) + 4, '평소', {'text-anchor': 'end'}), vh);
  const hair = SVG('line', {y1: T, y2: H - B, class: 'hair'}), p1 = SVG('circle', {r: 5, class: 'dot'}), p2 = SVG('circle', {r: 4, class: 'dot avgd'}), tip = el('p', {className: 'tip num'});
  let at = n - 1;
  const show = i => { at = Math.max(0, Math.min(n - 1, i)); for (const l of [hair, vh]) { l.setAttribute('x1', X(at)); l.setAttribute('x2', X(at)); } p1.setAttribute('cx', X(at)); p1.setAttribute('cy', Y(c[at])); p2.setAttribute('cx', X(at)); p2.setAttribute('cy', Y(a[at]));
    tip.replaceChildren(`${ymd(d[at])}${at === n - 1 ? ' (지금)' : ''}`, el('br'), t('i', '', 'key'), '가격 ', t('b', won(c[at])), el('br'), t('i', '', 'key avgk'), '200일 평균 ', t('b', won(a[at])), ...(q.length ? [el('br'), '거래량 ', t('b', `평소의 ${q[at]}%`)] : [])); };
  const go = e => show(Math.round((e.clientX - g.getBoundingClientRect().left - L) / (W - L - R) * (n - 1)));
  g.append(hair, p1, p2); for (const f of [g, vol].filter(Boolean)) { f.onpointermove = go; f.onpointerdown = go; } g.onkeydown = e => { const k = {ArrowLeft: -1, ArrowRight: 1}[e.key]; if (k) { e.preventDefault(); show(at + k); } };
  show(n - 1);
  const every = span < 50 ? 3 : 7, pick = d.map((_, i) => i).filter(i => (n - 1 - i) % every === 0).reverse();
  return [tip, g, vol && [t('p', '거래량: 사고판 양', 'cap'), vol, t('p', '빨강은 오른 때, 파랑은 내린 때예요. 점선은 지난 1년 평균이에요.', 'mut')], t('p', '그림을 손가락으로 짚으면 그날 값이 나와요. 점선으로 된 바닥과 천장은 가격이 자주 멈춘 자리예요.', 'mut'), t('p', fxNote(), 'mut'), el('details', {}, t('summary', '표로 보기'), el('table', {}, el('tr', {}, ['날짜', '가격', '200일 평균', ...(q.length ? ['거래량'] : [])].map(h => t('th', h))), pick.map(i => el('tr', {}, t('td', d[i].slice(2).replaceAll('-', '.')), el('td', {}, cell(c[i])), el('td', {}, cell(a[i])), q.length ? t('td', q[i] + '%') : null))))];
}
/* 0~100 막대. 화면에 그린 값은 모두 옆의 글에도 있다 */
const gauge = (v, marks) => SVG('svg', {viewBox: '0 0 300 34', class: 'gau', 'aria-hidden': 'true'}, SVG('rect', {x: 0, y: 6, width: 300, height: 8, rx: 4, class: 'trk'}), ...marks.flatMap(m => { const e = SVG('text', {x: m * 3, y: 30, 'text-anchor': 'middle'}); e.textContent = m; return [SVG('line', {x1: m * 3, x2: m * 3, y1: 3, y2: 17, class: 'lev'}), e]; }), SVG('circle', {cx: Math.max(7, Math.min(293, v * 3)), cy: 10, r: 7, class: 'dot'}));
const bars = list => { const mx = Math.max(...list.map(x => x[1])); return el('div', {className: 'bars'}, list.map(([l, v, w, k]) => el('div', {}, t('span', l), SVG('svg', {viewBox: '0 0 100 10', preserveAspectRatio: 'none', class: 'bar', 'aria-hidden': 'true'}, SVG('rect', {x: 0, y: 0, width: Math.max(1, v / mx * 100), height: 10, class: k || 'b1'})), t('b', w, 'num')))); };
const ind = (name, val, c, easy, ...body) => shut(sec('ind', el('div', {className: 'hd'}, t('h2', name), t('b', val, 'num val ' + c)), t('p', easy), el('details', {}, t('summary', '왜 이렇게 계산됐나요?'), ...body)));
/* 앞으로의 범위: 왼쪽은 지난 6개월, 오른쪽은 시뮬레이션이 낸 1년 뒤까지의 폭 */
const FH = HZ, later = (d, h) => { const x = new Date(+new Date(d + 'T00:00Z') + h * 7 / 5 * 864e5); return `${x.getUTCFullYear()}년 ${x.getUTCMonth() + 1}월쯤`; };
let fh = '252';
function fanBox(m) {
  if (!m.fan || !m.shape) return null;
  const F = [[0, 1000, 1000, 1000, 1000, 1000], ...m.fan], past = m.shape.c.slice(-43), W = Math.min(innerWidth, 640) - 32, H = 270, L = 46, R = 12, T = 12, B = 26, back = (past.length - 1) * 3, sel = F.find(p => p[0] === +fh), end = F[F.length - 1];
  const all = [...past, ...F.flatMap(p => [p[1], p[5]])], u = unit(), [lo, hi, st] = ticks(Math.min(...all) * u, Math.max(...all) * u);
  const X = d => L + (W - L - R) * (d + back) / (252 + back), Y = v => T + (H - T - B) * (hi - v * u) / (hi - lo), txt = (x, y, v, o = {}) => { const e = SVG('text', {x, y, ...o}); e.textContent = v; return e; };
  const area = (a, b) => 'M' + F.map(p => `${X(p[0]).toFixed(1)} ${Y(p[a]).toFixed(1)}`).join('L') + 'L' + [...F].reverse().map(p => `${X(p[0]).toFixed(1)} ${Y(p[b]).toFixed(1)}`).join('L') + 'Z', line = q => 'M' + q.map(([d, v]) => `${X(d).toFixed(1)} ${Y(v).toFixed(1)}`).join('L');
  const g = SVG('svg', {width: W, height: H, viewBox: `0 0 ${W} ${H}`, class: 'fig', tabindex: 0, role: 'img', 'aria-label': `${sym} 앞으로의 범위. 1년 뒤 열 번 중 여덟 번은 ${about(end[1])}에서 ${about(end[5])} 사이. 좌우 화살표로 기간을 옮길 수 있어요.`});
  for (let k = 0; lo + k * st <= hi + st / 9; k++) { const v = lo + k * st, y = Y(v / u); g.append(SVG('line', {x1: L, x2: W - R, y1: y, y2: y, class: 'grid'}), txt(L - 6, y + 4, usd(v, 0), {'text-anchor': 'end'})); }
  g.append(SVG('path', {d: area(1, 5), class: 'f80'}), SVG('path', {d: area(2, 4), class: 'f50'}), SVG('path', {d: line(F.map(p => [p[0], p[3]])), class: 'fmid'}), SVG('path', {d: line(past.map((v, i) => [(i - past.length + 1) * 3, v])), class: 'price'}), SVG('line', {x1: X(0), x2: X(0), y1: T, y2: H - B, class: 'lev'}),
    txt(X(-back), H - 6, '6개월 전', {'text-anchor': 'start'}), txt(X(0), H - 6, '지금', {'text-anchor': 'middle'}), txt(X(126), H - 6, '6개월 뒤', {'text-anchor': 'middle'}), txt(X(252), H - 6, '1년 뒤', {'text-anchor': 'end'}));
  const hair = SVG('line', {y1: T, y2: H - B, class: 'hair'}), ds = [0, 1].map(() => SVG('circle', {r: 4, class: 'dot'})), tip = el('p', {className: 'tip num'});
  let at = F.indexOf(sel);
  const show = i => { at = Math.max(1, Math.min(F.length - 1, i)); const p = F[at], x = X(p[0]); hair.setAttribute('x1', x); hair.setAttribute('x2', x); ds.forEach((c, k) => { c.setAttribute('cx', x); c.setAttribute('cy', Y(p[k ? 5 : 1])); });
    tip.replaceChildren(`${p[0] < 21 ? `${p[0] / 5}주` : `${Math.round(p[0] / 21)}개월`} 뒤 · ${later(D.M.date, p[0])}`, el('br'), t('i', '', 'sw s50'), '절반은 ', t('b', `${about(p[2])}~${about(p[4])}`), t('small', ` (${aboutK(p[2])}~${aboutK(p[4])})`), el('br'), t('i', '', 'sw s80'), '열 번 중 여덟 번은 ', t('b', `${about(p[1])}~${about(p[5])}`), t('small', ` (${aboutK(p[1])}~${aboutK(p[5])})`)); };
  const go = e => { const d = (e.clientX - g.getBoundingClientRect().left - L) / (W - L - R) * (252 + back) - back; show(F.reduce((b, p, i) => Math.abs(p[0] - d) < Math.abs(F[b][0] - d) ? i : b, 1)); };
  g.append(hair, ...ds); g.onpointermove = go; g.onpointerdown = go; g.onkeydown = e => { const k = {ArrowLeft: -1, ArrowRight: 1}[e.key]; if (k) { e.preventDefault(); show(at + k); } };
  show(at);
  const cv = m.outlook[fh].cover, s = D.M.fan?.funds[sym]?.[fh], as = v => `${about(v)} (${aboutK(v)}), ${pc(v / 1000 - 1, 0)}`, done = [['5', '1주'], ['21', '1개월'], ['63', '3개월'], ['126', '6개월'], ['252', '1년']];
  return sec('', t('h2', `${sym} 앞으로의 범위`), t('p', '정해진 길이 아니에요. 과거처럼 움직인다면 어디쯤 있을지를 10만 번 흉내 내 본 결과예요.'), t('p', `시작은 ${md(D.M.date)} 미국 마감 가격 ${won(1000)}이에요.`), tip, g, t('p', '초록 선은 지난 6개월, 점선은 앞으로의 가운데 값이에요. 진한 곳은 열 번 중 다섯 번, 연한 곳까지는 열 번 중 여덟 번 들어오는 폭이에요. 나머지 두 번은 이 밖으로 나가요.', 'mut'),
    el('div', {className: 'seg thr', role: 'group', ariaLabel: '기간'}, hzOf(m.outlook).map(([k, l]) => el('button', {ariaPressed: String(fh === k), onclick: () => { fh = k; draw(); }}, l + ' 뒤'))),
    row('좋은 경우 (열 번 중 한 번은 이보다 높음)', as(sel[5]), dir(sel[5] - 1000)), row('가운데', as(sel[3]), dir(sel[3] - 1000)), row('나쁜 경우 (열 번 중 한 번은 이보다 낮음)', as(sel[1]), dir(sel[1] - 1000)), row('범위의 폭', `${about(sel[5] - sel[1])} (${aboutK(sel[5] - sel[1])})`), t('p', '앞으로의 원화 금액은 환율이 지금과 같다고 보고 계산했어요. 실제로는 환율에 따라서도 달라져요.', 'mut'),
    t('h3', '이 범위를 믿어도 되나요?'), cv ? t('p', `과거에 이 방식을 썼다면 ${(cv.hit * 100).toFixed(0)}%가 범위 안에 들어왔어요. 80%가 들어오면 딱 맞는 거예요. 겹치지 않는 사례는 ${cv.ep}번이에요.${cv.ep < 30 ? ' 사례가 적어 크게 믿기는 어려워요.' : ''}`) : t('p', '이 종목은 역사가 짧아 과거 시험을 하지 못했어요. QQQ와의 관계로 계산한 값이라 덜 믿을 만해요.'),
    s && t('p', s.n ? `실제로 기록한 예측은 ${s.n}번 중 ${Math.round(s.in80 * s.n)}번이 범위 안에 들어왔어요.` : `${md(D.M.fan.since)}부터 날마다 범위를 기록하고 있어요. 이 기간이 지나면 실제 성적이 나와요.`, 'mut'),
    el('details', {}, t('summary', '왜 멀수록 넓어지나요?'), t('p', '내일 어디 있을지는 짐작하기 쉽지만, 1년 뒤에는 그사이 많은 일이 생길 수 있어요. 날마다 생기는 작은 차이가 쌓여서 폭이 넓어져요.'), calc('과거에 하루 동안 오르내린 폭을 모아요.', '지금 흔들리는 정도에 맞춰 하루씩 이어 붙여 1년 길을 만들어요.', '이 일을 10만 번 되풀이해요.', '10만 개의 끝을 낮은 값부터 줄 세워, 양쪽 끝 10%씩을 뺀 가운데가 연한 부분이에요.'), t('p', '뉴스와 차트 지표는 이 그림에 넣지 않았어요. 과거에 없던 큰 사건이 생기면 범위를 벗어날 수 있어요.', 'mut')),
    el('details', {}, t('summary', '표로 보기'), el('table', {}, el('tr', {}, ['기간', '낮은 쪽', '가운데', '높은 쪽'].map(h => t('th', h))), done.map(([k, l]) => { const p = F.find(q => q[0] === +k); return el('tr', {}, t('td', l + ' 뒤'), [1, 3, 5].map(k => el('td', {}, about(p[k]), t('small', aboutK(p[k]), 'bd2')))); }))));
}
/* 차트 지표 성적표. 통과(ok)한 지표만 확률을 움직인다 */
const SIG = {ma200: ['200일 평균', {up: '평균보다 위', down: '평균보다 아래'}], rsi: ['과열 정도 (RSI)', {up: '너무 내림', mid: '보통', down: '너무 오름'}], volume: ['거래량', {up: '오를 때 활발', mid: '비슷함', down: '내릴 때 활발'}], order: ['평균선 순서', {up: '오르는 순서', mid: '뒤섞임', down: '내리는 순서'}], macd: ['오르는 힘 (MACD)', {up: '커지는 중', down: '작아지는 중'}], band: ['평소 폭 (볼린저 밴드)', {up: '아래로 벗어남', mid: '폭 안에 있음', down: '위로 벗어남'}]};
const GR = {ok: ['통과', 'up'], weak: ['참고용', ''], bad: ['통념과 반대', ''], mid: ['신호 없음', ''], few: ['자료 부족', '']}, pct0 = v => v == null ? '-' : (v * 100).toFixed(0) + '%';
const trust = (g, k) => { const x = g?.now[k]; if (!x) return null; const st = SIG[k][1][x.state], me = pct0(x.h21.up), all = pct0(g.base.h21.up); return el('div', {className: 'past'}, el('div', {className: 'hd'}, t('b', '과거 성적'), t('span', GR[x.grade][0], 'jd ' + GR[x.grade][1])), el('p', {}, `'${st}'일 때 한 달 뒤 오른 비율은 ${me}, 평소는 ${all}였어요.`),
  t('p', {ok: '우연으로 보기 어려운 차이라 확률 계산에 쓸 수 있어요.', weak: '이 정도 차이는 우연히도 생길 수 있어, 앞날을 맞히는 근거로는 쓰지 않아요.', bad: '흔히 알려진 것과 반대로 나왔어요. 확률 계산에는 쓰지 않아요.', mid: '특별한 신호가 아닌 보통 상태예요.', few: '비슷한 때가 20번도 안 되어 판단하기 어려워요.'}[x.grade], 'mut')); };
const calc = (...x) => el('ol', {className: 'calc num'}, x.filter(Boolean).map(v => t('li', v)));
/* 캔들 차트: 일봉과 50·200일 평균, 계산 규칙이 그은 추세선, 앞으로의 세 갈래. 과거 날짜를 고르면 그날 그린 선과 범위를 겹쳐 지금과 비교한다 */
const BACK = [[21, '1개월'], [63, '3개월'], [126, '6개월'], [252, '1년']], FWD = [[0, '안 봄'], [5, '1주'], [21, '1개월'], [63, '3개월'], [126, '6개월'], [252, '1년']];
let back = 126, fwd = 21, cmp = '', HIST = null;
async function hist() { if (!HIST) { const [T, F] = await Promise.all(['data/trend_log.json', 'data/fan_log.json'].map(p => get(p).catch(() => null))); HIST = {T: T || {}, F: F || {}, A: {}}; } return HIST; }
async function pickPast(d) { cmp = d; if (d && !(d in HIST.A)) HIST.A[d] = await get(`analysis/${d}.json`).catch(() => null); draw(); }
/* 선 하나를 차트 위치(일봉 순서)로: 두 점을 로그 가격으로 잇는다. scale은 다른 날 기준 값을 지금 기준으로 바꾸는 배율 */
const lineOf = (K, x, scale = 1) => { const i1 = K.d.indexOf(x.from[0]), i2 = K.d.indexOf(x.to[0]); if (i1 < 0 || i2 < 0) return null; const v1 = x.from[1] * scale, k = i2 > i1 ? Math.log(x.to[1] / x.from[1]) / (i2 - i1) : Math.log(1 + x.slope) / 21; return {i1, i2, at: t => v1 * Math.exp(k * (t - i1)), x}; };
const SG = {resist: ['저항선', 'up'], support: ['지지선', 'dn']};
function pastCheck(K, P, h0) {
  const i = K.d.indexOf(cmp), base = K.c[i], N = K.d.length, gone = N - 1 - i, out = [], now = K.c[N - 1];
  out.push(row(`${md(cmp)} 가격 → 지금`, `${about(base)} → ${about(now)} (${pc(now / base - 1)})`, dir(now - base)));
  const F = HIST.F[cmp]?.[sym];
  if (F) for (const [h, l] of HZ) { const p = F[h]; if (!p) continue; if (gone >= +h) { const v = K.c[i + +h] / base * 1000, in8 = p[0] <= v && v <= p[4], in5 = p[1] <= v && v <= p[3]; out.push(row(`그때 본 ${l} 뒤 범위`, in5 ? '절반 범위 안에 들어옴' : in8 ? '여덟 번 범위 안에 들어옴' : v > p[4] ? '범위보다 위로 벗어남' : '범위보다 아래로 벗어남', in8 ? '' : v > p[4] ? 'up' : 'dn')); } else out.push(row(`그때 본 ${l} 뒤 범위`, `${+h - gone}거래일 남음`)); }
  for (const x of P?.lines || []) { const ln = lineOf(K, x, base / 1000); if (!ln) continue; const s = x.kind === 'resist' ? 1 : -1, tol = Math.exp(K.tol);
    const was = x.broken ? `그때 이미 ${md(x.broken)}에 넘은 선` : null, brk = x.broken ? null : K.c.findIndex((c, t) => t > i && (s > 0 ? c > ln.at(t) * tol : c < ln.at(t) / tol));
    out.push(row(`그때 그은 ${SG[x.kind][0]}`, was || (brk > 0 ? `${md(K.d[brk])}에 ${s > 0 ? '위로 넘음' : '아래로 깸'}` : '아직 유지'), brk > 0 ? SG[x.kind][1] : '')); }
  const A = HIST.A[cmp]?.funds?.[sym]?.chart;
  if (A) { const lv = base * (1 + A.invalid.pct), hit = K.d.findIndex((_, t) => t > i && (A.invalid.pct > 0 ? K.h[t] >= lv : K.l[t] <= lv));
    out.push(row('그때 AI 해석', LEAN[A.lean]), t('p', A.verdict, 'mut'), row(`해석이 틀렸다고 본 선 (${pc(A.invalid.pct)})`, hit > 0 ? `${md(K.d[hit])}에 닿음` : '아직 닿지 않음', hit > 0 ? 'up' : '')); }
  return out;
}
/* 큰 발표 일정(data/events.json). 미국 동부 날짜 기준으로 거래일 수를 어림한다(주말만 뺌) */
const REPO = 'https://github.com/SSONG1013/etf-ai';
const etDay = z => new Date(+at(z) - 5 * 36e5).toISOString().slice(0, 10);
const wdays = (a, b) => { let n = 0; for (let d = new Date(a + 'T12:00Z'); d.toISOString().slice(0, 10) < b; d = new Date(+d + 864e5)) { const w = new Date(+d + 864e5).getUTCDay(); if (w && w < 6) n++; } return n; };
const nextEvents = (days = 60) => (D.E?.events || []).filter(e => +at(e.t) > Date.now() && +at(e.t) - Date.now() < days * 864e5);
function eventNote() { const e = nextEvents(7)[0]; if (!e) return null; const dd = Math.ceil((+at(e.t) - Date.now()) / 864e5); return t('p', `📅 ${dd <= 1 ? '곧' : dd + '일 뒤'}(한국시간 ${kst(e.t)}) ${e.name} · 큰 발표 무렵엔 크게 흔들릴 수 있어요`, 'evn'); }
/* 성적표 공통: AI가 낸 예측과 실제를 '몇 번 중 몇 번 일치'로. keep으로 줄을 고를 수 있다 */
/* 운까지 생각한 실력 범위: k번/n번일 때 진짜 맞히는 비율이 열 번 중 아홉 번 들어오는 폭(윌슨) */
const wil = (k, n) => { if (!n) return null; const z = 1.645, z2 = z * z, p = k / n, mid = (p + z2 / (2 * n)) / (1 + z2 / n), w = z * Math.sqrt(p * (1 - p) / n + z2 / (4 * n * n)) / (1 + z2 / n); return [Math.max(0, mid - w), Math.min(1, mid + w)]; };
const rg = (k, n) => { const r = wil(k, n); return r ? `범위 ${Math.round(r[0] * 100)}~${Math.round(r[1] * 100)}%` : ''; };
function scoreAI(keep = () => true) {
  const SC = D.M.score || {}, op = SC.open?.by?.[sym], fn = D.M.fan?.funds?.[sym]?.['5'], cl5 = D.M.chartlog?.funds?.[sym]?.tot?.['5'];
  const cmp = (n, k, a, w) => { if (!n) return '채점 기다리는 중'; const r = wil(k, n), inR = r && a / n >= r[0] && a / n <= r[1]; return `${n}번 중 ${k}번 일치 (${rg(k, n)}) · 늘 '${w}' ${a}번${inR ? ' → 아직 구별 안 됨' : k > a ? ' → AI가 나음' : ' → AI가 못함'}`; };
  const nm = (n, k) => n ? `${n}번 중 ${k}번 일치 (${rg(k, n)})` : '채점 기다리는 중', pend = (d, h) => d ? `첫 채점 ${later(d, +h)}` : '채점 기다리는 중';
  const Q = D.M.quality;
  const rowsP = [['open', '다음 장 위로·아래로 열릴지', op ? (op[3] != null ? cmp(op[0], op[1], op[3], '위로') : nm(op[0], op[1])) : '채점 기다리는 중', "위로 열릴 확률을 50%보다 높게 말했는데 위로 열렸거나, 낮게 말했는데 아래로 열렸으면 일치. '늘 위로'는 아무 생각 없이 매번 위로 열린다고 말했을 때 맞았을 횟수예요. AI가 이보다 많이 맞혀야 의미가 있어요."],
    ['open', '다음 장 첫 가격이 예상 폭 안', op ? nm(op[0], op[2]) : '채점 기다리는 중', '첫 가격이 열 번 중 여덟 번 폭 안에 들어왔으면 일치'],
    ['range', '1주 뒤 가격이 앞으로의 범위 안', fn?.n ? nm(fn.n, Math.round(fn.in80 * fn.n)) : '채점 기다리는 중', '1주 뒤 가격이 열 번 중 여덟 번 범위 안에 들어왔으면 일치'],
    ...HZ.map(([h, l]) => { const x = SC.up?.[h], b = x?.by?.[sym]; return ['up', `${l} 뒤 오를 확률`, b?.[0] ? (b[2] != null ? cmp(b[0], b[1], b[2], '오른다') : nm(b[0], b[1])) : pend(x?.first, h), "50%보다 높게 말했는데 올랐거나, 낮게 말했는데 내렸으면 일치. '늘 오른다'는 매번 오른다고만 말했을 때 맞았을 횟수예요. 시장은 오를 때가 많아서, AI가 이보다 많이 맞혀야 실력이 있다고 볼 수 있어요."]; }),
    ['chart', '차트 한 달 흐름 (평소보다 강함·약함)', SC.chart?.by?.[sym]?.[0] ? nm(...SC.chart.by[sym]) : pend(SC.chart?.first, 21), '평소 한 달 수익률과 견줘 말한 방향대로 움직였으면 일치'],
    ['chart', '넘은 뒤 다음 멈출 곳까지 닿음 (1주)', cl5?.next_n ? nm(cl5.next_n, cl5.next) : '채점 기다리는 중', '넘을 선을 넘거나 깨질 선을 깬 뒤 1주 안에 다음 멈출 곳에 닿았으면 일치']].filter(r => keep(r[0]));
  if (Q) rowsP.unshift(['data', '자료 검사 (최근 30일)', `${Q.n30}번 중 ${Q.ok30}번 통과${Q.status !== 'ok' ? ` · 오늘 ${Q.status === 'fail' ? '실패' : '확인 필요'}` : ''}`, `날마다 가격 자료를 검사해요: ${Q.checks.map(c => `${c.name} ${c.ok ? '✓' : '✗'} (${c.note})`).join(' / ')}. 실패하면 새 지표를 올리지 않아요.`]);
  const doneP = rowsP.filter(r => /일치/.test(r[2]));
  return [t('h3', 'AI 예측과 실제'), t('p', doneP.length ? `기간이 지난 예측만 채점해요. 지금까지 ${doneP.length}가지가 채점됐어요.` : '아직 기간이 지난 예측이 없어요.', 'mut'),
    t('p', '결과 기간이 겹치는 예측은 하나로 세요. 예를 들어 매일 낸 1개월 예측은 거의 같은 결과를 보니까, 한 번 센 뒤 한 달이 지나야 다음 것을 세요.', 'mut'),
    rowsP.map(([, a, b, how]) => el('details', {className: 'it sc'}, el('summary', {}, el('div', {className: 'row'}, t('span', a), t('b', b, /일치|통과/.test(b) ? 'num' : 'num mut'))), t('p', how, 'mut'))),
    t('p', "범위는 운이 좋았거나 나빴던 것까지 생각했을 때, 진짜 맞히는 비율이 열 번 중 아홉 번 들어오는 폭이에요. 30번쯤 모이기 전에는 폭이 넓어서 판단하기 일러요. '늘 오른다'의 비율이 이 범위 안에 있으면 아직 실력과 운을 구별할 수 없다는 뜻이에요.", 'mut'),
    t('p', '줄을 누르면 일치 기준이 나와요.', 'mut'),
    el('p', {className: 'mut'}, '모든 예측은 날짜별 파일로 저장소에 기록되고, 저장한 시각이 남아 나중에 고칠 수 없어요. ', el('a', {href: `${REPO}/commits/main/analysis`, target: '_blank', rel: 'noopener noreferrer'}, '예측 기록 모두 보기'))];
}
/* 신뢰도 배지(판정 기준은 scripts/chartbt.py에 고정) */
const BG = {mid: ['■ 신호 없음', ''], ok: ['✅ 통과', 'okb'], diff: ['평소와 달랐어요', ''], ref: ['◻ 참고용', ''], few: ['⋯ 사례 부족', ''], bad: ['⚠ 통념과 반대', 'badb']}, bdg = g => t('span', (BG[g] || BG.few)[0], 'bdg ' + (BG[g] || BG.few)[1]);
const STG = {wait: '확인 대기', back: '되돌아옴(가짜 돌파)', thin: '애매함(선 가까이 머묾)', ok: '확인됨', weak: '확인됨(거래량 약함)'};
/* 돌파한 날 앞뒤 1거래일 안의 관련 기사(그 종목에 비중이 있는 산업이나 시장 전체, 좋음·나쁨 판정이 있는 것) */
function newsNear(K, d) { const T = D.T; if (!T) return []; const i = K.d.indexOf(d), lo = K.d[Math.max(0, i - 1)] || d, hi = K.d[Math.min(K.d.length - 1, i + 1)] || d;
  return T.news.filter(x => x.z && x.d >= lo && x.d <= hi && (x.h === 'market' || T.themes.find(g => g.id === x.h)?.on[sym])); }
/* 쉽게 읽기: 이미 계산된 자리(자주 멈춘 천장·바닥, 50·200일 평균, 1년 최고, 추세선)를 가까운 순서로 모아 '~하면 → 여기까지' 문장을 만든다. 숫자를 새로 만들지 않는다 */
function story(m, f) {
  const K = m.candle, N = K.d.length, p = v => pc(v / 1000 - 1), mk = (v, tag, long, nm) => ({v, tag, long, nm, usd: about(v)}), d$ = v => about(v);
  const lines = K.lines.map(x => lineOf(K, x)).filter(Boolean), pk = m.real.peak[1] / m.real.price * 1000;
  const all = [...m.resist.map(([q, k]) => mk(1000 * (1 + q), p(1000 * (1 + q)), `천장 ${d$(1000 * (1 + q))}(${p(1000 * (1 + q))}, ${k}번 막힘)`, `천장 ${k}번 막힘`)), ...m.support.map(([q, k]) => mk(1000 * (1 + q), p(1000 * (1 + q)), `바닥 ${d$(1000 * (1 + q))}(${p(1000 * (1 + q))}, ${k}번 멈춤)`, `바닥 ${k}번 멈춤`)),
    ...[[K.m50[N - 1], '50일 평균'], [K.m200[N - 1], '200일 평균']].filter(([v]) => v).map(([v, l]) => mk(v, p(v), `${l}선 ${d$(v)}(${p(v)})`, l)),
    pk > 1003 ? mk(pk, p(pk), `1년 최고 ${d$(pk)}(${p(pk)})`, '1년 최고') : null, ...lines.filter(l => !l.x.broken).map(l => mk(l.x.now, p(l.x.now), `${l.x.kind === 'resist' ? '저항선' : '지지선'} ${d$(l.x.now)}(${p(l.x.now)})`, l.x.kind === 'resist' ? '저항선' : '지지선'))].filter(Boolean);
  /* 매물대: 많이 사고판 가격대가 기존 자리와 1% 안이면 그 자리에 덧붙이고, 아니면 새 자리로 넣는다 */
  for (const [v] of K.profile?.top || []) { const hit = all.find(x => Math.abs(x.v / v - 1) < .01); if (hit) { hit.long += ' · 많이 사고판 가격대'; hit.nm += '·매물대'; } else all.push(mk(v, p(v), `많이 사고판 가격대 ${d$(v)}(${p(v)})`, '매물대')); }
  const merge = a => a.reduce((o, x) => { const y = o[o.length - 1]; if (y && Math.abs(x.v / y.v - 1) < .004) { y.long += `과 ${x.long}`; y.nm += '·' + x.nm; return o; } o.push({...x}); return o; }, []);
  const up = merge(all.filter(x => x.v > 1001).sort((a, b) => a.v - b.v)).slice(0, 3), dn = merge(all.filter(x => x.v < 999).sort((a, b) => b.v - a.v)).slice(0, 3);
  const calls = [], when = FWD.find(z => z[0] === (f || 21))[1], fan = (m.fan || []).find(q => q[0] === (f || 21));
  if (up[0]) calls.push({k: 'up', v: up[0].v, short: `① ${up[0].tag} 넘으면 → ${up[1] ? up[1].tag + '까지' : '막힌 자리 없음'}`, long: `① 위로 가는 길: ${up[0].long} 위로 올라서면 → ${up[1] ? `${up[1].long}까지 길이 열려요.` : '그 위로는 자주 막힌 자리가 없어요.'}${up[2] ? ` 거기도 넘으면 그다음은 ${up[2].long} 쪽이에요.` : ''}`});
  else calls.push({k: 'up', v: 1000, short: '① 위에 막힌 자리 없음', long: '① 위로 가는 길: 위쪽에는 자주 막힌 자리가 없어요. 지금이 1년 중 가장 높은 쪽이에요.'});
  if (up[0] && dn[0]) calls.push({k: 'mid', v: (up[0].v + dn[0].v) / 2, short: `② ${dn[0].tag}~${up[0].tag} 사이 → 쉬어 가요`, long: `② 옆으로 쉬는 길: ${dn[0].usd}(${dn[0].tag})와 ${up[0].usd}(${up[0].tag}) 사이(폭 ${((up[0].v / dn[0].v - 1) * 100).toFixed(1)}%)에서 오르내리면 → 아직 방향을 정하지 못한 거예요. 둘 중 하나를 확실히 넘을 때까지 쉬어 가는 구간이에요.`});
  if (dn[0]) calls.push({k: 'dn', v: dn[0].v, short: `③ ${dn[0].tag} 깨지면 → ${dn.slice(1).map(x => x.tag).join(', ') || '받침 없음'}`, long: `③ 아래로 가는 길: ${dn[0].long} 아래로 내려가면 → ${dn[1] ? `${dn[1].long}에서 멈출 수 있어요.` : '그 아래로는 자주 멈춘 자리가 없어요.'}${dn[2] ? ` 거기도 깨지면 그다음은 ${dn[2].long} 쪽이에요.` : ''}`});
  const force = b => b == null ? '' : ` 그날 거래량은 평소의 ${b}%로 ${b >= 150 ? '힘이 많이 실린' : b >= 110 ? '힘이 꽤 실린' : b < 90 ? '조용한(힘이 약한)' : '보통 힘의'} 넘음이에요.`;
  const brk = lines.filter(l => l.x.broken && l.i2 >= N - 60).map(l => { const r = l.x.kind === 'resist', fall = l.x.slope < 0;
    return {k: 'past', i: l.i2, v: l.at(l.i2), short: `${md(l.x.broken)} ${r ? (fall ? '내려가던 선 위로 넘음' : '오르던 천장선 넘음') : (fall ? '내려가던 바닥선 깸' : '오르던 바닥선 깸')}${l.x.bvol != null ? ` (거래량 ${l.x.bvol}%)` : ''}`,
      long: `${md(l.x.broken)}, ${r ? (fall ? '내려가던 선을 위로 넘었어요 = 떨어지던 힘이 약해졌다는 신호예요' : '올라가던 천장선까지 넘었어요 = 오르는 힘이 더 세졌다는 신호예요') : (fall ? '내려가던 바닥선마저 깼어요 = 내리는 힘이 더 세졌다는 신호예요' : '올라가던 바닥선 아래로 내려갔어요 = 오르던 힘이 약해졌다는 신호예요')}.${force(l.x.bvol)}${l.x.stage ? ` 돌파 확인: 2일 유지 ${l.x.stage === 'back' ? '✗ (선 안쪽으로 다시 들어옴)' : l.x.stage === 'thin' ? '△ (바깥이지만 선에 너무 가까움)' : l.x.stage === 'wait' ? '(기다리는 중)' : '✓'} · 거래량 150% 이상 ${l.x.bvol >= 150 ? '✓' : '✗'} → ${STG[l.x.stage]}.` : ''}`, stage: l.x.stage, kind: l.x.kind, d: l.x.broken}; });
  const v = K.v[N - 1], g200 = K.m200[N - 1] ? K.m200[N - 1] / 1000 - 1 : null;
  const where = `${g200 == null ? '' : `가격은 200일 평균선보다 ${(Math.abs(g200) * 100).toFixed(1)}% ${g200 > 0 ? '아래' : '위'}에 있어요. `}머리 위 가까운 자리: ${up[0]?.long || '없음'} · 발밑: ${dn[0]?.long || '없음'}`;
  const vol = `오늘 거래량은 평소의 ${v}%예요. ${v < 70 ? '조용한 편이라 움직임에 힘이 아직 덜 실렸어요.' : v > 130 ? '평소보다 북적여서 움직임에 힘이 실렸어요.' : '평소와 비슷해요.'}`;
  const sim = fan ? `시뮬레이션으로 본 ${when} 뒤: 위쪽 경우 ${p(fan[4])}, 가운데 ${p(fan[3])}, 아래쪽 경우 ${p(fan[2])}예요.` : '';
  const spikes = (K.spikes || []).filter(([d]) => K.d.indexOf(d) >= N - 126).slice(-4).reverse();
  return {calls: [...brk.slice(0, 1), ...calls], where, vol, sim, spikes, up, dn};
}
/* 말풍선: 글상자와 짚는 선. big이면 긴 글을 여러 줄로, 아니면 짧은 한 줄.
   자리: 위로 가는 길은 위쪽, 아래로 가는 길은 아래쪽, 쉬는 길은 그 사이, 지난 일은 그 지점 근처에 두고 선으로 잇는다 */
const CTX = document.createElement('canvas').getContext('2d'), tw = (s, fs, wt = 500) => { CTX.font = `${wt} ${fs}px ${getComputedStyle(document.body).fontFamily}`; return Math.max(CTX.measureText(s).width * 1.06 + 2, [...s].reduce((v, ch) => v + fs * (/[\u3131-\uD79D\u2460-\u24FF]/.test(ch) ? 1.0 : /[A-Z%$]/.test(ch) ? .68 : .6), 0)); }; // 웹 글꼴을 캔버스가 못 읽을 때를 대비해 글자 수로도 어림해 큰 값을 쓴다 // 글꼴 차이로 넘치지 않게 조금 넉넉히
function bubbles(g, S, X, Y, box, big) { /* 큰 창이라도 폭이 좁으면 짧은 말풍선을 쓴다 */
  const wide = big && box.r - box.l >= 560; big = wide; const fs = big ? 13 : 11, lh = fs * 1.35, pad = 7, maxW = big ? Math.min(420, (box.r - box.l) * .5) : (box.r - box.l) * .9;
  const wrap = s => { if (!big) return [s]; const out = []; let cur = ''; for (const w of s.split(' ')) { const nx = cur ? cur + ' ' + w : w; if (tw(nx, fs) > maxW - pad * 2 && cur) { out.push(cur); cur = w; } else cur = nx; } return [...out, cur]; };
  const items = S.calls.filter(c => c.k === 'past').map(c => { const ls = wrap(big ? c.long : c.short); return {c, ls, w: Math.min(box.r - box.l, Math.max(...ls.map(l => tw(l, fs))) + pad * 2), h: ls.length * lh + 8, ax: c.i != null ? X(c.i) : box.now, ay: Y(c.v)}; });
  if (big && items.reduce((v, b) => v + b.h + 5, 0) > box.b - box.t - 4) return bubbles(g, S, X, Y, {...box, r: Math.min(box.r, box.l + 520)}, false); // 긴 글이 다 들어가지 않으면 짧은 말풍선으로
  const order = {past: 0, up: 1, mid: 2, dn: 3}; items.sort((a, b) => order[a.c.k] - order[b.c.k]);
  const top = items.filter(b => b.c.k !== 'dn'), bot = items.filter(b => b.c.k === 'dn');
  let y = box.t; for (const b of top) { b.y = y; y += b.h + 5; }
  const topEnd = y; y = box.b; for (const b of bot.reverse()) { b.y = y - b.h; y -= b.h + 5; }
  /* 위아래 글상자가 겹치면 아래 것을 옆으로 비킨다. 옆에 자리가 없으면 위 것들 바로 밑에 둔다 */
  const side = Math.max(0, ...top.filter(b => b.c.k !== 'past').map(b => b.w)) + 10;
  for (const b of bot) if (b.y < topEnd) { if (box.l + 4 + side + b.w <= box.r) b.dx = side; else b.y = topEnd; }
  for (const b of items) { const cls = b.c.k, x = cls === 'past' ? Math.max(box.l, Math.min(b.ax - b.w / 2, box.r - b.w)) : box.l + 4 + (b.dx || 0);
    const ex = Math.max(x, Math.min(b.ax, x + b.w)), ey = b.ay < b.y ? b.y : b.ay > b.y + b.h ? b.y + b.h : b.y + b.h / 2;
    g.append(SVG('line', {x1: ex, y1: ey, x2: b.ax, y2: b.ay, class: 'bbl ' + cls}), SVG('circle', {cx: b.ax, cy: b.ay, r: 3, class: 'bbd ' + cls}), SVG('rect', {x, y: b.y, width: b.w, height: b.h, rx: 6, class: 'bbx ' + cls}));
    const tx = SVG('text', {x: x + pad, y: b.y + 3 + fs, class: 'bbt ' + (big ? 'b' : 's')}); b.ls.forEach((l, k) => { const sp = SVG('tspan', {x: x + pad, dy: k ? lh : 0}); sp.textContent = l; tx.append(sp); }); g.append(tx); }
}
/* 캔들 차트 그림 하나. big이면 큰 창용 */
function plot(m, W, H, big) {
  /* 확대: zv는 보이는 거래일 수(0이면 고른 기간 그대로), zo는 오른쪽 끝에서 과거로 옮긴 거래일 수 */
  const K = m.candle, N = K.d.length, n = Math.max(8, Math.min(zv || Math.min(back, N), N)), off = Math.max(0, Math.min(zo, N - n)), E = N - 1 - off, s0 = E - n + 1, f = off ? 0 : fwd, zoomed = !!(zv || off), L = 46, T = 14, B = 26, u = unit(), wide = big && W >= 560;
  const ci = cmp ? K.d.indexOf(cmp) : -1, P = ci >= 0 ? HIST?.T[cmp]?.[sym] : null, pf = ci >= 0 ? HIST?.F[cmp]?.[sym] : null, pb = ci >= 0 ? K.c[ci] / 1000 : 1;
  const fan = f ? [[0, 1000, 1000, 1000, 1000, 1000], ...(m.fan || []).filter(p => p[0] <= f)] : [];
  const lines = K.lines.map(x => lineOf(K, x)).filter(Boolean), pl = (P?.lines || []).map(x => lineOf(K, x, pb)).filter(Boolean);
  const ext = ln => ln.x.broken ? ln.i2 : N - 1 + Math.min(f, K.reach), A = D.L.funds[sym].chart, ai = K.d.indexOf(D.L.date), inv = ai >= 0 ? K.c[ai] * (1 + A.invalid.pct) : null;
  const near = [[m.resist[0], '천장'], [m.support[0], '바닥']].filter(([z]) => z).map(([[p, k], l]) => [1000 * (1 + p), `자주 멈춘 ${l} ${k}번`]);
  const pfan = pf ? [[0, [1000, 1000, 1000, 1000, 1000]], ...HZ.map(([h]) => [+h, pf[h]]).filter(([h, p]) => p && ci + h <= N - 1 + f)].map(([h, p]) => [ci + h, p.map(v => v * pb)]) : [];
  const S = story(m, f);
  /* 오른쪽 가격 이름표 칸: 휴대폰은 '① $687'처럼 짧게, 넓은 큰 창은 역할과 이름까지. 칸 폭은 가장 긴 이름표에 맞춘다 */
  const LBL = [['넘을 선', '다음 멈출 곳', '그다음'], ['깨질 선', '다음 멈출 곳', '그다음']], fz = big ? 12 : 10.5;
  const refs = [...S.up.map((x, k) => [x, k, 'up']), ...S.dn.map((x, k) => [x, k, 'dn'])], tagOf = (x, k, c) => wide ? `${c === 'up' ? '①' : '③'} ${LBL[c === 'up' ? 0 : 1][k]} ${x.usd} ${x.nm}` : `${c === 'up' ? '①' : '③'} ${x.usd}`;
  const tags = [...refs.map(([x, k, c]) => tagOf(x, k, c)), `지금 ${about(1000)}`], R = Math.min(wide ? 300 : 84, Math.max(...tags.map(z => tw(z, fz, 700))) + 18);
  /* 세로 범위: 초안처럼 세 갈래 기준선에 맞춰 좁게 잡아 선 사이를 넓힌다(벗어난 캔들은 잘림). 앞으로 범위나 추세선을 켜면 그것도 넣는다 */
  const refsV = [...S.up, ...S.dn].map(x => x.v), recent = [];
  const ch = [...K.l.slice(s0, E + 1), ...K.h.slice(s0, E + 1)], cmin = Math.min(...ch), cmax = Math.max(...ch);
  const vis = zoomed ? [...ch, ...refsV.filter(v => v > cmin * .97 && v < cmax * 1.03)] : refsV.length ? [...refsV, ...recent, 1000, ...(ly.fan ? fan.flatMap(p => [p[1], p[5]]) : []), ...(ly.inv && inv ? [inv] : [])] : [...K.l.slice(s0), ...K.h.slice(s0), ...K.m50.slice(s0), ...K.m200.slice(s0), ...fan.flatMap(p => [p[1], p[5]]), ...near.map(z => z[0]), inv, ...S.calls.map(c => c.v), ...pfan.flatMap(([, p]) => [p[0], p[4]]).filter((_, k) => pfan[k >> 1]?.[0] >= s0)].filter(v => v != null);
  const lo0 = Math.min(...vis), hi0 = Math.max(...vis), padv = (hi0 - lo0) * (refsV.length && !zoomed ? .14 : .08), [lo, hi, st] = ticks((lo0 - padv) * u, (hi0 + padv) * u), span = n + f;
  const X = i => L + (W - L - R) * (i - s0 + .5) / span, Y = v => T + (H - T - B) * (hi - v * u) / (hi - lo), txt = (x, y, v, o = {}) => { const e = SVG('text', {x, y, ...o}); e.textContent = v; return e; };
  const id = big ? 'pb' : 'pa', g = SVG('svg', {width: W, height: H, viewBox: `0 0 ${W} ${H}`, class: 'fig cdl', tabindex: 0, role: 'img', 'aria-label': `${sym} 캔들 차트. 지금 모양: ${K.shape.name}. ${S.calls.map(c => c.long).join(' ')}`});
  g.append(SVG('defs', {}, SVG('clipPath', {id}, SVG('rect', {x: L, y: T, width: W - L - R, height: H - T - B}))));
  for (let k = 0; lo + k * st <= hi + st / 9; k++) { const v = lo + k * st, y = Y(v / u); g.append(SVG('line', {x1: L, x2: W - R, y1: y, y2: y, class: 'grid'}), txt(L - 6, y + 4, usd(v, 0), {'text-anchor': 'end'})); }
  const marks = (n <= 30 || W - L - R < 300 ? [0, .5, 1] : big && W >= 560 ? [0, .2, .4, .6, .8, 1] : [0, .33, .67, 1]).filter(q => !f || q < 1);
  marks.forEach((q, j) => { const i = s0 + Math.round(q * (n - 1)); g.append(txt(X(i), H - 6, n <= 70 ? md(K.d[i]) : `${K.d[i].slice(2, 4)}년 ${+K.d[i].slice(5, 7)}월`, {'text-anchor': j === 0 ? 'start' : j === marks.length - 1 && !f ? 'end' : 'middle'})); });
  if (f) g.append(SVG('line', {x1: X(N - 1) + 4, x2: X(N - 1) + 4, y1: T, y2: H - B, class: 'hair'}), txt(X(N - 1 + f), H - 6, `${FWD.find(z => z[0] === f)[1]} 뒤`, {'text-anchor': 'end'}));
  const P_ = SVG('g', {'clip-path': `url(#${id})`}); g.append(P_);
  const area = (pts, a, b) => 'M' + pts.map(([i, p]) => `${X(i).toFixed(1)} ${Y(p[a]).toFixed(1)}`).join('L') + 'L' + [...pts].reverse().map(([i, p]) => `${X(i).toFixed(1)} ${Y(p[b]).toFixed(1)}`).join('L') + 'Z';
  if (pfan.length > 1 && ly.fan) P_.append(SVG('path', {d: area(pfan, 0, 4), class: 'pf80'}), SVG('path', {d: area(pfan, 1, 3), class: 'pf50'}));
  if (fan.length > 1 && ly.fan) { const pts = fan.map(p => [N - 1 + p[0], [p[1], p[2], p[3], p[4], p[5]]]); P_.append(SVG('path', {d: area(pts, 0, 4), class: 'f80'}), SVG('path', {d: area(pts, 1, 3), class: 'f50'})); }
  const path = (a, i0) => a.map((v, k) => v == null ? '' : `${a[k - 1] == null ? 'M' : 'L'}${X(i0 + k).toFixed(1)} ${Y(v).toFixed(1)}`).join('');
  P_.append(SVG('path', {d: path(K.m200.slice(s0, E + 1), s0), class: 'm200 soft'}), SVG('path', {d: path(K.m50.slice(s0, E + 1), s0), class: 'm50 soft'}));
  const bw = Math.max(1, (W - L - R) / span * .68);
  for (let i = s0; i <= E; i++) { const up = K.c[i] >= K.o[i], x = X(i); P_.append(SVG('line', {x1: x, x2: x, y1: Y(K.h[i]), y2: Y(K.l[i]), class: up ? 'wk u' : 'wk d'}), SVG('rect', {x: x - bw / 2, width: bw, y: Y(Math.max(K.o[i], K.c[i])), height: Math.max(1, Math.abs(Y(K.o[i]) - Y(K.c[i]))), class: up ? 'bd u' : 'bd d'})); }
  for (const ln of pl) { const a = Math.max(ln.i1, s0), b = N - 1 + Math.min(f, K.reach); if (b > a) P_.append(SVG('line', {x1: X(a), y1: Y(ln.at(a)), x2: X(b), y2: Y(ln.at(b)), class: 'tl old'})); }
  if (ci >= s0) P_.append(SVG('line', {x1: X(ci), x2: X(ci), y1: T, y2: H - B, class: 'cmpl'}), txt(X(ci) + 4, H - B - 6, `${md(cmp)} 그림`, {class: 'zt'}));
  /* 최근 60거래일 안에 넘은 추세선은 '지난 일' 문장이 가리키는 선이라 기본으로 그린다. 나머지 추세선은 '추세선·번호'를 켜야 보인다 */
  const fresh = ln => ln.x.broken && ln.i2 >= N - 60;
  for (const ln of lines.filter(l => ly.tl || fresh(l))) { const [, c0] = SG[ln.x.kind], c = c0 + (fresh(ln) ? (hl === 'past' ? ' hi' : hl ? ' dim' : '') : ''), a = Math.max(ln.i1, s0), b = Math.min(ln.i2, N - 1), e = ext(ln);
    if (b > a) P_.append(SVG('line', {x1: X(a), y1: Y(ln.at(a)), x2: X(b), y2: Y(ln.at(b)), class: 'tl ' + c}));
    if (e > b) P_.append(SVG('line', {x1: X(b), y1: Y(ln.at(b)), x2: X(e), y2: Y(ln.at(e)), class: 'tl ' + c + ' ext'}));
    if (ln.x.broken && ln.i2 >= s0 && ln.i2 <= E) { const by = Y(ln.at(ln.i2)), lift = ln.x.kind === 'resist' ? 1 : -1; P_.append(SVG('circle', {cx: X(ln.i2), cy: by, r: 7, class: 'brk ' + c, 'stroke-width': ln.x.bvol >= 150 ? 4.5 : ln.x.bvol >= 110 ? 3 : 1.5}), txt(X(ln.i2), by + lift * 22, `${+ln.x.broken.slice(5, 7)}/${+ln.x.broken.slice(8)}`, {class: 'brkt ' + c, 'text-anchor': 'middle'})); }
    ln.x.touch.forEach(([d, v], k) => { const i = K.d.indexOf(d); if (i < s0) return; const y = Y(v) + (ln.x.kind === 'resist' ? -13 : 13); P_.append(SVG('circle', {cx: X(i), cy: y, r: 7, class: 'pv ' + c}), txt(X(i), y + 4, k + 1, {class: 'pvt', 'text-anchor': 'middle'})); }); }
  if (inv != null && ly.inv) P_.append(SVG('line', {x1: X(N - 1), x2: X(N - 1 + Math.max(f, 3)), y1: Y(inv), y2: Y(inv), class: 'inv'}));
  /* 큰 발표 일정: 세로 점선과 짧은 이름. 앞으로의 날짜는 주말을 뺀 거래일로 어림한다 */
  let evx = -99; /* 이름이 겹치면 선만 그린다(이름은 아래 '다가오는 큰 발표'에) */
  for (const e of D.E?.events || []) { const d = etDay(e.t), i = d <= K.d[N - 1] ? K.d.indexOf(d) : N - 1 + wdays(K.d[N - 1], d); if (i < s0 || i > E + f || i < 0) continue;
    P_.append(SVG('line', {x1: X(i), x2: X(i), y1: T + 14, y2: H - B, class: 'evl ' + e.k}));
    if (X(i) - evx > e.short.length * 11 + 6 && X(i) < W - R - 120) { P_.append(txt(X(i), H - B - 4, e.short, {class: 'evt', 'text-anchor': 'middle'})); evx = X(i); } }
  /* 매물대: 오른쪽 끝에서 왼쪽으로 뻗는 가로 막대. 많이 사고판 칸은 진하게 */
  const pr = K.profile; if (pr && ly.vp) { const bh = (pr.hi - pr.lo) / pr.bins.length, wmax = (W - L - R) * (big ? .16 : .2), tops = new Set((pr.top || []).map(([v]) => Math.round((v - pr.lo) / bh - .5)));
    pr.bins.forEach((b, k) => { const y1 = Y(pr.lo + bh * (k + 1)), y2 = Y(pr.lo + bh * k); P_.append(SVG('rect', {x: (f ? X(N - 1) - 4 : W - R) - b / 100 * wmax, y: y1 + .5, width: b / 100 * wmax, height: Math.max(1, y2 - y1 - 1), class: tops.has(k) ? 'vp top' : 'vp'})); }); }
  /* 거래량이 평소의 2배를 넘은 날 */
  for (const [d, v] of ly.spk ? K.spikes || [] : []) { const i = K.d.indexOf(d); if (i >= s0) g.append(txt(X(i), Math.max(T + 10, Y(K.h[i]) - 6), '⚡', {class: 'spk', 'text-anchor': 'middle'})); }
  const ends = f ? [[fan[fan.length - 1][4], 1, 'up'], [fan[fan.length - 1][3], 2, ''], [fan[fan.length - 1][2], 3, 'dn']] : [];
  /* 세 갈래의 기준선: 넘을 선·깨질 선은 굵은 실선, 다음 멈출 곳은 --, 그다음은 ··. 넘을 선 위는 빨강, 사이는 회색, 깨질 선 아래는 파랑 구역 */
  const dim = k => hl && hl !== k ? ' dim' : '', top_ = T, bot_ = H - B, ug = S.up[0], dg = S.dn[0];
  const ZG = SVG('g', {'clip-path': `url(#${id})`}); g.insertBefore(ZG, P_);
  if (ug) ZG.append(SVG('rect', {x: L, y: top_, width: W - L - R, height: Math.max(0, Y(ug.v) - top_), class: 'zu' + dim('up')}));
  if (ug && dg) ZG.append(SVG('rect', {x: L, y: Y(ug.v), width: W - L - R, height: Math.max(0, Y(dg.v) - Y(ug.v)), class: 'zm' + dim('mid')}));
  if (dg) ZG.append(SVG('rect', {x: L, y: Y(dg.v), width: W - L - R, height: Math.max(0, bot_ - Y(dg.v)), class: 'zd' + dim('dn')}));
  for (const [x, k, c] of refs) P_.append(SVG('line', {x1: L, x2: W - R, y1: Y(x.v), y2: Y(x.v), class: `ref ${c} r${k}${dim(c)}`}));
  if (f) for (const [x, c] of [[S.up[1] || S.up[0], 'up'], [S.dn[1] || S.dn[0], 'dn']]) if (x) g.append(SVG('path', {d: `M${X(N - 1) + 4} ${Y(1000)}L${X(N - 1 + Math.max(3, f * .6))} ${Y(x.v)}`, class: `scn ${c}${dim(c)}`, 'marker-end': `url(#ar${c}${id})`}));
  g.querySelector('defs').append(...['up', 'dn'].map(c => SVG('marker', {id: `ar${c}${id}`, viewBox: '0 0 10 10', refX: 9, refY: 5, markerWidth: 7, markerHeight: 7, orient: 'auto-start-reverse'}, SVG('path', {d: 'M0 0L10 5L0 10z', class: 'am ' + c}))));
  if (!off) g.append(SVG('circle', {cx: X(N - 1), cy: Y(1000), r: 4.5, class: 'nowd'}));
  /* 가격축 이름표: 차트 밖 오른쪽 칸에 선 높이로 붙인다. 넘을 선·깨질 선은 꽉 찬 상자, 다음 멈출 곳은 테두리만. 겹치면 위아래로 비키고 짧은 선으로 잇는다 */
  const hh = fz + 7, lab = [...refs.map(([x, k, c]) => ({c, k, y: Y(x.v), s: tagOf(x, k, c)})), ...(off ? [] : [{c: 'now', k: 0, y: Y(1000), s: `지금 ${about(1000)}`}])].filter(a => a.y >= T && a.y <= H - B).sort((a, b) => a.y - b.y);
  lab.forEach((a, k) => { a.ty = Math.max(T - 2, a.y - hh / 2); if (k && a.ty < lab[k - 1].ty + hh + 2) a.ty = lab[k - 1].ty + hh + 2; });
  for (let k = lab.length - 1; k >= 0; k--) { const lim = k === lab.length - 1 ? H - B - hh / 2 : lab[k + 1].ty - hh - 2; if (lab[k].ty > lim) lab[k].ty = lim; }
  const x0 = W - R + 8;
  for (const a of lab) { const w = tw(a.s, fz, 700) + 10, cls = a.c === 'now' ? 'now' : `${a.c} r${a.k}${dim(a.c)}`;
    g.append(SVG('path', {d: `M${W - R} ${a.y}L${x0 - 2} ${a.ty + hh / 2}`, class: 'tagl ' + (a.c === 'now' ? 'now' : a.c)}), SVG('rect', {x: x0, y: a.ty, width: w, height: hh, rx: 4, class: 'chip ' + cls}), txt(x0 + 5, a.ty + hh - 4.5, a.s, {class: `chipt ${big ? 'b' : 's'} ${a.k ? 'o ' + a.c : ''}`})); }
  if (ly.past) bubbles(g, S, X, Y, {l: L + 2, r: X(N - 1) - 8, t: T + 20, b: H - B - 4, now: X(N - 1)}, big);
  /* 거래량 */
  const VH = big ? 90 : 64, vtop = Math.max(150, ...K.v.slice(s0, E + 1)), VY = v => 4 + (VH - 8) * (1 - v / vtop), vol = SVG('svg', {width: W, height: VH, viewBox: `0 0 ${W} ${VH}`, class: 'fig', 'aria-hidden': 'true'}), vh = SVG('line', {y1: 0, y2: VH, class: 'hair'});
  for (let i = s0; i <= E; i++) vol.append(SVG('rect', {x: X(i) - bw / 2, y: VY(K.v[i]), width: bw, height: VH - 4 - VY(K.v[i]), class: K.c[i] >= K.o[i] ? 'b3' : 'b4'}));
  vol.append(SVG('line', {x1: L, x2: W - R, y1: VY(100), y2: VY(100), class: 'lev'}), txt(L - 6, VY(100) + 4, '평소', {'text-anchor': 'end'}), vh);
  const hair = SVG('line', {y1: T, y2: H - B, class: 'hair'}), tip = el('p', {className: 'tip num'});
  let at = E;
  const show = i => { at = Math.max(s0, Math.min(E, i)); for (const l of [hair, vh]) { l.setAttribute('x1', X(at)); l.setAttribute('x2', X(at)); }
    tip.replaceChildren(`${ymd(K.d[at])}${at === N - 1 ? ' (지금)' : ''}`, el('br'), `시작 ${about(K.o[at])} · 높음 ${about(K.h[at])} · 낮음 ${about(K.l[at])}`, el('br'), '마감 ', t('b', `${about(K.c[at])} (${aboutK(K.c[at])})`), el('br'), t('i', '', 'key k50'), `50일 평균 ${K.m50[at] ? about(K.m50[at]) : '-'}  `, t('i', '', 'key k200'), `200일 평균 ${K.m200[at] ? about(K.m200[at]) : '-'}`, el('br'), `거래량 평소의 ${K.v[at]}%`); };
  const go = e => show(Math.round(s0 + (e.clientX - g.getBoundingClientRect().left - L) / (W - L - R) * span - .5));
  g.append(hair); g.onkeydown = e => { const k = {ArrowLeft: -1, ArrowRight: 1}[e.key]; if (k) { e.preventDefault(); show(at + k); } else if (e.key === '+' || e.key === '=') zoomBy(1 / 1.5); else if (e.key === '-') zoomBy(1.5); };
  show(E);
  return {g, vol, tip, S, ends, lines, inv, A, geo: {s0, n, E, N, span, L, R, W, go, show}};
}
let zoom = false, hl = '', zv = 0, zo = 0, zraf = 0;
/* 확대·옮기기: 보이는 거래일 수를 바꾸되 손가락(마우스) 아래 날짜는 그 자리에 둔다 */
function zoomBy(k, fr = 1, geo = document.querySelector('.cbox')?.__geo) {
  if (!geo) return;
  const nn = Math.max(8, Math.min(geo.N, Math.round(geo.n * k))), ic = geo.s0 + fr * (geo.n - 1), s0 = Math.round(ic - fr * (nn - 1)), E = Math.min(geo.N - 1, Math.max(nn - 1, s0 + nn - 1));
  zv = nn; zo = geo.N - 1 - E; if (nn >= Math.min(back, geo.N) && !zo) zv = 0; redraw();
}
function panBy(days, geo) { if (!geo) return; if (!zv) zv = geo.n; zo = Math.max(0, Math.min(geo.N - geo.n, zo + days)); redraw(); }
function redraw() { cancelAnimationFrame(zraf); zraf = requestAnimationFrame(() => document.querySelectorAll('.cbox').forEach(fill)); }
const zinfo = geo => `보이는 기간: ${md(D.M.funds[sym].candle.d[geo.s0])} ~ ${md(D.M.funds[sym].candle.d[geo.E])} (${geo.n}거래일)${zv || zo ? ' · 확대 중' : ''}`;
function fill(box) { const Z = plot(box.__m, box.__w, box.__h, box.__big); box.__geo = Z.geo; box.querySelector('.zview').replaceChildren(Z.g, Z.vol, Z.tip); box.querySelector('.zinfo').textContent = zinfo(Z.geo); return Z; }
/* 차트 상자: 휠·두 손가락으로 확대, 옆으로 끌어 옮기기, 짚으면 그날 값. 상자는 그대로 두고 안의 그림만 바꾼다 */
function cbox(m, W, H, big) {
  const box = el('div', {className: 'cbox'}, el('div', {className: 'zbar'}, el('button', {ariaLabel: '확대', title: '확대', onclick: () => zoomBy(1 / 1.5, 1, box.__geo)}, '＋'), el('button', {ariaLabel: '축소', title: '축소', onclick: () => zoomBy(1.5, 1, box.__geo)}, '－'), el('button', {ariaLabel: '처음대로', title: '처음대로', onclick: () => { zv = 0; zo = 0; redraw(); }}, '↺')), el('div', {className: 'zview'}), el('p', {className: 'zinfo mut'}));
  Object.assign(box, {__m: m, __w: W, __h: H, __big: big}); const Z = fill(box);
  const view = box.querySelector('.zview'), pts = new Map(); let drag = null, pinch = null;
  const fr = x => { const g = box.__geo, r = view.querySelector('svg').getBoundingClientRect(); return Math.max(0, Math.min(1, ((x - r.left - g.L) / (g.W - g.L - g.R) * g.span - .5) / Math.max(1, g.n - 1))); };
  view.addEventListener('wheel', e => { if (!e.ctrlKey && Math.abs(e.deltaX) > Math.abs(e.deltaY)) { e.preventDefault(); panBy(Math.round(e.deltaX / 20), box.__geo); return; } e.preventDefault(); zoomBy(e.deltaY < 0 ? 1 / 1.2 : 1.2, fr(e.clientX), box.__geo); }, {passive: false});
  view.addEventListener('pointerdown', e => { pts.set(e.pointerId, e.clientX); if (pts.size === 1) drag = {x: e.clientX, moved: false}; if (pts.size === 2) { const [a, b] = [...pts.values()]; pinch = {d: Math.abs(a - b) || 1, n: box.__geo.n, f: fr((a + b) / 2)}; drag = null; } box.__geo.go(e); });
  view.addEventListener('pointermove', e => { const g = box.__geo; if (pts.has(e.pointerId)) pts.set(e.pointerId, e.clientX);
    if (pinch && pts.size === 2) { const [a, b] = [...pts.values()], d = Math.abs(a - b) || 1, want = Math.round(pinch.n * pinch.d / d); if (want !== g.n) zoomBy(want / g.n, pinch.f, g); return; }
    if (drag && pts.size === 1) { const dx = e.clientX - drag.x, per = (g.W - g.L - g.R) / g.span; if (Math.abs(dx) > 6 || drag.moved) { drag.moved = true; const days = Math.round(dx / per); if (days) { drag.x += days * per; panBy(days, g); } return; } }
    g.go(e); });
  const up = e => { pts.delete(e.pointerId); if (pts.size < 2) pinch = null; if (!pts.size) drag = null; };
  for (const k of ['pointerup', 'pointercancel', 'pointerleave']) view.addEventListener(k, up);
  box.__Z = Z; return box;
}
/* 그림 층: 기본은 초안처럼 깔끔하게(캔들·평균선·세 갈래 기준선). 나머지는 골라서 켠다 */
const LY = [['tl', '추세선·번호'], ['vp', '매물대'], ['fan', '앞으로 범위'], ['spk', '⚡ 거래량 폭발'], ['inv', '틀렸다고 볼 선'], ['past', '지난 일']], ly = {};
addEventListener('keydown', e => { if (e.key === 'Escape' && zoom) { zoom = false; draw(); } });
addEventListener('resize', () => { if (zoom) draw(); });
function candle(m) {
  const K = m.candle, N = K.d.length, f = fwd, W = Math.min(innerWidth, 640) - 32;
  const B0 = cbox(m, W, 400, false), {S, ends, lines, inv, A} = B0.__Z;
  const seg = (k, v, a, set) => el('div', {className: 'seg n' + a.length, role: 'group', ariaLabel: k}, a.map(([x, l]) => el('button', {ariaPressed: String(v === x), onclick: () => { set(x); draw(); }}, l)));
  const pick2 = (l, v, a, set) => el('label', {className: 'per'}, l, el('select', {onchange: e => { set(+e.target.value); draw(); }}, a.map(([x, n]) => el('option', {value: x, selected: x === v}, n))));
  const ctl = () => el('div', {className: 'ctlrow'}, pick2('지난', back, BACK, x => { back = x; zv = 0; zo = 0; }), pick2('앞으로', fwd, FWD, x => { fwd = x; zo = 0; }));
  const zlg = () => el('div', {className: 'zlg'}, el('span', {}, t('i', '', 'zk u'), '① 위로 가는 길'), el('span', {}, t('i', '', 'zk m'), '② 쉬는 구간'), el('span', {}, t('i', '', 'zk d'), '③ 아래로 가는 길'), t('span', `지금 모양: ${K.shape.name}`, 'shp'));
  const lgd = () => el('div', {className: 'lgd'}, t('span', '빨강 봉 오름', 'up'), t('span', '파랑 봉 내림', 'dn'), el('span', {}, t('i', '', 'key k50'), '50일 평균'), el('span', {}, t('i', '', 'key k200'), '200일 평균'), ly.inv && el('span', {}, t('i', '', 'key kinv'), '해석이 틀렸다고 볼 선'), ly.spk && t('span', '⚡ 거래량 2배 넘은 날'), ly.vp && el('span', {}, t('i', '', 'key kvp'), '가격대별 거래량(매물대)'));
  const easy = () => el('div', {className: 'easy'}, t('h3', '차트 쉽게 읽기'), t('p', S.where), S.calls.map(c => el('button', {className: 'ec ' + c.k + (hl === c.k ? ' on' : ''), ariaPressed: String(hl === c.k), onclick: () => { hl = hl === c.k ? '' : c.k; draw(); }}, c.long, c.k === 'past' && D.M.chartbt?.[sym] ? [' 이런 돌파의 과거 성적: ', bdg(D.M.chartbt[sym].breaks[c.kind]?.[c.stage === 'wait' ? 'all' : c.stage]?.hold.grade)] : null)), t('p', '문장을 누르면 차트에서 그 선과 구역만 진하게 보여요.', 'mut'), el('details', {}, t('summary', '거래량·매물대·범위 더 보기'), S.sim && t('p', S.sim), t('p', S.vol),
    K.profile?.top?.length ? t('p', `오른쪽 회색 막대는 지난 1년 동안 가격대마다 얼마나 사고팔았는지예요. 진한 막대(${K.profile.top.map(([v]) => pc(v / 1000 - 1)).join(', ')} 부근)는 많은 사람이 사고판 가격이라, 다시 오면 쉽게 뚫리지 않는 벽이 되기도 해요.`) : null,
    S.spikes.length ? el('div', {}, t('p', '⚡ 거래가 폭발한 날 (최근 6개월)', 'ech'), S.spikes.map(([d, v, r]) => { const nw = D.T?.news.find(x => x.d === d && (x.h === 'market' || D.T.themes.find(g => g.id === x.h)?.on[sym])); return el('div', {className: 'row'}, t('span', `${md(d)} · 평소의 ${v}% · 하루 ${pc(r)}`), nw ? el('button', {className: 'lnk', onclick: () => go(nw.h)}, '그날 소식 보기') : t('small', '그날 모은 소식 없음')); }), t('p', '거래가 갑자기 많아진 날은 큰 소식이 있었던 경우가 많아요. 그날 오르고 내린 방향이 많은 사람의 생각을 보여 줘요.', 'mut')) : null,
    el('details', {}, t('summary', '"넘었다"는 어떻게 알 수 있어요?'), t('p', '하루 중 잠깐 넘은 것보다, 마감 가격이 넘은 채로 끝난 날이 더 중요해요. 그날 거래량이 평소보다 많으면 더 힘 있는 넘음으로 봐요.'), t('p', '천장(저항선)은 여러 번 막혀 되돌아온 가격, 바닥(지지선)은 여러 번 멈추고 다시 오른 가격, 평균선은 최근 며칠 가격의 평균이에요.')),
    ), t('p', '과거에 멈춘 자리를 알려 주는 것이고, 그대로 움직인다는 보장은 없어요. 사고팔라는 뜻도 아니에요.', 'mut'));
  const layers = () => el('div', {className: 'lys'}, t('span', '그림에 더 보기', 'cap'), el('div', {className: 'chips'}, LY.map(([k, l]) => el('button', {ariaPressed: String(!!ly[k]), onclick: () => { ly[k] = !ly[k]; draw(); }}, l))));
  const toggles = el('button', {className: 'more', onclick: () => { zoom = true; draw(); }}, '크게 보기');
  const lineText = ln => { const x = ln.x, [nm] = SG[x.kind]; return t('li', `${nm}: ${md(x.from[0])}부터 ${x.touch.length}번 닿은 선이에요. 한 달에 ${pc(x.slope)}씩 ${x.slope >= 0 ? '올라가요' : '내려가요'}. ${x.broken ? `${md(x.broken)} 마감 가격이 ${x.kind === 'resist' ? '이 선을 위로 넘었어요' : '이 선 아래로 내려갔어요'}.` : `지금 이 선은 마감 가격보다 ${pc(x.now / 1000 - 1)} ${x.now >= 1000 ? '위' : '아래'}에 있어요.`}`); };
  const ci = cmp ? K.d.indexOf(cmp) : -1, P = ci >= 0 ? HIST?.T[cmp]?.[sym] : null;
  const dates = HIST ? Object.keys(HIST.T).filter(d => d < K.d[N - 1] && K.d.includes(d) && HIST.T[d][sym]).reverse().slice(0, 40) : [];
  let big = null;
  if (zoom) { const bw = Math.min(innerWidth, 1400) - 24, bh = Math.max(320, Math.min(innerHeight - 150, bw * .62)), ZB = cbox(m, bw, bh, true);
    big = el('div', {className: 'zoom', role: 'dialog', ariaModal: 'true', ariaLabel: `${sym} 차트 크게 보기`}, el('div', {className: 'zh'}, t('b', `${sym} 차트 크게 보기`), el('button', {className: 'x', onclick: () => { zoom = false; draw(); }}, '닫기')),
      zlg(), ZB, lgd(), layers(), innerWidth < innerHeight ? t('p', '휴대폰을 가로로 돌리면 더 크게 볼 수 있어요.', 'mut') : null, ctl(), easy()); }
  document.body.classList.toggle('noscroll', zoom);
  /* 이 그림 믿어도 될까요? A 지난 그림 채점, B 돌파 확인·모양의 과거 성적, C 뉴스가 함께한 돌파, D 배지 */
  const trustBox = () => { const CB = D.M.chartbt?.[sym], CL = D.M.chartlog?.funds?.[sym], pc0 = v => v == null ? '-' : Math.round(v * 100) + '%', past = S.calls.find(c => c.k === 'past');
    const EV = {up: '넘을 선을 넘음', down: '깨질 선을 깸', stay: '쉬는 구간에 머묾'};
    const A = CL ? [t('h3', 'A. 지난 그림, 맞았나요?'), ...['5', '21'].map(h => { const x = CL.tot[h]; return x.n ? row(`${h === '5' ? '1주' : '1개월'} 안에 (${x.n}번 채점)`, `넘음 ${x.up} · 깸 ${x.down} · 머묾 ${x.stay}${x.next_n ? ` · 다음 멈출 곳 닿음 ${x.next}/${x.next_n}` : ''}`) : row(`${h === '5' ? '1주' : '1개월'} 안에`, '채점 기다리는 중'); }),
      [...CL.rows.filter(r => r.res['5']?.ev).slice(-4), ...CL.rows.filter(r => !r.res['5']?.ev).slice(0, 1)].reverse().map(r => { const a = r.res['5'], b = r.res['21']; return t('p', `${md(r.d)} 그림(${r.shape}): ${a?.ev ? `1주 안에 ${EV[a.ev]}${a.at ? `(${md(a.at)})` : ''}${a.next === true ? ', 다음 멈출 곳까지 닿음' : a.next === false ? ', 다음 멈출 곳엔 못 닿음' : ''}` : `1주 채점까지 ${a?.left ?? '-'}거래일`}${b?.ev ? ` · 1개월 안에 ${EV[b.ev]}` : ''}`, 'mut'); }),
      t('p', `${md(D.M.chartlog.since)}부터 날마다 그린 그림을 그 뒤 마감 가격으로 채점해요. 합계는 결과 기간이 겹치지 않는 날만 세요. 사례가 쌓이기 전까지는 판단하지 않아요.`, 'mut')] : [];
    const kb = past && CB?.breaks[past.kind], key = past?.stage === 'wait' || !past?.stage ? 'all' : past.stage, st = kb?.[key];
    const B1 = CB ? [t('h3', 'B. 이런 돌파는 과거에 어땠나요?'), past && st ? [t('p', `${md(past.d)} 돌파는 '${STG[past.stage] || '확인 대기'}' 단계예요. ${CB.since.slice(0, 4)}년부터 같은 규칙으로 찾은 ${past.kind === 'resist' ? '위로 넘은' : '아래로 깬'} 돌파 가운데 같은 단계였던 경우예요.`),
        el('div', {className: 'row'}, t('span', `21일 뒤에도 선 ${past.kind === 'resist' ? '위' : '아래'}에 남음 ${pc0(st.hold.p)} (전체 돌파 ${pc0(st.hold.base)}) · 사례 ${st.hold.ep}번`), bdg(st.hold.grade)),
        el('div', {className: 'row'}, t('span', `21일 뒤 오른 비율 ${pc0(st.up.p)} (평소 ${pc0(st.up.base)}) · 사례 ${st.up.ep}번`), bdg(st.up.grade)),
        t('p', '✅·⚠ 판정은 12가지 시험에 든 칸(확인된 돌파, 되돌아온 위쪽 돌파)의 "오른 비율"에만 붙어요. 나머지는 참고용이에요.', 'mut'),
        el('details', {}, t('summary', '단계별로 모두 보기'), ['ok', 'weak', 'thin', 'back'].filter(k => kb[k]).map(k => { const z = kb[k]; return el('div', {className: 'row'}, t('span', `${STG[k]}: 남음 ${pc0(z.hold.p)} · 오름 ${pc0(z.up.p)} · 사례 ${z.up.ep}번`), bdg(z.up.grade)); }), t('p', '확인 규칙: 마감 가격이 선 바깥에서 끝나고, 다음 2거래일도 바깥에서 끝나고, 넘은 날 거래량이 평소의 150% 이상이면 확인됨이에요.', 'mut'))]
      : t('p', '최근 60거래일 안에 넘은 추세선이 없어요.', 'mut')] : [];
    const sh = CB?.shapes[K.shape.id], B2 = sh ? [t('h3', `지금 모양 '${K.shape.name}'은 과거에 어땠나요?`), ...['21', '63'].map(h => { const z = sh[h]; return z?.n ? el('div', {className: 'row'}, t('span', `${h === '21' ? '1개월' : '3개월'} 뒤 오른 비율 ${pc0(z.p)} (평소 ${pc0(z.base)}) · 사례 ${z.ep}번`), bdg(z.grade)) : null; })] : [];
    const rc = (CB?.recent || []).map(e => ({...e, nw: newsNear(K, e.d)})), withN = rc.filter(e => e.nw.length), noN = rc.filter(e => !e.nw.length), done = a => a.filter(e => e.hold != null);
    const C = CB ? [t('h3', 'C. 뉴스가 함께한 돌파였나요?'), past ? (() => { const nw = newsNear(K, past.d), gd = nw.filter(x => x.z > 0).length, bd = nw.length - gd, sum = nw.reduce((v, x) => v + x.z, 0) * (past.kind === 'resist' ? 1 : -1); return el('div', {}, t('p', nw.length ? `📰 ${md(past.d)} 돌파 앞뒤 하루 안에 관련 소식이 ${nw.length}건 있어요(좋은 소식 ${gd} · 나쁜 소식 ${bd}). 돌파 방향과 ${sum > 0 ? '같은 쪽 소식이 더 많아요' : sum < 0 ? '반대쪽 소식이 더 많아요' : '엇갈려요'}.` : `${md(past.d)} 돌파는 앞뒤 하루 안에 관련 소식 없이 넘었어요.`), nw.slice(0, 3).map(x => el('button', {className: 'row to', onclick: () => go(x.h)}, t('span', x.t), t('small', md(x.d))))); })() : null,
      row('10월부터 돌파', `뉴스 동반 ${withN.length}번 · 뉴스 없음 ${noN.length}번`), row('21일 뒤 선 바깥에 남음', `동반 ${done(withN).length ? pc0(done(withN).filter(e => e.hold).length / done(withN).length) : '-'} · 없음 ${done(noN).length ? pc0(done(noN).filter(e => e.hold).length / done(noN).length) : '-'}`),
      el('div', {className: 'row'}, t('span', '판정'), bdg(done(rc).length < 10 ? 'few' : 'ref')), t('p', '기사는 2026년 10월부터 모았어요. 겹치지 않는 사례가 10번 넘게 쌓이면 판정을 붙여요.', 'mut')] : [];
    const HY = D.M.hyp?.[sym], yr = HY ? +HY.split.slice(0, 4) : 2019;
    const E = HY ? [t('h3', `미리 정한 12가지 시험 · 통과 ${HY.pass}개`, 'hyph'), t('p', `차트가 앞날을 알려 주는지 이 12가지로만 판정해요. 가설은 결과를 보기 전에, 흔히 알려진 해석대로 정했어요. ${yr}년부터는 '시험 기간'이라 판정에만 쓰고, 그 전 '만든 기간'에서는 같은 방향이었는지만 확인해요.`, 'mut'),
      HY.list.map(x => { const T = x.test, V = x.dev; return el('details', {className: 'it sc'}, el('summary', {}, el('div', {className: 'row'}, el('span', {}, x.now ? t('b', '● ') : '', x.name, t('small', ` · 통념: ${x.side > 0 ? '더 자주 오름' : '덜 오름'}`)), bdg(x.grade))),
        t('p', T.ep ? `시험 기간(${yr}년~): 한 달 뒤 오른 비율 ${pc0(T.p)}, 평소 ${pc0(T.base)} · 겹치지 않는 사례 ${T.ep}번 · 진짜 비율 범위 ${pc0(T.lo)}~${pc0(T.hi)}` : `시험 기간(${yr}년~)에 사례가 없어요.`, 'mut'),
        t('p', V.ep ? `만든 기간(~${yr - 1}년): 오른 비율 ${pc0(V.p)}, 평소 ${pc0(V.base)} · 사례 ${V.ep}번` : `만든 기간(~${yr - 1}년) 자료가 없어요. 상장이 늦은 종목은 통과할 수 없어요.`, 'mut')); }),
      t('p', `● 표시는 오늘 그 신호가 나온 상태예요. 통과하려면 시험 기간에 사례가 10번 이상이고, 평소와의 차이가 우연 폭의 ${HY.z}배를 넘고, 만든 기간에서도 같은 방향이어야 해요. 12가지를 한꺼번에 시험하니까, 우연히 하나라도 통과할 가능성을 10%로 묶은 기준이에요.`, 'mut')] : [];
    const Dg = [t('h3', 'D. 배지 읽는 법'), el('div', {className: 'bdgs'}, ['ok', 'ref', 'few', 'bad'].map(k => el('span', {}, bdg(k), ' ', {ok: '미리 정한 12가지 시험 중 하나이고, 시험 기간에서 평소와의 차이가 우연 폭 밖이고, 만든 기간에서도 같은 방향이에요', ref: '평소와 크게 다르지 않거나, 12가지 시험에 들지 않아 판정하지 않는 칸이에요', few: '겹치지 않는 사례가 10번 미만이라 아직 판단할 수 없어요', bad: '흔히 아는 것과 반대로 나왔어요'}[k]))),
      t('p', '판정 기준은 미리 정해 두고 결과를 보고 바꾸지 않아요. 비율은 결과 기간이 겹치지 않는 사례로만 세요.', 'mut')];
    const AI = scoreAI();
    return el('details', {className: 'trust'}, el('summary', {}, '성적표', HY ? t('small', ` · 12가지 시험 통과 ${HY.pass}개`) : null), E, AI, A, B1, B2, C, Dg); };
  const refRows = () => { const R = [...S.up.map((x, k) => ['up', k, x]), ...S.dn.map((x, k) => ['dn', k, x])]; return R.length ? el('div', {className: 'refs'}, t('p', '차트의 기준선 (누르면 그 길만 진하게)', 'ech'), R.map(([c, k, x]) => el('button', {className: 'row rrow' + (hl === c ? ' on' : ''), ariaPressed: String(hl === c), onclick: () => { hl = hl === c ? '' : c; draw(); }}, el('span', {}, t('i', '', `rk ${c} r${k}`), `${c === 'up' ? '①' : '③'} ${[['넘을 선', '다음 멈출 곳', '그다음 멈출 곳'], ['깨질 선', '다음 멈출 곳', '그다음 멈출 곳']][c === 'up' ? 0 : 1][k]}`), t('b', x.long, c)))) : null; };
  const T0 = trustBox(), EV = nextEvents(60);
  const evBox = EV.length ? el('details', {}, t('summary', `다가오는 큰 발표 ${EV.length}개`), EV.map(e => row(e.name, `한국시간 ${kst(e.t)}`)), el('p', {className: 'mut'}, '미국 정부와 중앙은행이 미리 공개한 일정이에요. 차트의 세로 점선이 이 날짜예요. ', el('a', {href: D.E.src.fomc, target: '_blank', rel: 'noopener noreferrer'}, '연준 일정'), ' · ', el('a', {href: D.E.src.bls, target: '_blank', rel: 'noopener noreferrer'}, '노동통계국 일정'))) : null;
  return [ctl(), zlg(), B0, t('p', '두 손가락으로 벌리거나 마우스 휠로 확대하고, 옆으로 끌면 지난 날짜로 옮겨요.', 'mut'), lgd(), layers(), toggles, refRows(), easy(),
    evBox, T0,
    f ? el('details', {}, t('summary', `시뮬레이션으로 본 ${FWD.find(z => z[0] === f)[1]} 뒤 범위`), ends.map(([v, l, c], k) => row(['위쪽 경우 (열 번 중 2~3번은 이보다 높아요)', '가운데', '아래쪽 경우 (열 번 중 2~3번은 이보다 낮아요)'][k], `${about(v)} (${pc(v / 1000 - 1)})`, c)),
      t('p', `갈래의 끝은 10만 번 시뮬레이션의 위·아래 25% 경계와 가운데 값이에요. 선은 앞으로 ${K.reach}거래일까지만 이어 그려요.`, 'mut')) : null,
    el('details', {}, t('summary', `선과 모양 설명: ${K.shape.name}`), el('ul', {}, lines.map(lineText), !lines.length && t('li', '지난 1년 안에서 두 번 이상 닿은 뚜렷한 추세선을 찾지 못했어요.'), inv != null && t('li', `주황 점선은 AI가 ${md(D.L.date)}에 '이 해석이 틀렸다고 볼 선'으로 정한 자리예요(${pc(A.invalid.pct)}). ${A.invalid.text}`)),
      t('p', '선은 사람이 아니라 정해진 규칙(앞뒤 5거래일 안의 고점·저점을 잇고, 두 점 사이를 마감 가격이 넘지 않은 선)으로 매일 다시 그어요. 이 모양이 앞날을 맞힌다는 과거 성적은 확인되지 않아 확률 계산에는 쓰지 않아요.', 'mut')),
    el('details', {open: !!cmp}, t('summary', '과거에 그린 그림과 비교하기'),
      !HIST ? el('button', {className: 'more', onclick: () => hist().then(h => { const d = Object.keys(h.T).filter(x => x < K.d[N - 1] && h.T[x][sym]).pop(); return d ? pickPast(d) : draw(); })}, '과거 그림 불러오기')
        : dates.length ? [el('label', {className: 'pick'}, '비교할 날짜 ', el('select', {onchange: e => pickPast(e.target.value)}, dates.map(d => el('option', {value: d, selected: d === cmp}, ymd(d))))), cmp && ci >= 0 ? [t('p', '차트에 회색 점선은 그날 그은 선, 회색 띠는 그날 본 앞으로의 범위예요.', 'mut'), ...pastCheck(K, P)] : null,
            cmp ? el('button', {className: 'more', onclick: () => { cmp = ''; draw(); }}, '비교 끄기') : null] : t('p', '아직 비교할 과거 그림이 없어요. 그림은 매일 마감 뒤 기록돼요.', 'mut')),
    big];
}
/* AI 판단: '앞으로' 고른 기간의 최종 오를 확률로 5단계 게이지, 평소와 비교, 차트 근거 점수판, 어느 기준선에 먼저 닿을지 */
const GAUGE = [[35, '하락'], [45, '약한 하락'], [55, '중립'], [65, '약한 상승'], [101, '상승']], gaugeOf = p => GAUGE.findIndex(([v]) => p < v);
/* 같은 씨앗을 쓰는 난수: 화면을 다시 그려도 숫자가 바뀌지 않게 */
const rng = seed => () => { seed |= 0; seed = seed + 0x6D2B79F5 | 0; let t = Math.imul(seed ^ seed >>> 15, 1 | seed); t = t + Math.imul(t ^ t >>> 7, 61 | t) ^ t; return ((t ^ t >>> 14) >>> 0) / 4294967296; };
const HITS = {};
function firstHit(up, dn, h, sd, mu, n = 20000) {
  const key = [up, dn, h, sd, mu].map(v => v.toFixed(5)).join(); if (HITS[key]) return HITS[key];
  const r = rng(7); let a = 0, b = 0;
  for (let k = 0; k < n; k++) { let x = 0; for (let d = 0; d < h; d++) { const z = Math.sqrt(-2 * Math.log(r() || 1e-9)) * Math.cos(2 * Math.PI * r()); x += mu - sd * sd / 2 + sd * z; if (x >= up) { a++; break; } if (x <= dn) { b++; break; } } }
  return (HITS[key] = [a / n, b / n, 1 - (a + b) / n]);
}
function judgeBox(m) {
  const h = String(fwd || 21), hn = FWD.find(z => z[0] === +h)[1], Lh = D.L.funds[sym].outlook.h[h], Mh = m.outlook?.[h];
  const p = Lh?.up ?? (Mh ? Math.round(Mh.up * 100) : null); if (p == null) return null;
  const CB = D.M.chartbt?.[sym], base = CB?.base?.[h] != null ? Math.round(CB.base[h] * 100) : null, gi = gaugeOf(p);
  const rel = base == null ? null : p - base >= 5 ? '평소보다 강해요' : p - base <= -5 ? '평소보다 약해요' : '평소와 비슷해요';
  /* 근거 점수판 */
  const G = m.signals, w = G?.now, rows = [], gmap = {ok: 'ok', weak: 'ref', bad: 'bad', mid: 'mid', few: 'few'}, arrow = (v, b) => v > b + .03 ? '▲' : v < b - .03 ? '▼' : '■';
  if (w) for (const k of Object.keys(SIG)) { const x = w[k]; rows.push([SIG[k][0], SIG[k][1][x.state] || '보통', x.state === 'up' ? '▲' : x.state === 'down' ? '▼' : '■', gmap[x.grade], `한 달 뒤 오른 비율 ${pct0(x.h21.up)} (평소 ${pct0(G.base.h21.up)})`]); }
  const S = m.candle ? story(m, fwd) : null, past = S?.calls.find(c => c.k === 'past');
  if (past && CB) { const st = CB.breaks[past.kind]?.[past.stage === 'wait' ? 'all' : past.stage]; if (st) rows.push([`${md(past.d)} 추세선 돌파`, STG[past.stage], arrow(st.up.p, st.up.base), st.up.grade, `21일 뒤 오른 비율 ${pct0(st.up.p)} (평소 ${pct0(st.up.base)})`]); }
  const shp = CB?.shapes?.[m.candle?.shape.id]?.['21']; if (shp?.n) rows.push(['지금 모양', m.candle.shape.name, arrow(shp.p, shp.base), shp.grade, `한 달 뒤 오른 비율 ${pct0(shp.p)} (평소 ${pct0(shp.base)})`]);
  const cnt = s => rows.filter(r => r[2] === s).length, passed = rows.filter(r => r[3] === 'ok');
  const pu = passed.filter(r => r[2] === '▲').length, pd = passed.filter(r => r[2] === '▼').length;
  const concl = `${hn} 뒤 오를 확률은 ${p}%라 '${GAUGE[gi][1]}' 쪽이에요.${rel ? ` 평소(${base}%)${rel === '평소와 비슷해요' ? '와 비슷해요' : rel.replace('평소', '')}.` : ''} ${passed.length ? `과거 성적을 통과한 차트 근거 ${passed.length}개 중 ${pu}개는 위, ${pd}개는 아래를 가리켜요.` : '과거 성적을 통과한 차트 근거가 없어서, 차트만으로는 오를지 내릴지 정하지 않아요.'}`;
  /* 어느 기준선에 먼저 닿을까 */
  let hit = null;
  if (S && (S.up[0] || S.dn[0])) { const U = S.up[1] || S.up[0], Dn = S.dn[1] || S.dn[0], fan = (m.fan || []).find(q => q[0] === 252), mu = fan ? Math.log(fan[3] / 1000) / 252 : .0004, sd = m.vol20 / Math.sqrt(252);
    const hh = Math.min(+h, 252), [a, b, c] = firstHit(U ? Math.log(U.v / 1000) : 9, Dn ? Math.log(Dn.v / 1000) : -9, hh, sd, mu), lu = U ? U.v / 1000 - 1 : null, ld = Dn ? 1 - Dn.v / 1000 : null;
    hit = el('div', {className: 'hit'}, t('p', `앞으로 ${hn} 안에 어디에 먼저 닿을까요?`, 'ech'), U && row(`① ${S.up[1] ? '다음 멈출 곳' : '넘을 선'} ${U.usd}에 먼저`, `${Math.round(a * 100)}%`, 'up'), Dn && row(`③ ${S.dn[1] ? '다음 멈출 곳' : '깨질 선'} ${Dn.usd}에 먼저`, `${Math.round(b * 100)}%`, 'dn'), c > .005 ? row('둘 다 안 닿음', `${Math.round(c * 100)}%`) : null,
      t('p', `${lu != null && ld != null ? (Math.abs(lu - ld) > .005 ? `${lu < ld ? U.usd : Dn.usd}가 지금 가격에 더 가까워서(${U.usd} ${pc(lu)}, ${Dn.usd} ${pc(-ld)}) 그쪽이 높게 나와요. ` : '') : ''}지금 흔들림 크기(하루 약 ${(sd * 100).toFixed(1)}%)로 2만 번 흉내 낸 결과예요. 선이 가격을 막아 주는 힘은 넣지 않고 거리와 흔들림만으로 계산했어서, 오른다·내린다는 판단과는 달라요.`, 'mut')); }
  const sc = D.M.score?.up?.[h], gs = sc?.gauge?.[sym];
  return sec('card1 judge', el('div', {className: 'hd'}, t('h2', `AI 판단 (${hn} 뒤)`), t('span', GAUGE[gi][1], 'jd')),
    el('div', {className: 'gauge', role: 'img', ariaLabel: `${GAUGE[gi][1]}`}, GAUGE.map(([, l], k) => t('span', l, k === gi ? 'on g' + k : 'g' + k))),
    t('p', concl, 'verdict small'),
    +h >= 126 ? t('p', `${hn}처럼 긴 기간은 차트가 할 말이 거의 없어요. 이 확률은 대부분 평소 오르는 비율과 시뮬레이션, 뉴스에서 나와요.`, 'note') : !passed.length ? t('p', '지금 이 확률은 차트가 아니라 평소 오르는 비율과 시뮬레이션, 뉴스에서 나왔어요.', 'note') : null,
    el('details', {}, t('summary', `근거 점수판 · ▲${cnt('▲')} ▼${cnt('▼')} ■${cnt('■')} · 통과 ${passed.length}개`), rows.map(([a, b, ar, g, note]) => el('div', {className: 'row jrow' + (g === 'ok' ? '' : ' dimr')}, el('span', {}, t('b', ar + ' '), a, t('small', ` · ${b}`), el('br'), t('small', note)), bdg(g))),
      t('p', '과거 성적을 통과한(✅) 근거만 판단에 써요. 나머지는 모양을 이해하는 데만 쓰세요. 게이지는 최종 오를 확률로 정해요: 65% 이상 상승, 55~65% 약한 상승, 45~55% 중립, 35~45% 약한 하락, 35% 미만 하락.', 'mut')),
    D.M.hyp?.[sym] ? el('button', {className: 'row to', onclick: () => { const d = document.querySelector('details.trust'); if (d) { d.open = true; (d.querySelector('.hyph') || d).scrollIntoView({behavior: 'smooth', block: 'start'}); } }}, t('span', `미리 정한 12가지 시험 · 통과 ${D.M.hyp[sym].pass}개`), t('b', '보기 ›')) : null,
    hit, t('p', gs?.[0] ? `이 기간 게이지 판단 성적: ${gs[0]}번 중 ${gs[1]}번 맞음 (중립은 빼고 셌어요)${gs[2] != null ? ` · 늘 '상승'이라 했다면 ${gs[2]}번 → ${gs[1] > gs[2] ? 'AI가 나음' : gs[1] < gs[2] ? 'AI가 못함' : '비슷함'}` : ''}` : sc?.first ? `이 기간 게이지 판단은 ${later(sc.first, +h)}부터 채점돼요.` : '이 기간 판단은 다음 분석부터 기록돼요.', 'mut'),
    el('p', {className: 'mut'}, `바탕 분석: ${md(D.L.date)} 마감, ${kst(D.L.made)} 기록 · `, el('a', {href: `${REPO}/commits/main/analysis/${D.L.date}.json`, target: '_blank', rel: 'noopener noreferrer'}, '기록 보기')),
    t('p', '판단은 사거나 팔라는 뜻이 아니에요.', 'mut'));
}
/* 지금 상태(예측 아님): 최고점에서 내려온 정도, 200일 평균과의 거리, 최근 흔들림을 지난 10년의 날들과 견준다 */
function stateBox(m) {
  const s = m.state; if (!s) return null;
  const P = v => Math.round(v * 100), yr = +s.since.slice(0, 4);
  const gl = s.gap_rank >= .8 ? '지난 10년보다 높이 뜬 편' : s.gap_rank <= .2 ? '지난 10년보다 낮은 편' : '지난 10년의 보통 범위', vl = s.vol_rank >= .8 ? '평소보다 커요' : s.vol_rank <= .2 ? '평소보다 잔잔해요' : '보통이에요';
  const dl = s.dd > -.01 ? '최고점 근처예요' : s.dd_rank <= .2 ? '꽤 많이 내려온 편' : s.dd_rank >= .6 ? '조금 내려온 편' : '중간쯤 내려온 편';
  const day = v => (v / Math.sqrt(252) * 100).toFixed(1) + '%';
  const bar = (v, a, z) => { const e = (x, y, w, o) => { const q = SVG('text', {x, y, ...o}); q.textContent = w; return q; }; return SVG('svg', {viewBox: '0 0 300 34', class: 'gau', 'aria-hidden': 'true'}, SVG('rect', {x: 0, y: 6, width: 300, height: 8, rx: 4, class: 'trk'}), SVG('line', {x1: 150, x2: 150, y1: 3, y2: 17, class: 'lev'}), e(0, 31, a, {}), e(150, 31, '가운데', {'text-anchor': 'middle'}), e(300, 31, z, {'text-anchor': 'end'}), SVG('circle', {cx: Math.max(7, Math.min(293, v * 3)), cy: 10, r: 7, class: 'dot'})); };
  const item = (name, val, lab, rank, txt, a, z) => el('div', {className: 'st'}, el('div', {className: 'row'}, t('span', name), t('b', val, 'num')), t('p', lab, 'stl'), bar(P(rank), a, z), t('p', txt, 'mut'));
  return sec('card1 state', el('div', {className: 'hd'}, t('h2', '지금 상태'), t('span', '예측 아님', 'jd')),
    t('p', `최고점에서 ${dl === '최고점 근처예요' ? '거의 안 내려왔고' : pc(s.dd) + ' 내려왔고'}, 200일 평균과의 거리는 ${gl}이고, 흔들림은 ${vl}.`, 'verdict small'),
    el('div', {className: 'kpis'}, [['최고점에서', pc(s.dd)], ['200일 평균보다', pc(s.gap)], ['흔들림', s.vol_rank >= .8 ? '큰 편' : s.vol_rank <= .2 ? '잔잔한 편' : '보통']].map(([l, v]) => el('div', {className: 'kpi'}, t('small', l), t('b', v, 'num')))),
    el('details', {}, t('summary', '지난 10년과 견주어 보기'),
    item('최고점에서', pc(s.dd), dl, s.dd_rank, `가장 높았던 날은 ${ymd(s.top)}이에요. 지난 10년의 날 중 ${P(s.dd_rank)}%는 이보다 더 많이 내려와 있었어요. 점이 오른쪽일수록 최고점에 가까워요.`, '많이 내려옴', '최고점 근처'),
    item('200일 평균보다', pc(s.gap), gl, s.gap_rank, `지난 10년의 날 중 ${P(s.gap_rank)}%는 지금보다 평균에 더 가깝거나 아래였어요. 점이 오른쪽일수록 평균보다 높이 떠 있어요.`, '평균 아래', '평균 위'),
    item('최근 한 달 흔들림', `하루 약 ${day(s.vol)}`, vl, s.vol_rank, `지난 10년 보통은 하루 약 ${day(s.vol_usual)}이에요. 지난 10년의 날 중 ${P(s.vol_rank)}%는 지금보다 잔잔했어요.`, '잔잔함', '흔들림 큼'),
      t('p', `앞날을 맞히는 숫자가 아니라, 지금 자리를 ${yr}년부터의 날들과 견준 거예요.`, 'mut')),
    t('p', '오를지 내릴지가 아니라 지금 어디쯤 있는지예요. 사거나 팔라는 뜻이 아니에요.', 'mut'));
}
/* 차트 결론 카드: 지난 일과 세 갈래 기준선으로 한두 문장. 숫자는 story()가 지표에서 고른 값 */
function chartHead(m, c) {
  if (!m.candle) return head(`${sym} 차트 결론`, c.verdict, [['한 달 흐름', LEAN[c.lean]], ['200일 평균 대비', pc(m.gap200), dir(m.gap200)]]);
  const S = story(m, fwd), p = S.calls.find(x => x.k === 'past'), ug = S.up[0], dg = S.dn[0];
  const pastTxt = p ? `${p.kind === 'resist' ? '내려가던 선을 위로 넘었' : '받쳐 주던 선 아래로 내려갔'}${['ok', 'weak'].includes(p.stage) ? '고, 확인도 됐어요. ' : p.stage === 'wait' ? '어요. 아직 확인을 기다리는 중이에요. ' : '지만 아직 확실하지 않아요. '}` : '';
  const verdict = `${pastTxt}${ug ? `${ug.usd} 위로 올라가면 위로 가는 길` : '위쪽엔 막힌 자리가 없고'}${dg ? `, ${dg.usd} 아래로 내려가면 아래로 가는 길이에요.` : '이에요.'}`;
  return head(`${sym} 차트 결론`, verdict, [['지금', about(1000)], ug && ['① 넘을 선', ug.usd, '', ug.nm], dg && ['③ 깨질 선', dg.usd, '', dg.nm], ['지금 모양', m.candle.shape.name]], eventNote(), t('p', `${md(D.M.date)} 마감 기준 · 마감 가격이 선을 넘은 채 끝나야 넘은 걸로 봐요`, 'mut'));
}
function chart() {
  const c = D.L.funds[sym].chart, m = D.M.funds[sym], r = m.ret, N = 1000, day = v => v / Math.sqrt(252), p1 = v => (Math.abs(v) * 100).toFixed(1) + '%', ud = v => v >= 0 ? '올랐어요' : '내렸어요', pw = m.power, hot = m.rsi > 70, cold = m.rsi < 30;
  const wild = m.vol20 / m.vol1y, avg = N / (1 + m.gap200), zone = (a, l) => a.length ? a.slice(0, 2).map(([p, n], i) => row(`${l} ${i + 1}`, `${won(N * (1 + p))}, ${pc(p)}, ${n}번`)) : [row(l, '1년 안에는 없음')], z = m.support[0] || m.resist[0], G = m.signals, w = G?.now, ok = w ? Object.values(w).filter(x => x.grade === 'ok').length : 0, rl = m.real, usdb = v => usd(v * unit()), wm = rl.price / rl.was.m1 - 1, pk = rl.price / rl.peak[1] - 1;
  return [
    chartHead(m, c),
    judgeBox(m),
    stateBox(m),
    sec('', t('h2', '캔들 차트'), t('p', `${md(D.M.date)} 미국 마감 ${usd(rl.price)}${D.M.krw?.rate ? ` (${krw(rl.price)})` : ''} · 하루 ${pc(rl.price / rl.was.d1 - 1, 2)}`, 'mut'),
      m.candle ? candle(m) : !CH ? (loadChart(), t('p', '차트를 불러오는 중이에요…', 'mut')) : m.shape ? [el('div', {className: 'seg two', role: 'group', ariaLabel: '기간'}, SPAN.map(([k, l]) => el('button', {ariaPressed: String(span === k), onclick: () => { span = k; draw(); }}, l))), figure(m)] : t('p', '그림 자료를 준비하는 중이에요.', 'mut')),
    shut(fanBox(m), '자세히'),
    shut(sec('', t('h2', '지표 9가지 자세히'), t('p', '200일 평균, 과열 정도(RSI), 거래량 같은 지표를 하나씩 눌러 볼 수 있어요.', 'mut'),
    shut(sec('', t('h2', '한눈에 쉽게 보기'), el('ul', {},
      t('li', `가장 비쌌던 날보다 ${p1(pk)} 싸졌어요.`), t('li', `최근 200일 평균보다 ${p1(m.gap200)} ${m.gap200 >= 0 ? '위에 있어요. 긴 흐름이 강한 편이에요.' : '아래에 있어요. 긴 흐름이 약한 편이에요.'}`),
      t('li', hot ? '최근 너무 빨리 올라 쉬어 갈 수 있는 상태예요.' : cold ? '최근 너무 빨리 내린 상태예요.' : '너무 빨리 오르지도, 너무 빨리 내리지도 않았어요.'), t('li', wild > 1.25 ? `평소보다 ${wild.toFixed(1)}배 크게 흔들리고 있어요.` : wild < .75 ? '평소보다 조용하게 움직여요.' : '흔들림은 평소와 비슷해요.')),
      t('p', `아래 숫자는 모두 ${md(D.M.date)} 미국 마감 가격으로 계산했어요.`, 'mut'))),
    w && shut(sec('', t('h2', '차트 지표 성적표'), t('p', ok ? `여섯 지표 가운데 ${ok}개가 과거 성적을 통과했어요.` : '지금은 과거 성적을 통과한 지표가 없어요.', 'verdict'), t('p', ok ? '통과한 지표만 확률 계산에 쓸 수 있어요.' : '그래서 차트로는 확률을 바꾸지 않아요. 아래 지표는 지금 모습을 이해하는 데 쓰세요.'),
      el('table', {className: 'sig'}, el('tr', {}, ['지표와 지금 모습', '한 달 뒤 오른 비율', '판정'].map(h => t('th', h))), Object.keys(SIG).map(k => el('tr', {}, el('td', {}, SIG[k][0], t('small', SIG[k][1][w[k].state])), t('td', pct0(w[k].h21.up)), t('td', GR[w[k].grade][0], GR[w[k].grade][1]))), el('tr', {}, t('td', '평소 (아무 날에나 샀을 때)'), t('td', pct0(G.base.h21.up)), t('td', ''))),
      el('details', {}, t('summary', '판정은 어떻게 하나요?'), calc(`${G.since.slice(0, 4)}년부터 지금과 같은 모습이었던 날을 모두 찾아요.`, '그날부터 한 달 뒤에 올랐는지 세요.', '아무 날에나 샀을 때와 비교해요.', '차이가 우연보다 훨씬 크고, 앞 절반과 뒤 절반 기록에서 모두 같은 결과여야 통과예요.'), t('p', '동전을 열 번 던져 앞면이 여섯 번 나와도 특별한 동전이 아닌 것처럼, 작은 차이는 우연일 수 있어요. 과거에 통과했더라도 앞으로 맞는다는 보장은 없어요.', 'mut'))), `통과 ${ok}개`),
    ind('얼마나 올랐나, 내렸나', pc(wm), dir(wm), `한 달 전에는 ${both(rl.was.m1)}, 지금은 ${both(rl.price)}이에요.`,
      t('p', '옛날 가격과 지금 가격의 차이를 옛날 가격으로 나눈 값이에요.'), t('h3', '한 달 수익률 계산'), calc(`한 달 전 가격은 ${usd(rl.was.m1)}예요. 주식 시장이 열린 날로 21일 전이에요.`, `지금은 ${usd(rl.price)}예요.`, `차이는 ${usd(Math.abs(rl.price - rl.was.m1))}예요. 그만큼 ${ud(wm)}.`, `${usd(Math.abs(rl.price - rl.was.m1))} ÷ ${usd(rl.was.m1)} = ${p1(wm)}`), t('h3', '다른 기간도 똑같이 계산해요'),
      [['하루', 'd1'], ['1개월', 'm1'], ['6개월', 'm6'], ['1년', 'y1']].filter(([, k]) => rl.was[k]).map(([n, k]) => { const v = rl.price / rl.was[k] - 1; return row(`${n} 전 ${both(rl.was[k])}`, pc(v), dir(v)); }), t('p', '가격만 비교한 값이에요. 그동안 받은 분배금을 더하면 수익률은 조금 더 높아요.', 'mut')),
    ind('가장 비쌌던 날과 비교', pc(pk), dir(pk), `가장 비쌌던 ${ymd(rl.peak[0])}에는 ${both(rl.peak[1])}, 지금은 ${both(rl.price)}이에요.`,
      t('p', '산꼭대기에서 얼마나 내려왔는지 재는 것과 같아요.'), bars([['꼭대기', rl.peak[1], usd(rl.peak[1]), 'b2'], ['지금', rl.price, usd(rl.price)]]), calc('지금까지의 마감 가격 중 가장 비쌌던 날을 찾아요.', `그날은 ${usd(rl.peak[1])}, 지금은 ${usd(rl.price)}예요.`, `${usd(rl.peak[1] - rl.price)} 내려왔어요.`, `${usd(rl.peak[1] - rl.price)} ÷ ${usd(rl.peak[1])} = ${p1(pk)}`),
      pk < -.005 && t('p', `다시 꼭대기까지 가려면 지금보다 ${p1(1 / (1 + pk) - 1)} 올라야 해요. 가격이 작아진 만큼 더 많이 올라야 하기 때문이에요.`), t('p', '많이 내렸다고 해서 꼭 다시 오르는 것은 아니에요.', 'mut')),
    ind('200일 평균과 비교', pc(m.gap200), dir(m.gap200), `최근 200일 평균은 ${won(avg)}, 지금은 ${won(N)}이에요.`,
      t('p', '시험 200번의 평균 점수와 오늘 점수를 비교하는 것과 같아요. 그림의 주황색 선이 이 평균이에요.'), bars([['평균', avg, usdb(avg), 'b2'], ['지금', N, usdb(N)]]), calc('시장이 열린 최근 200일의 마감 가격을 모두 더해요.', '200으로 나누면 평균 가격이 나와요.', `평균은 ${usdb(avg)}, 지금은 ${usdb(N)}예요.`, `차이 ${usdb(Math.abs(N - avg))} ÷ 평균 ${usdb(avg)} = ${p1(m.gap200)} ${m.gap200 >= 0 ? '위' : '아래'}`), t('p', '평균은 그동안 나눠 준 분배금을 반영해서, 다른 앱의 값과 조금 다를 수 있어요.', 'mut'),
      t('p', '평균보다 위면 긴 흐름이 강하고, 아래면 약하다고 봐요. 평균은 천천히 바뀌어서 방향이 바뀐 것을 늦게 알려 줘요.', 'mut'), trust(G, 'ma200')),
    ind('너무 빨리 올랐나, 내렸나', `${m.rsi.toFixed(0)}점`, '', `100점에 가까울수록 빨리 오른 것이고, 0점에 가까울수록 빨리 내린 거예요. 지금은 ${hot ? '너무 빨리 오른' : cold ? '너무 빨리 내린' : '보통'} 상태예요.`,
      gauge(m.rsi, [30, 50, 70]), t('p', '오르는 힘과 내리는 힘의 줄다리기예요. 어른들은 이 점수를 RSI라고 불러요.'),
      pw && [bars([['오른 힘', pw.up, usdb(pw.up), 'b3'], ['내린 힘', pw.dn, usdb(pw.dn), 'b4']]), calc('하루하루 얼마나 올랐고 내렸는지 적어요.', `하루 평균 오른 힘은 ${won(pw.up)}, 내린 힘은 ${won(pw.dn)}이에요. 최근 날일수록 더 중요하게 세요.`, `두 힘을 더하면 ${usdb(pw.up + pw.dn)}예요.`, `오른 힘 ${usdb(pw.up)} ÷ ${usdb(pw.up + pw.dn)} × 100 = 약 ${m.rsi.toFixed(0)}점`), t('p', `최근 14일 중 ${pw.days}일 올랐어요.${pw.days > 7 && m.rsi < 50 ? ' 오른 날이 더 많지만, 내린 날에 더 크게 내려서 점수가 50점보다 낮아요.' : pw.days < 7 && m.rsi > 50 ? ' 오른 날은 적지만, 오를 때 더 크게 올라서 점수가 50점보다 높아요.' : ''}`)],
      t('p', '70점을 넘으면 너무 빨리 오른 것, 30점보다 낮으면 너무 빨리 내린 것으로 봐요. 그래도 바로 방향이 바뀐다는 뜻은 아니에요.', 'mut'), trust(G, 'rsi')),
    w?.volume.up && w.volume.dn && ind('거래량은 어느 쪽이 많았나', SIG.volume[1][w.volume.state], '', `최근 20일 동안 오른 날에는 평소의 ${pct0(w.volume.up)}, 내린 날에는 평소의 ${pct0(w.volume.dn)}만큼 사고팔았어요.`,
      t('p', '거래량은 하루에 사고판 양이에요. 가게에 손님이 얼마나 왔는지와 비슷해요.'), bars([['오른 날', w.volume.up, pct0(w.volume.up), 'b3'], ['내린 날', w.volume.dn, pct0(w.volume.dn), 'b4']]), calc(`최근 20일을 오른 날 ${w.volume.days[0]}일과 내린 날 ${w.volume.days[1]}일로 나눠요.`, '각각 하루 평균 거래량을 구해 지난 1년 평균과 비교해요.', `${pct0(w.volume.up)} ÷ ${pct0(w.volume.dn)} = 약 ${w.volume.value.toFixed(2)}`, '1.2보다 크면 오를 때 활발, 0.83보다 작으면 내릴 때 활발, 그 사이면 비슷하다고 봐요.'), t('p', '내릴 때 거래가 많으면 팔려는 사람이 많았다는 뜻으로 봐요. 하지만 누군가 팔면 그만큼 산 사람도 있어요.', 'mut'), trust(G, 'volume')),
    w && ind('평균선은 어떤 순서인가', SIG.order[1][w.order.state], '', `지금은 ${usdb(N)}, 20일 평균 ${usdb(w.order.m20)}, 50일 평균 ${usdb(w.order.m50)}, 200일 평균 ${usdb(w.order.m200)}예요.`,
      t('p', '짧은 기간의 평균과 긴 기간의 평균을 키 순서로 세워 보는 거예요.'), bars([['지금', N, usdb(N)], ...[20, 50, 200].map(k => [k + '일', w.order['m' + k], usdb(w.order['m' + k]), 'b2'])]), calc('최근 20일, 50일, 200일의 평균 가격을 각각 구해요.', '지금 > 20일 > 50일 > 200일이면 오르는 순서예요.', '지금 < 20일 < 50일 < 200일이면 내리는 순서예요.', `지금은 '${SIG.order[1][w.order.state]}'예요.`), trust(G, 'order')),
    w && ind('오르는 힘이 커지나', SIG.macd[1][w.macd.state], '', `빠른 평균과 느린 평균의 차이는 ${w1(w.macd.line)}, 그 차이의 최근 평균은 ${w1(w.macd.sig)}예요.`,
      t('p', '달리기 선수가 점점 빨라지는지 느려지는지 보는 것과 같아요. 어른들은 MACD라고 불러요.'), calc('최근 12일을 중요하게 본 빠른 평균과 26일을 본 느린 평균을 구해요.', `빠른 평균 − 느린 평균 = ${usdb(w.macd.line)}`, `이 차이의 최근 9일 평균은 ${usdb(w.macd.sig)}예요.`, `앞의 값이 뒤의 값보다 ${w.macd.state === 'up' ? '크니 오르는 힘이 커지는' : '작으니 오르는 힘이 작아지는'} 중이에요.`), Math.abs(w.macd.line - w.macd.sig) < .5 &&  t('p', '두 값이 거의 같아서 하루 만에도 바뀔 수 있어요.'), trust(G, 'macd')),
    w && ind('평소 폭을 벗어났나', SIG.band[1][w.band.state], '', `평소 움직이는 폭은 ${won(w.band.low)}부터 ${won(w.band.top)}까지이고, 지금은 ${won(N)}이에요.`,
      t('p', '강물이 강둑 안에서 흐르는지, 넘쳤는지 보는 것과 같아요. 어른들은 볼린저 밴드라고 불러요.'), gauge(Math.max(0, Math.min(100, (N - w.band.low) / (w.band.top - w.band.low) * 100)), []), t('p', '왼쪽 끝이 아래 강둑, 오른쪽 끝이 위 강둑이에요.', 'mut'), calc(`최근 20일 평균 가격은 ${won(w.band.mid)}이에요.`, '20일 동안 가격이 평균에서 보통 얼마나 떨어져 있었는지 구해요.', `그 거리의 2배를 더하고 빼면 ${usdb(w.band.top)}와 ${usdb(w.band.low)}예요.`, '이 폭 밖으로 나가는 일은 드물어요.'), trust(G, 'band')),
    ind('얼마나 흔들리나', `하루 ${p1(day(m.vol20))}`, '', `지금 가격이라면 하루에 ${won(N * day(m.vol20))}쯤 오르거나 내리는 정도예요. 평소라면 ${won(N * day(m.vol1y))}쯤이에요.`,
      t('p', '놀이기구가 얼마나 크게 흔들리는지 재는 것과 같아요. 방향은 알려 주지 않아요.'), bars([['최근 20일', m.vol20, usdb(N * day(m.vol20))], ['지난 1년', m.vol1y, usdb(N * day(m.vol1y)), 'b2']]), calc('최근 20일 동안 하루에 움직인 크기를 적어요. 올랐는지 내렸는지는 따지지 않아요.', `평균을 내면 하루 ${p1(day(m.vol20))}쯤이에요. 크게 움직인 날은 더 크게 세요.`, `1년 동안 평균은 하루 ${p1(day(m.vol1y))}쯤이에요.`, `${(day(m.vol20) * 100).toFixed(1)} ÷ ${(day(m.vol1y) * 100).toFixed(1)} = 약 ${wild.toFixed(1)}배`),
      t('p', `어른들은 하루 값에 약 15.9를 곱해 1년 크기로 바꿔 말해요. 지금은 연 ${(m.vol20 * 100).toFixed(0)}%, 지난 1년은 연 ${(m.vol1y * 100).toFixed(0)}%예요.`, 'mut')),
    ind('자주 멈춘 바닥과 천장', '', '', `${m.support[0] ? `가까운 바닥은 ${won(N * (1 + m.support[0][0]))}` : '가까운 바닥은 없음'}, ${m.resist[0] ? `가까운 천장은 ${won(N * (1 + m.resist[0][0]))}` : '가까운 천장은 없음'}예요.`,
      t('p', '공이 바닥에서 튀어 오르고 천장에 부딪혀 내려오는 것처럼, 가격이 여러 번 방향을 바꾼 자리예요.'), zone(m.resist, '천장'), zone(m.support, '바닥'), calc('지난 1년에서 앞뒤 5일보다 가장 높거나 가장 낮았던 날을 찾아요.', '가격이 2% 안쪽으로 비슷한 날끼리 한 묶음으로 모아요.', '두 번 이상 모인 자리만 남길어요.', '지금 가격보다 아래면 바닥, 위면 천장이라고 불러요.'),
      z && t('p', `옆의 '${z[1]}번'은 그 자리에서 방향을 바꾼 횟수예요.`), t('p', '많이 멈춘 자리라도 다음에는 뚫고 지나갈 수 있어요.', 'mut'))), `통과 ${ok}개`),
    shut(sec('', t('h2', 'AI의 차트 해석 자세히'), t('p', `${md(D.L.date)} 미국 마감 때 쓴 글이에요.`, 'mut'), t('p', c.verdict, 'verdict'), el('p', {}, t('span', '한 달 흐름: ' + LEAN[c.lean], 'tag'), t('span', '확신 ' + c.conf, 'tag b')), t('h3', '그렇게 보는 까닭'), ul(c.why), t('h3', '반대로 볼 수 있는 까닭'), ul(c.against),
      t('h3', '이 생각이 틀렸다고 볼 가격'), el('p', {}, t('b', `${md(D.L.date)} 마감 가격에서 ${pc(c.invalid.pct)}${D.M.date === D.L.date ? `, ${won(1000 * (1 + c.invalid.pct))}` : ''}. `), c.invalid.text)))];
}
/* 투자: 같은 종목을 뉴스·이슈·동향 관점과 차트 관점으로 나눠 본다 */
const SEG = [['all', '종합'], ['news', '뉴스·이슈·동향'], ['chart', '차트']], TREND = ['시장 전체', '시장 흐름', '금리·물가', '경기·고용'];
/* 판정은 기사 점수에서 계산한다. 1개월 확률을 움직인 폭의 합이 0.5%p보다 작으면 중립 */
const GROUP = {issue: ['뉴스·이슈', '기업, 반도체, AI 투자, 지수 구성', k => !TREND.includes(k)], trend: ['시장·경제 동향', '시장 흐름, 금리와 물가, 경기와 고용', k => TREND.includes(k)]};
const sumBy = (g, h) => Math.round((D.L.funds[sym].outlook.h[h].by || []).reduce((v, [i, x]) => v + (D.L.market.news[i] && GROUP[g][2](D.L.market.news[i].k) ? x : 0), 0) * 10) / 10;
const judge = g => { const v = sumBy(g, '21'), a = Math.abs(v); return a < .5 ? ['중립', '■', '', '좋은 소식과 나쁜 소식의 힘이 비슷해요.'] : [v > 0 ? '긍정적' : '부정적', v > 0 ? '▲' : '▼', v > 0 ? 'pos' : 'neg', `${v > 0 ? '좋은' : '나쁜'} 소식의 힘이 ${a >= 3 ? '뚜렷하게' : a >= 1.5 ? '꽤' : '조금'} 더 커요.`]; };
const badge = g => { const [l, i, c] = judge(g); return t('span', `${i} ${l}`, 'jd ' + c); };
const jrow = g => el('div', {className: 'row'}, t('span', GROUP[g][0]), badge(g));
function invNews() {
  const h = D.L.funds[sym].outlook.h, N = D.L.market.news, by = new Map(h['21'].by || []), all = mine().map(x => [x, by.get(N.indexOf(x))]).sort((a, b) => Math.abs(b[1] || 0) - Math.abs(a[1] || 0)), note = D.L.dawn?.note?.[sym];
  const pp = v => v ? sg(v, 1) + '%p' : '0', box = g => {
    const n = all.filter(([x]) => GROUP[g][2](x.k)), of = e => n.filter(([x]) => x.e === e), part = (l, e) => [t('h3', `${l} ${of(e).length}건`), of(e).length ? list(g + e, of(e), ([x, v]) => art(x, v, true)) : t('p', '해당하는 소식이 없어요.', 'mut')], mix = of('mixed');
    return sec('', el('div', {className: 'hd'}, t('h2', GROUP[g][0]), badge(g)), t('p', `${sym}에는 ${judge(g)[3]}`, 'verdict'), D.L.market.view?.[g] && t('p', D.L.market.view[g]), hzOf(D.L.funds[sym].outlook.h).map(([k, l]) => row(`${l} 확률에 준 영향`, pp(sumBy(g, k)), dir(sumBy(g, k)))),
      part('긍정적인 이유', 'plus'), part('부정적인 이유', 'minus'), mix.length ? el('details', {}, t('summary', `영향이 엇갈리는 소식 ${mix.length}건`), mix.map(([x]) => art(x, null, true))) : null);
  };
  return [head(`${sym} 뉴스·이슈·동향 결론`, null, [['뉴스·이슈', judge('issue')[1] + ' ' + judge('issue')[0], judge('issue')[2]], ['시장·경제 동향', judge('trend')[1] + ' ' + judge('trend')[0], judge('trend')[2]]], note && t('p', note, 'gapt')), shut(box('issue')), shut(box('trend')),
    sec('', t('p', '긍정과 부정은 기사마다 매긴 세기를 더해 1개월 기준으로 판정해요. 이미 나온 소식에 대한 평가이며, 주가가 그 방향으로 움직인다는 뜻은 아니에요.', 'mut'))];
}
function invChart() {
  const c = D.L.funds[sym].chart, h = D.L.funds[sym].outlook.h, m = D.M.funds[sym], near = (a, w) => a.length ? `${won(1000 * (1 + a[0][0]))}, ${pc(a[0][0])}, ${a[0][1]}번 ${w}` : '없음';
  return [head(`${sym} 차트 관점`, c.verdict, [['한 달 흐름', LEAN[c.lean]], ['해석의 확신', c.conf], ['1개월 확률을 움직인 폭', h['21'].ai ? sg(h['21'].ai) + '%p' : '0', dir(h['21'].ai)]]), shut(sec('', t('h2', '그렇게 보는 근거'), ul(c.why), t('h3', '반대 신호'), ul(c.against)), `${c.why.length + c.against.length}가지`),
    shut(sec('', t('h2', '확인할 가격대'), row('가까운 지지', near(m.support, '멈춤')), row('가까운 저항', near(m.resist, '막힘')), row('200일 평균선 대비', pc(m.gap200), dir(m.gap200)), t('h3', '해석이 틀렸다고 볼 가격'), el('p', {}, t('b', `${md(D.L.date)} 마감 가격에서 ${pc(c.invalid.pct)}${D.M.date === D.L.date ? `, ${won(1000 * (1 + c.invalid.pct))}` : ''}. `), c.invalid.text), t('p', `${D.M.date} 마감 기준이며 장중 움직임은 들어 있지 않아요.`, 'mut'), el('button', {className: 'more', onclick: () => { tab = 'chart'; draw(); scrollTo(0, 0); }}, '계산된 지표 모두 보기')))];
}
function invAll() {
  const f = D.L.funds[sym], v = f.invest, x = f.outlook.h['126'], y = f.outlook.h['252'], s = D.M.funds[sym].splits, fu = D.F?.funds[sym === 'SPY' || sym === 'AIQ' ? sym : 'QQQ'], a12 = D.M.funds[sym].dca?.['12'];
  const verdict = {good: '길게 모으기에 흐름이 좋은 편이에요.', mid: '길게 모으기에 보통인 때예요. 특별히 좋거나 나쁜 신호는 없어요.', caution: '지금은 흔들림이 커서 조심해서 볼 때예요.'}[v.env];
  const note = {good: "'우호'는 지금 사라는 뜻이 아니에요.", mid: "'중립'은 사거나 팔라는 뜻이 아니에요.", caution: "'주의'는 팔라는 뜻이 아니에요. 더 크게 흔들릴 수 있으니 조심해서 보라는 뜻이에요."}[v.env];
  const tabBtn = (l, k) => el('button', {className: 'row to', onclick: () => { tab = k; draw(); scrollTo(0, 0); }}, t('span', l), t('b', '보기 ›'));
  return [head(`${sym} 투자 결론`, verdict, [['투자 환경', ENV[v.env]], ['6개월 뒤 오를 확률', x.up + '%'], ['1년 뒤 오를 확률', y.up + '%'], a12 && a12.ep >= 10 ? ['매달 1년 모았다면', pc(a12.p50, 1), '', '과거 가운데 경우'] : null],
      a12 && a12.ep >= 10 ? t('p', `과거에 매달 같은 금액을 1년 모았을 때 가운데 경우 ${pc(a12.p50, 1)}였고, ${ten(a12.loss * 100)}은 손해로 끝났어요.`) : null,
      t('p', `${note} 소득, 비상금, 돈이 필요한 시기는 AI가 모르므로 최종 판단은 직접 하셔야 해요.`, 'mut')),
    shut(sec('', t('h2', 'AI가 쓴 종합'), t('p', v.summary))),
    shut(sec('', t('h2', '좋은 점'), ul(v.pros)), `${v.pros.length}가지`), shut(sec('', t('h2', '위험한 점'), ul(v.risks)), `${v.risks.length}가지`), shut(sec('', t('h2', '앞으로 확인할 조건'), ul(v.watch)), `${v.watch.length}가지`),
    shut(sec('', t('h2', '근거 보러 가기'), el('div', {className: 'row'}, t('span', GROUP.issue[0]), badge('issue')), el('div', {className: 'row'}, t('span', GROUP.trend[0]), badge('trend')), tabBtn('뉴스 탭에서 소식 보기', 'news'), tabBtn(`차트 탭 (한 달 흐름: ${LEAN[f.chart.lean]})`, 'chart'),
      fu && fu.rev_growth != null ? tabBtn(`실적 탭 (매출 ${pc(fu.rev_growth, 0)})`, 'fin') : null)),
    shut(dcaBox()),
    shut(sec('', t('h2', '한 달 예산을 나눠 샀다면'), row('매주 4번에 나눠 사기', `평균 ${pc(s.week4.avg, 2)}`), row('5% 떨어지면 사기', `평균 ${pc(s.dip5.avg, 2)}`), t('p', `매달 첫날 한 번에 산 것과 비교해 같은 돈으로 얼마나 더 샀는지예요. 과거 ${s.week4.n}개월 자료이며, 0에 가까우면 차이가 거의 없다는 뜻이에요.`, 'mut')))];
}
/* 적립: 과거 모든 달에 시작해 매달 같은 금액을 모았다면 마지막 날 평가액이 넣은 돈보다 얼마였는지 */
function dcaBox() {
  const A = D.M.funds[sym].dca; if (!A) return null;
  const man = v => (Math.round(v / 1e4)).toLocaleString() + '만 원', a12 = A['12'];
  return sec('', t('h2', '매달 같은 금액을 모았다면'), t('p', `${A['6']?.since ? A['6'].since.slice(0, 4) + '년 ' : ''}이후 ${sym} 기록에서, 아무 달에나 시작해 매달 같은 금액을 넣었다고 보고 모든 경우를 셌어요.`, 'mut'),
    a12 ? t('p', `월 100만 원씩 1년(1,200만 원)을 모았다면 가운데 경우 약 ${man(12e6 * (1 + a12.p50))}, 열 번 중 한 번은 ${man(12e6 * (1 + a12.p10))} 이하였어요.`, 'verdict') : null,
    ['6', '12', '24', '36'].filter(k => A[k]).map(k => { const x = A[k]; return el('div', {className: 'row'}, t('span', `${k}개월 모았을 때`, ''), t('b', x.ep < 10 ? `손실 ${pct0(x.loss)} · 사례 적음` : `손실 ${pct0(x.loss)} · 가운데 ${pc(x.p50, 0)}`, 'num')); }),
    t('p', '손실은 마지막 날 평가액이 넣은 돈보다 적었던 경우의 비율이에요. 기간이 길수록 겹치는 경우가 많아, 겹치지 않는 사례가 10번보다 적으면 사례 적음으로 표시해요. 과거 기록이며 앞으로도 같다는 뜻이 아니에요.', 'mut'));
}
const inv = () => invAll();
/* 뉴스: 산업 테마. 판정은 최근 2주 기사의 세기(z)에 그 산업의 비중(on)을 곱해 더한다. 같은 기사가 전망의 확률도 움직인다 */
const DAYS = 14, BIG = v => v >= 1 ? '비중 큼' : v >= .6 ? '비중 중간' : '비중 작음', MOOD = [['up', '▲ 긍정적인 소식', 'u', z => z > 0], ['dn', '▼ 부정적인 소식', 'd', z => z < 0], ['mx', '■ 엇갈리는 소식', 'm', z => !z]];
let nv = 'mood', nq = 'all', nm = 'all', nt = 'chip', more = {};
const tone = (v, none) => none ? ['새 소식 없음', ''] : v >= 1 ? ['▲ 긍정적', 'pos'] : v <= -1 ? ['▼ 부정적', 'neg'] : ['■ 중립', ''];
const tbadge = (v, none) => t('span', tone(v, none)[0], 'jd ' + tone(v, none)[1]);
const eff = (x, h) => { const i = D.L.market.news.findIndex(n => n.id === x.id); return i < 0 ? null : (D.L.funds[sym].outlook.h[h].by || []).find(b => b[0] === i)?.[1] || 0; };
const efft = v => v == null ? '다음 분석부터 반영' : v ? sg(v, 1) + '%p' : '거의 없음';
const item = (x, tag, rel) => el('details', {className: 'it'}, el('summary', {}, el('span', {}, el('small', {}, t('b', x.z > 0 ? '▲ 좋은 소식' : x.z < 0 ? '▼ 나쁜 소식' : '■ 엇갈림', x.z > 0 ? 'pos' : x.z < 0 ? 'neg' : ''), `${tag ? ' · ' + tag : ''} · ${md(x.d)}`), t('b', x.t, 'tt'), eff(x, '126') ? el('small', {}, `${sym} 6개월 전망에 준 영향 `, t('b', efft(eff(x, '126')), 'num ' + dir(eff(x, '126') || 0))) : null)),
  el('dl', {}, [['무슨 일인가요?', x.x], ['왜 중요한가요?', x.w], rel && [`${sym}와 무슨 관계인가요?`, rel], ['앞으로 무엇을 확인하면 되나요?', x.c], ['어려운 말 풀이', x.g]].filter(Boolean).map(([q, a]) => [t('dt', q), t('dd', a)]), t('dt', '전망에 준 영향'), t('dd', hzOf(D.L.funds[sym].outlook.h).map(([h, l]) => `${l} ${efft(eff(x, h))}`).join(', ')), t('dt', '원문'), el('dd', {}, /^https:\/\//.test(x.u) ? el('a', {href: x.u, target: '_blank', rel: 'noopener noreferrer'}, x.s + '에서 보기') : x.s, x.q ? t('small', ` · ${SRC[x.q][0]}${x.u2 ? ', 다른 매체로 확인' : ''}${x.unc ? ', 확인되지 않은 보도' : ''}`, SRC[x.q][1]) : null, x.u2 ? [el('br'), el('a', {href: x.u2, target: '_blank', rel: 'noopener noreferrer'}, (x.s2 || '다른 매체') + '에서 확인')] : null)));
/* 긴 목록은 5개씩 펼친다 */
const list = (k, a, f) => { const n = more[k] || 5; return [a.slice(0, n).map(f), a.length > n && el('button', {className: 'more', onclick: () => { more[k] = n + 10; draw(); }}, `${a.length - n}건 더 보기`)]; };
const seg2 = (id, o, v, f) => el('div', {className: 'seg ' + id, role: 'group'}, o.map(([k, l]) => el('button', {ariaPressed: String(v === k), onclick: () => { f(k); more = {}; draw(); }}, l)));
const out = () => { const x = D.L.funds[sym].outlook.h['126']; return el('div', {className: 'flow'}, t('b', '이 뉴스로 계산한 전망'), row('뉴스가 6개월 확률을 움직인 폭', x.news ? sg(x.news) + '%p' : '0', dir(x.news)), row('6개월 뒤 오를 확률', x.up + '%'), el('button', {className: 'more', onclick: () => { tab = 'look'; draw(); scrollTo(0, 0); }}, '전망 자세히 보기')); };
function themeNews() {
  const T = D.T, G = T.themes.filter(g => g.on[sym]), by = Object.fromEntries(G.map(g => [g.id, g])), since = new Date(+at(T.made) - DAYS * 864e5).toISOString().slice(0, 10);
  const all = T.news.filter(x => x.h === 'market' || by[x.h]), fresh = all.filter(x => x.d >= since), w = x => by[x.h]?.on[sym] ?? 1, name = x => by[x.h]?.name || '시장 전체', sum = a => a.reduce((v, x) => v + x.z, 0);
  const months = [...new Set(all.map(x => x.d.slice(0, 7)))], when = x => nm === 'all' || (nm === 'new' ? x.d >= since : x.d.startsWith(nm)), shown = all.filter(when), note = `${md(since)}부터 나온 최근 2주 소식`;
  if (!by[nt]) nt = G[0].id;
  const pickM = el('select', {ariaLabel: '기간', onchange: e => { nm = e.target.value; more = {}; draw(); }}, [['all', '10월부터 모두'], ['new', '최근 2주'], ...months.map(m => [m, `${m.slice(0, 4)}년 ${+m.slice(5)}월`])].map(([v, l]) => el('option', {value: v, selected: v === nm}, l)));
  const period = el('label', {className: 'per'}, '기간', pickM);
  const u = fresh.reduce((v, x) => v + Math.max(0, x.z) * w(x), 0), d = fresh.reduce((v, x) => v + Math.max(0, -x.z) * w(x), 0), mx = Math.max(u, d) || 1, line = (l, v, c, k) => el('div', {}, t('span', l), SVG('svg', {viewBox: '0 0 100 10', preserveAspectRatio: 'none', class: 'bar', 'aria-hidden': 'true'}, SVG('rect', {width: Math.max(1, v / mx * 100), height: 10, class: c})), t('b', v.toFixed(1) + '점', 'num'));
  /* 결론 카드: 최근 2주 판정, 6개월 확률이 어떻게 바뀌었는지, 확률을 가장 많이 움직인 기사 3건 */
  const X6 = D.L.funds[sym].outlook.h['126'], tone2 = !fresh.length ? 0 : Math.abs(u - d) < 1 ? 0 : u > d ? 1 : -1, big = D.L.market.news.filter(x => eff(x, '126')).sort((a, b) => Math.abs(eff(b, '126')) - Math.abs(eff(a, '126'))).slice(0, 3);
  const why = tone2 && X6.news && Math.sign(X6.news) !== tone2 ? `최근 2주는 ${tone2 < 0 ? '나쁜' : '좋은'} 소식이 많았지만, 10월부터 쌓인 ${X6.news > 0 ? '좋은' : '나쁜'} 소식이 6개월 전망에는 더 크게 남아 있어요.` : '';
  const hd = sec('card1 head', el('div', {className: 'hd'}, t('h2', `${sym} 소식 결론`), tbadge(u - d, !fresh.length)), t('p', !fresh.length ? '최근 2주 동안 새 소식이 없어요.' : tone2 === 0 ? '최근 2주는 좋은 소식과 나쁜 소식이 비슷했어요.' : tone2 > 0 ? '최근 2주는 좋은 소식이 더 많았어요.' : '최근 2주는 나쁜 소식이 더 많았어요.', 'verdict'),
    row('6개월 뒤 오를 확률', X6.news ? `뉴스 반영 전 ${X6.up - X6.news}% → ${X6.up}%` : `${X6.up}% (뉴스 영향 거의 없음)`), why && t('p', why),
    big.length ? [t('p', '확률을 가장 많이 움직인 소식', 'ech'), big.map(x => item(x, name(x), by[x.h]?.rel[sym]))] : null,
    el('details', {}, t('summary', '점수는 어떻게 매기나요?'), el('div', {className: 'bars'}, line('긍정', u, 'b3'), line('부정', d, 'b4')), t('p', `${note} ${fresh.length}건의 점수예요. 큰 소식일수록, ${sym}에서 비중이 큰 산업일수록 점수가 높아요.`, 'mut'), out()));
  const ctl = el('div', {className: 'ctlrow'}, seg2('two nv', [['mood', '긍정·부정'], ['ind', '산업별']], nv, k => nv = k), period);
  if (nv === 'mood') {
    return [hd, shut(sec('', t('h2', '기사 모두 보기'), ctl, seg2('four', [['all', '전체'], ['up', '긍정'], ['dn', '부정'], ['mx', '엇갈림']], nq, k => nq = k),
      ...MOOD.filter(g => nq === 'all' || nq === g[0]).map(([k, l, c, f]) => { const a = shown.filter(x => f(x.z)); return el('div', {className: 'side ' + c}, el('div', {className: 'hd'}, t('h3', l), t('small', a.length + '건')), a.length ? list(k, a, x => item(x, name(x), by[x.h]?.rel[sym])) : t('p', '이 기간에는 해당하는 소식이 없어요.', 'mut')); })), `${shown.length}건`, nv === 'mood' && Object.keys(more).length > 0)];
  }
  const g = by[nt], a = shown.filter(x => x.h === nt), mk = shown.filter(x => x.h === 'market'), f = h => fresh.filter(x => x.h === h);
  return [hd, sec('', ctl), sec('', t('h2', `${sym} 관련 산업`), t('p', '보고 싶은 산업을 눌러 보세요.', 'mut'), el('div', {className: 'tiles'}, G.map(x => el('button', {ariaPressed: String(x.id === nt), onclick: () => { nt = x.id; more = {}; draw(); $('#th').scrollIntoView(); }}, t('b', x.name), t('span', tone(sum(f(x.id)), !f(x.id).length)[0], tone(sum(f(x.id)), !f(x.id).length)[1]), t('small', BIG(x.on[sym])))))),
    el('section', {id: 'th'}, el('div', {className: 'hd'}, t('h2', g.name), tbadge(sum(f(nt)), !f(nt).length)), t('p', g.sum), t('p', f(nt).length ? `${note} ${f(nt).length}건으로 판정했어요.${f(nt).length < 2 ? ' 기사가 적어 근거가 약해요.' : ''}` : '최근 2주 동안 새 소식이 없어 판정하지 않았어요.', 'mut'), a.length ? list('th', a, x => item(x, '', g.rel[sym])) : t('p', '이 기간에는 소식이 없어요.', 'mut')),
    el('section', {id: 'mk'}, t('h2', '시장 전체 소식'), t('p', '모든 산업에 함께 영향을 주는 금리와 물가 소식이에요.', 'mut'), mk.length ? list('mk', mk, x => item(x)) : t('p', '이 기간에는 소식이 없어요.', 'mut'))];
}
function news() {
  const n = mine(), s = D.M.score, o = s.open;
  return [...(D.T ? [...themeNews(), sec('foot', t('p', `${kst(D.T.made)}에 모은 기사예요. 긍정과 부정은 그 산업에 좋은 소식인지 나쁜 소식인지를 뜻해요. 위의 판정은 최근 2주 기사만, 전망은 10월부터 모은 기사를 오래될수록 작게 세어 계산하므로 방향이 다를 수 있어요.`, 'mut'))] : [sec('', t('h2', `${sym} 관련 뉴스 ${n.length}건`), n.map(x => art(x, null, true)))]),
    shut(sec('', t('h2', '성적표'), ...scoreAI(k => k === 'open' || k === 'up')))];
}
/* 실적: SEC 공시로 계산한 주요 종목 재무제표. 검사를 통과한 회사만 평균에 넣는다 */
const SRC = {1: ['원자료', ''], 2: ['주요 언론', ''], 3: ['기타 출처', '']}, CHK = {ok: ['검사 통과', ''], warn: ['확인 필요', ''], fail: ['계산 못 함', '']}, pp = v => v == null ? '-' : Math.round(v * 100) + '%';
function fin() {
  const F = D.F, base = sym === 'SPY' ? 'SPY' : sym === 'AIQ' ? 'AIQ' : 'QQQ';
  if (!F) return [sec('', t('h2', '주요 종목 실적'), t('p', '재무제표 자료를 아직 받지 못했어요. 매주 일요일에 새로 계산해요.', 'mut'))];
  const f = F.funds[base], nm = s => F.names?.[s] || s;
  const list = Object.entries(F.companies).filter(([s]) => (F.hold?.[base] || []).includes(s)).sort((a, b) => F.hold[base].indexOf(a[0]) - F.hold[base].indexOf(b[0]));
  const k = (l, v, p) => el('div', {className: 'kpi'}, t('small', l), t('b', p ? pc(v, 0) : pp(v), 'num ' + (p ? dir(v) : '')));
  const lf = D.L.funds[sym].long;
  /* 결론 문장은 숫자로 만든다: 매출이 늘었나, 영업이익률이 좋아졌나, 공장·데이터센터에 쓰는 돈이 매출보다 빨리 느나 */
  const dm = f.op_margin != null && f.op_margin_prev != null ? f.op_margin - f.op_margin_prev : null;
  const verdict = f.rev_growth == null ? '실적 자료가 아직 충분하지 않아요.' : `상위 회사들의 매출이 1년 전보다 ${Math.abs(Math.round(f.rev_growth * 100))}% ${f.rev_growth >= 0 ? '늘었어요' : '줄었어요'}.${dm == null ? '' : ` 영업이익률은 ${pp(f.op_margin_prev)}에서 ${pp(f.op_margin)}로 ${dm >= .02 ? '좋아졌어요' : dm <= -.02 ? '나빠졌어요' : '비슷해요'}.`}${f.capex_growth != null && f.capex_growth > f.rev_growth ? ' 다만 공장·데이터센터에 쓰는 돈이 매출보다 빨리 늘고 있어요.' : ''}`;
  const top = list.filter(([, c]) => c.ok).slice(0, 8), mx = Math.max(.01, ...top.map(([, c]) => Math.abs(c.growth.rev_ttm)));
  const barRow = (l, v, txt) => el('div', {}, t('span', l), SVG('svg', {viewBox: '0 0 100 10', preserveAspectRatio: 'none', class: 'bar', 'aria-hidden': 'true'}, SVG('rect', {width: Math.max(1, Math.abs(v) / mx * 100), height: 10, class: v >= 0 ? 'b1' : 'b2'})), t('b', txt, 'num'));
  return [head(`${sym} 실적 결론`, verdict, [['매출 성장', pc(f.rev_growth, 0)], ['영업이익률', pp(f.op_margin), '', f.op_margin_prev != null ? `1년 전 ${pp(f.op_margin_prev)}` : null], ['남는 현금 비율', pp(f.fcf_margin)], ['공장·데이터센터 투자', pc(f.capex_growth, 0), '', '1년 전보다']], lf?.signals?.fin && row('길게 볼 때 실적 방향', ARW[lf.signals.fin.dir][0], ARW[lf.signals.fin.dir][1])),
    top.length ? shut(sec('', t('h2', '회사별 매출 성장 비교'), el('div', {className: 'bars wide'}, top.map(([s, c]) => barRow(nm(s), c.growth.rev_ttm, pc(c.growth.rev_ttm, 0)))), t('p', '최근 4개 분기 매출을 1년 전과 견준 값이에요. 위에서부터 비중이 큰 회사예요.', 'mut')), `${top.length}곳`) : null,
    lf?.fin ? shut(sec('', t('h2', 'AI가 쓴 실적 해설'), t('p', lf.fin))) : null,
    shut(sec('', t('h2', '어떻게 계산했나요?'), t('p', `상위 ${f.of}개 회사(${sym}의 약 ${Math.round(f.listed * 100)}%) 가운데 검사를 통과한 ${f.n}개(약 ${Math.round(f.covered * 100)}%)의 비중 평균이에요. 최근 4개 분기 합을 1년 전과 견줬어요.`, 'mut'),
      lf?.fin ? t('p', `AI 해설은 ${md(D.L.date)} 마감 분석이에요. 해설 속 숫자는 검사 도구가 이 화면의 재무제표 값과 맞는지 확인해요.`, 'mut') : null)),
    shut(sec('', t('h2', '회사별 실적'), list.map(([s, c]) => el('details', {className: 'it'}, el('summary', {}, el('span', {}, el('small', {}, t('b', CHK[c.check.grade][0], CHK[c.check.grade][1]), c.asof ? ` · ${md(c.asof)} 분기까지` : ''), t('b', nm(s), 'tt'),
        c.ok ? el('small', {}, `매출 ${pc(c.growth.rev_ttm, 0)} · 영업이익률 ${pp(c.margin.op)} · 남는 현금 ${pp(c.cash.fcf_margin)}`) : null, c.flags?.length ? el('small', {}, c.flags.map(x => t('b', (x[1] === 'up' ? '▲' : x[1] === 'down' ? '▼' : '') + x[0] + ' ', x[1] === 'up' ? 'pos' : x[1] === 'down' ? 'neg' : ''))) : null)),
      el('dl', {}, c.ok ? [t('dt', '최근 4개 분기의 1년 전 대비 매출'), t('dd', c.growth.rev_q.map(v => pc(v, 0)).join(' → ')), t('dt', '설비 투자 / 매출'), t('dd', pp(c.cash.capex_rev)), t('dt', '연구개발비 / 매출'), t('dd', pp(c.cash.rnd_rev))] : null,
        t('dt', '자료 검사'), t('dd', c.check.notes.length ? c.check.notes.join(' / ') : '누적 값 대조, 신선도, 이상치 검사를 모두 통과했어요.'), c.cross ? [t('dt', '다른 출처와 대조'), t('dd', `${c.cross.with}와 최근 4개 분기 매출 차이 ${(c.cross.gap * 100).toFixed(1)}%`)] : null,
        c.src ? [t('dt', '원문'), el('dd', {}, el('a', {href: c.src, target: '_blank', rel: 'noopener noreferrer'}, `${c.origin || 'SEC 공시'}${c.filed ? ` (${c.filed.form}, ${md(c.filed.date)} 접수)` : ''}에서 보기`))] : null))),
      t('p', `회사가 SEC에 낸 10-Q·10-K 숫자로 ${kst(F.made)}에 계산했어요. SEC에서 직접 받지 못하면 Finnhub가 옮긴 같은 공시 숫자를 쓰고, 그것도 없으면 Tiingo 재무제표로 계산해 "확인 필요"로 표시해요. 외국 회사와 새로 상장한 회사는 1년 전과 견줄 자료가 없어 평균에서 뺐어요. 보유 비중은 ${F.from?.[base] ? F.from[base] + ' 공개 자료, ' : ''}${md(F.holdings[base])} 기준이에요.`, 'mut')), `${list.length}곳`)];
}
const PAGE = {now, look, chart, fin, inv, news};
function pick(s) { zv = 0; zo = 0; sym = s; mem.set('sym', s); draw(); }
function draw() {
  const keep = scrollY;
  $('#tabs').replaceChildren(...TABS.map(([k, n]) => el('button', {ariaPressed: String(tab === k), onclick: () => { tab = k; draw(); scrollTo(0, 0); }}, n)));
  if (!D) { $('#when').textContent = busy ? '분석을 받는 중이에요' : '분석을 받지 못했어요'; $('#main').replaceChildren(sec('', t('p', '인터넷 연결을 확인하고 새로받기를 눌러 주세요.'))); return; }
  const {L, M} = D, d = L.dawn, made = d?.made || L.made, hours = (Date.now() - +at(made)) / 36e5, old = hours > 30;
  $('#when').textContent = `${D.off ? '연결 안 됨, 저장된 분석 · ' : ''}${md(L.date)} 미국 마감 분석 · ${kst(made)} ${d ? title(d) : '작성'}${old ? ` · ${Math.floor(hours / 24)}일 전 · ${d?.closed && d.opens && Date.now() < +at(d.opens) ? '휴장 중이라 다음 장 전까지 새 분석이 없어요' : '업데이트가 늦어지고 있어요'}` : ''}`; $('#when').className = old || D.off ? 'old' : '';
  $('#funds').replaceChildren(...ORDER.map(s => { const m = move(s).v; return el('button', {ariaPressed: String(s === sym), ariaLabel: `${s} ${NAME[s]} ${pc(m, 1)}`, onclick: () => pick(s)}, s, t('small', pc(m, 1), 'num ' + dir(m))); }));
  const Q = D.M.quality, qb = Q && Q.status !== 'ok' ? sec('qbar', t('b', Q.status === 'fail' ? '⚠ 오늘 가격 자료에 문제가 있어 지난 지표를 보여 주고 있어요.' : '⚠ 가격 자료에 확인할 점이 있어요.'), t('small', ' ' + Q.checks.filter(c => !c.ok).map(c => `${c.name}: ${c.note}`).join(' · '))) : null;
  $('#main').replaceChildren(...[qb, ...PAGE[tab]()].filter(Boolean), el('footer', {}, t('p', '해당 사이트는 AI를 기반으로 검색된 자료입니다. 참고자료만으로 활용하시길 바랍니다.'), t('p', `${L.date} 미국 마감 자료로 ${L.model}가 분석했어요. 매매 지시가 아니에요.`), views.length ? t('p', `조회 오늘 ${views[0].toLocaleString()} · 누적 ${views[1].toLocaleString()}`, 'num') : null));
  scrollTo(0, keep);
}
/* 조회수: 열 때마다 1씩 세는 공개 집계 서비스. 실패해도 앱은 그대로 쓴다 */
async function count() {
  const day = new Date(Date.now() + 324e5).toISOString().slice(0, 10), u = 'https://abacus.jasoncameron.dev/hit/ssong1013-etf-ai/';
  try {
    const v = await Promise.all(['d' + day, 'total'].map(async k => { const r = await fetch(u + k); if (!r.ok) throw 0; return (await r.json()).value; }));
    if (v.every(Number.isFinite)) { views = v; if (D) draw(); }
  } catch { /* 표시하지 않음 */ }
}
$('#sync').onclick = load;
let wide = innerWidth; addEventListener('resize', () => { if (innerWidth !== wide) { wide = innerWidth; if (D && tab === 'chart') draw(); } });
/* 홈 화면 앱은 다시 열어도 새로고침되지 않으므로, 돌아왔을 때 2분이 지났으면 새로 받는다 */
document.addEventListener('visibilitychange', () => { if (!document.hidden && Date.now() - last > 12e4) { count(); load(); } });
setInterval(() => { if (!document.hidden) load(); }, 6e5);
count(); busy = true; draw(); busy = false; load();

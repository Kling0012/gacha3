/* 参加者・抽選の絞り込み・履歴とファイル・イベントの設定 */
'use strict';
/* ===== 参加者（すべてのイベントで共通） ===== */
function personAcross(m) {
  return mine().map((p) => { const st = memberStats(p, m); const add = (p.grants || []).filter((x) => x.mid === m.id).reduce((a, x) => a + x.pt, 0); return { p, st, add, left: add - st.pt }; })
    .filter((x) => x.st.draws.length || x.add || p_drew(x.p, m));
}
const p_drew = (p, m) => p.draws.some((d) => d.mid === m.id);
function viewMembers() {
  const ps = ACCT.people;
  return `<div class="ph"><div class="ph-t"><span class="tour-hq"><h1 tabindex="-1">参加者</h1>${tourQ('members')}</span><p class="muted">${num(ps.length)} 人。すべてのイベントで共通の名簿です。名前を押すと、その人の抽選の記録・pt の動き・当たった景品がすべて確認できます。</p></div></div>
  <div class="stack-lg">
    <section class="card" aria-labelledby="add-h"><div class="card-h"><h2 id="add-h">参加者を追加</h2></div>
      <div class="card-b">${field({ id: 'new-m', label: '名前', req: true, hint: '追加した人は、どのイベントの「ガチャ実行」画面でも選べます。', attrs: 'autocomplete="off" maxlength="40" data-enter="add-member"', after: `<button type="button" class="btn primary" data-act="add-member" data-fk="add-member">${icon('plus', 'sm')}追加</button>` })}</div>
    </section>
    <section class="card" aria-labelledby="ml-h"><div class="card-h"><h2 id="ml-h">名簿</h2><span class="small muted num">${num(ps.length)} 人</span></div>
      ${ps.length ? `<div class="card-b ev-tools" style="padding-bottom: 0">
        <div class="fld ev-q"><label for="mq">名前で検索</label><input id="mq" type="search" autocomplete="off" value="${esc(S.memberQ)}" data-in="mq"></div>
        <div class="fld"><label for="msort">並べ替え</label><select id="msort" class="sel" data-in="msort">${[['recent', '最近参加した順'], ['name', '名前順'], ['pt', '残り pt の多い順']].map(([v, l]) => `<option value="${v}" ${S.msort === v ? 'selected' : ''}>${l}</option>`).join('')}</select></div>
        ${mine().length ? `<div class="fld"><p class="lbl">参加したイベント</p>${evPick('mem', { cur: S.memP || 'all', act: 'mem-p', all: 'すべてのイベント', label: '参加したイベントで絞り込む', solo: true })}</div>` : ''}
        <div class="hp-tabs">${bulkBtn('m')}</div>${bulkSlot('m')}
      </div>` : ''}
      <div id="mlist">${memberRows()}</div>
    </section>
    <p class="hint">全員分の抽選と pt の合計は「履歴」で確認できます。 <button type="button" class="linkish inline" data-act="h-kind" data-k="pt" data-go="1">履歴の pt を表示</button></p>
  </div>`;
}
/* pt はイベントごとに数える。ここでは全イベントの動きを並べて、イベントと参加者で絞る */
const ptLeftAll = (m) => mine().reduce((a, p) => a + (p.grants || []).filter((x) => x.mid === m.id).reduce((b, x) => b + x.pt, 0) - live(p).filter((d) => d.mid === m.id).reduce((b, d) => b + d.pt, 0), 0);
/* ===== 抽選の絞り込み（履歴と、参加者の「抽選の記録」で同じ物を使う） =====
   k は 'hist' か 'md'。検索・ガチャ（複数）・等級「〇〇以上」・ハズレを除く・表示形式 */
const DF_VIEWS = [['draws', '抽選単位', 'clock'], ['items', '景品単位', 'gift'], ['sum', '集計', 'dash']];
const DF0 = () => ({ q: '', gs: [], tag: '', noLose: false, view: 'draws' });
const df = (k) => S.df[k] || (S.df[k] = DF0());
const dfClear = (k) => { const v = df(k).view; S.df[k] = { ...DF0(), view: v }; };
const dfPg = (k) => (k === 'hist' ? 'h' : 'md');
const tagsOf = (p) => (p && p.tags) || TAGS0;
/* pre は イベント・参加者・状態・期間で絞った後の [{p, d}]。並びはそのまま */
function dfRun(k, pre, hp, force = false) {
  const f = df(k); const q = f.q.trim();
  const gs = new Set(f.gs.filter((x) => !hp || x.startsWith(`${hp.id}:`)));
  const needItems = force || f.view !== 'draws'; const itemF = !!(q || f.tag || f.noLose);
  const PN = new Map(ACCT.people.map((m) => [m.id, m.name]));
  const gm = new Map(); const gOf = (p, gid) => { const key = `${p.id}:${gid}`; if (!gm.has(key)) gm.set(key, G(p, gid) || null); return gm.get(key); };
  const zm = new Map(); const zOf = (g, id) => { let m = zm.get(g); if (!m) { m = new Map(g.prizes.map((z) => [z.id, z])); zm.set(g, m); } return m.get(id); };
  const mr = new Map(); const minR = (p) => { if (!mr.has(p)) { const t = tagsOf(p).find((x) => x.name === f.tag); mr.set(p, t ? t.rank : Infinity); } return mr.get(p); };
  const rk = (p, z) => (z.lose ? -1 : tagsOf(p).find((t) => t.id === z.tag)?.rank ?? -1);
  const ok = (p, z, hit) => z && !(f.noLose && z.lose) && (!f.tag || (!z.lose && rk(p, z) >= minR(p))) && (hit || z.name.includes(q));
  const draws = []; const items = [];
  pre.forEach((x) => {
    const { p, d } = x;
    if (gs.size && !gs.has(`${p.id}:${d.gid}`)) return;
    const g = gOf(p, d.gid); if (!g) return;
    if (!itemF && !needItems) { draws.push(x); return; }
    const who = PN.get(d.mid) || ''; const hit = !q || g.name.includes(q) || who.includes(q);
    let any = false; const pity = d.pity || [];
    d.items.forEach((zid, i) => { const z = zOf(g, zid); if (!ok(p, z, hit)) return; any = true; if (needItems) items.push({ p, d, g, z, i, who, pity: pity.includes(i) }); });
    if (any) draws.push(x);
  });
  return { draws, items, gs, f, q };
}
/* 絞り込みの数（「絞り込み中 · n 件」） */
const dfCount = (k, hp, extra) => { const f = df(k); return [hp, f.gs.filter((x) => !hp || x.startsWith(`${hp.id}:`)).length, f.q.trim(), f.tag, f.noLose, ...extra].filter(Boolean).length; };
/* ガチャの欄：数にかかわらず同じ形。開いたまま続けて選べるチェック一覧（検索・まとめて選ぶ・外す）。
   選んだ物は 5 個まではチップで、それより多いと「N 個を選択中」の 1 つにまとめる */
const GM = {}; const GM_MAX = 50;
const gmKey = (x) => `${x.p.id}:${x.g.id}`;
const gmSel = (k) => { const hp = GM[k].hp; return new Set(df(k).gs.filter((x) => !hp || x.startsWith(`${hp.id}:`))); };
function gmHits(k) { const c = GM[k]; const q = c.q.trim(); const sel = gmSel(k); return c.pairs.filter((x) => (c.show !== 'sel' || sel.has(gmKey(x))) && (!q || x.g.name.includes(q) || (!c.hp && pName(x.p).includes(q)))); }
function gmTabs(k) {
  const c = GM[k]; const n = gmSel(k).size;
  const t = (v, l, x) => `<button type="button" class="chip" data-act="dfgm-show" data-k="${k}" data-v="${v}" data-fk="gms-${k}-${v}" aria-pressed="${c.show === v}">${l}<span class="muted small num">${num(x)}</span></button>`;
  return t('all', 'すべて', c.pairs.length) + t('sel', '選択中', n);
}
function gmList(k) {
  const c = GM[k]; const sel = gmSel(k); const hits = gmHits(k); const q = c.q.trim();
  if (!hits.length) return `<p class="evp-more small muted">${q ? `「${esc(q)}」に合うガチャはありません` : c.show === 'sel' ? 'まだ選んでいません。「すべて」から選べます' : 'ガチャがありません'}</p>`;
  const opt = (x) => { const key = gmKey(x); return `<label class="gm-opt"><input type="checkbox" data-in="dfgm-t" data-k="${k}" data-id="${key}" ${sel.has(key) ? 'checked' : ''}><span class="gm-t"><span class="od-truncate">${esc(x.g.name)}</span><span class="sub od-truncate num">${c.hp ? '' : `${esc(pShort(x.p))} · `}${x.last ? `最後に実行した日 ${md(new Date(x.last))}` : 'まだ実行していません'}</span></span></label>`; };
  return `<p class="menu-lbl">${q ? `見つかったガチャ（${num(hits.length)} 個）` : c.show === 'sel' ? `選択中のガチャ（${num(hits.length)} 個）` : `最近実行した順（${num(hits.length)} 個）`}</p>${hits.slice(0, GM_MAX).map(opt).join('')}${hits.length > GM_MAX ? `<p class="evp-more small muted">他 ${num(hits.length - GM_MAX)} 個。名前を入力すると絞り込めます。下の「すべて選ぶ」は、見えていない分も選びます。</p>` : ''}`;
}
function gmFoot(k) {
  const c = GM[k]; const hits = gmHits(k); const n = gmSel(k).size; const q = c.q.trim();
  return `<div class="gm-foot"><button type="button" class="btn sm" data-act="dfgm-all" data-k="${k}" data-fk="gma-${k}" ${hits.length ? '' : 'disabled'}>${icon('check', 'sm')}${q ? `見つかった ${num(hits.length)} 個をすべて選ぶ` : `一覧の ${num(hits.length)} 個をすべて選ぶ`}</button><button type="button" class="btn sm" data-act="dfgm-none" data-k="${k}" data-fk="gmx-${k}" ${n ? '' : 'disabled'}>${icon('x', 'sm')}選択をすべて外す</button><span class="od-fill"></span><button type="button" class="btn sm primary" data-act="dfgm-close" data-k="${k}" data-fk="gmd-${k}">閉じる</button></div>`;
}
function gmChips(k) {
  const c = GM[k]; const by = new Map(c.pairs.map((x) => [gmKey(x), x]));
  const xs = [...gmSel(k)].map((id) => by.get(id)).filter(Boolean);
  if (xs.length > 5) return `<button type="button" class="chip" aria-pressed="true" data-act="dfgm-open" data-k="${k}" data-fk="gmo-${k}">${icon('check', 'sm')}<span class="num">${num(xs.length)}</span> 個を選択中<span class="muted"> · 確認・解除</span></button>`;
  return xs.map((x) => `<button type="button" class="chip" data-act="df-g" data-k="${k}" data-id="${gmKey(x)}" data-fk="dfg-${k}-${gmKey(x)}" aria-pressed="true" aria-label="${esc(x.g.name)} を外す"><span class="od-truncate">${esc(x.g.name)}${c.hp ? '' : `<span class="muted"> · ${esc(pShort(x.p))}</span>`}</span>${icon('x', 'sm')}</button>`).join('');
}
const gmLbl = (k) => { const n = gmSel(k).size; return n ? `（${num(n)} 個を選択中）` : GM[k].hp ? '' : '（すべてのイベントから選べます）'; };
/* 開いたまま描き直す。data＝下の一覧も更新 */
function gmPaint(k, { list = false, data = false } = {}) {
  if (!GM[k]) return;
  const set = (id, h) => { const el = document.getElementById(id); if (el) el.innerHTML = h; };
  set(`gmc-${k}`, gmChips(k)); set(`gmn-${k}`, gmLbl(k)); set(`gmb-${k}`, gmSel(k).size ? 'ガチャを選び直す' : 'ガチャを選ぶ');
  set(`gmt-${k}`, gmTabs(k)); set(`gmf-${k}`, gmFoot(k)); if (list) set(`gml-${k}`, gmList(k));
  if (data) { limReset(dfPg(k)); dfRefresh(k); }
}
function dfGachaField(k, pairs, hp) {
  if (!pairs.length) return '';
  const lm = new Map(); const L = (p) => lm.get(p) || lm.set(p, gLast(p)).get(p);
  const items = pairs.map((x) => ({ ...x, last: L(x.p).get(x.g.id)?.at || 0 })).sort((a, b) => b.last - a.last);
  const old = GM[k]; const keep = old && old.hp === hp;
  GM[k] = { pairs: items, hp, q: keep ? old.q : '', show: keep ? old.show : 'all' };
  return `<div class="fld df-gs"><p class="lbl">ガチャ<span id="gmn-${k}">${gmLbl(k)}</span></p><div class="hp-tabs df-chips" role="group" aria-label="ガチャで絞り込む（複数選択できます）"><span class="gm-chips" id="gmc-${k}">${gmChips(k)}</span>
    <details class="tmenu evpick keep df-gp" data-gm="${k}"><summary class="btn pick-btn" data-fk="pick-dfg-${k}" aria-label="ガチャを選ぶ（複数選択できます）"><span class="od-truncate" id="gmb-${k}">${gmSel(k).size ? 'ガチャを選び直す' : 'ガチャを選ぶ'}</span>${icon('chevD', 'sm')}</summary>
      <div class="menu evp-menu gm-menu"><div class="evp-q"><input type="search" autocomplete="off" placeholder="${hp ? 'ガチャ名で検索' : 'ガチャ名・イベント名で検索'}" aria-label="ガチャを検索" value="${esc(GM[k].q)}" data-in="dfgm-q" data-k="${k}"></div>
        <div class="hp-tabs gm-tabs" role="group" aria-label="一覧に出すガチャ" id="gmt-${k}">${gmTabs(k)}</div>
        <div class="evp-list" id="gml-${k}">${gmList(k)}</div>
        <div class="evp-foot" id="gmf-${k}">${gmFoot(k)}</div></div></details></div></div>`;
}
/* 状態（有効／取り消し）：pt の「種類」と同じチップ */
const stChips = (k, cur) => `<div class="fld dr"><p class="lbl">状態</p><div class="hp-tabs" role="group" aria-label="有効と取り消し">${[['all', 'すべて'], ['ok', '有効だけ'], ['void', '取り消しだけ']].map(([v, l]) => `<button type="button" class="chip" data-act="df-st" data-k="${k}" data-v="${v}" data-fk="dst-${k}-${v}" aria-pressed="${cur === v}">${l}</button>`).join('')}</div></div>`;
/* 参加者の画面のイベント：履歴と同じ、検索つきの選ぶ欄 */
const evLP = (id, evs, cur, act) => lPick(id, { items: evOrder(evs), noun: 'イベント', head: `イベント（${num(evs.length)} 件）`, ph: 'イベント名・配信者名で検索', label: 'イベントで絞り込む', txt: cur ? pName(cur) : `すべてのイベント（${num(evs.length)}）`, all: `すべてのイベント（${num(evs.length)}）`, allIcon: 'box', cur: cur ? cur.id : 'all', act, text: (p) => `${pName(p)} ${p.streamer}`,
  opt: (p, pid) => `<button type="button" class="btn quiet two" data-act="${act}" data-id="${p.id}" data-pick="${pid}" ${cur === p ? 'aria-current="true"' : ''}><span class="od-truncate">${p.pin ? '★ ' : ''}${esc(pName(p))}${p.done ? '（終了）' : ''}</span><span class="sub od-truncate">配信者: ${esc(p.streamer)}</span></button>` });
function dfTagField(k, ps) {
  const names = []; const seen = new Set();
  ps.forEach((p) => [...tagsOf(p)].sort((a, b) => b.rank - a.rank).forEach((t) => { if (!seen.has(t.name)) { seen.add(t.name); names.push(t.name); } }));
  if (!names.length) return '';
  const cur = df(k).tag;
  return `<div class="fld"><label for="dft-${k}">等級</label><select id="dft-${k}" class="sel" data-in="df-tag" data-k="${k}"><option value="">すべての等級</option>${names.map((n) => `<option value="${esc(n)}" ${cur === n ? 'selected' : ''}>${esc(n)} 以上</option>`).join('')}</select></div>`;
}
const dfSearch = (k, ph) => `<div class="fld df-q"><label for="dfq-${k}">検索</label><input id="dfq-${k}" class="inp" type="search" autocomplete="off" placeholder="${esc(ph)}" value="${esc(df(k).q)}" data-in="df-q" data-k="${k}"></div>`;
const dfNoLose = (k) => `<label class="df-chk small"><input type="checkbox" id="dfl-${k}" data-in="df-nolose" data-k="${k}" ${df(k).noLose ? 'checked' : ''}>ハズレを除く</label>`;
/* 表示形式の切り替えと「絞り込み中 · n 件」。一覧の枠の上に出す */
function dfBar(k, n, clearAct) {
  const v = df(k).view;
  return `<div class="card-h df-bar"><div class="hp-tabs df-views" role="group" aria-label="まとめ方">${DF_VIEWS.map(([x, l, ic]) => `<button type="button" class="chip" data-act="df-view" data-k="${k}" data-v="${x}" data-fk="dfv-${k}-${x}" aria-pressed="${v === x}">${icon(ic, 'sm')}${l}</button>`).join('')}</div><span class="od-fill"></span>${n ? `<span class="small num df-on">絞り込み中 · ${num(n)} 件</span><button type="button" class="btn sm quiet" data-act="${clearAct}" data-fk="${clearAct}">${icon('x', 'sm')}絞り込みを外す</button>` : ''}</div>`;
}
/* 景品単位：景品 1 つで 1 行 */
function dfItemsHTML(k, items, showEv, showWho) {
  const pg = `${dfPg(k)}-i`; const shown = items.slice(0, LIM(pg));
  const row = (x) => `<li class="${x.z.lose ? 'lose' : ''}">${useTags(x.p, () => rarZ(x.z))}<span class="row-main"><span class="row-title od-truncate">${esc(x.z.name)}</span><span class="row-sub num">${showEv ? `${esc(pShort(x.p))} · ` : ''}${esc(x.g.name)}${showWho ? ` · ${esc(x.who || '—')} さん` : ''} · ${x.d.n}連の ${x.i + 1} 個目 · ${hm(x.d.at)}</span></span>${x.pity ? '<span class="tag hot">天井</span>' : ''}${x.d.voided ? '<span class="tag bad">取り消し</span>' : ''}</li>`;
  const sumOf = (xs) => { const ok = xs.filter((x) => !x.d.voided); const w = ok.filter((x) => !x.z.lose).length; return `${num(ok.length)} 個 · 当たり ${num(w)} · ハズレ ${num(ok.length - w)}`; };
  return `<ul class="rows">${withDays(items, shown, (x) => x.d.at, row, sumOf)}</ul>${moreBar(pg, shown.length, items.length, 50, '個')}`;
}
/* 集計：回数・当たり・ハズレ、景品別、参加者別（取り消した抽選は数えない） */
function dfSumHTML(k, items, showEv, withPeople) {
  const its = items.filter((x) => !x.d.voided);
  if (!its.length) return `<div class="card-b"><p class="muted small">数えられる景品がありません（取り消した抽選は数えません）。</p></div>`;
  const w = its.filter((x) => !x.z.lose).length; const nd = new Set(its.map((x) => x.d)).size;
  const byZ = new Map(); const byM = new Map();
  its.forEach((x) => {
    const zk = `${x.p.id}:${x.g.id}:${x.z.id}`; const e = byZ.get(zk) || byZ.set(zk, { ...x, n: 0, ppl: new Set(), r: x.z.lose ? -2 : tagsOf(x.p).find((t) => t.id === x.z.tag)?.rank ?? -1 }).get(zk); e.n++; e.ppl.add(x.d.mid);
    const m = byM.get(x.d.mid) || byM.set(x.d.mid, { mid: x.d.mid, n: 0, lose: 0, zs: new Map() }).get(x.d.mid);
    if (x.z.lose) m.lose++; else { m.n++; m.zs.set(x.z.name, (m.zs.get(x.z.name) || 0) + 1); }
  });
  const zs = [...byZ.values()].sort((a, b) => b.r - a.r || b.n - a.n);
  const ms = [...byM.values()].sort((a, b) => b.n - a.n || a.lose - b.lose);
  const pz = `${dfPg(k)}-sz`, pp = `${dfPg(k)}-sp`; const zShown = zs.slice(0, LIM(pz)), mShown = ms.slice(0, LIM(pp));
  const zRow = (e) => `<li class="${e.z.lose ? 'lose' : ''}">${useTags(e.p, () => rarZ(e.z))}<span class="row-main"><span class="row-title od-truncate">${esc(e.z.name)}</span><span class="row-sub num">${showEv ? `${esc(pShort(e.p))} · ` : ''}${esc(e.g.name)}${withPeople ? ` · ${num(e.ppl.size)} 人` : ''}</span></span><span class="cnt num">×${num(e.n)}</span></li>`;
  const mRow = (e) => { const list = [...e.zs.entries()].sort((a, b) => b[1] - a[1]); const pm = ACCT.people.find((x) => x.id === e.mid);
    return `<li><span class="row-main"><span class="row-title od-truncate">${whoLink(pm)}</span><span class="row-sub">${list.length ? `${list.slice(0, 8).map(([n, c]) => `${esc(n)}×${num(c)}`).join('、')}${list.length > 8 ? ` 他 ${num(list.length - 8)} 種類` : ''}` : '当たりはありません'}</span></span><span class="num small od-nowrap">${num(e.n)} 個${e.lose ? ` · ハズレ ${num(e.lose)}` : ''}</span></li>`; };
  const csv = `<div class="df-csv">${withPeople ? `<button type="button" class="btn sm" data-act="df-csv" data-k="${k}" data-t="people" data-fk="csv-${k}-people">${icon('download', 'sm')}参加者別 CSV</button>` : ''}<button type="button" class="btn sm" data-act="df-csv" data-k="${k}" data-t="items" data-fk="csv-${k}-items">${icon('download', 'sm')}明細 CSV</button></div>`;
  return `<div class="card-b stack-md">
    <div class="pt-sum df-stats"><div class="card card-b od-stat"><span class="small muted">抽選</span><strong class="num">${num(nd)} 回</strong><span class="stat-sub small muted num">${num(its.length)} 連</span></div><div class="card card-b od-stat"><span class="small muted">当たり</span><strong class="num">${num(w)}</strong></div><div class="card card-b od-stat"><span class="small muted">ハズレ</span><strong class="num">${num(its.length - w)}</strong></div></div>
    ${csv}
    <section aria-labelledby="dfz-${k}"><h3 id="dfz-${k}" class="df-h3">景品別 <span class="small muted num">${num(zs.length)} 種類</span></h3><ul class="rows">${zShown.map(zRow).join('')}</ul>${zs.length > 10 ? moreBar(pz, zShown.length, zs.length, 50, '種類') : ''}</section>
    ${withPeople ? `<section aria-labelledby="dfm-${k}"><h3 id="dfm-${k}" class="df-h3">参加者別 <span class="small muted num">${num(ms.length)} 人</span></h3><ul class="rows">${mShown.map(mRow).join('')}</ul>${ms.length > 10 ? moreBar(pp, mShown.length, ms.length, 50, '人') : ''}</section>` : ''}
    <p class="hint">取り消した抽選は数えません。CSV には、今の絞り込みに当てはまる分が入ります。</p>
  </div>`;
}
/* CSV（Excel で開けるよう BOM つき。= などで始まる値は式にならないようにする） */
function dfCSV(k, t) {
  let sc, who = '';
  if (k === 'hist') sc = histScope(true);
  else { const m = ACCT.people.find((x) => x.id === S.route.mid); if (!m) return; sc = mdScope(m, true); who = `-${m.name}`; }
  const cell = (v) => { let x = String(v ?? ''); if (/^[=+\-@\t\r]/.test(x)) x = `'${x}`; return /[",\r\n]/.test(x) ? `"${x.replace(/"/g, '""')}"` : x; };
  const ymd = (d) => `${d.getFullYear()}/${String(d.getMonth() + 1).padStart(2, '0')}/${String(d.getDate()).padStart(2, '0')} ${hm(d)}`;
  const tname = (p, z) => (z.lose ? 'ハズレ' : tagsOf(p).find((x) => x.id === z.tag)?.name || '等級なし');
  let rows;
  if (t === 'people') {
    const by = new Map(); sc.items.filter((x) => !x.d.voided).forEach((x) => { const e = by.get(x.d.mid) || by.set(x.d.mid, { who: x.who, n: 0, lose: 0, zs: new Map() }).get(x.d.mid); if (x.z.lose) e.lose++; else { e.n++; e.zs.set(x.z.name, (e.zs.get(x.z.name) || 0) + 1); } });
    rows = [['参加者', '当たりの数', 'ハズレの数', '景品'], ...[...by.values()].sort((a, b) => b.n - a.n).map((e) => [e.who, e.n, e.lose, [...e.zs.entries()].map(([n, c]) => `${n}×${c}`).join(' / ')])];
  } else {
    rows = [['日時', 'イベント', 'ガチャ', '参加者', '何連', '何個目', '景品', '等級', '天井', '状態'], ...sc.items.map((x) => [ymd(x.d.at), pName(x.p), x.g.name, x.who, x.d.n, x.i + 1, x.z.name, tname(x.p, x.z), x.pity ? '天井' : '', x.d.voided ? '取り消し' : '有効'])];
  }
  if (rows.length < 2) { toast('書き出す記録がありません'); return; }
  const day = ymd(new Date()).slice(0, 10).replace(/\//g, '');
  dlFile(`抽選${t === 'people' ? '-参加者別' : '-明細'}${who}-${day}.csv`, new Blob([`﻿${rows.map((r) => r.map(cell).join(',')).join('\r\n')}\r\n`], { type: 'text/csv;charset=utf-8' }));
  toast(`${num(rows.length - 1)} 行を CSV にしました`);
}
let dfT = 0;
function dfRefresh(k) {
  if (k === 'hist') { const el = $('#hlist'); if (el) el.innerHTML = histHTML(); return; }
  const m = ACCT.people.find((x) => x.id === S.route.mid); const el = $('#mdlist'); if (m && el) el.innerHTML = mdListHTML(m, mdScope(m));
}
/* 抽選に出てくるガチャ（ガチャの欄に出す物） */
function dfPairs(base) { const seen = new Map(); base.forEach(({ p, d }) => { const key = `${p.id}:${d.gid}`; if (!seen.has(key)) { const g = G(p, d.gid); if (g) seen.set(key, { p, g }); } }); return [...seen.values()]; }
function ptRow(p, e, withProj, withName = true) {
  const m = ACCT.people.find((x) => x.id === e.mid);
  return `<li><span class="tag ${e.add ? 'ok' : ''}">${e.add ? '付与' : '使用'}</span><span class="row-main"><span class="row-title od-truncate">${esc(e.title)}</span><span class="row-sub num">${withProj ? `${esc(pName(p))} · ` : ''}${withName ? `${whoLink(m)} · ` : ''}${md(e.at)} ${hm(e.at)}</span></span><span class="num od-nowrap amt ${e.add ? 'plus' : ''}">${e.add ? '+' : '−'}${num(Math.abs(e.pt))}pt</span></li>`;
}
function ptScope() {
  const ps = mine(); const hp = ps.find((p) => p.id === S.ptP) || null;
  const mm = S.ptM !== 'all' && ACCT.people.some((x) => x.id === S.ptM) ? S.ptM : null;
  const r = dRange('pt'); const q = S.ptQ.trim(); const kd = S.ptKind;
  const PN = new Map(ACCT.people.map((m) => [m.id, m.name]));
  const all = (hp ? [hp] : ps).flatMap((p) => ptEntries(p).map((e) => ({ p, e })))
    .filter(({ p, e }) => (!mm || e.mid === mm) && inRange(r, e.at) && (kd === 'all' || (kd === 'add' ? e.add : !e.add)) && (!q || String(e.title || '').includes(q) || (PN.get(e.mid) || '').includes(q) || pName(p).includes(q)))
    .sort((a, b) => b.e.at - a.e.at);
  return { ps, hp, mm, r, q, kd, all, n: [hp, mm, r, q, kd !== 'all'].filter(Boolean).length };
}
function ptAllHTML() {
  const sc = ptScope(); const { hp, mm } = sc;
  const kchip = (v, l) => `<button type="button" class="chip" data-act="pt-kind" data-v="${v}" data-fk="ptk-${v}" aria-pressed="${sc.kd === v}">${l}</button>`;
  return `<div class="stack-lg">
    <section class="card card-b hist-f" aria-label="pt の記録を絞り込む">
      <div class="fld df-q"><label for="pt-q">検索</label><input id="pt-q" class="inp" type="search" autocomplete="off" placeholder="メモ・ガチャの名前・参加者の名前" value="${esc(S.ptQ)}" data-in="pt-q"></div>
      <div class="fld"><p class="lbl">イベント</p>${evPick('pt', { cur: hp ? hp.id : 'all', act: 'pt-p', all: 'すべてのイベント', label: 'イベントで絞り込む', solo: true })}</div>
      <div class="fld"><p class="lbl">参加者</p>${personPick('ptm', { cur: mm || 'all', all: 'すべての参加者', act: 'pt-m', label: '参加者で絞り込む' })}</div>
      ${dateChips('pt')}
      <div class="fld dr"><p class="lbl">種類</p><div class="hp-tabs" role="group" aria-label="付与と使用">${kchip('all', 'すべて')}${kchip('add', '付与だけ')}${kchip('use', '使用だけ')}</div></div>
    </section>
    <div id="ptbody" class="stack-lg">${ptBodyHTML(sc)}</div>
    <p class="hint">pt はイベントごとに分けて数えます。同じ人でも、イベントが違えば残りは別です。合計は、絞り込んだすべての記録の合計です。</p>
  </div>`;
}
function ptBodyHTML(sc = ptScope()) {
  const { all, hp, r } = sc;
  const sumAdd = (xs) => xs.filter((x) => x.e.add).reduce((a, x) => a + x.e.pt, 0), sumUse = (xs) => -xs.filter((x) => !x.e.add).reduce((a, x) => a + x.e.pt, 0);
  const add = sumAdd(all), use = sumUse(all); const on = sc.n > 0;
  const shown = all.slice(0, LIM('pt'));
  return `<section class="pt-sum" aria-label="合計${r ? `（${esc(dLabel('pt'))}）` : ''}"><div class="card card-b od-stat"><span class="small muted">付与した pt</span><strong class="num">${num(add)}</strong></div><div class="card card-b od-stat"><span class="small muted">使った pt</span><strong class="num">${num(use)}</strong></div><div class="card card-b od-stat"><span class="small muted">${r || sc.q || sc.kd !== 'all' ? '差（絞り込んだ分）' : '残り'}</span><strong class="num">${num(add - use)}</strong></div></section>
    <section class="card" aria-label="pt の動き">${on ? `<div class="card-h df-bar"><span class="small num df-on od-fill">絞り込み中 · ${num(sc.n)} 件 · ${num(all.length)} 件の記録</span><button type="button" class="btn sm quiet" data-act="pt-clear" data-fk="pt-clear">${icon('x', 'sm')}絞り込みを外す</button></div>` : ''}${all.length ? `<ul class="rows">${withDays(all, shown, (x) => x.e.at, ({ p, e }) => ptRow(p, e, !hp), (xs) => `付与 ${num(sumAdd(xs))}pt · 使用 ${num(sumUse(xs))}pt`)}</ul>${moreBar('pt', shown.length, all.length)}` : `<div class="empty">${icon('coins')}<p class="muted small">${on ? `${sc.q ? `「${esc(sc.q)}」で、` : ''}この絞り込みに当てはまる pt の動きはありません。` : 'まだ pt の動きはありません。「pt を付与」から始められます。'}</p>${on ? '<button type="button" class="btn sm" data-act="pt-clear" data-fk="pt-clear2">絞り込みを外す</button>' : ''}</div>`}</section>`;
}
function memberRows() {
  const q = S.memberQ.trim(); const ps = ACCT.people;
  if (!ps.length) return `<div class="empty">${icon('users')}<p class="muted small">まだ参加者がいません。上の欄から追加するか、ガチャ実行画面でその場で追加できます。</p></div>`;
  const st = peopleStats(); const s = (m) => st.get(m.id) || ST0;
  const ep = S.memP && S.memP !== 'all' ? mine().find((p) => p.id === S.memP) : null;
  let list = ps.filter((m) => (!q || m.name.includes(q)) && (!ep || s(m).evs.has(ep.id)));
  const sort = S.msort || 'recent';
  if (sort === 'name') list = [...list].sort((a, b) => a.name.localeCompare(b.name, 'ja'));
  else if (sort === 'pt') list = [...list].sort((a, b) => (s(b).add - s(b).pt) - (s(a).add - s(a).pt));
  else if (sort === 'recent') list = [...list].sort((a, b) => s(b).last - s(a).last);
  if (!list.length) return `<div class="card-b"><p class="muted small">${q ? `「${esc(q)}」に当てはまる参加者はいません。` : 'この絞り込みに当てはまる参加者はいません。'}${ep ? ` 今は「${esc(pName(ep))}」に参加した人だけを出しています。` : ''}</p></div>`;
  const shown = list.slice(0, LIM('m'));
  return `${bulkBar('m', shown.map((m) => m.id), [['bm-grant', 'pt を付与'], ['bm-del', '削除', 'danger']])}<ul class="rows">${shown.map((m) => { const x = s(m);
    return `<li class="row-btn">${S.bulk.m ? `<span class="selcell">${selBox('m', m.id, `${m.name} さん`)}</span>` : ''}<button type="button" class="row-link" data-act="go" data-to="member" data-mid="${m.id}" data-fk="ml-${m.id}"><span class="row-main"><span class="row-title od-truncate">${esc(m.name)} さん</span><span class="row-sub num">${x.evs.size ? `${num(x.evs.size)} イベント · ${num(x.rolls)} 回 · 使った ${num(x.pt)}pt · 残り ${num(x.add - x.pt)}pt · 景品 ${num(x.wins)} 件${x.last ? ` · 最後 ${md(new Date(x.last))}` : ''}` : 'まだどのイベントにも参加していません'}</span></span>${m.link ? '' : '<span class="tag bad">リンク停止中</span>'}${icon('chevR', 'sm')}</button></li>`; }).join('')}</ul>${list.length > 10 ? moreBar('m', shown.length, list.length, 50, '人') : ''}`;
}
/* 名簿から人を消す（すべてのイベントの抽選と pt の記録も消す） */
function removePeople(ids) {
  mine().forEach((p) => { p.draws = p.draws.filter((d) => !ids.has(d.mid)); p.grants = (p.grants || []).filter((x) => !ids.has(x.mid)); });
  for (let i = ACCT.people.length - 1; i >= 0; i--) if (ids.has(ACCT.people[i].id)) ACCT.people.splice(i, 1);
  S.meLinks = S.meLinks.filter((x) => !ids.has(x.mid)); if (ids.has(S.run.mid)) S.run.mid = null; if (ids.has(S.ptM)) S.ptM = 'all'; if (ids.has(S.histM)) S.histM = 'all'; S.result = null;
}
document.addEventListener('toggle', (e) => { const d = e.target; if (d.classList && d.classList.contains('pp')) { if (d.open) S.ppOpen = d.dataset.pid; else if (S.ppOpen === d.dataset.pid) S.ppOpen = null; } }, true);
const M_TABS = [['sum', 'イベントごと', 'box'], ['draw', '抽選の記録', 'clock'], ['pt', 'pt の動き', 'coins'], ['prize', '当たった景品', 'gift']];
function viewMember(m) {
  if (!m) return `<div class="card empty">${icon('alert')}<p>参加者が見つかりません</p>${backBtn('members', '参加者へ')}</div>`;
  const per = personAcross(m);
  const rolls = per.reduce((a, x) => a + x.st.rolls, 0); const pt = per.reduce((a, x) => a + x.st.pt, 0); const wins = per.reduce((a, x) => a + x.st.wins, 0);
  const left = per.reduce((a, x) => a + x.left, 0); const add = per.reduce((a, x) => a + x.add, 0);
  const draws = mine().flatMap((p) => p.draws.filter((d) => d.mid === m.id).map((d) => ({ p, d }))).sort((a, b) => b.d.at - a.d.at);
  const pts = mine().flatMap((p) => ptEntries(p).filter((e) => e.mid === m.id).map((e) => ({ p, e })));
  const last = draws.find((x) => !x.d.voided);
  const plist = per.flatMap(({ p, st }) => useTags(p, () => {
    const prizes = new Map();
    st.draws.forEach((d) => { const g = G(p, d.gid); if (!g) return; d.items.forEach((zid) => { const z = prizeOf(g, zid); if (!z || z.lose) return; const k = `${g.id}:${zid}`; const e = prizes.get(k) || { z, g, p, n: 0, r: tagOf(z.tag)?.rank ?? -1, tg: tagOf(z.tag)?.name || '等級なし', rh: rarZ(z), html: '' }; e.n++; prizes.set(k, e); }); });
    return [...prizes.values()].map((e) => ({ ...e, html: `<li>${rarZ(e.z)}<span class="row-main"><span class="row-title od-truncate">${esc(e.z.name)}</span><span class="row-sub od-truncate">${esc(pShort(p))} · ${esc(e.g.name)}</span></span><span class="cnt num">×${e.n}</span></li>` }));
  })).sort((a, b) => b.r - a.r || a.tg.localeCompare(b.tg, 'ja'));
  const cnt = { sum: per.length, draw: draws.length, pt: pts.length, prize: plist.length };
  const tab = M_TABS.some(([k]) => k === S.mTab) ? S.mTab : 'sum';
  const chip = ([k, l, ic]) => `<button type="button" class="chip" data-act="m-tab" data-k="${k}" data-fk="mt-${k}" aria-pressed="${tab === k}">${icon(ic, 'sm')}${l}<span class="muted small num">${num(cnt[k])}</span></button>`;
  const body = tab === 'draw' ? mDrawsHTML(m, draws) : tab === 'pt' ? mPtHTML(m, pts) : tab === 'prize' ? mPrizeHTML(m, plist) : mEventsHTML(m, per);
  return `<div class="ph"><div class="ph-t">${backBtn('members', '参加者')}<span class="tour-hq"><h1 tabindex="-1" class="od-keep">${esc(m.name)} さん</h1>${tourQ('member')}</span><p class="muted small">すべてのイベントで共通の参加者です。この人の記録はすべてここにあります。</p></div>
    <div class="m-head-act"><button type="button" class="btn" data-act="grant-add" data-mid="${m.id}" data-fk="m-grant">${icon('coins', 'sm')}pt を付与</button><button type="button" class="btn primary" data-act="m-run" data-mid="${m.id}" data-fk="m-run">${icon('play', 'sm')}この人で実行</button></div></div>
  <div class="stack-lg">
    <section class="od-grid stats m-sum" aria-label="数字の要約（すべてのイベント）">
      <div class="card stat"><span class="stat-l">残り pt</span><span class="stat-n num">${num(left)}<small>pt</small></span><span class="stat-sub num">付与 ${num(add)}pt · ${num(per.length)} イベントの合計</span></div>
      <div class="card stat"><span class="stat-l">抽選した回数</span><span class="stat-n num">${num(rolls)}<small>回</small></span><span class="stat-sub num">${last ? `最後に抽選した日 ${md(last.d.at)}` : 'まだ抽選していません'}</span></div>
      <div class="card stat"><span class="stat-l">使った pt</span><span class="stat-n num">${num(pt)}<small>pt</small></span></div>
      <div class="card stat"><span class="stat-l">受け取る景品</span><span class="stat-n num">${num(wins)}<small>件</small></span></div>
    </section>
    <div>
      <div class="hp-tabs mem-tabs" role="group" aria-label="この人の記録を切り替える">${M_TABS.map(chip).join('')}</div>
      ${body}
    </div>
    <section class="card" aria-labelledby="lk-h"><div class="card-h"><h2 id="lk-h">受け取りリンク</h2>${m.link ? '<span class="tag ok"><span class="dot"></span>使える</span>' : '<span class="tag bad">停止中</span>'}</div>
      <div class="card-b stack-md">
        <p class="num small od-truncate" style="${m.link ? '' : 'text-decoration: line-through'}">${esc(linkOf(m))}</p>
        <div class="od-cluster">
          ${m.link ? `<button type="button" class="btn primary" data-act="copy-link" data-mid="${m.id}" data-fk="mc-copy">${icon('link', 'sm')}リンクをコピー</button>` : ''}
          <button type="button" class="btn" data-act="open-person-receive" data-mid="${m.id}" data-fk="mc-open">${icon('eye', 'sm')}参加者向けの表示を確認</button>
          <button type="button" class="btn ${m.link ? 'danger' : ''}" data-act="toggle-link" data-mid="${m.id}" data-fk="mc-toggle">${m.link ? `${icon('pause', 'sm')}リンクを停止` : `${icon('link', 'sm')}新しいリンクを発行`}</button>
        </div>
        <p class="hint">${m.link ? 'リンクは 1 人に 1 つで、すべてのイベントの景品がまとめて並びます。期限はありません。間違った人に送った場合は停止して、新しいリンクを再発行します。' : '今のリンクは開けません。新しいリンクを発行すると、当たった景品はそのまま新しいリンクで受け取れます。'}</p>
      </div>
    </section>
    ${(() => { const dg = DC.on && DC.guilds.find((x) => x.on); const cat = dg && (dg.cats.find((c) => c.id === dg.cat) || { name: 'カテゴリなし' });
      return `<section class="card" aria-labelledby="md-h"><div class="card-h"><h2 id="md-h">Discord の送り先</h2>${dg ? '<span class="tag ok"><span class="dot"></span>自動で送る</span>' : '<span class="tag">未設定</span>'}</div>
      <div class="card-b od-row" style="flex-wrap: wrap">${dg ? `<span class="od-fill small">${esc(dg.name)} / ${esc(cat.name)} / <strong>#${esc(m.name)}</strong></span><span class="small muted">抽選のたびに結果と受け取りリンクを送ります</span>` : `<span class="od-fill small muted" style="flex-basis: 240px">Discord 連携をすると、抽選のたびに結果と受け取りリンクを自動で送れます。</span><button type="button" class="btn" data-act="go" data-to="discord" data-fk="md-go">${icon('msg', 'sm')}Discord 連携へ</button>`}</div></section>`; })()}
    <section class="card" aria-labelledby="mx-h"><div class="card-h"><h2 id="mx-h">参加者を削除</h2></div>
      <div class="card-b od-row" style="flex-wrap: wrap"><p class="od-fill small muted" style="flex-basis: 240px">名簿から削除すると、すべてのイベントで選べなくなります。</p><button type="button" class="btn danger" data-act="del-person" data-mid="${m.id}" data-fk="mx-del">${icon('trash', 'sm')}${esc(m.name)} さんを削除</button></div>
    </section>
  </div>`;
}
/* イベントごと：残り pt と回数。開くとそのイベントでの pt の動き */
function mEventsHTML(m, per) {
  return `<section class="card" aria-labelledby="pp-h"><div class="card-h"><h2 id="pp-h">イベントごと</h2><span class="small muted num">${num(per.length)} 件</span></div>
      ${per.length ? `<ul class="rows">${per.map(({ p, st, add, left }) => { const es = ptEntries(p).filter((e) => e.mid === m.id); return `<li class="pp-item"><details class="pp" data-pid="${p.id}" ${S.ppOpen === p.id ? 'open' : ''}><summary class="row-link" data-fk="pp-${p.id}"><span class="row-main"><span class="row-title od-truncate">${esc(pName(p))}</span><span class="row-sub num">${num(st.rolls)} 回 · 付与した ${num(add)}pt · 使った ${num(st.pt)}pt · 景品 ${num(st.wins)} 件</span></span><span class="pp-left num"><span class="small muted">残り</span><strong>${num(left)}pt</strong></span>${icon('chevD', 'sm')}</summary>
          <div class="pp-b"><div class="od-row" style="flex-wrap: wrap"><p class="small muted od-fill">${esc(pName(p))} での pt の動き（${num(es.length)} 件）</p><button type="button" class="btn sm" data-act="m-ev" data-pid="${p.id}" data-k="draw" data-fk="pd-${p.id}">${icon('clock', 'sm')}抽選の記録</button><button type="button" class="btn sm" data-act="grant-add" data-pid="${p.id}" data-mid="${m.id}" data-fk="pg-${p.id}">${icon('plus', 'sm')}pt を付与</button></div>
          ${es.length ? `<ul class="rows pp-rows">${es.slice(0, 10).map((e) => ptRow(p, e, false, false)).join('')}</ul>${es.length > 10 ? `<p class="small muted" style="margin-top: var(--s2)">新しい 10 件です。 <button type="button" class="linkish inline" data-act="m-ev" data-pid="${p.id}" data-k="pt">すべて表示（${num(es.length)} 件）</button></p>` : ''}` : '<p class="small muted">まだ pt の動きはありません。</p>'}</div></details></li>`; }).join('')}</ul>`
        : `<div class="empty">${icon('box')}<p class="muted small">まだどのイベントでも抽選していません。pt はイベントごとに分けて数えます。</p><button type="button" class="btn sm" data-act="grant-add" data-mid="${m.id}" data-fk="pg-new">${icon('plus', 'sm')}pt を付与</button></div>`}
    </section>`;
}
/* 抽選の記録：イベント・ガチャ・状態・期間で絞る。取り消しもここから */
function mdScope(m, force = false, all = null) {
  all = all || mine().flatMap((p) => p.draws.filter((d) => d.mid === m.id).map((d) => ({ p, d }))).sort((a, b) => b.d.at - a.d.at);
  const hp = all.some((x) => x.p.id === S.mP) ? mine().find((p) => p.id === S.mP) : null;
  const v = S.mV; const r = dRange('md');
  const pre = all.filter(({ p, d }) => (!hp || p === hp) && (v === 'all' || (v === 'void' ? d.voided : !d.voided)) && inRange(r, d.at));
  const out = dfRun('md', pre, hp, force);
  return { all, hp, v, r, pre, list: out.draws, items: out.items, q: out.q, n: dfCount('md', hp, [v !== 'all', r]) };
}
function mDrawsHTML(m, all) {
  const sc = mdScope(m, false, all); const { hp } = sc;
  const evs = [...new Set(all.map((x) => x.p))];
  return `<div class="stack-md">
    ${all.length ? `<section class="card card-b hist-f" aria-label="抽選の記録を絞り込む">
      ${dfSearch('md', '景品・ガチャの名前')}
      ${evs.length ? `<div class="fld"><p class="lbl">イベント</p>${evLP('mdp', evs, hp, 'md-p')}</div>` : ''}
      ${dateChips('md')}
      ${dfGachaField('md', dfPairs(hp ? all.filter((x) => x.p === hp) : all), hp)}
      ${dfTagField('md', hp ? [hp] : evs)}
      ${stChips('md', sc.v)}
      ${dfNoLose('md')}
    </section>` : ''}
    <section class="card" aria-label="抽選の記録" id="mdlist" tabindex="-1">${mdListHTML(m, sc)}</section>
  </div>`;
}
function mdListHTML(m, sc) {
  const { hp, list } = sc; const on = sc.n > 0; const view = df('md').view;
  if (!sc.all.length) return `<div class="empty">${icon('clock')}<p class="muted small">まだ抽選していません。</p><button type="button" class="btn sm" data-act="m-run" data-mid="${m.id}">${icon('play', 'sm')}この人で実行</button></div>`;
  const bar = dfBar('md', sc.n, 'md-clear');
  if (!list.length) return `${bar}<div class="empty">${icon('clock')}<p class="muted small">${sc.q ? `「${esc(sc.q)}」で、` : ''}この絞り込みに当てはまる抽選はありません。</p>${on ? '<button type="button" class="btn sm" data-act="md-clear" data-fk="md-clear2">絞り込みを外す</button>' : ''}</div>`;
  if (view === 'items') return bar + dfItemsHTML('md', sc.items, !hp, false);
  if (view === 'sum') return bar + dfSumHTML('md', sc.items, !hp, false);
  const lv = list.filter((x) => !x.d.voided);
  const shown = list.slice(0, LIM('md'));
  const sumOf = (xs) => { const ok = xs.filter((x) => !x.d.voided); return `${num(ok.length)} 回 · ${num(ok.reduce((a, x) => a + x.d.n, 0))} 連 · ${num(ok.reduce((a, x) => a + x.d.pt, 0))}pt`; };
  return `${bar}<div class="card-h"><p class="small muted num od-fill">${sumOf(list)}${list.length > lv.length ? ` · 取り消し ${num(list.length - lv.length)} 回` : ''}</p></div>
      <ul class="rows">${withDays(list, shown, (x) => x.d.at, ({ p, d }) => { const row = useTags(p, () => drawRow(p, d, false, false)).replace('<span class="row-sub num">', `<span class="row-sub num">${hp ? '' : `${esc(pShort(p))} · `}`);
        return row.replace(/<\/li>$/, `${d.voided ? '' : `<button type="button" class="btn icon quiet" data-act="void-draw" data-pid="${p.id}" data-did="${d.id}" data-fk="mv-${d.id}" aria-label="この抽選を取り消す">${icon('x')}</button>`}</li>`); }, sumOf)}</ul>${moreBar('md', shown.length, list.length, 50, '回')}`;
}
/* pt の動き：付与と使用。履歴の pt と同じ並び（検索 → イベント → 期間 → 種類）で絞り、絞った分の合計を出す */
const mPtAll = (m) => mine().flatMap((p) => ptEntries(p).filter((e) => e.mid === m.id).map((e) => ({ p, e })));
function mptScope(all) {
  const hp = all.some((x) => x.p.id === S.mptP) ? mine().find((p) => p.id === S.mptP) : null; const r = dRange('mpt');
  const q = S.mptQ.trim(); const kd = S.mptKind;
  const list = all.filter(({ p, e }) => (!hp || p === hp) && inRange(r, e.at) && (kd === 'all' || (kd === 'add' ? e.add : !e.add)) && (!q || String(e.title || '').includes(q) || pName(p).includes(q))).sort((a, b) => b.e.at - a.e.at);
  return { hp, r, q, kd, list, n: [hp, r, q, kd !== 'all'].filter(Boolean).length };
}
function mPtHTML(m, all) {
  const sc = mptScope(all); const evs = [...new Set(all.map((x) => x.p))];
  const kchip = (v, l) => `<button type="button" class="chip" data-act="mpt-kind" data-v="${v}" data-fk="mptk-${v}" aria-pressed="${sc.kd === v}">${l}</button>`;
  return `<div class="stack-md">
    ${all.length ? `<section class="card card-b hist-f" aria-label="pt の動きを絞り込む">
      <div class="fld df-q"><label for="mpt-q">検索</label><input id="mpt-q" class="inp" type="search" autocomplete="off" placeholder="メモ・ガチャの名前・イベントの名前" value="${esc(S.mptQ)}" data-in="mpt-q"></div>
      ${evs.length ? `<div class="fld"><p class="lbl">イベント</p>${evLP('mptp', evs, sc.hp, 'mpt-p')}</div>` : ''}
      ${dateChips('mpt')}
      <div class="fld dr"><p class="lbl">種類</p><div class="hp-tabs" role="group" aria-label="付与と使用">${kchip('all', 'すべて')}${kchip('add', '付与だけ')}${kchip('use', '使用だけ')}</div></div>
    </section>` : ''}
    <div id="mptbody" class="stack-md">${mPtBody(m, all, sc)}</div>
    <p class="hint">pt はイベントごとに分けて数えます。同じ人でも、イベントが違えば残りは別です。</p>
  </div>`;
}
function mPtBody(m, all, sc = mptScope(all)) {
  const { hp, r, list } = sc; const on = sc.n > 0; const shown = list.slice(0, LIM('mpt'));
  const sumAdd = (xs) => xs.filter((x) => x.e.add).reduce((a, x) => a + x.e.pt, 0), sumUse = (xs) => -xs.filter((x) => !x.e.add).reduce((a, x) => a + x.e.pt, 0);
  return `${all.length ? `<section class="pt-sum" aria-label="合計"><div class="card card-b od-stat"><span class="small muted">付与した pt</span><strong class="num">${num(sumAdd(list))}</strong></div><div class="card card-b od-stat"><span class="small muted">使った pt</span><strong class="num">${num(sumUse(list))}</strong></div><div class="card card-b od-stat"><span class="small muted">${r || sc.q || sc.kd !== 'all' ? '差（絞り込んだ分）' : hp ? '残り（このイベント）' : '残り（合計）'}</span><strong class="num">${num(sumAdd(list) - sumUse(list))}</strong></div></section>` : ''}
    <section class="card" aria-label="pt の動き">${on ? `<div class="card-h df-bar"><span class="small num df-on od-fill">絞り込み中 · ${num(sc.n)} 件 · ${num(list.length)} 件の記録</span><button type="button" class="btn sm quiet" data-act="mpt-clear" data-fk="mpt-clear">${icon('x', 'sm')}絞り込みを外す</button></div>` : ''}${list.length ? `<ul class="rows">${withDays(list, shown, (x) => x.e.at, ({ p, e }) => ptRow(p, e, !hp, false), (xs) => `付与 ${num(sumAdd(xs))}pt · 使用 ${num(sumUse(xs))}pt`)}</ul>${moreBar('mpt', shown.length, list.length)}`
      : `<div class="empty">${icon('coins')}<p class="muted small">${on ? `${sc.q ? `「${esc(sc.q)}」で、` : ''}この絞り込みに当てはまる pt の動きはありません。` : 'まだ pt の動きはありません。'}</p>${on ? '<button type="button" class="btn sm" data-act="mpt-clear" data-fk="mpt-clear2">絞り込みを外す</button>' : `<button type="button" class="btn sm" data-act="grant-add" data-mid="${m.id}">${icon('plus', 'sm')}pt を付与</button>`}</div>`}</section>`;
}
/* 当たった景品：等級ごとの見出しつき */
function mPrizeHTML(m, plist) {
  if (!plist.length) return `<section class="card"><div class="empty">${icon('gift')}<p class="muted small">まだ当たった景品はありません。</p></div></section>`;
  const shown = plist.slice(0, LIM('mp')); const by = new Map(); plist.forEach((e) => by.set(e.tg, (by.get(e.tg) || 0) + e.n));
  let cur = null;
  return `<section class="card" aria-label="当たった景品"><div class="card-h"><p class="small muted num od-fill">${num(plist.length)} 種類 · ${num(plist.reduce((a, e) => a + e.n, 0))} 件</p><button type="button" class="btn sm" data-act="open-person-receive" data-mid="${m.id}">${icon('eye', 'sm')}受け取りページを表示</button></div>
    <ul class="rows">${shown.map((e) => { const h = e.tg !== cur ? `<li class="grp-h day-h"><span class="row-title od-fill">${e.r >= 0 ? e.rh : esc(e.tg)}</span><span class="small muted num od-nowrap">${num(by.get(e.tg))} 件</span></li>` : ''; cur = e.tg; return h + e.html; }).join('')}</ul>${moreBar('mp', shown.length, plist.length, 50, '種類')}</section>`;
}

/* ===== 履歴・ファイル ===== */
function histProj() { return mine().find((p) => p.id === S.histP) || null; }
/* 今の絞り込み（イベントを選ぶと、ガチャと参加者はそのイベントの中だけになる） */
function histScope(force = false) {
  const hp = histProj(); const ps = hp ? [hp] : mine();
  const m = S.histM !== 'all' && ACCT.people.some((x) => x.id === S.histM) ? S.histM : null;
  const v = S.histV; const r = dRange('hist');
  const base = ps.flatMap((p) => p.draws.map((d) => ({ p, d })));
  const pre = base.filter(({ d }) => (!m || d.mid === m) && (v === 'all' || (v === 'void' ? d.voided : !d.voided)) && inRange(r, d.at)).sort((x, y) => y.d.at - x.d.at);
  const out = dfRun('hist', pre, hp, force);
  const n = dfCount('hist', hp, [m, v !== 'all', r]);
  return { hp, ps, m, v, base, pre, list: out.draws, items: out.items, q: out.q, gs: out.gs, r, n, on: n > 0 };
}
function viewHistory() {
  const ps = mine(); const sc = histScope(); const { hp } = sc;
  const pts = ps.map((p) => ({ p, n: p.draws.length }));
  const ppl = new Map(); sc.base.forEach(({ d }) => { const x = ACCT.people.find((y) => y.id === d.mid); if (x) ppl.set(x.id, x); });
  if (sc.m && !ppl.has(sc.m)) ppl.set(sc.m, ACCT.people.find((y) => y.id === sc.m));
  const sel = (id, label, opts, cur) => `<div class="fld"><label for="${id}">${label}</label><select id="${id}" class="sel" data-in="${id}">${opts.map(([v, l]) => `<option value="${v}" ${cur === v ? 'selected' : ''}>${esc(l)}</option>`).join('')}</select></div>`;
  const kind = S.histK === 'pt' ? 'pt' : 'draw';
  const kchip = (k, l, ic) => `<button type="button" class="chip" data-act="h-kind" data-k="${k}" data-fk="hk-${k}" aria-pressed="${kind === k}">${icon(ic, 'sm')}${l}</button>`;
  const head = `<div class="ph"><div class="ph-t"><span class="tour-hq"><h1 tabindex="-1">履歴</h1>${tourQ('history')}</span><p class="muted">${kind === 'pt' ? 'すべての参加者の pt の付与と使用です。1 人ずつの記録は、参加者の画面でその人を開くと確認できます。' : 'すべてのイベントの抽選を一覧で表示します。取り消した抽選も残ります。テストモードの抽選は記録されません。名前を押すと、その人の記録へ移ります。'}</p></div>${kind === 'pt' ? `<button type="button" class="btn primary" data-act="grant-add" data-fk="grant-add">${icon('plus', 'sm')}pt を付与</button>` : ''}</div>
  <div class="hp-tabs mem-tabs hist-kind" role="group" aria-label="見る記録を切り替える">${kchip('draw', '抽選', 'clock')}${kchip('pt', 'pt', 'coins')}</div>`;
  if (kind === 'pt') return head + ptAllHTML();
  return `${head}
  <div class="stack-lg">
    ${ps.length ? `<section class="card card-b hist-f" aria-label="${hp ? `${esc(pName(hp))} の中で絞り込む` : 'すべてのイベントで絞り込む'}">
      ${dfSearch('hist', '景品・参加者・ガチャの名前')}
      <div class="fld"><p class="lbl">イベント</p>${evPick('hist', { cur: hp ? hp.id : 'all', act: 'hist-p', all: `すべてのイベント（${num(pts.reduce((a, x) => a + x.n, 0))}）`, label: 'イベントで絞り込む', solo: true })}</div>
      <div class="fld"><p class="lbl">参加者</p>${personPick('hm', { only: new Set(ppl.keys()), cur: sc.m || 'all', all: hp ? 'このイベントの全員' : 'すべての参加者', act: 'hist-m', label: '参加者で絞り込む' })}</div>
      ${dateChips('hist')}
      ${dfGachaField('hist', dfPairs(sc.base), hp)}
      ${dfTagField('hist', hp ? [hp] : ps)}
      ${stChips('hist', sc.v)}
      ${dfNoLose('hist')}
    </section>` : ''}
    <section class="card" aria-label="抽選の一覧" id="hlist" tabindex="-1">${histHTML(sc)}</section>
  </div>`;
}
function histHTML(sc = histScope()) {
  const { hp, list } = sc; const view = df('hist').view;
  const bar = dfBar('hist', sc.n, 'hist-clear');
  if (!list.length) {
    const gn = [...sc.gs].map((key) => { const [pid, gid] = key.split(':'); const p = mine().find((x) => x.id === pid); return p && G(p, gid)?.name; }).filter(Boolean);
    const why = [sc.q ? `「${sc.q}」` : '', gn.length ? `ガチャ「${gn.slice(0, 3).join('」「')}」${gn.length > 3 ? ` 他 ${gn.length - 3} 個` : ''}` : '', df('hist').tag ? `${df('hist').tag} 以上` : '', df('hist').noLose ? 'ハズレを除く' : '', sc.m ? `${ACCT.people.find((x) => x.id === sc.m)?.name || ''} さん` : '', sc.v === 'ok' ? '有効だけ' : sc.v === 'void' ? '取り消しだけ' : '', sc.r ? `期間「${dLabel('hist')}」` : ''].filter(Boolean).join('・');
    return `${sc.base.length ? bar : ''}<div class="empty">${icon('clock')}<p class="muted small">${sc.on ? `${hp ? `${esc(pName(hp))} で、` : ''}${why ? `${esc(why)} に` : 'この絞り込みに'}当てはまる抽選はありません。` : hp ? 'このイベントではまだ抽選していません。' : 'まだ抽選していません。'}</p>${sc.on ? `<button type="button" class="btn sm" data-act="hist-clear" data-fk="hist-clear2">絞り込みを外す</button>` : ''}</div>`;
  }
  if (view === 'items') return bar + dfItemsHTML('hist', sc.items, !hp, true);
  if (view === 'sum') return bar + dfSumHTML('hist', sc.items, !hp, true);
  const lv = list.filter((x) => !x.d.voided);
  return `${bar}<div class="card-h"><p class="small muted num od-fill">${hp ? `${esc(pName(hp))} · ` : ''}${sc.r ? `${esc(dLabel('hist'))} · ` : ''}${num(lv.length)} 回の抽選 · ${num(lv.reduce((a, x) => a + x.d.n, 0))} 連 · ${num(lv.reduce((a, x) => a + x.d.pt, 0))}pt${list.length > lv.length ? ` · 取り消し ${list.length - lv.length} 回` : ''}</p></div><ul class="rows">${withDays(list, list.slice(0, LIM('h')), (x) => x.d.at, ({ p, d }) => {
    const row = useTags(p, () => drawRow(p, d)).replace('<span class="row-sub num">', `<span class="row-sub num">${hp ? '' : `${esc(pShort(p))} · `}`);
    const vb = d.voided ? '' : `<button type="button" class="btn icon quiet" data-act="void-draw" data-pid="${p.id}" data-did="${d.id}" data-fk="hv-${d.id}" aria-label="この抽選を取り消す">${icon('x')}</button>`;
    return row.replace(/<\/li>$/, `${vb}</li>`);
  }, (xs) => { const ok = xs.filter((x) => !x.d.voided); return `${num(ok.length)} 回 · ${num(ok.reduce((a, x) => a + x.d.n, 0))} 連 · ${num(ok.reduce((a, x) => a + x.d.pt, 0))}pt`; })}</ul>${moreBar('h', Math.min(list.length, LIM('h')), list.length)}`;
}
/* ファイルが必要なのに未設定の景品（肩書き・発送・ハズレは除く） */
function needFileList() { return mine().flatMap((p) => p.gachas.flatMap((g) => g.prizes.filter((z) => !z.lose && !z.text && !z.ship && !(z.fileId && fileOf(p, z.fileId))).map((z) => ({ p, g, z })))); }
function fileUses(fid) { return mine().flatMap((p) => p.gachas.flatMap((g) => g.prizes.filter((z) => z.fileId === fid).map((z) => ({ p, g, z })))); }
function fileUseMap() { const m = new Map(); mine().forEach((p) => p.gachas.forEach((g) => g.prizes.forEach((z) => { if (z.fileId) (m.get(z.fileId) || m.set(z.fileId, []).get(z.fileId)).push({ p, g, z }); }))); return m; }
function viewFiles() {
  const lib = ACCT.lib;
  const cap = PLAN_INFO[ACCT.plan].capB; const acc = usedBytes();
  const kinds = [['all', 'すべて'], ['image', '画像'], ['video', '動画'], ['audio', '音声'], ['file', 'その他']];
  const cnt = (k) => (k === 'all' ? lib.length : lib.filter((f) => fKind(f) === k).length);
  const nf = needFileList(); const nfG = nf[0];
  const guide = `<details class="card fguide" ${DB.fgOpen === false ? '' : 'open'}><summary data-fk="fguide">${icon('chevR', 'sm chev')}<span class="row-title od-fill">ファイル景品のしくみ</span><span class="small muted hide-sm">置いておけば、当たった人が自分で受け取ります</span></summary>
      <div class="fguide-b">
        <ol class="fguide-steps">
          <li><span class="step-n num">1</span><div><p class="row-title">ここにアップロード</p><p class="small muted">ボイス・画像・動画・PDF などを置きます。一度置けば、すべてのイベントのガチャで使えます。</p></div></li>
          <li><span class="step-n num">2</span><div><p class="row-title">景品に割り当てる</p><p class="small muted">ガチャの中身の「景品を追加」で、渡すファイルを選びます。同じファイルをいくつの景品に使っても、容量は 1 つ分です。</p></div></li>
          <li><span class="step-n num">3</span><div><p class="row-title">当たった人が自分で受け取る</p><p class="small muted">抽選すると、その人の受け取りページに当たったファイルが並びます。リンクを送れば配り終わりです。期限はなく、まとめて保存もできます。</p></div></li>
        </ol>
        <p class="free-note small">${icon('check', 'sm')}<span><b>テキストの景品は無制限。</b>肩書き・シリアルコード・メッセージなどの文字だけの景品は容量を使いません。ガチャの中身の「景品を追加」で、渡し方を「テキスト」にします。</span></p>
        <p class="free-note small">${icon('link', 'sm')}<span><b>共有リンクも利用できます。</b>容量が足りないときや大きなファイルは、${CLOUD_EX} などの共有リンクをテキストの景品にできます。</span></p>
        <div class="fguide-f">${nf.length ? `<p class="small"><span class="tag bad">未設定</span> ファイルが選ばれていない景品が ${num(nf.length)} 個あります。当たった人の受け取りページでは「準備中」と表示されます。</p><button type="button" class="btn sm" data-act="fg-open-gacha" data-pid="${nfG.p.id}" data-gid="${nfG.g.id}" data-fk="fg-gacha"><span class="od-truncate">「${esc(nfG.g.name)}」を開く</span></button>` : '<span class="od-fill"></span>'}<button type="button" class="btn sm quiet" data-act="tour" data-id="files" data-fk="fg-tour">${icon('play', 'sm')}画面上で使い方を表示</button></div>
      </div></details>`;
  return `<div class="ph"><div class="ph-t"><span class="tour-hq"><h1 tabindex="-1">ファイル</h1>${tourQ('files')}</span><p class="muted">景品として渡す画像・音声などを置いておく場所です。どのイベントの景品にも使えます。</p></div>
    <button type="button" class="btn primary" data-act="upload" data-fk="upload">${icon('upload', 'sm')}アップロード</button></div>
  <div class="stack-lg">
    ${guide}
    <section class="card card-b meter" aria-label="容量"><span class="od-row"><span class="row-title od-fill">使用容量</span><span class="num od-nowrap">${fmtSize(acc)} / ${PLAN_INFO[ACCT.plan].cap}</span></span><span class="bar" role="img" aria-label="容量の ${Math.round(usePct(acc, cap))}% を使用"><i style="--w: ${usePct(acc, cap)}%"></i></span><span class="small muted">${PLAN_INFO[ACCT.plan].name}の容量です（${num(lib.length)} 件の合計）。テキスト・リンクの景品は数えません。大きなファイルは、クラウドストレージの共有リンクで渡せます。 <button type="button" class="linkish inline" data-act="go" data-to="plan">プランを表示</button></span></section>
    ${lib.length ? `<section class="card card-b ev-tools" aria-label="ファイルを検索・並べ替える" style="margin-bottom: 0">
      <div class="fld ev-q"><label for="fq">検索</label><input id="fq" type="search" autocomplete="off" placeholder="ファイル名" value="${esc(S.fq)}" data-in="fq"></div>
      <div class="fld"><label for="fsort">並べ替え</label><select id="fsort" class="sel" data-in="fsort">${[['new', '新しい順'], ['size', '大きい順'], ['name', '名前順']].map(([v, l]) => `<option value="${v}" ${S.fsort === v ? 'selected' : ''}>${l}</option>`).join('')}</select></div>
      <div class="hp-tabs" role="group" aria-label="ファイルの種類">${kinds.map(([k, l]) => `<button type="button" class="chip" data-act="f-kind" data-k="${k}" data-fk="fk-${k}" aria-pressed="${S.fkind === k}">${l}<span class="muted small num">${num(cnt(k))}</span></button>`).join('')}</div>
      <div class="hp-tabs">${bulkBtn('f')}</div>${bulkSlot('f')}
    </section>` : ''}
    ${lib.length ? `<div id="flist">${filesHTML()}</div>`
      : `<div class="card empty">${icon('folder')}<p class="row-title">ファイルがまだありません</p><p class="muted small">最初の 1 つをアップロードすると、ガチャの景品に選べるようになります。</p><button type="button" class="btn primary" data-act="upload" data-fk="upload-empty">${icon('upload', 'sm')}最初のファイルをアップロード</button></div>`}
  </div>`;
}
function filesHTML() {
  const lib = ACCT.lib; const q = S.fq.trim(); const kd = S.fkind; const so = S.fsort;
  const xs = lib.map((f, i) => ({ f, i })).filter(({ f }) => (kd === 'all' || fKind(f) === kd) && (!q || f.name.includes(q)));
  xs.sort(so === 'size' ? (a, b) => b.f.size - a.f.size : so === 'name' ? (a, b) => a.f.name.localeCompare(b.f.name, 'ja') : (a, b) => b.i - a.i);
  if (!xs.length) return `<div class="card empty">${icon('search')}<p class="muted small">${q ? `「${esc(q)}」に合うファイルはありません。` : 'この種類のファイルはありません。'}</p></div>`;
  const um = fileUseMap(); const shown = xs.slice(0, LIM('f', 60));
  return `${bulkBar('f', shown.map((x) => x.f.id), [['bf-del', '削除', 'danger']])}<ul class="od-grid files">${shown.map(({ f }) => { const us = um.get(f.id) || []; return `<li class="card ftile">${S.bulk.f ? `<span class="ftile-sel">${selBox('f', f.id, f.name)}</span>` : ''}<span class="fthumb">${icon(kindIcon(f.kind))}</span><span class="row-title od-truncate" title="${esc(f.name)}">${esc(f.name)}</span><span class="small muted num">${KIND_L[fKind(f)]} · ${fmtSize(f.size)}</span>${us.length ? us.slice(0, 2).map((u) => `<span class="small od-truncate" title="${esc(u.p.name)} / ${esc(u.z.name)}">${esc(u.p.name)} · ${esc(u.z.name)}</span>`).join('') + (us.length > 2 ? `<span class="small muted">他 ${us.length - 2} 件</span>` : '') : '<span><span class="tag">未使用</span></span>'}<button type="button" class="btn sm quiet ftile-del" data-act="del-file" data-id="${f.id}" data-fk="fx-${f.id}" aria-label="${esc(f.name)} を削除">${icon('trash', 'sm')}削除</button></li>`; }).join('')}</ul>${xs.length > 12 ? moreBar('f', shown.length, xs.length, 60) : ''}`;
}

/* ===== 設定 ===== */
function viewSettings(p) {
  const t = p.theme;
  return `<div class="ph"><div class="ph-t"><h1 tabindex="-1">設定</h1></div></div>
  <div class="stack-lg">
    <section class="card" aria-labelledby="pj-h"><div class="card-h"><h2 id="pj-h">イベント</h2></div>
      <div class="card-b stack-md">
        ${field({ id: 'pj-name', label: 'イベント名', value: p.name, req: true, attrs: 'maxlength="40" autocomplete="off"' })}
        ${field({ id: 'pj-streamer', label: '配信者名', value: p.streamer, req: true, attrs: 'maxlength="30" autocomplete="off"', hint: '受け取りページの見出しに表示されます' })}
        <button type="button" class="btn primary" style="align-self: flex-start" data-act="save-project" data-fk="save-project">保存</button>
      </div>
    </section>
    <section class="card" aria-labelledby="wp-h"><div class="card-h"><h2 id="wp-h">ウォッチパーティー</h2></div>
      <div class="card-b stack-md">
        <p class="muted">視聴者に配布すると、抽選の結果を併せて確認できる画面です。配信ソフトに重ねて映すこともできます。</p>
        <p class="linkbox num od-truncate">https://gacha-dev.klinglab.app/w/${p.id}x7k2</p>
        <div class="od-cluster"><button type="button" class="btn" data-act="copy-text" data-t="https://gacha-dev.klinglab.app/w/${p.id}x7k2" data-fk="wp-copy">${icon('link', 'sm')}リンクをコピー</button><button type="button" class="btn" data-act="open-watch" data-fk="wp-open">${icon('tv', 'sm')}開いてみる</button></div>
      </div>
    </section>
    <section class="card" aria-labelledby="ax-h"><div class="card-h"><h2 id="ax-h">アカウント全体の設定</h2><span class="small muted">すべてのイベントに使われます</span></div>
      <ul class="rows">${[['design', '受け取りページのデザイン', 'palette', '色・フォント・背景の模様'], ['discord', 'Discord 連携', 'msg', DC.on ? '連携中' : '未連携'], ['plan', 'プラン', 'card', PLAN_INFO[ACCT.plan].name]].map(([k, l, ic, sub]) => `<li class="row-btn"><button type="button" class="row-link" data-act="go" data-to="${k}" data-fk="ax-${k}"><span class="kind" aria-hidden="true">${icon(ic, 'sm')}</span><span class="row-main"><span class="row-title">${l}</span><span class="row-sub">${sub}</span></span>${icon('chevR', 'sm')}</button></li>`).join('')}</ul>
    </section>
    <section class="card" aria-labelledby="dn-h"><div class="card-h"><h2 id="dn-h">イベントを終了</h2>${p.done ? '<span class="tag">終了</span>' : ''}</div>
      <div class="card-b stack-md"><p class="small">終了したイベントは、イベント一覧の「開催中」と、イベントを選ぶ所から非表示になります。ガチャ・抽選の記録・受け取りリンクはそのまま残り、いつでも戻せます。</p>
        <button type="button" class="btn" style="align-self: flex-start" data-act="p-done" data-pid="${p.id}" data-fk="p-done">${p.done ? '開催中に戻す' : '終了したイベントにする'}</button></div></section>
    <section class="card danger-card" aria-labelledby="dz-h"><div class="card-h"><h2 id="dz-h">取り消せない操作</h2></div>
      <div class="card-b stack-md">
        <p class="small">このイベントを削除すると、参加者・ファイル・ガチャ・抽選の記録がすべて削除され、受け取りリンクも開けなくなります。</p>
        <button type="button" class="btn danger" style="align-self: flex-start" data-act="delete-project" data-fk="delete-project">${icon('trash', 'sm')}イベントを削除</button>
      </div>
    </section>
  </div>`;
}

/* 参加者・視聴者の画面（自分の景品・ウォッチパーティーなど） */
'use strict';
/* ===== 参加者・視聴者の画面 ===== */
function prizeGroups(p, mid) { return useTags(p, () => prizeGroups0(p, mid)); }
function prizeGroups0(p, mid) {
  const ds = live(p).filter((d) => d.mid === mid);
  return p.gachas.map((g) => {
    const items = new Map();
    ds.filter((d) => d.gid === g.id).forEach((d) => d.items.forEach((zid) => { const z = prizeOf(g, zid); if (!z || z.lose) return; const e = items.get(zid) || { z, n: 0 }; e.n++; items.set(zid, e); }));
    return { g, list: [...items.values()].sort((a, b) => (tagOf(b.z.tag)?.rank ?? -1) - (tagOf(a.z.tag)?.rank ?? -1)) };
  }).filter((x) => x.list.length);
}
function drawRowsOf(g, d) {
  const by = new Map();
  d.items.forEach((zid, i) => { const e = by.get(zid) || { z: prizeOf(g, zid), n: 0, pity: false }; e.n++; if (d.pity.includes(i)) e.pity = true; by.set(zid, e); });
  return [...by.values()].sort((a, b) => (tagOf(b.z.tag)?.rank ?? -1) - (tagOf(a.z.tag)?.rank ?? -1));
}
function viewWatch() {
  const p = P(); const ds = live(p).slice().reverse();
  const bar = `<div class="pv-bar" role="note">${icon('eye', 'sm')}<span class="od-fill small">視聴者の表示（プレビュー）</span><button type="button" class="btn sm" data-act="receive-close" data-fk="w-close">配信者の画面に戻る</button></div>`;
  const d0 = ds[0];
  const head = (d) => { const g = G(p, d.gid); const m = M(p, d.mid); return { g, m }; };
  let main = `<div class="card empty">${icon('tv')}<p class="row-title">実行するとここに表示されます</p></div>`;
  if (d0) {
    const { g, m } = head(d0);
    main = `<section class="card watch-now" aria-labelledby="wn-h" aria-live="polite"><div class="card-h"><h2 id="wn-h" class="od-truncate">${esc(m ? m.name : '')} さん</h2><span class="small muted num od-nowrap">${esc(g.name)} · ${d0.n}連 · ${hm(d0.at)}</span></div>
      <ul class="rows res-list">${drawRowsOf(g, d0).map((e) => `<li class="${e.z.lose ? 'lose' : ''}">${rarZ(e.z)}<span class="row-main"><span class="row-title od-truncate">${esc(e.z.name)}</span></span>${e.pity ? '<span class="tag hot">天井</span>' : ''}<span class="cnt num">×${e.n}</span></li>`).join('')}</ul></section>
    <section class="card" aria-labelledby="wb-h"><div class="card-h"><h2 id="wb-h">これまでの結果</h2><span class="small muted num">${ds.length} 回</span></div>
      <ul class="rows">${ds.slice(1, 12).map((d) => { const x = head(d); const top = drawRowsOf(x.g, d).find((e) => !e.z.lose); return `<li><span class="row-main"><span class="row-title od-truncate">${esc(x.m ? x.m.name : '')} さん</span><span class="row-sub num">${esc(x.g.name)} · ${d.n}連 · ${hm(d.at)}</span></span>${top ? `${rarZ(top.z)}<span class="small od-truncate" style="max-width: 9em">${esc(top.z.name)}</span>` : '<span class="small muted">当たりなし</span>'}</li>`; }).join('')}</ul></section>`;
  }
  return `<div class="rcv">${bar}<main id="main" tabindex="-1" class="rcv-main watch-main">
    <header class="card rcv-head"><p class="small muted od-truncate">${esc(p.name)} · ${esc(p.streamer)}</p><div class="od-row"><h1 tabindex="-1" class="od-fill">ガチャの結果</h1><span class="tag hot"><span class="dot"></span>配信中</span></div><p class="hint">新しく実行すると、自動で最上部に表示されます。</p></header>
    ${main}</main></div>`;
}
function viewReceiveAll() {
  const p0 = P(); const m0 = M(p0, S.route.mid) || p0.members[0];
  const bar = rcvBar();
  if (!m0) return `<div class="rcv">${bar}<main id="main" tabindex="-1" class="rcv-main"><div class="card empty">${icon('inbox')}<h1 tabindex="-1" style="font-size: var(--text-xl)">まだ景品がありません</h1></div></main></div>`;
  const per = S.data.projects.filter((pp) => pp.owner === p0.owner).map((pp) => ({ pp, m: pp.members.find((x) => x.id === m0.id) })).filter((x) => x.m).map((x) => ({ ...x, groups: prizeGroups(x.pp, x.m.id) })).filter((x) => x.groups.length);
  const all = per.flatMap((x) => x.groups.flatMap((y) => y.list));
  const files = all.filter((e) => e.z.fileId);
  const pvLock = rcvLock(p0);
  const saveLbl = pvLock ? `${icon('download', 'sm')}一括保存` : S.savingAll === 'busy' ? '保存しています…' : S.savingAll === 'done' ? `${icon('check', 'sm')}保存しました` : `${icon('download', 'sm')}一括保存`;
  return `<div class="rcv" style="${themeStyle(p0.theme)}">${bar}<main id="main" tabindex="-1" class="rcv-main rcv-2">
    <div class="rcv-side${hasAd(p0) ? ' has-ad' : ''}"><header class="card rcv-head"><p class="small muted">すべてのイベント</p><h1 tabindex="-1">${esc(m0.name)} さんの景品</h1>
      <div class="rcv-sum"><div class="od-stat"><span class="small muted">イベント</span><strong class="num">${per.length} 件</strong></div><div class="od-stat"><span class="small muted">景品</span><strong class="num">${all.length} 件</strong></div></div>
      <p class="hint">このリンクに期限はありません。新しいイベントで当たると、ここにも増えます。</p></header>
    ${files.length ? `<div class="rcv-act show-lg"><div class="card card-b rcv-save"><button type="button" class="btn primary big block" data-act="save-all" data-fk="save-all-s" ${pvLock ? 'disabled' : S.savingAll === 'busy' ? 'disabled aria-busy="true"' : ''}>${saveLbl}</button><span class="xs muted num">${pvLock ? 'プレビューのため保存できません · ' : ''}ファイル ${files.length} 件</span></div></div>` : ''}${adSlot(p0, 'rect')}</div>
    <div class="rcv-content">
    ${per.length ? per.map((x) => useTags(x.pp, () => `<section class="card" aria-labelledby="ra-${x.pp.id}"><div class="card-h"><h2 id="ra-${x.pp.id}" class="od-truncate">${esc(x.pp.name)}</h2><span class="small muted od-nowrap">${esc(x.pp.streamer)}</span></div>
      <ul class="rows">${x.groups.map((y) => y.list.map((e) => { const f = e.z.fileId && fileOf(x.pp, e.z.fileId); return `<li>${rarZ(e.z)}<span class="kind" aria-hidden="true">${icon(e.z.text ? (isUrl(e.z.body) ? 'link' : 'copy') : e.z.ship ? 'gift' : kindIcon(f ? f.kind : 'file'), 'sm')}</span><span class="row-main"><span class="row-title od-truncate">${esc(e.z.name)}</span><span class="row-sub num">${esc(y.g.name)}${e.n > 1 ? ` · ${e.n} 回当たり` : ''}</span></span></li>`; }).join('')).join('')}</ul></section>`)).join('')
      : `<div class="card empty">${icon('inbox')}<p class="row-title">まだ景品がありません</p></div>`}
    ${adSlot(p0, 'banner')}
    </div>
  </main>
  ${files.length ? `<div class="rcv-bar hide-lg"><div class="rcv-bar-in"><button type="button" class="btn primary big block" data-act="save-all" data-fk="save-all" ${pvLock ? 'disabled' : S.savingAll === 'busy' ? 'disabled aria-busy="true"' : ''}>${saveLbl}</button><span class="xs muted num">${pvLock ? 'プレビューのため保存できません · ' : ''}ファイル ${files.length} 件</span></div></div>` : ''}</div>`;
}
function viewShort() {
  return `<div class="pub"><main id="main" tabindex="-1" class="auth"><div class="card"><div class="card-b od-stack" style="--od-gap: var(--s4); justify-items: center; text-align: center" role="status">
    <span class="spin" aria-hidden="true"></span><h1 tabindex="-1" style="font-size: var(--text-xl)">受け取りページを開いています</h1><p class="small muted num">https://gacha-dev.klinglab.app/s/7Qk2</p></div></div></main></div>`;
}
/* 自分の景品：配信者ごと → イベントごと → ガチャごと */
function meData() {
  const evs = S.meLinks.map((x) => { const p = S.data.projects.find((y) => y.id === x.pid); const m = p && M(p, x.mid); if (!m) return null;
    const groups = prizeGroups(p, m.id); const ds = live(p).filter((d) => d.mid === m.id);
    return { p, m, groups, kinds: groups.reduce((a, y) => a + y.list.length, 0), last: ds.length ? +ds[ds.length - 1].at : 0 }; }).filter(Boolean);
  const by = new Map();
  evs.forEach((e) => { const k = `${e.p.owner}|${e.p.streamer}`; const s0 = by.get(k) || by.set(k, { id: stKey(k), name: e.p.streamer, evs: [] }).get(k); s0.evs.push(e); });
  const ss = [...by.values()]; ss.forEach((x) => { x.evs.sort((a, b) => b.last - a.last); x.last = x.evs[0]?.last || 0; x.kinds = x.evs.reduce((a, e) => a + e.kinds, 0); });
  return ss.sort((a, b) => b.last - a.last);
}
const stKey = (k) => `st${[...k].reduce((h, c) => (Math.imul(h, 31) + c.charCodeAt(0)) >>> 0, 7).toString(36)}`;
function meHitSt(st, q) {
  if (!q) return true; const hit = (t) => String(t).includes(q);
  return hit(st.name) || st.evs.some((e) => hit(e.p.name) || e.groups.some((y) => hit(y.g.name) || y.list.some((x) => hit(x.z.name))));
}
/* 配信者の一覧（左の欄とスマホの選択で共通） */
function meNavHTML(ss, sfx = '') {
  const q = (S.meQ || '').trim(); const sq = (S.meStQ || '').trim(); const cur = S.meSt || 'all';
  const base = ss.filter((st) => meHitSt(st, q));
  const list = base.filter((st) => !sq || st.name.includes(sq));
  if (S.meSort === 'name') list.sort((x, y) => x.name.localeCompare(y.name, 'ja'));
  const row = (id, av, title, sub) => `<li><button type="button" class="row-link" data-act="me-pick" data-id="${id}" data-sfx="${sfx}" data-fk="mp-${id}${sfx}" ${cur === id ? 'aria-current="true"' : ''}>${av}<span class="row-main"><span class="row-title od-truncate">${title}</span><span class="row-sub num">${sub}</span></span></button></li>`;
  return `<ul class="rows me-nav">${row('all', `<span class="me-av sm me-av-all" aria-hidden="true">${icon('users', 'sm')}</span>`, 'すべての配信者', q ? `検索に合う配信者 ${num(base.length)} 人` : `配信者 ${num(base.length)} 人`)}${list.map((st) => row(st.id, `<span class="me-av sm" aria-hidden="true">${esc([...st.name][0] || '?')}</span>`, esc(st.name), `イベント ${st.evs.length} · 景品 ${st.kinds} 種類`)).join('')}${list.length ? '' : `<li class="me-nav-none small muted">${sq ? `「${esc(sq)}」に合う配信者はいません` : '検索に合う配信者はいません'}</li>`}</ul>`;
}
function mePickerHTML(ss, sfx) {
  const tools = `<div class="me-nav-tools"><label for="me-stq${sfx}" class="sr-only">配信者を名前で絞り込む</label><input id="me-stq${sfx}" type="search" autocomplete="off" placeholder="配信者の名前で絞り込む" value="${esc(S.meStQ || '')}" data-in="me-stq">
    <div class="me-sort" role="group" aria-label="並び順">${[['recent', '最近当たった順'], ['name', '名前順']].map(([k, l]) => `<button type="button" class="chip" data-act="me-sort" data-k="${k}" data-fk="ms-${k}${sfx}" aria-pressed="${(S.meSort || 'recent') === k}">${l}</button>`).join('')}</div></div>`;
  return `${tools}<div class="me-nav-box${sfx ? ' me-nav-box-m' : ''}" data-me-nav="${sfx}">${meNavHTML(ss, sfx)}</div>`;
}
function meRefreshNav() { const ss = meData(); document.querySelectorAll('[data-me-nav]').forEach((b) => { b.innerHTML = meNavHTML(ss, b.dataset.meNav); }); }
function meListHTML() {
  const q = (S.meQ || '').trim(); const all = meData();
  if (!all.length) return `<div class="card empty">${icon('inbox')}<p class="row-title">まだ景品がありません</p><p class="muted small">受け取りページの「他のイベントの景品も一覧表示」から取り込むか、受け取ったリンクを登録してください。</p></div>`;
  let cur = S.meSt && S.meSt !== 'all' ? all.find((x) => x.id === S.meSt) : null;
  if (!cur) S.meSt = 'all';
  const ss = cur ? [cur] : all; const lim = S.meLim || 20;
  const hit = (t) => !q || String(t).includes(q);
  let shown = 0; let more = 0;
  const out = ss.map((st) => {
    const evs = st.evs.map((e) => {
      const all = hit(st.name) || hit(e.p.name);
      const gs = e.groups.map((y) => ({ g: y.g, list: all || hit(y.g.name) ? y.list : y.list.filter((x) => hit(x.z.name)) })).filter((y) => y.list.length);
      if (!all && !gs.length) return '';
      const key = `${e.p.id}:${e.m.id}`; const isNew = S.meHi === key;
      const body = useTags(e.p, () => gs.map((y) => `<div class="me-g"><h4 class="me-g-h"><span class="od-truncate">${esc(y.g.name)}</span><span class="small muted num od-nowrap">${y.list.length} 種類</span></h4><ul class="rows">${y.list.map((x) => { const f = x.z.fileId && fileOf(e.p, x.z.fileId);
        return `<li>${rarZ(x.z)}<span class="kind" aria-hidden="true">${icon(x.z.text ? (isUrl(x.z.body) ? 'link' : 'copy') : x.z.ship ? 'gift' : kindIcon(f ? f.kind : 'file'), 'sm')}</span><span class="row-main"><span class="row-title od-truncate">${esc(x.z.name)}</span><span class="row-sub num">${x.z.text ? (isUrl(x.z.body) ? 'リンク' : 'テキスト') : x.z.ship ? '配信者から発送' : f ? fmtSize(f.size) : '準備中'}</span></span>${x.n > 1 ? `<span class="cnt num">×${x.n}</span>` : ''}</li>`; }).join('')}</ul></div>`).join(''));
      return `<details class="me-ev${isNew ? ' me-new' : ''}" ${isNew || q || (cur && st.evs.length <= 3) ? 'open' : ''}><summary>${icon('chevR', 'sm chev')}<span class="me-ev-t"><span class="row-title od-truncate">${esc(e.p.name)}</span><span class="row-sub num">${esc(e.m.name)} さん · 景品 ${e.kinds} 種類${e.last ? ` · 最後に当たった日 ${md(new Date(e.last))}` : ''}</span></span>${isNew ? '<span class="tag hot">取り込みました</span>' : ''}${e.m.claim ? `<span class="tag info" title="このアカウント専用のリンクです">${icon('shield', 'sm')}専用</span>` : ''}</summary>
        <div class="me-ev-b"><div class="od-cluster me-ev-act"><button type="button" class="btn sm" data-act="me-open" data-id="${e.p.id}" data-mid="${e.m.id}" data-fk="mo-${e.p.id}${e.m.id}">${icon('palette', 'sm')}配信者のデザインで開く</button><button type="button" class="btn sm quiet" data-act="me-del" data-id="${e.p.id}" data-mid="${e.m.id}" aria-label="${esc(e.p.name)} を一覧から外す">${icon('x', 'sm')}一覧から外す</button></div>
        ${body || '<p class="small muted">まだ景品がありません</p>'}</div></details>`;
    }).join('');
    if (!evs) return '';
    if (!cur && shown >= lim) { more++; return ''; }
    shown++;
    return `<section class="card me-st" id="ms-${st.id}" aria-labelledby="msh-${st.id}"><div class="card-h me-st-h"><span class="me-av sm" aria-hidden="true">${esc([...st.name][0] || '?')}</span><h2 id="msh-${st.id}" tabindex="-1" class="od-truncate">${esc(st.name)}</h2><span class="small muted num od-nowrap">イベント ${st.evs.length} · 景品 ${st.kinds} 種類</span></div>${evs}</section>`;
  }).join('');
  const back = cur ? `<div class="me-cur od-row"><span class="small od-fill"><b>${esc(cur.name)}</b> さんの景品だけを表示しています</span><button type="button" class="btn sm" data-act="me-pick" data-id="all" data-fk="me-back-all">すべての配信者を表示</button></div>` : '';
  const moreBtn = more ? `<button type="button" class="btn me-more" data-act="me-more" data-fk="me-more">さらに表示（残り ${num(more)} 人）</button>` : '';
  if (!out) return back + `<div class="card empty">${icon('search')}<p class="row-title">「${esc(q)}」に合う景品はありません</p></div>`;
  return back + out + moreBtn;
}
function viewMe() {
  const ss = meData(); const nEv = ss.reduce((a, x) => a + x.evs.length, 0); const nK = ss.reduce((a, x) => a + x.kinds, 0);
  const demo = S.pvDemo && isPv() ? `<div class="pv-bar" role="note">${icon('eye', 'sm')}<span class="od-fill small">参加者の表示（プレビュー）：アカウントに取り込んだあとの一覧</span><button type="button" class="btn sm" data-act="receive-close" data-fk="rcv-close">配信者の画面に戻る</button></div>` : '';
  return demo + pubShell(`<div class="me2">
    <div class="ph"><div class="ph-t">${backBtn('top', 'トップへ')}<span class="tour-hq"><h1 tabindex="-1">自分の景品</h1>${tourQ('box')}</span><p class="muted">${S.uid || demo ? '取り込んだ受け取りリンクを、配信者ごと・イベントごと・ガチャごとにまとめています。どの端末からでも同じ一覧です。' : 'お持ちの受け取りリンクを登録しておくと、後で一覧から開けます。今はこの端末だけに保存されます。'}</p></div></div>
    <div class="me2-grid">
      <aside class="me2-side">
        <section class="card" aria-labelledby="ma-h"><div class="card-h"><h2 id="ma-h">受け取りリンクを登録する</h2></div><div class="card-b stack-md">
          ${field({ id: 'me-url', label: '受け取りリンク', attrs: 'type="url" inputmode="url" placeholder="https://…/s/…" autocomplete="off" data-enter="me-add"', value: S.meFill || '', hint: '配信者から届いた受け取りページのアドレスです', after: `<button type="button" class="btn primary" data-act="me-add" data-fk="me-add">${icon('plus', 'sm')}追加</button>` })}
        </div></section>
        <section class="card me-side-card" aria-labelledby="mst-h"><div class="card-h"><h2 id="mst-h">配信者</h2><span class="small muted num">${num(ss.length)} 人</span></div>
          ${ss.length ? mePickerHTML(ss, '') : '<p class="small muted card-b">まだいません</p>'}</section>
        ${S.uid || demo ? '' : '<p class="small muted">ログインすると、別の端末でも同じ一覧を確認できます。 <button type="button" class="linkish inline" data-act="go" data-to="login">ログイン</button></p>'}
      </aside>
      <div class="me2-main">
        ${ss.length ? `<details class="me-mpick"><summary class="btn pick-btn" data-fk="me-mpick"><span class="od-truncate">配信者: ${esc(ss.find((x) => x.id === S.meSt)?.name || 'すべて')}</span><span class="small muted num od-nowrap">${num(ss.length)} 人</span>${icon('chevD', 'sm')}</summary><div class="card me-mpick-b">${mePickerHTML(ss, '-m')}</div></details>` : ''}
        <div class="me2-tools"><div class="fld od-fill"><label for="me-q">景品を検索</label><input id="me-q" type="search" autocomplete="off" placeholder="配信者・イベント・ガチャ・景品の名前" value="${esc(S.meQ || '')}" data-in="me-q"></div>
          <p class="small muted num me2-sum">配信者 ${ss.length} · イベント ${nEv} · 景品 ${nK} 種類</p></div>
        <div id="me-list" class="stack-md" aria-live="polite">${meListHTML()}</div>
      </div>
    </div></div>`);
}

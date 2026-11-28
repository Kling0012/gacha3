/* イベント一覧・ガチャ（すべて）・ダッシュボード・ガチャ一覧と中身・ガチャ実行 */
'use strict';
/* ===== イベント一覧 ===== */
function evListState() {
  const all = projs(); const q = (S.pq || '').trim(); const tab = S.ptab || 'live'; const sort = S.psort || 'used';
  let ps = all.filter((p) => (tab === 'done' ? p.done : !p.done));
  if (q) ps = ps.filter((p) => p.name.includes(q) || p.streamer.includes(q));
  if (sort === 'used') ps = evOrder(ps);
  else { ps = [...ps].sort(sort === 'name' ? (a, b) => a.name.localeCompare(b.name, 'ja') : (a, b) => (b.created || pUsed(b)) - (a.created || pUsed(a))); ps = [...ps.filter((p) => p.pin), ...ps.filter((p) => !p.pin)]; }
  return { all, q, tab, ps };
}
const pinBtn = (p) => `<button type="button" class="btn icon quiet sm ev-pin" data-act="p-pin" data-pid="${p.id}" aria-pressed="${!!p.pin}" aria-label="「${esc(p.name)}」をピン留め" title="${p.pin ? 'ピン留めを外す' : 'ピン留めする'}">${p.pin ? '★' : '☆'}</button>`;
function projListHTML() {
  const { all, q, tab, ps } = evListState();
  if (!all.length) return `<div class="card empty">${icon('folder')}<p class="row-title">イベントがありません</p><p class="muted small">配信の企画ごとにイベントを作成すると、ガチャと抽選の記録を一括管理できます。</p></div>`;
  if (!ps.length) return `<div class="card empty">${icon('search')}<p class="row-title">${q ? `「${esc(q)}」に合うイベントはありません` : tab === 'done' ? '終了したイベントはありません' : '開催中のイベントはありません'}</p>${q ? '<p class="muted small">イベント名の一部や、配信者名でも検索できます。</p>' : ''}</div>`;
  const lim = S.plim || 30; const shown = ps.slice(0, lim);
  const body = viewOf('p') === 'list'
    ? `<ul class="card rows ev-rows">${shown.map((p) => { const st = projStats(p); return `<li>${pinBtn(p)}<button type="button" class="row-link" data-act="open-project" data-pid="${p.id}" data-fk="pj-${p.id}"><span class="row-title od-truncate">${esc(p.name)}</span><span class="row-sub od-truncate num">配信者: ${esc(p.streamer)} · ガチャ ${st.gachas} · 抽選 ${num(st.rolls)} 回 · ${pUsed(p) ? `最後に使った日 ${md(new Date(pUsed(p)))}` : '未使用'}</span></button><button type="button" class="btn sm quiet" data-act="p-done" data-pid="${p.id}">${p.done ? '開催中に戻す' : '終了'}</button></li>`; }).join('')}</ul>`
    : `<ul class="grid-cards">${shown.map((p) => { const st = projStats(p); const last = live(p).slice(-1)[0]; return `<li class="pcard-li"><button type="button" class="card pcard" data-act="open-project" data-pid="${p.id}" data-fk="pj-${p.id}">
      <span class="pcard-name od-truncate">${esc(p.name)}</span>
      <span class="small muted">配信者: ${esc(p.streamer)}${p.done ? ' · <span class="tag">終了</span>' : ''}</span>
      <span class="small num">ガチャ ${st.gachas} · 参加者 ${st.members} · 抽選 ${num(st.rolls)} 回</span>
      <span class="small muted">${last ? `最後の抽選: ${md(last.at)} ${hm(last.at)}` : 'まだ抽選していません'}</span>
    </button>${pinBtn(p)}</li>`; }).join('')}</ul>`;
  return `${body}<div class="ev-more">${ps.length > lim ? `<span class="small muted num">${shown.length} / ${ps.length} 件</span><button type="button" class="btn" data-act="p-more" data-fk="p-more">さらに表示</button>` : `<span class="small muted num">${ps.length} 件</span>`}</div>`;
}
function viewProjects() {
  const all = projs(); const tab = S.ptab || 'live'; const nDone = all.filter((p) => p.done).length; const nLive = all.length - nDone;
  const chip = (k, l, n) => `<button type="button" class="chip" data-act="p-tab" data-k="${k}" data-fk="pt-${k}" aria-pressed="${tab === k}">${l}<span class="muted small num">${num(n)}</span></button>`;
  return `<div class="ph"><div class="ph-t"><h1 tabindex="-1">イベント</h1><p class="muted">配信のイベントごとに、ガチャと pt の記録をまとめます。参加者とファイルはすべてのイベントで共通です。</p></div>
    <button type="button" class="btn primary" data-act="new-project" data-fk="new-project">${icon('plus', 'sm')}新しいイベント</button></div>
  ${all.length ? `<section class="card card-b ev-tools" aria-label="イベントを検索・並べ替える">
    <div class="fld ev-q"><label for="pq">検索</label><input id="pq" type="search" autocomplete="off" placeholder="イベント名・配信者名" value="${esc(S.pq || '')}" data-in="pq"></div>
    <div class="fld"><label for="psort">並べ替え</label><select id="psort" class="sel" data-in="psort">${[['used', '最近使った順'], ['new', '作成順'], ['name', '名前順']].map(([v, l]) => `<option value="${v}" ${(S.psort || 'used') === v ? 'selected' : ''}>${l}</option>`).join('')}</select></div>
    <div class="hp-tabs" role="group" aria-label="表示するイベント">${chip('live', '開催中', nLive)}${chip('done', '終了', nDone)}</div>
  </section>` : ''}
  <div id="plist">${projListHTML()}</div>`;
}

/* ===== ガチャ（すべて）：単体のガチャと各イベントのガチャ ===== */
function libHTML() {
  const F = gf('lib'); const q = (S.lq || '').trim(); const lp = S.libP && S.libP !== 'all' ? projs().find((p) => p.id === S.libP) : null;
  const ids = []; const pairsOf = (p) => p.gachas.map((g) => ({ p, g }));
  const list = (xs, k, d) => { xs.slice(0, LIM(k, d)).forEach((x) => ids.push(`${x.p.id}:${x.g.id}`)); return gListHTML(xs, { k, d, sel: 'lg', lib: true, view: viewOf('g'), ord: gOrdOk('lib') }); };
  const so = gFilter(solos().flatMap(pairsOf), q, F.st, F.sort);
  const groups = evOrder(lp ? [lp] : projs().filter((p) => !p.done)).map((p) => ({ p, xs: gFilter(pairsOf(p), q, F.st, F.sort) })).filter((x) => x.xs.length);
  const hidden = lp ? 0 : projs().filter((p) => p.done && p.gachas.length).length;
  const soloSec = lp ? '' : `<section class="lib-sec" aria-labelledby="lb-solo"><h2 id="lb-solo" class="lib-h">単体のガチャ<span class="small muted num">${num(so.length)}</span></h2>
    ${so.length ? list(so, 'lb-solo', 20)
      : `<div class="card empty">${icon('gift')}<p class="muted small">${q || F.st !== 'all' ? '合う単体のガチャはありません。' : '単体のガチャはまだありません。「新しいガチャ」で作成すると、イベントに追加せずに有効にして実行できます。'}</p></div>`}
  </section>`;
  const gl = LIM('lb-grp', 20); const gShown = groups.slice(0, gl);
  const grp = gShown.map(({ p, xs }, k) => { const open = S.libOpen[p.id] ?? (k < 5 || !!q || !!lp); const no = xs.filter((x) => x.g.status === 'open').length;
    return `<details class="lib-sec lib-grp" data-pid="${p.id}" ${open ? 'open' : ''}><summary>${icon('chevR', 'sm chev')}<h2 class="lib-h"><span class="od-truncate">${esc(p.name)}</span><span class="small muted num">${num(xs.length)}${no ? ` · 有効 ${num(no)}` : ''}</span></h2><button type="button" class="linkish small lib-ev" data-act="lib-ev" data-pid="${p.id}">イベントの画面で表示</button></summary>
    ${open ? list(xs, `lb-${p.id}`, 10) : ''}</details>`; }).join('');
  const body = `${soloSec}${grp}${groups.length > gl ? moreBar('lb-grp', gl, groups.length, 20, 'イベント') : ''}
  ${!groups.length && projs().length ? `<p class="hint">${q ? `「${esc(q)}」に合うイベントのガチャはありません。` : F.st !== 'all' ? 'この絞り込みに合うイベントのガチャはありません。' : 'イベントのガチャはまだありません。'}</p>` : ''}
  ${hidden ? `<p class="hint">終了したイベントのガチャ（${num(hidden)} イベント分）は、上の「イベント」で選ぶと確認できます。</p>` : ''}`;
  return `${gOrdHint('lib')}${bulkBar('lg', ids, G_BULK)}${body}`;
}
function viewLib() {
  return `<div class="ph"><div class="ph-t"><h1 tabindex="-1">ガチャ</h1><p class="muted">イベントに追加しない単体のガチャと、各イベントのガチャを一覧で表示します。数が多い場合は、検索・有効／無効・並べ替えで絞ってください。最近使った 5 つのイベントだけを開いています。</p></div>
    <button type="button" class="btn primary" data-act="new-gacha" data-fk="new-gacha">${icon('plus', 'sm')}新しいガチャ</button></div>
  ${mine().length ? `<section class="card card-b lib-tools" aria-label="ガチャを検索"><div class="fld"><label for="lq">ガチャを検索</label><input id="lq" type="search" autocomplete="off" placeholder="ガチャ名・イベント名" value="${esc(S.lq || '')}" data-in="lq"></div>
    ${projs().length ? `<div class="fld"><p class="lbl">イベント</p>${evPick('lib', { cur: S.libP || 'all', act: 'lib-p', all: 'すべてのイベント', label: 'イベントで絞り込む' })}</div>` : ''}
    ${gachaTools('lib', 'lg', gCounts(mine().flatMap((p) => p.gachas)))}</section>` : ''}
  <div id="llist">${libHTML()}</div>`;
}
function placeHTML(p, g) {
  if (p.solo) {
    const ps = projs();
    return `<section class="card" aria-labelledby="pl-h"><div class="card-h"><h2 id="pl-h">置き場所</h2><span class="tag">単体</span></div>
      <div class="card-b stack-md"><p class="small muted">どのイベントにも入っていない単体のガチャです。このまま有効にして実行できます。pt と抽選の記録は、このガチャの中だけで数えます。</p>
      ${ps.length ? `<div class="fld"><p class="lbl">追加先のイベント</p><input type="hidden" id="gp-pid" value="${(evOrder(ps.filter((x) => !x.done))[0] || ps[0]).id}">${evPick('gp', { cur: (evOrder(ps.filter((x) => !x.done))[0] || ps[0]).id, act: 'pick-set', target: 'gp-pid', label: '追加先のイベント' })}<p class="hint">等級・景品・天井・抽選の記録・pt も併せて移ります。</p></div>
      <div><button type="button" class="btn" data-act="gacha-to-proj" data-gid="${g.id}" data-fk="g-move">${icon('box', 'sm')}イベントに追加</button></div>`
        : '<p class="small muted">イベントがまだありません。イベントを作成すると、ここから追加できます。</p>'}
      <div class="od-cluster"><button type="button" class="btn quiet sm" data-act="solo-del" data-fk="g-del">${icon('x', 'sm')}このガチャを削除</button></div></div></section>`;
  }
  const used = p.draws.some((d) => d.gid === g.id);
  return `<section class="card" aria-labelledby="pl-h"><div class="card-h"><h2 id="pl-h">置き場所</h2><span class="tag">イベント</span></div>
    <div class="card-b stack-md"><p class="small muted">「${esc(p.name)}」のガチャです。イベントから外すと、単体のガチャとして「ガチャ（すべて）」に移ります。</p>
    <div><button type="button" class="btn" data-act="gacha-release" data-gid="${g.id}" data-fk="g-release" ${used ? 'disabled aria-describedby="rel-why"' : ''}>イベントから外す</button></div>
    ${used ? '<p id="rel-why" class="small muted">抽選の記録があるので外せません。他で使う場合は「新しいガチャ」の「コピーする」で複製してください。</p>' : ''}</div></section>`;
}

/* ===== ダッシュボード ===== */
function nextAction(p) {
  const open = p.gachas.filter((g) => g.status === 'open');
  if (!p.gachas.length) return { ic: 'gift', title: 'ガチャを作成する', text: '景品と排出率を設定して、最初のガチャを用意します。', btn: '新しいガチャ', attrs: 'data-act="new-gacha"' };
  if (!open.length) {
    const g = p.gachas.find((x) => !x.prizes.some((z) => !z.lose));
    if (g) return { ic: 'gift', title: `「${g.name}」に景品を追加`, text: '当たりの景品が 1 つ以上あると、ガチャを有効にできます。', btn: '景品を追加', attrs: `data-act="go" data-to="gacha" data-gid="${g.id}"` };
    const d = p.gachas[0];
    return { ic: 'gift', title: `「${d.name}」を有効にする`, text: '有効にすると、ガチャ実行画面で抽選できるようになります。', btn: '有効にする', attrs: `data-act="publish" data-gid="${d.id}"` };
  }
  if (!p.members.length) return { ic: 'users', title: '参加者を登録する', text: '名前を登録しておくと、ガチャ実行画面で選ぶだけで抽選できます。ガチャ実行画面から登録することもできます。', btn: '参加者を登録', attrs: 'data-act="go" data-to="members"' };
  const last = live(p).slice(-1)[0];
  if (!last) return { ic: 'play', title: '最初の抽選をする', text: `「${open[0].name}」が実行できます。テストモードなら記録を残さずに確認できます。`, btn: 'ガチャ実行画面へ', attrs: `data-act="go" data-to="run" data-gid="${open[0].id}"` };
  const m = M(p, last.mid);
  return { ic: 'play', title: '配信中の実行', text: `前回の抽選: ${m ? m.name : '—'} さん · ${last.n}連 · ${hm(last.at)}`, btn: 'ガチャ実行画面へ', attrs: `data-act="go" data-to="run" data-gid="${last.gid}"` };
}
function viewDash(p) {
  const st = projStats(p); const gl = gLast(p);
  const dashG = p.gachas.length > 6 ? gFilter(p.gachas.map((g) => ({ p, g })), '', 'all', 'used').slice(0, 6).map((x) => x.g) : p.gachas;
  const nx = nextAction(p);
  const steps = [
    ['ガチャを作成する', '景品をまとめる箱を用意します', p.gachas.length > 0],
    ['景品と排出率を設定する', '天井（必ず当たる回数）もここで設定します', p.gachas.some((g) => g.prizes.some((z) => !z.lose))],
    ['参加者を登録する', 'ガチャ実行画面からその場で追加もできます', p.members.length > 0],
    ['配信中に実行', '名前と連数を選んで抽選します', live(p).length > 0],
    ['受け取りリンクを渡す', 'リンクを送るか、Discord で自動で届けます', !!p.shared || !!p.discord],
  ];
  const done = steps.filter((s) => s[2]).length;
  const firstTodo = steps.findIndex((s) => !s[2]);
  const recent = live(p).slice(-4).reverse();
  const stat = (label, n, unit, ic, to) => `<button type="button" class="card stat" data-act="go" data-to="${to}" data-fk="st-${to}-${label}"><span class="stat-top"><span class="stat-l">${label}</span><span class="stat-ic">${icon(ic)}</span></span><span class="stat-n num">${num(n)}<small>${unit}</small></span></button>`;
  return `<div class="ph"><div class="ph-t"><p class="kicker">ダッシュボード</p><h1 tabindex="-1">${esc(p.name)}</h1><p class="muted">配信者: ${esc(p.streamer)}</p></div></div>
  <div class="stack-lg">
    <section class="od-grid stats" aria-label="数字の要約">
      ${stat('参加者', st.members, '人', 'users', 'members')}${stat('景品', st.prizes, '件', 'gift', 'gachas')}${stat('ガチャ', st.gachas, '個', 'box', 'gachas')}${stat('抽選回数', st.rolls, '回', 'play', 'history')}
    </section>
    <section class="card next" aria-labelledby="next-h"><div class="card-b od-row-top next-in">
      <span class="next-ic">${icon(nx.ic, 'lg')}</span>
      <div class="next-body"><p class="kicker">次の手順</p><h2 id="next-h">${esc(nx.title)}</h2><p class="muted">${esc(nx.text)}</p></div>
      <button type="button" class="btn primary big" ${nx.attrs} data-fk="next-btn">${esc(nx.btn)}${icon('arrowR', 'sm')}</button>
    </div></section>
    <div class="cols2">
      <section class="card" aria-labelledby="steps-h"><div class="card-h"><h2 id="steps-h">進め方</h2><span class="small muted num">${done} / ${steps.length} 済み</span></div>
        <ol class="rows steps">${steps.map(([t, d, ok], i) => `<li class="${ok ? 'step-done' : ''}"><span class="step-n num" aria-hidden="true">${ok ? icon('check', 'sm') : i + 1}</span><span class="row-main"><span class="row-title">${t}</span><span class="row-sub">${d}</span></span>${ok ? '<span class="tag ok">済み</span>' : i === firstTodo ? '<span class="tag hot">ここから</span>' : ''}</li>`).join('')}</ol>
      </section>
      <section class="card" aria-labelledby="recent-h"><div class="card-h"><h2 id="recent-h">最近の抽選</h2><button type="button" class="btn quiet sm" data-act="go" data-to="history">履歴をすべて表示</button></div>
        ${recent.length ? `<ul class="rows">${recent.map((d) => drawRow(p, d)).join('')}</ul>` : `<div class="empty">${icon('clock')}<p class="muted small">まだ抽選していません。ガチャ実行画面で抽選すると、ここに表示されます。</p></div>`}
      </section>
    </div>
    <section class="card" aria-labelledby="gl-h"><div class="card-h"><h2 id="gl-h">ガチャ</h2><button type="button" class="btn quiet sm" data-act="go" data-to="gachas">すべて表示（${num(p.gachas.length)}）</button></div>
      ${p.gachas.length ? `<ul class="rows">${dashG.map((g) => `<li class="row-btn"><button type="button" class="row-link" data-act="go" data-to="gacha" data-gid="${g.id}" data-fk="dg-${g.id}"><span class="row-main"><span class="row-title od-truncate">${esc(g.name)}</span><span class="row-sub num">景品 ${g.prizes.filter((z) => !z.lose).length} 件 · 抽選 ${num(gl.get(g.id)?.rolls || 0)} 回</span></span>${statusTag(g)}${icon('chevR', 'sm')}</button></li>`).join('')}</ul>${p.gachas.length > 6 ? `<p class="small muted card-b" style="padding-top: var(--s2)">最近実行した 6 個です。他の ${num(p.gachas.length - 6)} 個は「すべて表示」から検索できます。</p>` : ''}`
        : `<div class="empty">${icon('gift')}<p class="muted small">ガチャがまだありません。</p><button type="button" class="btn" data-act="new-gacha">${icon('plus', 'sm')}新しいガチャ</button></div>`}
    </section>
  </div>`;
}
/* 人の名前。押すとその人の画面（記録がすべてある所）へ */
const whoLink = (m) => (m ? `<button type="button" class="who-link" data-act="go" data-to="member" data-mid="${m.id}">${esc(m.name)} さん</button>` : '—');
function drawRow(p, d, withActions = true, link = true) {
  const m = M(p, d.mid); const g = G(p, d.gid);
  const wins = d.items.filter((z) => { const pz = g && prizeOf(g, z); return pz && !pz.lose; }).length;
  return `<li><span class="row-main"><span class="row-title od-truncate">${link ? whoLink(m) : `${esc(m ? m.name : '—')} さん`}</span><span class="row-sub num">${esc(g ? g.name : '')} · ${d.n}連 · 当たり ${wins} · ${md(d.at)} ${hm(d.at)}</span></span>
    ${d.voided ? '<span class="tag bad">取り消し</span>' : `<span class="num small od-nowrap">${num(d.pt)}pt</span>`}
    ${withActions && !d.voided && m ? `<button type="button" class="btn icon quiet" data-act="copy-link" data-mid="${m.id}" data-fk="cl-${d.id}" aria-label="${esc(m.name)} さんの受け取りリンクをコピー">${icon('link')}</button>` : ''}</li>`;
}

/* ===== ガチャ一覧・中身 ===== */
const G_ST = [['all', 'すべて'], ['open', '有効'], ['draft', '無効']];
const G_SORT = [['own', '手動'], ['used', '最近実行した順'], ['new', '作成順'], ['name', '名前順']];
const G_BULK = [['bg-open', '有効にする'], ['bg-stop', '無効にする'], ['bg-move', 'イベントへ移す'], ['bg-del', '削除', 'danger']];
const gf = (k) => S.gf[k] || (S.gf[k] = { q: '', st: 'all', sort: k === 'lib' ? 'used' : 'own' });
/* 手動に並べ替える。検索・絞り込みを外して「手動」の場合のみ動かせる */
const gOrdOk = (k) => { const F = gf(k); return !!S.gOrd[k] && F.sort === 'own' && F.st === 'all' && !(k === 'lib' ? (S.lq || '').trim() : F.q.trim()); };
const gOrdHint = (k) => (!S.gOrd[k] ? '' : gOrdOk(k)
  ? '<p class="hint g-ord-hint">「上へ」「下へ」を押すか、ハンドルをドラッグします。この順が、ガチャ実行画面と公開ページのガチャの並びになります。</p>'
  : `<p class="hint g-ord-hint">並べ替える場合は、検索・有効／無効の絞り込みを外して、並びを「手動」にします。<button type="button" class="linkish inline" data-act="g-ord" data-g="${k}" data-on="1">切り替える</button></p>`);
/* 動かす。単体のガチャは単体どうしの並び、イベントのガチャはそのイベントの中の並び。新しい位置を返す */
function gMove(pid, gid, to) {
  const p = mine().find((x) => x.id === pid); if (!p) return null;
  if (p.solo) {
    const sl = solos().filter((x) => x !== p); to = Math.max(0, Math.min(to, sl.length)); sl.splice(to, 0, p);
    let k = 0; S.data.projects = S.data.projects.map((x) => (x.solo && x.owner === S.uid ? sl[k++] : x)); return to;
  }
  const a = p.gachas; const from = a.findIndex((g) => g.id === gid); if (from < 0) return null;
  to = Math.max(0, Math.min(to, a.length - 1)); const [g] = a.splice(from, 1); a.splice(to, 0, g); return to;
}
const gCounts = (gs) => ({ all: gs.length, open: gs.filter((g) => g.status === 'open').length, draft: gs.filter((g) => g.status !== 'open').length });
/* 検索・状態・並べ替え。sort が 'none' なら作成順のまま */
function gFilter(pairs, q, st, sort) {
  const lm = new Map(); const L = (p) => lm.get(p) || lm.set(p, gLast(p)).get(p);
  const xs = pairs.filter(({ p, g }) => (st === 'all' || (st === 'open' ? g.status === 'open' : g.status !== 'open')) && (!q || g.name.includes(q) || (!p.solo && p.name.includes(q))))
    .map((x, i) => ({ ...x, i, s: L(x.p).get(x.g.id) || { at: 0, rolls: 0 } }));
  if (sort === 'name') xs.sort((a, b) => a.g.name.localeCompare(b.g.name, 'ja'));
  else if (sort === 'new') xs.sort((a, b) => (b.g.created || 0) - (a.g.created || 0) || b.i - a.i);
  else if (sort === 'used') xs.sort((a, b) => b.s.at - a.s.at || (b.g.status === 'open') - (a.g.status === 'open'));
  return xs;
}
function gachaTools(key, selK, counts) {
  const F = gf(key);
  const chip = (k, l) => `<button type="button" class="chip" data-act="g-st" data-g="${key}" data-k="${k}" data-fk="gs-${k}" aria-pressed="${F.st === k}">${l}<span class="muted small num">${num(counts[k])}</span></button>`;
  return `<div class="fld"><label for="gsort-${key}">並べ替え</label><select id="gsort-${key}" class="sel" data-in="gsort" data-g="${key}">${G_SORT.map(([v, l]) => `<option value="${v}" ${F.sort === v ? 'selected' : ''}>${l}</option>`).join('')}</select></div>
    <div class="hp-tabs" role="group" aria-label="有効／無効">${G_ST.map(([k, l]) => chip(k, l)).join('')}</div>
    <div class="hp-tabs"><button type="button" class="chip" data-act="g-ord" data-g="${key}" data-fk="gord-${key}" aria-pressed="${!!S.gOrd[key]}">${icon('grip', 'sm')}並べ替える</button></div>${bulkSlot(selK)}`;
}
/* ガチャの一覧（カード／一覧）。o.k: 表示件数のキー、o.sel: 一括操作のキー、o.lib: ガチャ（すべて）から */
function gListHTML(xs, o) {
  const d = o.d || 50; const shown = xs.slice(0, LIM(o.k, d)); const list = o.view === 'list';
  const one = ({ p, g, s }, i) => {
    /* 「抽選 0 回」などのまとまりの中では改行しない */
    const sub = [`景品 ${winsOf(g)} 件`, ...priceText(g).split(' · '), `抽選 ${num(s.rolls)} 回`, ...(s.at ? [`最後に実行した日 ${md(new Date(s.at))}`] : [])].map((x) => `<span class="sub-seg">${x}</span>`).join(' · ');
    const open = o.lib ? `data-act="open-lg" data-pid="${p.id}" data-gid="${g.id}" data-fk="lg-${g.id}"` : `data-act="go" data-to="gacha" data-gid="${g.id}" data-fk="g-${g.id}"`;
    const ordc = o.ord ? `<span class="g-ordc"><span class="g-handle" aria-hidden="true" title="ドラッグで並べ替え">${icon('grip', 'sm')}</span><span class="num small muted g-no">${i + 1}</span><button type="button" class="btn icon quiet sm" data-act="g-mv" data-pid="${p.id}" data-gid="${g.id}" data-to="${i - 1}" data-fk="gmv-${g.id}-u" aria-label="「${esc(g.name)}」を上へ" ${i === 0 ? 'disabled' : ''}>${icon('chevU', 'sm')}</button><button type="button" class="btn icon quiet sm" data-act="g-mv" data-pid="${p.id}" data-gid="${g.id}" data-to="${i + 1}" data-fk="gmv-${g.id}-d" aria-label="「${esc(g.name)}」を下へ" ${i === xs.length - 1 ? 'disabled' : ''}>${icon('chevD', 'sm')}</button></span>` : '';
    const main = `${ordc}${selBox(o.sel, `${p.id}:${g.id}`, g.name)}<div class="row-main" style="flex-basis: 240px"><button type="button" class="linkish row-title" style="justify-content: flex-start" ${open}><span class="od-truncate">${esc(g.name)}</span></button><span class="row-sub num">${sub}</span></div>${statusTag(g)}`;
    const dr = o.ord ? ` draggable="true" data-gdrag="${p.id}:${g.id}" data-grp="${p.solo ? 'solo' : p.id}" data-gi="${i}"` : '';
    if (list) return `<li${dr}>${main}</li>`;
    /* カード表示：名前と景品の中身を大きく、数字は横に並べる */
    const zs = g.prizes.filter((z) => !z.lose); const SHOW = 6;
    const pz = useTags(p, () => zs.slice().sort((a, b) => (tagOf(b.tag)?.rank ?? -1) - (tagOf(a.tag)?.rank ?? -1)).slice(0, SHOW).map((z) => `<li>${rarZ(z)}<span class="od-truncate">${esc(z.name)}</span></li>`).join(''));
    const st = (k, v, u, sub = '') => `<div><dt>${k}</dt><dd><strong class="num">${v}</strong>${u ? `<span class="gc-u">${u}</span>` : ''}${sub ? `<span class="gc-sub num">${sub}</span>` : ''}</dd></div>`;
    const card = `${ordc}${selBox(o.sel, `${p.id}:${g.id}`, g.name)}<div class="gc-main"><div class="gc-top"><button type="button" class="linkish gc-name" ${open}><span class="od-truncate">${esc(g.name)}</span></button>${statusTag(g)}</div>
      ${zs.length ? `<ul class="gc-prizes" aria-label="景品">${pz}${zs.length > SHOW ? `<li class="gc-more num">他 ${num(zs.length - SHOW)} 件</li>` : ''}</ul>` : '<p class="small muted">景品がまだありません</p>'}</div>
      <dl class="gc-stats">${st('景品', num(zs.length), '件')}${st('1 回', num(g.ptPerRoll), 'pt', g.bundle ? `${g.bundle.rolls}連 ${num(g.bundle.pt)}pt` : '')}${st('抽選', num(s.rolls), '回')}${st('最後に実行した日', s.at ? md(new Date(s.at)) : '—', '')}</dl>`;
    return `<li class="card gcard"${dr}><div class="card-b gc">${card}</div></li>`;
  };
  return `<ul class="${list ? 'card rows g-rows' : 'stack-md'}">${shown.map(one).join('')}</ul>${xs.length > Math.min(10, d) ? moreBar(o.k, shown.length, xs.length, d, '個') : ''}`;
}
const gSel = (k) => [...selOf(k)].map((id) => { const [pid, gid] = id.split(':'); const p = mine().find((x) => x.id === pid); const g = p && G(p, gid); return g ? { p, g } : null; }).filter(Boolean);
const gHasDraws = (p, g) => p.draws.some((d) => d.gid === g.id);
function gFixRun() { const p = P(); if (!p) return; if (!p.gachas.some((g) => g.id === S.run.gid && g.status === 'open')) { S.run.gid = p.gachas.find((g) => g.status === 'open')?.id || null; S.result = null; } }
function viewGachas(p) {
  const n = p.gachas.length; const F = gf(p.id); const c = gCounts(p.gachas);
  return `<div class="ph"><div class="ph-t"><span class="tour-hq"><h1 tabindex="-1">ガチャ</h1>${tourQ('gachas')}</span><p class="muted">景品と排出率をガチャごとに設定します。${n ? `<span class="num">${num(n)} 個 · 有効 ${num(c.open)}</span>` : ''}</p></div>
    <div class="od-cluster"><button type="button" class="btn" data-act="g-import" data-fk="g-import">${icon('download', 'sm')}既存のガチャを取り込む</button><button type="button" class="btn primary" data-act="new-gacha" data-fk="new-gacha">${icon('plus', 'sm')}新しいガチャ</button></div></div>
  ${n ? `<section class="card card-b ev-tools" aria-label="ガチャを検索・並べ替える"><div class="fld ev-q"><label for="gq">検索</label><input id="gq" type="search" autocomplete="off" placeholder="ガチャ名" value="${esc(F.q)}" data-in="gq" data-g="${p.id}"></div>${gachaTools(p.id, 'g', c)}</section>` : ''}
  ${n ? `<div id="glist">${gachasBody(p)}</div>`
    : `<div class="card empty">${icon('gift')}<p class="row-title">ガチャがまだありません</p><p class="muted small">「新しいガチャ」から作成するか、単体のガチャや他のイベントのガチャを取り込みます。</p><div class="od-cluster" style="justify-content: center"><button type="button" class="btn sm" data-act="g-import" data-fk="g-import2">${icon('download', 'sm')}既存のガチャを取り込む</button></div></div>`}`;
}
/* 既存のガチャをイベントに取り込む。単体のガチャは移す（記録も一緒）、他のイベントのガチャはコピー */
let IMP = null;
function impList() {
  const c = IMP; const q = c.q.trim(); const MAX = 60;
  const hits = q ? c.items.filter((x) => x.g.name.includes(q) || (!x.pp.solo && x.pp.name.includes(q))) : c.items;
  if (!hits.length) return `<p class="small muted imp-none">${q ? `「${esc(q)}」に合うガチャはありません` : '取り込めるガチャがありません。単体のガチャや、他のイベントのガチャがあると、ここに表示されます。'}</p>`;
  return hits.slice(0, MAX).map((x) => { const key = `${x.pp.id}:${x.g.id}`;
    return `<label class="src"><input type="checkbox" data-in="imp-c" value="${key}" ${c.sel.has(key) ? 'checked' : ''}><span class="row-main"><span class="row-title od-truncate">${esc(x.g.name)}</span><span class="row-sub num od-truncate">${x.pp.solo ? '単体' : esc(x.pp.name)} · 景品 ${winsOf(x.g)} · ${priceText(x.g)}${x.last ? ` · 最後に実行した日 ${md(new Date(x.last))}` : ''}</span></span><span class="tag ${x.mv ? 'info' : ''}">${x.mv ? '移す' : 'コピー'}</span></label>`; }).join('')
    + (hits.length > MAX ? `<p class="small muted imp-none">他 ${num(hits.length - MAX)} 個。名前で検索してください</p>` : '');
}
function impNote() {
  const c = IMP; const sel = c.items.filter((x) => c.sel.has(`${x.pp.id}:${x.g.id}`));
  if (!sel.length) return '<p class="small muted">取り込むガチャを選んでください。複数選択できます。</p>';
  const mv = sel.filter((x) => x.mv); const have = new Set(c.t.tags.map((x) => x.name)); const add = new Set();
  sel.forEach((x) => x.g.prizes.forEach((z) => { if (z.lose || !z.tag) return; const tg = tagsOf(x.pp).find((y) => y.id === z.tag); if (tg && !have.has(tg.name)) add.add(tg.name); }));
  const nd = mv.reduce((a, x) => a + x.pp.draws.length, 0);
  return `<p class="small"><strong class="num">${num(sel.length)} 個を選択中</strong>${mv.length ? ` · 移す ${num(mv.length)}` : ''}${sel.length - mv.length ? ` · コピー ${num(sel.length - mv.length)}` : ''}</p>${nd ? `<p class="small muted">移す単体のガチャの抽選の記録 ${num(nd)} 件と pt も、このイベントへ移ります。</p>` : ''}${add.size ? `<p class="small">等級「${esc([...add].join('・'))}」がこのイベントに無いので、取り込む場合に追加します。</p>` : ''}`;
}
function importGachas(t, keys) {
  const added = new Set(); let n = 0;
  keys.forEach((key) => {
    const [pid, gid] = key.split(':'); const pp = S.data.projects.find((x) => x.id === pid && x.owner === S.uid); const g = pp && G(pp, gid); if (!g || pp === t) return;
    if (pp.solo) {
      adoptTags(t, g, pp.tags).forEach((x) => added.add(x)); g.status = 'draft';
      t.gachas.push(g); t.draws.push(...pp.draws); t.grants = (t.grants || []).concat(pp.grants || []);
      S.data.projects = S.data.projects.filter((x) => x !== pp);
      if (S.histP === pp.id) S.histP = t.id; if (S.ptP === pp.id) S.ptP = t.id; if (S.ppOpen === pp.id) S.ppOpen = t.id; if (S.mP === pp.id) S.mP = t.id; if (S.mptP === pp.id) S.mptP = t.id;
      Object.values(S.df).forEach((f) => { f.gs = f.gs.map((x) => (x === key ? `${t.id}:${gid}` : x)); });
    } else {
      const c = cloneGacha(g, g.name); adoptTags(t, c, pp.tags).forEach((x) => added.add(x)); t.gachas.push(c);
    }
    n++;
  });
  t.draws.sort((a, b) => +a.at - +b.at);
  return { n, added: [...added] };
}
function gachasBody(p) {
  const F = gf(p.id);
  const xs = gFilter(p.gachas.map((g) => ({ p, g })), F.q.trim(), F.st, F.sort);
  if (!xs.length) return `<div class="card empty">${icon('search')}<p class="row-title">${F.q.trim() ? `「${esc(F.q.trim())}」に合うガチャはありません` : 'この絞り込みに合うガチャはありません'}</p><button type="button" class="btn sm" data-act="g-clear" data-g="${p.id}" data-fk="g-clear">絞り込みを外す</button></div>`;
  return `${gOrdHint(p.id)}${bulkBar('g', xs.slice(0, LIM('ge')).map((x) => `${p.id}:${x.g.id}`), G_BULK)}${gListHTML(xs, { k: 'ge', sel: 'g', view: viewOf('g'), ord: gOrdOk(p.id) })}`;
}
function prizeLine(p, g, z, sum) {
  const f = z.fileId && fileOf(p, z.fileId); const sub = z.lose ? `メッセージ「${esc(z.msg || '')}」` : z.text ? isUrl(z.body) ? `リンク · ${esc(hostOf(z.body))} · 容量を使わない` : `テキスト · ${z.body ? `「${esc(z.body.length > 24 ? `${z.body.slice(0, 24)}…` : z.body)}」` : '景品の名前を渡す'} · 容量を使わない` : z.ship ? `発送する景品${z.stock != null ? ` · 在庫 ${z.stock} 個` : ''}` : f ? `${esc(f.name)} · ${fmtSize(f.size)}` : 'ファイル未設定'; const needFile = !z.lose && !z.text && !z.ship && !f;
  return `<li>${selBox('pz', z.id, z.name)}<span class="row-main"><span class="row-title od-truncate">${esc(z.name)}</span><span class="row-sub od-truncate">${sub}</span></span>${needFile ? '<span class="tag bad">未設定</span>' : z.ship ? '<span class="tag">発送</span>' : z.text ? '<span class="tag">テキスト</span>' : ''}<span class="rate num od-nowrap">${pct(z.rate / (sum || 1))}</span></li>`;
}
/* 景品を等級ごとにまとめる。最初はすべて開き、閉じたまとまりは中身を作らない */
function pzListHTML(p, g) {
  const sum = rateSum(g); const q = (S.pzG === g.id ? S.pzq : '').trim(); 
  const grp = [...TAGS.map((t) => ({ key: t.id, head: rar(t.id), list: g.prizes.filter((z) => !z.lose && z.tag === t.id) })),
    { key: '_none', head: '<span class="rar rar-none">等級なし</span>', list: g.prizes.filter((z) => !z.lose && !tagOf(z.tag)), extra: ' · <button type="button" class="linkish inline" data-act="go" data-to="tags">等級を表示</button>' },
    { key: '_lose', head: rar(null), list: g.prizes.filter((z) => z.lose) }].filter((x) => x.list.length);
  const ids = [];
  const html = grp.map((x) => {
    const hits = q ? x.list.filter((z) => z.name.includes(q)) : x.list; if (q && !hits.length) return '';
    const ok = `${g.id}:${x.key}`; const open = q ? true : S.pzOpen[ok] ?? true;
    const lk = `pz-${g.id}-${x.key}`; const shown = hits.slice(0, LIM(lk));
    if (open) shown.forEach((z) => ids.push(z.id));
    return `<details class="pz-grp" data-ok="${ok}" ${open ? 'open' : ''}><summary class="pz-h" data-fk="pzh-${ok}">${icon('chevR', 'sm chev')}${x.head}<span class="od-fill small muted num">${q ? `${num(hits.length)} / ` : ''}${num(x.list.length)} 件${x.extra || ''}</span><span class="rate num od-nowrap">${pct(x.list.reduce((a, z) => a + z.rate, 0) / (sum || 1))}</span></summary>
      ${open ? `<ul class="rows">${shown.map((z) => prizeLine(p, g, z, sum)).join('')}</ul>${hits.length > shown.length ? moreBar(lk, shown.length, hits.length) : ''}` : ''}</details>`;
  }).join('');
  if (!html) return `<div class="empty">${icon('search')}<p class="muted small">「${esc(q)}」に合う景品はありません。</p></div>`;
  return `${bulkBar('pz', ids, [['bz-rate', '排出率を変更する'], ['bz-tag', '等級を変更する'], ['bz-kind', '渡し方を変更する'], ['bz-del', '削除', 'danger']])}${html}`;
}
function rateSum(g) { return Math.round(g.prizes.reduce((s, z) => s + z.rate, 0) * 100) / 100; }
function viewGacha(p, g) {
  if (!g) return `<div class="card empty">${icon('alert')}<p>ガチャが見つかりません</p>${p.solo ? backBtn('lib', 'ガチャ（すべて）へ') : backBtn('gachas', 'ガチャ一覧へ')}</div>`;
  const sum = rateSum(g);
  const canPublish = g.prizes.some((z) => !z.lose);
  const tagSel = (val, k) => `<select class="sel" data-in="pity" data-k="${k}" aria-label="等級">${TAGS.length ? TAGS.map((t) => `<option value="${t.id}" ${val === t.id ? 'selected' : ''}>${esc(t.name)}</option>`).join('') : '<option value="">等級がありません</option>'}${tagOf(val) ? '' : '<option value="" selected>（等級を選んでください）</option>'}</select>`;
  return `<div class="ph"><div class="ph-t">${p.solo ? backBtn('lib', 'ガチャ（すべて）') : backBtn('gachas', 'ガチャ一覧')}<span class="tour-hq"><h1 tabindex="-1" class="od-keep">${esc(g.name)}</h1>${tourQ('gacha')}</span><span class="od-cluster small muted">${statusTag(g)}<span class="num">${priceText(g)}</span></span></div>
    ${g.status === 'open' ? `<button type="button" class="btn primary big" data-act="go" data-to="run" data-gid="${g.id}" data-fk="g-run">${icon('play', 'sm')}実行</button>`
      : `<button type="button" class="btn primary big" data-act="publish" data-gid="${g.id}" data-fk="g-pub" ${canPublish ? '' : 'disabled aria-describedby="pub-why"'}>有効にする</button>${canPublish ? '' : '<p id="pub-why" class="small muted" style="flex-basis: 100%">当たりの景品を 1 つ以上追加すると有効にできます。</p>'}`}
  </div>
  <div class="cols2">
    <section class="card" aria-labelledby="pz-h"><div class="card-h"><h2 id="pz-h">景品と排出率</h2><button type="button" class="btn sm" data-act="add-prize" data-gid="${g.id}" data-fk="add-prize">${icon('plus', 'sm')}景品を追加</button></div>
      <div class="card-b rate-adj"><span class="lbl">確率の調整</span><div class="od-cluster"><button type="button" class="btn sm" data-act="go" data-to="tags" data-fk="g-tags">${icon('tag', 'sm')}等級を編集</button><button type="button" class="btn sm" data-act="rate-bulk" data-fk="rate-bulk" ${g.prizes.length ? '' : 'disabled'}>${icon('check', 'sm')}排出率をまとめて変更</button></div><span class="small muted">等級ごとの合計は右の %</span></div>
      ${(() => { const n = g.prizes.filter((z) => !z.lose && !z.text && !z.ship && !(z.fileId && fileOf(p, z.fileId))).length; return n ? `<div class="card-b pz-need od-row"><span class="tag bad">未設定</span><span class="small od-fill">ファイルが選ばれていない景品が ${num(n)} 個あります。当たった人の受け取りページでは「準備中」と表示されます。</span><button type="button" class="btn sm quiet" data-act="go" data-to="files" data-fk="pz-need-files">${icon('folder', 'sm')}ファイルを表示</button></div>` : ''; })()}
      ${Math.abs(sum - 100) > 0.001 && g.prizes.length ? `<p class="warn">${icon('alert', 'sm')}<span>排出率の合計が ${sum}% です。100% になるように修正すると、表示の割合と同じになります（今は合計に合わせて再計算して表示しています）。</span></p>` : g.prizes.length ? `<p class="okline">${icon('check', 'sm')}排出率の合計 100%</p>` : ''}
      ${g.prizes.length ? `${`<div class="card-b pz-tools"><div class="fld"><label for="pzq">景品の名前で検索</label><input id="pzq" type="search" autocomplete="off" value="${esc(S.pzG === g.id ? S.pzq : '')}" data-in="pzq"></div><div class="hp-tabs">${bulkBtn('pz')}</div><span class="small muted num">${num(g.prizes.length)} 件</span>${bulkSlot('pz')}</div>`}<div id="pzlist">${pzListHTML(p, g)}</div>`
        : `<div class="empty">${icon('gift')}<p class="muted small">景品がまだありません。「景品を追加」から作成してください。</p></div>`}
    </section>
    <div class="stack-lg">
      <section class="card" aria-labelledby="pity-h"><div class="card-h"><h2 id="pity-h">天井</h2></div>
        <div class="card-b">
          <div class="rule" ${g.pity.per.on ? '' : 'aria-disabled="true"'}>
            <label class="switch"><input type="checkbox" role="switch" data-in="pity" data-k="per.on" data-fk="pity-per" ${g.pity.per.on ? 'checked' : ''}><span class="row-title">連続抽選の保証</span></label>
            <div class="rule-sent"><input class="inp num" type="number" min="2" max="100" value="${g.pity.per.n}" data-in="pity" data-k="per.n" aria-label="保証する連数"><span>連ごとに</span>${tagSel(g.pity.per.tag, 'per.tag')}<span>以上が 1 つ必ず排出される</span></div>
          </div>
          <div class="rule" ${g.pity.total.on ? '' : 'aria-disabled="true"'}>
            <label class="switch"><input type="checkbox" role="switch" data-in="pity" data-k="total.on" data-fk="pity-total" ${g.pity.total.on ? 'checked' : ''}><span class="row-title">累計の天井</span></label>
            <div class="rule-sent"><span>同じ人が累計</span><input class="inp num" type="number" min="2" max="1000" value="${g.pity.total.n}" data-in="pity" data-k="total.n" aria-label="天井の回数"><span>回抽選するまでに</span>${tagSel(g.pity.total.tag, 'total.tag')}<span>が出ていなければ、その回で必ず排出される</span></div>
          </div>
        </div>
      </section>
      <section class="card" aria-labelledby="sim-h"><div class="card-h"><h2 id="sim-h">排出率の目安</h2></div>
        <div class="card-b stack-md">
          <div class="od-cluster"><label class="unit"><span class="sr-only">連数</span><input class="inp num" type="number" min="1" max="10000" value="${S.simN}" data-in="sim-n" aria-describedby="sim-cap"><span>連抽選した場合</span></label>
            <span class="quick">${[1, unitRolls(g), 50, 100].map((n) => `<button type="button" class="btn sm" data-act="sim-quick" data-n="${n}" data-fk="sq-${n}" aria-pressed="${S.simN === n}">${n}連</button>`).join('')}</span></div>
          <p id="sim-cap" class="small muted">それぞれの等級が 1 つ以上排出される確率</p>
          <div id="sim">${simHTML(g)}</div>
        </div>
      </section>
      ${placeHTML(p, g)}
    </div>
  </div>`;
}
function simHTML(g) {
  const sum = rateSum(g) || 1;
  const N = Math.max(1, Math.min(10000, Number(S.simN) || 1));
  const rows = TAGS.map((t) => {
    const pz = g.prizes.filter((z) => z.tag === t.id).reduce((s, z) => s + z.rate, 0) / sum;
    if (!pz) return '';
    const prob = 1 - Math.pow(1 - pz, N);
    return `<li class="sim-row">${rar(t.id)}<span class="bar" aria-hidden="true"><i style="--w: ${Math.max(prob * 100, 1)}%; --c: ${esc(t.color)}"></i></span><span class="num">${pct(prob)}</span></li>`;
  }).join('');
  const notes = [];
  if (g.pity.per.on && tagOf(g.pity.per.tag) && N >= g.pity.per.n) notes.push(`天井があるので、${tagOf(g.pity.per.tag).name} 以上は ${g.pity.per.n} 連ごとに必ず 1 つ排出されます。`);
  if (g.pity.total.on && tagOf(g.pity.total.tag) && N >= g.pity.total.n) notes.push(`同じ人が続けて ${g.pity.total.n} 回抽選すると、${tagOf(g.pity.total.tag).name} が必ず排出されます。`);
  return rows ? `<ul class="od-stack" style="--od-gap: var(--s3)">${rows}</ul>${notes.length ? `<ul class="od-stack small" style="margin-top: var(--s4)">${notes.map((n) => `<li class="od-row-top">${icon('check', 'sm')}<span>${n}</span></li>`).join('')}</ul>` : '<p class="small muted" style="margin-top: var(--s4)">上の確率は天井を設けない場合です。</p>'}` : '<p class="small muted">等級の付いた景品を追加すると、ここに確率が表示されます。</p>';
}

/* ===== 実行 ===== */
function viewRun(p) {
  const open = p.gachas.filter((g) => g.status === 'open');
  const g = G(p, S.run.gid);
  if (!g) return `<div class="ph"><div class="ph-t"><h1 tabindex="-1">ガチャ実行</h1></div></div><div class="card empty">${icon('play')}<p class="row-title">有効なガチャがありません</p><p class="muted small">ガチャを作成して有効にすると、ここで抽選できます。</p><button type="button" class="btn primary" data-act="go" data-to="${p.solo ? 'lib' : 'gachas'}">ガチャへ</button></div>`;
  const tr = S.session.trial;
  const recent = p.draws.filter((d) => d.gid === g.id).slice(-5).reverse();
  const curDraw = S.result && !S.result.trial ? p.draws.find((d) => d.id === S.result.did) : null;
  return `${tr ? `<div class="trial-bar" role="status">${icon('flask')}<strong>テストモード</strong><span class="od-fill small" style="flex-basis: 220px">抽選しても記録されず、受け取りリンクも作られません。</span><button type="button" class="btn sm" data-act="trial-off" data-fk="trial-off">テストモードを終了</button></div>` : ''}
  <div class="ph"><div class="ph-t">${backBtn('gacha', 'ガチャの中身', `data-gid="${g.id}"`)}<span class="tour-hq"><h1 tabindex="-1">ガチャ実行</h1>${tourQ('run')}</span></div>
    <div class="fld" style="min-width: 240px"><p class="lbl">ガチャ</p>${gachaPick('rg', { pairs: open.map((x) => ({ p, g: x })), act: 'run-gp', cur: g.id, label: '実行するガチャを選ぶ', head: `有効（${num(open.length)} 個）· 最近実行した順` })}</div>
  </div>
  <div class="run-cols">
    <div class="stack-lg">
      <section class="card" aria-labelledby="who-h"><div class="card-h"><h2 id="who-h">抽選する参加者</h2><span id="who-now" class="small muted od-truncate" style="max-width: 50%">${S.run.mid ? `${esc(M(p, S.run.mid)?.name || '')} さんを選択中` : ''}</span></div>
        <div class="card-b stack-md">
          <div class="fld"><label for="run-q">名前で検索・新規追加</label><input id="run-q" type="search" autocomplete="off" enterkeyhint="done" value="${esc(S.run.q)}" data-in="run-q" aria-describedby="run-q-h"><p id="run-q-h" class="hint">Enter で、候補が 1 人ならその人を選び、いなければ参加者に追加します。</p></div>
          <div id="picker">${pickerHTML()}</div>
        </div>
      </section>
      <section class="card" aria-labelledby="cnt-h"><div class="card-h"><h2 id="cnt-h">何連</h2><span class="small muted num">${priceText(g)}</span></div>
        <div class="card-b stack-md">
          <label class="unit"><span class="sr-only">連数</span><input id="run-count" class="inp num big-in" type="number" inputmode="numeric" min="1" max="10000" step="1" value="${esc(S.run.count)}" data-in="run-count"><span class="row-title">連</span></label>
          <div class="quick" role="group" aria-label="よく使う連数">${[...new Set([1, unitRolls(g), unitRolls(g) * 3, unitRolls(g) * 5, unitRolls(g) * 10])].map((n) => `<button type="button" class="btn" data-act="quick" data-n="${n}" data-fk="q-${n}" aria-pressed="${Number(S.run.count) === n}">${n}連</button>`).join('')}</div>
          <details class="card fold"><summary>${icon('chevR', 'sm chev')}pt から計算する</summary>
            <div class="fold-b"><label class="unit"><span class="lbl">持っている pt</span><input class="inp num" type="number" inputmode="numeric" min="0" value="${esc(S.run.ptIn)}" data-in="run-pt" aria-describedby="ptc-out"><span>pt</span></label>
              <div id="ptc-out" aria-live="polite">${ptcHTML(g)}</div></div>
          </details>
        </div>
      </section>
      <details class="card fold" id="sess"${tr ? ' open' : ''}><summary>${icon('chevR', 'sm chev')}<span class="od-fill">配信中の設定</span><span class="small muted">${tr ? 'テストモード' : '記録する'} · 演出 ${S.session.reveal === 'off' ? 'なし' : '標準'}</span></summary>
        <div class="fold-b">
          <label class="switch"><input type="checkbox" role="switch" data-in="trial" data-fk="trial" ${tr ? 'checked' : ''} aria-describedby="trial-h"><span class="od-fill"><span class="row-title" style="display: block">テストモード</span><span id="trial-h" class="hint" style="display: block">オンの間は、抽選しても記録されません。配信前の確認に使います。</span></span></label>
          <div class="fld"><label for="reveal">結果の演出</label><select id="reveal" class="sel" data-in="reveal"><option value="normal" ${S.session.reveal === 'normal' ? 'selected' : ''}>標準（1 件ずつ順に出す）</option><option value="off" ${S.session.reveal === 'off' ? 'selected' : ''}>なし（すべて一度に表示）</option></select></div>
        </div>
      </details>
    </div>
    <div class="stack-lg">
      <section class="card ${curDraw && curDraw.voided ? 'void' : ''}" id="result" aria-labelledby="res-h">${resultHTML(p)}</section>
      <section class="card" aria-labelledby="hist-h"><div class="card-h"><h2 id="hist-h">直前に抽選した</h2><span class="small muted">受け取りリンクの再送</span></div>
        ${recent.length ? `<ul class="rows">${recent.map((d) => { const m = M(p, d.mid); return `<li><span class="row-main"><span class="row-title od-truncate">${esc(m ? m.name : '—')} さん</span><span class="row-sub num">${d.n}連 · ${hm(d.at)}</span></span>
          ${d.voided ? '<span class="tag bad">取り消し</span>' : `<button type="button" class="btn icon" data-act="copy-link" data-mid="${d.mid}" data-fk="rc-${d.id}" aria-label="${esc(m ? m.name : '')} さんの受け取りリンクをコピー">${icon('link')}</button>`}
          <button type="button" class="btn sm" data-act="show-draw" data-did="${d.id}" data-fk="rs-${d.id}" aria-label="${esc(m ? m.name : '')} さんの結果を表示">結果</button></li>`; }).join('')}</ul>`
          : `<div class="empty">${icon('clock')}<p class="muted small">このガチャはまだ抽選されていません。</p></div>`}
      </section>
    </div>
  </div>
  <div class="actionbar"><div class="actionbar-in">
    <p id="conv" class="conv" aria-live="polite">${convHTML(p, g)}</p>
    <button type="button" id="draw" class="btn big ${tr ? 'trial' : 'primary'}" data-act="draw" data-fk="draw" ${S.busy ? 'disabled aria-busy="true"' : ''}>${S.busy ? '抽選しています…' : tr ? `${icon('flask', 'sm')}テスト抽選（記録しない）` : `${icon('play', 'sm')}抽選する`}</button>
    <p id="run-err" class="ferr run-err" role="alert" hidden></p>
  </div></div>`;
}
function pickerHTML() {
  const p = P(); const q = S.run.q.trim(); const ppl = p.members;
  const chip = (m) => `<button type="button" class="chip" data-act="pick" data-mid="${m.id}" data-fk="pk-${m.id}" aria-pressed="${S.run.mid === m.id}">${S.run.mid === m.id ? icon('check', 'sm') : ''}<span class="od-truncate">${esc(m.name)}</span></button>`;
  const chips = (list, lbl) => (list.length ? `${lbl ? `<p class="small muted pk-lbl">${lbl}</p>` : ''}<div class="od-cluster chips" role="group" aria-label="${esc(lbl || '参加者')}">${list.map(chip).join('')}</div>` : '');
  const add = q && !ppl.some((m) => m.name === q) ? `<button type="button" class="btn" style="margin-top: var(--s3); max-width: 100%" data-act="add-member-run" data-fk="pk-add">${icon('plus', 'sm')}<span class="od-truncate">「${esc(q)}」を参加者に追加</span></button>` : '';
  if (!ppl.length) return `<p class="small muted">${q ? `「${esc(q)}」に当てはまる参加者はいません。` : '参加者がまだいません。名前を入力すると追加できます。'}</p>${add}`;
  if (q) {
    const hits = ppl.filter((m) => m.name.includes(q)).sort((a, b) => (b.name === q) - (a.name === q) || b.name.startsWith(q) - a.name.startsWith(q));
    const MAX = 24;
    return `${hits.length ? `${chips(hits.slice(0, MAX), `${num(hits.length)} 人が見つかりました`)}${hits.length > MAX ? `<p class="small muted pk-lbl">他 ${num(hits.length - MAX)} 人。もう少し入力してください</p>` : ''}` : `<p class="small muted">「${esc(q)}」に当てはまる参加者はいません。</p>`}${add}`;
  }
  /* 人数にかかわらず同じ形：今日・最近このイベントで抽選した人、まだの人の順に 16 人まで。他は名前で検索 */
  const today = new Date().toDateString(); const seen = new Set(); const td = [], rc = [];
  for (let i = p.draws.length - 1; i >= 0 && td.length + rc.length < 16; i--) { const d = p.draws[i]; if (seen.has(d.mid)) continue; seen.add(d.mid); const m = M(p, d.mid); if (!m) continue; (new Date(d.at).toDateString() === today ? td : rc).push(m); }
  const ot = ppl.filter((m) => !seen.has(m.id)).slice(0, Math.max(0, 16 - td.length - rc.length));
  const sel = S.run.mid && !td.concat(rc, ot).some((m) => m.id === S.run.mid) ? M(p, S.run.mid) : null;
  const shown = td.length + rc.length + ot.length + (sel ? 1 : 0); const rest = ppl.length - shown;
  return `${sel ? chips([sel], '選んでいる人') : ''}${chips(td, '今日このイベントで抽選した参加者')}${chips(rc, td.length ? 'その前に抽選した参加者' : 'このイベントで最近抽選した参加者')}${chips(ot, td.length || rc.length ? 'まだこのイベントで抽選していない参加者' : '参加者')}<p class="small muted pk-lbl">${rest > 0 ? `他の ${num(rest)} 人は、上の欄に名前を入力すると表示されます（全 ${num(ppl.length)} 人）。` : `全 ${num(ppl.length)} 人。上の欄に名前を入力すると検索できます。`}</p>`;
}
function ptcHTML(g) {
  const v = Math.floor(Number(S.run.ptIn));
  if (!S.run.ptIn || !(v >= 0)) return '<p class="small muted">pt を入力すると、抽選できる連数を出します。</p>';
  let n = 0; while (cost(g, n + 1) <= v && n < 10000) n++;
  if (!n) return `<p class="small muted num">あと ${num(g.ptPerRoll - v)}pt で 1 連</p>`;
  return `<button type="button" class="btn" data-act="apply-pt" data-n="${n}" data-fk="apply-pt"><span class="num">${n}連にする</span></button><p class="small muted num" style="margin-top: var(--s2)">使う ${num(cost(g, n))}pt · 余り ${num(v - cost(g, n))}pt</p>`;
}
function convHTML(p, g) {
  const m = S.run.mid && M(p, S.run.mid);
  const n = Number(S.run.count);
  const okN = Number.isInteger(n) && n >= 1 && n <= 10000;
  return `<strong class="od-truncate">${m ? `${esc(m.name)} さん` : '抽選する参加者を選択'}</strong><span class="muted num">${okN ? `${num(n)}連 · ${num(cost(g, n))}pt` : '連数を入力する'}</span>`;
}
/* 出た景品の並び。種類が多い場合（大きな連数）は等級ごとのまとめを先に出し、「すべて表示」で 1 件ずつ */
function resList(rows, isNew) {
  const anim = S.anim && S.session.reveal !== 'off' ? 'anim' : '';
  const line = (e, i) => `<li class="${e.z.lose ? 'lose' : ''}" style="--i: ${i}">${rarZ(e.z)}<span class="row-main"><span class="row-title od-truncate">${esc(e.z.name)}</span>${e.z.lose && e.z.msg ? `<span class="row-sub">${esc(e.z.msg)}</span>` : ''}</span>${e.pity ? '<span class="tag hot">天井</span>' : ''}${isNew(e) ? '<span class="tag info">NEW</span>' : ''}<span class="cnt num">×${num(e.n)}</span></li>`;
  const tg = new Map();
  rows.forEach((e) => { const k = e.z.lose ? '_lose' : tagOf(e.z.tag) ? e.z.tag : '_none'; const x = tg.get(k) || { z: e.z, kinds: 0, n: 0, nw: 0, pity: false }; x.kinds++; x.n += e.n; if (isNew(e)) x.nw++; if (e.pity) x.pity = true; tg.set(k, x); });
  const sh = rows.slice(0, LIM('res'));
  return `<p class="small muted">${num(rows.length)} 種類が出ました。等級ごとのまとめです。</p>
    <ul class="rows res-list ${anim}" style="margin: 0 calc(-1 * var(--s5))">${[...tg.values()].map((x, i) => `<li class="${x.z.lose ? 'lose' : ''}" style="--i: ${i}">${rarZ(x.z)}<span class="row-main"><span class="row-title">${x.z.lose ? 'ハズレ' : `${num(x.kinds)} 種類`}</span>${x.nw ? `<span class="row-sub">NEW ${num(x.nw)} 種類</span>` : ''}</span>${x.pity ? '<span class="tag hot">天井</span>' : ''}<span class="cnt num">×${num(x.n)}</span></li>`).join('')}</ul>
    <details class="card fold res-all" ${S.resAll ? 'open' : ''}><summary data-fk="res-all">${icon('chevR', 'sm chev')}<span class="od-fill">すべて表示</span><span class="small muted num">${num(rows.length)} 種類</span></summary><ul class="rows" style="margin: 0">${sh.map(line).join('')}</ul>${rows.length > sh.length ? moreBar('res', sh.length, rows.length, 50, '種類') : ''}</details>`;
}
function resultHTML(p) {
  const r = S.result;
  if (!r) return `<div class="card-h"><h2 id="res-h" tabindex="-1">結果</h2></div><div class="empty">${icon('gift')}<p class="muted small">参加者と連数を選んで抽選すると、ここに結果が表示されます。</p></div>`;
  const d = r.trial ? r : p.draws.find((x) => x.id === r.did);
  if (!d) return `<div class="card-h"><h2 id="res-h" tabindex="-1">結果</h2></div>`;
  const g = G(p, d.gid); const m = M(p, d.mid);
  const owned = r.trial ? new Set() : ownedBefore(p, d);
  const byId = new Map();
  d.items.forEach((zid, i) => { const e = byId.get(zid) || { zid, n: 0, pity: false }; e.n++; if (d.pity.includes(i)) e.pity = true; byId.set(zid, e); });
  const rows = [...byId.values()].map((e) => ({ ...e, z: prizeOf(g, e.zid), rank: rankOf(g, e.zid) })).sort((a, b) => b.rank - a.rank);
  const isNew = (e) => !r.trial && !e.z.lose && !owned.has(`${g.id}:${e.zid}`);
  const wins = d.items.filter((z) => !prizeOf(g, z).lose).length;
  return `<div class="card-h"><h2 id="res-h" tabindex="-1">結果</h2>${r.trial ? '<span class="tag info">テスト・記録なし</span>' : d.voided ? '<span class="tag bad">取り消し</span>' : `<span class="small muted">${hm(d.at)}</span>`}</div>
  <div class="card-b stack-md">
    <div class="od-stat"><strong class="od-truncate" style="font-size: var(--text-lg)">${esc(m ? m.name : '')} さん</strong><span class="muted num small">${num(d.n)}連 · ${num(d.pt)}pt · 当たり ${num(wins)} 件</span></div>
    ${resList(rows, isNew)}
    ${r.trial ? '<p class="small muted">テスト抽選の結果は記録されず、受け取りページにも表示されません。</p>'
      : d.voided ? '<p class="small muted">この抽選は取り消しました。受け取りページには表示されません。</p>'
      : `<div class="od-cluster"><button type="button" class="btn primary" data-act="copy-link" data-mid="${d.mid}" data-fk="res-copy">${icon('link', 'sm')}受け取りリンクをコピー</button><button type="button" class="btn" data-act="open-receive" data-mid="${d.mid}">${icon('eye', 'sm')}受け取りページを表示</button></div>
      <button type="button" class="linkish" style="color: var(--color-destructive); align-self: flex-start" data-act="void-draw" data-did="${d.id}" data-fk="res-void">この抽選を取り消す</button>`}
  </div>`;
}

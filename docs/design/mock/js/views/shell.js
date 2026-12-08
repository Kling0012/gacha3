/* 配信者の画面の枠・イベントを選ぶ部品・数が多い一覧の共通部品 */
'use strict';
/* ===== 配信者の画面の枠 ===== */
const NAV = [
  ['dash', 'ダッシュボード', 'dash'], ['gachas', 'ガチャ', 'gift'], ['tags', '等級', 'tag'], ['run', 'ガチャ実行', 'play'],
  ['settings', '設定', 'sliders'],
];
/* イベントの外：アカウント全体で共通の画面 */
const HUB_NAV = [['lib', 'ガチャ', 'gift'], ['projects', 'イベント', 'box'], ['members', '参加者', 'users'], ['files', 'ファイル', 'folder'], ['history', '履歴', 'clock']];
const HUB = ['projects', 'lib', 'members', 'member', 'files', 'history'];
function hubShell(content) {
  return appShell(content, false);
}
/* 上のバーの共通メニュー。イベントの中にいる場合は「イベント」を選んだ状態にする */
function gnavCur() {
  const r = S.route.name;
  if (HUB.includes(r)) return navOf(r);
  if (P()?.solo) return 'lib';
  if (P() && NAV.some(([k]) => k === navOf(r))) return 'projects';
  return '';
}
const gnavBtns = () => { const cur = gnavCur(); return HUB_NAV.map(([k, l, ic]) => `<button type="button" class="gnav-b" data-act="go" data-to="${k}" data-fk="hn-${k}" ${cur === k ? 'aria-current="page"' : ''}>${icon(ic)}${l}</button>`).join(''); };
/* イベント名を押すと、他のイベントへ移れる */
function evSwitch(p) {
  return evPick('top', { cur: p.id, act: 'open-project', label: 'イベントを切り替える', icon: 'box', sumCls: 'btn quiet sm', cls: 'evsw',
    foot: `<button type="button" class="btn quiet sm" data-act="go" data-to="projects">${icon('box', 'sm')}イベント一覧</button><button type="button" class="btn quiet sm" data-act="new-project">${icon('plus', 'sm')}新しいイベント</button>` });
}
/* 有効なガチャへすぐ行く「実行」。イベントの中ならそのイベントの分、外ならすべて */
function quickRun() {
  const p = P();
  const pool = p && !p.solo && !HUB.includes(S.route.name) && p.owner === S.uid ? [p] : mine();
  const open = pool.flatMap((x) => x.gachas.filter((g) => g.status === 'open').map((g) => ({ p: x, g })));
  if (!open.length) return '';
  const lbl = `${icon('play', 'sm')}<span class="hide-sm">実行</span>`;
  if (open.length === 1) { const { p: x, g } = open[0]; return `<button type="button" class="btn sm primary" data-act="q-run" data-pid="${x.id}" data-gid="${g.id}" data-fk="q-run" aria-label="「${esc(g.name)}」を実行">${lbl}</button>`; }
  return gachaPick('qr', { pairs: open, act: 'q-run', cur: '', label: '実行するガチャを検索', aria: '有効なガチャを選んで実行', head: `有効なガチャ（${num(open.length)}）· 最近実行した順`, multi: pool.length > 1, cls: 'r', sumCls: 'btn sm primary', sumIcon: icon('play', 'sm'), txt: '実行', txtCls: 'hide-sm', fk: 'q-run' });
}
/* 「使い方」で始める案内。その画面の短い案内があればそれ、無ければ基本の流れ */
const tourFor = () => ({ gacha: 'gacha', run: 'run', members: 'members', history: 'history' }[S.route.name] || 'main');
const navOf = (r) => ({ gacha: 'gachas', member: 'members' }[r] || r);
/* ガチャ（実行側）とボックス（受け取りをまとめる側）。ロゴの横で切り替える */
const navSide = () => (S.route.name === 'me' || (S.route.name === 'guide' && S.guideTab === 'box') || (['receive', 'receive-all', 'join'].includes(S.route.name) && S.recvFrom?.name === 'me') ? 'box' : 'gacha');
function brand(side) {
  const g = side === 'gacha';
  const sw = (k, l) => `<button type="button" class="sw" data-act="side" data-to="${k}" data-fk="sw-${k}" aria-pressed="${side === k}">${l}</button>`;
  return `<span class="brand"><button type="button" class="logo" data-act="go" data-to="${g ? (S.uid ? 'projects' : 'top') : 'me'}" aria-label="${g ? (S.uid ? 'ガチャ イベント一覧へ' : 'ガチャボックス トップへ') : 'ボックス 自分の景品へ'}">${icon(g ? 'gift' : 'box', 'lg')}<span class="brand-t">${g ? 'ガチャ' : 'ボックス'}</span></button>
    <span class="side-sw" role="group" aria-label="ガチャとボックスを切り替える">${sw('gacha', 'ガチャ')}${sw('box', 'ボックス')}</span></span>`;
}
const boxBar = () => `<header class="pub-top box-top"><div class="wrap">${brand('box')}<span class="od-fill"></span><button type="button" class="btn quiet hide-sm" data-act="guide" data-tab="box" data-fk="box-guide">使い方</button><button type="button" class="btn quiet" data-act="receive-close" data-fk="rcv-close">${icon('chevL', 'sm')}<span class="hide-sm">自分の景品へ</span></button>${barEnd()}</div></header>`;
/* アカウントのメニュー。どの上のバーでも同じ右端に置く */
const acctMenu = () => `<details class="acct"><summary class="btn quiet" aria-label="アカウントのメニュー">${icon('user')}<span class="hide-sm acct-name od-truncate">${esc(ACCT.email)}</span></summary>
      <div class="menu"><p class="menu-lbl od-truncate">${esc(ACCT.email)}</p><button type="button" class="btn quiet" data-act="tour" data-id="${navSide() === 'box' ? 'box' : 'main'}">${icon('map', 'sm')}使い方</button><button type="button" class="btn quiet" data-act="go" data-to="acct">${icon('user', 'sm')}アカウントの設定</button><button type="button" class="btn quiet" data-act="go" data-to="plan">${icon('card', 'sm')}プラン</button>${ACCT.admin ? `<button type="button" class="btn quiet" data-act="go" data-to="admin-users">${icon('shield', 'sm')}運営の画面</button>` : ''}<button type="button" class="btn quiet" data-act="go" data-to="screens">${icon('map', 'sm')}画面一覧</button><button type="button" class="btn quiet" data-act="logout">${icon('logout', 'sm')}ログアウト</button></div>
    
    </details>`;
/* 上のバーの右端：ログイン中はアカウントのメニュー、そうでなければログイン */
const barEnd = () => (S.uid && ACCT ? acctMenu() : '<button type="button" class="btn" data-act="go" data-to="login">ログイン</button>');
function appShell(content, inProject) {
  const p = P();
  const cur = navOf(S.route.name);
  const tabs = [['dash', 'ホーム', 'dash'], ['gachas', 'ガチャ', 'gift'], ['run', 'ガチャ実行', 'play']];
  const moreCur = ['tags', 'settings'].includes(cur);
  return `<header class="topbar${inProject ? ' has-ev' : ''}"><div class="topbar-in">
    ${brand('gacha')}
    <nav class="gnav gnav-top" aria-label="すべてのイベントで共通のメニュー">${gnavBtns()}</nav>
    <span class="od-fill"></span>
    ${inProject ? evSwitch(p) : ''}
    <button type="button" class="btn sm quiet top-q" data-act="tour" data-id="${tourFor()}" data-fk="top-q" aria-label="使い方" title="この画面の使い方を表示">${icon('help', 'sm')}<span class="top-q-t">使い方</span></button>
    ${acctMenu()}
  </div></header>
  <div class="gnav-strip${inProject ? ' has-ev' : ''}"><span class="edge left" aria-hidden="true"></span><nav class="gnav" aria-label="すべてのイベントで共通のメニュー（狭い画面）">${gnavBtns()}</nav><span class="edge right" aria-hidden="true"></span></div>
  <div class="app-body${inProject ? '' : ' solo'}">
    ${inProject ? `<aside class="side">
      <div class="card side-proj od-stack" style="--od-gap: var(--s1)">
        <button type="button" class="linkish" data-act="go" data-to="projects" style="min-height: 32px">${icon('chevL', 'sm')}イベント一覧</button>
        <h2 class="od-truncate">${esc(p.name)}</h2>
        <p class="small muted">配信者: ${esc(p.streamer)}</p>
      </div>
      <nav class="card" aria-label="イベントのメニュー"><ul>${NAV.map(([k, l, ic]) => `<li><button type="button" class="nav-btn" data-act="go" data-to="${k}" data-fk="nav-${k}" ${cur === k ? 'aria-current="page"' : ''}>${icon(ic)}${l}</button></li>`).join('')}</ul></nav>
    </aside>` : ''}
    <main id="main" tabindex="-1">${content}</main>
  </div>
  ${inProject ? `<nav class="tabs" aria-label="イベントのメニュー">${tabs.map(([k, l, ic]) => `<button type="button" class="tab" data-act="go" data-to="${k}" ${cur === k ? 'aria-current="page"' : ''}>${icon(ic)}<span>${l}</span></button>`).join('')}<button type="button" class="tab" data-act="more" data-fk="tab-more" ${moreCur ? 'aria-current="page"' : ''}>${icon('more')}<span>その他</span></button></nav>` : ''}`;
}

/* ===== イベントを選ぶ部品 =====
   ボタンには今のイベントだけを出す。開くと検索欄・ピン留め・最近使った 5 件・他のイベント。
   終了したイベントは「終了したイベントも出す」をオンにした場合のみ出す */
const PICK = {};
const EVP_MAX = 40;
function evPickList(id, q = '') {
  const c = PICK[id]; if (!c) return '';
  const qq = q.trim();
  let list = c.solo ? mine() : projs();
  if (!c.done && !qq) list = list.filter((p) => !p.done || p.id === c.cur);
  if (qq) list = list.filter((p) => pName(p).includes(qq) || p.streamer.includes(qq));
  list = evOrder(list);
  const opt = (p) => `<button type="button" class="btn quiet two" data-act="${c.act}" data-id="${p.id}" data-pid="${p.id}" data-pick="${id}" ${p.id === c.cur ? 'aria-current="true"' : ''}><span class="od-truncate">${p.pin ? '★ ' : ''}${esc(pName(p))}${p.done ? '（終了）' : ''}</span><span class="sub od-truncate">配信者: ${esc(p.streamer)} · ${pUsed(p) ? `最後に使った日 ${md(new Date(pUsed(p)))}` : '未使用'}</span></button>`;
  const all = c.all && !qq ? `<button type="button" class="btn quiet" data-act="${c.act}" data-id="all" data-pick="${id}" ${c.cur === 'all' ? 'aria-current="true"' : ''}>${icon('box', 'sm')}${esc(c.all)}</button>` : '';
  if (!list.length) return `${all}<p class="evp-more small muted">${qq ? `「${esc(qq)}」に合うイベントはありません` : 'イベントがありません'}</p>`;
  if (qq) { const hit = list.slice(0, EVP_MAX); return `<p class="menu-lbl">見つかったイベント（${list.length}）</p>${hit.map(opt).join('')}${list.length > EVP_MAX ? `<p class="evp-more small muted">他 ${list.length - EVP_MAX} 件。もう少し詳しく入力してください</p>` : ''}`; }
  const pins = list.filter((p) => p.pin), recent = list.filter((p) => !p.pin).slice(0, 5), rest = list.filter((p) => !p.pin && !recent.includes(p));
  return `${all}${pins.length ? `<p class="menu-lbl">ピン留め</p>${pins.map(opt).join('')}` : ''}${recent.length ? `<p class="menu-lbl">最近使ったイベント</p>${recent.map(opt).join('')}` : ''}${rest.length ? `<p class="menu-lbl">他のイベント（${rest.length}）</p>${rest.slice(0, EVP_MAX).map(opt).join('')}${rest.length > EVP_MAX ? `<p class="evp-more small muted">他 ${rest.length - EVP_MAX} 件。上の欄で名前を入力して検索してください</p>` : ''}` : ''}`;
}
function evPick(id, o) {
  PICK[id] = { ...o, done: PICK[id]?.done || false };
  const cp = o.cur && o.cur !== 'all' ? S.data.projects.find((p) => p.id === o.cur) : null;
  const txt = cp ? pName(cp) : o.all || 'イベントを選ぶ';
  const menu = `<div class="menu evp-menu"><div class="evp-q"><input type="search" autocomplete="off" placeholder="イベント名・配信者名で検索" aria-label="イベントを検索" data-in="evp-q" data-pick="${id}"></div>
      <div class="evp-list" id="evl-${id}">${evPickList(id)}</div>
      <div class="evp-foot"><label class="small"><input type="checkbox" data-in="evp-done" data-pick="${id}" ${PICK[id].done ? 'checked' : ''}>終了したイベントも出す</label>${o.foot || ''}</div></div>`;
  if (o.inline) return `<div class="evp-inline" data-pick="${id}"><p class="small">選んでいる: <strong class="lp-cur">${esc(txt)}</strong></p>${menu}</div>`;
  return `<details class="tmenu evpick ${o.cls || ''}" data-pick="${id}"><summary class="${o.sumCls || 'btn pick-btn'}" data-fk="pick-${id}" aria-label="${esc(o.label)}（今: ${esc(txt)}）">${o.icon ? icon(o.icon, 'sm') : ''}<span class="od-truncate">${esc(txt)}</span>${icon('chevD', 'sm')}</summary>
    ${menu}</details>`;
}
document.addEventListener('toggle', (e) => { const d = e.target; if (d.classList && d.classList.contains('evpick') && d.open) { const q = d.querySelector('.evp-q input'); if (q) q.focus(); } }, true);
/* 閉じていたまとまりを開いた場合に中身を出す（数が多い場合は閉じたまとまりの中身を作らない） */
document.addEventListener('toggle', (e) => {
  const d = e.target; if (!d.classList) return;
  if (d.classList.contains('pz-grp')) {
    S.pzOpen[d.dataset.ok] = d.open;
    if (d.open && !d.querySelector('ul')) { const p = P(); const g = p && G(p, S.route.gid); if (g) { $('#pzlist').innerHTML = pzListHTML(p, g); const sm = document.querySelector(`#pzlist details[data-ok="${d.dataset.ok}"] > summary`); if (sm) sm.focus(); } }
  } else if (d.classList.contains('lib-grp') && d.dataset.pid) {
    S.libOpen[d.dataset.pid] = d.open;
    if (d.open && !d.querySelector('ul')) { $('#llist').innerHTML = libHTML(); const sm = document.querySelector(`#llist details[data-pid="${d.dataset.pid}"] > summary`); if (sm) sm.focus(); }
  } else if (d.classList.contains('res-all')) S.resAll = d.open;
  else if (d.classList.contains('fguide')) { DB.fgOpen = d.open; saveDB(); }
}, true);
/* 絞り込みの開閉は、人が押したときだけ覚える（絞り込み中で自動的に開いたときや、案内で自動的に開いたときは覚えない） */
document.addEventListener('click', (e) => { const s = e.target.closest && e.target.closest('.filt > summary'); if (!s) return; const d = s.parentElement; S.fOpen[d.dataset.f] = !d.open; }, true);

/* ===== 数が多い一覧の共通部品 =====
   一度に出すのは 50 件ほど（「さらに表示」で追加）。一括操作は「選択」で始める。
   デモはブラウザの中で絞り込む。本番はサーバーで検索・並べる・ページに分ける */
const LIM = (k, d = 50) => S.lim[k] || d;
const limReset = (...pres) => Object.keys(S.lim).forEach((k) => { if (pres.some((x) => k === x || k.startsWith(`${x}-`))) delete S.lim[k]; });
const moreBar = (k, shown, total, d = 50, unit = '件') => `<div class="ev-more">${total > shown ? `<span class="small muted num">${num(shown)} / ${num(total)} ${unit}</span><button type="button" class="btn" data-act="more" data-k="${k}" data-d="${d}" data-fk="more-${k}">さらに表示</button>` : `<span class="small muted num">${num(total)} ${unit}</span>`}</div>`;
const selOf = (k) => S.sel[k] || (S.sel[k] = new Set());
/* ガチャの一覧（lg: ガチャ（すべて）、g: イベントのガチャ）はチェックボックスを常に出す。並べ替え中だけ隠す */
const SEL_ALWAYS = { lg: () => 'lib', g: () => P()?.id };
const bulkOn = (k) => (SEL_ALWAYS[k] ? !S.gOrd[SEL_ALWAYS[k]()] : !!S.bulk[k]);
const selBox = (k, id, label) => (bulkOn(k) ? `<input type="checkbox" class="selbox" data-in="sel" data-k="${k}" data-id="${id}" ${selOf(k).has(id) ? 'checked' : ''} aria-label="${esc(label)}を選ぶ">` : '');
const bulkBtn = (k) => `<button type="button" class="chip" data-act="bulk-on" data-k="${k}" data-fk="bulk-${k}" aria-pressed="${!!S.bulk[k]}">${S.bulk[k] ? `${icon('x', 'sm')}キャンセル` : `${icon('check', 'sm')}選択`}</button>`;
/* 選択中の操作は、選択ボタンと同じ行の空いた所（bulkSlot）に出す。中身は一覧を作るときに bulkBar で登録し、描画後に流し込む */
const BULK = {};
const bulkSlot = (k) => (bulkOn(k) ? `<div class="bulk-slot" data-bk="${k}" role="region" aria-label="選択中の操作"></div>` : '');
function bulkUI(k) {
  const b = BULK[k]; if (!b) return '';
  const sel = selOf(k); const n = sel.size; const all = b.ids.length > 0 && b.ids.every((id) => sel.has(id));
  return `<label class="small bulk-all"><input type="checkbox" class="selbox" data-in="sel-all" data-k="${k}" data-ids="${esc(b.ids.join(','))}" ${all ? 'checked' : ''}>表示中をすべて選択</label><span class="small num bulk-n" aria-live="polite">${n ? `${num(n)} 件を選択中` : SEL_ALWAYS[k] ? '' : '<span class="muted">選択するとここに操作が表示されます</span>'}</span>${n ? `<span class="bulk-acts">${b.actions.map(([act, l, cls]) => `<button type="button" class="btn sm ${cls || ''}" data-act="${act}" data-k="${k}" data-fk="${act}-${k}">${l}</button>`).join('')}${SEL_ALWAYS[k] ? `<button type="button" class="btn sm quiet" data-act="sel-clear" data-k="${k}" data-fk="selclr-${k}">選択を解除</button>` : ''}</span>` : ''}`;
}
function fillBulk() {
  document.querySelectorAll('.bulk-slot[data-bk]').forEach((el) => { const k = el.dataset.bk; el.classList.toggle('pin', !SEL_ALWAYS[k] || selOf(k).size > 0); const h = bulkUI(k); if (el.dataset.h !== h) { el.innerHTML = h; el.dataset.h = h; } });
}
function bulkBar(k, ids, actions) {
  if (!bulkOn(k)) return '';
  BULK[k] = { ids, actions }; queueMicrotask(fillBulk);
  return '';
}
/* 日付の見出し（その日の合計つき） */
const dayKey = (at) => { const d = new Date(at); return `${d.getFullYear()}-${d.getMonth()}-${d.getDate()}`; };
function dayLbl(at) {
  const d = new Date(at); const t = new Date(); const y = new Date(Date.now() - 864e5); const same = (a, b) => a.toDateString() === b.toDateString();
  return `${same(d, t) ? '今日 · ' : same(d, y) ? '昨日 · ' : ''}${d.getFullYear() !== t.getFullYear() ? `${d.getFullYear()}/` : ''}${md(d)}（${'日月火水木金土'[d.getDay()]}）`;
}
function withDays(all, shown, atOf, rowOf, sumOf) {
  const by = new Map(); all.forEach((x) => { const k = dayKey(atOf(x)); (by.get(k) || by.set(k, []).get(k)).push(x); });
  let cur = '';
  return shown.map((x) => { const k = dayKey(atOf(x)); const h = k !== cur ? `<li class="grp-h day-h"><span class="row-title od-fill">${dayLbl(atOf(x))}</span><span class="small muted num od-nowrap">${sumOf(by.get(k))}</span></li>` : ''; cur = k; return h + rowOf(x); }).join('');
}
/* 期間（今日・7 日・30 日・指定）。k は 'hist' か 'pt' */
const DR = [['all', 'すべて'], ['today', '今日'], ['7', '7 日'], ['30', '30 日'], ['custom', '指定']];
function dRange(k) {
  const v = S[`${k}D`] || 'all'; if (v === 'all') return null;
  const t0 = new Date(); t0.setHours(0, 0, 0, 0);
  if (v === 'today') return [+t0, Infinity];
  if (v === '7' || v === '30') return [+t0 - (Number(v) - 1) * 864e5, Infinity];
  const f = S[`${k}From`], t = S[`${k}To`];
  return [f ? +new Date(`${f}T00:00`) : -Infinity, t ? +new Date(`${t}T00:00`) + 864e5 : Infinity];
}
const inRange = (r, at) => !r || (+at >= r[0] && +at < r[1]);
const dLabel = (k) => { const v = S[`${k}D`] || 'all'; if (v !== 'custom') return DR.find((x) => x[0] === v)[1]; return `${S[`${k}From`] || '最初'} 〜 ${S[`${k}To`] || '今日'}`; };
/* 期間: いつも 2 段目に「よく使う期間」と日付の 2 欄を並べる（「指定」を押して欄が増えることはない） */
function dateChips(k) {
  const v = S[`${k}D`] || 'all';
  return `<span class="f-brk" aria-hidden="true"></span><div class="fld dr"><p class="lbl">期間</p><div class="hp-tabs" role="group" aria-label="期間">${DR.filter(([x]) => x !== 'custom').map(([x, l]) => `<button type="button" class="chip" data-act="d-range" data-k="${k}" data-v="${x}" data-fk="dr-${k}-${x}" aria-pressed="${v === x}">${l}</button>`).join('')}</div></div>
    <div class="fld dr-in"><label for="${k}-from">いつから</label><input id="${k}-from" class="inp" type="date" value="${esc(v === 'custom' ? S[`${k}From`] || '' : '')}" data-in="d-from" data-k="${k}"></div><div class="fld dr-in"><label for="${k}-to">いつまで</label><input id="${k}-to" class="inp" type="date" value="${esc(v === 'custom' ? S[`${k}To`] || '' : '')}" data-in="d-to" data-k="${k}"></div>`;
}
/* ガチャごとの最後に実行した時刻と回数 */
function gLast(p) { const m = new Map(); p.draws.forEach((d) => { if (d.voided) return; const e = m.get(d.gid) || { at: 0, rolls: 0 }; e.rolls += d.n; if (+d.at > e.at) e.at = +d.at; m.set(d.gid, e); }); return m; }
/* 参加者ごとの数字（すべてのイベント）。一度にまとめて数える */
function peopleStats() {
  const st = new Map(); const get = (id) => st.get(id) || st.set(id, { rolls: 0, pt: 0, wins: 0, add: 0, last: 0, evs: new Set() }).get(id);
  mine().forEach((p) => {
    const win = new Map(p.gachas.map((g) => [g.id, new Set(g.prizes.filter((z) => !z.lose).map((z) => z.id))]));
    p.draws.forEach((d) => { if (d.voided) return; const x = get(d.mid); x.rolls += d.n; x.pt += d.pt; x.evs.add(p.id); if (+d.at > x.last) x.last = +d.at; const w = win.get(d.gid); if (w) d.items.forEach((z) => { if (w.has(z)) x.wins++; }); });
    (p.grants || []).forEach((e) => { const x = get(e.mid); x.add += e.pt; x.evs.add(p.id); });
  });
  return st;
}
const ST0 = { rolls: 0, pt: 0, wins: 0, add: 0, last: 0, evs: new Set() };

/* 検索つきの選ぶ所（ガチャ・参加者・ファイル）。イベントを選ぶ所と同じ形 */
const LP = {};
function lpList(id, q = '') {
  const c = LP[id]; if (!c) return '';
  const qq = q.trim(); const MAX = 40; const allId = c.allId ?? 'all';
  const all = c.all && !qq ? `<button type="button" class="btn quiet" data-act="${c.act}" data-id="${allId}" data-pick="${id}" ${c.cur === allId ? 'aria-current="true"' : ''}>${icon(c.allIcon || 'users', 'sm')}${esc(c.all)}</button>` : '';
  const hits = qq ? c.items.filter((x) => c.text(x).includes(qq)) : c.items;
  if (!hits.length) return `${all}<p class="evp-more small muted">${qq ? `「${esc(qq)}」に合う${c.noun}はありません` : `${c.noun}がありません`}</p>`;
  return `${all}<p class="menu-lbl">${qq ? `見つかった${c.noun}（${num(hits.length)}）` : c.head}</p>${hits.slice(0, MAX).map((x) => c.opt(x, id)).join('')}${hits.length > MAX ? `<p class="evp-more small muted">他 ${num(hits.length - MAX)} 件。${qq ? 'もう少し詳しく入力してください' : '上の欄で名前を入力して検索してください'}</p>` : ''}`;
}
function lPick(id, o) {
  LP[id] = o;
  const menu = `<div class="menu evp-menu"><div class="evp-q"><input type="search" autocomplete="off" placeholder="${esc(o.ph)}" aria-label="${esc(o.label)}" data-in="lp-q" data-pick="${id}"></div>
      <div class="evp-list" id="lpl-${id}">${lpList(id)}</div>${o.foot ? `<div class="evp-foot">${o.foot}</div>` : ''}</div>`;
  if (o.inline) return `<div class="evp-inline" data-pick="${id}"><p class="small">選んでいる: <strong class="lp-cur">${esc(o.txt)}</strong></p>${menu}</div>`;
  return `<details class="tmenu evpick ${o.cls || ''}" data-pick="${id}"><summary class="${o.sumCls || 'btn pick-btn'}" data-fk="${o.fk || `pick-${id}`}" aria-label="${esc(o.aria || `${o.label}（今: ${o.txt}）`)}">${o.sumIcon || ''}<span class="od-truncate ${o.txtCls || ''}">${esc(o.txt)}</span>${icon('chevD', 'sm')}</summary>
    ${menu}</details>`;
}
/* ガチャを選ぶ所：最近実行した順 */
function gachaPick(id, o) {
  const lm = new Map(); const L = (p) => lm.get(p) || lm.set(p, gLast(p)).get(p);
  const items = o.pairs.map((x) => ({ ...x, last: L(x.p).get(x.g.id)?.at || 0 })).sort((a, b) => b.last - a.last);
  const cx = items.find((x) => x.g.id === o.cur);
  return lPick(id, { ...o, items, noun: 'ガチャ', head: o.head || `最近実行した順（${num(items.length)} 個）`, ph: o.multi ? 'ガチャ名・イベント名で検索' : 'ガチャ名で検索', txt: o.txt || (cx ? cx.g.name : 'ガチャを選ぶ'), text: (x) => `${x.g.name} ${x.p.solo ? '' : x.p.name}`,
    opt: (x, pid) => `<button type="button" class="btn quiet two" data-act="${o.act}" data-id="${x.g.id}" data-pid="${x.p.id}" data-gid="${x.g.id}" data-pick="${pid}" ${x.g.id === LP[pid].cur ? 'aria-current="true"' : ''}><span class="od-truncate">${esc(x.g.name)}</span><span class="sub od-truncate num">${o.multi ? `${esc(pShort(x.p))} · ` : ''}${x.last ? `最後に実行した日 ${md(new Date(x.last))}` : 'まだ実行していません'}</span></button>` });
}
/* 参加者を選ぶ所：最近抽選した順。o.only で人を絞る */
function personPick(id, o) {
  const st = peopleStats(); const L = (m) => st.get(m.id)?.last || 0;
  const items = [...(o.only ? ACCT.people.filter((m) => o.only.has(m.id)) : ACCT.people)].sort((a, b) => L(b) - L(a));
  const cm = o.cur && o.cur !== 'all' ? ACCT.people.find((m) => m.id === o.cur) : null;
  return lPick(id, { ...o, items, noun: '参加者', head: `最近抽選した順（${num(items.length)} 人）`, ph: '名前で検索', txt: cm ? `${cm.name} さん` : o.all || '参加者を選ぶ', text: (m) => m.name,
    opt: (m, pid) => `<button type="button" class="btn quiet two" data-act="${o.act}" data-id="${m.id}" data-pick="${pid}" ${m.id === LP[pid].cur ? 'aria-current="true"' : ''}><span class="od-truncate">${esc(m.name)} さん</span><span class="sub num">${L(m) ? `最後に抽選した日 ${md(new Date(L(m)))}` : 'まだ抽選していません'}</span></button>` });
}
/* ダイアログの中の選ぶ欄。数にかかわらず検索つきの一覧 */
function evField(id, cur, label, list, hint = '') {
  return `<div class="fld"><p class="lbl">${esc(label)}<span class="req">必須</span></p><input type="hidden" id="${id}" value="${cur}">${evPick(`f-${id}`, { cur, act: 'pick-set', target: id, label, inline: true, solo: list.some((p) => p.solo) })}${hint ? `<p class="hint">${hint}</p>` : ''}</div>`;
}
function personField(id, cur, label) {
  return `<div class="fld"><p class="lbl">${esc(label)}<span class="req">必須</span></p><input type="hidden" id="${id}" value="${cur || ''}">${personPick(`f-${id}`, { cur: cur || '', act: 'lp-set', target: id, label: '参加者を選ぶ', inline: true })}</div>`;
}
function fileField(id, label) {
  const lib = ACCT.lib;
  const items = [...lib].reverse();
  return `<div class="fld"><p class="lbl">${label}</p><input type="hidden" id="${id}" value="">${lPick(`f-${id}`, { inline: true, items, cur: '', act: 'lp-set', target: id, all: '後で設定', allId: '', allIcon: 'clock', noun: 'ファイル', head: `新しい順（${num(items.length)} 件）`, ph: 'ファイル名で検索', txt: '後で設定', label: '渡すファイルを選ぶ', text: (f) => f.name,
    opt: (f, pid) => `<button type="button" class="btn quiet two" data-act="lp-set" data-id="${f.id}" data-pick="${pid}" ${f.id === LP[pid].cur ? 'aria-current="true"' : ''}><span class="od-truncate">${esc(f.name)}</span><span class="sub num">${KIND_L[fKind(f)]} · ${fmtSize(f.size)}</span></button>` })}</div>`;
}
/* 選んだ値を入れる（上に開く選ぶ所・ダイアログの中の一覧のどちらでも） */
function pickSet(el, c, val, txt) {
  c.cur = val; const inp = $(`#${c.target}`); if (inp) inp.value = val;
  const d = el.closest('details');
  if (d) { d.querySelector('summary .od-truncate').textContent = txt; d.querySelector('summary').setAttribute('aria-label', `${c.label}（今: ${txt}）`); d.open = false; d.querySelector('summary').focus(); return; }
  const w = el.closest('.evp-inline'); if (!w) return;
  w.querySelectorAll('.evp-list [aria-current]').forEach((b) => b.removeAttribute('aria-current')); el.setAttribute('aria-current', 'true');
  const cur = w.querySelector('.lp-cur'); if (cur) cur.textContent = txt;
}

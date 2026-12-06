/* 通知・ダイアログ・デモツール（受信箱・データの戻し） */
'use strict';
/* ===== 通知・ダイアログ ===== */
let toastT;
function toast(msg) { const t = $('#toast'); t.textContent = msg; t.classList.add('show'); clearTimeout(toastT); toastT = setTimeout(() => t.classList.remove('show'), 2600); }
async function copyText(s) { try { await navigator.clipboard.writeText(s); return true; } catch (e) { return false; } }
const dlg = $('#dlg');
let dlgOk = null, dlgRetFk = null;
function openDlg({ title, body, ok, okClass = 'primary', onOk, wide = false, cancel = 'キャンセル' }) {
  dlg.classList.toggle('wide', wide);
  const a = document.activeElement;
  dlgRetFk = a && a.dataset ? a.dataset.fk || null : null;
  dlg.innerHTML = `<form method="dialog" novalidate><h2 id="dlg-h" class="dlg-h">${esc(title)}</h2><div class="dlg-b">${body}</div><div class="dlg-f"><button type="button" class="btn" data-act="dlg-close">${esc(cancel)}</button><button type="button" class="btn ${okClass}" data-act="dlg-ok">${esc(ok)}</button></div></form>`;
  dlgOk = onOk;
  dlg.showModal();
  requestAnimationFrame(() => { const f = dlg.querySelector('input, select') || dlg.querySelector('[data-act="dlg-ok"]'); if (f) f.focus(); tourPaint(); });
}
dlg.addEventListener('submit', (e) => { e.preventDefault(); runOk(); });
dlg.addEventListener('close', () => {
  setTimeout(() => tourPaint(), 60);
  const el = dlgRetFk && document.querySelector(`[data-fk="${CSS.escape(dlgRetFk)}"]`);
  if (el) el.focus(); else { const h = $('#main h1'); if (h) h.focus(); }
});
function runOk() { if (dlgOk && dlgOk() === false) return; dlg.close(); }
const more = $('#more');
function openMore() {
  more.innerHTML = `<ul>${[['tags', '等級', 'tag'], ['settings', '設定', 'sliders'], ['lib', 'ガチャ（共通）', 'gift'], ['projects', 'イベント一覧', 'box'], ['members', '参加者（共通）', 'users'], ['files', 'ファイル（共通）', 'folder'], ['history', '履歴（共通）', 'clock'], ['acct', 'アカウントの設定', 'user']].map(([k, l, ic]) => `<li><button type="button" class="nav-btn" data-act="go" data-to="${k}" ${navOf(S.route.name) === k ? 'aria-current="page"' : ''}>${icon(ic)}${l}</button></li>`).join('')}<li><button type="button" class="nav-btn" data-act="logout">${icon('logout')}ログアウト</button></li><li><button type="button" class="nav-btn" data-act="more-close">${icon('x')}閉じる</button></li></ul>`;
  more.showModal();
  const f = more.querySelector('button'); if (f) f.focus();
}
more.addEventListener('click', (e) => { if (e.target === more) more.close(); });
more.addEventListener('close', () => { const t = document.querySelector('[data-fk="tab-more"]'); const a = document.activeElement; if (t && (!a || a === document.body)) t.focus(); });

/* ===== デモツール（受信箱・データの戻し）。本文に重ねず、ページの一番下に置く ===== */
const dock = $('#dock'); const mbox = $('#mbox');
function renderDock() {
  const n = DB.mails.filter((m) => !m.read).length;
  dock.innerHTML = `<span class="small muted">デモツール</span><button type="button" class="btn" data-act="mbox" data-fk="dock-mail">${icon('mail', 'sm')}受信箱<span class="sr-only">（ダミー）</span>${n ? `<span class="badge num"><span class="sr-only">未読 </span>${n}<span class="sr-only"> 件</span></span>` : ''}</button><button type="button" class="btn" data-act="sample-menu" data-fk="dock-menu" aria-label="デモデータの操作">${icon('sliders', 'sm')}<span class="hide-sm" aria-hidden="true">デモデータ</span></button>`;
}
function mailBody(m) {
  return `<div class="mail-b"><p class="small muted">差出人 ガチャボックス &lt;no-reply@gacha-dev.klinglab.app&gt;</p><p class="mail-t">${esc(m.body)}</p>
    ${m.code ? `<div class="od-row mail-code"><span class="num">${m.code}</span><button type="button" class="btn sm" data-act="copy-text" data-t="${m.code}">${icon('copy', 'sm')}コピー</button></div>` : ''}
    ${m.link ? `<button type="button" class="btn primary" data-act="mail-link" data-id="${m.id}" data-fk="ml-${m.id}">${icon('ext', 'sm')}${esc(m.linkLabel || 'リンクを開く')}</button>` : ''}</div>`;
}
function mboxHTML() {
  const list = DB.mails.slice().reverse();
  return `<div class="dlg-h od-row"><h2 id="mbox-h" class="od-fill" style="font-size: inherit">受信箱（ダミー）</h2><button type="button" class="btn icon quiet" data-act="mbox-close" aria-label="受信箱を閉じる">${icon('x')}</button></div>
  <div class="dlg-b"><p class="small muted" style="margin-bottom: var(--s3)">このデモが送ったメールは、宛先にかかわらずここに届きます。本物のメールは送られません。</p>
  ${list.length ? `<ul class="rows mail-list">${list.map((m) => `<li class="mail-i${m.read ? '' : ' unread'}"><button type="button" class="row-link" data-act="mail-open" data-id="${m.id}" data-fk="mo-${m.id}" aria-expanded="${S.mailId === m.id}"><span class="row-main"><span class="row-title od-truncate">${m.read ? '' : '<span class="dot" aria-hidden="true"></span><span class="sr-only">未読 </span>'}${esc(m.subject)}</span><span class="row-sub num od-truncate">宛先 ${esc(m.to)} · ${md(m.at)} ${hm(m.at)}</span></span>${icon('chevR', `sm chev${S.mailId === m.id ? ' open' : ''}`)}</button>${S.mailId === m.id ? mailBody(m) : ''}</li>`).join('')}</ul>`
    : `<div class="empty">${icon('inbox')}<p class="muted small">まだメールはありません。アカウント作成やパスワードの再設定をすると届きます。</p></div>`}</div>`;
}
function openMbox() {
  const un = DB.mails.slice().reverse().find((m) => !m.read);
  if (un) { S.mailId = un.id; un.read = true; }
  mbox.innerHTML = mboxHTML(); if (!mbox.open) mbox.showModal(); renderDock(); saveDB();
  const f = (un && mbox.querySelector(`[data-fk="ml-${un.id}"]`)) || mbox.querySelector('.row-link') || mbox.querySelector('button'); if (f) f.focus();
}
mbox.addEventListener('click', (e) => { if (e.target === mbox) mbox.close(); });
/* 受信箱を開いたときにデモツールを描き直すので、元のボタンは消えている。閉じたあとは必ずボタンへ戻す */
mbox.addEventListener('close', () => { const el = document.querySelector('[data-fk="dock-mail"]'); const a = document.activeElement; if (el && (!a || a === document.body || mbox.contains(a))) el.focus(); });
function fake(el, label, ms, fn) {
  const b = el && el.tagName === 'BUTTON' ? el : null;
  if (b) { b.disabled = true; b.setAttribute('aria-busy', 'true'); b.dataset.lbl = b.innerHTML; b.innerHTML = `<span class="spin sm" aria-hidden="true"></span>${esc(label)}`; }
  setTimeout(() => { if (b && b.isConnected) { b.disabled = false; b.removeAttribute('aria-busy'); b.innerHTML = b.dataset.lbl; } fn(); }, ms);
}
function signIn(u) {
  S.uid = u.id; DB.lastUid = u.id; bindUser();
  S.pid = projs()[0]?.id || null; S.result = null; S.run.mid = null; S.run.q = ''; S.histG = 'all'; S.ptM = 'all';
  S.run.gid = P()?.gachas.find((g) => g.status === 'open')?.id || null;
  S.login = { email: '', pass: '', busy: false, show: false };
  const a = S.after; S.after = null;
  if (S.claimAfter) { const c = S.claimAfter; S.claimAfter = null; const cp = S.data.projects.find((x) => x.id === c.pid); const cm = cp && M(cp, c.mid);
    if (cp && cm && cp.owner !== u.id) { claimLink(cp, cm); S.recvFrom = null; setTimeout(() => toast(`「${cp.name}」の受け取りリンクを取り込みました`), 400); go('me'); return; } }
  if (a && a.name && a.name !== 'login') { const { name, ...rest } = a; go(name, rest); } else go('projects');
}
function dlFile(name, blob) { const a = document.createElement('a'); a.href = URL.createObjectURL(blob); a.download = name; document.body.appendChild(a); a.click(); a.remove(); setTimeout(() => URL.revokeObjectURL(a.href), 4000); }
function saveFile(p, fid, label) {
  const f = fileOf(p, fid); if (!f) return false;
  const real = BLOBS.get(fid);
  dlFile(real ? f.name : `${f.name}.txt`, real || new Blob([`ガチャボックスの景品ファイルです。\n景品: ${label}\nファイル名: ${f.name}\n`], { type: 'text/plain' }));
  return true;
}

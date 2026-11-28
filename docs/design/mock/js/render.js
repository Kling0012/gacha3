/* 描画（ルートごとに画面を選ぶ） */
'use strict';
/* ===== 描画 ===== */
const app = document.getElementById('app');
function viewProject(r) {
  const p = P();
  switch (r) {
    case 'dash': return viewDash(p);
    case 'gachas': return viewGachas(p);
    case 'gacha': return viewGacha(p, G(p, S.route.gid));
    case 'run': return viewRun(p);
    case 'tags': return viewTags(p);
    case 'settings': return viewSettings(p);
    default: return viewDash(p);
  }
}
function render(o = {}) {
  const fk = document.activeElement && document.activeElement.dataset ? document.activeElement.dataset.fk : null;
  let r = S.route.name;
  TAGS = (P() && P().tags) || TAGS0;
  const PUB = { signup: viewSignup, 'signup-terms': viewSignupTerms, forgot: viewForgot, reset: viewReset, guide: viewGuide, terms: () => viewDoc('利用規約', TERMS), privacy: () => viewDoc('プライバシーポリシー', PRIVACY), explore: viewExplore, pubproj: viewPubProj, me: viewMe, screens: viewScreens, short: viewShort };
  const ACC = { acct: viewAcct, security: viewSecurity, plan: viewPlan, invite: viewInviteAcct, design: viewDesign, discord: viewDiscord, 'discord-cb': viewDiscordCb, 'admin-users': viewAdminUsers, 'admin-invites': viewAdminInvites, 'admin-discord': viewAdminDiscord };
  const OPEN = ['top', 'login', 'watch', 'receive', 'receive-all', 'join', ...Object.keys(PUB)];
  const ADM = ['admin-users', 'admin-invites', 'admin-discord'];
  if (!OPEN.includes(r) && !S.uid) { S.after = { ...S.route }; S.route = { name: 'login' }; r = 'login'; }
  else if (ADM.includes(r) && !ACCT.admin) { S.route = { name: 'projects' }; r = 'projects'; }
  else if (!OPEN.includes(r) && !ACC[r] && !HUB.includes(r) && !(P() && P().owner === S.uid)) { S.route = { name: 'projects' }; r = 'projects'; }
  else if (['watch', 'receive', 'receive-all', 'join'].includes(r) && !P()) { S.route = { name: 'top' }; r = 'top'; }
  if (P()?.solo && ['dash', 'gachas', 'settings'].includes(r)) { S.route = { name: 'lib' }; r = 'lib'; }
  let html;
  if (PUB[r]) html = PUB[r]();
  else if (ACC[r]) html = acctShell(ACC[r]());
  else if (r === 'watch') html = viewWatch();
  else if (r === 'receive-all') html = viewReceiveAll();
  else if (r === 'join') html = viewJoin();
  else if (r === 'top') html = viewTop();
  else if (r === 'login') html = viewLogin();
  else if (r === 'receive') html = viewReceive();
  else if (r === 'projects') html = hubShell(viewProjects());
  else if (r === 'members') html = hubShell(viewMembers());
  else if (r === 'member') html = hubShell(viewMember(ACCT.people.find((m) => m.id === S.route.mid)));
  else if (r === 'files') html = hubShell(viewFiles());
  else if (r === 'history') html = hubShell(viewHistory());
  else if (r === 'lib') html = hubShell(viewLib());
  else if (P()?.solo) html = hubShell(viewProject(r));
  else html = appShell(viewProject(r), true);
  app.innerHTML = html; fillBulk();
  /* 受け取りページの下のバーの高さに合わせて、左下のボタンをその上に置く */
  document.body.classList.toggle('has-tabs', !!app.querySelector('.tabs')); document.body.classList.toggle('has-rcv', !!app.querySelector('.rcv-bar'));
  { const rb = app.querySelector('.rcv-bar'); const setH = () => { if (rb && rb.offsetHeight) document.documentElement.style.setProperty('--rcv-h', `${rb.offsetHeight}px`); };
    if (window.ResizeObserver) { (window.rcvRO ||= new ResizeObserver(setH)).disconnect(); if (rb) window.rcvRO.observe(rb); } setH(); }
  S.anim = false;
  renderDock(); saveDB(); tourPaint();
  { const nv = app.querySelector('.acct-nav'); const cur = nv && nv.querySelector('[aria-current="page"]'); if (cur && nv.scrollWidth > nv.clientWidth) nv.scrollLeft = Math.max(0, cur.offsetLeft - nv.offsetLeft - 24); }
  document.title = `${TITLES[r] || ''}${r === 'top' ? '' : ' — ガチャボックス'}`;
  if (o.focus || o.y !== undefined) window.scrollTo(0, o.y || 0);
  if (o.focus) { const h = $('#main h1'); if (h) h.focus({ preventScroll: true }); }
  else if (o.focusSel) { const el = $(o.focusSel); if (el) el.focus({ preventScroll: true }); }
  else if (fk) { const el = document.querySelector(`[data-fk="${CSS.escape(fk)}"]`); if (el) el.focus({ preventScroll: true }); }
}

/* 招待コードとチケット */
'use strict';
/* ===== 招待コードとチケット =====
   コードは 8 文字。1 つのコードは 20 人まで。招待を受けられるのは 1 アカウント 1 回（削除したアカウントはメールのハッシュで防ぐ）
   チケットは受けた人と招待した人に 1 枚ずつ。招待した側に上限はない（1 コードで最大 20 枚）。1 枚で 2 週間プロ（500 円）。期限なし */
const INV_MAX = 20, TK_DAYS = 14;
const INV_CHARS = 'ABCDEFGHJKLMNPQRSTUVWXYZ23456789';
const invNorm = (v) => String(v || '').toUpperCase().replace(/[^A-Z0-9]/g, '');
const invCode = () => { let c; do { c = Array.from({ length: 8 }, () => INV_CHARS[Math.floor(Math.random() * INV_CHARS.length)]).join(''); } while (DB.invites.some((x) => x.code === c)); return c; };
const invFind = (c) => DB.invites.find((x) => x.code === invNorm(c));
const invFrom = (x) => (x && x.by && DB.users.find((u) => u.id === x.by)) || null;
const invByName = (x) => { const u = invFrom(x); return u ? `${u.name} さん` : '運営'; };
const mailHash = (v) => { let h = 2166136261; for (const ch of String(v).trim().toLowerCase()) { h ^= ch.codePointAt(0); h = Math.imul(h, 16777619) >>> 0; } return h.toString(16).padStart(8, '0'); };
const invLink = (c) => `https://gacha-dev.klinglab.app/signup?invite=${c}`;
/* 使えない理由。空なら使える */
function invErr(c, email, self) {
  if (!c) return '招待コードを入力してください';
  if (c.length !== 8) return '招待コードは 8 文字です';
  const x = invFind(c);
  if (!x) return '招待コードが見つかりません。8 文字を確かめてください';
  if (self && x.by === self.id) return '自分の招待コードは使えません';
  if (self && self.invitedBy) return 'このアカウントはもう招待を受けています。招待は 1 回だけです';
  if (email && (DB.invGone || []).includes(mailHash(email))) return 'このメールアドレスでは前に招待を受けています。招待は 1 回だけです';
  if (x.uses.length >= INV_MAX) return `この招待コードは ${INV_MAX} 人まで使われました`;
  return '';
}
/* 自分の招待コード。初めて開いたときに作る */
function myInv() { let x = DB.invites.find((i) => i.own && i.by === ACCT.id); if (!x && ACCT.id) { x = { code: invCode(), by: ACCT.id, own: true, at: md(new Date()), to: '', uses: [] }; DB.invites.push(x); } return x; }
/* 招待を受ける（メールの確認が終わった時点）。受けた人と招待した人に 1 枚ずつ */
function invApply(x, u) {
  x.uses.push({ uid: u.id, name: u.name, at: md(new Date()) });
  u.invitedBy = x.by || 'admin'; u.invCode = x.code; u.invFromName = invByName(x); u.ticket = (+u.ticket || 0) + 1;
  const by = invFrom(x);
  if (by) { by.ticket = (+by.ticket || 0) + 1; sendMail(by.email, '【ガチャボックス】招待のチケットが届きました', `${u.name} さんが招待コード ${x.code} で登録し、メールの確認を終えました。\nチケットが 1 枚届いています。1 枚で 2 週間、プロ（500 円）のプランを利用できます。チケットに期限はありません。`, { link: { kind: 'go', to: 'invite' }, linkLabel: 'チケットを確認する' }); }
}
const dISO = (d) => `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`;
const dAdd = (iso, n) => { const d = iso ? new Date(`${iso}T00:00:00`) : new Date(); d.setDate(d.getDate() + n); return dISO(d); };
const mdISO = (iso) => md(new Date(`${iso}T00:00:00`));
const billAt = (u) => u.billAt || '2026-12-27';
/* チケットの期間が終わったら元のプランに戻す */
function tkExpire(u) {
  if (!u.tk || u.tk.until >= dISO(new Date())) return;
  u.plan = u.tk.base; u.tk = null; if (u.dc) u.dc.guilds.filter((g) => g.on).slice(PLAN_INFO[u.plan].slots).forEach((g) => { g.on = false; });
}
/* 1 枚使ったときにどうなるか */
function tkHow(u) {
  if (u.tk) return `使うと、プロの期間が 2 週間延びます（今は ${mdISO(u.tk.until)} まで）。`;
  if (u.plan === 'p500') return `プロを利用中のため、使うと次の請求日が 2 週間後ろにずれます（今は ${mdISO(billAt(u))}）。`;
  if (u.plan === 'p300') return '使うと 2 週間プロになり、そのあとスタンダードに戻ります。';
  return '使うと 2 週間プロになり、そのあとフリーに戻ります。';
}
const tkNow = (u) => (u.tk ? `チケットでプロを利用中です（${mdISO(u.tk.until)} まで）。そのあとは${u.tk.base === 'p500' ? 'プロの請求が始まります' : `${PLAN_INFO[u.tk.base].name}に戻ります`}。` : '');
function tkUse(u) {
  u.ticket = Math.max(0, (+u.ticket || 0) - 1);
  if (u.tk) { u.tk.until = dAdd(u.tk.until, TK_DAYS); return `チケットを使いました。プロは ${mdISO(u.tk.until)} までになりました`; }
  if (u.plan === 'p500') { u.billAt = dAdd(billAt(u), TK_DAYS); return `チケットを使いました。次の請求日は ${mdISO(u.billAt)} です`; }
  u.tk = { base: u.plan, until: dAdd('', TK_DAYS) }; u.plan = 'p500';
  return `チケットを使いました。${mdISO(u.tk.until)} までプロを利用できます`;
}
/* 招待で登録した直後に 1 回だけ出す */
function tkOffer() {
  openDlg({ title: 'チケットが 1 枚届きました', ok: '今使う', cancel: 'あとで', body: `<p>${esc(ACCT.invFromName || '運営')}の招待を受けました。</p><p class="small muted">1 枚で 2 週間、プロ（500 円）のプランを利用できます。チケットに期限はありません。あとで使う場合は、設定の「招待」から使えます。</p>`,
    onOk() { const m = tkUse(ACCT); setTimeout(() => { render(); toast(m); }); } });
}
const GUEST = { id: null, name: '', email: '', admin: false, plan: 'free', pw: true, keys: [], ticket: false, theme: { ...DEFAULT_T }, dc: newDC(''), people: [], lib: [] };
let ACCT = GUEST, DC = GUEST.dc, USERS = DB.users, INVITES = DB.invites;
function bindUser() { ACCT = DB.users.find((u) => u.id === S.uid) || GUEST; if (ACCT === GUEST) S.uid = null; else tkExpire(ACCT); DC = ACCT.dc; USERS = DB.users; INVITES = DB.invites; }
bindUser();
const PUB_EXTRA = [
  { id: 'x1', name: '週末まったりガチャ', streamer: 'ねむの', desc: '毎週末の配信で実行しています', members: 86, gachas: [
    { name: '週末ボイス', price: '1 回 100pt', rolls: 1240, ended: false, rates: [[T0('ssr'), 0.03], [T0('sr'), 0.12], [T0('r'), 0.35], [T0('n'), 0.5]] },
    { name: '夏の思い出', price: '1 回 300pt · 11連 3,000pt', rolls: 3388, ended: true, rates: [[T0('ssr'), 0.05], [T0('sr'), 0.25], [T0('r'), 0.7]] }] },
  { id: 'x2', name: '1 周年記念', streamer: 'あまね', desc: 'リアグの抽選をしています', members: 41, gachas: [
    { name: 'リアグガチャ', price: '1 回 500pt · 11連 5,000pt', rolls: 522, ended: false, rates: [[T0('ssr'), 0.05], [T0('sr'), 0.25], [T0('r'), 0.7]] }] },
];
const P = () => S.data.projects.find((p) => p.id === S.pid);
const rkey = (r) => [r.name, r.gid || '', r.mid || ''].join(':');

function memberStats(p, m) {
  const ds = live(p).filter((d) => d.mid === m.id);
  let wins = 0;
  ds.forEach((d) => { const g = G(p, d.gid); d.items.forEach((z) => { const pz = g && prizeOf(g, z); if (pz && !pz.lose) wins++; }); });
  return { rolls: ds.reduce((s, d) => s + d.n, 0), pt: ds.reduce((s, d) => s + d.pt, 0), wins, draws: ds };
}
function projStats(p) {
  return { members: new Set([...live(p).map((d) => d.mid), ...(p.grants || []).map((x) => x.mid)]).size, prizes: p.gachas.reduce((s, g) => s + g.prizes.filter((z) => !z.lose).length, 0), gachas: p.gachas.length, rolls: live(p).reduce((s, d) => s + d.n, 0) };
}
function ownedBefore(p, d) {
  const set = new Set();
  live(p).filter((x) => x.mid === d.mid && x.at < d.at && x.id !== d.id).forEach((x) => x.items.forEach((z) => set.add(`${x.gid}:${z}`)));
  return set;
}


/* ?invite=コード のリンク：アカウント作成にコードを入れて開く（ログイン中なら設定の「招待」に入れる） */
function openInvite(c, asGuest) {
  c = invNorm(c);
  if (S.uid && !asGuest) { S.ivIn = ACCT.invitedBy ? '' : c; go('invite'); if (ACCT.invitedBy) toast('このアカウントはもう招待を受けています'); return; }
  S.su = { step: 'email', email: '', code: '', verified: false, inv: c }; go('signup');
}

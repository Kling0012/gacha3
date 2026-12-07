/* デモデータ（架空）と、このブラウザの localStorage を使うダミーのサーバー */
'use strict';
/* ===== デモデータ（架空） ===== */
/* 等級はイベントごとに自由に設定する。並びの上ほど高い（rank が大きい） */
const RARITY_PRESETS = [{ name: 'LR', color: '#db2777' }, { name: 'UR', color: '#dc2626' }, { name: 'SSR', color: '#d97706' }, { name: 'SR', color: '#7c3aed' }, { name: 'R', color: '#2563eb' }, { name: 'N', color: '#64748b' }];
const reRank = (list) => { list.forEach((t, i) => { t.rank = list.length - 1 - i; }); return list; };
const defTags = () => reRank([{ id: 'ssr', name: 'SSR', color: '#d97706' }, { id: 'sr', name: 'SR', color: '#7c3aed' }, { id: 'r', name: 'R', color: '#2563eb' }, { id: 'n', name: 'N', color: '#64748b' }]);
const TAGS0 = defTags();
const T0 = (id) => TAGS0.find((t) => t.id === id);
let TAGS = TAGS0;
const tagOf = (id) => (id && typeof id === 'object' ? id : TAGS.find((t) => t.id === id) || null);
function useTags(p, fn) { const o = TAGS; TAGS = (p && p.tags) || TAGS0; try { return fn(); } finally { TAGS = o; } }
let uidN = 100;
const uid = (p) => `${p}${Date.now().toString(36).slice(-5)}${++uidN}`;
const tok = () => `${Math.random().toString(36).slice(2, 6)}${Math.random().toString(36).slice(2, 6)}`;

function mulberry32(a) { return function () { a |= 0; a = (a + 0x6d2b79f5) | 0; let t = Math.imul(a ^ (a >>> 15), 1 | a); t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t; return ((t ^ (t >>> 14)) >>> 0) / 4294967296; }; }

const G = (p, gid) => p.gachas.find((g) => g.id === gid);
const M = (p, mid) => p.members.find((m) => m.id === mid);
const prizeOf = (g, zid) => g.prizes.find((z) => z.id === zid);
const rankOf = (g, zid) => { const z = prizeOf(g, zid); return z && z.tag ? tagOf(z.tag)?.rank ?? -1 : -1; };
const live = (p) => p.draws.filter((d) => !d.voided);
const cost = (g, n) => (g.bundle ? Math.floor(n / g.bundle.rolls) * g.bundle.pt + (n % g.bundle.rolls) * g.ptPerRoll : n * g.ptPerRoll);
const priceText = (g) => `1 回 ${num(g.ptPerRoll)}pt${g.bundle ? ` · ${g.bundle.rolls}連 ${num(g.bundle.pt)}pt` : ''}`;
const unitRolls = (g) => (g && g.bundle ? g.bundle.rolls : 10);
const winsOf = (g) => g.prizes.filter((z) => !z.lose).length;

/* 今のサイトにあるガチャのプリセット（ひな形）と同じ中身 */
/* 景品の渡し方。テキストは容量を使わないので数に上限がない */
const PZ_KINDS = [['file', 'ファイル'], ['text', 'テキスト'], ['ship', '発送']];
const pzKind = (z) => (z.text ? 'text' : z.ship ? 'ship' : 'file');
const pzKindSeg = (name, cur) => `<fieldset class="seg pz-kind"><legend class="lbl">渡し方</legend>${PZ_KINDS.map(([v, l]) => `<label><input type="radio" name="${name}" value="${v}" data-in="pz-kind" ${cur === v ? 'checked' : ''}>${l}</label>`).join('')}</fieldset>`;
const TEXT_FREE = 'テキストの景品は容量を使わないので、いくつでも作れます';
/* 中身が URL のテキスト景品は「リンク」として扱う（本体の Receive.vue と同じ） */
const isUrl = (v) => /^https?:\/\/\S+$/i.test(String(v || '').trim());
const hostOf = (v) => { try { return new URL(String(v).trim()).hostname.replace(/^www\./, ''); } catch (e) { return ''; } };
const CLOUD_EX = 'Google ドライブ・Dropbox・OneDrive';
const PZ = (name, tag, rate, extra = {}) => ({ id: uid('z'), name, tag, rate, fileId: null, ...extra });
const LOSE = (rate, msg = '次回の挑戦をお待ちしています') => ({ id: uid('z'), name: 'ハズレ', tag: null, rate, lose: true, msg });
const PRESETS = [
  { id: 'yami', label: '闇ガチャ', price: '1回 10pt', make: () => ({ name: '闇ガチャ', ptPerRoll: 10, bundle: null, pity: { per: { on: false, n: 10, tag: 'sr' }, total: { on: false, n: 50, tag: 'ssr' } },
    prizes: [PZ('限定ボイス', 'ssr', 2), PZ('サイン入り壁紙', 'sr', 8), PZ('おやすみボイス', 'r', 20), LOSE(70)] }) },
  { id: 'digital', label: 'デジタル', price: '300pt・11連 3,000pt', make: () => ({ name: 'デジタルガチャ', ptPerRoll: 300, bundle: { rolls: 11, pt: 3000 }, pity: { per: { on: true, n: 11, tag: 'sr' }, total: { on: false, n: 50, tag: 'ssr' } },
    prizes: [PZ('ボイス「ただいま」', 'ssr', 3), PZ('ロック画面', 'sr', 6), PZ('アイコン', 'sr', 6), PZ('壁紙 A', 'r', 17.5), PZ('壁紙 B', 'r', 17.5), PZ('スタンプ', 'n', 50)] }) },
  { id: 'real', label: 'リアグ', price: '500pt・11連 5,000pt', make: () => ({ name: 'リアグガチャ', ptPerRoll: 500, bundle: { rolls: 11, pt: 5000 }, pity: { per: { on: false, n: 11, tag: 'sr' }, total: { on: true, n: 50, tag: 'ssr' } },
    prizes: [PZ('アクスタ', 'ssr', 5, { ship: true, stock: 3 }), PZ('缶バッジ', 'sr', 25, { ship: true }), PZ('ステッカー', 'r', 70, { ship: true })] }) },
  { id: 'role', label: '役職ガチャ', price: '1回 100pt・肩書きを配布', make: () => ({ name: '役職ガチャ', ptPerRoll: 100, bundle: null, pity: { per: { on: false, n: 10, tag: 'sr' }, total: { on: false, n: 50, tag: 'ssr' } },
    prizes: [PZ('推しの盾', 'ssr', 3, { text: true }), PZ('特攻隊長', 'sr', 12, { text: true }), PZ('深夜組', 'r', 17.5, { text: true }), PZ('初見さん係', 'r', 17.5, { text: true }), PZ('拍手係', 'n', 25, { text: true }), PZ('見守り隊', 'n', 25, { text: true })] }) },
];
const fromPreset = (pid, over = {}) => ({ id: uid('g'), status: 'draft', ...PRESETS.find((x) => x.id === pid).make(), ...over });
const blankGacha = (name) => ({ id: uid('g'), name, status: 'draft', ptPerRoll: 300, bundle: null, pity: { per: { on: false, n: 10, tag: 'sr' }, total: { on: false, n: 50, tag: 'ssr' } }, prizes: [] });
const cloneGacha = (g, name) => ({ ...structuredClone(g), id: uid('g'), name, status: 'draft', prizes: g.prizes.map((z) => ({ ...z, id: uid('z') })) });

/* 受け取りページのデザイン（今のサイトの「デザイン」画面と同じ項目） */
const FONTS = [
  { id: 'system', label: '標準', stack: 'var(--font-sans)' },
  { id: 'rounded', label: '丸ゴシック', stack: '"M PLUS Rounded 1c", "Hiragino Maru Gothic ProN", "Arial Rounded MT Bold", var(--font-sans)' },
  { id: 'serif', label: '明朝', stack: '"Hiragino Mincho ProN", "Yu Mincho", "Noto Serif JP", serif' },
  { id: 'mincho', label: 'クラシック', stack: 'Georgia, "Hiragino Mincho ProN", "Yu Mincho", serif' },
];
const PATTERNS = [{ id: 'none', label: 'なし' }, { id: 'dots', label: 'ドット' }, { id: 'stripe', label: 'ストライプ' }, { id: 'gradient', label: 'グラデーション' }];
const COLORS = [{ k: 'accent', label: 'アクセント' }, { k: 'background', label: '背景' }, { k: 'card', label: 'カード' }, { k: 'text', label: '文字' }];
const DEFAULT_T = { accent: '#e11d48', background: '#fafafa', card: '#ffffff', text: '#18181b', font: 'system', preset: 'none' };
function onColor(hex) { const c = [1, 3, 5].map((i) => parseInt(hex.slice(i, i + 2), 16) / 255).map((v) => (v <= 0.03928 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4)); return 0.2126 * c[0] + 0.7152 * c[1] + 0.0722 * c[2] > 0.179 ? '#111111' : '#ffffff'; }
function mix(a, b, w) { const h = (x, i) => parseInt(x.slice(i, i + 2), 16); return '#' + [1, 3, 5].map((i) => Math.round(h(a, i) * w + h(b, i) * (1 - w)).toString(16).padStart(2, '0')).join(''); }
function themeStyle(t) {
  if (!t) return '';
  const out = [];
  const custom = COLORS.some((c) => t[c.k] !== DEFAULT_T[c.k]);
  if (custom) {
    out.push(`--color-primary:${t.accent}`, `--color-primary-hover:${t.accent}`, `--color-on-primary:${onColor(t.accent)}`, `--color-primary-text:${mix(t.accent, t.text, 0.8)}`, `--color-primary-soft:${mix(t.accent, t.card, 0.1)}`,
      `--color-background:${t.background}`, `--color-card:${t.card}`, `--color-foreground:${t.text}`, `--color-muted:${mix(t.text, t.card, 0.06)}`, `--color-muted-foreground:${mix(t.text, t.card, 0.7)}`, `--color-border:${mix(t.text, t.card, 0.14)}`, `--color-input:${mix(t.text, t.card, 0.45)}`, 'color:var(--color-foreground)');
  }
  const f = FONTS.find((x) => x.id === t.font);
  if (f && f.id !== 'system') out.push(`font-family:${f.stack}`);
  const a = t.accent;
  const bg = t.preset === 'dots' ? `radial-gradient(${a}22 1.5px, transparent 1.6px) 0 0 / 18px 18px` : t.preset === 'stripe' ? `repeating-linear-gradient(135deg, ${a}14 0 12px, transparent 12px 24px)` : t.preset === 'gradient' ? `linear-gradient(160deg, ${a}26, transparent 60%)` : '';
  out.push(`background:${bg ? `${bg}, ` : ''}var(--color-background)`);
  return out.join(';');
}
const linkOf = (m) => `https://gacha-dev.klinglab.app/dl/${m.token}`;
const fileOf = (p, fid) => p.files.find((f) => f.id === fid);

function rollItems(p, g, mid, n, rnd = Math.random) {
  const pool = g.prizes.filter((z) => z.rate > 0);
  const pick = (list) => { const t = list.reduce((s, z) => s + z.rate, 0); let x = rnd() * t; for (const z of list) { x -= z.rate; if (x < 0) return z.id; } return list[list.length - 1].id; };
  const items = [];
  for (let i = 0; i < n; i++) items.push(pick(pool));
  const pity = [];
  const per = g.pity.per;
  if (per.on && n >= per.n && tagOf(per.tag)) {
    const min = tagOf(per.tag).rank;
    const cands = pool.filter((z) => z.tag && (tagOf(z.tag)?.rank ?? -1) >= min);
    for (let b = 0; b < Math.floor(n / per.n) && cands.length; b++) {
      const s = b * per.n, e = s + per.n;
      if (!items.slice(s, e).some((id) => rankOf(g, id) >= min)) { items[e - 1] = pick(cands); pity.push(e - 1); }
    }
  }
  const tot = g.pity.total;
  if (tot.on && tagOf(tot.tag)) {
    const tr = tagOf(tot.tag).rank;
    const prev = live(p).filter((d) => d.gid === g.id && d.mid === mid);
    const prior = prev.reduce((s, d) => s + d.n, 0);
    const had = prev.some((d) => d.items.some((id) => rankOf(g, id) >= tr));
    const at = tot.n - prior - 1;
    const cands = pool.filter((z) => z.tag && (tagOf(z.tag)?.rank ?? -1) >= tr);
    if (!had && at >= 0 && at < n && cands.length && !items.slice(0, at + 1).some((id) => rankOf(g, id) >= tr)) { items[at] = pick(cands); if (!pity.includes(at)) pity.push(at); }
  }
  return { items, pity };
}

function seed() {
  const files = [
    { id: 'f1', name: 'ボイス_ただいま.m4a', kind: 'audio', size: 1.8e6 },
    { id: 'f2', name: 'ロック画面.png', kind: 'image', size: 2.2e6 },
    { id: 'f3', name: 'アイコン.png', kind: 'image', size: 0.5e6 },
    { id: 'f4', name: '壁紙A.png', kind: 'image', size: 3.1e6 },
    { id: 'f5', name: '壁紙B.png', kind: 'image', size: 3.0e6 },
    { id: 'f6', name: 'スタンプ.png', kind: 'image', size: 0.4e6 },
    { id: 'f7', name: '没ラフ.png', kind: 'image', size: 1.1e6 },
  ];
  const g1 = fromPreset('digital', { id: 'g1', status: 'open' });
  g1.prizes.forEach((z, i) => { z.fileId = `f${i + 1}`; });
  const g2 = fromPreset('real', { id: 'g2' });
  const names = ['しろくま', 'あおい', 'ねこまる', 'ゆずぽん', 'みかん箱', '初見さん'];
  const members = names.map((n, i) => ({ id: `m${i + 1}`, name: n, link: true, token: `k${(i + 3) * 7919}` }));
  const theme = { ...DEFAULT_T, preset: 'dots' };
  const p1 = { id: 'p1', name: '11月 誕生日配信', streamer: 'ことり', theme, tags: defTags(), discord: null, shared: true, members, gachas: [g1, g2], files, draws: [] };
  const rnd = mulberry32(11);
  const plan = [['m1', 11], ['m2', 11], ['m3', 1], ['m4', 33], ['m1', 11], ['m5', 11], ['m2', 1], ['m6', 11], ['m3', 11]];
  const t = new Date(); t.setHours(20, 4, 0, 0);
  plan.forEach(([mid, n], i) => {
    const r = rollItems(p1, g1, mid, n, rnd);
    p1.draws.push({ id: `d${i + 1}`, gid: 'g1', mid, n, items: r.items, pity: r.pity, pt: cost(g1, n), at: new Date(t.getTime() + i * 7 * 60000), voided: false });
  });
  const p2 = { id: 'p2', name: '定期ガチャ 冬', streamer: 'ことり', theme, tags: defTags(), discord: null, shared: false, members: [], gachas: [], files: [], draws: [], grants: [] };
  const memos = ['スパチャ', 'メンバーシップ特典', 'ギフト', '初見さん特典'];
  p1.grants = members.map((m, i) => { const used = p1.draws.filter((d) => d.mid === m.id).reduce((a, d) => a + d.pt, 0); return { id: `pg${i + 1}`, mid: m.id, pt: Math.ceil((used + 500) / 1000) * 1000, memo: memos[i % memos.length], at: new Date(p1.draws[0].at.getTime() - (40 - i * 4) * 60000) }; });
  const g3 = fromPreset('role', { id: 'g3' });
  const p3 = { id: 'p3', name: g3.name, streamer: 'ことり', solo: true, theme, tags: defTags(), discord: null, shared: false, members: [], gachas: [g3], files: [], draws: [], grants: [] };
  return { projects: [p1, p2, p3] };
}

/* ===== ダミーのサーバー（このブラウザの localStorage に保存） ===== */
const LS = 'gachabox-demo-v1';
const DEMO_PW = 'gacha1234';
let RESETTING = false;
const BLOBS = new Map();
const code6 = () => String(Math.floor(100000 + Math.random() * 900000));
const okMail = (v) => /^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(v);
const badMail = 'メールアドレスの形が正しくありません（例: name@example.com）';
function newDC(name) {
  return { on: false, user: '', guilds: [
    { id: 'dg1', name: `${name || 'わたし'}の部屋`, on: true, cat: 'gift', cats: [{ id: 'gift', name: '特典' }, { id: 'talk', name: '雑談' }] },
    { id: 'dg2', name: 'ゲーム友達', on: false, cat: 'none', cats: [{ id: 'play', name: 'あそび' }] },
    { id: 'dg3', name: '配信の裏方', on: false, cat: 'none', cats: [], noPerm: true },
  ] };
}
function mkUser(o) {
  const d = new Date();
  return { id: uid('u'), pass: DEMO_PW, admin: false, on: true, plan: 'free', pw: true, keys: [], ticket: false, theme: { ...DEFAULT_T }, dc: newDC(o.name), people: [], lib: [], proj0: 0, bytes0: 0, at: `${d.getFullYear()}/${pad(d.getMonth() + 1)}/${pad(d.getDate())}`, ...o };
}
function seedDB(empty) {
  const data = empty ? { projects: [] } : seed();
  const kotori = mkUser({ id: 'u1', name: 'ことり', email: 'streamer@example.com', admin: true, at: '2026/09/14', ticket: empty ? 0 : 1, keys: empty ? [] : [{ id: 'k1', name: 'iPhone（Face ID）', at: '2026/10/02' }] });
  kotori.dc.user = 'kotori_ch'; kotori.dc.guilds[0].name = 'ことりの部屋';
  if (data.projects[0]) kotori.theme = data.projects[0].theme;
  data.projects.forEach((p) => { p.owner = 'u1'; p.theme = kotori.theme; });
  const users = empty ? [kotori] : [kotori,
    mkUser({ id: 'u2', name: 'あおい', email: 'aoi@example.com', proj0: 1, bytes0: 40.2e6, at: '2026/11/20', invitedBy: 'u1', invCode: 'K7Q2HN4W', invFromName: 'ことり さん', ticket: 1 }),
    mkUser({ id: 'u3', name: 'みかん箱', email: 'mikan@example.com', proj0: 3, bytes0: 88.4e6, at: '2026/10/08' }),
    mkUser({ id: 'u4', name: 'ねむの', email: 'nemuno@example.com', proj0: 1, bytes0: 61.7e6, at: '2026/10/30' }),
    mkUser({ id: 'u5', name: 'しろくま', email: 'kuma@example.com', on: false, at: '2026/11/02' })];
  const invites = empty ? [] : [{ code: 'K7Q2HN4W', by: 'u1', own: true, at: '11/14', to: '', uses: [{ uid: 'u2', name: 'あおい', at: '11/20' }] }, { code: 'M4TPX8RA', by: null, at: '11/24', to: '', uses: [] }];
  return { v: 1, data, users, invites, invGone: [], mails: [], meLinks: empty ? [] : [{ pid: 'p1', mid: 'm1' }], tags: null, dcSent: 0, uid: null, lastUid: 'u1', route: null, pid: data.projects[0]?.id || null };
}
function loadDB() {
  try {
    const raw = localStorage.getItem(LS); if (!raw) return null;
    const d = JSON.parse(raw); if (!d || d.v !== 1) return null;
    const dt = (x) => { if (x && typeof x.at === 'string' && /^\d{4}-\d\d-\d\dT/.test(x.at)) x.at = new Date(x.at); };
    d.data.projects.forEach((p) => { p.draws.forEach(dt); p.grants = p.grants || []; p.grants.forEach(dt); const u = d.users.find((x) => x.id === p.owner); if (u) p.theme = u.theme;
      if (!p.tags) { p.tags = defTags(); if (d.tags) p.tags.forEach((t, i) => { if (d.tags[i]) t.name = d.tags[i]; }); } p.tags.forEach((t, i) => { if (!t.color) t.color = TAGS0[i]?.color || '#64748b'; }); reRank(p.tags); });
    d.mails.forEach(dt);
    /* 旧形式の招待（GBX-XXXX・used）を 8 文字・uses に直す */
    d.invites = (d.invites || []).map((x) => (x.uses ? x : { code: String(x.code).replace(/[^a-z0-9]/gi, '').toUpperCase().padEnd(8, '7').slice(0, 8), by: x.by || null, at: x.at, to: x.to || '', uses: x.used ? [{ name: x.used }] : [] }));
    d.invGone = d.invGone || [];
    return d;
  } catch (e) { return null; }
}
let DB = loadDB() || seedDB(false);
/* 参加者とファイルはアカウントで 1 つ。どのイベントも同じ名簿・同じファイル置き場を表示 */
function linkShared(d) {
  d.users.forEach((u) => {
    const people = u.people || []; const lib = u.lib || [];
    d.data.projects.filter((p) => p.owner === u.id).forEach((p) => {
      const map = {};
      (p.members || []).forEach((m) => {
        let x = people.find((y) => y.id === m.id) || people.find((y) => y.name === m.name);
        if (!x) { x = m; people.push(x); }
        map[m.id] = x.id;
      });
      p.draws.forEach((x) => { if (map[x.mid]) x.mid = map[x.mid]; });
      (p.grants || []).forEach((x) => { if (map[x.mid]) x.mid = map[x.mid]; });
      (d.meLinks || []).forEach((x) => { if (x.pid === p.id && map[x.mid]) x.mid = map[x.mid]; });
      (p.files || []).forEach((f) => { if (!lib.some((y) => y.id === f.id)) lib.push(f); });
      p.members = people; p.files = lib;
    });
    u.people = people; u.lib = lib;
  });
}
linkShared(DB);
function saveDB() {
  if (RESETTING) return;
  try { DB.meLinks = S.meLinks; DB.tags = null; DB.uid = S.uid; DB.pid = S.pid; DB.route = ['discord-cb', 'short'].includes(S.route.name) ? null : S.route; localStorage.setItem(LS, JSON.stringify(DB)); } catch (e) { /* 保存できなくても動かす */ }
}
const mine = () => S.data.projects.filter((p) => p.owner === S.uid);
/* 単体のガチャは、ガチャ 1 つだけを持つ「solo」の入れ物として保存する。イベント一覧には出さない */
const projs = () => mine().filter((p) => !p.solo);
/* 最後に使った時刻（開いた・回した）。無ければ最後の抽選、作成した時刻 */
const pUsed = (p) => p.used || p.draws.reduce((a, d) => Math.max(a, d.at || 0), 0) || p.created || 0;
/* ピン留めを先に、あとは最近使った順 */
const evOrder = (list) => [...list].sort((a, b) => (b.pin ? 1 : 0) - (a.pin ? 1 : 0) || pUsed(b) - pUsed(a));
const solos = () => mine().filter((p) => p.solo);
const pName = (p) => (p.solo ? `単体 · ${p.name}` : p.name);
const pShort = (p) => (p.solo ? '単体' : p.name);
function soloOf(g, tags) { return { id: uid('p'), name: g.name, streamer: ACCT.name, solo: true, owner: S.uid, theme: ACCT.theme, tags: tags || defTags(), discord: null, shared: false, members: ACCT.people, gachas: [g], files: ACCT.lib, draws: [], grants: [] }; }
const usedBytes = () => (ACCT.lib || []).reduce((b, f) => b + f.size, 0);
const uProj = (u) => S.data.projects.filter((p) => p.owner === u.id && !p.solo).length + (u.proj0 || 0);
const uBytes = (u) => (u.lib || []).reduce((b, f) => b + f.size, 0) + (u.bytes0 || 0);
function sendMail(to, subject, body, extra = {}) {
  DB.mails.push({ id: uid('ml'), to, subject, body, at: new Date(), read: false, ...extra });
  renderDock();
  setTimeout(() => toast(`${to} にメールが届きました。ページ下の「受信箱」で確認できます`), 350);
}

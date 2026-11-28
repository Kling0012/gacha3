/* 画面の移動と、入力欄などの部品 */
'use strict';
/* ===== 移動 ===== */
const TITLES = { top: 'ガチャボックス', login: 'ログイン', projects: 'イベント', dash: 'ダッシュボード', gachas: 'ガチャ', gacha: 'ガチャの中身', run: 'ガチャ実行', members: '参加者', member: '参加者', history: '履歴', files: 'ファイル', settings: '設定', receive: '受け取りページ',
  signup: 'アカウント作成', 'signup-terms': 'アカウント作成', forgot: 'パスワードを忘れた', reset: 'パスワードの再設定', invite: '招待',
  guide: '使い方', terms: '利用規約', privacy: 'プライバシーポリシー', explore: '公開中のイベント', pubproj: '公開イベント', me: '自分の景品',
  watch: 'ウォッチパーティー', 'receive-all': '受け取り', join: 'アカウントでまとめる', short: '受け取り', screens: '画面一覧',
  acct: 'アカウント', security: 'ログインと安全', plan: 'プラン', design: '受け取りページのデザイン', discord: 'Discord 連携', 'discord-cb': 'Discord 連携',
  'admin-users': 'ユーザー', 'admin-invites': '招待', 'admin-discord': 'Discord の管理', tags: '等級', lib: 'ガチャ（すべて）' };
function go(name, params = {}, opts = {}) {
  S.scrollMem[rkey(S.route)] = window.scrollY;
  if (name === 'member') { limReset('mp', 'md', 'mpt'); if (params.mid !== S.route.mid) { S.mTab = 'sum'; S.mP = 'all'; S.mG = 'all'; S.mV = 'all'; S.mdD = 'all'; dfClear('md'); S.mptP = 'all'; S.mptD = 'all'; } if (params.tab) S.mTab = params.tab; }
  /* pt の記録は履歴の「pt」に置く（全体の数字はここで見る） */
  if (name === 'ptlog') { S.histK = 'pt'; S.ptP = P() && P().owner === S.uid ? S.pid : 'all'; name = 'history'; params = {}; }
  const next = { name, ...params };
  if (name === 'history' && !HUB.includes(S.route.name) && P() && P().owner === S.uid) { S.histP = S.pid; S.histG = 'all'; S.histM = 'all'; S.histV = 'all'; dfClear('hist'); }
  if (name === 'run') {
    const p = P();
    const open = p.gachas.filter((g) => g.status === 'open');
    const want = params.gid && open.some((g) => g.id === params.gid) ? params.gid : (open.some((g) => g.id === S.run.gid) ? S.run.gid : open[0]?.id || null);
    if (want !== S.run.gid) S.result = null;
    S.run.gid = want;
  }
  const cp = P(); if (cp && cp.owner === S.uid && NAV.some(([k]) => k === navOf(name))) cp.used = Date.now();
  S.route = next;
  render({ focus: true, y: opts.restore ? S.scrollMem[rkey(next)] || 0 : 0 });
}

/* ===== 部品 ===== */
const rar = (tagId) => { const t = tagOf(tagId); return t ? `<span class="rar" style="--tc: ${esc(t.color || '#64748b')}">${esc(t.name)}</span>` : '<span class="rar rar-lose">ハズレ</span>'; };
const rarZ = (z) => (z && !z.lose && !tagOf(z.tag) ? '<span class="rar rar-none">等級なし</span>' : rar(z && !z.lose ? z.tag : null));
const backBtn = (to, label, attrs = '') => `<button type="button" class="btn quiet back" data-act="go" data-to="${to}" data-restore="1" ${attrs} data-fk="back">${icon('chevL', 'sm')}${esc(label)}</button>`;
const statusTag = (g) => (g.status === 'open' ? '<span class="tag ok"><span class="dot"></span>有効</span>' : '<span class="tag">無効</span>');
const kindIcon = (k) => (k === 'audio' ? 'music' : k === 'image' ? 'image' : k === 'video' ? 'play' : 'file');
const fKind = (f) => (['image', 'video', 'audio'].includes(f.kind) ? f.kind : 'file');
const KIND_L = { image: '画像', video: '動画', audio: '音声', file: 'その他' };
function field({ id, label, type = 'text', value = '', req = false, attrs = '', hint = '', after = '' }) {
  const inp = `<input id="${id}" type="${type}" value="${esc(value)}" aria-describedby="${id}-e${hint ? ` ${id}-h` : ''}" ${attrs}>`;
  return `<div class="fld"><label for="${id}">${esc(label)}${req ? '<span class="req">必須</span>' : ''}</label>${hint ? `<p class="hint" id="${id}-h">${esc(hint)}</p>` : ''}${after ? `<div class="inp-row">${inp}${after}</div>` : inp}<p id="${id}-e" class="ferr" hidden></p></div>`;
}
function setErr(id, msg) {
  const e = document.getElementById(`${id}-e`), i = document.getElementById(id);
  if (!e || !i) return;
  if (msg) { e.innerHTML = `${icon('alert', 'sm')}<span>${esc(msg)}</span>`; e.hidden = false; i.setAttribute('aria-invalid', 'true'); }
  else { e.hidden = true; e.textContent = ''; i.removeAttribute('aria-invalid'); }
}

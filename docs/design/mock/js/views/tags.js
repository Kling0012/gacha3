/* 等級・pt の記録・画面一覧（デモの案内） */
'use strict';
/* ===== 等級・pt の記録（イベントの中） ===== */
function tagUse(p, id) { return p.gachas.reduce((a, g) => a + g.prizes.filter((z) => z.tag === id).length, 0); }
function adoptTags(p, g, src) {
  const added = []; const map = {};
  const look = (id) => {
    if (!id) return null; if (id in map) return map[id];
    const st = src.find((t) => t.id === id); if (!st) return (map[id] = null);
    let t = p.tags.find((x) => x.name === st.name);
    if (!t) { t = { id: uid('t'), name: st.name, color: st.color }; const at = p.tags.findIndex((x) => (src.find((y) => y.name === x.name)?.rank ?? -1) < st.rank); if (at < 0) p.tags.push(t); else p.tags.splice(at, 0, t); added.push(st.name); }
    return (map[id] = t.id);
  };
  g.prizes.forEach((z) => { z.tag = z.lose ? null : look(z.tag); });
  ['per', 'total'].forEach((k) => { const r = g.pity[k]; const v = look(r.tag); r.tag = v || p.tags[0]?.id || null; if (!r.tag) r.on = false; });
  reRank(p.tags);
  return added;
}
function viewTags(p) {
  const left = RARITY_PRESETS.filter((r) => !p.tags.some((t) => t.name === r.name));
  const last = p.tags.length - 1;
  return `<div class="ph"><div class="ph-t">${p.solo ? backBtn('gacha', 'ガチャの中身', `data-gid="${p.gachas[0]?.id}"`) : ''}<h1 tabindex="-1">等級</h1><p class="muted">景品につける等級を、${p.solo ? 'このガチャで' : 'このイベントで'}自由に設定できます。上にあるほど高い等級です。</p></div></div>
  <div class="stack-lg">
    <section class="card" aria-labelledby="tg-h"><div class="card-h"><h2 id="tg-h">等級の一覧</h2><span class="small muted num">${p.tags.length} 件 · 上ほど高い</span></div>
      ${p.tags.length ? `<ul class="rows">${p.tags.map((t, i) => `<li class="tag-row">
        <input type="color" class="tag-color" value="${esc(t.color)}" data-in="tag-color" data-id="${t.id}" data-fk="tc-${t.id}" aria-label="${esc(t.name)} の色">
        <input class="inp tag-in od-fill" value="${esc(t.name)}" maxlength="20" autocomplete="off" data-in="tag-name" data-id="${t.id}" data-fk="tn-${t.id}" aria-label="等級の名前（${esc(t.name)}）">
        <span class="tag-meta small muted num">${rar(t.id)}<span class="hide-sm">景品 ${tagUse(p, t.id)} 件</span></span>
        <span class="tag-btns">
          <button type="button" class="btn icon quiet" data-act="tag-move" data-id="${t.id}" data-d="-1" data-fk="tu-${t.id}" ${i === 0 ? 'disabled' : ''} aria-label="${esc(t.name)} を上へ">${icon('chevU')}</button>
          <button type="button" class="btn icon quiet" data-act="tag-move" data-id="${t.id}" data-d="1" data-fk="td-${t.id}" ${i === last ? 'disabled' : ''} aria-label="${esc(t.name)} を下へ">${icon('chevD')}</button>
          <button type="button" class="btn icon quiet" data-act="tag-del" data-id="${t.id}" data-fk="tx-${t.id}" aria-label="${esc(t.name)} を削除">${icon('trash')}</button>
        </span></li>`).join('')}</ul>`
        : `<div class="empty">${icon('tag')}<p class="row-title">等級がありません</p><p class="muted small">下から追加してください。等級がなくても、景品は「等級なし」として実行できます。</p></div>`}
      <ul class="rows"><li class="tag-row fixed">${rar(null)}<span class="row-main"><span class="row-title">ハズレ</span><span class="row-sub">いつでも使える固定の枠です。受け取りページには表示されません</span></span></li></ul>
    </section>
    <section class="card" aria-labelledby="ta-h"><div class="card-h"><h2 id="ta-h">等級を追加</h2></div>
      <div class="card-b stack-md">
        <div class="fld"><label for="ta-pre">追加する等級</label><select id="ta-pre" class="sel" data-in="ta-pre">${left.map((r) => `<option value="${r.name}">${r.name}</option>`).join('')}<option value="" ${left.length ? '' : 'selected'}>手動で設定</option></select></div>
        <div class="od-row-top ta-custom" style="flex-wrap: wrap" ${left.length ? 'hidden' : ''}>
          <div class="od-fill" style="flex-basis: 200px">${field({ id: 'ta-name', label: '名前', attrs: 'maxlength="20" autocomplete="off" placeholder="例: 神引き" data-enter="tag-add"' })}</div>
          <div class="fld"><label for="ta-color">色</label><input id="ta-color" type="color" class="tag-color" value="#64748b"></div>
        </div>
        <button type="button" class="btn primary" style="align-self: flex-start" data-act="tag-add" data-fk="tag-add">${icon('plus', 'sm')}等級を追加</button>
        <p class="hint">追加した等級は、最上部に並びます。並びは一覧の矢印で変更できます。</p>
      </div>
    </section>
    <p class="hint">並びは、天井の「〇〇以上」と、受け取りページで景品を並べる順に使われます。</p>
  </div>`;
}
function ptEntries(p) {
  const gr = (p.grants || []).map((x) => ({ at: x.at, mid: x.mid, pt: x.pt, title: x.memo || 'pt を付与', add: true }));
  const us = live(p).map((d) => ({ at: d.at, mid: d.mid, pt: -d.pt, title: `${G(p, d.gid)?.name || ''} · ${d.n}連`, add: false }));
  return [...gr, ...us].sort((a, b) => b.at - a.at);
}

/* ===== 画面一覧（デモの案内） ===== */
const SCREENS = [
  ['紹介・案内', [['top', 'トップ'], ['guide', '使い方'], ['terms', '利用規約'], ['privacy', 'プライバシーポリシー'], ['explore', '公開中のイベント'], ['pubproj', '公開イベント', 'data-id="p1"']]],
  ['アカウント作成・ログイン', [['login', 'ログイン'], ['signup', 'アカウント作成（メールアドレス・確認コード）'], ['signup-terms', 'アカウント作成（ユーザー名・同意）'], ['forgot', 'パスワードを忘れた'], ['reset', 'パスワードの再設定'], ['@open-invite', '招待リンクを開いた場合']]],
  ['配信者（全体）', [['lib', 'ガチャ（すべて）'], ['projects', 'イベント一覧'], ['members', '参加者'], ['member', '参加者の詳細', 'data-mid="m1"'], ['files', 'ファイル'], ['history', '履歴']]],
  ['配信者（イベント）', [['dash', 'ダッシュボード'], ['gachas', 'ガチャ一覧'], ['gacha', 'ガチャの中身', 'data-gid="g1"'], ['tags', '等級'], ['run', 'ガチャ実行'], ['settings', 'イベントの設定']]],
  ['アカウントの設定', [['acct', 'アカウント'], ['security', 'ログインと安全'], ['plan', 'プラン'], ['invite', '招待とチケット'], ['design', '受け取りページのデザイン'], ['discord', 'Discord 連携']]],
  ['参加者・視聴者', [['@open-receive', '受け取りページ', 'data-mid="m1"'], ['@open-receive-all', '受け取り（すべてのイベント）', 'data-mid="m1"'], ['@open-short', '短縮リンクを開いた場合', 'data-mid="m1"'], ['me', '自分の景品'], ['@open-watch', 'ウォッチパーティー']]],
  ['運営', [['admin-users', 'ユーザー'], ['admin-invites', '招待の管理'], ['admin-discord', 'Discord の管理']]],
];
function viewScreens() {
  return pubShell(`<div class="ph"><div class="ph-t"><h1 tabindex="-1">画面一覧</h1><p class="muted">押すとその画面に移ります。</p></div></div>
    <div class="screens">${SCREENS.map(([h, list], i) => `<section class="card" aria-labelledby="sc-${i}"><div class="card-h"><h2 id="sc-${i}">${h}</h2><span class="small muted num">${list.length}</span></div>
      <ul class="rows">${list.map(([to, l, at]) => `<li class="row-btn"><button type="button" class="row-link" ${to[0] === '@' ? `data-act="${to.slice(1)}"` : `data-act="go" data-to="${to}"`} ${at || ''}><span class="row-main"><span class="row-title">${l}</span></span>${icon('chevR', 'sm')}</button></li>`).join('')}</ul></section>`).join('')}</div>`);
}

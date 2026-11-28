/* 受け取りリンクの取り込み・受け取りページ・公開ページの枠 */
'use strict';
/* ===== 受け取りリンクの取り込み（見ている人で振り分ける） ===== */
const PV_AS = [['owner', '配信者（自分）'], ['guest', 'ログインなしの参加者'], ['member', 'アカウントがある参加者']];
const isPv = () => !!S.recvFrom && S.recvFrom.name !== 'me';
/* 誰が見ているか：owner＝リンクを発行した配信者 / guest＝ログインなし / member＝他のアカウント */
/* 配信者が参加者向けの受け取りページを確認している間は保存できない（自分のイベントのページも同じ） */
const rcvLock = (pp) => isPv() || (!!S.uid && !!pp && pp.owner === S.uid);
const rcvWho = (p) => (isPv() ? S.pvAs || 'owner' : !S.uid ? 'guest' : p && p.owner === S.uid ? 'owner' : 'member');
function rcvBar() {
  if (!isPv()) return boxBar();
  return `<div class="pv-bar" role="note">${icon('eye', 'sm')}<span class="small pv-t">参加者の表示（プレビュー）</span>
    <span class="pv-as" role="group" aria-label="表示するユーザー">${PV_AS.map(([k, l]) => `<button type="button" class="btn sm" data-act="pv-as" data-k="${k}" data-fk="pva-${k}" aria-pressed="${(S.pvAs || 'owner') === k}">${l}</button>`).join('')}</span>
    <span class="od-fill"></span><button type="button" class="btn sm" data-act="receive-close" data-fk="rcv-close">配信者の画面に戻る</button></div>`;
}
function claimLink(p, m) {
  if (!S.meLinks.some((x) => x.pid === p.id && x.mid === m.id)) S.meLinks.push({ pid: p.id, mid: m.id });
  m.claim = { at: Date.now() }; S.meHi = `${p.id}:${m.id}`; try { saveDB(); } catch (e) { /* デモ */ }
}
/* アカウント作成への案内（ログインしていない人） */
function viewJoin() {
  const p = P(); const m = M(p, S.route.mid); if (!m) return viewReceive();
  const n = prizeGroups(p, m.id).reduce((a, y) => a + y.list.length, 0);
  const F = [
    ['gift', '配信者・イベントをまたいでまとめる', '当たった景品が「配信者ごと → イベントごと → ガチャごと」に並びます。名前で検索することもできます。'],
    ['palette', '配信者のデザインのまま', '各イベントの受け取りページは、配信者が設定した色・フォント・背景のまま開けます。'],
    ['user', 'どの端末からでも同じ一覧', 'スマホでも PC でも、ログインすれば同じ一覧が確認できます。リンクを改めて探す必要はありません。'],
    ['clock', '新しく当たると自動で増える', '取り込んだ配信者のイベントで当たった景品は、一覧に自動で追加されます。'],
    ['download', '一括保存', 'イベントをまたいで、ファイルの景品を一度に保存できます。'],
    ['shield', 'リンクをあなた専用に', '取り込んだリンクはあなたのアカウント専用になります。リンクが他の人に渡っても、中身は確認できません。'],
  ];
  /* 受け取りページと同じ部品で作る：左＝戻る・概要・作成・広告、右＝見出し・ボックスでの見え方・利点 */
  const gs = prizeGroups(p, m.id); const rows = gs.flatMap((y) => y.list.map((e) => ({ g: y.g, e }))); const shown = rows.slice(0, 4);
  const preview = `<section class="card join-pv" aria-labelledby="jpv-h"><div class="card-h"><h2 id="jpv-h">${icon('box', 'sm')}ボックスでの見え方</h2><span class="tag">見本</span></div>
    <div class="join-pv-path small"><span class="row-title od-truncate">${esc(p.streamer)}</span>${icon('chevR', 'sm')}<span class="od-truncate">${esc(p.name)}</span></div>
    ${shown.length ? `<ul class="rows">${shown.map(({ g, e }) => { const f = e.z.fileId && fileOf(p, e.z.fileId); return `<li>${rarZ(e.z)}<span class="kind" aria-hidden="true">${icon(e.z.text ? (isUrl(e.z.body) ? 'link' : 'copy') : e.z.ship ? 'gift' : kindIcon(f ? f.kind : 'file'), 'sm')}</span><span class="row-main"><span class="row-title od-truncate">${esc(e.z.name)}</span><span class="row-sub od-truncate">${esc(g.name)}${e.n > 1 ? ` · ${e.n} 回当たり` : ''}</span></span></li>`; }).join('')}</ul>` : '<p class="small muted card-b">景品が当たると、ここに並びます。</p>'}
    <p class="small muted join-pv-f">${rows.length > shown.length ? `他 ${num(rows.length - shown.length)} 件。` : ''}他の配信者・イベントで当たった景品も、同じ一覧に並びます。</p></section>`;
  const cta = (sfx) => `<button type="button" class="btn primary big block" data-act="join-go" data-to="signup" data-fk="join-su${sfx}">${icon('plus', 'sm')}アカウントを作成（無料）</button><button type="button" class="btn big block" data-act="join-go" data-to="login" data-fk="join-li${sfx}">ログインして取り込む</button>`;
  return `<div class="rcv" style="${themeStyle(p.theme)}">${rcvBar()}
  <main id="main" tabindex="-1" class="rcv-main rcv-2 join-main">
    <div class="rcv-side${hasAd(p) ? ' has-ad' : ''}">
      <button type="button" class="linkish join-back" data-act="join-back" data-fk="join-back">${icon('chevL', 'sm')}受け取りページに戻る</button>
      <header class="card rcv-head">
        <p class="small muted od-truncate">${esc(p.name)}</p>
        <p class="join-st od-truncate">${esc(p.streamer)}</p>
        <div class="rcv-sum">
          <div class="od-stat"><span class="small muted">受け取る人</span><strong class="od-truncate">${esc(m.name)} さん</strong></div>
          <div class="od-stat"><span class="small muted">取り込む景品</span><strong class="num od-nowrap">${num(rows.length)} 件</strong></div>
        </div>
      </header>
      <div class="card card-b join-cta show-lg">${cta('-s')}<p class="xs muted">アカウントは無料です。取り込まなくても、このリンクはこれまでどおり使えます。</p></div>
      ${adSlot(p, 'rect')}
    </div>
    <div class="rcv-content">
      <header class="card card-b join-hero">
        <p class="kicker">ボックス · 無料</p>
        <h1 tabindex="-1">アカウントを作成すると、他のイベントの景品も一覧で確認できます</h1>
        <p class="muted">今見ている ${esc(m.name)} さんの景品 <strong class="num">${num(rows.length)} 件</strong> も、そのまま取り込まれます。</p>
      </header>
      ${preview}
      <section class="card" aria-labelledby="jf-h"><div class="card-h"><h2 id="jf-h">アカウントでできること</h2></div>
        <ul class="rows join-feats">${F.map(([ic, t, b]) => `<li><span class="join-ic" aria-hidden="true">${icon(ic, 'sm')}</span><span class="row-main"><span class="row-title">${t}</span><span class="row-sub">${b}</span></span></li>`).join('')}</ul></section>
      <p class="small muted join-note">取り込まなくても、このリンクはこれまでどおり使えます。リンクに期限はありません。</p>
      ${adSlot(p, 'banner')}
    </div>
  </main>
  <div class="rcv-bar hide-lg"><div class="rcv-bar-in join-bar">${cta('')}</div></div></div>`;
}
/* 取り込み済みのリンクを、ログインしていない人が開いた場合 */
function claimedHTML(p, m) {
  return `<div class="rcv" style="${themeStyle(p.theme)}">${rcvBar()}<main id="main" tabindex="-1" class="rcv-main"><div class="card empty claim-lock">${icon('shield')}<h1 tabindex="-1" style="font-size: var(--text-xl)">このリンクはアカウントに取り込まれています</h1>
    <p class="muted">「${esc(p.name)}」の ${esc(m.name)} さんの景品は、取り込んだアカウントでログインすると確認できます。</p>
    <div class="od-cluster" style="justify-content: center"><button type="button" class="btn primary" data-act="join-go" data-to="login" data-fk="cl-login">ログイン</button></div>
    <p class="small muted">心当たりがない場合は、配信者に新しいリンクの発行を依頼してください。</p>
    ${isPv() ? `<button type="button" class="linkish" data-act="pv-unclaim" data-fk="pv-unclaim">取り込みを元に戻す</button>` : ''}</div></main></div>`;
}
/* ===== 受け取りページ（参加者向け） ===== */
/* 受け取りページの広告枠。有料プラン（スタンダード・プロ）のイベントでは枠ごと出さない。読み込み前も同じ大きさを確保して、ボタンが動かないようにする */
const ownerPlan = (p) => ((ACCT && p.owner === ACCT.id ? ACCT : DB.users.find((u) => u.id === p.owner)) || {}).plan || 'free';
const hasAd = (p) => ownerPlan(p) === 'free';
const adSlot = (p, kind) => (hasAd(p) ? `<aside class="ad-slot ad-${kind} ${kind === 'rect' ? 'show-lg' : 'hide-lg'}" aria-label="広告"><span class="ad-lbl xs">広告</span><div class="ad-box" aria-hidden="true"><span class="xs muted num">${kind === 'rect' ? '300 × 250' : '320 × 100'}</span></div>${isPv() ? `<p class="xs muted ad-pv">有料プランでは表示されません（参加者にはこの説明は出ません）。 <button type="button" class="linkish inline" data-act="go" data-to="plan">プランを表示</button></p>` : ''}</aside>` : '');
/* 受け取りページの案内。アカウントあり＝ボックスにインポート、なし＝ログインしてまとめて管理、配信者＝今まで通り */
function rcvBoxCard(p, m, sfx) {
  const who = rcvWho(p);
  if (who === 'owner') return `<button type="button" class="btn block" data-act="open-receive-all" data-mid="${m.id}" data-fk="rcv-all${sfx}">${icon('gift', 'sm')}他のイベントの景品も一覧表示</button>`;
  if (who === 'member') {
    const inBox = S.meLinks.some((x) => x.pid === p.id && x.mid === m.id);
    return `<section class="card card-b rcv-box" aria-labelledby="rbx-h${sfx}"><h2 id="rbx-h${sfx}" class="row-title">${icon('box', 'sm')}ボックスにインポート</h2>
      ${inBox ? `<p class="small okline">${icon('check', 'sm')}この景品はボックスに入っています。新しく当たった景品も自動で増えます。</p><button type="button" class="btn block" data-act="go" data-to="me" data-fk="rbx-open${sfx}">${icon('box', 'sm')}ボックスで開く</button>`
        : `<p class="small muted">このイベントの景品を、自分のボックス（自分の景品）にまとめて保存します。新しく当たった景品も自動で増えます。</p><button type="button" class="btn primary block" data-act="rcv-import" data-mid="${m.id}" data-fk="rbx-imp${sfx}">${icon('download', 'sm')}ボックスにインポート</button>`}</section>`;
  }
  return `<section class="card card-b rcv-box" aria-labelledby="rbx-h${sfx}"><h2 id="rbx-h${sfx}" class="row-title">${icon('box', 'sm')}ログインしてまとめて管理</h2>
    <ul class="rbx-pts small">${['配信者・イベントをまたいで 1 つの一覧に', '新しく当たると自動で増える', 'どの端末でも同じ一覧'].map((t) => `<li>${icon('check', 'sm')}<span>${t}</span></li>`).join('')}</ul>
    <button type="button" class="btn primary block" data-act="join-go" data-to="signup" data-fk="rbx-su${sfx}">${icon('plus', 'sm')}アカウントを作成（無料）</button>
    <div class="od-row rbx-f"><button type="button" class="btn" data-act="join-go" data-to="login" data-fk="rbx-li${sfx}">ログイン</button><span class="od-fill"></span><button type="button" class="linkish" data-act="rcv-join-more" data-mid="${m.id}" data-fk="rbx-more${sfx}">詳細${icon('chevR', 'sm')}</button></div>
    <p class="xs muted">取り込まなくても、このリンクはこれまでどおり使えます。</p></section>`;
}
function viewReceive() {
  const p = P(); const m = M(p, S.route.mid);
  const bar = rcvBar();
  const rs = themeStyle(p.theme);
  if (!m || !m.link) return `<div class="rcv" style="${rs}">${bar}<main id="main" tabindex="-1" class="rcv-main"><div class="card empty">${icon('alert')}<h1 tabindex="-1" style="font-size: var(--text-xl)">このリンクは停止されています</h1><p class="muted">配信者に新しいリンクの発行を依頼してください。</p><p class="small muted">新しいリンクを受け取ったら、そのリンクを再度開くと景品が並びます。</p></div></main></div>`;
  if (m.claim && rcvWho(p) === 'guest') return claimedHTML(p, m);
  const ds = live(p).filter((d) => d.mid === m.id);
  const groups = [];
  p.gachas.forEach((g) => {
    const gd = ds.filter((d) => d.gid === g.id);
    if (!gd.length) return;
    const items = new Map();
    gd.forEach((d) => d.items.forEach((zid) => { const z = prizeOf(g, zid); if (z.lose) return; const e = items.get(zid) || { z, n: 0 }; e.n++; items.set(zid, e); }));
    const list = [...items.values()].sort((a, b) => (tagOf(b.z.tag)?.rank ?? -1) - (tagOf(a.z.tag)?.rank ?? -1));
    groups.push({ g, list, last: gd[gd.length - 1].at });
  });
  const allItems = groups.flatMap((x) => x.list);
  const files = allItems.filter((e) => e.z.fileId && fileOf(p, e.z.fileId));
  const size = allItems.reduce((s, e) => { const f = e.z.fileId && fileOf(p, e.z.fileId); return s + (f ? f.size : 0); }, 0);
  const pvLock = rcvLock(p);
  const saveLbl = pvLock ? `${icon('download', 'sm')}一括保存` : S.savingAll === 'busy' ? '保存しています…' : S.savingAll === 'done' ? `${icon('check', 'sm')}保存しました` : `${icon('download', 'sm')}一括保存`;
  const one = (x, e) => { const f = e.z.fileId && fileOf(p, e.z.fileId); const k = `${x.g.id}:${e.z.id}`; const done = S.saved.has(k); const many = e.n > 1 ? ` · ${e.n} 回当たり` : '';
        if (e.z.text && isUrl(e.z.body)) return `<li>${rarZ(e.z)}<span class="kind" aria-hidden="true">${icon('link', 'sm')}</span><span class="row-main"><span class="row-title od-truncate">${esc(e.z.name)}</span><span class="row-sub num od-truncate">リンク · ${esc(hostOf(e.z.body))}${many}</span></span><a class="btn sm" href="${esc(e.z.body.trim())}" target="_blank" rel="noopener" data-fk="ol-${k}" aria-label="${esc(e.z.name)} を開く（新しいタブ）">${icon('ext', 'sm')}開く</a></li>`;
        if (e.z.text) return `<li>${rarZ(e.z)}<span class="kind" aria-hidden="true">${icon('copy', 'sm')}</span><span class="row-main"><span class="row-title od-truncate">${esc(e.z.name)}</span>${e.z.body ? `<span class="row-sub txt-body">${esc(e.z.body)}</span>` : ''}<span class="row-sub num">テキスト${many}</span></span><button type="button" class="btn icon quiet" data-act="copy-text" data-t="${esc(e.z.body || e.z.name)}" data-fk="ct-${k}" aria-label="${esc(e.z.name)} をコピー">${icon('copy')}</button></li>`;
        if (e.z.ship) return `<li>${rarZ(e.z)}<span class="kind" aria-hidden="true">${icon('gift', 'sm')}</span><span class="row-main"><span class="row-title od-truncate">${esc(e.z.name)}</span><span class="row-sub num">配信者から発送されます${many}</span></span><span class="tag">発送</span></li>`;
        return `<li>${rarZ(e.z)}<span class="kind" aria-hidden="true">${icon(kindIcon(f ? f.kind : 'file'), 'sm')}</span><span class="row-main"><span class="row-title od-truncate">${esc(e.z.name)}</span><span class="row-sub num">${f ? fmtSize(f.size) : '準備中'}${many}</span></span>${f ? `<button type="button" class="btn icon quiet" data-act="save-one" data-k="${k}" data-f="${f.id}" data-fk="sv-${k}" aria-label="${esc(e.z.name)} を${pvLock ? '保存（プレビューでは使えません）' : done ? '保存済み' : '保存'}" title="${pvLock ? 'プレビューのため保存できません' : ''}"${pvLock ? ' disabled' : ''}>${icon(done && !pvLock ? 'check' : 'download')}</button>` : '<span class="tag">準備中</span>'}</li>`; };
  /* 景品は等級ごとにまとめる（最初はすべて開く。一括保存はすべてが対象） */
  const rcvList = (x) => {
    const gs = new Map(); x.list.forEach((e) => { const k = tagOf(e.z.tag) ? e.z.tag : '_none'; (gs.get(k) || gs.set(k, []).get(k)).push(e); });
    return [...gs.entries()].map(([k, es], n) => `<details class="rcv-grp" open><summary>${icon('chevR', 'sm chev')}${k === '_none' ? '<span class="rar rar-none">等級なし</span>' : rar(k)}<span class="od-fill"></span><span class="small muted num">${num(es.length)} 件</span></summary><ul class="rows">${es.map((e) => one(x, e)).join('')}</ul></details>`).join(''); };
  return `<div class="rcv" style="${rs}">${bar}
  <main id="main" tabindex="-1" class="rcv-main rcv-2">
    <div class="rcv-side${hasAd(p) ? ' has-ad' : ''}">
    <header class="card rcv-head">
      <p class="small muted od-truncate">${esc(p.name)}</p>
      <h1 tabindex="-1">${esc(p.streamer)}</h1>
      <div class="rcv-sum">
        <div class="od-stat"><span class="small muted">受け取る人</span><strong class="od-truncate">${esc(m.name)} さん</strong></div>
        <div class="od-stat"><span class="small muted">景品</span><strong class="num od-nowrap">${allItems.length} 件</strong></div>
      </div>
      <p class="hint">このリンクに期限はありません。いつでも再度開けます。</p>
    </header>
    <div class="rcv-act show-lg">${files.length ? `<div class="card card-b rcv-save"><button type="button" class="btn primary big block" data-act="save-all" data-fk="save-all-s" ${pvLock ? 'disabled' : S.savingAll === 'busy' ? 'disabled aria-busy="true"' : ''}>${saveLbl}</button><span class="xs muted num">${pvLock ? 'プレビューのため保存できません · ' : ''}ファイル ${files.length} 件 · ${fmtSize(size)}</span></div>` : ''}
      ${rcvBoxCard(p, m, '-s')}</div>
    ${adSlot(p, 'rect')}
    </div>
    <div class="rcv-content">
    ${groups.length ? groups.map((x) => `<section class="card" aria-labelledby="rg-${x.g.id}"><div class="card-h"><h2 id="rg-${x.g.id}" class="od-truncate">${esc(x.g.name)}</h2><span class="small muted num od-nowrap">${md(x.last)} · ${x.list.length} 件</span></div>
      ${rcvList(x)}
      <details class="fold" style="border-top: 1px solid var(--color-border)"><summary>${icon('chevR', 'sm chev')}<span class="small">排出率</span></summary><div class="fold-b"><ul class="od-stack">${TAGS.map((t) => { const s = rateSum(x.g) || 1; const r = x.g.prizes.filter((z) => z.tag === t.id).reduce((a, z) => a + z.rate, 0); return r ? `<li class="od-row">${rar(t.id)}<span class="od-fill"></span><span class="num small">${pct(r / s)}</span></li>` : ''; }).join('')}</ul></div></details>
    </section>`).join('')
    : `<div class="card empty">${icon('inbox')}<p class="row-title">まだ景品がありません</p><p class="muted small">配信で当たると、ここに表示されます。</p></div>`}
    <div class="hide-lg rcv-box-n">${rcvBoxCard(p, m, '')}</div>
    ${groups.length ? `<details class="card fold"><summary>${icon('chevR', 'sm chev')}<span class="od-fill">抽選した記録</span><span class="small muted num">${num(ds.reduce((s, d) => s + d.n, 0))} 回</span></summary><div class="fold-b"><ul class="od-stack">${ds.slice().reverse().slice(0, 100).map((d) => { const g = G(p, d.gid); return `<li class="od-row small"><span class="od-fill od-truncate">${esc(g.name)}</span><span class="num od-nowrap">${d.n}連 · ${md(d.at)} ${hm(d.at)}</span></li>`; }).join('')}</ul>${ds.length > 100 ? `<p class="small muted" style="margin-top: var(--s2)">新しい 100 回を表示しています（全 ${num(ds.length)} 回）</p>` : ''}</div></details>` : ''}
    ${adSlot(p, 'banner')}
    </div>
  </main>
  ${files.length ? `<div class="rcv-bar hide-lg"><div class="rcv-bar-in"><button type="button" class="btn primary big block" data-act="save-all" data-fk="save-all" ${pvLock ? 'disabled' : S.savingAll === 'busy' ? 'disabled aria-busy="true"' : ''}>${saveLbl}</button><span class="xs muted num">${pvLock ? 'プレビューのため保存できません · ' : ''}ファイル ${files.length} 件 · ${fmtSize(size)}</span></div></div>` : ''}
  </div>`;
}

/* ===== 公開ページの枠 ===== */
const pubFoot = () => `<footer class="wrap pub-foot muted"><nav aria-label="規約"><ul class="foot-links">${[['terms', '利用規約'], ['privacy', 'プライバシーポリシー']].map(([k, l]) => `<li><button type="button" class="linkish" data-act="go" data-to="${k}">${l}</button></li>`).join('')}</ul></nav><p>© ガチャボックス</p></footer>`;
function pubShell(content, narrow = false) {
  return `<div class="pub">
  <header class="pub-top"><div class="wrap">
    ${brand(navSide())}
    <span class="od-fill"></span>
    <button type="button" class="btn quiet hide-sm" data-act="guide" data-tab="${navSide()}" data-fk="pub-guide">使い方</button>
    ${barEnd()}
  </div></header>
  <main id="main" tabindex="-1" class="${narrow ? 'auth' : 'wrap pub-page'}">${content}</main>
  ${pubFoot()}</div>`;
}
const authCard = (title, body, back = ['login', 'ログインへ']) => `<div class="card"><div class="card-b od-stack" style="--od-gap: var(--s5)">${back ? `<button type="button" class="linkish" style="align-self: flex-start" data-act="go" data-to="${back[0]}">${icon('chevL', 'sm')}${back[1]}</button>` : ''}<h1 tabindex="-1">${title}</h1>${body}</div></div>`;
const stepsMini = (i) => `<ol class="steps-mini" aria-label="手順 ${i + 1} / 3">${['メールアドレス', '確認コード', 'アカウント'].map((l, k) => `<li class="${k < i ? 'done' : ''}" ${k === i ? 'aria-current="step"' : ''}>${l}</li>`).join('')}</ol>`;

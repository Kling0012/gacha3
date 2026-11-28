/* アカウントの設定・運営 */
'use strict';
/* ===== アカウントの設定 ===== */
const ACCT_NAV = [['acct', 'アカウント', 'user'], ['security', 'ログインと安全', 'shield'], ['plan', 'プラン', 'card'], ['invite', '招待', 'gift'], ['design', '受け取りページのデザイン', 'palette'], ['discord', 'Discord 連携', 'msg']];
const ADMIN_NAV = [['admin-users', 'ユーザー', 'users'], ['admin-invites', '招待', 'mail'], ['admin-discord', 'Discord', 'msg']];
function acctShell(content) {
  const cur = S.route.name === 'discord-cb' ? 'discord' : S.route.name;
  const btn = ([k, l, ic]) => `<li><button type="button" class="nav-btn" data-act="go" data-to="${k}" data-fk="an-${k}" ${cur === k ? 'aria-current="page"' : ''}>${icon(ic)}<span class="od-truncate">${l}</span></button></li>`;
  return appShell(`<div class="acct-grid">
    <nav class="card acct-nav" aria-label="アカウントの設定"><p class="nav-lbl">設定</p><ul>${ACCT_NAV.map(btn).join('')}</ul>${ACCT.admin ? `<p class="nav-lbl">運営</p><ul>${ADMIN_NAV.map(btn).join('')}</ul>` : ''}</nav>
    <div class="acct-main">${content}</div></div>`, false);
}
/* 表示形式はアカウントの設定。画面ごとには切り替えない */
const VIEW_PREFS = [['p', 'イベント', 'イベントの画面に使います。カードは最後の抽選まで、一覧は 1 行ずつ表示します。'], ['g', 'ガチャ', '「ガチャ」の画面と、イベントのガチャに使います。カードは景品の中身まで、一覧は 1 行ずつ表示します。']];
const viewOf = (k) => (ACCT && ACCT.view && ACCT.view[k]) || 'card';
function viewAcct() {
  return `<div class="ph"><div class="ph-t"><h1 tabindex="-1">アカウント</h1><p class="muted">ログインに使う情報・表示される名前・一覧の表示です。</p></div></div>
  <div class="stack-lg">
    <section class="card" aria-labelledby="ac-h"><div class="card-h"><h2 id="ac-h">ユーザー名</h2></div><div class="card-b stack-md">
      ${field({ id: 'ac-name', label: 'ユーザー名', value: ACCT.name, req: true, attrs: 'maxlength="30" autocomplete="nickname" data-enter="acct-save"', hint: '参加者には表示されません。招待や運営の画面で使います' })}
      <button type="button" class="btn primary" style="align-self: flex-start" data-act="acct-save" data-fk="ac-save">保存</button></div></section>
    <section class="card" aria-labelledby="am-h"><div class="card-h"><h2 id="am-h">メールアドレス</h2></div><div class="card-b od-row" style="flex-wrap: wrap">
      <span class="od-fill od-truncate">${esc(ACCT.email)}</span><button type="button" class="btn" data-act="acct-mail" data-fk="ac-mail">変更する</button></div></section>
    <section class="card" aria-labelledby="av-h"><div class="card-h"><h2 id="av-h">一覧の表示</h2></div><div class="card-b stack-md">
      ${VIEW_PREFS.map(([k, l, where]) => `<fieldset class="seg" aria-describedby="av-${k}-h"><legend class="lbl" style="margin-bottom: var(--s1)">${l}</legend>${[['card', 'カード'], ['list', '一覧']].map(([v, vl]) => `<label><input type="radio" name="av-${k}" value="${v}" data-in="acct-view" data-k="${k}" ${viewOf(k) === v ? 'checked' : ''}>${vl}</label>`).join('')}</fieldset><p id="av-${k}-h" class="hint">${where}</p>`).join('')}
    </div></section>
    <section class="card danger-card" aria-labelledby="ad-h"><div class="card-h"><h2 id="ad-h">アカウントの削除</h2></div><div class="card-b stack-md">
      <p class="small">すべてのイベント・景品ファイル・抽選の記録が削除され、配布した受け取りリンクも開けなくなります。</p>
      <button type="button" class="btn danger" style="align-self: flex-start" data-act="acct-delete" data-fk="ac-del">${icon('trash', 'sm')}アカウントを削除</button></div></section>
  </div>`;
}
function viewSecurity() {
  const k = ACCT.keys;
  return `<div class="ph"><div class="ph-t"><h1 tabindex="-1">ログインと安全</h1><p class="muted">パスワードとパスキーでログインできます。</p></div></div>
  <div class="stack-lg">
    <section class="card" aria-labelledby="pk-h"><div class="card-h"><h2 id="pk-h">パスキー</h2><button type="button" class="btn sm" data-act="pk-add" data-fk="pk-add">${icon('plus', 'sm')}パスキーを追加</button></div>
      ${k.length ? `<ul class="rows">${k.map((x) => `<li><span class="kind" aria-hidden="true">${icon('key', 'sm')}</span><span class="row-main"><span class="row-title od-truncate">${esc(x.name)}</span><span class="row-sub num">${x.at} に追加</span></span><button type="button" class="btn sm quiet" data-act="pk-del" data-id="${x.id}" data-fk="pkd-${x.id}" aria-label="${esc(x.name)} を取り消し">取り消し</button></li>`).join('')}</ul>`
        : `<div class="empty">${icon('key')}<p class="muted small">指紋や顔でログインしたい場合は、パスキーを追加してください。</p></div>`}
    </section>
    <section class="card" aria-labelledby="pw-h"><div class="card-h"><h2 id="pw-h">パスワード</h2>${ACCT.pw ? '<span class="tag ok"><span class="dot"></span>使用中</span>' : '<span class="tag">使わない</span>'}</div>
      <div class="card-b stack-md">
        ${ACCT.pw ? `<p class="small muted">パスキーがあれば、パスワードを無効にしてパスキーだけでログインできます。</p>
        <div class="od-cluster"><button type="button" class="btn" data-act="pw-change" data-fk="pw-change">パスワードを変更する</button><button type="button" class="btn" data-act="pw-off" data-fk="pw-off" ${k.length ? '' : 'disabled aria-describedby="pw-why"'}>パスワードを無効にする</button></div>
        ${k.length ? '' : '<p id="pw-why" class="hint">パスキーを 1 つ以上追加すると無効にできます。</p>'}`
        : `<p class="small muted">いまはパスキーだけでログインしています。</p><button type="button" class="btn" style="align-self: flex-start" data-act="pw-change" data-fk="pw-change">パスワードを設定する</button>`}
      </div></section>
    <section class="card" aria-labelledby="sd-h"><div class="card-h"><h2 id="sd-h">ログイン中の端末</h2></div>
      <ul class="rows"><li><span class="kind" aria-hidden="true">${icon('user', 'sm')}</span><span class="row-main"><span class="row-title">この端末</span><span class="row-sub">使用中</span></span><span class="tag ok">この端末</span></li>
      <li><span class="kind" aria-hidden="true">${icon('user', 'sm')}</span><span class="row-main"><span class="row-title">iPhone · Safari</span><span class="row-sub num">11/26 23:10 に使用</span></span><button type="button" class="btn sm quiet" data-act="say" data-t="iPhone からログアウトしました">ログアウト</button></li></ul>
    </section>
  </div>`;
}
const PLAN_ROWS = [['ガチャの作成と抽選', ['Y', 'Y', 'Y']], ['景品ファイルの容量', ['1 GB', '3 GB', '5 GB']], ['テキスト・リンクの景品', ['無制限', '無制限', '無制限']], ['Discord の連携サーバー', ['2 件', '3 件', '5 件']], ['受け取りページのデザイン', ['—', 'Y', 'Y']], ['受け取りページの広告', ['決まった枠のみ', '出さない', '出さない']], ['カード画像のアップロード', ['—', '—', 'Y']], ['共有カードのウォーターマーク', ['表示', '表示', '変更・非表示']], ['ハッシュタグの設定', ['—', '—', 'Y']]];
function viewInviteAcct() {
  const x = myInv(); const n = x.uses.length; const tk = +ACCT.ticket || 0;
  return `<div class="ph"><div class="ph-t"><h1 tabindex="-1">招待</h1><p class="muted">招待コードを送ると、相手がメールの確認を終えた時点で、相手と自分にチケットが 1 枚ずつ届きます。</p></div></div>
  <div class="stack-lg">
    <section class="card" aria-labelledby="iv-h"><div class="card-h"><h2 id="iv-h">自分の招待コード</h2><span class="small muted num">${n} / ${INV_MAX} 人</span></div><div class="card-b stack-md">
      <p class="inv-code num">${x.code}</p>
      <div class="od-cluster"><button type="button" class="btn" data-act="copy-text" data-t="${x.code}" data-fk="iv-copy">${icon('copy', 'sm')}コードをコピー</button><button type="button" class="btn" data-act="copy-text" data-t="${invLink(x.code)}" data-fk="iv-link">${icon('link', 'sm')}リンクをコピー</button></div>
      <p class="small muted">リンクを開くと、アカウント作成の画面にコードが入ります。1 つのコードは ${INV_MAX} 人まで使えます。${n >= INV_MAX ? '<strong>このコードは上限に達しました。</strong>' : ''}</p>
    </div>
    <ul class="rows" aria-label="このコードで登録した人">${n ? x.uses.slice().reverse().map((w) => `<li><span class="kind" aria-hidden="true">${icon('user', 'sm')}</span><span class="row-main"><span class="row-title">${esc(w.name)}</span><span class="row-sub num">${w.at ? `${w.at} に登録 · ` : ''}チケット 1 枚</span></span></li>`).join('') : '<li><span class="small muted">まだ使われていません。</span></li>'}</ul></section>
    <section class="card" aria-labelledby="tk2-h"><div class="card-h"><h2 id="tk2-h">チケット</h2><span class="small muted num">${tk} 枚</span></div><div class="card-b stack-md">
      <p class="small">1 枚で 2 週間、プロ（500 円）のプランを利用できます。チケットに期限はありません。</p>
      ${ACCT.tk ? `<p class="small okline">${icon('check', 'sm')}${tkNow(ACCT)}</p>` : ''}
      <p class="small muted">${tkHow(ACCT)}</p>
      <button type="button" class="btn primary" style="align-self: flex-start" data-act="ticket-ask" data-fk="tk-use" ${tk ? '' : 'disabled'}>1 枚使う</button>
    </div></section>
    <section class="card" aria-labelledby="ivin-h"><div class="card-h"><h2 id="ivin-h">招待コードを入力</h2></div><div class="card-b stack-md">
      ${ACCT.invitedBy ? `<p class="okline">${icon('check', 'sm')}${esc(ACCT.invFromName || '運営')}の招待を受けました${ACCT.invCode ? `（<span class="num">${ACCT.invCode}</span>）` : ''}</p><p class="small muted">招待を受けられるのは 1 アカウント 1 回だけです。</p>`
      : `<p class="small muted">アカウント作成のときに入力しなかった場合は、ここで入力できます。期限はありません。受けられるのは 1 アカウント 1 回だけです。</p>
      ${field({ id: 'ivin', label: '招待コード', value: S.ivIn || '', attrs: 'autocomplete="off" autocapitalize="characters" spellcheck="false" maxlength="12" class="num" style="max-width: 16em" data-enter="inv-enter"', hint: '8 文字' })}
      <button type="button" class="btn primary" style="align-self: flex-start" data-act="inv-enter" data-fk="ivin-ok">受け取る</button>`}
    </div></section>
  </div>`;
}
function viewPlan() {
  const cur = ACCT.plan; const info = PLAN_INFO[cur]; const ids = ['free', 'p300', 'p500'];
  const used = usedBytes();
  const cell = (v) => (v === 'Y' ? `${icon('check', 'sm')}<span class="sr-only">あり</span>` : v === '—' ? '<span aria-label="なし">—</span>' : v);
  return `<div class="ph"><div class="ph-t"><h1 tabindex="-1">プラン</h1><p class="muted">今ある機能はすべて無料で使えます。容量や連携を増やしたい場合に選んでください。</p></div></div>
  <div class="stack-lg">
    ${+ACCT.ticket ? `<section class="card ticket" aria-labelledby="tk-h"><div class="card-b od-row-top" style="flex-wrap: wrap"><span class="kind" aria-hidden="true">${icon('gift', 'sm')}</span><div class="od-fill" style="flex-basis: 220px"><h2 id="tk-h" style="font-size: var(--text-md)">チケット <span class="num">${+ACCT.ticket}</span> 枚</h2><p class="small muted">1 枚で 2 週間、プロ（500 円）のプランを利用できます。${tkHow(ACCT)}チケットに期限はありません。招待は設定の「招待」から送れます。</p></div><div class="od-cluster"><button type="button" class="btn primary" data-act="ticket-ask" data-fk="tk-use">1 枚使う</button></div></div></section>` : ''}
    <section class="card" aria-labelledby="pc-h"><div class="card-h"><h2 id="pc-h">現在のプラン</h2>${cur === 'free' ? '' : ACCT.tk ? `<span class="small muted num">チケット · ${mdISO(ACCT.tk.until)} まで</span>` : `<span class="small muted num">次回の請求日 ${mdISO(billAt(ACCT))}</span>`}</div>
      <div class="card-b stack-md">
        <div class="od-row" style="flex-wrap: wrap"><strong class="od-fill" style="font-size: var(--text-xl)">${info.name}</strong>${cur === 'free' || (ACCT.tk && ACCT.tk.base === 'free') ? '' : '<button type="button" class="btn" data-act="say" data-t="お支払いの管理を開きます" data-fk="pay">お支払いの管理</button>'}</div>${ACCT.tk ? `<p class="small">${tkNow(ACCT)}</p>` : ''}
        <div class="meter"><span class="od-row"><span class="small od-fill">容量</span><span class="num small od-nowrap">${fmtSize(used)} / ${info.cap}</span></span><span class="bar" role="img" aria-label="容量の ${Math.round(usePct(used, info.capB))}% を使用"><i style="--w: ${usePct(used, info.capB)}%"></i></span></div>
        <p class="small muted num">Discord 連携サーバー ${info.slots} 件まで</p>
      </div></section>
    <section class="card" aria-labelledby="pt-h"><div class="card-h"><h2 id="pt-h">プラン一覧</h2></div><div class="card-b stack-md">
      <div class="plan-pick">${ids.map((id) => { const x = PLAN_INFO[id]; return `<div class="card plan-card${cur === id ? ' on' : ''}"><p class="row-title">${x.name}</p><p class="num" style="font-size: var(--text-lg); font-weight: 700">${x.price}</p><p class="small muted">${x.desc}</p><ul class="plan-feats small" aria-label="${x.name}の内容">${x.items.map((t) => `<li>${icon('check', 'sm')}<span>${t}</span></li>`).join('')}</ul>${cur === id ? `<span class="tag ok"><span class="dot"></span>${ACCT.tk ? 'チケットで利用中' : '利用中'}</span>${ACCT.tk && ACCT.tk.base !== 'p500' ? `<button type="button" class="btn" data-act="plan-set" data-id="p500" data-fk="ps-p500">チケットのあとも続ける</button>` : ''}` : ACCT.tk && ACCT.tk.base === id ? `<span class="tag"><span class="dot"></span>${mdISO(dAdd(ACCT.tk.until, 1))} から</span>` : `<button type="button" class="btn ${id === 'free' ? '' : 'primary'}" data-act="plan-set" data-id="${id}" data-fk="ps-${id}">${id === 'free' ? 'フリーに戻す' : 'このプランにする'}</button>`}</div>`; }).join('')}</div>
      <div class="plan-wrap"><table class="plan"><caption class="sr-only">プランの比較</caption>
        <thead><tr><th scope="col"><span class="sr-only">項目</span></th>${ids.map((id) => `<th scope="col" class="${cur === id ? 'now' : ''}">${PLAN_INFO[id].name}</th>`).join('')}</tr></thead>
        <tbody>${PLAN_ROWS.map(([l, vs]) => `<tr><th scope="row">${l}</th>${vs.map((v, i) => `<td class="${cur === ids[i] ? 'now ' : ''}num">${cell(v)}</td>`).join('')}</tr>`).join('')}</tbody></table></div>
    </div></section>
  </div>`;
}
function viewDesign() {
  const p = { theme: ACCT.theme }; const t = p.theme;
  return `<div class="ph"><div class="ph-t"><h1 tabindex="-1">受け取りページのデザイン</h1><p class="muted">参加者が開く受け取りページの見た目です。すべてのイベントに使われます。</p></div></div>
  <div class="stack-lg">
    <section class="card" aria-labelledby="th-h"><div class="card-h"><h2 id="th-h">デザイン</h2>${ACCT.plan === 'free' ? '<span class="tag">スタンダードから</span>' : '<span class="tag ok"><span class="dot"></span>利用可能</span>'}</div>
      <div class="card-b design">
        <div class="stack-md">
          <fieldset class="colors"><legend class="lbl">色</legend>${COLORS.map((c) => `<label class="color"><input type="color" value="${esc(t[c.k])}" data-in="th-color" data-k="${c.k}">${c.label}</label>`).join('')}</fieldset>
          <div class="fld"><label for="th-font">フォント</label><select id="th-font" class="sel" data-in="th-font">${FONTS.map((f) => `<option value="${f.id}" ${t.font === f.id ? 'selected' : ''}>${f.label}</option>`).join('')}</select></div>
          <fieldset class="seg" aria-label="背景の模様"><legend class="lbl" style="margin-bottom: var(--s1)">背景の模様</legend>${PATTERNS.map((x) => `<label><input type="radio" name="th-preset" value="${x.id}" data-in="th-preset" ${t.preset === x.id ? 'checked' : ''}>${x.label}</label>`).join('')}</fieldset>
          <div class="od-cluster">
            <button type="button" class="btn" data-act="theme-reset" data-fk="th-reset">標準に戻す</button>
            ${ACCT.people.length ? `<button type="button" class="btn" data-act="open-receive" data-mid="${ACCT.people[0].id}" data-fk="th-open">${icon('eye', 'sm')}参加者の見え方を表示</button>` : ''}
          </div>
          ${ACCT.plan === 'free' ? `<p class="hint">フリープランでは標準のデザインで表示されます。スタンダードプラン以上で、ここでの設定が受け取りページに反映されます。</p>` : ''}
        </div>
        <section id="th-pv" class="th-pv" aria-label="プレビュー" style="${themeStyle(t)}">
          <div class="pv-card">
            <p class="small muted">${esc(ACCT.name || '配信者')}</p>
            <p class="pv-title">景品の受け取り</p>
            <ul class="pv-list"><li><span class="rar" style="--tc: #d97706">SSR</span>ボイス「ただいま」</li><li><span class="rar" style="--tc: #7c3aed">SR</span>ロック画面</li><li><span class="rar" style="--tc: #2563eb">R</span>壁紙 A</li></ul>
            <span class="btn primary block">${icon('download', 'sm')}一括保存</span>
          </div>
        </section>
      </div>
    </section>
  </div>`;
}
function viewDiscord() {
  const slots = PLAN_INFO[ACCT.plan].slots; const onN = DC.guilds.filter((g) => g.on).length;
  const head = `<div class="ph"><div class="ph-t"><h1 tabindex="-1">Discord 連携</h1><p class="muted">参加者ごとのチャンネルへ、抽選結果と受け取りリンクを自動で送ります。</p></div></div>`;
  if (!DC.on) return `${head}<div class="stack-lg">
    <section class="card" aria-labelledby="dn-h"><div class="card-h"><h2 id="dn-h">はじめに</h2><span class="tag">未連携</span></div><div class="card-b stack-md">
      <ol class="how">${['Discord のアカウントと連携', '特典配布用のサーバーに Bot を招待する', '参加者ごとに送り先のチャンネルを設定する'].map((x, i) => `<li><span class="step-n num">${i + 1}</span><span>${x}</span></li>`).join('')}</ol>
      <button type="button" class="btn primary" style="align-self: flex-start" data-act="discord-connect" data-fk="dc-connect">${icon('msg', 'sm')}Discord と連携</button>
      <p class="hint">Discord の画面に移り、許可すると戻ってきます。</p></div></section></div>`;
  return `${head}<div class="stack-lg">
    <section class="card" aria-labelledby="da-h"><div class="card-h"><h2 id="da-h">アカウント</h2><span class="tag ok"><span class="dot"></span>連携中</span></div>
      <div class="card-b od-row" style="flex-wrap: wrap"><span class="kind" aria-hidden="true">${icon('msg', 'sm')}</span><span class="od-fill od-truncate">${esc(DC.user)} と連携しています</span><button type="button" class="btn danger" data-act="discord-off" data-fk="dc-off">連携を外す</button></div></section>
    <section class="card" aria-labelledby="dg-h"><div class="card-h"><h2 id="dg-h">サーバー</h2><span class="tag ${onN >= slots ? 'hot' : ''} num">有効 ${onN} / ${slots}</span></div>
      <p class="small muted" style="padding: var(--s3) var(--s5) 0">特典配布用のサーバーに Bot を招待すると、参加者を作成する場合に送り先のチャンネルを設定できます。実行した結果と受け取りリンクがそこに届きます。</p>
      <ul class="rows">${DC.guilds.map((g) => `<li class="dg-row"><label class="switch od-fill"><input type="checkbox" role="switch" data-in="dg-on" data-id="${g.id}" data-fk="dg-${g.id}" ${g.on ? 'checked' : ''}><span class="row-main"><span class="row-title od-truncate">${esc(g.name)}</span><span class="row-sub">${g.on ? '送信する' : '送信しない'}</span></span></label>
        ${g.noPerm ? `<span class="tag bad">権限が足りない</span>` : g.on ? `<select class="sel dg-cat" data-in="dg-cat" data-id="${g.id}" aria-label="${esc(g.name)} のチャンネルの作成先">${[...g.cats, { id: 'none', name: 'カテゴリなし' }].map((c) => `<option value="${c.id}" ${g.cat === c.id ? 'selected' : ''}>${esc(c.name)}</option>`).join('')}</select>` : ''}</li>
        ${g.noPerm ? `<li class="warn" style="border-top: 0">${icon('alert', 'sm')}<span>Bot に次の権限がありません: チャンネルの管理。「再招待」から権限を再設定できます。</span></li>` : ''}`).join('')}</ul>
      <div class="card-b od-cluster" style="border-top: 1px solid var(--color-border)"><button type="button" class="btn" data-act="say" data-t="Discord の招待画面を開きます">${icon('plus', 'sm')}Bot をサーバーに招待</button><button type="button" class="btn" data-act="say" data-t="Bot を再招待しました">再招待</button></div>
    </section></div>`;
}
function viewDiscordCb() {
  return `<div class="card empty" role="status"><span class="spin" aria-hidden="true"></span><h1 tabindex="-1" style="font-size: var(--text-xl)">Discord と連携しています</h1><p class="muted small">この画面を閉じずにお待ちください。</p></div>`;
}

/* ===== 運営 ===== */
function userRows() {
  const q = S.userQ.trim();
  const list = USERS.filter((u) => !q || u.name.includes(q) || u.email.includes(q));
  if (!list.length) return `<div class="empty">${icon('search')}<p class="muted small">「${esc(q)}」に当てはまるユーザーはいません。</p></div>`;
  const sh = list.slice(0, LIM('u'));
  return `<ul class="rows">${sh.map((u) => `<li><span class="kind" aria-hidden="true">${icon('user', 'sm')}</span><span class="row-main"><span class="row-title od-truncate">${esc(u.name)}${u.admin ? ' <span class="tag info">管理者</span>' : ''}</span><span class="row-sub num od-truncate">${esc(u.email)} · イベント ${uProj(u)} · ${uBytes(u) ? fmtSize(uBytes(u)) : '0 KB'} · ${esc(u.at || '')} 登録</span></span>
    <label class="switch"><input type="checkbox" role="switch" data-in="user-on" data-id="${u.id}" data-fk="uo-${u.id}" ${u.on ? 'checked' : ''} ${u.admin ? 'disabled' : ''} aria-label="${esc(u.name)} を有効にする"><span class="small hide-sm">${u.on ? '有効' : '停止中'}</span></label></li>`).join('')}</ul>${list.length > 50 ? moreBar('u', sh.length, list.length) : ''}`;
}
function viewAdminUsers() {
  return `<div class="ph"><div class="ph-t"><h1 tabindex="-1">ユーザー</h1><p class="muted num">${USERS.length} 人 · 有効 ${USERS.filter((u) => u.on).length} 人</p></div></div>
  <div class="stack-lg"><div class="fld" style="max-width: 420px"><label for="us-q">ユーザーを検索</label><input id="us-q" type="search" placeholder="メール・名前で検索" value="${esc(S.userQ)}" data-in="user-q" autocomplete="off"></div>
  <section class="card" aria-label="ユーザーの一覧" id="ulist">${userRows()}</section></div>`;
}
function viewAdminInvites() {
  return `<div class="ph"><div class="ph-t"><h1 tabindex="-1">招待</h1><p class="muted">配信者ごとの招待コードと、運営が作成した招待コードです。1 つのコードは ${INV_MAX} 人まで使えます。</p></div><button type="button" class="btn primary" data-act="inv-new" data-fk="inv-new">${icon('plus', 'sm')}招待を作成する</button></div>
  <section class="card" aria-label="招待の一覧"><ul class="rows">${INVITES.slice().reverse().map((x) => { const full = x.uses.length >= INV_MAX; return `<li><span class="kind" aria-hidden="true">${icon(x.own ? 'user' : 'mail', 'sm')}</span><span class="row-main"><span class="row-title num">${x.code}</span><span class="row-sub num od-truncate">${esc(x.own ? `${invByName(x)}のコード` : '運営')} · ${x.at} に作成${x.to ? ` · ${esc(x.to)} 宛` : ''} · ${x.uses.length} / ${INV_MAX} 人${x.uses.length ? `（${x.uses.slice(-3).map((w) => esc(w.name)).join('、')}${x.uses.length > 3 ? ' ほか' : ''}）` : ''}</span></span>
    ${full ? '<span class="tag ok">上限</span>' : `<button type="button" class="btn icon quiet" data-act="copy-text" data-t="${invLink(x.code)}" aria-label="${x.code} のリンクをコピー">${icon('link')}</button><button type="button" class="btn sm quiet" data-act="inv-mail" data-id="${x.code}" data-fk="im-${x.code}">メールで送る</button>${x.own ? '' : `<button type="button" class="btn sm quiet" data-act="inv-del" data-id="${x.code}">取り消す</button>`}`}</li>`; }).join('')}</ul></section>`;
}
function viewAdminDiscord() {
  const servers = [['ことりの部屋', 'ことり', 6, true], ['ねむの工房', 'ねむの', 12, true], ['みかん箱の倉庫', 'みかん箱', 3, false]];
  return `<div class="ph"><div class="ph-t"><h1 tabindex="-1">Discord の管理</h1><p class="muted">サイト全体で使う Bot の状態です。</p></div><button type="button" class="btn" data-act="say" data-t="状態を再確認しました">状態を再確認</button></div>
  <div class="stack-lg">
    <section class="od-grid stats" aria-label="数字の要約" style="--od-cols: 3">
      <div class="card card-b od-stat"><span class="small muted">Bot</span><strong class="ok-text">接続中</strong></div>
      <div class="card card-b od-stat"><span class="small muted">連携サーバー</span><strong class="num">${servers.length}</strong></div>
      <div class="card card-b od-stat"><span class="small muted">今月の送信</span><strong class="num">${num(2381 + DB.dcSent)} 件</strong></div>
    </section>
    <section class="card" aria-labelledby="as-h"><div class="card-h"><h2 id="as-h">連携しているサーバー</h2></div>
      <ul class="rows">${servers.map(([n, o, c, ok]) => `<li><span class="kind" aria-hidden="true">${icon('msg', 'sm')}</span><span class="row-main"><span class="row-title od-truncate">${n}</span><span class="row-sub num">${o} · チャンネル ${c}</span></span>${ok ? '<span class="tag ok"><span class="dot"></span>正常</span>' : '<span class="tag bad">権限が足りない</span>'}</li>`).join('')}</ul></section>
  </div>`;
}

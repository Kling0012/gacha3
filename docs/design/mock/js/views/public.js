/* 紹介ページ（トップ・ログイン） */
'use strict';
/* ===== 紹介ページ ===== */
function viewTop() {
  return `<div class="pub">
  <header class="pub-top"><div class="wrap">
    <span class="logo">${icon('box', 'lg')}<span>ガチャボックス</span></span>
    <span class="od-fill"></span>
    <button type="button" class="btn quiet hide-sm" data-act="scroll" data-target="steps-h">使い方</button>
    ${S.uid ? `<button type="button" class="btn" data-act="go" data-to="projects" data-fk="top-login">イベントへ</button>` : '<button type="button" class="btn" data-act="go" data-to="login" data-fk="top-login">ログイン</button>'}
  </div></header>
  <main id="main" tabindex="-1">
    <section class="wrap hero">
      <div class="od-stack" style="--od-gap: var(--s4)">
        <p class="kicker">配信者のためのガチャツール</p>
        <h1 tabindex="-1">景品のファイルを<wbr>置いておけば、<wbr>当たった人が<wbr>自分で受け取る。</h1>
        <p class="lead">ボイスや画像を先にアップロードしておくだけ。抽選すると、当たった人ごとの受け取りページにファイルが並び、リンクを送れば配り終わる。</p>
        <div class="od-cluster cta">
          <button type="button" class="btn primary big" data-act="try" data-fk="hero-try">登録せずに試用</button>
          <button type="button" class="btn big" data-act="go" data-to="login">ログイン</button>
        </div>
        <p class="small muted">今ある機能はすべて無料。アカウントなしで使い始められる。</p>
      </div>
      <figure class="flow" aria-hidden="true">
        <div class="flow-step">
          <span class="flow-ic">${icon('upload', 'xxl', 1)}</span>
          <span class="flow-t">ファイルを置く</span>
        </div>
        <span class="flow-ar">${icon('arrowD', 'xl', 1.5)}</span>
        <div class="flow-step">
          <span class="flow-ic">${icon('gift', 'xxl', 1)}</span>
          <span class="flow-t">抽選する</span>
        </div>
        <span class="flow-ar">${icon('arrowD', 'xl', 1.5)}</span>
        <div class="flow-step flow-main">
          <span class="flow-ic">${icon('user', 'xxl', 1)}</span>
          <span class="flow-tx">
            <span class="flow-t">当たった人が受け取る</span>
            <span class="flow-each">${[0, 1, 2].map(() => icon('pageUser', 'xxl', 1)).join('')}</span>
          </span>
        </div>
      </figure>
    </section>
    <section class="wrap sec" aria-labelledby="pain-h">
      <h2 id="pain-h">配信運営の課題</h2>
      <ul class="grid3">
        <li class="card card-b od-stack"><h3 class="row-title">抽選に時間がかかる</h3><p class="muted">大量の回数を手作業や別のツールで実行すると、配信の流れが止まる。</p></li>
        <li class="card card-b od-stack"><h3 class="row-title">記録管理の負担</h3><p class="muted">誰がいくら使って何が当たったかを表計算で追い、間違いの修正も手作業になる。</p></li>
        <li class="card card-b od-stack"><h3 class="row-title">景品を 1 人ずつ送る</h3><p class="muted">配信のあとに、メッセージやファイルの送信を人数分繰り返す。</p><p class="small pain-fix">${icon('check', 'sm')}ファイルを置いておけば、送る作業はいらない</p></li>
      </ul>
    </section>
    <section class="wrap sec" aria-labelledby="feat-h">
      <h2 id="feat-h" tabindex="-1">主な機能</h2>
      <ul class="grid3">
        <li class="card feat">
          <div class="feat-p"><picture><source srcset="assets/home/receive-dark.webp" media="(prefers-color-scheme: dark)"><img class="od-media" src="assets/home/receive-light.webp" width="600" height="560" alt="受け取りページ 当たった景品の一覧と保存" loading="lazy"></picture></div>
          <div class="feat-t"><h3>ファイルを置いておくだけで配れる</h3><p class="muted">一度アップロードしたファイルは、どのガチャの景品にも使える。参加者はリンクを開いて保存するだけ。期限がなく、一括保存もできる。</p></div>
        </li>
        <li class="card feat">
          <div class="pity-demo" aria-hidden="true"><ul class="od-stack">
            <li>${rar(T0('sr'))}<span>11 連ごとに SR 以上が 1 つ</span></li>
            <li>${rar(T0('ssr'))}<span>累計 50 回で SSR を確定</span></li>
          </ul></div>
          <div class="feat-t"><h3>排出率と天井</h3><p class="muted">排出率や、一定の回数で必ず当たる天井を自由に設定できる。</p></div>
        </li>
        <li class="card feat">
          <div class="feat-p"><picture><source srcset="assets/home/people-dark.webp" media="(prefers-color-scheme: dark)"><img class="od-media" src="assets/home/people-light.webp" width="552" height="392" alt="メンバーの名簿 複数の配信の参加者が 1 つに並ぶ" loading="lazy"></picture></div>
          <div class="feat-t"><h3>参加者の名簿</h3><p class="muted">いくつものイベントの参加者を 1 つの名簿で管理し、使った pt も自動で記録する。</p></div>
        </li>
      </ul>
    </section>
    <section class="wrap" aria-labelledby="free-h">
      <div class="card card-b text-band">
        <div class="od-stack" style="--od-gap: var(--s2)"><p class="kicker">容量 0 · 数の上限なし</p><h2 id="free-h">容量を気にせず配れる</h2><p class="muted">肩書き・シリアルコード・メッセージなどの文字の景品に加えて、Google ドライブや Dropbox の共有リンクもそのまま景品にできる。どれも容量を使わないので、どのプランでもいくつでも配れる。当たった人は受け取りページでコピーするか、「開く」を押すだけ。</p><p class="small"><b>大きな動画も配れますか？</b> クラウドストレージに置いて、共有リンクを景品にすれば配れます。</p></div>
        <ul class="text-ex" aria-label="容量を使わない景品の例"><li>${icon('copy', 'sm')}<span>肩書き「推しの盾」</span></li><li>${icon('copy', 'sm')}<span>シリアルコード</span></li><li>${icon('copy', 'sm')}<span>お礼のメッセージ</span></li><li>${icon('link', 'sm')}<span>共有リンク（大きな動画も）</span></li></ul>
      </div>
    </section>
    <section class="wrap sec" aria-labelledby="steps-h">
      <h2 id="steps-h" tabindex="-1">3 ステップで運用</h2>
      <ol class="grid3">
        <li class="card card-b od-stack"><span class="step-big num">1</span><h3 class="row-title">作成する</h3><p class="muted">景品のファイルをアップロードし、景品と排出率を設定してガチャを用意する。闇ガチャやデジタルなどのプリセットから始めることもできる。</p></li>
        <li class="card card-b od-stack"><span class="step-big num">2</span><h3 class="row-title">ガチャ実行</h3><p class="muted">配信中に参加者の名前と回数を入力して抽選する。1 万回でも 1 回の操作で終わる。</p></li>
        <li class="card card-b od-stack"><span class="step-big num">3</span><h3 class="row-title">渡す</h3><p class="muted">当たったファイルは受け取りページに並ぶ。リンクを送るだけ。Discord を使えば自動で届く。</p></li>
      </ol>
      <div class="card card-b od-row" style="flex-wrap: wrap; --od-gap: var(--s4)">
        <div class="od-fill" style="flex-basis: 240px"><p class="row-title">登録せずに試用する</p><p class="muted small">ガチャを作成して抽選するところまで、登録なしで試用できる。</p></div>
        <button type="button" class="btn" data-act="try">登録せずに試用 ${icon('arrowR', 'sm')}</button>
      </div>
    </section>
  </main>
  ${pubFoot()}
  </div>`;
}

function viewLogin() {
  const L = S.login;
  return `<div class="pub">
  <header class="pub-top"><div class="wrap"><button type="button" class="logo" data-act="go" data-to="top">${icon('box', 'lg')}<span>ガチャボックス</span></button></div></header>
  <main id="main" tabindex="-1" class="auth">
    <div class="card">
      <div class="card-b od-stack" style="--od-gap: var(--s5)">
        <h1 tabindex="-1">ログイン</h1>
        ${S.after ? '<p class="small muted">この画面を表示するには、ログインしてください。</p>' : ''}
        <p id="login-sum" class="ferr" role="alert" hidden></p>
        <div class="fld"><label for="lg-email">メールアドレス<span class="req">必須</span></label><input id="lg-email" type="email" autocomplete="email" inputmode="email" value="${esc(L.email)}" data-v="email" aria-describedby="lg-email-e"><p id="lg-email-e" class="ferr" hidden></p></div>
        <div class="fld"><label for="lg-pass">パスワード<span class="req">必須</span></label>
          <div class="pw"><input id="lg-pass" class="od-fill" type="${L.show ? 'text' : 'password'}" autocomplete="current-password" value="${esc(L.pass)}" data-v="pass" aria-describedby="lg-pass-e"><button type="button" class="btn icon" data-act="show-pass" data-fk="show-pass" aria-pressed="${L.show}" aria-label="パスワードを表示">${icon('eye')}</button></div>
          <p id="lg-pass-e" class="ferr" hidden></p></div>
        <button type="button" class="btn primary big block" data-act="login" data-fk="login-btn" ${L.busy ? 'disabled aria-busy="true"' : ''}>${L.busy ? 'ログインしています…' : 'ログイン'}</button>
        <button type="button" class="btn block" data-act="login-pk" data-fk="login-pk">${icon('key', 'sm')}パスキーでログイン</button>
        <div class="od-row" style="justify-content: space-between; flex-wrap: wrap">
          <button type="button" class="linkish" data-act="go" data-to="forgot">パスワードを忘れた</button>
        </div>
        <div class="auth-alt"><p class="small muted">アカウントがまだない場合</p><div class="od-cluster"><button type="button" class="btn" data-act="go" data-to="signup">アカウント作成</button><button type="button" class="btn quiet" data-act="try">登録せずに試用</button></div></div>
      </div>
    </div>
    <details class="card fold demo-acc"><summary>${icon('chevR', 'sm chev')}<span class="od-fill">デモのアカウント</span><span class="small muted">パスワードはどれも ${DEMO_PW}</span></summary>
      <ul class="rows">${DB.users.map((u) => `<li><span class="row-main"><span class="row-title od-truncate">${esc(u.name)} ${u.admin ? '<span class="tag info">運営</span>' : ''}${u.on ? '' : '<span class="tag bad">停止中</span>'}</span><span class="row-sub od-truncate">${esc(u.email)}${u.pw ? '' : ' · パスキーだけ'}</span></span><button type="button" class="btn sm" data-act="demo-fill" data-id="${u.id}" data-fk="df-${u.id}" aria-label="${esc(u.name)} のアカウントでログイン">ログイン</button></li>`).join('')}</ul>
    </details>
  </main></div>`;
}
function validateLogin(which) {
  const L = S.login;
  const out = {};
  if (!which || which === 'email') out.email = !L.email.trim() ? 'メールアドレスを入力してください' : !/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(L.email.trim()) ? 'メールアドレスの形が正しくありません（例: name@example.com）' : '';
  if (!which || which === 'pass') out.pass = !L.pass ? 'パスワードを入力してください' : L.pass.length < 8 ? 'パスワードは 8 文字以上です' : '';
  if ('email' in out) setErr('lg-email', out.email);
  if ('pass' in out) setErr('lg-pass', out.pass);
  return out;
}

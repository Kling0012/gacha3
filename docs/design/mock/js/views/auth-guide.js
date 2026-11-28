/* アカウント作成・パスワード・案内と決まり・使い方の体験・公開中のイベント */
'use strict';
/* ===== アカウント作成・パスワード・招待 ===== */
const ivBanner = (c) => { const x = c && invFind(c); if (!x || invErr(c)) return ''; return `<div class="invite-from od-row"><span class="kind" aria-hidden="true">${icon('gift', 'sm')}</span><span class="od-fill"><span class="row-title" style="display: block">${esc(invByName(x))}からの招待</span><span class="small muted" style="display: block">メールの確認が終わると、チケットが<span class="od-nowrap"> 1 枚</span>届きます。<br>1 枚で 2 週間、プロ（500 円）のプランを利用できます</span></span></div>`; };
function viewSignup() {
  const su = S.su;
  if (su.step === 'code') return pubShell(authCard('メールアドレスの登録', `${stepsMini(1)}
    <p class="small"><strong>${esc(su.email)}</strong> に 6 桁の確認コードを送りました。</p>${su.inv ? `<p class="small muted">確認が終わると、招待のチケットが 1 枚届きます（招待コード <span class="num">${su.inv}</span>）。</p>` : ''}
    <button type="button" class="btn" style="align-self: flex-start" data-act="mbox" data-fk="su-mbox">${icon('mail', 'sm')}受信箱（ダミー）を開く</button>
    ${field({ id: 'su-code', label: '確認コード', req: true, attrs: 'inputmode="numeric" autocomplete="one-time-code" maxlength="6" data-enter="signup-verify"', hint: '受信箱（ダミー）に届いた 6 桁の数字です' })}
    <button type="button" class="btn primary big block" data-act="signup-verify" data-fk="su-verify">確認する</button>
    <div class="od-row" style="justify-content: space-between; flex-wrap: wrap"><button type="button" class="linkish" data-act="signup-back">メールアドレスを修正</button><button type="button" class="linkish" data-act="signup-resend">コードを再送</button></div>`, ['top', 'トップへ']), true);
  return pubShell(authCard('アカウント作成', `${stepsMini(0)}
    ${ivBanner(su.inv)}
    ${field({ id: 'su-email', label: 'メールアドレス', type: 'email', req: true, value: su.email, attrs: 'autocomplete="email" inputmode="email" data-enter="signup-send"' })}
    ${field({ id: 'su-inv', label: '招待コード（任意）', value: su.inv || '', attrs: 'autocomplete="off" autocapitalize="characters" spellcheck="false" maxlength="12" class="num" data-enter="signup-send"', hint: '8 文字。ない場合は空のままで作成できます。あとから設定でも入力できます' })}
    <button type="button" class="btn primary big block" data-act="signup-send" data-fk="su-send">確認コードを送信</button>
    <p class="small muted">アカウントを作成すると、参加者に受け取りリンクを送れるようになります。今ある機能はすべて無料です。</p>
    <div class="od-row" style="justify-content: flex-end; flex-wrap: wrap"><button type="button" class="linkish" data-act="go" data-to="login">ログインはこちら</button></div>`, ['top', 'トップへ']), true);
}
function viewSignupTerms() {
  if (!S.su.verified) { S.su = { step: 'email', email: '', code: '', verified: false }; S.route = { name: 'signup' }; return viewSignup(); }
  return pubShell(authCard('アカウント作成', `${stepsMini(2)}
    <p class="small muted">${esc(S.su.email || 'name@example.com')} で作成します。${S.su.inv ? `招待コード <span class="num">${S.su.inv}</span>（${esc(invByName(invFind(S.su.inv)))}）のチケットは、作成すると届きます。` : ''}</p>
    ${field({ id: 'st-name', label: 'ユーザー名', req: true, attrs: 'autocomplete="nickname" maxlength="30"', hint: '参加者には表示されません。後で変更できます' })}
    ${field({ id: 'st-pass', label: 'パスワード', type: 'password', req: true, attrs: 'autocomplete="new-password"', hint: '8 文字以上' })}
    <div class="fld"><label class="check"><input type="checkbox" id="st-agree" aria-describedby="st-agree-e"><span><button type="button" class="linkish inline" data-act="go" data-to="terms">利用規約</button>と<button type="button" class="linkish inline" data-act="go" data-to="privacy">プライバシーポリシー</button>に同意する</span></label><p id="st-agree-e" class="ferr" hidden></p></div>
    <button type="button" class="btn primary big block" data-act="signup-done" data-fk="st-done">アカウント作成</button>`, ['signup', '戻る']), true);
}
function viewForgot() {
  return pubShell(authCard('パスワードを忘れた', S.fgSent ? `
    <p class="okline">${icon('check', 'sm')}再設定のメールを送りました</p>
    <p class="small"><strong>${esc(S.fgEmail)}</strong> に届いたメールのリンクから、新しいパスワードを設定してください。届かない場合は迷惑メールのフォルダも確認してください。</p>
    <button type="button" class="btn primary big block" data-act="mbox" data-fk="fg-next">${icon('mail', 'sm')}受信箱（ダミー）を開く</button>
    <p class="hint">登録されていないメールアドレスには届きません。</p>
    <button type="button" class="linkish" style="align-self: flex-start" data-act="forgot-again">別のメールアドレスで送る</button>` : `
    <p class="small muted">登録したメールアドレスに、パスワードを再設定するためのリンクを送ります。</p>
    ${field({ id: 'fg-email', label: 'メールアドレス', type: 'email', req: true, value: S.fgEmail, attrs: 'autocomplete="email" inputmode="email" data-enter="forgot-send"' })}
    <button type="button" class="btn primary big block" data-act="forgot-send" data-fk="fg-send">再設定のリンクを送る</button>`), true);
}
function viewReset() {
  const u = S.rs && DB.users.find((x) => x.id === S.rs.uid);
  if (!u || !u.reset) return pubShell(authCard('パスワードの再設定', `<p class="small">再設定のリンクが正しくないか、もう使われています。もう一度メールを送ってください。</p>
    <button type="button" class="btn primary big block" data-act="go" data-to="forgot" data-fk="rs-again">再設定のメールを送る</button>`, ['login', 'ログインへ']), true);
  return pubShell(authCard('パスワードの再設定', `
    <p class="small muted">${esc(u.email)} のパスワードを再設定します。メールに書かれた認証コードを入力してください。</p>
    ${field({ id: 'rs-code', label: '認証コード', req: true, attrs: 'inputmode="numeric" autocomplete="one-time-code" maxlength="6"' })}
    ${field({ id: 'rs-pass', label: '新しいパスワード', type: 'password', req: true, attrs: 'autocomplete="new-password" data-enter="reset-done"', hint: '8 文字以上' })}
    <button type="button" class="btn primary big block" data-act="reset-done" data-fk="rs-done">変更してログイン</button>`, ['forgot', '戻る']), true);
}
/* ===== 案内・決まり ===== */
const GUIDE = [
  ['g1', 'アカウントを作成する', ['トップの「ログイン」から「アカウント作成」を選び、メールアドレスを登録します。', '届いた 6 桁のコードを入力し、ユーザー名とパスワードを設定します。'], ['確認コードが届かない場合は、迷惑メールのフォルダを確認してください。']],
  ['g2', '景品ファイルを用意する', ['上のバーの「ファイル」を開き、「アップロード」からボイス・画像・動画・PDF などを追加します。一度追加したファイルは、すべてのイベントのガチャで使えます。', 'ガチャの中身の「景品を追加」で、景品ごとに「渡すファイル」を選びます。「未設定」と表示される景品は、まだファイルが選ばれていません。', '抽選すると、当たった人の受け取りページにファイルが並びます。参加者はリンクを開いて、1 つずつ、またはまとめて保存できます。配信者が 1 人ずつ送る必要はありません。'], ['フリープランの容量は 1 GB です。使用量は「ファイル」の画面の上に表示されます。足りない場合は「プラン」で追加できます。', '同じファイルをいくつの景品に使っても、容量は 1 つ分です。', 'テキストの景品（肩書き・シリアルコード・メッセージなど）は容量を使いません。どのプランでも、いくつでも作れます。「景品を追加」で渡し方を「テキスト」にします。', '大きな動画などは、' + CLOUD_EX + ' などに置き、共有リンクをテキストの景品にして渡せます。容量は使わず、受け取りページに「開く」ボタンが表示されます。', '共有リンクは「リンクを知っている全員が閲覧可」に設定してください。リンクを削除したり共有を止めたりすると、当たった人は受け取れなくなります。', '景品として登録するファイルは、配布する権利を持っているものに限ります。']],
  ['g3', 'ガチャを作成する', ['「ガチャ」の「新しいガチャ」から、プリセットを選ぶか空のガチャから作成します。', '景品・排出率・天井を設定して「有効にする」を押します。'], ['排出率の合計が 100% でなくても実行できますが、表示は合計に合わせて再計算されます。', '等級の名前は「等級」の画面で変更できます。']],
  ['g4', '配信で実行', ['「ガチャ実行」で参加者の名前を入力し、連数を選んで「抽選する」を押します。', '配信の前は「テストモード」にすると、記録を残さずに確認できます。'], ['pt から連数を出したい場合は「pt から計算する」を開きます。']],
  ['g5', '結果を渡す', ['結果の「受け取りリンクをコピー」で、参加者にリンクを送ります。', 'Discord 連携をしていれば、参加者ごとのチャンネルに自動で届きます。'], ['間違えて抽選した場合は「この抽選を取り消す」を押すと、受け取りページに表示されなくなります。']],
];
/* ボックス（景品を受け取る人）の使い方 */
const GUIDE_BOX = [
  ['b1', 'ボックスとは', ['ボックスは、配信のガチャで当たった景品をまとめて置いておく場所です。ロゴの横の「ボックス」で切り替えると、「自分の景品」の画面が開きます。', '配信者・イベント・ガチャごとに景品がまとまるので、どの配信で何が当たったかをあとから確認できます。'], ['ボックスは無料です。アカウントがなくても使えます。', '配信者の画面（ガチャ）とは別の画面です。ガチャを作らない人も、ボックスだけ使えます。']],
  ['b2', '受け取りリンクを登録する', ['配信者から届いた受け取りリンクを開き、「他のイベントの景品も一覧表示」を押すと、ボックスに取り込めます。', '「自分の景品」の「受け取りリンクを登録する」に、リンクを貼って「追加」を押しても登録できます。'], ['取り込んだリンクは、あなたのアカウント専用になります。リンクが他の人に渡っても、中身は確認できません。', '取り込んだ配信者のイベントで新しく当たった景品は、一覧に自動で追加されます。']],
  ['b3', '一覧で探す', ['左の「配信者」で、見たい配信者を選びます（狭い画面では上の「配信者」ボタンから選びます）。', '「景品を検索」に、配信者・イベント・ガチャ・景品の名前を入力すると絞り込めます。'], ['一覧の上に、配信者・イベント・景品の数が表示されます。']],
  ['b4', '景品を受け取る', ['景品の行を押すと、受け取りページが開きます。ファイルの景品は 1 つずつ、またはまとめて保存できます。', 'テキストの景品（肩書き・シリアルコード・メッセージなど）は、コピーボタンで文字をコピーします。', '「配信者から発送」と表示される景品は、配信者が別に送ります。'], ['受け取りリンクに期限はありません。いつでも開いて、もう一度保存できます。', '「準備中」と表示される景品は、配信者がまだファイルを用意していません。']],
  ['b5', 'どの端末でも見る', ['ログインすると、ボックスの一覧がアカウントに保存され、スマートフォンでもパソコンでも同じ一覧を確認できます。'], ['ログインしていない場合は、登録したリンクはこの端末だけに保存されます。ブラウザのデータを消すと一覧も消えます（リンクそのものは使えます）。']],
];
/* ===== 使い方ページの体験（操作して覚える）。練習用で、データには保存しない ===== */
const PRAC_Z = [
  { id: 'w', name: '壁紙', ic: 'image', kind: '画像', tag: 'sr', act: '保存', aic: 'download', msg: '画像を端末に保存します（練習のため保存はしません）。' },
  { id: 'v', name: 'お礼ボイス', ic: 'music', kind: '音声', tag: 'ssr', act: '保存', aic: 'download', msg: '音声を再生・保存できます（練習のため保存はしません）。' },
  { id: 'c', name: 'シリアルコード', ic: 'key', kind: 'テキスト', tag: 'n', act: 'コピー', aic: 'copy', msg: '文字をコピーして使います（練習のためコピーはしません）。' },
  { id: 'l', name: '配信の録画', ic: 'link', kind: 'リンク · drive.google.com', tag: 'r', act: '開く', aic: 'ext', msg: '共有リンクを新しいタブで開きます（練習のため開きません）。容量は使いません。' },
];
const PRAC_RATE = { ssr: 3, sr: 12, r: 35, n: 50 };
const PRAC_G_T = ['景品を登録', '排出率を決める', '抽選する', '受け取りページを確認'];
const PRAC_B_T = ['受け取りリンクを登録', 'ボックスに入る', '配信者で絞り込む'];
const PR_WHY = ['景品を 2 つ以上追加してください', '合計を 100% にしてください', '1 回以上抽選してください', '受け取りのボタンを 1 つ押してください'];
const PB_WHY = ['リンクを入れて「追加」を押してください', '', '配信者を 1 人選んでください'];
const PRAC_LINK = 'https://gachabox.example/r/K7QX2M9P';
const PRAC_OLD = { s: 'みなと', ev: '夏の記念配信', z: [['壁紙 夏', 'sr', 'image'], ['ありがとうメッセージ', 'n', 'copy']] };
const PRAC_NEW = { s: 'ことり', ev: '11月 誕生日配信', z: [['お礼ボイス', 'ssr', 'music'], ['配信の録画', 'r', 'link'], ['シリアルコード', 'n', 'key']] };
const pracNew = () => ({
  g: { i: 0, on: {}, tag: Object.fromEntries(PRAC_Z.map((z) => [z.id, z.tag])), rate: { ...PRAC_RATE }, draws: [], last: [], tried: {}, msg: '' },
  b: { i: 0, link: '', err: '', added: false, who: 'all' },
});
const PR = () => (S.prac ||= pracNew());
const prT = (id) => TAGS0.find((t) => t.id === id) || TAGS0[TAGS0.length - 1];
const prRar = (id) => { const t = prT(id); return '<span class="rar" style="--tc: ' + esc(t.color) + '">' + esc(t.name) + '</span>'; };
const prSel = (g) => PRAC_Z.filter((z) => g.on[z.id]);
const prTags = (g) => TAGS0.filter((t) => prSel(g).some((z) => g.tag[z.id] === t.id));
const prSum = (g) => prTags(g).reduce((a, t) => a + (Number(g.rate[t.id]) || 0), 0);
const prOk = (g, i) => (i === 0 ? prSel(g).length >= 2 : i === 1 ? Math.abs(prSum(g) - 100) < 0.01 : i === 2 ? g.draws.length > 0 : i === 3 ? Object.keys(g.tried).length > 0 : true);
const pbOk = (b, i) => (i === 0 ? b.added : i === 2 ? b.who !== 'all' : true);
const r1 = (v) => Math.round(v * 10) / 10;
function prDraw(g, n) {
  const ts = prTags(g); const sum = prSum(g); const out = [];
  for (let k = 0; k < n; k++) {
    let x = Math.random() * sum; let t = ts[ts.length - 1];
    for (const y of ts) { x -= Number(g.rate[y.id]) || 0; if (x < 0) { t = y; break; } }
    const zs = prSel(g).filter((z) => g.tag[z.id] === t.id); out.push(zs[Math.floor(Math.random() * zs.length)].id);
  }
  g.last = out; g.draws.push(...out);
}
function prFit(g) {
  const ts = prTags(g); const sum = prSum(g); let acc = 0;
  ts.forEach((t, k) => { const w = sum > 0 ? (Number(g.rate[t.id]) || 0) / sum : 1 / ts.length; const v = k === ts.length - 1 ? r1(100 - acc) : r1(w * 100); g.rate[t.id] = v; acc += v; });
}
function prOut(g) {
  const sum = r1(prSum(g)); const ok = Math.abs(sum - 100) < 0.01;
  const head = ok ? '<p class="small prac-ok">' + icon('check', 'sm') + '<span>合計 <b class="num">100%</b>。このまま抽選できます。</span></p>'
    : '<p class="small prac-ng">' + icon('alert', 'sm') + '<span>合計 <b class="num">' + sum + '%</b>（' + (sum < 100 ? '100% まであと ' + r1(100 - sum) + '%' : '100% を ' + r1(sum - 100) + '% 超えています') + '）</span><button type="button" class="linkish inline" data-act="prac" data-op="fit" data-fk="pr-fit">比率を保って 100% に合わせる</button></p>';
  const rows = prTags(g).map((t) => { const p = Math.min(1, Math.max(0, (Number(g.rate[t.id]) || 0) / 100)); const q = 1 - Math.pow(1 - p, 11);
    return '<li class="sim-row">' + prRar(t.id) + '<span class="bar" aria-hidden="true"><i style="--w: ' + Math.max(q * 100, 1) + '%; --c: ' + esc(t.color) + '"></i></span><span class="num">' + pct(q) + '</span></li>'; }).join('');
  return head + '<p class="small muted">11 連抽選した場合に、それぞれの等級が 1 つ以上出る確率</p><ul class="od-stack sim">' + rows + '</ul>';
}
function prStep(g) {
  const q = (n, t, b) => '<div class="prac-q"><h3 id="prac-t" tabindex="-1"><span class="num">' + n + '.</span> ' + t + '</h3><p class="small muted">' + b + '</p></div>';
  if (g.i === 0) return q(1, '景品を登録', '景品を 2 つ以上追加し、それぞれに等級を付けます。実際の画面では、ガチャの中身の「景品を追加」から、ファイル・テキスト・共有リンクを登録します。')
    + '<ul class="prac-list">' + PRAC_Z.map((z) => { const on = !!g.on[z.id];
      return '<li class="' + (on ? 'on' : '') + '"><span class="kind" aria-hidden="true">' + icon(z.ic, 'sm') + '</span><span class="row-main"><span class="row-title">' + z.name + '</span><span class="row-sub small muted">' + z.kind + '</span></span>'
        + '<label class="sr-only" for="pr-tag-' + z.id + '">' + z.name + 'の等級</label><select id="pr-tag-' + z.id + '" class="prac-sel" data-in="pr-tag" data-id="' + z.id + '" data-fk="pr-tag-' + z.id + '"' + (on ? '' : ' disabled') + '>' + TAGS0.map((t) => '<option value="' + t.id + '"' + (g.tag[z.id] === t.id ? ' selected' : '') + '>' + esc(t.name) + '</option>').join('') + '</select>'
        + '<button type="button" class="btn sm' + (on ? '' : ' primary') + ' prac-pick" data-act="prac" data-op="pick" data-id="' + z.id + '" data-fk="pr-pick-' + z.id + '" aria-pressed="' + on + '">' + (on ? icon('check', 'sm') + '追加済み' : icon('plus', 'sm') + '追加') + '</button></li>'; }).join('') + '</ul>'
      + '<p class="small muted num">追加した景品 ' + prSel(g).length + ' / ' + PRAC_Z.length + '</p>';
  if (g.i === 1) return q(2, '排出率を決める', '等級ごとの排出率を、合計が 100% になるように入力します。同じ等級の景品は同じ確率で出ます。下の確率は入力に合わせて変わります。')
    + '<div class="prac-rates">' + prTags(g).map((t) => '<div class="prac-rate"><label for="pr-rate-' + t.id + '">' + prRar(t.id) + '<span class="sr-only">の排出率</span></label><span class="prac-in"><input id="pr-rate-' + t.id + '" type="number" inputmode="decimal" min="0" max="100" step="0.5" value="' + esc(g.rate[t.id]) + '" data-in="pr-rate" data-id="' + t.id + '" data-fk="pr-rate-' + t.id + '"><span>%</span></span><span class="small muted od-truncate">' + prSel(g).filter((z) => g.tag[z.id] === t.id).map((z) => z.name).join('・') + '</span></div>').join('') + '</div>'
      + '<div id="prac-out" class="prac-out" aria-live="polite">' + prOut(g) + '</div>';
  if (g.i === 2) {
    const tally = prTags(g).map((t) => t.name + ' ' + g.draws.filter((id) => g.tag[id] === t.id).length).join(' · ');
    return q(3, '抽選する', '「1 連」か「11 連」を押して抽選します。実際の画面では、参加者を選んでから回数を決めて抽選し、結果は受け取りリンクや Discord で当たった人に届きます。')
      + '<div class="od-cluster"><button type="button" class="btn primary" data-act="prac" data-op="draw" data-n="1" data-fk="pr-d1">' + icon('play', 'sm') + '1 連</button><button type="button" class="btn primary" data-act="prac" data-op="draw" data-n="11" data-fk="pr-d11">' + icon('play', 'sm') + '11 連</button>' + (g.draws.length ? '<span class="small muted num">これまで ' + g.draws.length + ' 回（' + tally + '）</span>' : '') + '</div>'
      + '<div aria-live="polite">' + (g.last.length ? '<ul class="prac-res">' + g.last.map((id, k) => { const z = PRAC_Z.find((x) => x.id === id);
        return '<li style="--d: ' + k * 45 + 'ms">' + prRar(g.tag[id]) + '<span class="small od-truncate">' + z.name + '</span></li>'; }).join('') + '</ul>' : '<p class="small muted prac-empty">まだ抽選していません。</p>') + '</div>';
  }
  const won = PRAC_Z.filter((z) => g.draws.includes(z.id)).sort((a, b) => TAGS0.indexOf(prT(g.tag[a.id])) - TAGS0.indexOf(prT(g.tag[b.id])));
  return q(4, '受け取りページを確認', '当たった人が受け取りリンクを開くと、次のように表示されます。ボタンを押して、受け取り方を確認してください。')
    + '<div class="prac-rcv"><p class="small muted">練習の配信 · 受け取りページ</p><p class="row-title">あなた さんの景品</p><ul class="prac-list">' + won.map((z) => { const n = g.draws.filter((id) => id === z.id).length;
      return '<li class="' + (g.tried[z.id] ? 'on' : '') + '"><span class="kind" aria-hidden="true">' + icon(z.ic, 'sm') + '</span><span class="row-main"><span class="row-title">' + prRar(g.tag[z.id]) + ' ' + z.name + '</span><span class="row-sub small muted num">' + z.kind + (n > 1 ? ' · ' + n + ' 個' : '') + '</span></span><button type="button" class="btn sm" data-act="prac" data-op="try" data-id="' + z.id + '" data-fk="pr-try-' + z.id + '">' + icon(z.aic, 'sm') + z.act + '</button></li>'; }).join('') + '</ul></div>'
    + '<p class="small' + (g.msg ? ' prac-ok' : ' muted') + '" aria-live="polite">' + (g.msg ? icon('check', 'sm') + '<span>' + g.msg + '</span>' : '') + '</p>';
}
function pbGroup(x, isNew) {
  return '<div class="prac-grp"><p class="od-row small"><span class="row-title">' + x.s + '</span><span class="muted od-fill od-truncate">' + x.ev + '</span>' + (isNew ? '<span class="tag ok"><span class="dot"></span>追加しました</span>' : '') + '</p><ul class="prac-list">'
    + x.z.map(([n, t, ic]) => '<li class="' + (isNew ? 'on' : '') + '"><span class="kind" aria-hidden="true">' + icon(ic, 'sm') + '</span><span class="row-main"><span class="row-title">' + n + '</span></span>' + prRar(t) + '</li>').join('') + '</ul></div>';
}
function pbStep(b) {
  const q = (n, t, x) => '<div class="prac-q"><h3 id="prac-t" tabindex="-1"><span class="num">' + n + '.</span> ' + t + '</h3><p class="small muted">' + x + '</p></div>';
  if (b.i === 0) return q(1, '受け取りリンクを登録', '配信者から届いた受け取りリンクを貼り付けて「追加」を押します。練習用のリンクは「例のリンクを入れる」で入力できます。')
    + '<div class="prac-link"><span class="small muted">練習用のリンク</span><code class="num">' + PRAC_LINK + '</code><button type="button" class="btn sm" data-act="prac" data-op="fill" data-fk="pr-fill">例のリンクを入れる</button></div>'
    + '<div class="fld"><label for="pr-link">受け取りリンク</label><div class="prac-add"><input id="pr-link" type="url" value="' + esc(b.link) + '" placeholder="https://…/r/…" data-in="pr-link" data-fk="pr-link" autocomplete="off"' + (b.err ? ' aria-invalid="true"' : '') + ' aria-describedby="pr-link-msg"><button type="button" class="btn primary" data-act="prac" data-op="add" data-fk="pr-add">追加</button></div><p class="hint" id="pr-link-msg">' + esc(b.err) + '</p></div>';
  if (b.i === 1) return q(2, 'ボックスに入る', 'リンクのイベントの景品が、配信者ごとにボックスに入りました。受け取りページを開き直さなくても、ここからいつでも見返せます。') + pbGroup(PRAC_NEW, true) + pbGroup(PRAC_OLD, false);
  const sw = (k, l) => '<button type="button" class="sw" data-act="prac" data-op="who" data-id="' + k + '" data-fk="pr-who-' + k + '" aria-pressed="' + (b.who === k) + '">' + l + '</button>';
  const list = [[PRAC_NEW, true], [PRAC_OLD, false]].filter(([x]) => b.who === 'all' || x.s === b.who);
  return q(3, '配信者で絞り込む', '配信者を選ぶと、その配信者の景品だけを表示します。景品が増えても、探したい景品をすぐに見つけられます。')
    + '<div class="side-sw" role="group" aria-label="配信者">' + sw('all', 'すべて') + sw(PRAC_NEW.s, PRAC_NEW.s) + sw(PRAC_OLD.s, PRAC_OLD.s) + '</div>'
    + '<div class="stack-md" aria-live="polite">' + list.map(([x, n]) => pbGroup(x, n)).join('') + '</div>';
}
function pracDone(box) {
  const cta = box ? '<button type="button" class="btn primary" data-act="go" data-to="me">' + icon('box', 'sm') + '自分の景品を開く</button>'
    : S.uid ? '<button type="button" class="btn primary" data-act="go" data-to="lib">' + icon('gift', 'sm') + 'ガチャ一覧を開く</button>'
    : '<button type="button" class="btn" data-act="try">登録せずに試用</button><button type="button" class="btn primary" data-act="go" data-to="signup">アカウント作成</button>';
  return '<div class="prac-done"><span class="prac-done-ic" aria-hidden="true">' + icon('check') + '</span><h3 id="prac-t" tabindex="-1">体験を終えました</h3><p class="small muted">'
    + (box ? '受け取りリンクを登録すると、配信者・イベントごとに景品がボックスに入ります。アカウントがなくても使えます。' : '景品の登録・排出率・抽選・受け取りの流れは、実際の画面でも同じです。' + (S.uid ? '' : 'アカウントがなくても、抽選までは試用できます。'))
    + '</p><div class="od-cluster">' + cta + '<button type="button" class="btn quiet" data-act="prac" data-op="reset" data-fk="pr-again">もう一度試す</button></div></div>';
}
function pracHTML() {
  const box = S.guideTab === 'box'; const st = box ? PR().b : PR().g; const names = box ? PRAC_B_T : PRAC_G_T;
  const done = st.i >= names.length; const ok = !done && (box ? pbOk(st, st.i) : prOk(st, st.i));
  const steps = '<ol class="prac-steps" style="--n: ' + names.length + '" aria-label="体験の進み具合">' + names.map((t, k) => '<li class="' + (k < st.i ? 'done' : '') + '"' + (k === st.i ? ' aria-current="step"' : '') + '><span class="num">' + (k + 1) + '</span> ' + t + '</li>').join('') + '</ol>';
  const foot = done ? '' : '<div class="prac-f">' + (st.i > 0 ? '<button type="button" class="btn quiet" data-act="prac" data-op="prev" data-fk="pr-prev">' + icon('chevL', 'sm') + '戻る</button>' : '')
    + '<span class="od-fill small muted" id="prac-why">' + (ok ? '' : esc((box ? PB_WHY : PR_WHY)[st.i])) + '</span>'
    + '<button type="button" class="btn primary" data-act="prac" data-op="next" data-fk="pr-next"' + (ok ? '' : ' disabled') + '>' + (st.i === names.length - 1 ? '完了' : '次へ') + icon('chevR', 'sm') + '</button></div>';
  return '<section class="card prac" aria-labelledby="prac-h"><div class="card-h"><h2 id="prac-h" tabindex="-1">' + icon('play', 'sm') + '操作して覚える</h2><span class="tag">練習用 · 保存されません</span><span class="od-fill"></span>'
    + (st.i > 0 && !done ? '<button type="button" class="btn sm quiet" data-act="prac" data-op="reset" data-fk="pr-reset">最初から</button>' : '') + '</div>'
    + '<div class="card-b stack-md">' + (box ? '<p class="small muted">景品を受け取る人の操作を、3 段階で試せます。</p>' : '<p class="small muted">配信する人の操作を、4 段階で試せます。実際のガチャやファイルは変わりません。</p>') + steps + (done ? pracDone(box) : box ? pbStep(st) : prStep(st)) + foot + '</div></section>';
}
function pracUpd(move) {
  const w = $('#prac'); if (!w) return;
  const fk = document.activeElement && document.activeElement.dataset ? document.activeElement.dataset.fk : null;
  w.innerHTML = pracHTML();
  const t = $('#prac-t');
  const el = move ? t : fk ? (w.querySelector('[data-fk="' + CSS.escape(fk) + '"]:not(:disabled)') || t) : null;
  if (el) el.focus({ preventScroll: true });
  if (move) { const c = w.querySelector('.prac'); if (c && c.getBoundingClientRect().top < 0) c.scrollIntoView({ block: 'start', behavior: reduced() ? 'auto' : 'smooth' }); }
}
function pracSync() {
  const g = PR().g; const o = $('#prac-out'); if (o) o.innerHTML = prOut(g);
  const ok = prOk(g, g.i); const n = $('[data-fk="pr-next"]'); if (n) n.disabled = !ok; const y = $('#prac-why'); if (y) y.textContent = ok ? '' : PR_WHY[g.i];
}
function viewGuide() {
  const box = S.guideTab === 'box'; const G = box ? GUIDE_BOX : GUIDE; const tid = box ? 'box' : 'main';
  const tab = (k, l, ic) => `<button type="button" class="sw" data-act="guide-tab" data-tab="${k}" data-fk="gt-${k}" aria-pressed="${(k === 'box') === box}">${icon(ic, 'sm')}${l}</button>`;
  return pubShell(`<div class="doc-grid">
    <nav class="card toc" aria-label="目次"><p class="nav-lbl">目次（${box ? 'ボックス' : 'ガチャ'}）</p><ol><li><button type="button" class="nav-btn" data-act="scroll" data-target="prac-h"><span class="muted" aria-hidden="true">${icon('play', 'sm')}</span>操作して覚える</button></li>${G.map(([id, t], i) => `<li><button type="button" class="nav-btn" data-act="scroll" data-target="${id}-h"><span class="num muted">${i + 1}</span>${t}</button></li>`).join('')}</ol></nav>
    <article class="doc">
      <p class="kicker">ヘルプ</p>
      <h1 tabindex="-1">使い方</h1>
      <div class="side-sw guide-tabs" role="group" aria-label="説明する画面">${tab('gacha', 'ガチャ（配信する人）', 'gift')}${tab('box', 'ボックス（受け取る人）', 'box')}</div>
      <p class="lead">${box ? '配信のガチャで当たった景品を、ボックスにまとめて受け取る手順です。受け取りリンクを登録しておけば、配信者・イベントごとにいつでも見返せます。' : 'アカウント作成から景品の登録、ガチャの作成、配信での抽選、結果の確認までの手順です。景品のファイルを先に置いておけば、当たった人が自分で受け取ります。'}</p>
      <div id="prac">${pracHTML()}</div>
      <div class="card card-b od-row" style="flex-wrap: wrap; --od-gap: var(--s4)"><div class="od-fill" style="flex-basis: 240px"><p class="row-title">画面上で使い方を表示</p><p class="small muted">実際の画面上で、操作箇所を強調表示しながら順に説明します。${box ? `「自分の景品」の画面で ${TOURS.box.length} 段階、1 分ほどです。` : `ガチャの画面から、ガチャを作成して抽選するまで ${TOURS.main.length} 段階、5 分ほどです。`}${!box && !S.uid ? 'ログインしていない場合は、試用の状態で始まります。' : ''}${DB.tour.done[tid] ? '（一度見終えています）' : ''}</p></div><button type="button" class="btn primary" data-act="tour" data-id="${tid}" data-fk="guide-tour">${icon('play', 'sm')}${DB.tour.cur?.id === tid ? '使い方の続きを表示' : '画面上で使い方を表示'}</button></div>
      ${G.map(([id, t, todo, trip], i) => `<section aria-labelledby="${id}-h" class="doc-sec"><h2 id="${id}-h" tabindex="-1"><span class="step-n num">${i + 1}</span>${t}</h2>
        <h3>手順</h3><ol>${todo.map((x) => `<li>${x}</li>`).join('')}</ol>
        <h3>注意点</h3><ul>${trip.map((x) => `<li>${x}</li>`).join('')}</ul></section>`).join('')}
      ${box ? `<div class="card card-b od-row doc-cta" style="flex-wrap: wrap; --od-gap: var(--s4)"><div class="od-fill" style="flex-basis: 240px"><p class="row-title">ボックスを開く</p><p class="small muted">アカウントがなくても、受け取りリンクを登録できます。</p></div><button type="button" class="btn primary" data-act="go" data-to="me">${icon('box', 'sm')}自分の景品を開く</button></div>`
        : '<div class="card card-b od-row doc-cta" style="flex-wrap: wrap; --od-gap: var(--s4)"><div class="od-fill" style="flex-basis: 240px"><p class="row-title">作成を始める</p><p class="small muted">アカウントなしでも、抽選までは試用できます。</p></div><button type="button" class="btn" data-act="try">登録せずに試用</button><button type="button" class="btn primary" data-act="go" data-to="signup">アカウント作成</button></div>'}
    </article></div>`);
}
const TERMS = [
  ['この規約について', ['この規約は、ガチャボックス（以下「本サービス」）を使う場合の決まりです。アカウントを作成した時点で、この規約に同意したものとします。']],
  ['アカウント', ['アカウントは 1 人 1 つまでです。パスワードやパスキーは自分で管理してください。', '他の人にアカウントを貸したり、売ったりしてはいけません。']],
  ['景品とファイル', ['景品として登録するファイルは、自分が配布する権利を持っているものに限ります。', '受け取りリンクを知っている人は景品を開けます。リンクを停止したい場合は、参加者の画面から停止してください。']],
  ['禁止事項', ['法律や公序良俗に反する使い方。', '本サービスや他の利用者に迷惑をかける使い方。', '賭博にあたる使い方。pt を現金や換金できるものと交換することはできません。']],
  ['料金', ['今ある機能はすべて無料です。有料プランの料金は、プランの画面に出ている金額です。']],
  ['招待とチケット', ['招待を受けられるのは 1 アカウント 1 回だけです。アカウントを削除して作り直しても、もう一度は受けられません。', 'チケットは 1 枚で 2 週間、プロのプランを利用できます。期限はありません。']],
  ['変更と終了', ['この規約は変更されることがあります。重要な変更は、サイトの中でお知らせします。']],
];
const PRIVACY = [
  ['取得する情報', ['メールアドレス、ユーザー名、ログインの記録。', '配信者が登録した参加者の名前、抽選の記録、景品ファイル。']],
  ['使い方', ['ログインと本サービスの提供のため。', 'お問い合わせへの回答と、不正な使い方を防ぐため。']],
  ['第三者への提供', ['法律で決められた場合を除き、本人の同意なく第三者に渡すことはありません。', 'Discord 連携をした場合は、送り先のチャンネルに抽選結果と受け取りリンクを送ります。']],
  ['保存する期間', ['アカウントを削除すると、関係するデータはすべて削除されます。受け取りリンクも開けなくなります。', '招待を受けたアカウントを削除した場合は、同じ招待をもう一度受けられないように、メールアドレスから作った元に戻せない値（ハッシュ）だけを残します。']],
  ['お問い合わせ', ['このポリシーについての質問は、サイトのお問い合わせ窓口までお送りください。']],
];
function viewDoc(title, list) {
  return pubShell(`<div class="doc-grid">
    <nav class="card toc" aria-label="目次"><p class="nav-lbl">目次</p><ol>${list.map(([t], i) => `<li><button type="button" class="nav-btn" data-act="scroll" data-target="doc-${i}"><span class="num muted">${i + 1}</span>${t}</button></li>`).join('')}</ol></nav>
    <article class="doc">
      <h1 tabindex="-1">${title}</h1>
      <p class="small muted">最終更新 2026 年 11 月 1 日</p>
      ${list.map(([t, ps], i) => `<section class="doc-sec"><h2 id="doc-${i}" tabindex="-1">${i + 1}. ${t}</h2>${ps.length > 1 ? `<ul>${ps.map((x) => `<li>${x}</li>`).join('')}</ul>` : `<p>${ps[0]}</p>`}</section>`).join('')}
    </article></div>`);
}

/* ===== 公開中のイベント ===== */
function pubProjects() {
  const mine = S.data.projects.filter((p) => p.shared).map((p) => ({ id: p.id, name: p.name, streamer: p.streamer, desc: '', members: projStats(p).members,
    gachas: p.gachas.filter((g) => g.status === 'open').map((g) => useTags(p, () => { const sum = rateSum(g) || 1; return { name: g.name, price: priceText(g), rolls: live(p).filter((d) => d.gid === g.id).reduce((a, d) => a + d.n, 0), ended: false, rates: TAGS.map((t) => [t, g.prizes.filter((z) => z.tag === t.id).reduce((a, z) => a + z.rate, 0) / sum]).filter((r) => r[1] > 0) }; })) }));
  return [...mine, ...PUB_EXTRA];
}
function exploreList() {
  const q = S.exQ.trim();
  const list = pubProjects().filter((x) => !q || x.name.includes(q) || x.streamer.includes(q));
  if (!list.length) return `<div class="card empty">${icon('search')}<p class="muted small">「${esc(q)}」に当てはまるイベントはありません。</p></div>`;
  const sh = list.slice(0, LIM('ex', 30));
  return `<ul class="grid-cards">${sh.map((x) => `<li><button type="button" class="card pcard" data-act="go" data-to="pubproj" data-id="${x.id}" data-fk="ex-${x.id}">
    <span class="pcard-name od-truncate">${esc(x.name)}</span><span class="small muted">配信者: ${esc(x.streamer)}</span>
    <span class="small num">ガチャ ${x.gachas.length} · 参加者 ${num(x.members)}${x.desc ? ` · ${esc(x.desc)}` : ''}</span></button></li>`).join('')}</ul>${list.length > 30 ? moreBar('ex', sh.length, list.length, 30) : ''}`;
}
function viewExplore() {
  return pubShell(`<div class="ph"><div class="ph-t">${backBtn('top', 'トップへ')}<h1 tabindex="-1">公開中のイベント</h1><p class="muted">配信者が公開しているガチャと排出率を確認できます。</p></div></div>
    <div class="stack-lg"><div class="fld" style="max-width: 420px"><label for="ex-q">イベントを検索</label><input id="ex-q" type="search" placeholder="名前で検索" value="${esc(S.exQ)}" data-in="ex-q" autocomplete="off"></div>
    <div id="exlist">${exploreList()}</div></div>`);
}
function viewPubProj() {
  const x = pubProjects().find((y) => y.id === S.route.id);
  if (!x) return pubShell(`<div class="card empty">${icon('alert')}<p class="row-title">このイベントは公開されていません</p>${backBtn('explore', '公開中のイベントへ')}</div>`);
  return pubShell(`<div class="ph"><div class="ph-t">${backBtn('explore', '公開中のイベントへ')}<h1 tabindex="-1" class="od-keep">${esc(x.name)}</h1><p class="muted">配信者: ${esc(x.streamer)}${x.desc ? ` · ${esc(x.desc)}` : ''}</p></div></div>
    <section aria-labelledby="pg-h" class="stack-md"><h2 id="pg-h">ガチャ</h2>
    <ul class="grid-cards">${x.gachas.map((g, i) => `<li class="card"><div class="card-h"><h3 class="od-truncate" style="font-size: var(--text-md)">${esc(g.name)}</h3>${g.ended ? '<span class="tag">終了</span>' : '<span class="tag ok"><span class="dot"></span>有効</span>'}</div>
      <div class="card-b stack-md"><p class="small num">${esc(g.price)} · これまで ${num(g.rolls)} 回</p>
      <div><p class="lbl" style="margin-bottom: var(--s2)">排出率</p><ul class="od-stack sim">${g.rates.map(([t, r]) => `<li class="sim-row">${rar(t)}<span class="bar" aria-hidden="true"><i style="--w: ${Math.max(r * 100, 1)}%; --c: ${esc(tagOf(t)?.color || '#64748b')}"></i></span><span class="num">${pct(r)}</span></li>`).join('')}</ul></div></div></li>`).join('')}</ul></section>`);
}

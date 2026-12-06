/* 画面の上の案内（初めての人・ガイドから） */
'use strict';
/* ===== 画面の上の案内（初めての人・ガイドから） ===== */
/* 操作箇所だけを強調表示し、横の吹き出しで説明する。実際に操作すると次へ進む。
   見たか・どこまで進んだかは DB.tour に持つ（デモではこのブラウザ。本番はアカウントごと） */
const TOUR_NAME = { imp: 'ボックスにインポート', box: 'ボックスの使い方', files: 'ファイルの使い方', main: '基本の流れ', gachas: 'イベントのガチャの使い方', gacha: 'ガチャの中身の使い方', run: 'ガチャ実行画面の使い方', members: '参加者の使い方', history: '履歴の使い方' };
const tctx = () => DB.tour.cur.ctx || (DB.tour.cur.ctx = {});
const tGacha = () => ['gacha', { gid: tctx().gid }];
/* ファイルの使い方で開くガチャ（未設定の景品があるガチャを優先） */
function fgPrep() { const c = tctx(); const x = needFileList()[0] || mine().flatMap((p) => p.gachas.map((g) => ({ p, g })))[0]; if (x) { c.pid = x.p.id; c.gid = x.g.id; } }
const TOURS = {
  imp: [
    { at: ['me'], go: () => ['me'], sel: 'section[aria-labelledby="ma-h"]', t: 'リンクを入れました', b: '受け取りページのリンクを「受け取りリンク」の欄に入れました。「追加」を押すと、このイベントの景品がボックスに入ります。' },
  ],
  box: [
    { at: ['me'], go: () => ['me'], sel: 'h1', t: 'ボックス', b: '配信のガチャで当たった景品を、まとめて置いておく場所です。配信者・イベント・ガチャごとに並ぶので、あとから見返せます。' },
    { at: ['me'], go: () => ['me'], sel: 'section[aria-labelledby="ma-h"]', t: '受け取りリンクを登録する', b: '配信者から届いた受け取りリンクを貼って「追加」を押します。受け取りページの「他のイベントの景品も一覧表示」からも取り込めます。' },
    { at: ['me'], go: () => ['me'], sel: ['.me-side-card', '.me-mpick'], t: '配信者を選ぶ', b: '景品をくれた配信者の一覧です。選ぶと、その配信者の景品だけを表示します。' },
    { at: ['me'], go: () => ['me'], sel: '.me2-tools', t: '景品を検索', b: '配信者・イベント・ガチャ・景品の名前で絞り込めます。' },
    { at: ['me'], go: () => ['me'], sel: '#me-list', t: '景品の一覧', b: '景品を押すと受け取りページが開きます。ファイルは保存、テキストの景品はコピーで受け取ります。リンクに期限はありません。' },
    { t: 'どの端末でも同じ一覧', b: 'ログインすると、ボックスの一覧がアカウントに保存され、別の端末でも確認できます。ログインしていない場合は、この端末だけに保存されます。' },
  ],
  files: [
    { at: ['files'], go: () => ['files'], sel: '.fguide', t: 'ファイル景品のしくみ', b: 'ガチャボックスでは、景品のファイルを先に置いておくだけで、当たった人が自分で受け取ります。配信のあとに 1 人ずつ送る作業はいりません。' },
    { at: ['files'], go: () => ['files'], sel: '[data-fk="upload"]', t: 'アップロード', b: 'ボイス・画像・動画・PDF などを追加します。置いたファイルは、すべてのイベントのガチャで使えます。' },
    { at: ['files'], go: () => ['files'], sel: 'section.meter', t: '容量', b: '置いたファイルの合計です。同じファイルをいくつの景品に使っても 1 つ分として数えます。テキストの景品（肩書き・シリアルコード・共有リンクなど）は容量を使わないので、いくつでも作れます。大きなファイルは、クラウドストレージの共有リンクをテキストの景品にすれば容量を使わずに渡せます。足りない場合は「プランを表示」から追加できます。' },
    { at: ['files'], go: () => ['files'], sel: ['#flist', '.stack-lg > .card.empty'], t: 'ファイルの一覧', b: 'どの景品に使われているかも表示します。種類や名前で絞り込み、「選択」でまとめて削除できます。' },
    { at: ['gacha'], prep: fgPrep, go: tGacha, goLbl: 'ガチャの中身を開く', sel: 'section[aria-labelledby="pz-h"]', t: '景品に割り当てる', b: '「景品を追加」で、渡すファイルを選びます。「未設定」と表示される景品は、まだファイルが選ばれていません。' },
    { t: '当たった人が自分で受け取る', b: '抽選すると、当たった人ごとの受け取りページにファイルが並びます。受け取りリンクを送れば配り終わりです。リンクに期限はなく、参加者はまとめて保存もできます。' },
  ],
  main: [
    { at: ['lib'], go: () => ['lib'], sel: '[data-fk="hn-lib"]', t: 'ガチャの画面', b: '上のバーの「ガチャ」で、この画面が開きます。イベントに追加しない単体のガチャも、イベントのガチャも、すべてここに表示されます。' },
    { at: ['lib'], go: () => ['lib'], sel: 'section.lib-tools', t: '検索・絞り込む', b: 'ガチャ名やイベント名で検索したり、イベント・有効／無効で絞ったりできます。数が多くなっても、ここから目当てのガチャへ行けます。' },
    { at: ['lib'], go: () => ['lib'], sel: '[data-fk="new-gacha"]', click: true, t: 'ガチャを作成する', b: '最初にガチャを作成します。「新しいガチャ」を押してください。' },
    { at: ['lib'], dlg: 'ng-name', back: 2, t: 'プリセットから始める', b: '「プリセット」を選ぶと、景品の仮置きと排出率が入った状態で始められます。1 つ選んで「作成する」を押します。ここで作成したガチャはどのイベントにも入らない「単体」になります。', fill() { const r = dlg.querySelector('[name="cs-tab"][value="preset"]'); if (r) r.click(); const q = dlg.querySelector('[name="cs-preset"][value="digital"]') || dlg.querySelector('[name="cs-preset"]'); if (q) q.click(); }, until: () => S.route.name === 'gacha', done() { tctx().gid = S.route.gid; tctx().pid = S.pid; } },
    { at: ['gacha'], go: tGacha, sel: '.ph-t', t: '作成画面', b: 'ガチャの作成画面です。上から順に設定します。最上部では名前と、1 回・セットあたりの pt を設定します。プリセットの値が初期値として入っています。' },
    { at: ['gacha'], go: tGacha, sel: 'section[aria-labelledby="pz-h"]', t: '景品と排出率', b: 'プリセットの景品は仮置きです。「景品を追加」から、画像や動画などのファイル、発送する景品、肩書きを登録できます。景品は等級ごとにまとまり、右の数字が排出率です。「確率の調整」から、等級の編集や排出率のまとめての変更ができます。' },
    { at: ['gacha'], go: tGacha, sel: '[data-fk="add-prize"]', t: '景品にファイルを割り当てる', b: '「景品を追加」で、「ファイル」の画面に置いたボイスや画像を景品として選べます。当たった人は、受け取りリンクからそのファイルを自分で保存します。渡し方を「テキスト」にすると、容量を使わずにいくつでも作れます。' },
    { at: ['gacha'], go: tGacha, sel: 'section[aria-labelledby="pity-h"]', t: '天井を設定する', b: '連続抽選の保証や、同じ人の累計の天井をここで設定します。' },
    { at: ['gacha'], go: tGacha, sel: 'section[aria-labelledby="sim-h"]', t: '排出率の目安', b: '何連抽選したら、それぞれの等級がどれくらいの確率で 1 つ以上排出されるかを計算します。排出率と天井を設定したら、ここで確認します。' },
    { at: ['gacha'], go: tGacha, sel: 'section[aria-labelledby="pl-h"]', t: '置き場所', b: '今は単体のガチャです。配信ごとに pt と記録を分けたい場合は、後から「イベントに追加」で追加できます。' },
    { at: ['gacha'], go: tGacha, sel: '[data-fk="g-pub"]', click: true, t: '有効にする', b: '準備ができたら「有効にする」を押します。有効にしたガチャだけを配信で実行できます。', until: () => { const g = P() && G(P(), S.route.gid); return !!g && g.status === 'open'; } },
    { at: ['gacha'], go: tGacha, sel: '[data-fk="g-run"]', click: true, t: 'ガチャ実行画面へ', b: '「実行」を押すと、配信で使う抽選の画面が開きます。' },
    { at: ['run'], go: () => ['run', { gid: tctx().gid }], sel: 'section[aria-labelledby="who-h"]', t: '抽選する参加者を選ぶ', b: '抽選する参加者を選択します。新しい参加者は、名前を入力してその場で追加できます。', until: () => !!S.run.mid },
    { at: ['run'], go: () => ['run', { gid: tctx().gid }], sel: '[data-fk="draw"]', t: '抽選する', b: '連数を設定して「抽選する」を押します。結果はその場で表示され、記録に残ります。', until: () => !S.busy && !!document.querySelector('[data-fk="res-copy"]') },
    { at: ['run'], go: () => ['run', { gid: tctx().gid }], sel: '[data-fk="res-copy"]', click: true, t: '受け取りリンクを送る', b: '当たった景品は、参加者ごとの受け取りリンクから受け取れます。コピーして、配信のチャットや DM で送ります。' },
    { t: '基本操作の説明は以上です', b: '配信の企画ごとに pt や記録を分けたい場合は、上のバーの「イベント」でイベントを作成し、そのイベントのガチャ画面の「既存のガチャを取り込む」で、今作成したガチャを追加できます。参加者・ファイル・履歴は、すべてのイベントで共通です。有効なガチャは、上のバーの「ガチャ」の一覧でガチャ名を押し、開いた画面の「実行」で始められます。上のバーの「使い方」を押すと、その画面の説明を表示できます。' },
  ],
  gachas: [
    { sel: '[data-fk="new-gacha"]', t: '新規作成', b: 'このイベントにガチャを作成します。プリセットや他のガチャのコピーからも始められます。' },
    { sel: ['[data-fk="g-import"]', '[data-fk="g-import2"]'], t: '既存のガチャを取り込む', b: '単体で作成したガチャを、後からこのイベントへ移せます（抽選の記録も併せて移ります）。他のイベントのガチャはコピーして取り込みます。複数選択できます。' },
    { sel: '.ev-tools', t: '並べ替え', b: '並びは「手動」の他、最近実行した順・作成順・名前順にできます。「並べ替える」を押すと、上へ・下へ、またはドラッグして順番を設定できます。この順が、ガチャ実行画面と公開ページの並びになります。' },
    { sel: '#glist', t: 'ガチャの一覧', b: '名前を押すと、景品や天井を設定する画面が開きます。有効なガチャは、その画面の「実行」から始められます。' },
  ],
  gacha: [
    { sel: '.ph-t', t: '名前と pt', b: 'ガチャの作成画面です。最上部で名前と、1 回・セットあたりの pt を設定します。' },
    { sel: 'section[aria-labelledby="pz-h"]', t: '景品と排出率', b: '景品を等級ごとに並べています。右の数字が排出率です。「確率の調整」で等級と排出率をまとめて調整できます。合計が 100% でない場合は、ここに通知が表示されます。' },
    { sel: '[data-fk="add-prize"]', t: '景品にファイルを割り当てる', b: '「景品を追加」で、「ファイル」の画面に置いたファイルを選びます。当たった人は、受け取りリンクからそのファイルを自分で保存します。' },
    { sel: 'section[aria-labelledby="pity-h"]', t: '天井', b: '連続抽選の保証と、同じ人の累計の天井を設定します。' },
    { sel: 'section[aria-labelledby="sim-h"]', t: '排出率の目安', b: '何連抽選したら、それぞれの等級がどれくらいの確率で 1 つ以上排出されるかを計算します。' },
    { sel: 'section[aria-labelledby="pl-h"]', t: '置き場所', b: 'このガチャがどのイベントに入っているかです。イベントに追加したり、イベントから外したりできます。' },
    { sel: ['[data-fk="g-pub"]', '[data-fk="g-run"]'], t: '有効にして実行', b: '準備ができたら「有効にする」を押します。有効にすると、ここが「実行」に変わり、配信で使う抽選の画面が開けます。' },
  ],
  run: [
    { sel: 'section[aria-labelledby="who-h"]', t: '抽選する参加者', b: '参加者を選びます。名前で検索することも、その場で追加することもできます。' },
    { sel: 'section[aria-labelledby="cnt-h"]', t: '連数', b: '何連抽選するかを設定します。セットの連数は、ボタンですぐ選べます。' },
    { sel: '[data-fk="draw"]', t: '抽選する', b: '押すと抽選して、結果を表示します。抽選した記録は履歴に残り、後から取り消せます。' },
    { sel: 'section[aria-labelledby="hist-h"]', t: '直近の抽選', b: 'このガチャで最近抽選した記録です。受け取りリンクをここからもコピーできます。' },
  ],
  members: [
    { sel: 'section[aria-labelledby="add-h"]', t: '参加者を追加', b: '名前を入力して追加します。ガチャ実行画面でその場で追加することもできます。' },
    { sel: '#mlist', t: '名簿', b: 'すべてのイベントで共通の名簿です。名前を押すと、その人の抽選の記録・pt の動き・当たった景品がすべて確認できます。' },
  ],
  member: [
    { sel: '.m-sum', t: 'この人のまとめ', b: '残り pt・抽選した回数・使った pt・受け取る景品です。すべてのイベントの合計です。' },
    { sel: '.mem-tabs', t: '記録を切り替える', b: 'イベントごと・抽選の記録・pt の動き・当たった景品を切り替えて表示します。抽選の取り消しもここからできます。' },
    { sel: '.m-head-act', t: 'pt を付与・実行', b: 'この人を選んだ状態で、pt の付与やガチャ実行画面を開けます。' },
  ],
  history: [
    { sel: '.hist-kind', t: '抽選と pt', b: '全体の数字を確認する画面です。「抽選」ですべての抽選を、「pt」ですべての pt の付与と使用を表示します。' },
    { sel: '[data-fk="pick-hist"]', t: 'イベントを選ぶ', b: 'すべてのイベントの抽選を一覧で表示します。押すと、名前で検索したり最近使ったイベントから選んだりでき、その中だけになります。' },
    { sel: 'details.filt[data-f="hist"]', t: '絞り込み', b: 'ガチャ・参加者・状態（有効／取り消し）で絞り込めます。' },
    { sel: '#hlist', t: '抽選の一覧', b: '新しい順に並びます。1 件ずつ取り消しや受け取りリンクのコピーができます。' },
  ],
};
DB.tour = DB.tour || { done: {}, cur: null, offer: false };
const tourLayer = $('#tour');
let tourKey = '', tourRaf = 0;
const tourOn = () => !!DB.tour.cur && !!S.uid;
const tStep = () => tourOn() && TOURS[DB.tour.cur.id][DB.tour.cur.i];
function tourFind(st) {
  const list = Array.isArray(st.sel) ? st.sel : [st.sel];
  for (const q of list) {
    const el = q && document.querySelector(q); if (!el) continue;
    /* 折りたたんだ絞り込みの中の部品なら、先に開く */
    const d = el.closest('details.filt'); if (d && !d.open) d.open = true;
    if (el.getClientRects().length) return el;
  }
  return null;
}
function tourStart(id) {
  DB.tour.offer = false; DB.tour.cur = { id, i: 0, ctx: {} }; tourKey = '';
  if (!S.uid && id !== 'box' && id !== 'imp') {
    const u = DB.users.find((x) => x.id === 'u1' && x.on) || DB.users.find((x) => x.on);
    if (!u) { saveDB(); go('login'); toast('ログインすると使い方が始まります'); return; }
    S.after = null; signIn(u); toast('試用の状態で使い方を表示します');
  }
  const st = TOURS[id][0];
  if (st.at && !st.at.includes(S.route.name)) go(...st.go()); else { saveDB(); tourPaint(); }
  requestAnimationFrame(() => { const h = $('#tour-t'); if (h) h.focus({ preventScroll: true }); });
}
function tourEnd(done) {
  const c = DB.tour.cur; if (!c) return;
  if (done) DB.tour.done[c.id] = true;
  DB.tour.cur = null; tourKey = ''; saveDB(); tourPaint();
  if (c.id === 'imp') { toast(done ? '「追加」を押すと、いつでもボックスに入れられます' : '使い方を閉じました。「追加」を押すとボックスに入ります'); return; }
  if (c.id === 'box') { toast(done ? '使い方の表示を終了しました。「自分の景品」の「使い方」から、いつでももう一度確認できます' : '使い方を閉じました。「自分の景品」の「使い方」から続きを確認できます'); return; }
  toast(done ? '使い方の表示を終了しました。アカウントのメニューの「使い方」から、いつでももう一度確認できます' : '使い方を閉じました。アカウントのメニューの「使い方」から続きを確認できます');
}
function tourMove(d) {
  const c = DB.tour.cur; const list = TOURS[c.id];
  const st = list[c.i]; if (d > 0 && st && st.done) st.done();
  c.i = Math.max(0, c.i + d);
  if (c.i >= list.length) { tourEnd(true); return; }
  saveDB(); tourPaint();
}
function tourBubble(st, c, body) {
  const list = TOURS[c.id]; const n = c.i + 1; const last = n === list.length;
  const wait = st.click || st.until || st.dlg;
  return `<div class="tour-b" role="dialog" aria-modal="false" aria-labelledby="tour-t" aria-describedby="tour-d">
    <p class="tour-k small muted num"><span>${TOUR_NAME[c.id]}</span><span class="tour-bar" aria-hidden="true"><i style="--w: ${Math.round(n / list.length * 100)}%"></i></span><span>${n} / ${list.length}</span></p>
    <h2 id="tour-t" tabindex="-1">${esc(st.t)}</h2>
    <p id="tour-d" class="small" aria-live="polite">${body || esc(st.b)}</p>
    <div class="tour-f">${c.i > 0 && !TOURS[c.id][c.i - 1].dlg ? '<button type="button" class="btn sm quiet" data-act="tour-prev">戻る</button>' : ''}
      <span class="od-fill"></span>
      ${wait ? `<span class="tour-wait small">${icon('chevR', 'sm')}${st.click ? '強調表示された箇所を押すと次に進みます' : '操作すると進みます'}</span>` : `<button type="button" class="btn sm primary" data-act="tour-next">${last ? '終了' : '次へ'}</button>`}
      ${last && !wait ? '' : '<button type="button" class="btn sm quiet" data-act="tour-end">閉じる</button>'}</div></div>`;
}
function tourPlace(el) {
  const b = tourLayer.querySelector('.tour-b'); if (!b) return;
  const sp = tourLayer.querySelector('.tour-spot');
  if (!el) { if (sp) sp.remove(); b.style.left = `${Math.max(12, (innerWidth - b.offsetWidth) / 2)}px`; b.style.top = `${Math.max(12, (innerHeight - b.offsetHeight) / 2)}px`; return; }
  const r = el.getBoundingClientRect(); const pad = 6;
  if (sp) Object.assign(sp.style, { left: `${r.left - pad}px`, top: `${r.top - pad}px`, width: `${r.width + pad * 2}px`, height: `${r.height + pad * 2}px` });
  const bw = b.offsetWidth, bh = b.offsetHeight;
  let top = r.bottom + 14; if (top + bh > innerHeight - 12) top = r.top - bh - 14;
  if (top < 12) top = Math.min(innerHeight - bh - 12, Math.max(12, r.top + 12));
  const left = Math.min(innerWidth - bw - 12, Math.max(12, r.left + r.width / 2 - bw / 2));
  b.style.left = `${left}px`; b.style.top = `${top}px`;
}
function tourPaint(depth = 0) {
  document.querySelectorAll('.tour-hl').forEach((x) => x.classList.remove('tour-hl'));
  dlg.querySelectorAll('.tour-in').forEach((x) => x.remove());
  const offer = DB.tour.offer && S.uid && !DB.tour.cur && HUB.concat(['dash', 'gachas', 'gacha', 'run', 'tags', 'settings']).includes(S.route.name);
  if (!tourOn()) {
    tourLayer.hidden = !offer;
    tourLayer.innerHTML = offer ? `<div class="card card-b tour-b tour-offer" role="dialog" aria-labelledby="tof-h"><h2 id="tof-h">画面上で使い方を表示しますか</h2><p class="small muted">ガチャの作成から有効化・抽選までの操作を、画面上で順に説明します（所要時間 約 5 分）。</p><div class="tour-f"><button type="button" class="btn sm primary" data-act="tour" data-id="main">使い方を表示</button><button type="button" class="btn sm quiet" data-act="tour-later">後で</button></div></div>` : '';
    return;
  }
  const c = DB.tour.cur; const st = tStep();
  if (!st) { DB.tour.cur = null; tourPaint(); return; }
  if (st.until && depth < 6 && st.until()) { tourMove(1); return; }
  if (st.dlg) {
    if (dlg.open && $(`#${st.dlg}`)) {
      tourLayer.hidden = true; tourLayer.innerHTML = '';
      const box = document.createElement('div'); box.className = 'tour-in'; box.setAttribute('role', 'note');
      box.innerHTML = `<p class="small"><strong>${TOUR_NAME[c.id]} ${c.i + 1} / ${TOURS[c.id].length}：${esc(st.t)}</strong></p><p class="small">${esc(st.b)}</p>${st.fill ? '<div><button type="button" class="btn sm" data-act="tour-fill">入力例を入れる</button></div>' : ''}`;
      const b = dlg.querySelector('.dlg-b'); if (b) b.prepend(box);
      return;
    }
    if (!dlg.open) { c.i = st.back; saveDB(); tourPaint(depth + 1); }
    return;
  }
  if (dlg.open) { tourLayer.hidden = true; return; }
  const away = st.at && !st.at.includes(S.route.name);
  const el = away ? null : st.sel ? tourFind(st) : null;
  if (!away && st.sel && !el) {
    if (!st.click && !st.until && depth < 6) { tourMove(1); return; } /* この画面に無い部品はとばす */
  }
  tourLayer.hidden = false;
  const body = away ? (st.goLbl ? `${esc(st.b)}（「${esc(st.goLbl)}」を押すと、その画面で続きを表示します）` : `使い方の続きは「${esc(TITLES[st.at[0]] || st.at[0])}」の画面です。`) : '';
  tourLayer.innerHTML = `${el ? '<div class="tour-spot" aria-hidden="true"></div>' : '<div class="tour-dim" aria-hidden="true"></div>'}${tourBubble(st, c, body)}`;
  if (away) tourLayer.querySelector('.tour-f').insertAdjacentHTML('afterbegin', `<button type="button" class="btn sm primary" data-act="tour-back">${esc(st.goLbl || 'その画面へ戻る')}</button>`);
  if (el) {
    el.classList.add('tour-hl');
    const key = `${c.id}:${c.i}`;
    if (key !== tourKey) { tourKey = key; el.scrollIntoView({ block: 'center', behavior: matchMedia('(prefers-reduced-motion: reduce)').matches ? 'auto' : 'smooth' }); }
  }
  tourPlace(el);
}
const tourRe = () => { if (tourLayer.hidden || !tourOn()) return; cancelAnimationFrame(tourRaf); tourRaf = requestAnimationFrame(() => { const st = tStep(); if (st && !st.dlg) tourPlace(st.sel && !(st.at && !st.at.includes(S.route.name)) ? tourFind(st) : null); }); };
addEventListener('scroll', tourRe, { passive: true }); addEventListener('resize', tourRe);
/* 強調表示された箇所を押したら、その操作の前に次へ進めておく（操作の後の描画で次の吹き出しが出る） */
document.addEventListener('click', (e) => {
  const st = tStep(); if (!st || !st.click || dlg.open) return;
  if (st.at && !st.at.includes(S.route.name)) return;
  const el = tourFind(st); if (el && el.contains(e.target)) { const c = DB.tour.cur; if (st.done) st.done(); c.i++; tourKey = ''; saveDB(); setTimeout(() => tourPaint(), 0); }
}, true);
document.addEventListener('keydown', (e) => {
  if (!tourOn() || dlg.open || tourLayer.hidden) return;
  if (e.key === 'Escape') { e.preventDefault(); tourEnd(false); return; }
  /* 吹き出しの中（ボタン以外）で Enter を押すと次へ */
  if (e.key === 'Enter' && !e.isComposing && tourLayer.contains(e.target) && !e.target.closest('button')) { const n = tourLayer.querySelector('[data-act="tour-next"]'); if (n) { e.preventDefault(); n.click(); } }
});
const tourQ = (id) => `<button type="button" class="btn sm quiet tour-q" data-act="tour" data-id="${id}" data-fk="tq-${id}" title="この画面の使い方を表示">${icon('help', 'sm')}使い方</button>`;

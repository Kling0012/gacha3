/* 操作（data-act ごとの処理） */
'use strict';
/* ===== 操作 ===== */
function draw() {
  const p = P(); const g = G(p, S.run.gid);
  const err = $('#run-err');
  const n = Number(S.run.count);
  let msg = '';
  if (!S.run.mid) msg = '抽選する参加者を選択してください。名前を入力すると新規に追加できます。';
  else if (!Number.isInteger(n) || n < 1 || n > 10000) msg = '連数は 1〜10000 の整数で入力してください。';
  if (msg) { err.innerHTML = `${icon('alert', 'sm')}<span>${esc(msg)}</span>`; err.hidden = false; (S.run.mid ? $('#run-count') : $('#run-q')).focus(); return; }
  S.busy = true; render();
  setTimeout(() => {
    const r = rollItems(p, g, S.run.mid, n);
    if (S.session.trial) {
      S.result = { trial: true, gid: g.id, mid: S.run.mid, n, items: r.items, pity: r.pity, pt: cost(g, n), at: new Date() };
    } else {
      const d = { id: uid('d'), gid: g.id, mid: S.run.mid, n, items: r.items, pity: r.pity, pt: cost(g, n), at: new Date(), voided: false };
      p.draws.push(d);
      S.result = { did: d.id };
      const dg = DC.on && DC.guilds.find((x) => x.on); const who = M(p, d.mid);
      if (dg && who) { DB.dcSent++; setTimeout(() => toast(`Discord の ${dg.name} #${who.name} に結果と受け取りリンクを送りました`), 700); }
    }
    S.busy = false; S.anim = true; limReset('res'); S.resAll = true;
    render({ focusSel: '#res-h' });
    if (window.innerWidth < 1024) { const res = $('#result'); if (res) res.scrollIntoView({ block: 'start', behavior: reduced() ? 'auto' : 'smooth' }); }
  }, 450);
}
function addMember(name, after) {
  const n = name.trim();
  if (!n) return '名前を入力してください';
  if (n.length > 40) return '名前は 40 文字までです';
  if (ACCT.people.some((m) => m.name === n)) return `「${n}」はもう登録されています`;
  const m = { id: uid('m'), name: n, link: true, token: tok() };
  ACCT.people.push(m);
  if (after) after(m);
  return '';
}
function inviteMail(code) { const x = INVITES.find((i) => i.code === code); sendMail(x.to, `【ガチャボックス】${invByName(x)}から招待が届きました`, `ガチャボックスへの招待です。\nアカウント作成の画面で、下の招待コードを入力してください。下のボタンから開くと、コードが入った状態で始まります。\nメールの確認が終わると、チケットが 1 枚届きます。1 枚で 2 週間、プロ（500 円）のプランを利用できます。\n招待コード: ${code}`, { link: { kind: 'invite', code }, linkLabel: '招待コードを入れてアカウントを作成する' }); }
function tagNameErr(p, v, self) { return !v ? '名前を入力してください' : v.length > 20 ? '名前は 20 文字までです' : p.tags.some((t) => t !== self && t.name === v) ? `「${v}」はもうあります` : ''; }
const acts = {
  'tag-add'() {
    const p = P(); const pre = RARITY_PRESETS.find((r) => r.name === $('#ta-pre').value);
    const name = pre ? pre.name : $('#ta-name').value.trim();
    const e = tagNameErr(p, name); if (!pre) { setErr('ta-name', e); if (e) { $('#ta-name').focus(); return; } } else if (e) { toast(e); return; }
    p.tags.unshift({ id: uid('t'), name, color: pre ? pre.color : $('#ta-color').value }); reRank(p.tags);
    render({ focusSel: '[data-fk="tag-add"]' }); toast(`等級「${name}」を追加しました`);
  },
  'tag-move'(el) {
    const p = P(); const i = p.tags.findIndex((t) => t.id === el.dataset.id); const j = i + Number(el.dataset.d);
    if (i < 0 || j < 0 || j >= p.tags.length) return;
    [p.tags[i], p.tags[j]] = [p.tags[j], p.tags[i]]; reRank(p.tags);
    const t = p.tags[j]; const fk = (j === 0 || j === p.tags.length - 1) ? `tx-${t.id}` : `${Number(el.dataset.d) < 0 ? 'tu' : 'td'}-${t.id}`;
    render({ focusSel: `[data-fk="${fk}"]` }); toast(`「${t.name}」を${Number(el.dataset.d) < 0 ? '上' : '下'}へ動かしました`);
  },
  'tag-del'(el) {
    const p = P(); const t = p.tags.find((x) => x.id === el.dataset.id); const n = tagUse(p, t.id);
    const pity = p.gachas.filter((g) => ['per', 'total'].some((k) => g.pity[k].on && g.pity[k].tag === t.id));
    openDlg({ title: `等級「${t.name}」を削除しますか`, ok: '削除する', okClass: 'danger-solid', body: `<p>${n ? `この等級の景品 ${n} 件は「等級なし」になります。排出率はそのままです。` : 'この等級の景品はありません。'}</p>${pity.length ? `<p class="small" style="margin-top: var(--s2)">天井にこの等級を使っているガチャ（${pity.map((g) => esc(g.name)).join('、')}）は、天井が解除されます。</p>` : ''}`,
      onOk() {
        p.gachas.forEach((g) => { g.prizes.forEach((z) => { if (z.tag === t.id) z.tag = null; }); ['per', 'total'].forEach((k) => { if (g.pity[k].tag === t.id) { if (g.pity[k].on) g.pity[k].on = false; g.pity[k].tag = null; } }); });
        p.tags = reRank(p.tags.filter((x) => x.id !== t.id));
        setTimeout(() => { render({ focusSel: '[data-fk="tag-add"]' }); toast(`等級「${t.name}」を削除しました${pity.length ? '。天井を解除したガチャがあります' : ''}`); });
      } });
  },
  skip() { const m = $('#main'); if (m) m.focus(); },
  'demo-screens'() { dlg.close(); go('screens'); },
  guide(el) { S.guideTab = el.dataset.tab === 'box' ? 'box' : 'gacha'; go('guide'); },
  prac(el) {
    const box = S.guideTab === 'box'; const P0 = PR(); const st = box ? P0.b : P0.g; const op = el.dataset.op; const id = el.dataset.id; let move = false;
    if (op === 'reset') { P0[box ? 'b' : 'g'] = pracNew()[box ? 'b' : 'g']; move = true; }
    else if (op === 'prev') { st.i = Math.max(0, st.i - 1); move = true; }
    else if (op === 'next') { if (!(box ? pbOk(st, st.i) : prOk(st, st.i))) return; st.i++; move = true; }
    else if (op === 'pick') { st.on[id] = !st.on[id]; }
    else if (op === 'fit') { prFit(st); }
    else if (op === 'draw') { prDraw(st, Number(el.dataset.n) || 1); }
    else if (op === 'try') { st.tried[id] = true; st.msg = (PRAC_Z.find((z) => z.id === id) || {}).msg || ''; }
    else if (op === 'fill') { st.link = PRAC_LINK; st.err = ''; }
    else if (op === 'add') { const v = String(st.link || '').trim(); if (/^https?:\/\/\S+\/r\/\S+$/i.test(v)) { st.added = true; st.err = ''; st.i = 1; move = true; } else { st.err = v ? '受け取りリンクの形ではありません。「/r/」を含むリンクを入れてください。' : 'リンクを入れてください。'; } }
    else if (op === 'who') { st.who = id; }
    pracUpd(move);
    if (op === 'fill') { const i = $('#pr-link'); if (i) i.focus(); }
    if (op === 'add' && !move) { const i = $('#pr-link'); if (i) i.focus(); }
  },
  'guide-tab'(el) { S.guideTab = el.dataset.tab === 'box' ? 'box' : 'gacha'; render({ focusSel: `[data-fk="gt-${S.guideTab}"]` }); },
  go(el) { const d = el.dataset; go(d.to, { gid: d.gid, mid: d.mid, id: d.id }, { restore: !!d.restore }); },
  scroll(el) { const t = document.getElementById(el.dataset.target); if (t) { t.scrollIntoView({ behavior: reduced() ? 'auto' : 'smooth' }); t.focus({ preventScroll: true }); } },
  try() { const u = DB.users.find((x) => x.id === 'u1' && x.on) || DB.users.find((x) => x.on); if (!u) { go('signup'); return; } S.after = null; signIn(u); toast(`${u.name} さんとしてログインしました`); },
  say(el) { toast(el.dataset.t); },
  'signup-send'(el) {
    const v = $('#su-email').value.trim();
    const e = !v ? 'メールアドレスを入力してください' : !okMail(v) ? badMail : DB.users.some((u) => u.email.toLowerCase() === v.toLowerCase()) ? 'このメールアドレスはもう登録されています。ログインしてください' : '';
    const ic = invNorm($('#su-inv').value); const ie = ic ? invErr(ic, v) : '';
    setErr('su-email', e); setErr('su-inv', ie); if (e) { $('#su-email').focus(); return; } if (ie) { $('#su-inv').focus(); return; }
    fake(el, '送っています…', 700, () => { const code = code6(); S.su = { step: 'code', email: v, code, verified: false, inv: ic }; sendMail(v, '【ガチャボックス】確認コード', `アカウント作成の確認コードです。\n画面に戻って、下の 6 桁の数字を入力してください。\n心当たりがない場合は、このメールを削除してください。`, { code }); render({ focusSel: '#su-code' }); });
  },
  'signup-resend'(el) { fake(el, '送っています…', 600, () => { S.su.code = code6(); sendMail(S.su.email, '【ガチャボックス】確認コード（再送）', 'アカウント作成の確認コードです。前に送ったコードは使えなくなりました。', { code: S.su.code }); }); },
  'signup-verify'(el) {
    const v = $('#su-code').value.trim(); const e = !v ? '確認コードを入力してください' : !/^\d{6}$/.test(v) ? '6 桁の数字で入力してください' : '';
    setErr('su-code', e); if (e) { $('#su-code').focus(); return; }
    fake(el, '確認しています…', 600, () => { if (v !== S.su.code) { setErr('su-code', 'コードが違います。最新のメールのコードを入力してください'); $('#su-code').focus(); return; } S.su.verified = true; go('signup-terms'); });
  },
  'signup-back'() { S.su.step = 'email'; render({ focusSel: '#su-email' }); },
  'signup-done'(el) {
    const n = $('#st-name').value.trim(), pw = $('#st-pass').value, ag = $('#st-agree').checked;
    setErr('st-name', n ? '' : 'ユーザー名を入力してください'); setErr('st-pass', pw.length >= 8 ? '' : 'パスワードは 8 文字以上です'); setErr('st-agree', ag ? '' : '同意すると作成できます');
    if (!n) { $('#st-name').focus(); return; } if (pw.length < 8) { $('#st-pass').focus(); return; } if (!ag) { $('#st-agree').focus(); return; }
    fake(el, '作成しています…', 800, () => {
      const u = mkUser({ name: n, email: S.su.email, pass: pw }); DB.users.push(u);
      /* メールの確認は済んでいるので、ここで招待のチケットを渡す */
      const ix = S.su.inv && !invErr(S.su.inv, u.email) && invFind(S.su.inv); if (ix) invApply(ix, u);
      S.su = { step: 'email', email: '', code: '', verified: false, inv: '' };
      sendMail(u.email, '【ガチャボックス】ようこそ', `${n} さん、アカウントを作成しました。\nまずはイベントを作成し、景品のファイルを追加して、ガチャを作成してください。`, { link: { kind: 'go', to: 'guide' }, linkLabel: '使い方を開く' });
      DB.tour = { done: {}, cur: null, offer: true };
      signIn(u); toast(ix ? 'アカウントを作成しました。チケットが 1 枚届いています' : 'アカウントを作成しました');
      if (ix) setTimeout(tkOffer, 350);
    });
  },
  'forgot-send'(el) {
    const v = $('#fg-email').value.trim(); const e = !v ? 'メールアドレスを入力してください' : !okMail(v) ? badMail : '';
    setErr('fg-email', e); if (e) { $('#fg-email').focus(); return; }
    fake(el, '送っています…', 700, () => {
      const u = DB.users.find((x) => x.email.toLowerCase() === v.toLowerCase());
      if (u) { u.reset = code6(); sendMail(u.email, '【ガチャボックス】パスワードの再設定', `パスワードを再設定するためのメールです。\n下のボタンから開き、この認証コードを入力してください。\n心当たりがない場合は、このメールを削除してください。`, { code: u.reset, link: { kind: 'reset', uid: u.id }, linkLabel: 'パスワードを再設定する' }); }
      S.fgEmail = v; S.fgSent = true; render({ focusSel: '[data-fk="fg-next"]' });
    });
  },
  'forgot-again'() { S.fgSent = false; render({ focusSel: '#fg-email' }); },
  'reset-done'(el) {
    const u = S.rs && DB.users.find((x) => x.id === S.rs.uid); if (!u) return;
    const c = $('#rs-code').value.trim(), pw = $('#rs-pass').value;
    setErr('rs-code', !c ? '認証コードを入力してください' : c !== u.reset ? 'コードが違います。最新のメールのコードを入力してください' : ''); setErr('rs-pass', pw.length >= 8 ? '' : 'パスワードは 8 文字以上です');
    if (c !== u.reset) { $('#rs-code').focus(); return; } if (pw.length < 8) { $('#rs-pass').focus(); return; }
    fake(el, '変更しています…', 700, () => {
      u.pass = pw; u.pw = true; delete u.reset; S.fgSent = false; S.rs = null;
      if (!u.on) { go('login'); toast('パスワードを変更しました。ただし、このアカウントは停止されています'); return; }
      signIn(u); toast('パスワードを変更してログインしました');
    });
  },
  'login-pk'(el) {
    const u = DB.users.find((x) => x.id === DB.lastUid);
    fake(el, 'パスキーを確認しています…', 900, () => {
      if (!u || !u.keys.length) { toast('この端末に登録されたパスキーがありません。「ログインと安全」で追加できます'); return; }
      if (!u.on) { toast('このアカウントは停止されています'); return; }
      signIn(u); toast(`パスキーで ${u.name} さんとしてログインしました`);
    });
  },
  'demo-fill'(el) { const u = DB.users.find((x) => x.id === el.dataset.id); S.login.email = u.email; S.login.pass = u.pass === DEMO_PW ? DEMO_PW : ''; render({ focusSel: '[data-fk="login-btn"]' }); },
  mbox() { openMbox(); },
  'mbox-close'() { mbox.close(); },
  'mail-open'(el) { const m = DB.mails.find((x) => x.id === el.dataset.id); S.mailId = S.mailId === m.id ? null : m.id; m.read = true; mbox.innerHTML = mboxHTML(); renderDock(); saveDB(); const f = mbox.querySelector(`[data-fk="mo-${m.id}"]`); if (f) f.focus(); },
  'mail-link'(el) {
    const m = DB.mails.find((x) => x.id === el.dataset.id); const k = m.link; mbox.close();
    if (k.kind === 'reset') { S.rs = { uid: k.uid }; go('reset'); }
    else if (k.kind === 'invite') { openInvite(k.code); }
    else if (k.kind === 'mail') { const u = DB.users.find((x) => x.id === k.uid); if (!u) { toast('このリンクはもう使えません'); return; } if (DB.users.some((x) => x !== u && x.email === k.email)) { toast('このメールアドレスは別のアカウントで使われています'); return; } u.email = k.email; m.link = null; if (S.uid === u.id) go('acct'); else render(); toast(`メールアドレスを ${k.email} に変更しました`); }
    else if (k.kind === 'go') go(k.to);
  },
  'sample-menu'() {
    openDlg({ title: 'デモデータ', ok: '閉じる', body: `<p class="small">操作した内容は、このブラウザの中に保存されています。再読み込みしても続きから使えます（アップロードしたファイルの中身は、再読み込みすると消えます）。</p>
      <div class="od-stack" style="--od-gap: var(--s2); margin-top: var(--s4)">
        <button type="button" class="btn block" data-act="reset-db" data-k="sample">${icon('box', 'sm')}デモデータに戻す</button><p class="hint">ことり さんのイベントと、デモのアカウントが入った最初の状態です。</p>
        <button type="button" class="btn block" data-act="demo-many" data-fk="demo-many" style="margin-top: var(--s3)">${icon('box', 'sm')}イベントを 100 個にする</button><p class="hint">今のアカウントにデモのイベントを追加して 100 個にします。多い場合の一覧・検索・イベントを選ぶ所を試用できます（古い物の多くは「終了」になります）。</p>
        <button type="button" class="btn block" data-act="demo-huge" data-fk="demo-huge" style="margin-top: var(--s3)">${icon('box', 'sm')}大量データにする</button><p class="hint">「大量データのデモ」というイベント（ガチャ 1000 個・景品 200 個のガチャ・抽選 10000 回）を追加し、参加者 1000 人とファイル 500 件をアカウントに追加します。多い場合の一覧・検索・一括操作を試用できます。</p>
        <button type="button" class="btn block" data-act="demo-me100" data-fk="demo-me100" style="margin-top: var(--s3)">${icon('users', 'sm')}自分の景品の配信者を 100 人にする</button><p class="hint">「自分の景品」に、100 人の配信者のイベントから取り込んだ景品を追加します。配信者が多い場合の選び方・絞り込みを試用できます。</p>
        <button type="button" class="btn block" data-act="demo-screens" style="margin-top: var(--s3)">${icon('map', 'sm')}画面一覧を見る</button><p class="hint">デモに含まれる画面（公開中のイベント・自分の景品なども）を一覧から開けます。</p>
        <button type="button" class="btn block" data-act="reset-db" data-k="empty" style="margin-top: var(--s3)">${icon('plus', 'sm')}空の状態から始める</button><p class="hint">運営アカウント（streamer@example.com / ${DEMO_PW}）だけがあり、イベントはありません。</p>
      </div>`, onOk() {} });
  },
  'reset-db'(el) {
    RESETTING = true;
    try { localStorage.setItem(LS, JSON.stringify(seedDB(el.dataset.k === 'empty'))); sessionStorage.setItem('gachabox-demo-msg', el.dataset.k === 'empty' ? '空の状態にしました' : 'デモデータに戻しました'); } catch (e) { /* 保存できない場合はそのまま読み直す */ }
    location.reload();
  },
  'acct-save'() { const v = $('#ac-name').value.trim(); setErr('ac-name', v ? '' : 'ユーザー名を入力してください'); if (!v) { $('#ac-name').focus(); return; } fake($('[data-fk="ac-save"]'), '保存しています…', 500, () => { ACCT.name = v; render(); toast('ユーザー名を保存しました'); }); },
  'acct-mail'() { openDlg({ title: 'メールアドレスを変更する', ok: '確認メールを送る', body: field({ id: 'am-new', label: '新しいメールアドレス', type: 'email', req: true, attrs: 'autocomplete="email" inputmode="email"', hint: '届いたメールのリンクを開くと変更されます' }),
    onOk() { const v = $('#am-new').value.trim(); const e = !okMail(v) ? badMail : v.toLowerCase() === ACCT.email.toLowerCase() ? '今と同じメールアドレスです' : DB.users.some((u) => u.email.toLowerCase() === v.toLowerCase()) ? 'このメールアドレスは別のアカウントで使われています' : ''; setErr('am-new', e); if (e) { $('#am-new').focus(); return false; }
      setTimeout(() => sendMail(v, '【ガチャボックス】メールアドレスの確認', `${ACCT.name} さんのメールアドレスを、このアドレスに変更します。\n下のボタンを押すと変更が完了します。`, { link: { kind: 'mail', uid: ACCT.id, email: v }, linkLabel: 'このメールアドレスに変更する' })); } }); },
  'acct-delete'() { openDlg({ title: 'アカウントを削除しますか', ok: '削除する', okClass: 'danger', body: `<p>すべてのイベントと景品ファイルが削除され、配布した受け取りリンクも開けなくなります。この操作は取り消せません。</p>${ACCT.invitedBy ? '<p class="small muted">招待を受けたアカウントです。同じメールアドレスで作り直しても、招待はもう一度受けられません。残っているチケットもなくなります。</p>' : ''}${field({ id: 'ad-mail', label: '確認のため、メールアドレスを入力してください', type: 'email', req: true, attrs: 'autocomplete="off"' })}`,
    onOk() { if ($('#ad-mail').value.trim().toLowerCase() !== ACCT.email.toLowerCase()) { setErr('ad-mail', `${ACCT.email} と同じものを入力してください`); $('#ad-mail').focus(); return false; }
      const id = ACCT.id; if (ACCT.invitedBy) DB.invGone.push(mailHash(ACCT.email)); DB.invites = DB.invites.filter((i) => !(i.own && i.by === id)); DB.users = DB.users.filter((u) => u.id !== id); S.data.projects = S.data.projects.filter((p) => p.owner !== id); S.uid = null; bindUser(); S.pid = null;
      setTimeout(() => { go('top'); toast('アカウントを削除しました'); }); } }); },
  'pk-add'(el) { fake(el, '端末で確認しています…', 1000, () => { const d = new Date(); ACCT.keys.push({ id: uid('k'), name: `この端末（${/Mac|iPhone|iPad/.test(navigator.userAgent) ? 'Touch ID' : 'Windows Hello'}）`, at: `${d.getFullYear()}/${pad(d.getMonth() + 1)}/${pad(d.getDate())}` }); DB.lastUid = ACCT.id; render(); toast('パスキーを追加しました。ログイン画面の「パスキーでログイン」で使えます'); }); },
  'pk-del'(el) { if (!ACCT.pw && ACCT.keys.length === 1) { toast('パスワードを設定するまで、最後のパスキーは取り消せません'); return; } ACCT.keys = ACCT.keys.filter((k) => k.id !== el.dataset.id); render({ focusSel: '[data-fk="pk-add"]' }); toast('パスキーを取り消しました'); },
  'pw-off'() { openDlg({ title: 'パスワードを無効にしますか', ok: '無効にする', body: '<p>これからはパスキーだけでログインします。パスキーのある端末をなくすとログインできなくなるので、2 つ以上登録しておくと安心です。</p>', onOk() { ACCT.pw = false; setTimeout(() => { render(); toast('パスワードを無効にしました'); }); } }); },
  'pw-change'() { openDlg({ title: ACCT.pw ? 'パスワードを変更する' : 'パスワードを設定する', ok: '保存', body: field({ id: 'pw-new', label: '新しいパスワード', type: 'password', req: true, attrs: 'autocomplete="new-password"', hint: '8 文字以上' }),
    onOk() { const v = $('#pw-new').value; if (v.length < 8) { setErr('pw-new', 'パスワードは 8 文字以上です'); $('#pw-new').focus(); return false; } ACCT.pw = true; ACCT.pass = v; setTimeout(() => { render(); toast('パスワードを保存しました'); }); } }); },
  'plan-set'(el) {
    const id = el.dataset.id; const x = PLAN_INFO[id];
    if (usedBytes() > x.capB) { toast(`使用容量（${fmtSize(usedBytes())}）が ${x.cap} をこえているため、このプランにはできません`); return; }
    if (ACCT.tk) { const end = mdISO(ACCT.tk.until); openDlg({ title: `チケットのあと、${x.name}プランにしますか`, ok: '変更する', body: `<p>${end} まではチケットでプロを利用できます。そのあとは${x.name}プラン（${x.price}）になります。</p>`, onOk() { ACCT.tk.base = id; setTimeout(() => { render(); toast(`${end} のあと、${x.name}プランになります`); }); } }); return; }
    openDlg({ title: `${x.name}プランに変更しますか`, ok: '変更する', body: `<p>容量は ${x.cap}、Discord 連携サーバーは ${x.slots} 件までになります。</p>`,
      onOk() { setTimeout(() => { const b = document.querySelector(`[data-fk="ps-${id}"]`); fake(b, 'お支払いを確認しています…', 900, () => {
        ACCT.plan = id; let off = 0; DC.guilds.filter((g) => g.on).slice(x.slots).forEach((g) => { g.on = false; off++; });
        render(); toast(`${x.name}プランに変更しました${off ? `。上限をこえた Discord サーバー ${off} 件を停止しました` : ''}`); }); }); } });
  },
  'ticket-ask'() { if (!(+ACCT.ticket)) return; openDlg({ title: 'チケットを 1 枚使いますか', ok: '使う', body: `<p>${tkHow(ACCT)}</p><p class="small muted">残り ${+ACCT.ticket} 枚。使ったチケットは戻せません。</p>`, onOk() { const m = tkUse(ACCT); setTimeout(() => { render({ focusSel: '[data-fk="tk-use"]' }); toast(m); }); } }); },
  'inv-enter'(el) {
    const c = invNorm($('#ivin').value); const e = invErr(c, ACCT.email, ACCT);
    setErr('ivin', e); if (e) { $('#ivin').focus(); return; }
    fake(el, '確認しています…', 600, () => { invApply(invFind(c), ACCT); S.ivIn = ''; render({ focusSel: '[data-fk="tk-use"]' }); setTimeout(tkOffer, 200); });
  },
  'open-invite'() { const x = DB.invites.find((i) => i.own && !invErr(i.code)) || DB.invites.find((i) => !invErr(i.code)); if (!x) { toast('使える招待コードがありません'); return; } openInvite(x.code, true); },
  'discord-connect'() { go('discord-cb'); setTimeout(() => { DC.on = true; if (!DC.user) DC.user = ACCT.email.split('@')[0]; if (S.route.name === 'discord-cb') go('discord'); toast(`Discord の ${DC.user} と連携しました`); }, 1200); },
  'discord-off'() { openDlg({ title: 'Discord の連携を外しますか', ok: '外す', okClass: 'danger', body: '<p>これからの抽選結果は Discord に送られなくなります。これまでに送ったメッセージは消えません。</p>', onOk() { DC.on = false; setTimeout(() => { render({ focus: true }); toast('Discord の連携を外しました'); }); } }); },
  'inv-new'() {
    openDlg({ title: '招待を作成する', ok: '作成する', body: field({ id: 'in-mail', label: '送り先のメールアドレス', type: 'email', attrs: 'autocomplete="off" inputmode="email"', hint: '8 文字の招待コードを作ります（運営のコード）。入力すると招待メールを送ります。空のままでも作成できます' }),
      onOk() { const v = $('#in-mail').value.trim(); const e = v && !okMail(v) ? badMail : v && DB.users.some((u) => u.email.toLowerCase() === v.toLowerCase()) ? 'このメールアドレスはもう登録されています' : ''; setErr('in-mail', e); if (e) { $('#in-mail').focus(); return false; }
        const c = invCode(); INVITES.push({ code: c, at: md(new Date()), to: v, by: null, uses: [] });
        setTimeout(() => { render(); toast(`招待コード ${c} を作成しました`); if (v) inviteMail(c); }); } });
  },
  'inv-mail'(el) { const x = INVITES.find((i) => i.code === el.dataset.id); if (x.to) { inviteMail(x.code); return; }
    openDlg({ title: '招待メールを送る', ok: '送る', body: field({ id: 'im-mail', label: '送り先のメールアドレス', type: 'email', req: true, attrs: 'autocomplete="off" inputmode="email"' }),
      onOk() { const v = $('#im-mail').value.trim(); const e = !okMail(v) ? badMail : ''; setErr('im-mail', e); if (e) { $('#im-mail').focus(); return false; } x.to = v; setTimeout(() => { render(); inviteMail(x.code); }); } }); },
  'inv-del'(el) { const i = INVITES.findIndex((x) => x.code === el.dataset.id); if (i >= 0) INVITES.splice(i, 1); render({ focusSel: '[data-fk="inv-new"]' }); toast('招待を取り消しました'); },
  'grant-add'(el) {
    const ps = mine(); if (!ps.length) { toast('先にイベントを作成してください'); return; }
    if (!ACCT.people.length) { toast('先に参加者を追加してください'); return; }
    const pid0 = el?.dataset.pid || (ps.some((p) => p.id === S.ptP) ? S.ptP : (P() && P().owner === S.uid ? P().id : ps[0].id));
    const mid0 = el?.dataset.mid || (S.ptM !== 'all' ? S.ptM : '');
    openDlg({ title: 'pt を付与', ok: '付与する', body: `${evField('ga-p', pid0, 'イベント', ps, 'pt はイベントごとに数えます。')}
      ${personField('ga-m', mid0, '参加者')}`
      + field({ id: 'ga-pt', label: '付与する pt', type: 'number', req: true, attrs: 'inputmode="numeric" min="1" max="10000000"' }) + field({ id: 'ga-memo', label: 'メモ', attrs: 'maxlength="40" autocomplete="off"', hint: '例: スパチャ、メンバーシップ特典' }),
      onOk() { const v = Math.floor(Number($('#ga-pt').value)); if (!(v >= 1 && v <= 1e7)) { setErr('ga-pt', '1〜10,000,000 の数で入力してください'); $('#ga-pt').focus(); return false; }
        const p = ps.find((x) => x.id === $('#ga-p').value); const m = ACCT.people.find((x) => x.id === $('#ga-m').value); if (!p) return false; if (!m) { toast('参加者を選んでください'); return false; }
        (p.grants || (p.grants = [])).push({ id: uid('pg'), mid: m.id, pt: v, memo: $('#ga-memo').value.trim(), at: new Date() });
        if (S.route.name === 'member') S.ppOpen = p.id;
        setTimeout(() => { render(); toast(`${p.name} で ${m.name} さんに ${num(v)}pt を付与しました`); }); } });
  },
  'open-watch'() { S.recvFrom = { ...S.route }; go('watch'); },
  'open-receive-all'(el) {
    const p = P(); const m = p && M(p, el.dataset.mid); if (!m) return;
    if (S.route.name !== 'receive') { S.saved = new Set(); S.savingAll = 'idle'; S.recvFrom = { ...S.route }; go('receive-all', { mid: m.id }); return; }
    const who = rcvWho(p);
    if (who === 'owner') { toast('リンクを発行した配信者のプレビューなので、このまま表示します。参加者には、ログインの有無に合わせた案内が表示されます'); return; }
    if (who === 'guest') { go('join', { mid: m.id }); return; }
    claimLink(p, m); if (isPv()) S.pvDemo = true; go('me'); toast(`「${p.name}」の受け取りリンクを取り込みました`);
  },
  'pv-as'(el) { S.pvAs = el.dataset.k; if (S.route.name === 'join' && S.pvAs !== 'guest') S.route = { name: 'receive', mid: S.route.mid }; render({ focusSel: `[data-fk="pva-${S.pvAs}"]` }); toast(`${PV_AS.find((x) => x[0] === S.pvAs)[1]}として表示しています`); },
  'pv-unclaim'() { const m = M(P(), S.route.mid); if (m) delete m.claim; S.meLinks = S.meLinks.filter((x) => !(x.pid === S.pid && x.mid === S.route.mid)); render({ focus: true }); toast('取り込みを元に戻しました'); },
  'rcv-import'(el) {
    const p = P(); const m = p && M(p, el.dataset.mid); if (!m) return;
    if (isPv()) S.pvDemo = true;
    S.meFill = linkOf(m); S.meFillPid = p.id; S.meSt = 'all'; S.meQ = ''; go('me'); tourStart('imp');
    setTimeout(() => { const b = $('[data-fk="me-add"]'); if (b) b.focus({ preventScroll: true }); }, 60);
  },
  'rcv-join-more'(el) { go('join', { mid: el.dataset.mid }); },
  'join-back'() { go('receive', { mid: S.route.mid }); },
  'join-go'(el) {
    const p = P(); const mid = S.route.mid;
    if (isPv()) { S.pvAs = 'member'; const m = M(p, mid); if (!m) return; claimLink(p, m); S.pvDemo = true; go('me'); toast(`${el.dataset.to === 'signup' ? 'アカウントを作成して' : 'ログインして'}、受け取りリンクを取り込みました`); return; }
    S.claimAfter = { pid: p.id, mid }; S.after = { name: 'me' }; go(el.dataset.to);
  },
  'me-pick'(el) {
    S.meSt = el.dataset.id || 'all'; S.meLim = 20;
    const fk = el.dataset.sfx === '-m' ? 'me-mpick' : el.dataset.fk === 'me-back-all' ? 'mp-all' : el.dataset.fk;
    render({ focusSel: `[data-fk="${fk}"]` });
    const l = $('#me-list'); if (l && l.getBoundingClientRect().top < 0) l.scrollIntoView({ block: 'start' });
  },
  'me-sort'(el) { S.meSort = el.dataset.k; render({ focusSel: `[data-fk="${el.dataset.fk}"]` }); },
  'me-more'() {
    const n = document.querySelectorAll('#me-list .me-st').length; S.meLim = (S.meLim || 20) + 20; const l = $('#me-list'); if (!l) return; l.innerHTML = meListHTML();
    const h = document.querySelectorAll('#me-list .me-st')[n]?.querySelector('h2'); if (h) h.focus(); else $('#me-q')?.focus();
  },
  'demo-me100'() {
    const have = meData().length; if (have >= 100) { dlg.close(); toast('配信者はもう 100 人以上います'); return; }
    const rnd = mulberry32(1127 + have); const now = Date.now(); const day = 864e5;
    const fa = ['ことり', 'みかん', 'しずく', 'ルナ', 'あめ', 'ひまり', 'くろ', 'ゆきな', 'ソラ', 'ねむ', 'もも', 'リオ', 'かすみ', 'ノア', 'つばさ', 'ミナ', 'はく', 'れいな', 'カイ', 'すみれ'];
    const fb = ['', 'ちゃんねる', 'の部屋', ' ch', 'ラジオ', '工房', 'ゲームズ', ' Live'];
    const th = ['雑談', '歌枠', 'ゲーム', '誕生日', '記念', 'コラボ', '耐久', '季節'];
    for (let i = 0; i < 100 - have; i++) {
      const name = `${fa[i % fa.length]}${fb[Math.floor(i / fa.length) % fb.length]}${i >= fa.length * fb.length ? ` ${i}` : ''}`; const owner = `demo-st-${have + i}`;
      const nEv = 1 + Math.floor(rnd() * 3);
      for (let e = 0; e < nEv; e++) {
        const t0 = now - Math.floor(rnd() * 120) * day - i * 36e5; const t = th[(i + e) % th.length];
        const tags = defTags(); const tid = (k) => tags[Math.min(k, tags.length - 1)]?.id || null;
        const g = { ...blankGacha(`${t}ガチャ`), status: 'open', created: t0 };
        g.prizes = [PZ(`${t}の特賞ボイス`, tid(0), 5), PZ(`${t}の壁紙`, tid(1), 20), PZ(`${t}の肩書き`, tid(2), 30, { text: true }), LOSE(45)];
        const m = { id: uid('m'), name: 'みずき', link: true, token: tok() };
        const p = { id: uid('p'), demoSt: true, name: `${t}配信 ${md(new Date(t0))}`, streamer: name, created: t0, used: t0, pin: false, done: rnd() < 0.5, tags, theme: { ...DEFAULT_T }, owner, discord: null, shared: false, members: [m], gachas: [g], files: [], draws: [], grants: [] };
        const nd = 1 + Math.floor(rnd() * 4); const win = g.prizes.filter((z) => !z.lose);
        for (let k = 0; k < nd; k++) p.draws.push({ id: uid('d'), gid: g.id, mid: m.id, n: 1, items: [win[Math.floor(rnd() * win.length)].id], pity: [], pt: 0, at: new Date(t0 + (k + 1) * 6e4) });
        S.data.projects.push(p); S.meLinks.push({ pid: p.id, mid: m.id });
      }
    }
    dlg.close(); Object.assign(S, { meSt: 'all', meStQ: '', meQ: '', meLim: 20, meHi: null, recvFrom: null, pvDemo: false }); go('me'); toast(`配信者を ${100 - have} 人追加して、100 人にしました`);
  },
  'me-jump'(el) { const t = document.getElementById(`ms-${el.dataset.id}`); if (t) { t.scrollIntoView({ behavior: 'smooth', block: 'start' }); t.querySelector('h2')?.focus({ preventScroll: true }); } },
  'open-short'(el) { S.saved = new Set(); S.savingAll = 'idle'; S.recvFrom = { ...S.route }; go('short'); setTimeout(() => { if (S.route.name === 'short') go('receive', { mid: el.dataset.mid }); }, 900); },
  'me-open'(el) { S.pvDemo = false; S.pid = el.dataset.id; S.saved = new Set(); S.savingAll = 'idle'; S.recvFrom = { name: 'me' }; go('receive', { mid: el.dataset.mid }); },
  'me-del'(el) { S.meLinks = S.meLinks.filter((x) => !(x.pid === el.dataset.id && x.mid === el.dataset.mid)); render({ focusSel: '#me-url' }); toast('一覧から外しました'); },
  'me-add'() {
    const v = $('#me-url').value.trim(); let e = '';
    const tokn = v.split(/[/?#]/).filter(Boolean).pop() || '';
    let hit = null; S.data.projects.forEach((p) => p.members.forEach((m) => { if (m.token === tokn && !(hit && hit.pid === S.meFillPid)) hit = { pid: p.id, mid: m.id }; }));
    if (!v) e = '受け取りリンクを貼ってください'; else if (!/\/(dl|s)\//.test(v)) e = '受け取りリンクの形ではありません（…/dl/… か …/s/…）'; else if (!hit) e = 'このリンクの景品は見つかりませんでした'; else if (S.meLinks.some((x) => x.pid === hit.pid && x.mid === hit.mid)) e = 'このリンクはもう入っています';
    setErr('me-url', e); if (e) { $('#me-url').focus(); return; }
    const hp = S.data.projects.find((x) => x.id === hit.pid); const hm = hp && M(hp, hit.mid);
    if (S.uid && hm) claimLink(hp, hm); else S.meLinks.push(hit);
    S.meFill = ''; S.meFillPid = null; if (DB.tour.cur?.id === 'imp') { DB.tour.cur = null; tourKey = ''; saveDB(); }
    render({ focusSel: '#me-url' }); tourPaint(); toast(hp ? `「${hp.name}」の景品をボックスに追加しました` : '受け取りリンクを登録しました');
  },
  'show-pass'() { S.login.show = !S.login.show; render(); },
  login() {
    const e = validateLogin(); const bad = ['email', 'pass'].filter((k) => e[k]);
    const sum = $('#login-sum');
    if (bad.length) { if (bad.length > 1) { sum.innerHTML = `${icon('alert', 'sm')}<span>2 か所を修正してください。</span>`; sum.hidden = false; } else sum.hidden = true; $(bad[0] === 'email' ? '#lg-email' : '#lg-pass').focus(); return; }
    S.login.busy = true; render();
    setTimeout(() => {
      S.login.busy = false; const em = S.login.email.trim().toLowerCase(); const u = DB.users.find((x) => x.email.toLowerCase() === em);
      const msg = !u ? 'メールアドレスかパスワードが違います' : !u.on ? 'このアカウントは停止されています。運営にお問い合わせください' : !u.pw ? 'このアカウントはパスワードを無効にしています。「パスキーでログイン」を使ってください' : u.pass !== S.login.pass ? 'メールアドレスかパスワードが違います' : '';
      if (msg) { render(); const sm = $('#login-sum'); sm.innerHTML = `${icon('alert', 'sm')}<span>${esc(msg)}</span>`; sm.hidden = false; $(u && !u.pw ? '[data-fk="login-pk"]' : '#lg-pass').focus(); return; }
      signIn(u); toast(`${u.name} さんでログインしました`);
    }, 700);
  },
  logout() { if (more.open) more.close(); S.login = { email: '', pass: '', busy: false, show: false }; S.uid = null; S.after = null; bindUser(); go('top'); toast('ログアウトしました'); },
  more() { openMore(); },
  'more-close'() { more.close(); },
  'q-run'(el) { const p = S.data.projects.find((x) => x.id === el.dataset.pid && x.owner === S.uid); if (!p) return; if (S.pid !== p.id) { S.result = null; S.run.mid = null; S.run.q = ''; } S.pid = p.id; go('run', { gid: el.dataset.gid }); },
  'p-tab'(el) { S.ptab = el.dataset.k; S.plim = 30; render({ focusSel: `[data-fk="pt-${el.dataset.k}"]` }); },
  'p-more'() { const n = S.plim || 30; S.plim = n + 30; $('#plist').innerHTML = projListHTML(); const nx = document.querySelectorAll('#plist [data-act="open-project"]')[n]; if (nx) nx.focus(); },
  'p-pin'(el) { const p = projs().find((x) => x.id === el.dataset.pid); if (!p) return; p.pin = !p.pin; if (S.route.name === 'projects') { $('#plist').innerHTML = projListHTML(); const b = $(`#plist [data-act="p-pin"][data-pid="${p.id}"]`); if (b) b.focus(); saveDB(); } else render(); toast(p.pin ? `「${p.name}」をピン留めしました` : 'ピン留めを外しました'); },
  'p-done'(el) { const p = projs().find((x) => x.id === el.dataset.pid); if (!p) return; p.done = !p.done; if (p.done) p.pin = false; render({ y: window.scrollY, focusSel: S.route.name === 'projects' ? '#pq' : '[data-fk="p-done"]' }); toast(p.done ? `「${p.name}」を終了したイベントにしました。一覧の「終了」から確認できます` : `「${p.name}」を開催中に戻しました`); },
  'pt-p'(el) { S.ptP = el.dataset.id; render({ focusSel: '[data-fk="pick-pt"]' }); },
  'lib-p'(el) { S.libP = el.dataset.id; render({ focusSel: '[data-fk="pick-lib"]' }); },
  'pick-set'(el) { const c = PICK[el.dataset.pick]; const p = S.data.projects.find((x) => x.id === el.dataset.id); if (!c || !p) return; pickSet(el, c, p.id, pName(p)); },
  'lp-set'(el) { const c = LP[el.dataset.pick]; if (!c) return; pickSet(el, c, el.dataset.id, el.querySelector('.od-truncate')?.textContent || el.textContent.trim()); },
  /* ---- 数が多い一覧 ---- */
  more(el) { const k = el.dataset.k; const d = Number(el.dataset.d) || 50; S.lim[k] = LIM(k, d) + d; render({ y: window.scrollY, focusSel: `[data-fk="more-${k}"]` }); },
  'sel-clear'(el) { selOf(el.dataset.k).clear(); render({ y: window.scrollY }); },
  'rate-bulk'() {
    const p = P(); const g = p && G(p, S.route.gid); if (!g || !g.prizes.length) return;
    S.bulk.pz = true; selOf('pz').clear();
    render({ y: window.scrollY, focusSel: '[data-fk="bulk-pz"]' }); toast('変更する景品を選んで「排出率を変更する」を押してください');
  },
  'bulk-on'(el) { const k = el.dataset.k; S.bulk[k] = !S.bulk[k]; selOf(k).clear(); render({ y: window.scrollY, focusSel: `[data-fk="bulk-${k}"]` }); },
  'g-st'(el) { gf(el.dataset.g).st = el.dataset.k; limReset('ge', 'lb'); render({ y: window.scrollY, focusSel: `[data-fk="gs-${el.dataset.k}"]` }); },
  'g-ord'(el) {
    const k = el.dataset.g; const on = el.dataset.on ? true : !S.gOrd[k]; S.gOrd[k] = on;
    if (on) { const F = gf(k); F.sort = 'own'; F.q = ''; F.st = 'all'; if (k === 'lib') S.lq = ''; S.bulk[k === 'lib' ? 'lg' : 'g'] = false; selOf(k === 'lib' ? 'lg' : 'g').clear(); }
    limReset('ge', 'lb'); render({ y: window.scrollY, focusSel: `[data-fk="gord-${k}"]` });
  },
  'g-mv'(el) {
    const { pid, gid } = el.dataset; const up = el.dataset.fk.endsWith('-u'); const at = gMove(pid, gid, Number(el.dataset.to)); if (at == null) return;
    render({ y: window.scrollY }); const a = $(`[data-fk="gmv-${gid}-${up ? 'u' : 'd'}"]`), b = $(`[data-fk="gmv-${gid}-${up ? 'd' : 'u'}"]`); (a && !a.disabled ? a : b)?.focus({ preventScroll: true });
    toast(`${num(at + 1)} 番目にしました`);
  },
  'g-import'() {
    const t = P(); if (!t || t.solo) return;
    const lm = new Map(); const L = (p) => lm.get(p) || lm.set(p, gLast(p)).get(p);
    IMP = { t, q: '', sel: new Set(), items: mine().filter((x) => x !== t).flatMap((pp) => pp.gachas.map((g) => ({ pp, g, mv: !!pp.solo, last: L(pp).get(g.id)?.at || 0 }))).sort((a, b) => b.last - a.last) };
    openDlg({ title: `「${t.name}」にガチャを取り込む`, ok: '取り込む', wide: true,
      body: `<p class="small muted">単体のガチャは、このイベントへ<strong>移します</strong>（抽選の記録と pt も併せて移ります）。他のイベントのガチャは<strong>コピー</strong>して取り込み、元のイベントはそのまま残ります。取り込んだガチャは「無効」になり、並びの最下部に入ります。</p>
        <div class="fld"><label for="imp-q">ガチャを検索</label><input id="imp-q" type="search" autocomplete="off" placeholder="ガチャ名・イベント名" data-in="imp-q"></div>
        <div class="srcs imp-list" id="imp-list" role="group" aria-label="取り込むガチャ（最近実行した順）">${impList()}</div>
        <div id="imp-note" class="stack-sm" aria-live="polite">${impNote()}</div>
        <p id="imp-err" class="ferr" role="alert" hidden></p>`,
      onOk() {
        if (!IMP.sel.size) { const e = $('#imp-err'); e.innerHTML = `${icon('alert', 'sm')}<span>取り込むガチャを選んでください</span>`; e.hidden = false; $('#imp-q').focus(); return false; }
        const r = importGachas(t, [...IMP.sel]); S.pid = t.id; gFixRun(); limReset('ge'); IMP = null;
        setTimeout(() => { render({ focusSel: '[data-fk="g-import"]' }); toast(`${num(r.n)} 個のガチャを取り込みました${r.added.length ? `（等級「${r.added.join('・')}」も追加）` : ''}`); });
      } });
    setTimeout(() => $('#imp-q')?.focus());
  },
  'g-clear'(el) { const F = gf(el.dataset.g); F.q = ''; F.st = 'all'; if (el.dataset.g === 'lib') S.lq = ''; limReset('ge', 'lb'); render({ focusSel: el.dataset.g === 'lib' ? '#lq' : '#gq' }); },
  'lib-ev'(el) { const p = projs().find((x) => x.id === el.dataset.pid); if (!p) return; S.pid = p.id; S.result = null; S.run.mid = null; S.run.q = ''; S.histG = 'all'; S.run.gid = p.gachas.find((g) => g.status === 'open')?.id || null; go('gachas'); },
  'run-gp'(el) { S.run.gid = el.dataset.gid; S.result = null; render({ focusSel: '[data-fk="pick-rg"]' }); },
  'pt-m'(el) { S.ptM = el.dataset.id; limReset('pt'); render({ focusSel: '[data-fk="pick-ptm"]' }); },
  'hist-m'(el) { S.histM = el.dataset.id; limReset('h'); render({ focusSel: '[data-fk="pick-hm"]' }); },
  'mem-p'(el) { S.memP = el.dataset.id; limReset('m'); render({ focusSel: '[data-fk="pick-mem"]' }); },
  'f-kind'(el) { S.fkind = el.dataset.k; limReset('f'); render({ y: window.scrollY, focusSel: `[data-fk="fk-${el.dataset.k}"]` }); },
  'd-range'(el) { const k = el.dataset.k; S[`${k}D`] = el.dataset.v; S[`${k}From`] = ''; S[`${k}To`] = ''; limReset(k === 'hist' ? 'h' : k); render({ y: window.scrollY, focusSel: `[data-fk="dr-${k}-${el.dataset.v}"]` }); },
  'bg-open'(el) { const k = el.dataset.k; const xs = gSel(k); let n = 0; const ng = xs.filter(({ g }) => !g.prizes.some((z) => !z.lose)).length;
    xs.forEach(({ g }) => { if (g.prizes.some((z) => !z.lose) && g.status !== 'open') { g.status = 'open'; n++; } }); selOf(k).clear(); gFixRun(); render({ y: window.scrollY });
    toast(`${num(n)} 個を有効にしました${ng ? `。当たりの景品が無い ${num(ng)} 個は無効のままです` : ''}`); },
  'bg-stop'(el) { const k = el.dataset.k; const xs = gSel(k); let n = 0; xs.forEach(({ g }) => { if (g.status === 'open') { g.status = 'draft'; n++; } }); selOf(k).clear(); gFixRun(); render({ y: window.scrollY }); toast(`${num(n)} 個を無効にしました。ガチャ実行画面には表示されません`); },
  'bg-move'(el) {
    const k = el.dataset.k; const xs = gSel(k); const ok = xs.filter(({ p, g }) => !gHasDraws(p, g)); const ng = xs.length - ok.length;
    const ts = projs(); if (!ts.length) { toast('移す先のイベントがありません。先にイベントを作成してください'); return; }
    if (!ok.length) { toast('抽選の記録があるガチャは、記録を守るため移せません'); return; }
    const cur = (evOrder(ts.filter((x) => !x.done && !ok.every(({ p }) => p === x)))[0] || ts[0]).id;
    openDlg({ title: `${num(ok.length)} 個のガチャをイベントへ移す`, ok: '移す', body: `${evField('bm-pid', cur, '移す先のイベント', ts)}<p class="small">等級・景品・天井も併せて移ります。</p>${ng ? `<p class="small muted">抽選の記録がある ${num(ng)} 個は、記録を守るため移しません。</p>` : ''}`,
      onOk() {
        const t = ts.find((x) => x.id === $('#bm-pid').value); if (!t) return false;
        let n = 0; const added = new Set();
        ok.forEach(({ p, g }) => { if (p === t) return; adoptTags(t, g, p.tags).forEach((a) => added.add(a)); p.gachas = p.gachas.filter((x) => x !== g); t.gachas.push(g); if (p.solo) S.data.projects = S.data.projects.filter((x) => x !== p); n++; });
        selOf(k).clear(); if (!P()) S.pid = t.id;
        setTimeout(() => { gFixRun(); render({ y: window.scrollY }); toast(`${num(n)} 個を「${t.name}」に移しました${added.size ? `（等級「${[...added].join('・')}」も追加）` : ''}`); });
      } });
  },
  'bg-del'(el) {
    const k = el.dataset.k; const xs = gSel(k); const ok = xs.filter(({ p, g }) => !gHasDraws(p, g)); const ng = xs.length - ok.length;
    if (!ok.length) { toast('抽選の記録があるガチャは、記録を守るため削除できません。無効にしてください'); return; }
    openDlg({ title: `${num(ok.length)} 個のガチャを削除しますか`, ok: '削除する', okClass: 'danger-solid', body: `<p class="small">${ok.slice(0, 5).map(({ g }) => `「${esc(g.name)}」`).join('')}${ok.length > 5 ? ` 他 ${num(ok.length - 5)} 個` : ''}を削除します。元に戻せません。</p>${ng ? `<p class="small muted">抽選の記録がある ${num(ng)} 個は、記録を守るため削除しません。</p>` : ''}`,
      onOk() {
        ok.forEach(({ p, g }) => { if (p.solo) S.data.projects = S.data.projects.filter((x) => x !== p); else p.gachas = p.gachas.filter((x) => x !== g); });
        selOf(k).clear(); if (!P()) S.pid = projs()[0]?.id || null;
        setTimeout(() => { gFixRun(); render({ y: window.scrollY }); toast(`${num(ok.length)} 個のガチャを削除しました`); });
      } });
  },
  'bz-rate'() {
    const p = P(); const g = p && G(p, S.route.gid); if (!g) return; const zs = g.prizes.filter((z) => selOf('pz').has(z.id)); if (!zs.length) return;
    openDlg({ title: `${num(zs.length)} 件の排出率を変更する`, ok: '変更する', body: field({ id: 'bz-v', label: '1 件あたりの排出率（%）', type: 'number', req: true, attrs: 'min="0.01" max="100" step="0.01" inputmode="decimal"', hint: `今の合計は ${rateSum(g)}% です。選んだ景品をすべて同じ値にします。` }),
      onOk() { const v = Number($('#bz-v').value); if (!(v > 0 && v <= 100)) { setErr('bz-v', '0.01〜100 の数を入力してください'); $('#bz-v').focus(); return false; }
        zs.forEach((z) => { z.rate = v; }); selOf('pz').clear(); setTimeout(() => { render({ y: window.scrollY }); toast(`${num(zs.length)} 件を ${v}% にしました（合計 ${rateSum(g)}%）`); }); } });
  },
  'bz-tag'() {
    const p = P(); const g = p && G(p, S.route.gid); if (!g) return; const zs = g.prizes.filter((z) => selOf('pz').has(z.id)); const w = zs.filter((z) => !z.lose);
    if (!w.length) { toast('ハズレの等級は変更できません'); return; }
    openDlg({ title: `${num(w.length)} 件の等級を変更する`, ok: '変更する', body: `<div class="fld"><label for="bz-t">等級</label><select id="bz-t" class="sel">${TAGS.map((t) => `<option value="${t.id}">${esc(t.name)}</option>`).join('')}<option value="">等級なし</option></select>${zs.length > w.length ? `<p class="hint">ハズレ ${num(zs.length - w.length)} 件はそのままです。</p>` : ''}</div>`,
      onOk() { const t = $('#bz-t').value || null; w.forEach((z) => { z.tag = t; }); selOf('pz').clear(); setTimeout(() => { render({ y: window.scrollY }); toast(`${num(w.length)} 件の等級を「${t ? tagOf(t).name : '等級なし'}」にしました`); }); } });
  },
  'bz-kind'() {
    const p = P(); const g = p && G(p, S.route.gid); if (!g) return; const zs = g.prizes.filter((z) => selOf('pz').has(z.id)); const w = zs.filter((z) => !z.lose);
    if (!w.length) { toast('ハズレの渡し方は変更できません'); return; }
    const cur = w.every((z) => pzKind(z) === pzKind(w[0])) ? pzKind(w[0]) : 'file';
    openDlg({ title: `${num(w.length)} 件の渡し方を変更する`, ok: '変更する', body: `${pzKindSeg('bz-k', cur)}
      <div data-pzk="file" ${cur === 'file' ? '' : 'hidden'}><p class="hint">ファイルは、景品ごとに選び直してください（選ぶまでは「未設定」になります）。</p></div>
      <div data-pzk="text" ${cur === 'text' ? '' : 'hidden'}><p class="hint">景品の名前をテキストとして渡します。</p><p class="free-note small">${icon('check', 'sm')}${TEXT_FREE}（容量 0）</p></div>
      <div data-pzk="ship" ${cur === 'ship' ? '' : 'hidden'}><p class="hint">配信者が自分で送る景品になります。</p></div>${zs.length > w.length ? `<p class="hint">ハズレ ${num(zs.length - w.length)} 件はそのままです。</p>` : ''}`,
      onOk() {
        const kd = document.querySelector('input[name="bz-k"]:checked')?.value || 'file'; const L = Object.fromEntries(PZ_KINDS);
        w.forEach((z) => { if (pzKind(z) === kd) return; delete z.text; delete z.ship; delete z.body; if (kd !== 'file') z.fileId = null; if (kd === 'text') z.text = true; if (kd === 'ship') z.ship = true; });
        selOf('pz').clear(); setTimeout(() => { render({ y: window.scrollY }); toast(`${num(w.length)} 件の渡し方を「${L[kd]}」にしました`); });
      } });
  },
  'bz-del'() {
    const p = P(); const g = p && G(p, S.route.gid); if (!g) return; const zs = g.prizes.filter((z) => selOf('pz').has(z.id)); if (!zs.length) return;
    const used = new Set(p.draws.filter((d) => d.gid === g.id).flatMap((d) => d.items)); const ok = zs.filter((z) => !used.has(z.id)); const ng = zs.length - ok.length;
    if (!ok.length) { toast('当たった記録がある景品は、受け取りページから消えないよう削除できません'); return; }
    openDlg({ title: `${num(ok.length)} 件の景品を削除しますか`, ok: '削除する', okClass: 'danger-solid', body: `<p class="small">${ok.slice(0, 5).map((z) => `「${esc(z.name)}」`).join('')}${ok.length > 5 ? ` 他 ${num(ok.length - 5)} 件` : ''}を削除します。元に戻せません。</p>${ng ? `<p class="small muted">当たった記録がある ${num(ng)} 件は、受け取りページから消えないよう削除しません。</p>` : ''}`,
      onOk() { const del = new Set(ok.map((z) => z.id)); g.prizes = g.prizes.filter((z) => !del.has(z.id)); const stop = g.status === 'open' && !g.prizes.some((z) => !z.lose); if (stop) g.status = 'draft'; selOf('pz').clear();
        setTimeout(() => { gFixRun(); render({ y: window.scrollY }); toast(`${num(ok.length)} 件の景品を削除しました${stop ? '。当たりが無くなったので無効にしました' : ''}`); }); } });
  },
  'bm-grant'() {
    const ids = [...selOf('m')].filter((id) => ACCT.people.some((m) => m.id === id)); if (!ids.length) return;
    const ps = mine(); if (!ps.length) { toast('先にイベントを作成してください'); return; }
    const cur = (ps.find((p) => p.id === S.memP) || evOrder(ps.filter((p) => !p.done))[0] || ps[0]).id;
    openDlg({ title: `${num(ids.length)} 人に pt を付与`, ok: '付与する', body: evField('bmg-p', cur, 'イベント', ps, 'pt はイベントごとに数えます。') + field({ id: 'bmg-pt', label: '1 人あたりの pt', type: 'number', req: true, attrs: 'inputmode="numeric" min="1" max="10000000"' }) + field({ id: 'bmg-memo', label: 'メモ', attrs: 'maxlength="40" autocomplete="off"', hint: '例: 参加賞、イベントの配布' }),
      onOk() { const v = Math.floor(Number($('#bmg-pt').value)); if (!(v >= 1 && v <= 1e7)) { setErr('bmg-pt', '1〜10,000,000 の数で入力してください'); $('#bmg-pt').focus(); return false; }
        const p = ps.find((x) => x.id === $('#bmg-p').value); if (!p) return false; const at = new Date(); const memo = $('#bmg-memo').value.trim();
        ids.forEach((mid) => (p.grants || (p.grants = [])).push({ id: uid('pg'), mid, pt: v, memo, at })); selOf('m').clear();
        setTimeout(() => { render({ y: window.scrollY }); toast(`${p.name} で ${num(ids.length)} 人に ${num(v)}pt ずつ付与しました`); }); } });
  },
  'bm-del'() {
    const ms = ACCT.people.filter((m) => selOf('m').has(m.id)); if (!ms.length) return;
    const st = peopleStats(); const used = ms.filter((m) => st.get(m.id)?.evs.size || mine().some((p) => p.draws.some((d) => d.mid === m.id))).length;
    openDlg({ title: `${num(ms.length)} 人を削除しますか`, ok: '削除する', okClass: 'danger-solid', body: `<p>${ms.slice(0, 5).map((m) => `${esc(m.name)} さん`).join('、')}${ms.length > 5 ? ` 他 ${num(ms.length - 5)} 人` : ''}を名簿から削除します。</p>${used ? `<p class="small muted" style="margin-top: var(--s2)">このうち ${num(used)} 人は抽選か pt の記録があります。その記録も削除され、受け取りリンクも開けなくなります。元に戻せません。</p>` : '<p class="small muted" style="margin-top: var(--s2)">どの人も、まだどのイベントでも使われていません。</p>'}`,
      onOk() { removePeople(new Set(ms.map((m) => m.id))); selOf('m').clear(); setTimeout(() => { render({ y: window.scrollY }); toast(`${num(ms.length)} 人を削除しました`); }); } });
  },
  'bf-del'() {
    const fs = ACCT.lib.filter((f) => selOf('f').has(f.id)); if (!fs.length) return; const um = fileUseMap(); const us = fs.flatMap((f) => um.get(f.id) || []);
    openDlg({ title: `${num(fs.length)} 件のファイルを削除しますか`, ok: '削除する', okClass: 'danger-solid', body: `<p class="small">${fs.slice(0, 5).map((f) => `「${esc(f.name)}」`).join('')}${fs.length > 5 ? ` 他 ${num(fs.length - 5)} 件` : ''}（${fmtSize(fs.reduce((a, f) => a + f.size, 0))}）を削除します。</p>${us.length ? `<p class="small muted" style="margin-top: var(--s2)">${num(us.length)} 件の景品で使われています。削除すると、それらの景品は「渡すファイル: 後で設定」になります。</p>` : '<p class="small muted" style="margin-top: var(--s2)">どの景品にも使われていません。</p>'}`,
      onOk() { us.forEach((u) => { u.z.fileId = null; }); const del = new Set(fs.map((f) => f.id)); for (let i = ACCT.lib.length - 1; i >= 0; i--) if (del.has(ACCT.lib[i].id)) ACCT.lib.splice(i, 1); del.forEach((id) => BLOBS.delete(id)); selOf('f').clear();
        setTimeout(() => { render({ y: window.scrollY }); toast(`${num(fs.length)} 件のファイルを削除しました`); }); } });
  },
  'demo-many'() {
    if (!S.uid) { toast('ログインしてから使ってください'); return; }
    const have = projs().length; if (have >= 100) { toast('もう 100 個以上あります'); return; }
    const th = ['雑談', '歌枠', 'ゲーム', '誕生日', '記念', 'コラボ', '耐久', '季節'];
    const src = mine().find((p) => !p.solo && p.gachas.length); const day = 86400000; const now = Date.now();
    for (let i = 0; i < 100 - have; i++) {
      const t = now - (i + 1) * 3 * day; const d = new Date(t);
      const p = { id: uid('p'), name: `${d.getFullYear()}年${d.getMonth() + 1}月 ${th[i % th.length]}配信 #${100 - have - i}`, streamer: P()?.streamer || ACCT.name, created: t, used: t, pin: i === 6 || i === 21, done: i >= 45, tags: src ? structuredClone(src.tags) : defTags(), theme: ACCT.theme, owner: S.uid, discord: null, shared: false, members: ACCT.people, gachas: [], files: ACCT.lib, draws: [], grants: [] };
      if (src && i % 3 === 0) p.gachas.push({ ...structuredClone(src.gachas[0]), id: uid('g'), name: `${th[i % th.length]}ガチャ`, status: i % 9 === 0 && i < 45 ? 'open' : 'draft' });
      S.data.projects.push(p);
    }
    dlg.close(); S.pq = ''; S.ptab = 'live'; S.plim = 30; go('projects'); toast(`イベントを ${100 - have} 個追加して、100 個にしました`);
  },
  'demo-huge'() {
    if (!S.uid) { toast('ログインしてから使ってください'); return; }
    if (mine().some((p) => p.big)) { toast('「大量データ」のイベントはもうあります'); return; }
    const rnd = mulberry32(20261127); const now = Date.now(); const day = 864e5;
    const src = mine().find((p) => !p.solo && p.gachas.some((g) => g.prizes.some((z) => !z.lose)));
    const tags = src ? structuredClone(src.tags) : defTags(); const tid = (i) => tags[Math.min(i, tags.length - 1)]?.id || null;
    const p = { id: uid('p'), big: true, name: '大量データ（ガチャ 1000 個）', streamer: ACCT.name || '配信者', created: now, used: now, pin: true, done: false, tags, theme: ACCT.theme, owner: S.uid, discord: null, shared: false, members: ACCT.people, gachas: [], files: ACCT.lib, draws: [], grants: [] };
    /* ファイル 500 件（中身の無いデモ） */
    const kinds = [['image', 'png', 2e5], ['image', 'jpg', 3e5], ['audio', 'mp3', 6e5], ['video', 'mp4', 9e5], ['file', 'zip', 4e5], ['file', 'pdf', 2e5]];
    const fids = [];
    for (let i = 0; i < 500; i++) { const [k, ext, sz] = kinds[i % kinds.length]; const f = { id: uid('f'), name: `素材_${String(i + 1).padStart(3, '0')}.${ext}`, kind: k, size: Math.round(sz * (0.1 + 0.5 * rnd())) }; ACCT.lib.push(f); fids.push(f.id); }
    /* 参加者 1000 人（すべてのイベントで共通） */
    const fam = ['さとう', 'すずき', 'たかはし', 'たなか', 'いとう', 'わたなべ', 'やまもと', 'なかむら', 'こばやし', 'かとう', 'よしだ', 'やまだ', 'ささき', 'やまぐち', 'まつもと', 'いのうえ', 'きむら', 'はやし', 'しみず', 'やまざき'];
    const giv = ['あおい', 'ひなた', 'そら', 'ゆい', 'はると', 'めい', 'れん', 'さくら', 'ゆうと', 'みお', 'かい', 'りん', 'そうた', 'ここな', 'いつき', 'ねね', 'あさひ', 'こはる', 'たいが', 'すず', 'ほのか', 'りく', 'ゆず', 'みなと', 'あかり'];
    const names = new Set(ACCT.people.map((m) => m.name)); const ppl = [];
    for (let i = 0; ppl.length < 1000; i++) { const n = `${fam[i % fam.length]}${giv[Math.floor(i / fam.length) % giv.length]}${i >= fam.length * giv.length ? Math.floor(i / (fam.length * giv.length)) + 1 : ''}`; if (names.has(n)) continue; names.add(n); const m = { id: uid('m'), name: n, link: true, token: tok() }; ACCT.people.push(m); ppl.push(m); }
    /* 景品 200 個のガチャ */
    const bigG = { ...blankGacha('景品 200 個のガチャ'), status: 'open', created: now, pity: { per: { on: true, n: 10, tag: tid(1) }, total: { on: false, n: 50, tag: tid(0) } } };
    const band = [[10, 3], [30, 12], [60, 35], [100, 50]]; let made = 0;
    band.forEach(([cnt, share], b) => { for (let i = 0; i < cnt; i++) { bigG.prizes.push(PZ(`${tags[Math.min(b, tags.length - 1)]?.name || '景品'} の景品 ${String(made + 1).padStart(3, '0')}`, tid(b), Math.round((share / cnt) * 100) / 100, { fileId: fids[made % fids.length] })); made++; } });
    const rs = bigG.prizes.reduce((a, z) => a + z.rate, 0); bigG.prizes[bigG.prizes.length - 1].rate = Math.round((bigG.prizes[bigG.prizes.length - 1].rate + 100 - rs) * 100) / 100;
    p.gachas.push(bigG);
    /* 他のガチャ 999 個（5 個に 1 つを有効） */
    const th = ['雑談', '歌枠', 'ゲーム', '誕生日', '記念', 'コラボ', '耐久', '季節', '深夜', '朝活'];
    for (let i = 0; i < 999; i++) {
      const g = { ...blankGacha(`${th[i % th.length]}ガチャ ${String(i + 1).padStart(3, '0')}`), status: i % 5 === 0 ? 'open' : 'draft', created: now - (i + 1) * 36e5, ptPerRoll: [100, 300, 500][i % 3] };
      g.pity.per.tag = tid(1); g.pity.total.tag = tid(0);
      g.prizes = [PZ(`${th[i % th.length]}の特賞`, tid(0), 5, { fileId: fids[i % fids.length] }), PZ(`${th[i % th.length]}の景品`, tid(2), 25, { fileId: fids[(i + 7) % fids.length] }), LOSE(70)];
      p.gachas.push(g);
    }
    /* 抽選 10000 回（3 割は景品 200 個のガチャ）。よく抽選する参加者ほど多い */
    const open = p.gachas.filter((g) => g.status === 'open'); const cum = new Map();
    const pickZ = (g) => { let c = cum.get(g); if (!c) { let a = 0; c = g.prizes.map((z) => (a += z.rate)); cum.set(g, c); } const r = rnd() * c[c.length - 1]; let k = 0; while (c[k] < r) k++; return g.prizes[k].id; };
    const ds = [];
    for (let i = 0; i < 10000; i++) {
      const g = rnd() < 0.3 ? bigG : open[Math.floor(rnd() * open.length)]; const m = ppl[Math.floor(Math.pow(rnd(), 2) * ppl.length)];
      const r = rnd(); const n = r < 0.6 ? 1 : r < 0.95 ? unitRolls(g) : unitRolls(g) * 3;
      const items = []; for (let k = 0; k < n; k++) items.push(pickZ(g));
      const d = { id: uid('d'), gid: g.id, mid: m.id, n, items, pity: [], pt: cost(g, n), at: new Date(now - Math.pow(rnd(), 1.6) * 60 * day) }; if (rnd() < 0.01) d.voided = true;
      ds.push(d);
    }
    p.draws = ds.sort((a, b) => a.at - b.at);
    /* pt の付与（400 人） */
    for (let i = 0; i < 400; i++) p.grants.push({ id: uid('pg'), mid: ppl[i].id, pt: 1000 * (1 + Math.floor(rnd() * 30)), memo: ['スパチャ', 'メンバーシップ特典', '参加賞'][i % 3], at: new Date(now - (61 + rnd() * 10) * day) });
    S.data.projects.push(p);
    dlg.close(); S.pid = p.id; S.result = null; S.run.mid = null; S.run.q = ''; S.run.gid = bigG.id; S.lim = {}; S.sel = {}; S.bulk = {};
    go('gachas');
    let saved = false; try { saved = (localStorage.getItem(LS) || '').includes(p.id); } catch (e) { /* 読めない場合は保存できていない扱い */ }
    toast(saved ? 'ガチャ 1000 個・参加者 1000 人・抽選 10000 回・ファイル 500 件を追加しました' : '追加しました。ブラウザの保存容量を超えたため、再読み込みすると元に戻ります');
  },
  'open-project'(el) { S.pid = el.dataset.pid; S.result = null; S.run.mid = null; S.run.q = ''; S.histG = 'all'; const p = P(); S.run.gid = p.gachas.find((g) => g.status === 'open')?.id || null; go('dash'); },
  'new-project'() {
    openDlg({ title: '新しいイベント', ok: '作成する', body: field({ id: 'np-name', label: 'イベント名', req: true, attrs: 'maxlength="40" autocomplete="off"', hint: '例: 12月 クリスマス配信' }) + field({ id: 'np-st', label: '配信者名', req: true, value: P()?.streamer || ACCT.name, attrs: 'maxlength="30" autocomplete="off"' }),
      onOk() { const n = $('#np-name').value.trim(), s = $('#np-st').value.trim(); setErr('np-name', n ? '' : 'イベント名を入力してください'); setErr('np-st', s ? '' : '配信者名を入力してください'); if (!n || !s) { $(!n ? '#np-name' : '#np-st').focus(); return false; }
        const p = { id: uid('p'), name: n, streamer: s, created: Date.now(), used: Date.now(), tags: defTags(), theme: ACCT.theme, owner: S.uid, discord: null, shared: false, members: ACCT.people, gachas: [], files: ACCT.lib, draws: [], grants: [] }; S.data.projects.push(p); S.pid = p.id; S.result = null; S.run.gid = null; S.run.mid = null; setTimeout(() => { go('dash'); toast('イベントを作成しました'); }); } });
  },
  'new-gacha'() {
    const inLib = S.route.name === 'lib' || !!P()?.solo;
    const sources = mine().flatMap((pp) => pp.gachas.map((g) => ({ pp, g })));
    const srcT = (pp, g) => (pp.solo ? esc(g.name) : !inLib && pp.id === S.pid ? esc(g.name) : `${esc(pp.name)} / ${esc(g.name)}`);
    const srcS = (pp) => (pp.solo ? '単体 · ' : !inLib && pp.id === S.pid ? '' : inLib ? 'イベント · ' : '別のイベント · ');
    const body = `<fieldset class="seg" aria-label="作成方法"><legend class="sr-only">作成方法</legend>
        <label><input type="radio" name="cs-tab" value="new" checked data-in="cs-tab">新規作成</label>
        <label><input type="radio" name="cs-tab" value="preset" data-in="cs-tab">プリセット</label>
        <label><input type="radio" name="cs-tab" value="copy" data-in="cs-tab">コピーする</label>
      </fieldset>
      <div id="cs-preset" class="presets" role="radiogroup" aria-label="プリセット" hidden>${PRESETS.map((t) => `<label class="preset"><input class="sr-only" type="radio" name="cs-preset" value="${t.id}" data-in="cs-preset"><span class="row-title">${t.label}</span><span class="small muted num">${t.price}</span><span class="small muted num">景品 ${t.make().prizes.filter((z) => !z.lose).length}</span></label>`).join('')}</div>
      <div id="cs-copy" class="stack-md" hidden>
        <div class="fld"><label for="cs-q">元のガチャを検索</label><input id="cs-q" type="search" autocomplete="off" data-in="cs-q"></div>
        <div class="srcs" role="radiogroup" aria-label="元のガチャ" id="cs-srcs">${sources.map(({ pp, g }) => `<label class="src" data-name="${esc(`${pp.name} ${g.name}`)}"><input type="radio" name="cs-src" value="${pp.id}:${g.id}" data-in="cs-src"><span class="row-main"><span class="row-title od-truncate">${srcT(pp, g)}</span><span class="row-sub">${srcS(pp)}景品 ${winsOf(g)} · ${priceText(g)}</span></span></label>`).join('')}<p id="cs-none" class="small muted" ${sources.length ? 'hidden' : ''}>見つかりません</p></div>
      </div>
      ${field({ id: 'ng-name', label: '名前', req: true, attrs: 'maxlength="40" autocomplete="off" placeholder="新しいガチャ"' })}
      <p id="cs-err" class="ferr" role="alert" hidden></p>`;
    openDlg({ title: inLib ? '新しいガチャ（単体）' : '新しいガチャ', ok: '作成する', wide: true, body: (inLib ? '<p class="small muted">どのイベントにも追加せずに作成します。後から「イベントに追加」で移せます。</p>' : '') + body,
      onOk() {
        const tab = dlg.querySelector('[name="cs-tab"]:checked').value;
        const n = $('#ng-name').value.trim();
        const err = $('#cs-err');
        const fail = (m, sel) => { err.innerHTML = `${icon('alert', 'sm')}<span>${esc(m)}</span>`; err.hidden = false; if (sel) $(sel).focus(); return false; };
        let g;
        if (tab === 'preset') {
          const pr = dlg.querySelector('[name="cs-preset"]:checked');
          if (!pr) return fail('プリセットを選んでください', '[name="cs-preset"]');
          g = fromPreset(pr.value); if (n) g.name = n; g._src = TAGS0;
        } else if (tab === 'copy') {
          const sr = dlg.querySelector('[name="cs-src"]:checked');
          if (!sr) return fail('元のガチャを選んでください', '#cs-q');
          const [ppid, gid] = sr.value.split(':'); const src = G(S.data.projects.find((x) => x.id === ppid), gid);
          g = cloneGacha(src, n || `${src.name} のコピー`); g._src = S.data.projects.find((x) => x.id === ppid).tags;
        } else {
          if (!n) { setErr('ng-name', '名前を入力してください'); $('#ng-name').focus(); return false; }
          g = blankGacha(n);
        }
        if (inLib) {
          const sp = soloOf(g); if (g._src) adoptTags(sp, g, g._src); delete g._src;
          S.data.projects.push(sp); S.pid = sp.id; S.result = null; S.run.gid = null; S.run.mid = null;
          setTimeout(() => { go('gacha', { gid: g.id }); toast(tab === 'copy' ? '単体のガチャとしてコピーしました' : '単体のガチャを作成しました。景品を追加してください'); });
          return;
        }
        const addedT = g._src ? adoptTags(P(), g, g._src) : []; delete g._src;
        P().gachas.push(g);
        if (addedT.length) setTimeout(() => toast(`等級「${addedT.join('・')}」をこのイベントに追加しました`), 2800);
        setTimeout(() => { go('gacha', { gid: g.id }); toast(tab === 'new' ? 'ガチャを作成しました。景品を追加してください' : tab === 'preset' ? 'プリセットからガチャを作成しました。景品の仮置きを修正してください' : 'ガチャをコピーしました'); });
      } });
  },
  'open-lg'(el) { const p = S.data.projects.find((x) => x.id === el.dataset.pid && x.owner === S.uid); if (!p) return; S.pid = p.id; S.result = null; S.run.mid = null; S.run.q = ''; S.histG = 'all'; S.run.gid = p.gachas.find((g) => g.status === 'open')?.id || null; go('gacha', { gid: el.dataset.gid }); },
  'gacha-to-proj'(el) {
    const sp = P(); const g = sp && G(sp, el.dataset.gid); const t = projs().find((x) => x.id === $('#gp-pid')?.value);
    if (!sp || !sp.solo || !g || !t) return;
    const n = sp.draws.length;
    openDlg({ title: 'イベントに追加', ok: '追加する', body: `<p class="small">「${esc(g.name)}」を「${esc(t.name)}」に移します。等級・景品・天井${n ? `と、抽選の記録 ${num(n)} 件・pt` : ''}も併せて移ります。</p>${n ? '<p class="small muted">抽選の記録があるガチャは、後でイベントから外せません。</p>' : ''}`,
      onOk() {
        const added = adoptTags(t, g, sp.tags);
        t.gachas.push(g); t.draws.push(...sp.draws); t.draws.sort((a, b) => +a.at - +b.at); t.grants = (t.grants || []).concat(sp.grants || []);
        S.data.projects = S.data.projects.filter((x) => x !== sp); S.pid = t.id; S.result = null; S.run.mid = null;
        S.run.gid = g.status === 'open' ? g.id : t.gachas.find((x) => x.status === 'open')?.id || null;
        if (S.histP === sp.id) S.histP = t.id; if (S.ptP === sp.id) S.ptP = t.id; if (S.ppOpen === sp.id) S.ppOpen = t.id;
        setTimeout(() => { go('gacha', { gid: g.id }); toast(`「${g.name}」を${t.name}に追加しました${added.length ? `（等級「${added.join('・')}」も追加）` : ''}`); });
      } });
  },
  'solo-del'() {
    const sp = P(); if (!sp || !sp.solo) return; const g = sp.gachas[0]; const n = sp.draws.length;
    openDlg({ title: 'ガチャを削除', ok: '削除する', okClass: 'danger-solid', body: `<p class="small">単体のガチャ「${esc(g ? g.name : sp.name)}」を削除します。${n ? `抽選の記録 ${num(n)} 件と、このガチャの pt の記録も削除されます。` : ''}元に戻せません。</p>`,
      onOk() { S.data.projects = S.data.projects.filter((x) => x !== sp); if (S.histP === sp.id) S.histP = 'all'; if (S.ptP === sp.id) S.ptP = 'all'; S.pid = projs()[0]?.id || null; S.result = null; S.run.mid = null; S.run.gid = P()?.gachas.find((x) => x.status === 'open')?.id || null; setTimeout(() => { go('lib'); toast('ガチャを削除しました'); }); } });
  },
  'gacha-release'(el) {
    const p = P(); const g = p && G(p, el.dataset.gid); if (!p || p.solo || !g) return;
    if (p.draws.some((d) => d.gid === g.id)) { toast('抽選の記録があるので外せません。「コピーする」で複製してください'); return; }
    openDlg({ title: 'イベントから外す', ok: '外す', body: `<p class="small">「${esc(g.name)}」を「${esc(p.name)}」から外して、単体のガチャにします。等級は今の設定をそのまま持っていきます。</p>`,
      onOk() {
        S.data.projects.push(soloOf(g, structuredClone(p.tags))); p.gachas = p.gachas.filter((x) => x !== g);
        if (S.run.gid === g.id) { S.run.gid = p.gachas.find((x) => x.status === 'open')?.id || null; S.result = null; }
        setTimeout(() => { go('gachas'); toast(`「${g.name}」を単体のガチャにしました（「ガチャ（すべて）」にあります）`); });
      } });
  },
  'copy-text'(el) { const t = el.dataset.t; copyText(t).then((ok) => toast(ok ? (t.length > 30 ? 'テキストをコピーしました' : `「${t}」をコピーしました`) : 'コピーできませんでした')); },
  publish(el) { const g = G(P(), el.dataset.gid); if (!g || !g.prizes.some((z) => !z.lose)) return; g.status = 'open'; if (!S.run.gid) S.run.gid = g.id; render({ focusSel: '#main h1' }); toast(`「${g.name}」を有効にしました`); },
  'add-prize'(el) {
    const p = P(); const g = G(p, el.dataset.gid);
    openDlg({ title: '景品を追加', ok: '追加', body: `${field({ id: 'pz-name', label: '景品の名前', req: true, attrs: 'maxlength="40" autocomplete="off"' })}
      <div class="fld"><label for="pz-tag">等級</label><select id="pz-tag" class="sel">${TAGS.map((t) => `<option value="${t.id}">${esc(t.name)}</option>`).join('')}<option value="">等級なし</option><option value="lose">ハズレ</option></select><p class="hint">等級は「等級」の画面で追加したり並べ替えたりできます。</p></div>
      ${field({ id: 'pz-rate', label: '排出率（%）', type: 'number', req: true, attrs: 'min="0.01" max="100" step="0.01" inputmode="decimal"', hint: `今の合計は ${rateSum(g)}% です` })}
      ${pzKindSeg('pz-k', 'file')}
      <div data-pzk="file">${fileField('pz-file', '渡すファイル')}<p class="hint">当たった人は、受け取りページからこのファイルを保存できます。新しいファイルは、上のバーの「ファイル」でアップロードします。</p></div>
      <div data-pzk="text" hidden><div class="fld"><label for="pz-body">渡すテキスト</label><textarea id="pz-body" rows="3" maxlength="500" placeholder="例: シリアルコード、肩書き、メッセージ、共有リンク" data-in="pz-body"></textarea><p class="hint">空のときは景品の名前をそのまま渡します。当たった人は受け取りページでコピーできます。500 文字まで。</p></div><p class="free-note small">${icon('link', 'sm')}<span><b>大きなファイルは共有リンクで。</b>${CLOUD_EX} などの共有リンクを入れると、受け取りページに「開く」ボタンが表示されます。</span></p><p class="small pz-url-note" hidden>${icon('check', 'sm')} リンクとして渡します。共有の設定を「リンクを知っている全員が閲覧可」にしてください。</p><p class="free-note small">${icon('check', 'sm')}${TEXT_FREE}（容量 0）</p></div>
      <div data-pzk="ship" hidden><p class="hint">配信者が自分で送る景品です。受け取りページには「配信者から発送されます」と表示されます。</p></div>`,
      onOk() {
        const n = $('#pz-name').value.trim(); const r = Number($('#pz-rate').value); const t = $('#pz-tag').value;
        setErr('pz-name', n ? '' : '景品の名前を入力してください');
        const rOk = r > 0 && r <= 100; setErr('pz-rate', rOk ? '' : '0.01〜100 の数を入力してください');
        if (!n || !rOk) { $(!n ? '#pz-name' : '#pz-rate').focus(); return false; }
        const kd = document.querySelector('input[name="pz-k"]:checked')?.value || 'file'; const lose = t === 'lose';
        g.prizes.push({ id: uid('z'), name: n, tag: lose || !t ? null : t, rate: r, lose, msg: lose ? '次回の挑戦をお待ちしています' : '', fileId: !lose && kd === 'file' ? $('#pz-file').value || null : null, ...(!lose && kd === 'text' ? { text: true, body: $('#pz-body').value.trim() } : {}), ...(!lose && kd === 'ship' ? { ship: true } : {}) });
        setTimeout(() => { render({ focusSel: '[data-fk="add-prize"]' }); toast(`「${n}」を追加しました`); });
      } });
  },
  'sim-quick'(el) { S.simN = Number(el.dataset.n); render(); },
  pick(el) { S.run.mid = S.run.mid === el.dataset.mid ? null : el.dataset.mid; render(); },
  'add-member-run'() { const err = addMember(S.run.q, (m) => { S.run.mid = m.id; S.run.q = ''; }); if (err) { toast(err); return; } render({ focusSel: '#run-count' }); toast('参加者を追加して選びました'); },
  quick(el) { S.run.count = Number(el.dataset.n); render(); },
  'apply-pt'(el) { S.run.count = Number(el.dataset.n); render({ focusSel: '#draw' }); toast(`${el.dataset.n}連にしました`); },
  draw() { if (!S.busy) draw(); },
  'trial-off'() { S.session.trial = false; render({ focusSel: '#draw' }); toast('テストモードを終了しました。次の抽選から記録されます'); },
  async 'copy-link'(el) { const p = P(); const m = ACCT.people.find((x) => x.id === el.dataset.mid); if (!m) return; if (!m.link) { toast('このリンクは停止されています'); return; } const ok = await copyText(linkOf(m)); if (p && p.owner === S.uid && S.route.name !== 'member') p.shared = true; toast(ok ? `${m.name} さんの受け取りリンクをコピーしました` : `コピーできませんでした: ${linkOf(m)}`); },
  'open-receive'(el) { S.saved = new Set(); S.savingAll = 'idle'; S.recvFrom = { ...S.route }; go('receive', { mid: el.dataset.mid }); },
  'receive-close'() { S.pvDemo = false; const f = S.recvFrom || { name: 'dash' }; S.route = f; render({ focus: true, y: S.scrollMem[rkey(f)] || 0 }); },
  'show-draw'(el) { limReset('res'); S.resAll = true; S.result = { did: el.dataset.did }; S.anim = false; render({ focusSel: '#res-h' }); if (window.innerWidth < 1024) { const r = $('#result'); if (r) r.scrollIntoView({ block: 'start' }); } },
  'void-draw'(el) {
    const p = (el.dataset.pid && S.data.projects.find((x) => x.id === el.dataset.pid)) || P(); const d = p.draws.find((x) => x.id === el.dataset.did); const m = M(p, d.mid);
    openDlg({ title: 'この抽選を取り消しますか', ok: '取り消す', okClass: 'danger-solid', body: `<p>${esc(m ? m.name : '')} さんの ${d.n}連（${num(d.pt)}pt）を取り消します。</p><p class="small muted">当たった景品は受け取りページから消え、使った pt の記録からも外れます。履歴には「取り消し」として残ります。</p>`,
      onOk() { d.voided = true; setTimeout(() => { render(S.route.name === 'history' ? { focusSel: '#hlist' } : S.route.name === 'member' ? { y: window.scrollY, focusSel: '#mdlist' } : { focusSel: '#res-h' }); toast('抽選を取り消しました'); }); } });
  },
  'open-person-receive'(el) {
    if (!(P() && P().owner === S.uid)) S.pid = projs()[0]?.id || null;
    if (!P()) { toast('イベントを作成すると、受け取りページを確認できます'); return; }
    S.saved = new Set(); S.savingAll = 'idle'; S.recvFrom = { ...S.route }; go('receive-all', { mid: el.dataset.mid });
  },
  'del-person'(el) {
    const m = ACCT.people.find((x) => x.id === el.dataset.mid); if (!m) return;
    const per = personAcross(m);
    openDlg({ title: `${m.name} さんを削除しますか`, ok: '削除する', okClass: 'danger-solid', body: per.length
      ? `<p>${esc(m.name)} さんは ${per.length} 件のイベントで使われています。</p><ul class="small" style="margin: var(--s2) 0 0 var(--s5); list-style: disc">${per.map((x) => `<li>${esc(x.p.name)}（${num(x.st.rolls)} 回 · 景品 ${x.st.wins} 件）</li>`).join('')}</ul><p class="small muted" style="margin-top: var(--s2)">削除すると、これらのイベントにある ${esc(m.name)} さんの抽選と pt の記録も削除され、受け取りリンクも開けなくなります。</p>`
      : `<p>${esc(m.name)} さんはまだどのイベントでも使われていません。名簿から削除します。</p>`,
      onOk() {
        mine().forEach((p) => { p.draws = p.draws.filter((d) => d.mid !== m.id); p.grants = (p.grants || []).filter((x) => x.mid !== m.id); });
        const i = ACCT.people.indexOf(m); if (i >= 0) ACCT.people.splice(i, 1);
        S.meLinks = S.meLinks.filter((x) => x.mid !== m.id); if (S.run.mid === m.id) S.run.mid = null; if (S.ptM === m.id) S.ptM = 'all'; S.result = null;
        setTimeout(() => { go('members'); toast(`${m.name} さんを削除しました`); });
      } });
  },
  'del-file'(el) {
    const f = ACCT.lib.find((x) => x.id === el.dataset.id); if (!f) return;
    const us = fileUses(f.id);
    openDlg({ title: `「${f.name}」を削除しますか`, ok: '削除する', okClass: 'danger-solid', body: us.length
      ? `<p>このファイルは ${us.length} 件の景品で使われています。</p><ul class="small" style="margin: var(--s2) 0 0 var(--s5); list-style: disc">${us.slice(0, 6).map((u) => `<li>${esc(u.p.name)} / ${esc(u.g.name)} / ${esc(u.z.name)}</li>`).join('')}${us.length > 6 ? `<li>他 ${us.length - 6} 件</li>` : ''}</ul><p class="small muted" style="margin-top: var(--s2)">削除すると、これらの景品は「渡すファイル: 後で設定」になります。</p>`
      : '<p>どの景品にも使われていません。</p>',
      onOk() {
        us.forEach((u) => { u.z.fileId = null; });
        const i = ACCT.lib.indexOf(f); if (i >= 0) ACCT.lib.splice(i, 1); BLOBS.delete(f.id);
        setTimeout(() => { render({ focusSel: '[data-fk="upload"]' }); toast(`「${f.name}」を削除しました`); });
      } });
  },
  side(el) { const k = el.dataset.to; if ((k === 'box') === (navSide() === 'box')) return; if (k === 'box') { S.recvFrom = null; S.pvDemo = false; go('me'); } else go(S.uid ? 'projects' : 'login'); },
  'hist-p'(el) { S.histP = el.dataset.id; S.histG = 'all'; { const f = df('hist'); const id = el.dataset.id; f.gs = f.gs.filter((x) => id === 'all' || x.startsWith(`${id}:`)); } if (S.histM !== 'all' && el.dataset.id !== 'all' && !S.data.projects.find((p) => p.id === el.dataset.id)?.draws.some((d) => d.mid === S.histM)) S.histM = 'all'; render({ focusSel: '[data-fk="pick-hist"]' }); },
  'hist-clear'() { S.histP = 'all'; S.histG = 'all'; S.histM = 'all'; S.histV = 'all'; S.histD = 'all'; dfClear('hist'); limReset('h'); render({ focusSel: '#dfq-hist' }); toast('絞り込みを外しました'); },
  'hist-person'(el) { S.histP = 'all'; S.histG = 'all'; S.histV = 'all'; S.histM = el.dataset.mid; go('history'); },
  tour(el) { if (more.open) more.close(); tourStart(el.dataset.id || 'main'); },
  'tour-next'() { tourMove(1); },
  'fg-open-gacha'(el) { S.pid = el.dataset.pid; go('gacha', { gid: el.dataset.gid }); },
  'tour-prev'() { tourMove(-1); },
  'tour-end'() { tourEnd(false); },
  'tour-later'() { DB.tour.offer = false; saveDB(); tourPaint(); toast('アカウントのメニューの「使い方」から、いつでも始められます'); },
  'tour-back'() { const st = tStep(); if (!st || !st.go) return; if (st.prep) st.prep(); const c = tctx(); if (c.pid && S.data.projects.some((p) => p.id === c.pid && p.owner === S.uid)) S.pid = c.pid; else if (DB.tour.cur.i > 3) { DB.tour.cur.i = 0; DB.tour.cur.ctx = {}; go('lib'); return; } go(...st.go()); },
  'tour-fill'() { const st = tStep(); if (st && st.fill) { st.fill(); toast('入力例を入れました。「作成する」を押してください'); } },
  'df-view'(el) { const k = el.dataset.k; df(k).view = el.dataset.v; render({ y: window.scrollY, focusSel: `[data-fk="dfv-${k}-${el.dataset.v}"]` }); },
  'df-g'(el) {
    const k = el.dataset.k || el.dataset.pick.replace(/^dfg-/, ''); const id = el.dataset.pick ? `${el.dataset.pid}:${el.dataset.gid}` : el.dataset.id;
    const f = df(k); const had = f.gs.includes(id); f.gs = had ? f.gs.filter((x) => x !== id) : [...f.gs, id]; limReset(dfPg(k));
    const many = !!document.querySelector(`[data-fk="pick-dfg-${k}"]`);
    render({ y: window.scrollY, focusSel: many && (el.dataset.pick || had) ? `[data-fk="pick-dfg-${k}"]` : `[data-fk="dfg-${k}-${id}"]` });
  },
  'df-st'(el) { const k = el.dataset.k; if (k === 'hist') { S.histV = el.dataset.v; limReset('h'); } else { S.mV = el.dataset.v; limReset('md'); } render({ y: window.scrollY, focusSel: `[data-fk="dst-${k}-${el.dataset.v}"]` }); },
  'md-p'(el) { S.mP = el.dataset.id; S.mG = 'all'; limReset('md'); render({ y: window.scrollY, focusSel: '[data-fk="pick-mdp"]' }); },
  'mpt-p'(el) { S.mptP = el.dataset.id; limReset('mpt'); render({ y: window.scrollY, focusSel: '[data-fk="pick-mptp"]' }); },
  'mpt-kind'(el) { S.mptKind = el.dataset.v; limReset('mpt'); render({ y: window.scrollY, focusSel: `[data-fk="mptk-${el.dataset.v}"]` }); },
  'dfgm-show'(el) { const k = el.dataset.k; GM[k].show = el.dataset.v; gmPaint(k, { list: true }); $(`[data-fk="gms-${k}-${el.dataset.v}"]`)?.focus(); },
  'dfgm-all'(el) { const k = el.dataset.k; const f = df(k); const add = gmHits(k).map(gmKey); f.gs = [...new Set([...f.gs, ...add])]; gmPaint(k, { list: true, data: true }); $(`[data-fk="gma-${k}"]`)?.focus(); toast(`${num(add.length)} 個のガチャを選びました`); },
  'dfgm-none'(el) { const k = el.dataset.k; const f = df(k); const sel = gmSel(k); f.gs = f.gs.filter((x) => !sel.has(x)); gmPaint(k, { list: true, data: true }); $(`[data-fk="gma-${k}"]`)?.focus(); toast('ガチャの選択を外しました'); },
  'dfgm-open'(el) { const k = el.dataset.k; GM[k].show = 'sel'; gmPaint(k, { list: true }); const d = $(`details[data-gm="${k}"]`); if (d) setTimeout(() => { d.open = true; }); },
  'dfgm-close'(el) { const d = el.closest('details'); if (d) { d.open = false; d.querySelector('summary').focus(); } },
  'df-csv'(el) { dfCSV(el.dataset.k, el.dataset.t); },
  'pt-kind'(el) { S.ptKind = el.dataset.v; limReset('pt'); render({ y: window.scrollY, focusSel: `[data-fk="ptk-${el.dataset.v}"]` }); },
  'h-kind'(el) { S.histK = el.dataset.k; if (el.dataset.go) { go('history'); return; } render({ focusSel: `[data-fk="hk-${el.dataset.k}"]` }); },
  'm-tab'(el) { S.mTab = el.dataset.k; render({ y: window.scrollY, focusSel: `[data-fk="mt-${el.dataset.k}"]` }); },
  'm-ev'(el) { const k = el.dataset.k; S.mTab = k; if (k === 'pt') { S.mptP = el.dataset.pid; limReset('mpt'); } else { S.mP = el.dataset.pid; S.mG = 'all'; limReset('md'); } render({ focusSel: `[data-fk="mt-${k}"]` }); },
  'md-clear'() { S.mP = 'all'; S.mG = 'all'; S.mV = 'all'; S.mdD = 'all'; dfClear('md'); limReset('md'); render({ y: window.scrollY, focusSel: '[data-fk="mt-draw"]' }); toast('絞り込みを外しました'); },
  'mpt-clear'() { S.mptP = 'all'; S.mptD = 'all'; S.mptQ = ''; S.mptKind = 'all'; limReset('mpt'); render({ y: window.scrollY, focusSel: '[data-fk="mt-pt"]' }); toast('絞り込みを外しました'); },
  /* この人を選んだ状態でガチャ実行画面へ。最後に抽選したイベント → 今のイベント → 有効なガチャがあるイベントの順 */
  'm-run'(el) {
    const m = ACCT.people.find((x) => x.id === el.dataset.mid); if (!m) return;
    const hasOpen = (p) => p && p.owner === S.uid && p.gachas.some((g) => g.status === 'open');
    const lastP = mine().map((p) => ({ p, at: Math.max(0, ...p.draws.filter((d) => d.mid === m.id).map((d) => +d.at)) })).filter((x) => x.at && hasOpen(x.p)).sort((a, b) => b.at - a.at)[0]?.p;
    const p = lastP || (hasOpen(P()) ? P() : evOrder(mine().filter((x) => !x.done && hasOpen(x)))[0] || mine().find(hasOpen));
    if (!p) { toast('有効なガチャがありません。ガチャを有効にすると実行できます'); return; }
    S.pid = p.id; if (!p.gachas.some((g) => g.id === S.run.gid && g.status === 'open')) S.run.gid = p.gachas.find((g) => g.status === 'open').id;
    S.run.mid = m.id; S.run.q = ''; S.result = null; go('run');
  },
  'pt-clear'() { S.ptP = 'all'; S.ptM = 'all'; S.ptD = 'all'; S.ptQ = ''; S.ptKind = 'all'; limReset('pt'); render({ focusSel: '#pt-q' }); toast('絞り込みを外しました'); },
  'add-member'() { const i = $('#new-m'); const n = i.value.trim(); const err = addMember(i.value); setErr('new-m', err); if (err) { i.focus(); return; } render({ focusSel: '#new-m' }); toast(`${n} さんを追加しました`); },
  'toggle-link'(el) {
    const m = ACCT.people.find((x) => x.id === el.dataset.mid); if (!m) return;
    if (m.link) openDlg({ title: 'リンクを停止しますか', ok: '停止', okClass: 'danger-solid', body: `<p>${esc(m.name)} さんの今の受け取りリンクが開けなくなります。</p><p class="small muted">当たった景品は消えません。後で新しいリンクを作成して再送できます。</p>`, onOk() { m.link = false; setTimeout(() => { render({ focusSel: '[data-fk="mc-toggle"]' }); toast('リンクを停止しました'); }); } });
    else { m.link = true; m.token = tok(); render(); toast('新しいリンクを発行しました'); }
  },
  upload() { $('#up').click(); },
  'save-project'() {
    const p = P(); const n = $('#pj-name').value.trim(), s = $('#pj-streamer').value.trim();
    setErr('pj-name', n ? '' : 'イベント名を入力してください'); setErr('pj-streamer', s ? '' : '配信者名を入力してください');
    if (!n || !s) { $(!n ? '#pj-name' : '#pj-streamer').focus(); return; }
    p.name = n; p.streamer = s; render(); toast('保存しました');
  },
  discord() { const p = P(); if (p.discord) { p.discord = null; toast('Discord 連携を外しました'); } else { p.discord = `${p.streamer}の部屋（サーバー）`; toast('Discord と連携しました'); } render(); },
  'delete-project'() {
    const p = P();
    openDlg({ title: 'イベントを削除', ok: '削除する', okClass: 'danger-solid', body: `<p class="small">「${esc(p.name)}」を削除します。参加者・ファイル・ガチャ・抽選の記録がすべて削除され、元に戻せません。</p>${field({ id: 'del-name', label: '確認のため、イベント名を入力してください', req: true, attrs: 'autocomplete="off"' })}`,
      onOk() { const v = $('#del-name').value.trim(); if (v !== p.name) { setErr('del-name', `「${p.name}」と同じ名前を入力してください`); $('#del-name').focus(); return false; }
        S.data.projects = S.data.projects.filter((x) => x.id !== p.id); S.pid = projs()[0]?.id || null; S.result = null; S.run.mid = null; setTimeout(() => { go('projects'); toast('イベントを削除しました'); }); } });
  },
  'theme-reset'() { Object.assign(ACCT.theme, DEFAULT_T); render(); toast('受け取りページのデザインを標準に戻しました'); },
  'dlg-close'() { dlg.close(); },
  'dlg-ok'() { runOk(); },
  'save-all'() {
    if (rcvLock(P())) { toast('プレビューのため保存できません。参加者の画面では保存できます'); return; }
    const bs = [...document.querySelectorAll('[data-act="save-one"]')].map((b) => ({ k: b.dataset.k, f: b.dataset.f, label: b.getAttribute('aria-label') }));
    S.savingAll = 'busy'; render();
    setTimeout(() => { const p = P(); bs.forEach((b, i) => setTimeout(() => { saveFile(p, b.f, b.label); S.saved.add(b.k); }, i * 250)); setTimeout(() => { S.savingAll = 'done'; render(); toast(bs.length ? `${bs.length} 件を保存しました` : '一括保存しました'); }, bs.length * 250 + 100); }, 700);
  },
  'save-one'(el) { if (rcvLock(P())) { toast('プレビューのため保存できません。参加者の画面では保存できます'); return; } saveFile(P(), el.dataset.f, el.getAttribute('aria-label')); S.saved.add(el.dataset.k); render(); toast('保存しました'); },
};

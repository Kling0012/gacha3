/* クリック・入力・キー・ドラッグのイベント */
'use strict';
document.addEventListener('click', (e) => {
  const el = e.target.closest('[data-act]');
  if (!el) return;
  const a = el.dataset.act;
  const det = el.closest('details.acct, details.tmenu:not(.keep)'); if (det) det.open = false;
  if (more.open && a === 'go') more.close();
  if (acts[a]) acts[a](el, e);
});
document.addEventListener('click', (e) => { document.querySelectorAll('.topbar details[open], .pub-top details[open], details.evpick[open]').forEach((d) => { if (!d.contains(e.target) && e.target.isConnected) d.open = false; }); });
document.addEventListener('keydown', (e) => { if (e.key !== 'Escape') return; const d = document.querySelector('.topbar details[open], .pub-top details[open], details.evpick[open]'); if (d) { d.open = false; d.querySelector('summary').focus(); } });
document.addEventListener('input', (e) => {
  const t = e.target; const k = t.dataset && t.dataset.in;
  if (k === 'pr-rate') { PR().g.rate[t.dataset.id] = t.value === '' ? '' : Number(t.value); pracSync(); }
  else if (k === 'pr-link') { const b = PR().b; b.link = t.value; if (b.err) { b.err = ''; const m = $('#pr-link-msg'); if (m) m.textContent = ''; t.removeAttribute('aria-invalid'); } }
  else if (k === 'pz-body') { const n = (t.closest('.dlg-b') || document).querySelector('.pz-url-note'); if (n) n.hidden = !isUrl(t.value); }
  else if (k === 'run-q') { S.run.q = t.value; $('#picker').innerHTML = pickerHTML(); }
  else if (k === 'run-count') { S.run.count = t.value === '' ? '' : Number(t.value); const p = P(); $('#conv').innerHTML = convHTML(p, G(p, S.run.gid)); document.querySelectorAll('[data-act="quick"]').forEach((b) => b.setAttribute('aria-pressed', String(Number(b.dataset.n) === S.run.count))); }
  else if (k === 'run-pt') { S.run.ptIn = t.value; const p = P(); $('#ptc-out').innerHTML = ptcHTML(G(p, S.run.gid)); }
  else if (k === 'evp-q') { $(`#evl-${t.dataset.pick}`).innerHTML = evPickList(t.dataset.pick, t.value); }
  else if (k === 'df-q') { const x = t.dataset.k; df(x).q = t.value; limReset(dfPg(x)); clearTimeout(dfT); dfT = setTimeout(() => dfRefresh(x), 150); }
  else if (k === 'dfgm-q') { const x = t.dataset.k; if (GM[x]) { GM[x].q = t.value; const el = $(`#gml-${x}`); if (el) el.innerHTML = gmList(x); const fo = $(`#gmf-${x}`); if (fo) fo.innerHTML = gmFoot(x); } }
  else if (k === 'dfgm-t') { const x = t.dataset.k; const f = df(x); const id = t.dataset.id; f.gs = t.checked ? [...new Set([...f.gs, id])] : f.gs.filter((y) => y !== id); gmPaint(x, { data: true }); }
  else if (k === 'mpt-q') { S.mptQ = t.value; limReset('mpt'); clearTimeout(dfT); dfT = setTimeout(() => { const m = ACCT.people.find((x) => x.id === S.route.mid); const el = $('#mptbody'); if (m && el) el.innerHTML = mPtBody(m, mPtAll(m)); }, 150); }
  else if (k === 'pt-q') { S.ptQ = t.value; limReset('pt'); clearTimeout(dfT); dfT = setTimeout(() => { const el = $('#ptbody'); if (el) el.innerHTML = ptBodyHTML(); }, 150); }
  else if (k === 'me-q') { S.meQ = t.value; S.meLim = 20; const l = $('#me-list'); if (l) l.innerHTML = meListHTML(); meRefreshNav(); }
  else if (k === 'me-stq') { S.meStQ = t.value; document.querySelectorAll('[data-in="me-stq"]').forEach((i) => { if (i !== t) i.value = t.value; }); meRefreshNav(); }
  else if (k === 'imp-q') { if (IMP) { IMP.q = t.value; $('#imp-list').innerHTML = impList(); } }
  else if (k === 'imp-c') { if (IMP) { if (t.checked) IMP.sel.add(t.value); else IMP.sel.delete(t.value); $('#imp-note').innerHTML = impNote(); } }
  else if (k === 'lp-q') { $(`#lpl-${t.dataset.pick}`).innerHTML = lpList(t.dataset.pick, t.value); }
  else if (k === 'sel') { const s2 = selOf(t.dataset.k); if (t.checked) s2.add(t.dataset.id); else s2.delete(t.dataset.id); render({ y: window.scrollY, focusSel: `[data-in="sel"][data-k="${t.dataset.k}"][data-id="${CSS.escape(t.dataset.id)}"]` }); }
  else if (k === 'sel-all') { const s2 = selOf(t.dataset.k); (t.dataset.ids ? t.dataset.ids.split(',') : []).forEach((id) => { if (t.checked) s2.add(id); else s2.delete(id); }); render({ y: window.scrollY, focusSel: `[data-in="sel-all"][data-k="${t.dataset.k}"]` }); }
  else if (k === 'gq') { gf(t.dataset.g).q = t.value; limReset('ge'); $('#glist').innerHTML = gachasBody(P()); }
  else if (k === 'gsort') { gf(t.dataset.g).sort = t.value; limReset('ge', 'lb'); if (S.route.name === 'lib') $('#llist').innerHTML = libHTML(); else $('#glist').innerHTML = gachasBody(P()); }
  else if (k === 'pzq') { const p = P(); const g = p && G(p, S.route.gid); if (g) { S.pzq = t.value; S.pzG = g.id; limReset('pz'); $('#pzlist').innerHTML = pzListHTML(p, g); } }
  else if (k === 'msort') { S.msort = t.value; limReset('m'); $('#mlist').innerHTML = memberRows(); }
  else if (k === 'fq') { S.fq = t.value; limReset('f'); $('#flist').innerHTML = filesHTML(); }
  else if (k === 'fsort') { S.fsort = t.value; limReset('f'); $('#flist').innerHTML = filesHTML(); }
  else if (k === 'evp-done') { const c = PICK[t.dataset.pick]; if (c) { c.done = t.checked; const qi = t.closest('.evp-menu').querySelector('[data-in="evp-q"]'); $(`#evl-${t.dataset.pick}`).innerHTML = evPickList(t.dataset.pick, qi ? qi.value : ''); } }
  else if (k === 'pq') { S.pq = t.value; S.plim = 30; $('#plist').innerHTML = projListHTML(); }
  else if (k === 'psort') { S.psort = t.value; S.plim = 30; $('#plist').innerHTML = projListHTML(); }
  else if (k === 'lq') { S.lq = t.value; limReset('lb'); $('#llist').innerHTML = libHTML(); }
  else if (k === 'mq') { S.memberQ = t.value; limReset('m'); $('#mlist').innerHTML = memberRows(); }
  else if (k === 'sim-n') { S.simN = Math.floor(Number(t.value)) || 1; const g = G(P(), S.route.gid); $('#sim').innerHTML = simHTML(g); document.querySelectorAll('[data-act="sim-quick"]').forEach((b) => b.setAttribute('aria-pressed', String(Number(b.dataset.n) === S.simN))); }
  else if (k === 'cs-q') { const q = t.value.trim(); let shown = 0; dlg.querySelectorAll('.src').forEach((l) => { const on = !q || l.dataset.name.includes(q); l.hidden = !on; if (on) shown++; }); $('#cs-none').hidden = shown > 0; }
  else if (k === 'th-color') { const p = { theme: ACCT.theme }; p.theme[t.dataset.k] = t.value; $('#th-pv').setAttribute('style', themeStyle(p.theme)); }
  else if (k === 'ex-q') { S.exQ = t.value; limReset('ex'); $('#exlist').innerHTML = exploreList(); }
  else if (k === 'user-q') { S.userQ = t.value; limReset('u'); $('#ulist').innerHTML = userRows(); }
  else if (k === 'tag-name') { const tg = TAGS.find((x) => x.id === t.dataset.id); const v = t.value.trim(); if (v && !tagNameErr(P(), v, tg)) t.closest('li').querySelector('.rar').textContent = v; }
  else if (k === 'tag-color') { const tg = TAGS.find((x) => x.id === t.dataset.id); if (tg) { tg.color = t.value; t.closest('li').querySelector('.rar').style.setProperty('--tc', t.value); } }
  else if (t.id === 'lg-email') S.login.email = t.value;
  else if (t.id === 'lg-pass') S.login.pass = t.value;
});
document.addEventListener('change', (e) => {
  const t = e.target; const k = t.dataset && t.dataset.in;
  if (k === 'pz-kind') { const box = t.closest('.dlg-b') || document; box.querySelectorAll('[data-pzk]').forEach((el) => { el.hidden = el.dataset.pzk !== t.value; }); return; }
  if (k === 'pr-tag') { PR().g.tag[t.dataset.id] = t.value; pracUpd(); return; }
  if (k === 'trial') { S.session.trial = t.checked; render(); toast(t.checked ? 'テストモードにしました。記録されません' : 'テストモードを終了しました'); }
  else if (k === 'reveal') { S.session.reveal = t.value; render(); }
  else if (k === 'run-g') { S.run.gid = t.value; S.result = null; render({ focusSel: '#run-g' }); }
  else if (k === 'ptm') { S.ptM = t.value; render({ focusSel: '#ptm' }); }
  else if (k === 'ptp') { S.ptP = t.value; render({ focusSel: '#ptp' }); }
  else if (k === 'tag-name') { const tg = TAGS.find((x) => x.id === t.dataset.id); const v = t.value.trim(); const e = tagNameErr(P(), v, tg); if (e) { t.value = tg.name; t.closest('li').querySelector('.rar').textContent = tg.name; toast(e); return; } if (v !== tg.name) { tg.name = v; render(); toast(`等級の名前を「${v}」にしました`); } }
  else if (k === 'tag-color') { toast('等級の色を変更しました'); }
  else if (k === 'ta-pre') { const c = document.querySelector('.ta-custom'); if (c) c.hidden = !!t.value; if (!t.value) $('#ta-name').focus(); }
  else if (k === 'dg-on') { const g = DC.guilds.find((x) => x.id === t.dataset.id); const slots = PLAN_INFO[ACCT.plan].slots; if (t.checked && g.noPerm) { t.checked = false; toast('Bot の権限が足りません。「再招待」から設定してください'); return; } if (t.checked && DC.guilds.filter((x) => x.on).length >= slots) { t.checked = false; toast(`有効にできるのは ${slots} 件までです。プランで増やせます`); return; } g.on = t.checked; if (g.on && g.cat === 'none' && g.cats[0]) g.cat = g.cats[0].id; render(); toast(g.on ? `${g.name} に送ります` : `${g.name} には送りません`); }
  else if (k === 'dg-cat') { const g = DC.guilds.find((x) => x.id === t.dataset.id); g.cat = t.value; toast('チャンネルの作成先を変更しました'); }
  else if (k === 'user-on') { const u = USERS.find((x) => x.id === t.dataset.id); u.on = t.checked; $('#ulist').innerHTML = userRows(); const el = document.querySelector(`[data-fk="uo-${u.id}"]`); if (el) el.focus(); toast(u.on ? `${u.name} さんを有効にしました` : `${u.name} さんを停止しました`); }
  else if (k === 'histg') { S.histG = t.value; limReset('h'); render({ focusSel: '#histg' }); }
  else if (k === 'd-from' || k === 'd-to') { const x = t.dataset.k; S[`${x}${k === 'd-from' ? 'From' : 'To'}`] = t.value; if (S[`${x}D`] !== 'custom') { S[`${x}${k === 'd-from' ? 'To' : 'From'}`] = ''; } S[`${x}D`] = S[`${x}From`] || S[`${x}To`] ? 'custom' : 'all'; limReset(x === 'hist' ? 'h' : x); render({ y: window.scrollY, focusSel: `#${t.id}` }); }
  else if (k === 'histm') { S.histM = t.value; render({ focusSel: '#histm' }); }
  else if (k === 'df-tag') { const x = t.dataset.k; df(x).tag = t.value; limReset(dfPg(x)); render({ y: window.scrollY, focusSel: `#${t.id}` }); }
  else if (k === 'df-nolose') { const x = t.dataset.k; df(x).noLose = t.checked; limReset(dfPg(x)); render({ y: window.scrollY, focusSel: `#${t.id}` }); }
  else if (k === 'histv') { S.histV = t.value; limReset('h'); render({ focusSel: '#histv' }); }
  else if (k === 'mdp') { S.mP = t.value; S.mG = 'all'; limReset('md'); render({ y: window.scrollY, focusSel: '#mdp' }); }
  else if (k === 'mdg') { S.mG = t.value; limReset('md'); render({ y: window.scrollY, focusSel: '#mdg' }); }
  else if (k === 'mdv') { S.mV = t.value; limReset('md'); render({ y: window.scrollY, focusSel: '#mdv' }); }
  else if (k === 'mptp') { S.mptP = t.value; limReset('mpt'); render({ y: window.scrollY, focusSel: '#mptp' }); }
  else if (k === 'cs-tab') { $('#cs-preset').hidden = t.value !== 'preset'; $('#cs-copy').hidden = t.value !== 'copy'; $('#cs-err').hidden = true; setErr('ng-name', ''); const ni = $('#ng-name'); ni.placeholder = t.value === 'new' ? '新しいガチャ' : t.value === 'preset' ? 'プリセットの名前のまま' : '「元の名前 のコピー」のまま'; }
  else if (k === 'cs-preset') { const pr = PRESETS.find((x) => x.id === t.value); $('#ng-name').value = pr.make().name; $('#cs-err').hidden = true; }
  else if (k === 'cs-src') { $('#cs-err').hidden = true; }
  else if (k === 'acct-view') { ACCT.view = { ...(ACCT.view || {}), [t.dataset.k]: t.value }; toast('一覧の表示を変更しました'); }
  else if (k === 'th-font' || k === 'th-preset') { const p = { theme: ACCT.theme }; p.theme[k === 'th-font' ? 'font' : 'preset'] = t.value; $('#th-pv').setAttribute('style', themeStyle(p.theme)); toast('受け取りページのデザインを変更しました'); }
  else if (k === 'pity') {
    const g = G(P(), S.route.gid); const [a, b] = t.dataset.k.split('.');
    if (b === 'on') g.pity[a].on = t.checked;
    else if (b === 'n') { const v = Math.floor(Number(t.value)); if (v >= 2 && v <= 1000) g.pity[a].n = v; else t.value = g.pity[a].n; }
    else g.pity[a].tag = t.value || null;
    if (b === 'on' && t.checked && !tagOf(g.pity[a].tag)) { g.pity[a].on = false; t.checked = false; toast('天井にする等級を先に選んでください'); }
    render(); toast('天井を更新しました');
  }
});
document.addEventListener('focusout', (e) => { const v = e.target.dataset && e.target.dataset.v; if (v && S.route.name === 'login' && !S.login.busy) validateLogin(v); });
document.addEventListener('keydown', (e) => {
  if (e.key !== 'Enter' || e.isComposing) return;
  const t = e.target;
  if (t.id === 'run-q') {
    e.preventDefault();
    const p = P(); const q = S.run.q.trim(); if (!q) return;
    const hits = p.members.filter((m) => m.name.includes(q));
    const exact = p.members.find((m) => m.name === q);
    if (exact || hits.length === 1) { S.run.mid = (exact || hits[0]).id; S.run.q = ''; render({ focusSel: '#run-count' }); }
    else if (!hits.length) acts['add-member-run']();
  } else if (t.id === 'run-count') { e.preventDefault(); if (!S.busy) draw(); }
  else if (t.dataset && (t.dataset.in === 'lp-q' || t.dataset.in === 'evp-q')) { e.preventDefault(); const b = t.closest('.evp-menu').querySelector('.evp-list button[data-act]:not([data-id="all"])'); if (b) b.click(); }
  else if (t.dataset && t.dataset.enter) { e.preventDefault(); acts[t.dataset.enter](document.querySelector(`[data-act="${t.dataset.enter}"]`)); }
  else if (t.id === 'lg-email' || t.id === 'lg-pass') { e.preventDefault(); acts.login(); }
});
$('#up').addEventListener('change', (e) => {
  const fs = Array.from(e.target.files || []);
  if (!fs.length) return;
  e.target.value = '';
  const add = fs.reduce((a, f) => a + (f.size || 1000), 0); const info = PLAN_INFO[ACCT.plan];
  if (usedBytes() + add > info.capB) { toast(`容量が足りません（残り ${fmtSize(Math.max(0, info.capB - usedBytes()))}）。プランを変更するか、クラウドストレージの共有リンクをテキストの景品にして渡せます`); return; }
  fake($('[data-fk="upload"]'), 'アップロードしています…', 500 + Math.min(1500, add / 2e4), () => {
    fs.forEach((f) => { const id = uid('f'); BLOBS.set(id, f); ACCT.lib.push({ id, name: f.name, kind: f.type.startsWith('audio') ? 'audio' : f.type.startsWith('image') ? 'image' : f.type.startsWith('video') ? 'video' : 'file', size: f.size || 1000 }); });
    render({ focusSel: '[data-fk="upload"]' }); toast(`${fs.length} 件をアップロードしました`);
  });
});

document.addEventListener('change', () => saveDB());
/* 体験のリンク欄で Enter を押すと「追加」 */
document.addEventListener('keydown', (e) => { if (e.key === 'Enter' && !e.isComposing && e.target.dataset && e.target.dataset.in === 'pr-link') { e.preventDefault(); const b = $('[data-fk="pr-add"]'); if (b) b.click(); } });
/* ガチャの並べ替え：ドラッグで並べ替え（同じ並びの中だけ） */
let gDrag = null;
const gDragLi = (e) => (e.target && e.target.closest ? e.target.closest('[data-gdrag]') : null);
document.addEventListener('dragstart', (e) => { const li = gDragLi(e); if (!li) return; gDrag = { key: li.dataset.gdrag, grp: li.dataset.grp }; e.dataTransfer.effectAllowed = 'move'; e.dataTransfer.setData('text/plain', gDrag.key); li.classList.add('g-dragging'); });
document.addEventListener('dragover', (e) => { const li = gDragLi(e); if (!li || !gDrag || li.dataset.grp !== gDrag.grp) return; e.preventDefault(); e.dataTransfer.dropEffect = 'move'; document.querySelectorAll('.g-over').forEach((x) => x !== li && x.classList.remove('g-over')); li.classList.add('g-over'); });
document.addEventListener('drop', (e) => {
  const li = gDragLi(e); if (!li || !gDrag || li.dataset.grp !== gDrag.grp) return; e.preventDefault();
  const [pid, gid] = gDrag.key.split(':'); gDrag = null; const at = gMove(pid, gid, Number(li.dataset.gi));
  render({ y: window.scrollY }); if (at != null) { $(`[data-fk="gmv-${gid}-u"]`)?.closest('[data-gdrag]')?.querySelector('button:not([disabled])')?.focus({ preventScroll: true }); toast(`${num(at + 1)} 番目にしました`); }
});
document.addEventListener('dragend', () => { gDrag = null; document.querySelectorAll('.g-over, .g-dragging').forEach((x) => x.classList.remove('g-over', 'g-dragging')); });

/* 起動（招待リンクの読み取りと最初の描画） */
'use strict';
window.addEventListener('pagehide', saveDB);
try { const q = new URLSearchParams(location.search).get('invite'); if (q) { history.replaceState(null, '', location.pathname + location.hash); S.su = { step: 'email', email: '', code: '', verified: false, inv: invNorm(q) }; if (S.uid) { S.ivIn = ACCT.invitedBy ? '' : invNorm(q); S.route = { name: 'invite' }; } else S.route = { name: 'signup' }; } } catch (e) { /* なし */ }
render();
try { const msg = sessionStorage.getItem('gachabox-demo-msg'); if (msg) { sessionStorage.removeItem('gachabox-demo-msg'); toast(msg); } } catch (e) { /* なし */ }

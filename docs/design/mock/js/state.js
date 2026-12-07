/* 画面の状態とプランの内容 */
'use strict';
/* ===== 状態 ===== */
const S = {
  route: DB.route || { name: 'top' },
  data: DB.data,
  pid: DB.pid,
  uid: DB.uid,
  after: null, rs: null, ivCode: null, mailId: null,
  session: { trial: false, reveal: 'normal' },
  run: { gid: 'g1', mid: null, q: '', count: 11, ptIn: '' },
  result: null,
  busy: false,
  memberQ: '',
  histG: 'all', histP: 'all', histM: 'all', histV: 'all', histK: 'draw', ptP: 'all', ppOpen: null, df: {}, ptQ: '', ptKind: 'all',
  /* 参加者を開いた画面：切り替え・抽選の記録と pt の動きの絞り込み */
  mTab: 'sum', mP: 'all', mG: 'all', mV: 'all', mdD: 'all', mdFrom: '', mdTo: '', mptP: 'all', mptQ: '', mptKind: 'all', mptD: 'all', mptFrom: '', mptTo: '',
  simN: 11,
  scrollMem: {},
  saved: new Set(),
  savingAll: 'idle',
  login: { email: '', pass: '', busy: false, show: false },
  anim: false,
  recvFrom: null, pvAs: 'owner', pvDemo: false, claimAfter: null, meQ: '', meHi: null, meSt: 'all', meStQ: '', meSort: 'recent', meLim: 20,
  su: { step: 'email', email: '', code: '', verified: false, inv: '' },
  fgSent: false, fgEmail: '',
  meLinks: DB.meLinks,
  exQ: '', userQ: '', ptM: 'all',
  /* 数が多い一覧：表示する件数・選んだ物・一括操作の状態・絞り込み */
  lim: {}, sel: {}, bulk: {}, gf: {}, gOrd: {}, pzOpen: {}, libOpen: {}, pzq: '', pzG: null, resAll: true,
  /* 絞り込みの折りたたみを開いたかどうか（履歴・pt・参加者の記録ごと） */
  fOpen: {},
  memP: 'all', msort: 'recent', histD: 'all', histFrom: '', histTo: '', ptD: 'all', ptFrom: '', ptTo: '', fq: '', fkind: 'all', fsort: 'new',
};
/* デモの追加データ（架空） */
const PLAN_INFO = { free: { name: 'フリー', price: '0 円', desc: '基本機能をすべて利用可能', items: ['ガチャの作成と抽選', '容量 1 GB', 'テキスト・リンクの景品は無制限', 'Discord 連携サーバー 2 件'], cap: '1 GB', capB: 1e9, slots: 2 }, p300: { name: 'スタンダード', price: '300 円 / 月', desc: '容量・連携先の拡張と広告の非表示', items: ['フリーの全機能', '容量 3 GB', '受け取りページの広告を非表示', 'Discord 連携サーバー 3 件', '受け取りページのデザイン'], cap: '3 GB', capB: 3e9, slots: 3 }, p500: { name: 'プロ', price: '500 円 / 月', desc: 'カードと共有の見せ方まで設定', items: ['スタンダードの全機能', '容量 5 GB', 'Discord 連携サーバー 5 件', 'カード画像のアップロード', 'ウォーターマークの変更・非表示', 'ハッシュタグの設定'], cap: '5 GB', capB: 5e9, slots: 5 } };

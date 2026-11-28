// ホームとガイドの中身（2026-11-22 利用者と固めた「できること」の文）。
// 容量の数字は backend/app/config.py の値と同じにする（tests/guide.test.ts が config.py を読んで照らし合わせる）。
import { PLAN_QUOTA_BYTES, bytesLabel } from './plan.ts'


/** 1 ファイルの上限 MB: config.py MAX_FILE_SIZE */
export const FILE_MAX_MB = 100
/** 配信者 1 人あたりの合計の枠: config.py DEFAULT_STORAGE_QUOTA_BYTES（無料プランの合計）。有料プランは plan.ts の PLAN_QUOTA_BYTES */
export const QUOTA_BYTES = PLAN_QUOTA_BYTES[0]
export const QUOTA_LABEL = bytesLabel(QUOTA_BYTES)

export interface FeatureGroup { title?: string; items: string[] }
export interface FeatureSection { id: string; title: string; groups: FeatureGroup[] }

export const features: FeatureSection[] = [
  {
    id: 'streamer', title: '配信者', groups: [
      { title: '登録なしのお試しを追加', items: ['アカウントなしでガチャを作成・抽選可能', '端末の抽選結果から受け取りリンクを発行可能', 'アカウント作成時にガチャ・メンバーを引き継ぎ可能'] },
      { title: 'ガチャの機能拡張', items: ['新規作成とコピー作成に対応', '確率の決め方を固定 % と重みから選択可能', '排出率の開示を選択可能', '役職ガチャに対応、肩書きを景品として配布可能', '景品ファイルを全プロジェクトで共有', '複数の景品をまとめて追加可能'] },
      { title: '天井機能を追加', items: ['確定枠・n 連ごと・累計回数・累計 pt の 4 種類', '景品を指定する型と、好きな景品を選べる交換型', '配ポスの無料分とコンプに対応'] },
      { title: 'pt 管理を追加', items: ['設定した値段から抽選回数を自動計算', '値段を変更しても過去の記録は不変', 'メンバーごとの使用 pt を集計'] },
      { title: '抽選回数の上限を撤廃', items: ['1 万連を 1 回の操作で抽選可能'] },
      { title: '参加者をまとめて管理', items: ['複数のプロジェクトの参加者を 1 つの名簿で管理', '空白・全角半角の違う名前も検索可能'] },
      { title: 'プロジェクト管理', items: ['公開ページ・書き出し・取り込み・終了に対応'] },
    ],
  },
  {
    id: 'receiver', title: '参加者', groups: [
      { items: ['ログインは任意', '短い受け取りリンクで受け取りページを表示', '複数の受け取りリンクを 1 つのページにまとめて表示可能', '当たり一覧をカード画像で共有可能'] },
    ],
  },
  {
    id: 'discord', title: 'Discord 対応', groups: [
      { items: ['複数サーバーに対応', '参加者と個人チャンネルを紐づけ、抽選結果を自動送信', '個人チャンネルの作成・表示カテゴリの絞り込み・テスト送信に対応'] },
    ],
  },
]

/** 画面の見本（frontend/scripts/guide-shots.mjs が mock の偽データで撮る。明暗の 2 枚ずつ） */
export interface Shot { key: string; alt: string; caption: string; w: number; h: number }
export const shots: Shot[] = [
  { key: 'set', alt: 'ガチャの中身の画面。レアリティごとの景品と確率の表', caption: 'ガチャの中身', w: 1280, h: 800 },
  { key: 'run', alt: '回す画面。11 連の結果の一覧', caption: '回す', w: 1280, h: 800 },
  { key: 'receive', alt: 'スマホの受け取りページ。当たった景品の一覧と保存のボタン', caption: '受け取りページ', w: 390, h: 844 },
]
export const shotSrc = (key: string, theme: 'light' | 'dark') => `${import.meta.env?.BASE_URL ?? '/'}img/guide/${key}-${theme}.png`

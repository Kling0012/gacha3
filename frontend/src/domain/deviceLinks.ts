// 端末の所持一覧（#388）。受け取りページを開いた時に、そのリンクの記録をこの端末の IndexedDB に残す。
// 景品は名前・等級・種類・mime・大きさ・ガチャ名・受け取った日時だけ。ファイルの中身もテキストの本文も残さない。
// サーバーへは何も送らない（アカウントへの取り込みは #357）。
import type { ItemKind } from './prizeKind.ts'
import { kindFromMime } from './prizeKind.ts'
import type { DLFile, DLPage, DLPending, DLText, DownloadInfo, MyLink } from '../api/types.ts'

export interface DevicePrize {
  name: string
  tag: string | null
  kind: ItemKind | null
  mime: string | null
  size: number | null
  gacha: string | null
  at: string | null
}

export interface DeviceLink {
  token: string
  streamer: string | null
  event: string | null
  target: string
  items: DevicePrize[]
  savedAt: string
  /** 開いてみたらサーバーが無効と答えた（404・保管済み）。開き直して有効なら外れる */
  invalid?: boolean
}

const DB = 'gacha3-receive'
const STORE = 'links'

function openDb(): Promise<IDBDatabase> {
  return new Promise((resolve, reject) => {
    const req = indexedDB.open(DB, 1)
    req.onupgradeneeded = () => req.result.createObjectStore(STORE, { keyPath: 'token' })
    req.onsuccess = () => {
      const db = req.result
      db.onversionchange = () => db.close()
      resolve(db)
    }
    req.onerror = () => reject(req.error)
  })
}

function run<T>(mode: IDBTransactionMode, body: (store: IDBObjectStore) => IDBRequest<T>): Promise<T> {
  return openDb().then((db) => new Promise<T>((resolve, reject) => {
    const tx = db.transaction(STORE, mode)
    const req = body(tx.objectStore(STORE))
    tx.oncomplete = () => { db.close(); resolve(req.result) }
    tx.onerror = () => { db.close(); reject(tx.error ?? req.error) }
    tx.onabort = () => { db.close(); reject(tx.error ?? req.error) }
  }))
}

/** 新しく開いたものが先。savedAt は開くたびに新しくなる */
export async function listDeviceLinks(): Promise<DeviceLink[]> {
  if (typeof indexedDB === 'undefined') return []
  return (await run<DeviceLink[]>('readonly', (s) => s.getAll())).sort((a, b) => b.savedAt.localeCompare(a.savedAt))
}

export async function rememberDeviceLink(link: DeviceLink): Promise<void> {
  if (typeof indexedDB === 'undefined') return
  await run('readwrite', (s) => s.put(link))
}

export async function markDeviceLinkInvalid(token: string, invalid: boolean): Promise<void> {
  const link = (await listDeviceLinks()).find((x) => x.token === token)
  if (!link || !!link.invalid === invalid) return
  await rememberDeviceLink({ ...link, invalid })
}

export async function removeDeviceLink(token: string): Promise<void> {
  if (typeof indexedDB === 'undefined') return
  await run('readwrite', (s) => s.delete(token))
}

/** 受け取りページの応答から記録を作る。種類が未設定のファイルは mime から推す。本文（text_content）は入れない */
export function deviceRecord(token: string, info: DownloadInfo, page: DLPage, savedAt: string): DeviceLink {
  const row = (x: DLFile | DLText | DLPending) => ({ name: x.original_name, tag: x.tag_name, gacha: x.gacha_set_name, at: x.won_at ?? ('added_at' in x ? x.added_at : null) })
  const file = (f: DLFile): DevicePrize => ({ ...row(f), kind: f.item_kind ?? kindFromMime(f.mime_type), mime: f.mime_type, size: f.file_size })
  const other = (x: DLText | DLPending): DevicePrize => ({ ...row(x), kind: null, mime: null, size: null })
  return {
    token, streamer: info.streamer_name, event: info.project_name, target: page.target_name, savedAt,
    items: [...page.files.map(file), ...page.common_files.map(file), ...[...page.text_entries, ...page.common_text_entries, ...(page.pending_entries ?? [])].map(other)],
  }
}

/** アカウントに登録していない端末の記録だけ（重なりはトークンで判断し、アカウントの方を出す） */
export function deviceOnly(device: DeviceLink[], account: { token?: string | null }[]): DeviceLink[] {
  const own = new Set(account.map((a) => a.token))
  return device.filter((d) => !own.has(d.token))
}

/** 端末の記録をアカウントの一覧の行と同じ形に。id は負（アカウントの行とかぶらない）。href は受け取りページの道 */
export function asMyLink(d: DeviceLink, i: number, href: string): MyLink {
  return { id: -1 - i, token: d.token, device: d, project_name: d.event ?? '', streamer_name: d.streamer, target_name: d.target, file_count: d.items.length,
    dl_url: d.invalid ? null : href, status: d.invalid ? 'rotated' : 'ok' }
}

/** 景品の一覧を読み直す条件。端末の記録は無効と分かっても行の中身が変わらないので、状態を含めない */
export const reloadKey = (links: MyLink[]) => links.map((l) => `${l.token ?? l.dl_url}:${l.device ? 'device' : l.status}`).join()

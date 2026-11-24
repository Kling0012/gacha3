import { sameName } from '../domain/names.ts'
import { normalizeTagOrder } from '../domain/tags.ts'
import { reactive, ref, watch } from 'vue'
import type { Draw, Gacha, Listener, Workspace } from '../domain/types.ts'
import { emptyWorkspace, fromTemplate, uid, type TemplateId } from '../domain/templates.ts'
import { talliesOf, trimDraws } from '../domain/tally.ts'
import { openStorage, type Backend } from './persist.ts'

export const ws = reactive<Workspace>(emptyWorkspace())
export const storage = ref<Backend | 'loading'>('loading')
export const ready = ref(false)

let saveFn: ((w: Workspace) => Promise<void>) | null = null
let timer: ReturnType<typeof setTimeout> | undefined

export async function initWorkspace() {
  const s = await openStorage()
  storage.value = s.backend
  saveFn = s.save
  try {
    const saved = await s.load()
    if (saved && saved.format === 'gacha3-local' && saved.version === 1) { normalizeTagOrder(saved); saved.tallies = talliesOf(saved.tallies); Object.assign(ws, saved) }
  } catch {
    /* 壊れた保存は無視して空から */
  }
  ready.value = true
  watch(ws, () => {
    clearTimeout(timer)
    timer = setTimeout(flush, 150)
  }, { deep: true })
}

/** 保存用の写し。中に reactive の proxy が混ざっていても写せるよう JSON で。 */
export function snapshot(): Workspace {
  return JSON.parse(JSON.stringify(ws)) as Workspace
}

export function flush() {
  clearTimeout(timer)
  if (!saveFn) return
  return saveFn(snapshot())
}
if (typeof window !== 'undefined') window.addEventListener('pagehide', () => void flush())

export function addGacha(t: TemplateId): Gacha {
  const g = fromTemplate(t)
  ws.gachas.unshift(g)
  return ws.gachas[0]
}

export function findGacha(id: string): Gacha | undefined {
  return ws.gachas.find((g) => g.local_id === id)
}

export function removeGacha(id: string) {
  const i = ws.gachas.findIndex((g) => g.local_id === id)
  if (i >= 0) ws.gachas.splice(i, 1)
  ws.draws = ws.draws.filter((d) => d.gacha_local_id !== id)
  if (ws.tallies) delete ws.tallies[id] // 消えた記録の累計も一緒に消す
}

/** リスナーを作る（打った名前のまま）。比べて同じ名前の人がいれば作らずにその人を返す（2026-11-21）。 */
export function addListener(name: string): { listener: Listener; existed: boolean } {
  const same = sameName(ws.listeners, name)
  if (same) return { listener: same, existed: true }
  const l = { local_id: uid('l'), name }
  ws.listeners.push(l)
  return { listener: l, existed: false }
}

export function listenerByName(name: string): Listener {
  const n = name.trim()
  let l = ws.listeners.find((x) => x.name === n)
  if (!l) {
    l = { local_id: uid('l'), name: n }
    ws.listeners.push(l)
  }
  return l
}

export function addDraw(d: Draw) {
  ws.draws.unshift(d)
  trimDraws(ws) // 上限を超えた古い記録は消えて、数えるための累計に入る
  setTimeout(() => void flush(), 0) // 引いた記録は待たずに保存（結果の描画は先に。直後の再読み込みでも消えない）
}

export function exportJson(): string {
  return JSON.stringify({ ...snapshot(), exported_at: new Date().toISOString() }, null, 2)
}

export function importJson(text: string): string | null {
  let data: Workspace
  try {
    data = JSON.parse(text)
  } catch {
    return 'JSON を読めません'
  }
  if (data?.format !== 'gacha3-local' || data.version !== 1) return 'ガチャボックスの書き出しファイルではありません'
  if (!Array.isArray(data.gachas) || !Array.isArray(data.tags)) return 'ファイルの中身が足りません'
  normalizeTagOrder(data)
  data.tallies = talliesOf(data.tallies) // 累計の無い前の形のファイル。前の中身の累計は引き継がない
  Object.assign(ws, data)
  setTimeout(() => void flush(), 0) // 読み込んだガチャと記録は debounce を待たずに保存（直後のページ移動でも消えない）
  return null
}

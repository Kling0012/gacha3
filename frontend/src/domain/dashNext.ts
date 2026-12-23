// ダッシュボードの「次の手順」と「進め方」（新しいデザインのモック 2026-11-28 の viewDash）。
// 今ある数字（ダッシュボード・ガチャの一覧・最後の抽選）だけから作る。サーバーに無いことは書かない
import type { Dashboard, DrawRow, GachaSetSummary } from '../api/index.ts'

export type NextStep = { icon: string; title: string; text: string; btn: string; to: string }
export type Step = { title: string; text: string; done: boolean }
type Sets = Pick<GachaSetSummary, 'id' | 'name' | 'status' | 'win_prize_count'>[]
type Nums = Pick<Dashboard, 'listeners' | 'rolls_total' | 'unopened'>
type Last = Pick<DrawRow, 'target_name' | 'rolls' | 'at' | 'gacha_set_id'> | null

const hasWin = (s: Sets[number]) => s.win_prize_count > 0

export function nextStep(pid: number, sets: Sets, d: Nums, last: Last, time: (iso: string) => string): NextStep {
  const open = sets.filter((s) => s.status === 'active')
  if (!open.length) {
    const drafts = sets.filter((s) => s.status === 'draft')
    if (!drafts.length) return { icon: 'gift', title: 'ガチャを作成する', text: sets.length ? 'すべてのガチャが終了しています。景品と排出率を設定して、新しいガチャを用意します。' : '景品と排出率を設定して、最初のガチャを用意します。', btn: 'ガチャを作成', to: `/p/${pid}/sets` }
    const g = drafts.find((s) => !hasWin(s))
    if (g) return { icon: 'gift', title: `「${g.name}」に景品を追加`, text: '当たりの景品を追加してから、ガチャを有効にします。', btn: '景品を追加', to: `/p/${pid}/g/${g.id}` }
    return { icon: 'gift', title: `「${drafts[0].name}」を有効にする`, text: '有効にすると、ガチャ実行画面で抽選できるようになります。', btn: 'ガチャの中身を開く', to: `/p/${pid}/g/${drafts[0].id}` }
  }
  if (!d.listeners) return { icon: 'users', title: '参加者を登録する', text: '名前を登録しておくと、ガチャ実行画面で選ぶだけで抽選できます。ガチャ実行画面から登録することもできます。', btn: '参加者を登録', to: `/p/${pid}/targets` }
  if (!last || !d.rolls_total) return { icon: 'play', title: '最初の抽選をする', text: `「${open[0].name}」が実行できます。`, btn: 'ガチャ実行画面へ', to: `/p/${pid}/g/${open[0].id}/run` }
  const g = open.find((s) => s.id === last.gacha_set_id) ?? open[0]
  return { icon: 'play', title: '配信中の実行', text: `前回の抽選: ${last.target_name ? `${last.target_name} さん · ` : ''}${last.rolls}連 · ${time(last.at)}`, btn: 'ガチャ実行画面へ', to: `/p/${pid}/g/${g.id}/run` }
}

export function dashSteps(sets: Sets, d: Nums): Step[] {
  return [
    { title: 'ガチャを作成する', text: '景品をまとめる箱を用意します', done: sets.length > 0 },
    { title: '景品と排出率を設定する', text: '必ず当たる回数の天井もここで設定します', done: sets.some(hasWin) },
    { title: '参加者を登録する', text: 'ガチャ実行画面からその場で追加もできます', done: d.listeners > 0 },
    { title: '配信中に実行', text: '名前と連数を選んで抽選します', done: d.rolls_total > 0 },
    // 「渡した」ことはサーバーに無い。抽選した人が全員、受け取りページを開いていれば済み
    { title: '受け取りリンクを渡す', text: '抽選した参加者が全員、受け取りページを開くと済みになります', done: d.rolls_total > 0 && d.unopened === 0 },
  ]
}

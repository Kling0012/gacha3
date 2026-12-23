// 入力欄の厳密な検査（Vue に依存しない。tests から直接読む）。

export type IntResult = { ok: true; value: number | null } | { ok: false; error: string }
export type NameResult = { ok: true; value: string } | { ok: false; error: string }

/**
 * 整数のみを受け付ける。空欄は allowEmpty の時だけ null として通す。
 * 小数・記号・文字・範囲外は null へ丸めずエラーを返す。
 */
export function parseStrictInt(
  raw: string,
  opts: { allowEmpty?: boolean; min?: number; max?: number } = {},
): IntResult {
  const min = opts.min ?? 1
  const s = raw.trim()
  if (s === '') {
    if (opts.allowEmpty) return { ok: true, value: null }
    return { ok: false, error: `${min} 以上の整数を入力してください` }
  }
  if (!/^[+-]?\d+$/.test(s)) {
    return { ok: false, error: `${min} 以上の整数を入力してください` }
  }
  const n = Number(s)
  if (!Number.isSafeInteger(n) || n < min) {
    return { ok: false, error: `${min} 以上の整数を入力してください` }
  }
  if (opts.max != null && n > opts.max) {
    return { ok: false, error: `${min}〜${opts.max} の整数を入力してください` }
  }
  return { ok: true, value: n }
}

/**
 * 1 回の pt を空欄にできるか検査する。
 * まとめ買いや pt 天井が残っていると基準価格が消えるため止める。
 */
export function canClearPtPerRoll(bundlesCount: number, hasTotalPtPity: boolean): string | null {
  if (bundlesCount > 0 && hasTotalPtPity) {
    return 'まとめ買いと pt 天井が設定されているため空にできません。先に削除してください。'
  }
  if (bundlesCount > 0) {
    return 'まとめ買いが設定されているため空にできません。先にまとめ買いを削除してください。'
  }
  if (hasTotalPtPity) {
    return 'pt 天井が設定されているため空にできません。先に pt 天井を削除してください。'
  }
  return null
}

/** 必須の名前を検査する。空欄はエラーを返す。 */
export function validateRequiredName(raw: string, label: string): NameResult {
  const value = raw.trim()
  if (!value) return { ok: false, error: `${label}を入力してください` }
  return { ok: true, value }
}

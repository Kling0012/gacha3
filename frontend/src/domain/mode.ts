// 参加者と配信者の切り替え（2026-11-24 段 6）。画面の見せ方だけで、配信者の API はどちらでも呼べる。
export type Mode = 'streamer' | 'viewer'

/** 最後に使った方。記録が無い既存の人は配信者＝今と同じ */
export const modeOf = (u: { last_mode?: string | null } | null | undefined): Mode => (u?.last_mode === 'viewer' ? 'viewer' : 'streamer')

/** 開く画面: 参加者は受け取った景品、配信者はプロジェクト */
export const homeOf = (m: Mode) => (m === 'viewer' ? '/me' : '/p')

/** 受け取りリンク・受け取った景品から来たログイン・作成は参加者 */
export const viewerEntry = (next: string | null | undefined) => !!next && /^\/(dl|me|s)(\/|$|\?)/.test(next)

/** ログイン済みの人がホーム（/）を開いた時の行き先（2026-11-25 利用者「ホームじゃなくて /p に」）。切り替えは課金を開けた設置だけ */
export const signedInHome = (u: { last_mode?: string | null }, billing: boolean) => homeOf(billing ? modeOf(u) : 'streamer')

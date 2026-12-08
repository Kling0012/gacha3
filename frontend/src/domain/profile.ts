// 受け取りページの配信者欄（#390）。URL のホストだけで外のリンクの種類を決める。
export type ProfileLinkKind = 'iriam' | 'x' | 'youtube' | 'tiktok' | 'discord' | 'wishlist' | 'other'

const parse = (url: string): URL | null => {
  try {
    const u = new URL(url.trim())
    return u.protocol === 'http:' || u.protocol === 'https:' ? u : null
  } catch { return null }
}
export const isHttpUrl = (url: string) => !!parse(url)
/** サーバーは保存する形（日本語は %XX）で 500 字まで数える */
export const isTooLongUrl = (url: string) => (parse(url)?.href.length ?? 0) > 500

const under = (host: string, ...domains: string[]) => domains.some((d) => host === d || host.endsWith(`.${d}`))

export function profileLinkKind(url: string): ProfileLinkKind {
  const u = parse(url)
  if (!u) return 'other'
  const host = u.hostname
  if (under(host, 'iriam.app', 'iriam.com')) return 'iriam' // 共有の URL は web.iriam.app
  if (under(host, 'x.com', 'twitter.com')) return 'x'
  if (under(host, 'youtube.com', 'youtu.be')) return 'youtube'
  if (under(host, 'tiktok.com')) return 'tiktok'
  if (under(host, 'discord.com', 'discord.gg')) return 'discord'
  if (under(host, 'amazon.co.jp', 'amazon.jp', 'amazon.com') && /\/wishlist(\/|$)/i.test(u.pathname)) return 'wishlist'
  return 'other'
}

const LABEL: Record<ProfileLinkKind, string> = {
  iriam: 'IRIAM', x: 'X', youtube: 'YouTube', tiktok: 'TikTok', discord: 'Discord', wishlist: 'ほしい物リスト', other: 'リンク',
}
export const PROFILE_LINK_ICON: Record<ProfileLinkKind, string> = {
  iriam: 'user', x: 'xLogo', youtube: 'youtube', tiktok: 'music', discord: 'users', wishlist: 'gift', other: 'link',
}

/** ボタンに出す名前。その他は行き先が分かるようにホスト名 */
export function profileLinkLabel(url: string): string {
  const kind = profileLinkKind(url)
  if (kind !== 'other') return LABEL[kind]
  return parse(url)?.hostname.replace(/^www\./, '') ?? LABEL.other
}

export const ICON_TYPES = ['image/png', 'image/jpeg', 'image/webp', 'image/gif']
export const ICON_MAX_BYTES = 10 * 1024 * 1024

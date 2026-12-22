import { onScopeDispose, toValue, watch, type MaybeRefOrGetter } from 'vue'
import type { RouteLocationNormalized } from 'vue-router'

export const SITE_TITLE = 'ガチャボックス'

export const PROJECT_SECTION_TITLES = {
  sets: 'ガチャ',
  run: 'ガチャ実行',
  targets: '参加者',
  history: '履歴',
  settings: 'イベントの設定',
} as const

export type ProjectSection = keyof typeof PROJECT_SECTION_TITLES

export type RouteTitle = string | ((to: RouteLocationNormalized) => string)

export function formatPageTitle(title?: string | null): string {
  const trimmed = title?.trim()
  return trimmed && trimmed !== SITE_TITLE ? `${trimmed} – ${SITE_TITLE}` : SITE_TITLE
}

export function resolveRouteTitle(to: Pick<RouteLocationNormalized, 'meta' | 'params'>): string | undefined {
  const metaTitle = to.meta.title as RouteTitle | undefined
  if (typeof metaTitle === 'function') return metaTitle(to as RouteLocationNormalized)
  return typeof metaTitle === 'string' ? metaTitle : undefined
}

export function projectSectionTitle(to: Pick<RouteLocationNormalized, 'params'>): string {
  const section = String(to.params.section ?? '') as ProjectSection
  return PROJECT_SECTION_TITLES[section] ?? 'イベント'
}

export function usePageTitle(source: MaybeRefOrGetter<string | null | undefined>) {
  let disposed = false
  const stop = watch(
    () => toValue(source),
    (next) => {
      if (disposed || typeof document === 'undefined') return
      const trimmed = next?.trim()
      if (!trimmed) return
      document.title = formatPageTitle(trimmed)
    },
    { immediate: true },
  )
  onScopeDispose(() => {
    disposed = true
    stop()
  })
}

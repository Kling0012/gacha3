// インラインのパネルを閉じたとき、v-if で消えたボタンからフォーカスが document.body へ落ちないよう
// トリガー要素（または代替の候補）へ nextTick() 後に戻す共通 composable
import { nextTick, watch, type Ref, type WatchSource, type WatchStopHandle } from 'vue'

export type FocusTarget =
  | Ref<HTMLElement | null | undefined>
  | (() => HTMLElement | null | undefined)

export interface FocusReturnOptions {
  fallbacks?: readonly FocusTarget[]
  panel?: FocusTarget
  preventScroll?: boolean
}

export interface RestoreFocusOptions {
  panel?: FocusTarget
  primary?: FocusTarget
  fallbacks?: readonly FocusTarget[]
}

function resolveTarget(target?: FocusTarget | null): HTMLElement | null {
  if (!target) return null
  return (typeof target === 'function' ? target() : target.value) ?? null
}

function isInsideClosedDetails(el: HTMLElement): boolean {
  let cur: HTMLElement | null = el.parentElement ?? null
  while (cur) {
    if (cur.tagName?.toUpperCase() === 'DETAILS' && !(cur as HTMLDetailsElement).open) {
      const summary = el.tagName?.toUpperCase() === 'SUMMARY' ? el : el.closest?.('summary')
      if (!summary || summary.parentElement !== cur) return true
    }
    cur = cur.parentElement ?? null
  }
  return false
}

export function isFocusableTarget(el: HTMLElement | null | undefined): el is HTMLElement {
  if (!el || typeof el.focus !== 'function') return false
  if (el.isConnected === false) return false
  if ((el as HTMLButtonElement).disabled) return false
  if (el.getAttribute?.('aria-disabled') === 'true') return false
  if (el.closest?.('[disabled], [inert], [hidden]')) return false
  if (isInsideClosedDetails(el)) return false
  return true
}

function isFocusTarget(v: FocusTarget | RestoreFocusOptions | undefined): v is FocusTarget {
  return typeof v === 'function' || (typeof v === 'object' && v !== null && 'value' in v)
}

function isOpenValue(v: unknown): boolean {
  return v !== false && v !== null && v !== undefined
}

export function useFocusReturn(
  primary: FocusTarget,
  fallbacksOrOptions?: readonly FocusTarget[] | FocusReturnOptions,
) {
  const optsObj: FocusReturnOptions | undefined =
    fallbacksOrOptions && !Array.isArray(fallbacksOrOptions)
      ? (fallbacksOrOptions as FocusReturnOptions)
      : undefined
  const defaultFallbacks: readonly FocusTarget[] = Array.isArray(fallbacksOrOptions)
    ? fallbacksOrOptions
    : (optsObj?.fallbacks ?? [])
  const defaultPanel: FocusTarget | undefined = optsObj?.panel
  const preventScroll = optsObj?.preventScroll ?? false

  async function restoreFocus(override?: FocusTarget | RestoreFocusOptions): Promise<boolean> {
    if (typeof document === 'undefined') return false

    const opts: RestoreFocusOptions = isFocusTarget(override) ? { panel: override } : (override ?? {})
    const panelEl = resolveTarget(opts.panel ?? defaultPanel)
    const activeBefore = (document.activeElement as HTMLElement | null) ?? null
    const isBodyOrNull = (el: HTMLElement | null) =>
      !el || el === document.body || el.isConnected === false
    const wasInsidePanel = !!(
      panelEl &&
      activeBefore &&
      typeof panelEl.contains === 'function' &&
      panelEl.contains(activeBefore)
    )

    if (panelEl && !isBodyOrNull(activeBefore) && !wasInsidePanel) return false

    await nextTick()

    const activeAfter = (document.activeElement as HTMLElement | null) ?? null
    if (!isBodyOrNull(activeAfter)) {
      const stillInClosingPanel = !!(
        panelEl &&
        wasInsidePanel &&
        (activeAfter === activeBefore ||
          (typeof panelEl.contains === 'function' && panelEl.contains(activeAfter)))
      )
      if (!stillInClosingPanel) return false
    }

    const candidates: FocusTarget[] = [
      opts.primary ?? primary,
      ...(opts.fallbacks ?? defaultFallbacks),
    ]
    for (const candidate of candidates) {
      const el = resolveTarget(candidate)
      if (isFocusableTarget(el)) {
        el.focus({ preventScroll })
        return true
      }
    }
    return false
  }

  function watchClose<T>(source: WatchSource<T>, panel?: FocusTarget): WatchStopHandle {
    return watch(source, (next, prev) => {
      if (isOpenValue(prev) && !isOpenValue(next)) {
        void restoreFocus(panel)
      }
    })
  }

  return { restoreFocus, watchClose }
}

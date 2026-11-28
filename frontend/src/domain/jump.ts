// 目次やページ内の道しるべから節へ移る（mock の data-act="scroll"）。位置を動かし、見出しへフォーカスして読み上げを続ける
export function jumpTo(id: string) {
  const el = document.getElementById(id)
  if (!el) return
  el.scrollIntoView({ block: 'start', behavior: matchMedia('(prefers-reduced-motion: reduce)').matches ? 'auto' : 'smooth' })
  el.focus({ preventScroll: true })
}
